"""Set up Persistence Harness on this Debian 13 machine. Run by install.sh, as root.

It can be run again at any time: what is there and right stays, the program itself is replaced by the
copy this is run from, and no run, key or disk is ever touched. Every step says what it does."""

import argparse
import grp
import os
import pwd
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
COMMAND = Path("/usr/local/bin/persistence-harness")
GRUB = Path("/etc/default/grub.d/persistence-harness.cfg")
GRUB_TEXT = """# Persistence Harness: Proxmox's text console (xterm.js) needs the serial port. The normal screen
# stays as it is; both show the start of the VM, and both have a login.
GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX console=ttyS0,115200 console=tty0"
GRUB_TERMINAL="console serial"
GRUB_SERIAL_COMMAND="serial --speed=115200 --unit=0 --word=8 --parity=no --stop=1"
"""
# Not for Linux, or Debian has it anyway.
NOT_NEEDED = ("colorama", "win32_setctime")
NOT_COPIED = shutil.ignore_patterns(".git", ".claude", "__pycache__", "*.pyc", ".github", "*.zip")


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


def screen_of_its_own() -> None:
    """Nothing in this VM may share the owner's clipboard with the AI's screen, or change its size. Debian's
    installer can add that package by itself when it sees Proxmox's SPICE display."""
    there = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status}", "spice-vdagent"], capture_output=True, text=True, check=False)
    if there.stdout.strip() == "installed":
        say("Taking out spice-vdagent, which would share your clipboard with the AI ...")
        tool("apt-get", "purge", "-y", "-q", "spice-vdagent", env={"DEBIAN_FRONTEND": "noninteractive"})
    # (what the AI deletes goes back to Proxmox's storage, once a week, by Debian's own timer)
    tool("systemctl", "enable", "--quiet", "--now", "fstrim.timer")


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


