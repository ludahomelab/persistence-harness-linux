"""Build the system of the AI's box: a fresh Debian 13 in a disk file of its own.

The same packages (vm/build/preseed.cfg) and the same settings (vm/build/setup.sh and
add_harness_account.sh) as the AI's virtual machine on Windows. Only what a virtual machine gets
from its hardware is done another way (linux/box/finish.sh). There is no installer and no disc:
mmdebstrap takes the packages from Debian's own servers and checks Debian's signatures.

    keys/               three new key pairs and known_hosts
    disks/clean.qcow2   the finished disk, compressed. There only when everything went well. Each
                        run gets a copy of it (harness/run_disks.py)

Run by linux/install.py, as root."""

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402

SOURCE = Path(__file__).resolve().parents[1]
BUILD = SOURCE / "vm" / "build"
PAIRS = {
    "harness_ed25519": "harness",
    "harness-account_ed25519": "harness-account",
    "vm_host_ed25519": "vm-host",
}
# What the installer brings on Windows, the boot loader and the screen's server aside: the VM has
# its own kernel and its own screen server.
NOT_IN_A_BOX = re.compile(r"xserver-xorg.*|lightdm.*|ifupdown")
BASE = (
    "init systemd-sysv dbus libpam-systemd libpam-runtime passwd login util-linux e2fsprogs mount "
    "apt apt-utils debian-archive-keyring gpgv tzdata iproute2 kmod cron logrotate vim-tiny "
    "whiptail netbase sensible-utils readline-common"
).split()
SUITE = "trixie"
MIRRORS = (
    f"deb http://deb.debian.org/debian {SUITE} main",
    f"deb http://deb.debian.org/debian {SUITE}-updates main",
    f"deb http://security.debian.org/debian-security {SUITE}-security main",
)
DEVICE = "/dev/nbd1"


class BuildError(Exception):
    """The box was not built. The text says why."""


def tool(*argv, log=None, env=None, ok=(0,), **more) -> str:
    words = [str(one) for one in argv]
    out = log or subprocess.PIPE
    done = subprocess.run(
        words, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, check=False,
        env={**os.environ, "LC_ALL": "C.UTF-8", **(env or {})}, **more,
    )
    said = "" if log else done.stdout.decode(errors="replace")
    if done.returncode not in ok:
        raise BuildError(f"{Path(words[0]).name} ended with {done.returncode}. {said.strip()[-600:]}")
    return said


def packages() -> list[str]:
    """The list in preseed.cfg, so that both versions of the AI's computer stay the same."""
    text = (BUILD / "preseed.cfg").read_text("utf-8").replace("\\\n", " ")
    names = re.search(r"^d-i pkgsel/include string (.*)$", text, re.M)[1].split()
    return [name for name in dict.fromkeys(BASE + names) if not NOT_IN_A_BOX.fullmatch(name)]


def make_keys(keys: Path, port: int) -> None:
    keys.mkdir(mode=0o700)
    for name, comment in PAIRS.items():
        tool("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", keys / name)
    write_known_hosts(keys, port)


def write_known_hosts(keys: Path, port: int) -> None:
    kind, key = (keys / "vm_host_ed25519.pub").read_text("ascii").split()[:2]
    (keys / "known_hosts").write_text(f"[127.0.0.1]:{port} {kind} {key}\n", "ascii")


DOOR_UNITS = ("harness-door.socket", "harness-door@.service", "desktop.service", "getty.target")


@contextlib.contextmanager
def attached(disk: Path, *more: str):
    tool("modprobe", "nbd", "max_part=0")
    tool("qemu-nbd", f"--connect={DEVICE}", "--format=qcow2", "--discard=unmap",
         "--detect-zeroes=unmap", *more, disk)  # fmt: skip
    try:
        tool("udevadm", "settle")
        for _ in range(100):
            if int(Path("/sys/block/nbd1/size").read_text()):
                break
            tool("sleep", "0.1")
        yield DEVICE
    finally:
        tool("qemu-nbd", "--disconnect", DEVICE)
        for _ in range(100):
            if not Path("/sys/block/nbd1/pid").exists():
                break
            tool("sleep", "0.1")


@contextlib.contextmanager
def mounted(device: str, at: Path):
    tool("mount", device, at)
    try:
        yield
    finally:
        tool("umount", "--recursive", at)


def _inside(root: Path, *argv, log, env=None) -> None:
    for name in ("proc", "sys", "dev"):
        tool("mount", "--rbind", "--make-rslave", f"/{name}", root / name)
    try:
        tool("chroot", root, "/usr/bin/env", "-i", "PATH=/usr/sbin:/usr/bin:/sbin:/bin",
             "DEBIAN_FRONTEND=noninteractive", "LC_ALL=C.UTF-8", *(env or ()), *argv, log=log)  # fmt: skip
    finally:
        for name in ("proc", "sys", "dev"):
            tool("umount", "--recursive", "--lazy", root / name)


