"""Set up Persistence Harness on this Debian 13 machine. Run by install.sh, as root.

It can be run again at any time: what is there and right stays, the program itself is replaced by the
copy this is run from, and no run, key or disk is ever touched. Every step says what it does."""

import argparse
import ipaddress
import os
import pwd
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import build_box, paths  # noqa: E402

SOURCE = Path(__file__).resolve().parents[1]
UNITS = SOURCE / "linux" / "units"
SYSTEM_UNITS = Path("/etc/systemd/system")
PACKAGES = (
    "systemd-container qemu-utils nbd-client mmdebstrap e2fsprogs xserver-xorg-core "
    "xserver-xorg-input-libinput openssh-client python3 python3-venv ca-certificates curl "
    "dbus libpam-systemd kmod util-linux tzdata"
).split()
SSH_PORT = 2222
NOT_COPIED = shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".github", "*.zip")


class InstallError(Exception):
    """Not set up. The words say why."""


def say(words: str) -> None:
    print(words, flush=True)


def tool(*argv, **more) -> str:
    try:
        return build_box.tool(*argv, **more)
    except build_box.BuildError as error:
        raise InstallError(str(error)) from None


def check() -> None:
    if os.geteuid() != 0:
        raise InstallError("Run this as root: sudo ./install.sh")
    release = dict(
        line.partition("=")[::2] for line in Path("/etc/os-release").read_text().splitlines() if "=" in line
    )
    if (release.get("ID"), release.get("VERSION_ID", "").strip('"')) != ("debian", "13"):
        raise InstallError("This needs Debian 13. Nothing was changed.")
    if os.uname().machine != "x86_64":
        raise InstallError("This needs a 64-bit PC processor. Nothing was changed.")
    if not Path("/sys/fs/cgroup/cgroup.controllers").exists():
        raise InstallError("This needs Debian's normal way of grouping processes (cgroup 2).")


def apt() -> None:
    say("Installing the Debian packages it needs ...")
    env = {"DEBIAN_FRONTEND": "noninteractive"}
    tool("apt-get", "update", "-q", env=env)
    tool("apt-get", "install", "-y", "-q", "--no-install-recommends", *PACKAGES, env=env)


def account(name: str, home: Path, groups: str = "") -> None:
    try:
        pwd.getpwnam(name)
    except KeyError:
        tool("useradd", "--system", "--user-group", "--no-create-home", "--home-dir", home,
             "--shell", "/usr/sbin/nologin", name)  # fmt: skip
    if groups:
        tool("usermod", "--append", "--groups", groups, name)
    home.mkdir(parents=True, exist_ok=True)
    who = pwd.getpwnam(name)
    os.chown(home, who.pw_uid, who.pw_gid)
    os.chmod(home, 0o700)


def code() -> None:
    """The program goes where only root can change it: whole, or as it was."""
    if SOURCE == paths.CODE:
        return
    say(f"Copying the program to {paths.CODE} ...")
    new, old = paths.CODE.with_name(paths.CODE.name + ".new"), paths.CODE.with_name(paths.CODE.name + ".old")
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(SOURCE, new, ignore=NOT_COPIED)
    for folder, names, files in os.walk(new):
        os.chown(folder, 0, 0)
        os.chmod(folder, 0o755)
        for name in files:
            file = Path(folder, name)
            os.chown(file, 0, 0)
            os.chmod(file, 0o755 if os.access(file, os.X_OK) else 0o644)
    shutil.rmtree(old, ignore_errors=True)
    if paths.CODE.exists():
        paths.CODE.rename(old)
    new.rename(paths.CODE)
    shutil.rmtree(old, ignore_errors=True)


def machine_folder() -> None:
    who = pwd.getpwnam(paths.HARNESS)
    for name in ("", "run", "run/screens", "run/view", "logs", "logs/egress", "disk", "disks"):
        folder = paths.MACHINE / name
        folder.mkdir(parents=True, exist_ok=True)
        os.chown(folder, who.pw_uid, who.pw_gid)
        os.chmod(folder, 0o700)


def give(folder: Path) -> None:
    who = pwd.getpwnam(paths.HARNESS)
    for at, _names, files in os.walk(folder):
        for one in (at, *(os.path.join(at, name) for name in files)):
            os.chown(one, who.pw_uid, who.pw_gid, follow_symlinks=False)


def resolvers() -> list[str]:
    found = re.findall(r"^\s*nameserver\s+(\S+)", Path("/etc/resolv.conf").read_text(), re.M)
    return [str(ipaddress.ip_address(one)) for one in found if "%" not in one]


def services() -> None:
    say("Setting up the services ...")
    paths.SETTINGS.mkdir(exist_ok=True)
    shutil.copy(SOURCE / "linux" / "xorg.conf", paths.SETTINGS / "xorg.conf")
    for unit in sorted(UNITS.iterdir()):
        shutil.copy(unit, SYSTEM_UNITS / unit.name)
        os.chmod(SYSTEM_UNITS / unit.name, 0o644)
    more = SYSTEM_UNITS / f"{paths.MACHINE_UNIT}.d"
    more.mkdir(exist_ok=True)
    allowed = " ".join(resolvers())
    (more / "wall.conf").write_text(
        "# Written by the installer: the name server that this VM uses. It is asked for the names of\n"
        "# the sites the AI opens. Everything else in the home network stays closed.\n"
        f"[Service]\nIPAddressAllow={allowed}\n"
    )
    Path("/etc/modules-load.d/persistence-harness.conf").write_text("nbd\n")
    Path("/etc/modprobe.d/persistence-harness.conf").write_text("options nbd nbds_max=4 max_part=0\n")
    Path("/etc/sysctl.d/60-persistence-harness.conf").write_text(
        "# The AI's box shares this VM's kernel, so what only helps to look into the kernel is off.\n"
        "kernel.dmesg_restrict = 1\nkernel.kptr_restrict = 2\n"
        "kernel.unprivileged_bpf_disabled = 1\nnet.core.bpf_jit_harden = 2\n"
        "kernel.yama.ptrace_scope = 1\nkernel.sysrq = 0\nkernel.perf_event_paranoid = 3\n"
    )
    tool("sysctl", "-q", "--system")
    tool("modprobe", "nbd", "max_part=0")
    tool("systemctl", "daemon-reload")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="install.sh", description="Set up Persistence Harness here.")
    parser.add_argument("--ai-disk-gb", type=int, default=24, help="the most the AI's disk may hold")
    parser.add_argument("--ai-without-admin", action="store_true",
                        help="the AI gets no administrator rights in its own box")  # fmt: skip
    given = parser.parse_args(argv)
    try:
        check()
        apt()
        account(paths.HARNESS, paths.HOME)
        account(paths.SCREEN_USER, Path("/var/lib/persistence-screen"), "video,input,tty")
        code()
        machine_folder()
        services()
        build_box.build(paths.MACHINE, SSH_PORT, size_gb=given.ai_disk_gb,
                        admin=not given.ai_without_admin, say=say)  # fmt: skip
        give(paths.MACHINE)
        tool("systemctl", "enable", paths.ROOT_UNIT)
        tool("systemctl", "restart", paths.ROOT_UNIT)
    except (InstallError, build_box.BuildError, OSError) as error:
        print(f"\nNot finished: {error}", file=sys.stderr)
        return 1
    say("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
