"""What Proxmox and the owner do with the VM from outside, tried on the machine that runs it (vm.py):

    python3 outside.py consoles    the desktop by SPICE and by VNC, and the serial console, all at once
    python3 outside.py backup      what a backup in snapshot mode asks of the guest agent, while a run works

QEMU is asked in the way Proxmox asks it. It is not Proxmox."""

import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vm  # noqa: E402

OUT = Path("out")
OWNER, PASSWORD = "owner", "for-the-tests-only"  # (tests/linux_vm/base.cfg)
bad = []


def check(name: str, good, said: object = "") -> None:
    words = str(said).strip().replace("\n", " | ")[:700]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)


def inside(command: str, seconds: float = 60) -> str:
    done = subprocess.run(["ssh", *vm.SSH, "-p", str(vm.PORT), "root@127.0.0.1", command], capture_output=True, text=True, timeout=seconds)
    return (done.stdout + done.stderr).strip()


class Serial:
    """The serial port, as Proxmox's xterm.js has it."""

    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(str(vm.WORK / "serial.sock"))
        self.s.settimeout(0.3)

    def says(self, wanted: str, seconds: float = 20) -> str:
        text, end = "", time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                text += self.s.recv(65536).decode("utf-8", "replace")
            except TimeoutError:
                pass
            if re.search(wanted, text):
                break
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)

    def types(self, line: str) -> None:
        self.s.sendall(line.encode() + b"\r")

    def signs_in(self, name: str, password: str) -> str:
        self.types("")
        first = self.says(r"login: ")
        self.types(name)
        self.says(r"assword: ")
        self.types(password)
        return first + self.says(r"\$ $|# $|incorrect|login: ", 25)


def picture(file: Path) -> tuple[int, int, int]:
    """Its size, and how many colours a small copy of it has."""
    done = subprocess.run(["ffmpeg", "-v", "error", "-i", file, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", file], capture_output=True, text=True, check=True).stdout
    width, height = map(int, size.strip().split(",")[:2])
    return width, height, len({done[at:at + 3] for at in range(0, len(done), 3 * 97)})


def consoles() -> None:
    OUT.mkdir(exist_ok=True)
    line = Serial()
    said = line.signs_in(OWNER, PASSWORD)
    check("serial console: the owner signs in with the password", "$" in said and "incorrect" not in said, said[-300:])
    line.types("tty; id -un; sudo -k; echo done-$((1+1))")
    said = line.says("done-2")
    check("serial console: it is ttyS0, with the owner's account", "/dev/ttyS0" in said and OWNER in said, said)
    spice, vnc, outside = OUT / "spice.ppm", OUT / "vnc.jpg", OUT / "qemu.png"
    a = subprocess.Popen(["timeout", "40", "spicy-screenshot", "-h", "127.0.0.1", "-p", "5930", "-o", spice], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    b = subprocess.Popen(["timeout", "40", "vncsnapshot", "-quiet", "-allowblank", "127.0.0.1:7", vnc], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    line.types("echo still-$((2+2))")
    check("serial console: it answers while SPICE and VNC are open", "still-4" in line.says("still-4"))
    said = {"SPICE": a.communicate()[0], "VNC": b.communicate()[0]}
    vm.qmp("screendump", filename=str(outside.resolve()), format="png")
    for name, file in (("SPICE", spice), ("VNC", vnc)):
        try:
            width, height, colours = picture(file)
            check(f"{name} shows the desktop", (width, height) == (1280, 800) and colours > 20, f"{width} x {height}, {colours} colours")
        except (OSError, subprocess.CalledProcessError, ValueError) as error:
            check(f"{name} shows the desktop", False, f"{error} {said[name][-300:]}")
    check("nothing shares the clipboard or changes the screen's size", "not-there" in inside(
        "dpkg -s spice-vdagent >/dev/null 2>&1 || echo not-there"), inside("ls -l /dev/virtio-ports/"))  # fmt: skip
    line.types("exit")
    said = line.says("login: ")
    check("serial console: after 'exit' it asks for a name again", "login: " in said, said[-200:])
    said = line.signs_in("user", "user")
    check("serial console: the AI's account does not exist here", "incorrect" in said, said[-200:])


def agent(command: str, seconds: float = 30, **arguments):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(seconds)
        s.connect(str(vm.WORK / "agent.sock"))
        lines = s.makefile("rwb")
        lines.write(json.dumps({"execute": command, **({"arguments": arguments} if arguments else {})}).encode() + b"\n")
        lines.flush()
        return json.loads(lines.readline())


def backup() -> None:
    print(inside("DEBIAN_FRONTEND=noninteractive apt-get install -y -q qemu-guest-agent 2>&1 | tail -3; systemctl start qemu-guest-agent; findmnt -rno TARGET,FSTYPE | grep -E 'ext4|vfat'", 180))
    time.sleep(2)
    before = inside("cat /sys/block/nbd0/stat; systemctl is-active ph-box")
    check("the AI's computer is on, with its disk", "active" in before, before)
    began = time.monotonic()
    said = agent("guest-fsfreeze-freeze", 90)
    check("the guest agent brings every disk of the VM to rest, the AI's too", said.get("return", 0) >= 2, f"{said} after {time.monotonic() - began:.1f} s")
    time.sleep(3)
    check("it says that they rest", agent("guest-fsfreeze-status").get("return") == "frozen")
    said = agent("guest-fsfreeze-thaw", 60)
    check("and that they go on", said.get("return", 0) >= 2, said)
    after = inside("systemctl is-active ph-box ph-app ph-machine; touch /root/written && echo written; journalctl -k -b --no-pager | grep -ciE 'nbd.*(error|timed out)|EXT4-fs error'", 60)
    check("the run and the AI's computer were not harmed", after.split() == ["active"] * 3 + ["written", "0"], after)


if __name__ == "__main__":
    {"consoles": consoles, "backup": backup}[sys.argv[1]]()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
