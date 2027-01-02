"""A real Proxmox VE 9 for the tests: installed from Proxmox's own ISO, unattended, in a virtual machine of the test
machine. VMs that the installer makes there run in it (a VM in a VM).

    pve.py install      make pve.qcow2
    pve.py boot | off
    pve.py run <command>            as root on Proxmox
    pve.py put <file> <to> | get <file> <to>
"""

import os
import re
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WORK = Path(os.environ.get("PVE_WORK", "/mnt/pve"))
PORT = 10122
KEY = WORK / "key"
SSH = ["-i", str(KEY), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
       "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5"]  # fmt: skip
NODE = "PVE-Node1"  # (with capitals, as many people name theirs)
ISOS = "https://enterprise.proxmox.com/iso/"
ANSWER = """[global]
keyboard = "en-us"
country = "us"
fqdn = "PVE-Node1.made-up.internal"
mailto = "root@made-up.internal"
timezone = "America/New_York"
root-password = "for-the-tests-only"
root-ssh-keys = ["{key}"]
reboot-mode = "power-off"

[network]
source = "from-dhcp"

[disk-setup]
filesystem = "ext4"
lvm.swapsize = 0
lvm.maxroot = 20
disk-list = ["sda"]
"""
PREPARE = """set -e
apt-get update -q; apt-get install -y -q ca-certificates curl xorriso
curl -fsSLo /usr/share/keyrings/proxmox.gpg https://enterprise.proxmox.com/debian/proxmox-archive-keyring-trixie.gpg
echo 'deb [signed-by=/usr/share/keyrings/proxmox.gpg] http://download.proxmox.com/debian/pve trixie pve-no-subscription' > /etc/apt/sources.list.d/pve.list
apt-get update -q; apt-get install -y -q proxmox-auto-install-assistant
proxmox-auto-install-assistant validate-answer /w/answer.toml
proxmox-auto-install-assistant prepare-iso /w/pve.iso --fetch-from iso --answer-file /w/answer.toml --output /w/auto.iso
"""


def machine(*more: str, net: str = "") -> list[str]:
    return ["qemu-system-x86_64", "-machine", "q35,accel=kvm", "-cpu", "host", "-smp", str(os.cpu_count()), "-m",
            os.environ.get("PVE_MEMORY", "12000"), "-nodefaults", "-display", "none", "-vga", "std", "-vnc", "127.0.0.1:9",
            "-device", "virtio-scsi-pci,id=scsi",
            "-drive", f"file={WORK}/pve.qcow2,if=none,id=a,format=qcow2,discard=on,cache=unsafe", "-device", "scsi-hd,drive=a,bootindex=1",
            "-netdev", f"user,id=n,hostfwd=tcp:127.0.0.1:{PORT}-10.0.2.15:22{net}",
            "-device", "virtio-net-pci,netdev=n", "-serial", f"file:{WORK}/serial.log",
            "-monitor", f"unix:{WORK}/monitor.sock,server=on,wait=off", *more]  # fmt: skip


def install() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    if not KEY.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", KEY], check=True)
    page = urllib.request.urlopen(ISOS).read().decode()
    which = min if os.environ.get("PVE_ISO") == "oldest" else max  # (the first and the last of Proxmox VE 9 that are still there)
    newest = which(set(re.findall(r"proxmox-ve_9\.\d+-\d+\.iso", page)), key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
    print("Proxmox's ISO:", newest, flush=True)
    subprocess.run(["curl", "-fsSL", "-o", WORK / "pve.iso", ISOS + newest], check=True)
    sums = urllib.request.urlopen(ISOS + "SHA256SUMS").read().decode()
    want = next(line.split()[0] for line in sums.splitlines() if line.endswith(newest))
    got = subprocess.run(["sha256sum", WORK / "pve.iso"], capture_output=True, text=True, check=True).stdout.split()[0]
    assert want == got, "the ISO's checksum is wrong"
    (WORK / "answer.toml").write_text(ANSWER.format(key=Path(f"{KEY}.pub").read_text().strip()))
    subprocess.run(["docker", "run", "--rm", "-v", f"{WORK}:/w", "debian:trixie", "bash", "-c", PREPARE], check=True)
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", WORK / "pve.qcow2", "110G"], check=True)
    began = time.monotonic()
    subprocess.run(machine("-no-reboot", "-drive", f"file={WORK}/auto.iso,media=cdrom,readonly=on,if=none,id=cd", "-device",
                           "ide-cd,drive=cd,bootindex=0"), check=True, timeout=2400)  # fmt: skip
    print(f"installed in {time.monotonic() - began:.0f} s", flush=True)
    for name in ("pve.iso", "auto.iso"):
        subprocess.run(["sudo", "rm", "-f", WORK / name], check=True)
    boot()  # (what its kernel says goes to a file here from now on)
    run("sed -i 's/^GRUB_CMDLINE_LINUX=.*/GRUB_CMDLINE_LINUX=\"console=tty0 console=ttyS0,115200\"/' /etc/default/grub && update-grub && sync; systemctl poweroff")
    while subprocess.run(["pgrep", "-f", "qemu-system-x86_64.*pve.qcow2"], capture_output=True).returncode == 0:
        time.sleep(2)
    (WORK / "second.qcow2").unlink()


def boot() -> None:
    second = WORK / "second.qcow2"
    if not second.exists():
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", second, "200G"], check=True)
    log = (WORK / "qemu.log").open("ab")
    subprocess.Popen(machine("-drive", f"file={second},if=none,id=b,format=qcow2,discard=on,cache=unsafe", "-device", "scsi-hd,drive=b,serial=second",
                             # (Proxmox keeps the address of its installation, so this small network gives its VMs others)
                             net=",dhcpstart=10.0.2.50"),
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)  # fmt: skip
    until = time.monotonic() + 400
    while time.monotonic() < until:
        if run("systemctl is-active pveproxy pvedaemon pvestatd >/dev/null && pvesh get /version >/dev/null", quiet=True) == 0:
            return
        time.sleep(3)
    print((WORK / "serial.log").read_text("utf-8", "replace")[-3000:], (WORK / "qemu.log").read_text())
    raise SystemExit("Proxmox did not start")


def run(*words: str, quiet: bool = False) -> int:
    line = words[0] if len(words) == 1 else shlex.join(words)
    return subprocess.run(["ssh", *SSH, "-p", str(PORT), "root@127.0.0.1", line], capture_output=quiet).returncode


def out(line: str, timeout: float = 600) -> str:
    done = subprocess.run(["ssh", *SSH, "-p", str(PORT), "root@127.0.0.1", line], capture_output=True, text=True, timeout=timeout)
    return (done.stdout + done.stderr).strip()


def copy(source: str, target: str) -> None:
    subprocess.run(["scp", "-q", "-r", *SSH, "-P", str(PORT), source, target], check=True)


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["install"]:
            install()
        case ["boot"]:
            boot()
        case ["off"]:
            run("poweroff")
        case ["run", *words]:
            sys.exit(run(*words))
        case ["put", source, target]:
            copy(source, f"root@127.0.0.1:{target}")
        case ["get", source, target]:
            copy(f"root@127.0.0.1:{source}", target)
        case _:
            raise SystemExit(__doc__)
