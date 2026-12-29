"""A real virtual machine for the tests, put together as Proxmox puts one together: SeaBIOS, a
SCSI disk with discard, a qxl display with SPICE and VNC, a tablet, and a serial port on a socket.
KVM does the work. It is QEMU, not Proxmox: nothing here says that Proxmox itself was tested.

    vm.py base <netinst.iso>      install Debian 13 on base.qcow2, unattended
    vm.py boot | off | wait | cut  a copy-on-write disk over base.qcow2; it keeps running
    vm.py snapshot | back         while it is off: keep its disks as they are, and put that back
    vm.py restored                while it is off: every disk is a new file with the same content, as from a backup

VM_EXTRA=behind or front gives it a second disk, which the system finds after or before the first one. VM_BUS=virtio
connects the first one in another way. Both change the numbers that the system gives its disks.
    vm.py run <command>           as root in it
    vm.py put <file> <to> | get <file> <to>
    vm.py shot <file.png>         the screen as QEMU sees it, from outside
"""

import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("VM_WORK", "/tmp/vm"))
PORT = 10022
KEY = WORK / "key"
SSH = ["-i", str(KEY), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
       "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5"]  # fmt: skip


def disks() -> list[Path]:
    return [disk for name in ("test", "extra") if (disk := WORK / f"{name}.qcow2").exists()]


def machine(disk: Path, *more: str) -> list[str]:
    extra, front = [], os.environ.get("VM_EXTRA") == "front"
    if os.environ.get("VM_EXTRA"):
        if not (second := WORK / "extra.qcow2").exists():
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", second, "60G"], check=True)
        extra = ["-drive", f"file={second},if=none,id=drive-scsi1,format=qcow2,discard=on,cache=unsafe",
                 "-device", f"scsi-hd,bus=scsihw0.0,drive=drive-scsi1,scsi-id={0 if front else 1}"]  # fmt: skip
    own = f"scsi-hd,bus=scsihw0.0,scsi-id={1 if front else 0}"
    if os.environ.get("VM_BUS") == "virtio":
        own = "virtio-blk-pci,addr=0x10"  # (behind everything, so the network card keeps its place)
    return [
        "qemu-system-x86_64", "-machine", "pc,accel=kvm", "-cpu", "host", "-smp", "4", "-m",
        os.environ.get("VM_MEMORY", "8192"), "-nodefaults", "-rtc", "base=utc",
        "-device", "virtio-scsi-pci,id=scsihw0",
        "-drive", f"file={disk},if=none,id=drive-scsi0,format=qcow2,discard=on,cache=unsafe",
        "-device", f"{own},drive=drive-scsi0,bootindex=100",
        "-device", "piix3-usb-uhci,id=uhci", "-device", "usb-tablet,id=tablet,bus=uhci.0,port=1",
        "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{PORT}-:22",
        "-device", "virtio-net-pci,netdev=net0",
        "-qmp", f"unix:{WORK}/qmp.sock,server=on,wait=off",
        *extra,
        *more,
    ]  # fmt: skip


def screens() -> list[str]:
    """Proxmox: Display SPICE (qxl) and a serial port, both at once, and noVNC's VNC beside them."""
    return [
        "-vga", "qxl", "-vnc", "127.0.0.1:7",
        "-spice", "port=5930,addr=127.0.0.1,disable-ticketing=on",
        "-device", "virtio-serial-pci,id=spice", "-chardev", "spicevmc,id=vdagent,name=vdagent",
        "-device", "virtserialport,chardev=vdagent,name=com.redhat.spice.0",
        "-chardev", f"socket,id=qga0,path={WORK}/agent.sock,server=on,wait=off",
        "-device", "virtserialport,chardev=qga0,name=org.qemu.guest_agent.0",
        "-chardev", f"socket,id=serial0,path={WORK}/serial.sock,server=on,wait=off,logfile={WORK}/serial.log",
        "-device", "isa-serial,chardev=serial0",
    ]  # fmt: skip


def base(iso: Path) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    if not KEY.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", KEY], check=True)
    out = WORK / "iso"
    out.mkdir(exist_ok=True)
    subprocess.run(["bsdtar", "-C", out, "-xf", iso, "install.amd/vmlinuz", "install.amd/initrd.gz"], check=True)
    extra = WORK / "extra"
    shutil.rmtree(extra, ignore_errors=True)
    extra.mkdir()
    shutil.copy(HERE / "base.cfg", extra / "preseed.cfg")
    shutil.copy(f"{KEY}.pub", extra / "test_key.pub")
    packed = subprocess.run("find . | cpio -o -H newc --quiet | gzip", shell=True, cwd=extra,
                            capture_output=True, check=True).stdout  # fmt: skip
    initrd = WORK / "initrd.gz"
    initrd.write_bytes((out / "install.amd" / "initrd.gz").read_bytes() + packed)
    disk = WORK / "base.new.qcow2"
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "40G"], check=True)
    line = ("auto=true priority=critical preseed/file=/preseed.cfg locale=en_US.UTF-8 keymap=us "
            "DEBIAN_FRONTEND=text console=tty0")
    more = ["-vga", "std", "-display", "none", "-no-reboot", "-serial", f"file:{WORK}/install.log",
            "-kernel", str(out / "install.amd" / "vmlinuz"), "-initrd", str(initrd), "-append", line,
            "-drive", f"file={iso},media=cdrom,readonly=on,if=ide"]  # fmt: skip
    subprocess.run(machine(disk, *more), check=True, timeout=2400)
    disk.rename(WORK / "base.qcow2")


