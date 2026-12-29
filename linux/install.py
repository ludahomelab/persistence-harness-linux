"""Set up Persistence Harness on this Debian 13 machine, or put a new version in. Run by install.sh, as root.

It can be run again at any time: what is there and right stays, the program itself is replaced by the
copy this is run from, and no run, key or disk is ever touched. Every step says what it does.

Over a version that is there, everything is made ready first, beside it. Then both change places, and when the new one
does not show its page, or anything else goes wrong, the one before comes back (linux/transaction.py). An update from
the page (linux/updater.py) runs this same file of the new version, with --update: then it installs only what is
missing in Debian, never builds the AI's system, writes nothing into the harness's own folders as root, and waits
until the run was stopped."""

import argparse
import contextlib
import grp
import json
import os
import pwd
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import build_box, cli, paths, releases, transaction  # noqa: E402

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
APT = ("apt-get", "-o", "DPkg::Lock::Timeout=300", "-q")
FOLDERS = "run run/screens run/view logs logs/egress disk disks".split()
VENV_ROOM, ROOM = 900 * 2**20, 500 * 2**20
STOP_SECONDS = 1500  # (the page's program gives up earlier, linux/updates_here.py)


class InstallError(Exception):
    """Not set up. The words say why."""


def say(words: str) -> None:
    with contextlib.suppress(OSError):  # (a console that was closed is no reason to break off)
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


def installed(package: str) -> bool:
    there = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status}", package], capture_output=True, text=True, check=False)
    return there.stdout.strip() == "installed"


def apt(update: bool = False) -> None:
    """An update from the page leaves Debian's own updates to the owner."""
    wanted = [name for name in PACKAGES if not update or not installed(name)]
    if not wanted:
        return
    say("Installing the Debian packages it needs ...")
    env = {"DEBIAN_FRONTEND": "noninteractive"}
    tool(*APT, "update", env=env)
    tool(*APT, "install", "-y", "--no-install-recommends", *wanted, env=env)


def screen_of_its_own() -> None:
    """Nothing in this VM may share the owner's clipboard with the AI's screen, or change its size. Debian's
    installer can add that package by itself when it sees Proxmox's SPICE display."""
    if installed("spice-vdagent"):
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


def not_older(given) -> None:
    """A folder that was not brought up to date (`git pull`) must not take a newer version away."""
    here, there = releases.here(transaction.NEW_CODE), releases.here(paths.CODE)
    if here.built and there.built and here.built < there.built and not given.older:
        raise InstallError("The program in this folder is older than the one that is installed. Type  git pull  first, then "
                           "this again. To go back on purpose:  sudo ./install.sh --older")  # fmt: skip


def room(need: int) -> None:
    free = shutil.disk_usage(paths.CODE.parent).free
    if free < need:
        raise InstallError(f"There is not enough free space on the VM's disk: {need / 1e9:.1f} GB are needed, "
                           f"and {free / 1e9:.1f} GB are free")  # fmt: skip


def code() -> None:
    """The program goes where only root can change it. First beside the one that is there."""
    say(f"Copying the program to {paths.CODE} ...")
    new = transaction.NEW_CODE
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(SOURCE, new, ignore=NOT_COPIED)
    which_build(new / "BUILD.txt")
    (new / "place-pointer.txt").write_text(f"{paths.DATA / 'place.txt'}\n")
    for folder, _names, files in os.walk(new):
        os.chown(folder, 0, 0)
        os.chmod(folder, 0o755)
        for name in files:
            file = Path(folder, name)
            os.chown(file, 0, 0)
            os.chmod(file, 0o755 if os.access(file, os.X_OK) else 0o644)
    # (made ready here, because the harness's account may not write there)
    tool("/usr/bin/python3", "-m", "compileall", "-q", "-j", "0", "-s", new, "-p", paths.CODE, new, ok=(0, 1))


LOOK = """import sys
from importlib.metadata import PackageNotFoundError, version
for line in sys.stdin:
    name, _, wanted = line.strip().partition("==")
    try:
        if version(name) != wanted: sys.exit(1)
    except PackageNotFoundError:
        sys.exit(1)
"""


def wanted_packages() -> list[str]:
    return [line.strip() for line in (SOURCE / "requirements.txt").read_text().splitlines()
            if line.strip() and not line.startswith("#") and not line.startswith(NOT_NEEDED)]  # fmt: skip


def packages_are_right() -> bool:
    python = paths.VENV / "bin" / "python"
    if not python.exists():
        return False
    done = subprocess.run([python, "-I", "-B", "-c", LOOK], input="\n".join(wanted_packages()), text=True, capture_output=True, check=False)
    return done.returncode == 0


