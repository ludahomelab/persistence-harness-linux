"""The old version and the new one change places: wholly, or not at all. Used by the installer (linux/install.py), by
hand and from the page alike, and by the updater's way back (linux/updater.py). Root only.

    everything is made ready beside what is there: <program>.new, <packages>.new
    the page's program is stopped; the services' files and the databases are copied
    journal.json is written. From here until it is deleted, whatever happens ends in the version from before
    the folders change places, each in one step of the kernel (never a moment without a program)
    the new version starts and has to show its page. Until then it lets no run go on
    journal.json is deleted: that is the moment the update is done. Then the old version is deleted

A new start of the VM in between goes the same way: ph-update-recover.service comes before everything else and undoes
what has a journal. Nothing here is asked of anybody and nothing is taken from the harness's own folders but whether
its page answers."""

import contextlib
import ctypes
import fcntl
import json
import os
import pwd
import secrets
import shutil
import subprocess
import time
from pathlib import Path

from . import paths

UNITS = Path("/etc/systemd/system")
BUSY, SAVED, WORK, LOCK = (paths.UPDATE / name for name in ("busy", "saved", "work", "lock"))
NEW_CODE, NEW_VENV = (path.with_name(path.name + ".new") for path in (paths.CODE, paths.VENV))
OLD_CODE = paths.CODE.with_name(paths.CODE.name + ".old")  # (of installers before 1.2.1-1)
MARK = "update-id.txt"
LINKS = ("multi-user.target.wants", "sockets.target.wants")
FILES = (
    paths.SETTINGS / "xorg.conf",
    Path("/etc/modules-load.d/persistence-harness.conf"),
    Path("/etc/modprobe.d/persistence-harness.conf"),
    Path("/etc/sysctl.d/60-persistence-harness.conf"),
    Path("/usr/local/bin/persistence-harness"),
)
WORKS = r"harness[.](run|supervise|startwindow)|linux[.]start"
SHOWS_ITSELF_SECONDS = 240
CUT = "The VM went off, or the update was ended, before it was done."


class TransactionError(Exception):
    """The words are for the owner."""


# ---- small things --------------------------------------------------------------------------------


def write(path: Path, said: dict) -> None:
    """Readable for all, whole at any moment, and on the disk when this returns."""
    new = path.with_name(path.name + ".new")
    with new.open("w", encoding="utf-8") as file:
        os.fchmod(file.fileno(), 0o644)
        json.dump(said, file)
        file.flush()
        os.fsync(file.fileno())
    new.replace(path)
    _settle(path.parent)


