"""The AI's computer, as the rest of the harness knows it: the place QEMU has on Windows.

    <machine>/box-linux/ai-computer -I /opt/persistence-harness/linux/guest.py <arguments>

On Windows QEMU is one program that is the AI's computer: it runs while the computer is on, writes
its disk file, draws its screen, presses its keys, forwards one port to its sshd, and is told what
to do over control sockets (QMP). Here one program with those same sockets, words and habits stands
in that place, so that the harness's starts, stops, freezes, pictures and checkpoints stay as they
are. Behind it there is no virtual machine:

    the computer   a box (systemd-nspawn, with accounts and network of its own) that rootd.py starts
                   and ends. This program holds the lease: when it ends, the box ends at once
    the disk       the run's qcow2 file, opened by qemu-storage-daemon and handed to the kernel
    the screen     the VM's own screen (Xorg), read and worked by x11.py
    the port       127.0.0.1:<port> here leads to the sshd in the box, and to nothing else

It runs as the harness's own account, without root. Only the standard library."""

import argparse
import contextlib
import json
import os
import re
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths, x11  # noqa: E402

DISK_NODE = "disk0"
LINE = 64 * 1024
SSH_LINES = 32
SSH_SOCKET = "ssh.sock"
REBOOT = 133
POINTER_MAX = 0x7FFF
STORAGE = "/usr/bin/qemu-storage-daemon"


def say(words: str) -> None:
    sys.stderr.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {words}\n")
    sys.stderr.flush()


class Failed(Exception):
    """A command was not done. The words go into the answer."""


class Root:
    """The connection to rootd.py: questions one at a time, and word when the computer has ended."""

    def __init__(self, ended, computer: int = 1):
        self._computer = computer
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.connect(str(paths.ROOT_SOCKET))
        self._turn, self._answers, self._ended = threading.Lock(), [], ended
        self._news = threading.Condition()
        self._closed = False
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        with self._sock.makefile("rb") as lines, contextlib.suppress(OSError, ValueError):
            for line in lines:
                said = json.loads(line)
                if said.get("event") == "ended":
                    self._ended(int(said.get("code", 0)))
                    continue
                with self._news:
                    self._answers.append(said)
                    self._news.notify_all()
        with self._news:
            self._closed = True
            self._news.notify_all()
        self._ended(None)

    def ask(self, do: str, seconds: float = 30, **more) -> dict:
        with self._turn:
            self._answers.clear()
            self._sock.sendall(json.dumps({"do": do, "computer": self._computer, **more}).encode() + b"\n")
            with self._news:
                self._news.wait_for(lambda: self._answers or self._closed, seconds)
                if not self._answers:
                    raise Failed("the program that runs as root did not answer")
                said = self._answers.pop(0)
        if said.get("ok") is not True:
            raise Failed(str(said.get("why", "refused")))
        return said


class Storage:
    """The disk file, opened by QEMU's own program for disks: it keeps the snapshots inside."""

    def __init__(self, disk: Path, run: Path):
        self.nbd, self._control = run / paths.NBD_SOCKET.name, run / "storage.sock"
        for path in (self.nbd, self._control):
            path.unlink(missing_ok=True)
        self._turn = threading.Lock()
        self.process = subprocess.Popen(
            [STORAGE,
             "--blockdev", f"driver=file,node-name=file0,filename={disk},discard=unmap",
             "--blockdev", f"driver=qcow2,node-name={DISK_NODE},file=file0,discard=unmap,detect-zeroes=unmap",
             "--nbd-server", f"addr.type=unix,addr.path={self.nbd}",
             "--export", f"type=nbd,id=ai,node-name={DISK_NODE},name=ai,writable=on",
             "--chardev", f"socket,path={self._control},server=on,wait=off,id=control",
             "--monitor", "chardev=control"],
            stdin=subprocess.DEVNULL,
        )  # fmt: skip
        for _ in range(100):
            if self.nbd.exists() and self._control.exists():
                return
            if self.process.poll() is not None:
                raise Failed("the disk of the AI's computer could not be opened")
            time.sleep(0.1)
        raise Failed("the disk of the AI's computer did not open in time")

    def ask(self, command: str, **arguments) -> object:
        with self._turn, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(60)
            s.connect(str(self._control))
            with s.makefile("rwb") as lines:
                lines.readline(LINE)
                for each, more in (("qmp_capabilities", {}), (command, arguments)):
                    message = {"execute": each} | ({"arguments": more} if more else {})
                    lines.write(json.dumps(message).encode() + b"\n")
                    lines.flush()
                    while "return" not in (said := json.loads(lines.readline(LINE) or b"{}")):
                        if "error" in said or not said:
                            raise Failed(str(said.get("error", {}).get("desc", "no answer")))
                return said["return"]

    def end(self) -> None:
        with contextlib.suppress(Failed, OSError, ValueError):
            self.ask("quit")
        try:
            self.process.wait(60)
        except subprocess.TimeoutExpired:
            say("the disk's program did not end by itself")
            self.process.kill()
            self.process.wait()