def python() -> None:
    """The harness's Python packages, in a folder of their own that only root can change. When another version of one is
    needed, all of them are loaded anew beside those that are there."""
    new = transaction.NEW_VENV
    shutil.rmtree(new, ignore_errors=True)
    if packages_are_right():
        return
    say("Loading the harness's Python packages ...")
    if paths.VENV.exists():
        room(VENV_ROOM)
    tool("/usr/bin/python3", "-m", "venv", new)
    listed = new / "requirements.txt"
    listed.write_text("\n".join(wanted_packages()) + "\n")
    pip = [new / "bin" / "python", "-m", "pip", "--disable-pip-version-check", "--no-input"]
    tool(*pip, "install", "--quiet", "--no-cache-dir", "--only-binary=:all:", "--requirement", listed)


def as_harness(*words, code: Path = paths.CODE) -> None:
    """One of the program's own parts, as its account."""
    who = pwd.getpwnam(paths.HARNESS)
    env = {"HOME": who.pw_dir, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    venv = transaction.NEW_VENV if code != paths.CODE and transaction.NEW_VENV.exists() else paths.VENV
    done = subprocess.run([venv / "bin" / "python", "-B", "-m", *words], cwd=code, env=env,
                          user=who.pw_uid, group=who.pw_gid, extra_groups=[], umask=0o077, check=False)  # fmt: skip
    if done.returncode:
        raise InstallError(f"{words[0]} ended with {done.returncode}")


PLACES = """import os, pathlib, sys
machine, data, text, *folders = sys.argv[1:]
os.umask(0o077)
for folder in (machine, *(f"{machine}/{name}" for name in folders), data):
    pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
    os.chmod(folder, 0o700)
file = pathlib.Path(data, "place.txt")
if not file.is_file():
    file.write_text(text)
"""


def places() -> None:
    """The harness's own folders, and where everything is, in its own form (harness/place.py). Made by its account:
    root writes nothing where another account could have put a link."""
    text = (f"machine={paths.MACHINE}\nssh port={SSH_PORT}\nmachine name=debian\nengine=\nmodel=\n"
            f"embedding={paths.HOME}/models/search\n")  # fmt: skip
    done = transaction.as_harness("/usr/bin/python3", "-I", "-c", PLACES, paths.MACHINE, paths.DATA, text, *FOLDERS, code=Path("/"))
    if done.returncode:
        raise InstallError(f"The harness's folders could not be made: {done.stderr.strip()[-300:]}")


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


class Wish:
    """The page's program at the other end: as long as it holds the line, the update is wanted."""

    def __init__(self, number: int):
        self._line = socket.socket(fileno=number)
        self._line.setblocking(False)

    def __bool__(self) -> bool:
        with contextlib.suppress(OSError):
            while said := self._line.recv(4096):
                del said  # (nothing that it says is ever looked at)
            return False
        return True


def rest(version: str, wish: Wish) -> None:
    """The page's program stops the run, gently, and this only looks. Nothing is ended here."""
    transaction.tell("stopping", version)
    until = time.monotonic() + STOP_SECONDS
    while why := transaction.at_work():
        if not wish:
            raise InstallError("The update was called off before anything was changed")
        if time.monotonic() > until:
            raise InstallError(f"{why} still, so nothing was changed")
        time.sleep(1)
    if not wish:
        raise InstallError("The update was called off before anything was changed")


def prepare(given) -> None:
    """All that takes long or can fail for want of a connection. What is there works on meanwhile."""
    apt(given.update)
    screen_of_its_own()
    if not given.update:
        owner(given.owner)
    account(paths.HARNESS, paths.HOME)
    account(paths.SCREEN_USER, Path("/var/lib/persistence-screen"), "video,input,tty")
    if paths.CODE.exists():
        room(ROOM)
    code()
    if paths.CODE.exists():
        not_older(given)
    python()
    consoles()


def put_in(given) -> None:
    """The parts of the program outside its own folder."""
    places()
    services()
    command()
    if not given.update:
        there = (paths.MACHINE / "disks" / "clean.qcow2").exists()
        build_box.build(paths.MACHINE, SSH_PORT, size_gb=given.ai_disk_gb, admin=not given.ai_without_admin, say=say)
        if not there:
            give(paths.MACHINE)


def begin_services(with_the_vm: bool = True) -> None:
    tool("systemctl", "enable", "--quiet", paths.ROOT_UNIT, paths.RECOVER_UNIT, *([paths.APP_UNIT] if with_the_vm else []))
    tool("systemctl", "enable", "--quiet", "--now", paths.UPDATE_SOCKET_UNIT)
    tool("systemctl", "restart", paths.ROOT_UNIT)
    tool("systemctl", "restart", paths.APP_UNIT)


def first_time(given) -> None:
    prepare(given)
    if transaction.NEW_VENV.exists():
        shutil.rmtree(paths.VENV, ignore_errors=True)
        transaction.NEW_VENV.rename(paths.VENV)
    transaction.NEW_CODE.rename(paths.CODE)
    put_in(given)
    say("Loading the small model that searches a run's archive (1.3 GB) ...")
    as_harness("linux.search_model")
    as_harness("linux.first")
    begin_services()


def over(given) -> None:
    """A version is there. Until `transaction.begin` nothing of it changes, and after it nothing of it is lost."""
    if given.update and not all(path.exists() for path in (paths.VENV, paths.MACHINE / "disks" / "clean.qcow2", paths.DATA / "place.txt")):
        raise InstallError("Something of the installation is missing, so this needs the installer in the VM's console")
    prepare(given)
    here = releases.here(transaction.NEW_CODE)
    if not given.update:
        places()
    as_harness("linux.search_model", code=transaction.NEW_CODE)
    if given.update:
        with contextlib.suppress(ValueError, KeyError):
            room(ROOM + json.loads(transaction.data("size", transaction.open_run()).stdout)["must"])
        rest(here.version, Wish(given.wish))
    elif why := transaction.at_work():
        raise InstallError(f"{why}. Stop the run on its page first, then run this again.")
    was_up = tool("systemctl", "is-active", paths.APP_UNIT, ok=(0, 3, 4)).strip() == "active"
    with_the_vm = tool("systemctl", "is-enabled", paths.APP_UNIT, ok=range(5)).strip() != "disabled"
    was_well = was_up and not transaction.shows_itself(cli.page, 8)
    transaction.tell("installing", here.version)
    say("The program from before is stopped for a moment ...")
    try:
        if was_up:
            tool("systemctl", "stop", paths.APP_UNIT)
        transaction.begin(here.version, must_copy=given.update, say=say)
        put_in(given)
        as_harness("linux.first")
        begin_services(with_the_vm)
        say("Looking whether its page opens ...")
        if (why := transaction.shows_itself(cli.page)) and was_well:
            raise InstallError(f"The new version did not show its page here ({why})")
        if why:
            say(f"The page is not in order, as before: {why}")
        transaction.done(here.version, "Your runs and settings are as they were.")
    except BaseException:
        for one in (signal.SIGTERM, signal.SIGINT):
            signal.signal(one, signal.SIG_IGN)
        undone = paths.UPDATE_JOURNAL.exists()
        transaction.undo(say)
        if undone or was_up:
            transaction.start_services()
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="install.sh", description="Set up Persistence Harness here.")
    parser.add_argument("--ai-disk-gb", type=int, default=24, help="the most the AI's disk may hold")
    parser.add_argument("--ai-without-admin", action="store_true",
                        help="the AI gets no administrator rights in its own box")  # fmt: skip
    parser.add_argument("--owner", default="", metavar="NAME",
                        help="your own account for the VM's consoles, if Debian's installer made none")  # fmt: skip
    parser.add_argument("--older", action="store_true", help="put in this version although a newer one is there")
    parser.add_argument("--update", action="store_true", help=argparse.SUPPRESS)  # (linux/updater.py)
    parser.add_argument("--wish", type=int, default=-1, help=argparse.SUPPRESS)
    given = parser.parse_args(argv)
    there = paths.CODE.exists()
    signal.signal(signal.SIGHUP, signal.SIG_IGN)  # (the console may be closed)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    try:
        check()
        with contextlib.nullcontext() if given.update else transaction.alone():  # (the updater holds it already)
            if not given.update:
                transaction.recover(say)
                transaction.write(transaction.BUSY, {})
            try:
                over(given) if there else first_time(given)
            finally:
                if not given.update:
                    transaction.tell("")
                    transaction.clean()
    except (InstallError, build_box.BuildError, transaction.TransactionError, OSError, subprocess.SubprocessError) as error:
        with contextlib.suppress(OSError):
            print(f"\nNot finished: {error}", file=sys.stderr, flush=True)
        return 1
    say("")
    if there:
        say("Done. Your runs and settings are as they were. Load the page again on your devices.")
        return 0
    say("Done. Next, let your other computers in:")
    say("  1. Install Tailscale in this VM and sign in (docs/SETUP-PROXMOX.md, step 6).")
    say("  2. Type:  sudo persistence-harness connect")
    return 0


if __name__ == "__main__":
    sys.exit(main())
