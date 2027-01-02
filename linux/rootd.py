#!/usr/bin/python3 -I
"""The few things that need root, for the harness and for nobody else.

    /usr/bin/python3 -I /opt/persistence-harness/linux/rootd.py

The harness runs as an ordinary account. It cannot mount a disk, make a box or freeze one. This
program does exactly these things, asked over a Unix socket that only that account can open (the
folder's rights say so, and the kernel says for each caller who it is). It takes no path, no
program and no option from the caller: only the words below and a few whole numbers within limits.
One of these numbers is `computer`: 1, or 2 for the second computer of a pair (paths.COMPUTERS).

    on       attach the disk that the harness offers, mount it, start the box. The connection is
             the lease: when it closes, for whatever reason, the box is ended at once
    button   the power button: the system in the box is asked to shut itself down
    off      end the box at once, like a power cut
    freeze   stop every process in the box where it is; `thaw` lets them go on
    hold     let the disk come to rest and hold it for a moment, for a copy; `release` lets go
    machine  start or stop the service that holds all of the harness's side of the machine
    status   how it stands

Only the standard library. One JSON object in each line, both ways."""

import contextlib
import fcntl
import json
import os
import pwd
import grp
import re
import shutil
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths, x11  # noqa: E402

CGROUPS = Path("/sys/fs/cgroup")
LINE = 4096
LOOK = 0.25
FIFREEZE, FITHAW = 0xC0045877, 0xC0045878
HOLD_MOST = 60
SCREEN_TRIES = 3
SMALLEST_MB = 1024


class Refused(Exception):
    """Not done, and why. For the harness."""


def say(words: str) -> None:
    sys.stderr.write(words + "\n")
    sys.stderr.flush()