class Screen:
    """One connection to the computer's screen, made again when it is lost."""

    def __init__(self, mine: paths.Computer):
        self._mine = mine
        self._turn, self._display, self._at = threading.Lock(), None, None

    def _use(self, act):
        with self._turn:
            for again in (True, False):
                try:
                    if self._display is None:
                        self._display = x11.Display(str(self._mine.x_socket), self._mine.cookie.read_bytes())
                    return act(self._display)
                except (OSError, ValueError, LookupError) as error:
                    if self._display is not None:
                        self._display.close()
                        self._display = None
                    if not again or isinstance(error, LookupError):
                        raise Failed(f"the screen did not answer ({error})") from None

    def picture(self) -> bytes:
        return self._use(lambda display: display.picture())

    def input(self, events: list) -> None:
        """What one command names is checked whole before any of it is done, and never done twice."""
        steps, place = [], {}
        for one in events:
            data = one["data"]
            match one["type"]:
                case "key" if data["key"]["type"] == "qcode" and data["key"]["data"] in x11.KEYS:
                    steps.append(("key", data["key"]["data"], data["down"] is True))
                case "btn" if data["button"] in x11.BUTTONS:
                    steps.append(("button", data["button"], data["down"] is True))
                case "abs" if data["axis"] in ("x", "y") and 0 <= data["value"] <= POINTER_MAX:
                    place[data["axis"]] = data["value"]
                case _:
                    raise Failed("an input that this computer does not have")

        def ready(display):
            display.done()

        self._use(ready)

        def act(display):
            if place:
                self._at = (self._at or (0, 0))
                x = place.get("x", self._at[0])
                y = place.get("y", self._at[1])
                self._at = x, y
                display.move(round(x * (display.width - 1) / POINTER_MAX),
                             round(y * (display.height - 1) / POINTER_MAX))
            for kind, name, down in steps:
                getattr(display, kind)(name, down)
            display.done()

        with self._turn:
            try:
                act(self._display)
            except (OSError, AttributeError) as error:
                raise Failed(f"the screen took no input ({error})") from None


class Door:
    """127.0.0.1:<port> here, to the sshd in the box, as QEMU's one forward does."""

    def __init__(self, port: int, door: Path):
        self._door = door
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._listener.bind(("127.0.0.1", port))
        except OSError as error:
            raise Failed(f"Could not set up host forwarding rule for port {port}: {error}") from None
        self._listener.listen(SSH_LINES)
        self._places = threading.BoundedSemaphore(SSH_LINES)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._listener.accept()
            except OSError:
                return
            if self._places.acquire(blocking=False):
                threading.Thread(target=self._lead, args=(conn,), daemon=True).start()
            else:
                conn.close()

    def _inside(self) -> socket.socket:
        """The AI's side makes this socket file, so it is only used if it is one and no link."""
        fd = os.open(self._door / SSH_SOCKET, os.O_PATH | os.O_NOFOLLOW)
        try:
            if not stat.S_ISSOCK(os.fstat(fd).st_mode):
                raise OSError("no socket")
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                s.settimeout(5)
                s.connect(f"/proc/self/fd/{fd}")
                s.settimeout(None)
            except OSError:
                s.close()
                raise
            return s
        finally:
            os.close(fd)

    def _lead(self, conn: socket.socket) -> None:
        try:
            with conn, contextlib.suppress(OSError), self._inside() as inside:
                back = threading.Thread(target=_pass, args=(inside, conn), daemon=True)
                back.start()
                _pass(conn, inside)
                back.join()
        finally:
            self._places.release()