def which_build(file: Path) -> None:
    """From a git clone, the two lines that `git archive` would have filled in."""
    text = file.read_text("utf-8")
    if "$Format:" not in text or not (SOURCE / ".git").exists():
        return
    git = ["git", "-c", f"safe.directory={SOURCE}", "-C", str(SOURCE), "log", "-1", "--format=commit %H%ntime %ct (%cI)"]
    try:
        said = subprocess.run(git, capture_output=True, text=True, check=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return
    file.write_text(text[: text.index("$Format:")] + said, "utf-8")


def code() -> None:
    """The program goes where only root can change it: whole, or as it was."""
    if SOURCE == paths.CODE:
        return
    say(f"Copying the program to {paths.CODE} ...")
    new, old = paths.CODE.with_name(paths.CODE.name + ".new"), paths.CODE.with_name(paths.CODE.name + ".old")
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(SOURCE, new, ignore=NOT_COPIED)
    which_build(new / "BUILD.txt")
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
    # (made ready here, because the harness's account may not write there)
    tool(paths.VENV / "bin" / "python", "-m", "compileall", "-q", "-j", "0", paths.CODE, ok=(0, 1))


def python() -> None:
    """The harness's Python packages, in a folder of their own that only root can change."""
    say("Loading the harness's Python packages ...")
    if not (paths.VENV / "bin" / "python").exists():
        tool("/usr/bin/python3", "-m", "venv", paths.VENV)
    wanted = [line for line in (SOURCE / "requirements.txt").read_text().splitlines()
              if line.strip() and not line.startswith("#") and not line.startswith(NOT_NEEDED)]  # fmt: skip
    listed = paths.VENV / "requirements.txt"
    listed.write_text("\n".join(wanted) + "\n")
    pip = [paths.VENV / "bin" / "python", "-m", "pip", "--disable-pip-version-check", "--no-input"]
    tool(*pip, "install", "--quiet", "--no-cache-dir", "--only-binary=:all:", "--requirement", listed)


def as_harness(*words) -> None:
    who = pwd.getpwnam(paths.HARNESS)
    env = {"HOME": who.pw_dir, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([paths.VENV / "bin" / "python", "-B", "-m", *words], cwd=paths.CODE, env=env,
                          user=who.pw_uid, group=who.pw_gid, extra_groups=[], umask=0o077, check=False)  # fmt: skip
    if done.returncode:
        raise InstallError(f"{words[0]} ended with {done.returncode}")


def places() -> None:
    """Where everything is, in the harness's own form (harness/place.py)."""
    who, file = pwd.getpwnam(paths.HARNESS), paths.DATA / "place.txt"
    paths.DATA.mkdir(exist_ok=True)
    os.chown(paths.DATA, who.pw_uid, who.pw_gid)
    os.chmod(paths.DATA, 0o700)
    if not file.is_file():
        file.write_text(f"machine={paths.MACHINE}\nssh port={SSH_PORT}\nmachine name=debian\nengine=\nmodel=\n"
                        f"embedding={paths.HOME}/models/search\n")  # fmt: skip
        os.chown(file, who.pw_uid, who.pw_gid)
        os.chmod(file, 0o600)
    (paths.CODE / "place-pointer.txt").write_text(f"{file}\n")


def owners() -> list[str]:
    """The people's accounts here that have a password and may use sudo."""
    locked = {line.split(":")[0] for line in Path("/etc/shadow").read_text().splitlines()
              if line.split(":")[1][:1] in ("", "!", "*")}  # fmt: skip
    try:
        admins = set(grp.getgrnam("sudo").gr_mem)
    except KeyError:
        admins = set()
    return [one.pw_name for one in pwd.getpwall()
            if one.pw_name in admins and one.pw_name not in locked and one.pw_uid >= 1000]  # fmt: skip


def owner(name: str) -> None:
    """Your own account, for the consoles. The password is typed into Debian's own program for it:
    this one never sees it."""
    if name:
        try:
            pwd.getpwnam(name)
        except KeyError:
            tool("useradd", "--create-home", "--shell", "/bin/bash", name)
        tool("usermod", "--append", "--groups", "sudo", name)
        if name not in owners():
            say(f"Choose a password for {name}, for the VM's consoles. Nothing shows while you type.")
            for _ in range(3):
                if subprocess.call(["passwd", name]) == 0:
                    break
    if not (found := owners()):
        raise InstallError("There is no account of yours with a password and administrator rights yet. "
                           "Run this again with a name:  sudo ./install.sh --owner yourname")  # fmt: skip
    say(f"The consoles are for: {', '.join(found)}")


def consoles() -> None:
    """The text console in Proxmox (a serial port), beside the normal screen."""
    say("Setting up the text console ...")
    if not GRUB.is_file() or GRUB.read_text() != GRUB_TEXT:
        GRUB.parent.mkdir(exist_ok=True)
        GRUB.write_text(GRUB_TEXT)
        if Path("/usr/sbin/update-grub").exists():
            tool("/usr/sbin/update-grub")
    tool("systemctl", "enable", "serial-getty@ttyS0.service", "getty@tty1.service")
    if Path("/dev/ttyS0").exists():
        tool("systemctl", "start", "--no-block", "serial-getty@ttyS0.service")


def command() -> None:
    COMMAND.write_text(f'#!/bin/sh\nexec /usr/bin/python3 -I {paths.CODE}/linux/cli.py "$@"\n')
    os.chmod(COMMAND, 0o755)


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


def services() -> None:
    say("Setting up the services ...")
    paths.SETTINGS.mkdir(exist_ok=True)
    shutil.copy(SOURCE / "linux" / "xorg.conf", paths.SETTINGS / "xorg.conf")
    for unit in sorted(UNITS.iterdir()):
        shutil.copy(unit, SYSTEM_UNITS / unit.name)
        os.chmod(SYSTEM_UNITS / unit.name, 0o644)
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


def still_at_work() -> bool:
    """Whether a program of a run is at work now."""
    done = subprocess.run(["pgrep", "-u", paths.HARNESS, "-f", "harness[.](run|supervise)"], capture_output=True, check=False)
    return done.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="install.sh", description="Set up Persistence Harness here.")
    parser.add_argument("--ai-disk-gb", type=int, default=24, help="the most the AI's disk may hold")
    parser.add_argument("--ai-without-admin", action="store_true",
                        help="the AI gets no administrator rights in its own box")  # fmt: skip
    parser.add_argument("--owner", default="", metavar="NAME",
                        help="your own account for the VM's consoles, if Debian's installer made none")  # fmt: skip
    given = parser.parse_args(argv)
    running, before = False, (paths.DATA / "storage" / "registry" / "run-selection.db").exists()
    try:
        check()
        apt()
        screen_of_its_own()
        owner(given.owner)
        account(paths.HARNESS, paths.HOME)
        account(paths.SCREEN_USER, Path("/var/lib/persistence-screen"), "video,input,tty")
        running = tool("systemctl", "is-active", paths.APP_UNIT, ok=(0, 3, 4)).strip() == "active"
        if paths.CODE.exists() and still_at_work():
            raise InstallError("A run is at work. Stop it on its page first, then run this again.")
        if running:
            tool("systemctl", "stop", paths.APP_UNIT)
        python()  # (before the program: when this fails, the version from before is still whole)
        code()
        machine_folder()
        services()
        places()
        command()
        consoles()
        build_box.build(paths.MACHINE, SSH_PORT, size_gb=given.ai_disk_gb,
                        admin=not given.ai_without_admin, say=say)  # fmt: skip
        give(paths.MACHINE)
        say("Loading the small model that searches a run's archive (1.3 GB) ...")
        as_harness("linux.search_model")
        as_harness("linux.first")
        tool("systemctl", "enable", paths.ROOT_UNIT, paths.APP_UNIT)
        tool("systemctl", "restart", paths.ROOT_UNIT)
        tool("systemctl", "restart", paths.APP_UNIT)
    except (InstallError, build_box.BuildError, OSError) as error:
        print(f"\nNot finished: {error}", file=sys.stderr)
        if running:  # an update: the page is to be there again, with whichever version is in place
            subprocess.run(["systemctl", "start", paths.APP_UNIT], check=False)
        return 1
    say("")
    if before:
        say("Done. Your runs and settings are as they were. Load the page again on your devices.")
        return 0
    say("Done. Next, let your other computers in:")
    say("  1. Install Tailscale in this VM and sign in (docs/SETUP-PROXMOX.md, step 6).")
    say("  2. Type:  sudo persistence-harness connect")
    return 0


if __name__ == "__main__":
    sys.exit(main())