def boot(fresh: bool = True) -> None:
    disk = WORK / "test.qcow2"
    if fresh:
        disk.unlink(missing_ok=True)
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b",
                        WORK / "base.qcow2", disk], check=True)  # fmt: skip
    log = (WORK / "qemu.log").open("ab")
    process = subprocess.Popen(machine(disk, *screens(), "-display", "none"), stdout=log, stderr=log,
                               stdin=subprocess.DEVNULL, start_new_session=True)  # fmt: skip
    (WORK / "pid").write_text(str(process.pid))
    wait()


def wait(seconds: int = 180) -> None:
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if subprocess.run(["ssh", *SSH, "-p", str(PORT), "root@127.0.0.1", "true"],
                          capture_output=True).returncode == 0:  # fmt: skip
            return
        time.sleep(1)
    raise SystemExit("the test machine did not answer")


def run(*words: str, check: bool = True) -> int:
    line = words[0] if len(words) == 1 else shlex.join(words)
    code = subprocess.run(["ssh", *SSH, "-p", str(PORT), "root@127.0.0.1", line]).returncode
    if check and code:
        raise SystemExit(code)
    return code


def copy(source: str, target: str) -> None:
    subprocess.run(["scp", "-q", "-r", *SSH, "-P", str(PORT), source, target], check=True)


def qmp(command: str, **arguments):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"{WORK}/qmp.sock")
        lines = s.makefile("rwb")
        lines.readline()
        for each, more in (("qmp_capabilities", {}), (command, arguments)):
            lines.write(json.dumps({"execute": each, **({"arguments": more} if more else {})}).encode() + b"\n")
            lines.flush()
            while not {"return", "error"} & (said := json.loads(lines.readline())).keys():
                pass
        return said


def off() -> None:
    qmp("system_powerdown")
    pid = int((WORK / "pid").read_text())
    began, said = time.monotonic(), 0
    print("shutting down ...", flush=True)
    while time.monotonic() - began < 400:
        if time.monotonic() - began > 45 * (said + 1):
            said += 1
            print(f"---- still on after {time.monotonic() - began:.0f} s; its serial port:")
            print((WORK / "serial.log").read_text("utf-8", "replace")[-2500:], flush=True)
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
            return
        time.sleep(1)
    raise SystemExit("the test machine did not go off")


def cut() -> None:
    """The power goes."""
    pid = int((WORK / "pid").read_text())
    os.kill(pid, 9)
    time.sleep(2)


def main(argv: list[str]) -> None:
    match argv:
        case ["cut"]:
            cut()
        case ["base", iso]:
            base(Path(iso))
        case ["boot"]:
            boot()
        case ["again"]:
            boot(fresh=False)
        case ["snapshot"]:
            for disk in disks():
                subprocess.run(["qemu-img", "snapshot", "-c", "kept", disk], check=True)
        case ["back"]:
            for disk in disks():
                if (was := disk.with_suffix(".was")).exists():
                    was.replace(disk)
                subprocess.run(["qemu-img", "snapshot", "-a", "kept", disk], check=True)
        case ["restored"]:
            for disk in disks():
                new = disk.with_suffix(".new")
                subprocess.run(["qemu-img", "convert", "-O", "qcow2", disk, new], check=True)
                disk.replace(disk.with_suffix(".was"))  # (with what `snapshot` kept in it)
                new.replace(disk)
        case ["wait"]:
            wait()
        case ["off"]:
            off()
        case ["run", *words]:
            sys.exit(run(*words, check=False))
        case ["put", source, target]:
            copy(source, f"root@127.0.0.1:{target}")
        case ["get", source, target]:
            copy(f"root@127.0.0.1:{source}", target)
        case ["small", file]:
            done = subprocess.run(["ffmpeg", "-v", "error", "-i", file, "-vf", "scale=800:-1", "-q:v", "6", "-f", "mjpeg", "-"],
                                  capture_output=True, check=True)  # fmt: skip
            sys.stdout.buffer.write(done.stdout)
        case ["shot", file]:
            print(qmp("screendump", filename=str(Path(file).resolve()), format="png"))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