def _pass(source: socket.socket, target: socket.socket) -> None:
    try:
        while part := source.recv(65536):
            target.sendall(part)
        target.shutdown(socket.SHUT_WR)
    except OSError:
        for one in (source, target):
            with contextlib.suppress(OSError):
                one.shutdown(socket.SHUT_RDWR)


class Computer:
    def __init__(self, given):
        self.cpus, self.memory_mb = given.smp, given.memory
        self.pictures = [Path(folder) for folder in given.pictures]
        self.done, self.reason = threading.Event(), "guest-shutdown"
        self._listeners, self._guard = [], threading.Lock()
        self._asked_to_quit = False
        mine = paths.computer_of(given.disk.parents[1])
        self.screen = Screen(mine)
        self.root = Root(self._ended, mine.number)
        self.door = Door(given.port, mine.door)
        self.storage = Storage(given.disk, given.disk.parents[1] / "run")

    def start(self) -> None:
        self.root.ask("on", seconds=1100, cpus=self.cpus, memory_mb=self.memory_mb)

    def _ended(self, code: int | None) -> None:
        if self.done.is_set():
            return
        if self._asked_to_quit:
            self.reason = "host-qmp-quit"
        elif code == REBOOT:
            self.reason = "guest-reset"
        elif code:
            self.reason = "guest-panic"
        guest = self.reason.startswith("guest")
        self.tell({"event": "SHUTDOWN", "data": {"guest": guest, "reason": self.reason}})
        self.done.set()

    def tell(self, event: dict) -> None:
        now = time.time()
        event["timestamp"] = {"seconds": int(now), "microseconds": int(now % 1 * 1e6)}
        with self._guard:
            listeners = list(self._listeners)
        for one in listeners:
            one(event)

    # ---- the commands --------------------------------------------------------------------------

    def do(self, command: str, given: dict) -> object:
        match command:
            case "qmp_capabilities":
                return {}
            case "query-status":
                still = self.root.ask("status", seconds=3)["frozen"]
                return {"running": not still, "status": "paused" if still else "running"}
            case "stop":
                self.root.ask("freeze", seconds=8)
                return {}
            case "cont":
                self.root.ask("thaw", seconds=8)
                return {}
            case "system_powerdown":
                self.root.ask("button")
                return {}
            case "quit":
                self._asked_to_quit = True
                threading.Thread(target=self._quit, daemon=True).start()
                return {}
            case "query-mice":
                return [{"name": "the VM's screen", "index": 0, "current": True, "absolute": True}]
            case "screendump":
                self._picture(given)
                return {}
            case "input-send-event":
                try:
                    self.screen.input(given["events"])
                except (KeyError, TypeError):
                    raise Failed("an input that was not understood") from None
                return {}
            case "query-cpus-fast":
                return [{"cpu-index": number} for number in range(self.cpus)]
            case "query-memory-size-summary":
                return {"base-memory": self.memory_mb * 2**20, "plugged-memory": 0}
            case "blockdev-snapshot-internal-sync" | "blockdev-snapshot-delete-internal-sync":
                name = given.get("name")
                if not isinstance(name, str) or not re.fullmatch("[A-Za-z0-9_-]{1,128}", name):
                    raise Failed("not a name for a snapshot")
                return self.storage.ask(command, device=DISK_NODE, name=name)
        raise Failed(f"The command {command} has not been found")

    def _quit(self) -> None:
        with contextlib.suppress(Failed, OSError):
            self.root.ask("off", seconds=60)
        self._ended(None)

    def _picture(self, given: dict) -> None:
        path = Path(str(given.get("filename", "")))
        if given.get("format") != "png" or path.parent not in self.pictures or path.suffix != ".png":
            raise Failed("pictures go into the machine's own folders, as png")
        data = self.screen.picture()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(data)

    # ---- the sockets -----------------------------------------------------------------------------

    def serve(self, path: Path) -> None:
        path.unlink(missing_ok=True)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(path))
        os.chmod(path, 0o600)
        listener.listen(8)

        def accept():
            while True:
                conn, _ = listener.accept()
                threading.Thread(target=self._client, args=(conn,), daemon=True).start()

        threading.Thread(target=accept, daemon=True).start()

    def _client(self, conn: socket.socket) -> None:
        writing = threading.Lock()

        def tell(message: dict) -> None:
            with writing, contextlib.suppress(OSError):
                conn.sendall(json.dumps(message).encode() + b"\r\n")

        with self._guard:
            self._listeners.append(tell)
        try:
            with conn, conn.makefile("rb") as lines, contextlib.suppress(OSError):
                version = {"qemu": {"major": 0, "minor": 0, "micro": 0}, "package": "no VM: linux/guest.py"}
                tell({"QMP": {"version": version, "capabilities": []}})
                while line := lines.readline(LINE):
                    tell(self._answer(line))
        finally:
            with self._guard:
                self._listeners.remove(tell)

    def _answer(self, line: bytes) -> dict:
        more = {}
        try:
            asked = json.loads(line)
            more = {"id": asked["id"]} if "id" in asked else {}
            return {"return": self.do(str(asked["execute"]), asked.get("arguments") or {}), **more}
        except Failed as error:
            why = str(error)
        except (ValueError, KeyError, TypeError, RecursionError):
            why = "not understood"
        except OSError as error:
            why = f"{type(error).__name__}: {error}"
        return {"error": {"class": "GenericError", "desc": why}, **more}