def _settle(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read(path: Path) -> dict | None:
    try:
        said = json.loads(path.read_text("utf-8"))
        return said if isinstance(said, dict) else None
    except (OSError, ValueError):
        return None


def tell(state: str, version: str = "", **more) -> None:
    """How it stands now, for the page. "": nothing goes on."""
    if paths.UPDATE_RUN.is_dir():
        with contextlib.suppress(OSError):
            write(paths.UPDATE_STATE, {"state": state, "version": version, **more})


def outcome(good: bool, version: str, words: str) -> None:
    write(paths.UPDATE_LAST, {"good": good, "version": version, "words": words, "at": int(time.time()), "id": secrets.token_hex(8)})


def exchange(one: Path, other: Path) -> None:
    """Both names keep a whole folder at any moment (renameat2 with RENAME_EXCHANGE)."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renameat2(-100, os.fsencode(one), -100, os.fsencode(other), 2):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(one))
    _settle(one.parent)


def systemctl(*words: str, seconds: int = 330) -> str:
    done = subprocess.run(["/usr/bin/systemctl", *words], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=seconds, check=False)  # fmt: skip
    return done.stdout.strip()


def going_off() -> bool:
    return systemctl("is-system-running") == "stopping"


def as_harness(*argv, code: Path = Path("/"), seconds: int = 1800) -> subprocess.CompletedProcess:
    """A program as the harness's own account: root itself never writes into that account's folders."""
    who = pwd.getpwnam(paths.HARNESS)
    env = {"HOME": who.pw_dir, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([str(word) for word in argv], cwd=code, env=env, user=who.pw_uid, group=who.pw_gid, extra_groups=[],
                          umask=0o077, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds, check=False)  # fmt: skip


def data(*words: str) -> subprocess.CompletedProcess:
    """linux/keep_data.py, from whichever of the two folders has it: a version before 1.2.1-1 does not."""
    program = next((at for code in (NEW_CODE, paths.CODE) if (at := code / "linux" / "keep_data.py").is_file()), None)
    if program is None:
        return subprocess.CompletedProcess([], 1, "", "linux/keep_data.py is not there")
    return as_harness("/usr/bin/python3", "-I", "-B", program, *words)


def at_work() -> str:
    """What must not be cut: the run, or the AI's computer. Nothing: "". Not known counts as at work."""
    done = subprocess.run(["/usr/bin/pgrep", "-u", paths.HARNESS, "-f", WORKS], capture_output=True, check=False)
    if done.returncode != 1:
        return "A run is at work"
    for unit in (unit for one in paths.COMPUTERS for unit in (one.box_unit, one.machine_unit)):
        if systemctl("is-active", unit) not in ("inactive", "failed", "unknown"):
            return "The AI's computer is on"
    return ""


@contextlib.contextmanager
def alone():
    """One at a time, by hand or from the page."""
    paths.UPDATE.mkdir(mode=0o755, exist_ok=True)
    os.chown(paths.UPDATE, 0, 0)
    os.chmod(paths.UPDATE, 0o755)
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise TransactionError("Another installation or update is at work. Wait until it has ended.") from None
        yield


# ---- the files of the services -------------------------------------------------------------------


def _service_files() -> list[Path]:
    """Every file of the program outside its own folders, as it is now, and every link that starts a service."""
    return [*FILES, *sorted(UNITS.glob("ph-*")), *(link for name in LINKS for link in sorted((UNITS / name).glob("ph-*")))]


def _save_files() -> None:
    shutil.rmtree(SAVED, ignore_errors=True)
    SAVED.mkdir(mode=0o700)
    listed = []
    for path in _service_files():
        if path.is_symlink():
            listed.append({"path": str(path), "link": os.readlink(path)})
        elif path.is_file():
            shutil.copy2(path, SAVED / str(len(listed)))
            listed.append({"path": str(path)})
    write(SAVED / "files.json", {"files": listed})


def _files_back() -> None:
    if (said := read(SAVED / "files.json")) is None:
        return
    before = {one["path"] for one in said["files"]}
    for path in _service_files():
        if str(path) not in before:
            path.unlink(missing_ok=True)
    for number, one in enumerate(said["files"]):
        path = Path(one["path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".back")
        part.unlink(missing_ok=True)
        if "link" in one:
            part.symlink_to(one["link"])
        else:
            shutil.copy2(SAVED / str(number), part)
        part.replace(path)


# ---- the change ----------------------------------------------------------------------------------


def open_run() -> str:
    """The folder of the run whose page is open: its databases have to be in the copy."""
    python = paths.VENV / "bin" / "python"
    done = as_harness(python, "-B", "-m", "linux.chosen", code=paths.CODE, seconds=60)
    return done.stdout.strip() if done.returncode == 0 else ""


def begin(version: str, *, must_copy: bool, say) -> None:
    """The new version takes the place of the old one. Before the call the page's program was stopped."""
    mark = secrets.token_hex(16)
    done = data("keep", open_run())
    if done.returncode:
        why = (done.stderr.strip().splitlines() or ["it did not end well"])[-1]
        if must_copy:
            raise TransactionError(f"There is not enough free space on the VM's disk, or it could not be written: {why}.")
        say(f"There is no copy of the databases ({why}). It goes on without one: your way back is the snapshot in Proxmox.")
    _save_files()
    (NEW_CODE / MARK).write_text(mark)
    if NEW_VENV.exists():
        (NEW_VENV / MARK).write_text(mark)
    os.sync()
    write(paths.UPDATE_JOURNAL, {"mark": mark, "version": version, "began": int(time.time())})
    if why := at_work():  # (whoever starts a run looks for the journal, linux/start.py, and here it is the other way round)
        raise TransactionError(f"{why} again, so nothing was changed.")
    if NEW_VENV.exists():
        exchange(NEW_VENV, paths.VENV)
    exchange(NEW_CODE, paths.CODE)


def undo(say, *, start: bool = True) -> None:
    """The version from before, wherever it was broken off. It can be done again when it is itself broken off."""
    if (journal := read(paths.UPDATE_JOURNAL)) is None or (start and going_off()):
        return  # (while the VM goes off nothing can be stopped or started in order: the next start of it does this)
    say("The version from before is put back ...")
    if start:
        for unit in (paths.APP_UNIT, paths.ROOT_UNIT):
            systemctl("stop", unit)
    done = data("back")
    if done.returncode:
        raise TransactionError(f"The databases could not be put back: {done.stderr.strip()[-300:]}")
    _files_back()
    for name, new in ((paths.VENV, NEW_VENV), (paths.CODE, NEW_CODE)):
        with contextlib.suppress(FileNotFoundError):
            if (name / MARK).read_text() == journal["mark"]:
                exchange(new, name)
    systemctl("daemon-reload")
    os.sync()
    paths.UPDATE_JOURNAL.unlink()
    _settle(paths.UPDATE)


def done(version: str, words: str) -> None:
    """The new version is the one from now on."""
    outcome(True, version, words)
    paths.UPDATE_JOURNAL.unlink()
    _settle(paths.UPDATE)


def clean() -> None:
    """Nothing is left that only takes space."""
    if paths.UPDATE_JOURNAL.exists():
        return
    data("away")
    for folder in (NEW_CODE, NEW_VENV, OLD_CODE, SAVED, WORK):
        shutil.rmtree(folder, ignore_errors=True)
    BUSY.unlink(missing_ok=True)


def shows_itself(page, seconds: float = SHOWS_ITSELF_SECONDS) -> str:
    """Whether the program that was just started has its page up. `page(method, path)` asks it. Why not, or nothing."""
    until, why = time.monotonic() + seconds, "it did not answer"
    while time.monotonic() < until:
        time.sleep(2)
        for unit in (paths.ROOT_UNIT, paths.APP_UNIT):
            if (state := systemctl("is-active", unit)) != "active":
                why = f"the service {unit} is {state}"
                break
        else:
            pid = systemctl("show", "--property=MainPID", "--value", paths.APP_UNIT)
            facts = read(paths.DATA / "host" / "host.json") or {}
            if str(facts.get("pid")) != pid:
                why = "the page's program did not come up"
                continue
            try:
                said = page("GET", "/host/state")
            except Exception as error:  # (whatever it is, it is no page)
                why = f"the page did not answer ({type(error).__name__})"
                continue
            if said.get("healthy") is True:
                return ""
            why = str(said.get("line") or "the page of the run did not open")[:300]
    return why


def recover(say=print, *, boot: bool = False) -> bool:
    """What a broken-off update left. True: a version was put back. `boot`: systemd starts the services by itself."""
    busy, journal = read(BUSY), read(paths.UPDATE_JOURNAL)
    if busy is None and journal is None:
        return False
    version = (journal or busy).get("version", "")
    if not boot and going_off():
        return False
    if journal is not None:
        undo(say, start=not boot)
        outcome(False, version, f"{CUT} The version from before is in use again, with your runs as they were.")
    elif busy.get("page"):
        outcome(False, version, f"{CUT} Nothing was changed.")
    tell("")
    clean()
    if journal is not None and not boot:
        start_services()
    return journal is not None


def start_services() -> None:
    for unit in (paths.ROOT_UNIT, paths.APP_UNIT):
        systemctl("start", unit)

