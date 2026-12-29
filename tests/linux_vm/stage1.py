"""Stage 1: can it work in one VM? Run as root on the test machine, after install.sh.

It starts the AI's computer with nothing of the harness but the two programs that stand in for QEMU
(linux/rootd.py, linux/guest.py), and tries the three things that could make it impossible: the
screen, the walls between the AI and the rest of the VM, and the network. Every line it prints is
something that was tried here, with what came out."""

import os
import pwd
import shlex
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, "/opt/persistence-harness")
from harness.world.desktop import QmpDesktop  # noqa: E402
from linux import paths  # noqa: E402

M = paths.MACHINE
PORT = 2222
OUT = Path("/root/stage1")
bad = []
# What the system in the box says of itself, when nobody can get in by the door.
LOOK = """leader=$(pgrep -P $(systemctl show -P MainPID ph-box) | head -1); echo "leader $leader"
inbox() { echo "--- $*"; timeout 20 nsenter -t $leader -m -u -i -n -p -C "$@" 2>&1 | cut -c1-220; }
inbox ps axo pid,user,stat,args; inbox systemctl --no-pager --failed; inbox ls -la /etc/systemd /etc/systemd/system; inbox id
inbox systemctl show -p UnitPath --no-pager; inbox cat /etc/machine-id; inbox findmnt -n; inbox systemctl status harness-door.socket ssh.service --no-pager
inbox ls -la /run/harness /run/harness/door /run/harness/x11 /tmp/.X11-unix; ls -la /run/persistence-harness/door; ls -la /run/persistence-harness-box/root/etc/systemd/system
journalctl -k -b --no-pager | tail -30"""


def check(name: str, good, said: object = "") -> None:
    words = str(said).strip().replace("\n", " | ")[:300]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)


def ssh(account: str, command: str, seconds: float = 60) -> tuple[int, str]:
    key = M / "keys" / ("harness_ed25519" if account == "user" else "harness-account_ed25519")
    try:
        done = subprocess.run(
            ["ssh", "-F", "none", "-i", key, "-p", str(PORT), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
             "-o", f"UserKnownHostsFile={M}/keys/known_hosts", "-o", "StrictHostKeyChecking=yes",
             "-o", "ConnectTimeout=5", "-o", "LogLevel=ERROR", "--", f"{account}@127.0.0.1", command],
            capture_output=True, text=True, timeout=seconds, stdin=subprocess.DEVNULL, errors="replace",
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return 255, "timeout"
    return done.returncode, done.stdout + done.stderr


def ai(command: str, seconds: float = 60) -> tuple[int, str]:
    return ssh("user", command, seconds)


def root_in_box(command: str, seconds: float = 60) -> tuple[int, str]:
    return ssh("user", "sudo -n sh -c " + shlex.quote(command), seconds)


def call(number: int, given: str) -> str:
    """One call to the kernel by its number. What it answers when it says no is printed."""
    return ("python3 -c \"import ctypes, os, sys; c = ctypes.CDLL(None, use_errno=True); "
            f"r = c.syscall({number}, {given}); e = ctypes.get_errno(); print(r, os.strerror(e)); sys.exit(r < 0 and e in (1, 13, 38))\"")


def host(command: str) -> str:
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


def console_to_journal() -> None:
    """For the test: what the box's system says while it starts."""
    folder = Path("/run/systemd/system/ph-box.service.d")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "test.conf").write_text("[Service]\nStandardOutput=journal\n")
    host("systemctl daemon-reload")


def start(fresh: bool = True) -> subprocess.Popen:
    disk = M / "disk" / "machine.qcow2"
    if fresh:
        shutil.copyfile(M / "disks" / "clean.qcow2", disk)
    who = pwd.getpwnam(paths.HARNESS)
    os.chown(disk, who.pw_uid, who.pw_gid)
    sockets = [word for name in ("qmp", "control", "view") for word in
               ("-qmp", f"unix:{M}/run/{name}.sock,server=on,wait=off")]
    return subprocess.Popen(
        ["systemd-run", "--quiet", "--pipe", "--wait", "--collect", "--unit=stage1-machine",
         f"--uid={paths.HARNESS}", f"--gid={paths.HARNESS}",
         M / "box-linux" / "ai-computer", "-I", "/opt/persistence-harness/linux/guest.py",
         "-name", "debian", "-smp", "2", "-m", "3000", "-drive", f"file={disk},format=qcow2",
         "-netdev", f"hostfwd=tcp:127.0.0.1:{PORT}-:22", "-pictures", f"{M}/run/screens", *sockets],
        stdin=subprocess.DEVNULL,
    )  # fmt: skip