def _arguments(argv: list[str]):
    """The few of QEMU's own arguments that the harness gives and reads back."""
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("-name", default="debian")
    parser.add_argument("-nodefaults", action="store_true")
    parser.add_argument("-smp", type=int, required=True)
    parser.add_argument("-m", dest="memory", type=int, required=True)
    parser.add_argument("-drive", required=True)
    parser.add_argument("-netdev", required=True)
    parser.add_argument("-pictures", action="append", default=[])
    parser.add_argument("-qmp", action="append", default=[])
    given = parser.parse_args(argv)
    given.disk = Path(re.match("file=(/[^,]+)", given.drive)[1])
    given.port = int(re.fullmatch(r"hostfwd=tcp:127\.0\.0\.1:([1-9][0-9]{0,4})-:22", given.netdev)[1])
    given.sockets = [Path(re.fullmatch("unix:(/[^,]+),server=on,wait=off", one)[1]) for one in given.qmp]
    return given


def main(argv: list[str]) -> int:
    given = _arguments(argv)
    computer = None
    try:
        computer = Computer(given)
        signal.signal(signal.SIGTERM, lambda *_: computer.done.set())
        for path in given.sockets:
            computer.serve(path)
        computer.start()
        say("the AI's computer is on")
        while not computer.done.wait(1):
            if computer.storage.process.poll() is not None:
                say("the disk's program ended, so the AI's computer is ended")
                computer.reason = "host-error"
                break
        say(f"the AI's computer is off ({computer.reason})")
        return 0
    except (Failed, OSError) as error:
        say(f"not started: {error}")
        return 1
    finally:
        if computer is not None:
            with contextlib.suppress(Failed, OSError):
                if computer.root.ask("status", seconds=5).get("on"):
                    computer.root.ask("off", seconds=60)
            computer.storage.end()
            for path in given.sockets:
                path.unlink(missing_ok=True)
        time.sleep(0.2)  # (the event of the end reaches whoever listens)


if __name__ == "__main__":
    code = main(sys.argv[1:])
    sys.stderr.flush()
    os._exit(code)