def _fill(root: Path, keys: Path, log, admin: bool) -> None:
    tool("mmdebstrap", "--mode=root", "--variant=apt", f"--include={','.join(packages())}",
         "--components=main", SUITE, root, *MIRRORS, log=log)  # fmt: skip
    files = root / "root" / "vmfiles"
    files.mkdir(mode=0o700)
    for name in ("setup.sh", "add_harness_account.sh"):
        shutil.copy(BUILD / name, files)
    shutil.copy(SOURCE / "linux" / "box" / "finish.sh", files)
    shutil.copy(keys / "harness_ed25519.pub", files / "authorized_keys")
    shutil.copy(keys / "vm_host_ed25519", files / "ssh_host_ed25519_key")
    shutil.copy(keys / "vm_host_ed25519.pub", files / "ssh_host_ed25519_key.pub")
    shutil.copy(keys / "harness-account_ed25519.pub", files / "harness_account_key.pub")
    shutil.copy("/etc/localtime", root / "etc" / "localtime.new", follow_symlinks=True)
    (root / "etc" / "localtime").unlink(missing_ok=True)
    zone = os.path.realpath("/etc/localtime").partition("/zoneinfo/")[2] or "Etc/UTC"
    (root / "etc" / "localtime.new").unlink()
    (root / "etc" / "localtime").symlink_to(f"/usr/share/zoneinfo/{zone}")
    (root / "etc" / "timezone").write_text(zone + "\n")
    groups = re.search(r"passwd/user-default-groups string (.*)", (BUILD / "preseed.cfg").read_text())
    known = {line.split(":")[0] for line in (root / "etc" / "group").read_text().splitlines()}
    wanted = ",".join(name for name in groups[1].split() if name in known)
    _inside(root, "useradd", "--create-home", "--shell", "/bin/bash", "--uid", "1000",
            "--groups", wanted, "user", log=log)  # fmt: skip
    _inside(root, "sh", "/root/vmfiles/setup.sh", log=log, env=["BOX=1"])
    _inside(root, "sh", "/root/vmfiles/finish.sh", log=log, env=[f"ADMIN={'yes' if admin else 'no'}"])
    shutil.rmtree(files)


def _is_whole(work: Path) -> None:
    """The packed disk has what was made last: read back before it is ever used."""
    at = work / "look"
    at.mkdir()
    with attached(work / "clean.qcow2", "--read-only") as device:
        tool("mount", "-o", "ro,noload", device, at)
        try:
            units = at / "etc" / "systemd" / "system"
            missing = [name for name in (*DOOR_UNITS, "default.target") if not os.path.lexists(units / name)]
        finally:
            tool("umount", at)
    if missing:
        raise BuildError(f"The AI's system was not packed whole: {', '.join(missing)} is missing.")


def build(machine: Path, port: int, *, size_gb: int, admin: bool, say=print) -> Path:
    """The clean disk. A finished one is never replaced."""
    clean, keys = machine / "disks" / "clean.qcow2", machine / "keys"
    if clean.exists():
        say("The AI's system is there already and stays as it is.")
        return clean
    # From here on this program's mounts are its own. Otherwise services with a view of their own of the file
    # system get a copy of each, and one of them can keep the AI's new disk open when it is detached: what was
    # written last would be lost.
    os.unshare(os.CLONE_NEWNS)
    tool("mount", "--make-rprivate", "/")
    work = machine / "box-build"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(mode=0o700)
    log_file = machine / "logs" / "box-build.log"
    try:
        with log_file.open("wb") as log, tempfile.TemporaryDirectory(dir=work) as at:
            root = Path(at)
            make_keys(work / "keys", port)
            tool("qemu-img", "create", "-q", "-f", "qcow2", work / "raw.qcow2", f"{size_gb}G")
            say("Loading the AI's own Debian from Debian's servers. This takes a few minutes ...")
            with attached(work / "raw.qcow2") as device:
                tool("mkfs.ext4", "-q", "-L", "ai", "-m", "1", "-E", "lazy_itable_init=0,lazy_journal_init=0",
                     device)  # fmt: skip
                with mounted(device, root):
                    try:
                        _fill(root, work / "keys", log, admin)
                    finally:
                        tool("fstrim", root)
                        tool("sync", "--file-system", root)
        say("Packing the AI's system ...")
        tool("qemu-img", "convert", "-c", "-O", "qcow2", "-o", "compression_type=zstd",
             work / "raw.qcow2", work / "clean.qcow2")  # fmt: skip
        tool("qemu-img", "check", "-q", work / "clean.qcow2")
        _is_whole(work)
        clean.parent.mkdir(exist_ok=True)
        shutil.rmtree(keys, ignore_errors=True)
        (work / "keys").rename(keys)
        (work / "clean.qcow2").rename(clean)
    except BuildError as error:
        tail = log_file.read_bytes()[-1500:].decode(errors="replace") if log_file.exists() else ""
        raise BuildError(f"{error}\nThe end of {log_file}:\n{tail}") from None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return clean