def run(*argv: str, seconds: float = 60, ok=(0,)) -> str:
    try:
        done = subprocess.run(
            argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds,
            check=False, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise Refused(f"{argv[0]} could not be run ({type(error).__name__})") from None
    if done.returncode not in ok:
        raise Refused(f"{argv[0]} ended with {done.returncode}: {(done.stderr or done.stdout).strip()[-300:]}")
    return done.stdout


def show(unit: str, *names: str) -> dict[str, str]:
    said = run("systemctl", "show", unit, *(f"--property={name}" for name in names))
    return dict(line.partition("=")[::2] for line in said.splitlines())


def stop_unit(unit: str, seconds: float) -> None:
    """While the VM goes off, systemd ends its services in their order, and a stop that is asked for then
    waits for its turn. The harness's own service comes before these and waits for them in its gentle
    stop. So nothing is asked of systemd that is done already, and then the programs themselves are asked."""
    def off() -> bool:
        return show(unit, "ActiveState")["ActiveState"] in ("inactive", "failed")

    if off():
        return
    if run("systemctl", "is-system-running", ok=(0, 1)).strip() != "stopping":
        run("systemctl", "stop", unit, seconds=seconds)
        return
    run("systemctl", "kill", "--kill-whom=main", "--signal=SIGTERM", unit, ok=(0, 1))
    until = time.monotonic() + seconds
    while not off():
        if time.monotonic() > until:
            raise Refused(f"{unit} did not end")
        time.sleep(0.2)


def _write(path: Path, data: bytes, owner: int, group: int, mode: int) -> None:
    """A new file with these rights from its first moment."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as file:
        os.fchown(fd, owner, group)
        os.fchmod(fd, mode)
        file.write(data)


class Box:
    """The box of one AI, at most one for each of the computers. Every change is made under one lock."""

    def __init__(self, mine: paths.Computer = paths.FIRST):
        self.mine, self.others, self.memory_mb = mine, (), 0
        self.lock = threading.RLock()
        self.group: Path | None = None
        self.lease = None
        self.ended = None
        self._held = None

    # ---- how it stands -------------------------------------------------------------------------

    def _event(self, name: str) -> str | None:
        if self.group is None:
            return None
        with contextlib.suppress(OSError):
            for line in (self.group / "cgroup.events").read_text().splitlines():
                key, _, value = line.partition(" ")
                if key == name:
                    return value
        return None

    def alive(self) -> bool:
        return self._event("populated") == "1"

    def frozen(self) -> bool:
        return self._event("frozen") == "1"

    def status(self) -> dict:
        return {"on": self.alive(), "frozen": self.frozen(), "held": self._held is not None}

    # ---- on --------------------------------------------------------------------------------------

    def on(self, lease, cpus: int, memory_mb: int) -> dict:
        with self.lock:
            if self.lease is not None or self.alive():
                raise Refused("the AI's computer is on already")
            whole = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20
            if not 1 <= cpus <= (os.cpu_count() or 1):
                raise Refused(f"this VM has {os.cpu_count()} processors, and {cpus} were asked for")
            if not SMALLEST_MB <= memory_mb < whole:
                raise Refused(f"this VM has {whole} MB of memory, and {memory_mb} MB were asked for")
            if (beside := sum(other.memory_mb for other in self.others)) and memory_mb + beside >= whole:
                raise Refused(f"this VM has {whole} MB of memory. The other AI's computer may use {beside} MB of it, and {memory_mb} MB "
                              "were asked for here. Give each of the two less, or give the VM more in Proxmox")
            self.clear()
            self.memory_mb = memory_mb  # (from now on, because the two of a pair start at the same time)
            try:
                self._disk()
                self._keys()
                run("systemctl", "set-property", "--runtime", self.mine.box_unit,
                    # (no MemoryHigh: it holds the whole box back for minutes where a real computer ends
                    # the program that takes too much)
                    f"MemoryMax={memory_mb}M",
                    "MemorySwapMax=0", f"CPUQuota={cpus * 100}%")
                self._start()
                said = show(self.mine.box_unit, "ControlGroup")["ControlGroup"]
                if not re.fullmatch(r"(/[A-Za-z0-9@._-]+)+", said):
                    raise Refused("the box's group of processes is not known")
                self.group = CGROUPS / said.lstrip("/")
                if not self.alive():
                    raise Refused("the AI's computer ended at once")
            except BaseException:
                self.clear()
                raise
            self.lease, self.ended = lease, None
            threading.Thread(target=self._watch, args=(lease,), daemon=True).start()
            say(f"the AI's computer {self.mine.number} is on: {cpus} processors, {memory_mb} MB")
            return {"on": True}

    def _start(self) -> None:
        """The box, and the screen that it needs. When that does not come up, it is tried again: a run that goes on by itself after
        a start of the VM has nobody who would press Start once more."""
        for left in reversed(range(SCREEN_TRIES)):
            try:
                run("systemctl", "start", self.mine.box_unit, seconds=150)  # (the screen has 25 seconds, then the box has 60)
                return
            except Refused:
                if not left or show(self.mine.screen_unit, "ActiveState")["ActiveState"] != "failed":
                    raise
            say(f"the screen of the AI's computer {self.mine.number} did not come up, and is started once more")
            stop_unit(self.mine.box_unit, 150)
            run("systemctl", "reset-failed", self.mine.screen_unit, self.mine.box_unit, ok=(0, 1))

    def _disk(self) -> None:
        run("modprobe", "nbd", "max_part=0")
        device = str(self.mine.device)
        run("nbd-client", "-unix", str(self.mine.nbd_socket), device, "-name", "ai", "-timeout", "0")
        for _ in range(50):
            if int(Path(f"/sys/block/{self.mine.device.name}/size").read_text()):
                break
            time.sleep(0.1)
        else:
            raise Refused("the AI's disk did not come up")
        run("e2fsck", "-p", device, seconds=900, ok=(0, 1))
        self.mine.box.mkdir(exist_ok=True)
        self.mine.root.mkdir(exist_ok=True)
        os.chmod(self.mine.box, 0o700)
        run("mount", "-t", "ext4", "-o", "nodev,noatime,discard,errors=remount-ro", device,
            str(self.mine.root))

    def _keys(self) -> None:
        """New keys to the screen for each start: one for the harness, one for the AI's programs."""
        harness = pwd.getpwnam(paths.HARNESS)
        screen = pwd.getpwnam(paths.SCREEN_USER)
        ours, its = x11.new_cookie(), x11.new_cookie()
        self.mine.screen.mkdir(exist_ok=True)
        os.chmod(self.mine.screen, 0o755)
        _write(self.mine.screen / "auth", x11.xauthority(ours) + x11.xauthority(its),
               screen.pw_uid, screen.pw_gid, 0o400)
        _write(self.mine.cookie, ours, 0, harness.pw_gid, 0o440)
        shutil.rmtree(self.mine.door, ignore_errors=True)
        self.mine.door.mkdir()
        os.chmod(self.mine.door, 0o755)  # (the harness comes in here, and the AI's account reads its key to the screen)
        _write(self.mine.door / "xauthority", x11.xauthority(its), self.mine.first_id, self.mine.first_id, 0o444)
        os.chown(self.mine.door, self.mine.first_id, self.mine.first_id)

    def _watch(self, lease) -> None:
        while self.alive():
            time.sleep(LOOK)
        with self.lock:
            if self.lease is not lease:
                return
            code = 0
            with contextlib.suppress(Refused, ValueError, KeyError):
                for _ in range(40):
                    said = show(self.mine.box_unit, "ActiveState", "ExecMainStatus")
                    code = int(said["ExecMainStatus"])
                    if said["ActiveState"] in ("inactive", "failed"):
                        break
                    time.sleep(0.25)
            self.clear()
            self.lease, self.ended = None, code
        say(f"the AI's computer {self.mine.number} is off ({code})")
        lease.tell({"event": "ended", "code": code})

    # ---- off -------------------------------------------------------------------------------------

    def button(self) -> dict:
        """systemd-nspawn passes it on to the system in the box as its own request to halt."""
        if not self.alive():
            raise Refused("the AI's computer is not on")
        run("systemctl", "kill", "--kill-whom=main", "--signal=SIGTERM", self.mine.box_unit)
        return {}

    def off(self) -> dict:
        with self.lock:
            self._kill()
        for _ in range(80):
            if self.lease is None:
                return {}
            time.sleep(0.25)
        raise Refused("the AI's computer was ended, but its disk is still in use")

    def _kill(self) -> None:
        """Every process of the box, frozen or not: the kernel's own kill switch for the group."""
        self._let_go()
        if self.group is not None:
            with contextlib.suppress(OSError):
                (self.group / "cgroup.kill").write_text("1")
        with contextlib.suppress(Refused):
            run("systemctl", "kill", "--signal=SIGKILL", self.mine.box_unit, ok=(0, 1))

    def leave(self, lease) -> None:
        """The harness's side is gone: a computer without anyone who watches it is ended."""
        if self.lease is lease:
            say("the harness's side ended, so the AI's computer is ended too")
            with contextlib.suppress(Refused):
                self.off()

    def clear(self) -> None:
        """Nothing of an earlier box is left: no process, no mount, no disk."""
        self._let_go()
        with contextlib.suppress(Refused):
            stop_unit(self.mine.box_unit, 150)
        self.group, self.memory_mb = None, 0
        for _ in range(20):
            if not os.path.ismount(self.mine.root):
                break
            with contextlib.suppress(Refused):
                run("umount", str(self.mine.root))
                continue
            time.sleep(0.25)
        else:
            with contextlib.suppress(Refused):
                run("umount", "--lazy", str(self.mine.root))
        if Path(f"/sys/block/{self.mine.device.name}/pid").exists():
            with contextlib.suppress(Refused):
                run("nbd-client", "-d", str(self.mine.device))

    # ---- still ---------------------------------------------------------------------------------

    def freeze(self, still: bool) -> dict:
        with self.lock:
            if not self.alive():
                raise Refused("the AI's computer is not on")
            if still:
                self._let_go()
            (self.group / "cgroup.freeze").write_text("1" if still else "0")
            until = time.monotonic() + 5
            while self.frozen() != still:
                if time.monotonic() > until:
                    raise Refused("the AI's computer did not come to rest" if still
                                  else "the AI's computer did not go on")
                time.sleep(0.01)
            return self.status()

    def hold(self, conn, seconds: int) -> dict:
        """The file system rests, whole, for at most this long; it lets go by itself."""
        with self.lock:
            if self._held is not None or not self.alive() or self.frozen():
                raise Refused("the disk cannot be held now")
            if not 1 <= seconds <= HOLD_MOST:
                raise Refused("not for that long")
            fd = os.open(self.mine.root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.ioctl(fd, FIFREEZE, 0)
            except OSError as error:
                os.close(fd)
                raise Refused(f"the disk did not come to rest ({error.strerror})") from None
            timer = threading.Timer(seconds, self._let_go)
            timer.daemon = True
            self._held = conn, fd, timer
            timer.start()
            return {"held": True}

    def release(self, conn) -> dict:
        """Whether it was held all the time until now."""
        with self.lock:
            whole = self._held is not None and self._held[0] is conn
            if whole:
                self._let_go()
            return {"whole": whole}

    def _let_go(self) -> None:
        with self.lock:
            if self._held is None:
                return
            _, fd, timer = self._held
            self._held = None
            timer.cancel()
            for _ in range(20):
                try:
                    fcntl.ioctl(fd, FITHAW, 0)
                    break
                except OSError:
                    time.sleep(0.1)
            os.close(fd)

    def gone(self, conn) -> None:
        if self._held is not None and self._held[0] is conn:
            self._let_go()
        self.leave(conn)


def _number(asked: dict, name: str) -> int:
    value = asked.get(name)
    if type(value) is not int or not 0 < value < 2**31:
        raise Refused(f"{name} is not a whole number")
    return value


class Conn(socketserver.StreamRequestHandler):
    def setup(self) -> None:
        super().setup()
        self._writing = threading.Lock()

    def tell(self, said: dict) -> None:
        with self._writing, contextlib.suppress(OSError):
            self.wfile.write(json.dumps(said).encode() + b"\n")
            self.wfile.flush()

    def handle(self) -> None:
        try:
            while line := self.rfile.readline(LINE + 1):
                if len(line) > LINE:
                    return
                self.tell(self._answer(line))
        except OSError:
            pass
        finally:
            for box in self.server.boxes.values():
                box.gone(self)

    def _answer(self, line: bytes) -> dict:
        try:
            asked = json.loads(line)
            if not isinstance(asked, dict):
                raise ValueError
            if type(number := asked.get("computer", 1)) is not int or number not in self.server.boxes:
                raise Refused("there is no such computer")
            return {"ok": True, **self._do(self.server.boxes[number], asked)}
        except Refused as error:
            return {"ok": False, "why": str(error)}
        except (ValueError, RecursionError):
            return {"ok": False, "why": "not understood"}
        except Exception as error:
            say(f"{type(error).__name__}: {error}")
            return {"ok": False, "why": f"failed ({type(error).__name__})"}

    def _do(self, box: Box, asked: dict) -> dict:
        match asked.get("do"):
            case "status":
                return box.status()
            case "on":
                return box.on(self, _number(asked, "cpus"), _number(asked, "memory_mb"))
            case "button":
                return box.button()
            case "off":
                return box.off()
            case "freeze":
                return box.freeze(True)
            case "thaw":
                return box.freeze(False)
            case "hold":
                return box.hold(self, _number(asked, "seconds"))
            case "release":
                return box.release(self)
            case "machine":
                if asked.get("to") not in ("start", "stop"):
                    raise Refused("start or stop")
                if asked["to"] == "stop":
                    stop_unit(box.mine.machine_unit, 200)
                else:
                    run("systemctl", "start", box.mine.machine_unit, seconds=200)
                return {}
        raise Refused("there is no such thing to do here")


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, path: Path, harness: int, boxes: dict[int, Box]):
        self.harness, self.boxes = harness, boxes
        path.unlink(missing_ok=True)
        super().__init__(str(path), Conn)

    def verify_request(self, request, _address) -> bool:
        raw = request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        return struct.unpack("3i", raw)[1] in (0, self.harness)


def _ready() -> None:
    if name := os.environ.get("NOTIFY_SOCKET"):
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(b"READY=1", "\0" + name[1:] if name.startswith("@") else name)


def main() -> int:
    if os.geteuid() != 0:
        say("this program has to run as root")
        return 1
    group = grp.getgrnam(paths.HARNESS).gr_gid
    paths.RUN.mkdir(exist_ok=True)
    os.chown(paths.RUN, 0, group)
    os.chmod(paths.RUN, 0o750)
    boxes = {one.number: Box(one) for one in paths.COMPUTERS}
    for box in boxes.values():
        box.others = tuple(other for other in boxes.values() if other is not box)
        box.clear()
    server = Server(paths.ROOT_SOCKET, pwd.getpwnam(paths.HARNESS).pw_uid, boxes)
    os.chown(paths.ROOT_SOCKET, 0, group)
    os.chmod(paths.ROOT_SOCKET, 0o660)

    def end(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, end)
    signal.signal(signal.SIGINT, end)
    _ready()
    server.serve_forever(0.5)
    for box in boxes.values():
        box.clear()
    return 0


if __name__ == "__main__":
    sys.exit(main())