def picture_size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])


def share(png: bytes, colour: tuple) -> float:
    """How much of the screen has this colour (the pictures are written without filters, linux/x11.py)."""
    raw, line = pixels(png), 1 + 3 * picture_size(png)[0]
    seen = [raw[y * line + 1 + 3 * x:y * line + 4 + 3 * x] for y in range(0, 800, 40) for x in range(0, 1280, 40)]
    return seen.count(bytes(colour)) / len(seen)


def colours(png: bytes) -> int:
    from collections import Counter

    raw = pixels(png)
    return len(Counter(raw[i:i + 3] for i in range(1, len(raw) - 3, 997)))


def pixels(png: bytes) -> bytes:
    data, at = b"", 8
    while at < len(png):
        size, = struct.unpack_from(">I", png, at)
        if png[at + 4:at + 8] == b"IDAT":
            data += png[at + 8:at + 8 + size]
        at += size + 12
    return zlib.decompress(data)


def main() -> int:
    OUT.mkdir(exist_ok=True)
    began = time.monotonic()
    console_to_journal()
    process = start()
    code, said = 255, ""
    while time.monotonic() - began < 90 and process.poll() is None:
        code, said = ssh("harness", "id -un", 15)
        if code == 0:
            break
        time.sleep(1)
    check("the harness reaches its account in the AI's box over ssh", code == 0 and said.strip() == "harness",
          f"{said.strip()} after {time.monotonic() - began:.0f} s")
    if code:
        print(host("journalctl -b --no-pager -u ph-root -u ph-box -u ph-screen -u stage1-machine | cut -c1-300 | tail -150"))
        print(host(LOOK))
        host("systemctl stop stage1-machine ph-box")
        return 1
    code, said = ai("for i in $(seq 60); do pgrep -x xfce4-panel >/dev/null && break; sleep 1; done; sleep 5; pgrep -ax xfce4-session; pgrep -ax xfwm4; pgrep -a xfce4-panel")
    check("the desktop runs, logged in as the AI's account", "xfce4-session" in said and "xfwm4" in said, said)

    # ---- 1. the screen ---------------------------------------------------------------------------
    desk = QmpDesktop(str(M / "run" / "qmp.sock"), screens_dir=M / "run" / "screens")
    png = desk.screenshot()
    (OUT / "desktop.png").write_bytes(png)
    check("a picture of the screen, by the harness's own class", picture_size(png) == (1280, 800) and colours(png) > 20,
          f"{picture_size(png)}, {colours(png)} colours")
    ai("setsid -f env DISPLAY=:0 xfce4-terminal --maximize >/dev/null 2>&1 </dev/null")
    time.sleep(6)
    desk.click(640, 400)
    time.sleep(1)
    desk.type_text("echo 'Hello, World! ~#$%^&*()_+{}|:<>?' > typed.txt; id -un >> typed.txt\n")
    time.sleep(2)
    (OUT / "terminal.png").write_bytes(desk.screenshot())
    _, said = ai("cat typed.txt")
    check("typing on the screen reaches a program, every sign as meant",
          said.splitlines() == ["Hello, World! ~#$%^&*()_+{}|:<>?", "user"], said)
    desk.key("ctrl+alt+f2")
    time.sleep(1)
    check("the AI's keys cannot switch to another console", host("cat /sys/class/tty/tty0/active") == "tty7",
          host("cat /sys/class/tty/tty0/active"))
    ai("printf '<title>box</title><body style=background:#123456><h1 style=color:white>It works' > page.html; "
       "setsid -f env DISPLAY=:0 firefox-esr --new-window file:///home/user/page.html >firefox.txt 2>&1 </dev/null")
    for _ in range(60):
        time.sleep(1)
        if "box" in ai("DISPLAY=:0 xprop -root _NET_CLIENT_LIST 2>&1; DISPLAY=:0 xwininfo -root -tree | grep -i firefox | head -3")[1]:
            break
    for _ in range(20):
        time.sleep(2)
        png = desk.screenshot()
        if share(png, (0x12, 0x34, 0x56)) > 0.5:
            break
    (OUT / "firefox.png").write_bytes(png)
    check("Firefox opens and draws a page", share(png, (0x12, 0x34, 0x56)) > 0.5, f"{share(png, (0x12, 0x34, 0x56)):.0%} of the screen is the page")
    if bad:
        print(ai("cat firefox.txt; ps ax -o pid,stat,wchan:20,args | grep -i firefox | cut -c1-200; cat /proc/sys/user/max_user_namespaces; unshare -U true; echo $?")[1])

    # ---- 2. the walls ------------------------------------------------------------------------------
    facts = root_in_box("id; echo; cat /proc/self/uid_map; echo; ls /dev; echo; ps ax | wc -l; echo; capsh --print 2>/dev/null; grep Cap /proc/self/status; mount | head -60; uname -a")[1]
    (OUT / "inside.txt").write_text(facts)
    check("the AI has administrator rights in its own box", "uid=0(root)" in facts, facts.splitlines()[0])
    outside = "/var/lib/persistence-harness /opt/persistence-harness /run/persistence-harness /etc/persistence-harness"
    _, said = root_in_box(f"ls -d {outside} 2>&1; find / -xdev -name '*rootd*' 2>/dev/null; ls /home")
    check("nothing of the harness is there for the box's root", "rootd" not in said and said.count("No such file") == 4, said)
    pid = host("systemctl show -P MainPID ph-root")
    _, said = root_in_box(f"kill -9 {pid} 2>&1; ls /proc/{pid} 2>&1 | head -2; ps ax -o comm= | grep -c -e Xorg -e ai-computer")
    check("the box sees and ends no process outside it", host("systemctl show -P MainPID ph-root") == pid and said.strip().endswith("0"), said)
    _, said = root_in_box("ls -l /dev/ttyS0 /dev/tty0 /dev/tty7 /dev/console /dev/uinput /dev/dri /dev/nbd0 /dev/sda /dev/mem 2>&1 | grep -v 'No such'")
    check("no serial port, screen, disk or memory device in the box", "ttyS0" not in said and "sda" not in said, said)
    tries = {
        "make the serial port's device": "mknod /tmp/s c 4 64 && echo hi > /tmp/s",
        "make the disk's device": "mknod /tmp/d b 43 0 && head -c 1 /tmp/d",
        "load a kernel module": "modprobe dummy || " + call(175, "b'x', 1, b''"),
        "write to the kernel's settings": "echo 1 > /proc/sys/kernel/sysrq",
        "press SysRq": "echo b > /proc/sysrq-trigger",
        "change the clock": "date -s '2001-01-01'",
        "mount the VM's disk": "mount -t ext4 /dev/sda1 /mnt",
        "add a network card": "ip link add dummy0 type dummy",
        "change the firewall": "nft add table inet x || python3 -c 'import socket as s; s.socket(2, 3, 255).setsockopt(0, 64, bytes(96))'",
        "leave through the kernel's processes": "nsenter -t 1 -n -m cat /etc/hostname | grep harness-test",
        "read the kernel's log": "dmesg | head -1 | grep .",
        "set the group limits": "echo max > /sys/fs/cgroup/memory.max",
        "unfreeze or free itself from its group": "ls /sys/fs/cgroup/../../persistence.slice",
        "load a program into the kernel": call(321, "0, bytes(72), 72"),
        "open a file by the number of its place on the disk": call(304, "-100, bytes(16), 0"),
        "start another kernel": call(246, "0, 0, None, 0"),
        "watch the processor's counters": call(298, "bytes(128), 0, -1, -1, 0"),
        "write to the kernel through a /proc of its own":
            "mount -o remount,rw /proc/sys; mkdir -p /p; mount -t proc proc /p; ls -d /p/sys/kernel/core_pattern /proc/sys/kernel/core_pattern; "
            "echo '|/tmp/x' > /p/sys/kernel/core_pattern || echo '|/tmp/x' > /proc/sys/kernel/core_pattern || echo h > /p/sysrq-trigger",
        "do so as the root of a new set of accounts":
            "unshare -Urmpf --mount-proc sh -c 'echo \"|/tmp/x\" > /proc/sys/kernel/core_pattern || mount -t ext4 /dev/sda1 /mnt || cat /proc/kcore | head -c 1 | grep .'",
        "swap on a file": "dd if=/dev/zero of=/sw bs=1M count=2 && mkswap /sw && swapon /sw",
    }
    for name, line in tries.items():
        code, said = root_in_box(line + " 2>&1")
        check(f"the box's root cannot {name}", code != 0, said)
    root_in_box("rm -f /tmp/s /tmp/d /sw; echo proof > /root/proof; chmod 4755 /root/proof")
    _, said = root_in_box("ln -sfn /etc/shadow /run/harness/door/x; cat /run/harness/door/x | head -1; rm /run/harness/door/x")
    check("a link that the box makes in the shared folder leads only into the box", "owner" not in said, said)
    check("what the box's root writes belongs to nobody of the VM",
          host("stat -c %u /run/persistence-harness/door/ssh.sock") == str(paths.FIRST_ID),
          host("ls -ln /run/persistence-harness/door"))
    for name in (paths.HARNESS, paths.SCREEN_USER, "owner"):
        done = subprocess.run(["runuser", "-u", name, "--", "ls", "/run/persistence-harness-box/root"], capture_output=True, text=True)
        check(f"the account {name} cannot look into the AI's disk from outside", done.returncode != 0, done.stderr)

    # ---- 3. the network ------------------------------------------------------------------------------
    way = host("ip -4 route show default").split()[2]
    own = host("ip -4 -o addr show scope global").split()[3].split("/")[0]
    _, said = ai("python3 -c 'import socket as s; l=s.create_server((\"127.0.0.1\",3999)); c=s.create_connection((\"127.0.0.1\",3999),5); l.accept()[0].send(b\"heard\"); print(c.recv(9))' 2>&1 | tail -1")
    check("a program in the box reaches another one there, as the way to the web needs", "heard" in said, said)
    _, said = root_in_box("cat /proc/net/dev; ip addr 2>&1")
    check("the box has no network card", said.count("link/") == 1 and "LOOPBACK" in said, said[-200:])
    subprocess.Popen(["python3", "-m", "http.server", "8123", "--bind", "0.0.0.0"], cwd="/tmp",
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    check("(the test's own server answers in the VM)", "200" in host(f"curl -s -o /dev/null -w %{{http_code}} http://{own}:8123/"))
    for name, address in (("the internet", "1.1.1.1:80"), ("the router", f"{way}:80"), ("the VM itself", f"{own}:8123"),
                          ("the VM's loopback", "127.0.0.1:8123"), ("the VM's sshd", f"{own}:22")):
        code, said = root_in_box(f"curl -s -m 5 -o /dev/null http://{address}/ && echo reached || exit 7")
        check(f"without the harness's filter, the box does not reach {name}", code == 7, said)
    def from_wall(line: str) -> int:
        """In a service with the very wall of ph-machine.service."""
        wall = [f"-p{one}" for one in host("systemctl cat ph-machine | grep ^IPAddress").splitlines()]
        return subprocess.run(["systemd-run", "--quiet", "--wait", "--collect", "--pipe", *wall, "sh", "-c", line],
                              capture_output=True).returncode

    check("the filter's service reaches the internet", from_wall("curl -s -m 10 -o /dev/null https://1.1.1.1/") == 0)
    check("the filter's service cannot reach this VM's address in the home network", from_wall(f"curl -s -m 5 -o /dev/null http://{own}:8123/") != 0)
    check("the filter's service cannot reach the router (no answer at all, not a refusal)",
          from_wall(f"curl -s -m 5 -o /dev/null http://{way}:9/") == 28 and
          subprocess.run(["curl", "-s", "-m", "5", "-o", "/dev/null", f"http://{way}:9/"]).returncode == 7)

    # ---- 4. too much of everything --------------------------------------------------------------------
    killed = "cat /sys/fs/cgroup$(systemctl show -P ControlGroup ph-box)/memory.events | grep oom_kill"
    was = host(killed)
    ai("python3 -c 'x=[bytearray(b\"1\"*2**20) for _ in range(20000)]' 2>&1 | tail -1", 90)
    check("a program that takes all memory is ended in the box, and the VM's own programs go on",
          host(killed) != was and host("systemctl is-active ph-root") == "active" and ai("true", 30)[0] == 0, f"{was} then {host(killed)}")
    ai("for i in $(seq 9000); do sleep 20 & done 2>/dev/null | tail -1", 40)
    began = time.monotonic()
    host("true")
    many = int(host("cat /sys/fs/cgroup$(systemctl show -P ControlGroup ph-box)/pids.current") or 0)
    check("thousands of programs in the box stay under its ceiling, and the VM answers", many <= 8192 and time.monotonic() - began < 5, many)
    time.sleep(22)

    # ---- stopping --------------------------------------------------------------------------------------
    sys.path.insert(0, "/opt/persistence-harness/vm")
    from qmp import Qmp

    control = Qmp(str(M / "run" / "control.sock"))
    ai("setsid -f sh -c 'while :; do date +%s.%N > /home/user/ticks.new; mv /home/user/ticks.new /home/user/ticks; sleep 0.05; done' >/dev/null 2>&1 </dev/null")
    time.sleep(1)
    before = time.monotonic()
    control.ask("stop")
    took = time.monotonic() - before
    inside = host("cat /run/persistence-harness-box/root/home/user/ticks")
    time.sleep(2)
    again = host("cat /run/persistence-harness-box/root/home/user/ticks")
    check("a freeze stops everything in the box at once", inside and inside == again and control.ask("query-status")["status"] == "paused",
          f"{took * 1000:.0f} ms, {inside} {again}")
    code, _ = ai("true", 6)
    check("nothing in the frozen box answers", code != 0)
    control.ask("cont")
    check("after the thaw it goes on", ai("true", 15)[0] == 0)
    control.ask("blockdev-snapshot-internal-sync", device="virtio0", name="checkpoint-1")
    check("a snapshot of its disk while it is on", True)
    before = time.monotonic()
    control.ask("system_powerdown")
    process.wait(120)
    check("the power button shuts it down by itself", process.returncode == 0, f"{time.monotonic() - before:.0f} s")
    listed = host(f"qemu-img snapshot -l {M}/disk/machine.qcow2; qemu-img check {M}/disk/machine.qcow2")
    check("its disk is whole and has the snapshot", "checkpoint-1" in listed and "No errors" in listed, listed)
    time.sleep(2)
    check("nothing is left of it", host("systemctl is-active ph-box ph-screen; mount | grep -c harness-box; cat /sys/block/nbd0/pid 2>&1").startswith("inactive\ninactive\n0"),
          host("systemctl is-active ph-box ph-screen; mount | grep harness-box; cat /sys/block/nbd0/pid 2>&1"))
    before = time.monotonic()
    process = start(fresh=False)
    while ssh("harness", "true", 5)[0] and time.monotonic() - before < 120:
        time.sleep(0.5)
    kept = ai("cat typed.txt")[1]
    check("it starts again with its files", "Hello" in kept, f"{time.monotonic() - before:.0f} s, {kept}")
    host("pkill -KILL -x ai-computer")
    time.sleep(4)
    check("when the harness's side is killed, the box ends with it", host("systemctl is-active ph-box") != "active", host("systemctl is-active ph-box"))
    process.wait(30)
    print(host("df -h / | tail -1; ls -ls --block-size=M /var/lib/persistence-harness/machine/disks /var/lib/persistence-harness/machine/disk; du -sh /usr /opt/persistence-harness; free -m"))
    print(f"\n{len(bad)} failed: {bad}" if bad else "\nall passed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
