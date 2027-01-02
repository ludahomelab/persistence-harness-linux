"""Going on after the VM was started again, and stopping gently before it goes off.

While a run works, one small file names it, with the stop counts of that moment. When the VM shuts
down, the run is stopped gently with its computer, and the file then holds the counts after that
stop. When the page's program starts and finds the file, it starts that run again, but only if no
stop of any kind was counted since: a run that you stopped, or that an emergency stop ended, stays
stopped. After a power cut it is the same file that says which run it was.

    python -m linux.again shutdown     (by ph-app.service, while the VM goes off)"""

import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from harness.control import Control, held_retry
from harness.life_folder import harness_running, life_settings
from harness.power import VmPaths, generation_token

from . import paths

HERE = Path(__file__).resolve().parents[1]
FILE = paths.DATA / "host" / "at-work.json"
SWITCH = "continue_after_restart"
NETWORK_SECONDS = 60
SHUTDOWN_SECONDS = 260
UPDATE = "update"
ASK_SECONDS = 60
GENTLE_SECONDS = 900  # (the harness itself lets a reply or a tool finish for two minutes, then saves)
SHOWS_ITSELF_SECONDS = 1200
EMERGENCY = "An emergency stop is in force. Everything stays as it is, and nothing was installed."


def _write(said: dict, to: Path | None = None) -> None:
    to = to or FILE
    to.parent.mkdir(parents=True, exist_ok=True)
    new = to.with_suffix(f".{os.getpid()}")
    with new.open("w", encoding="utf-8") as file:
        json.dump(said, file)
        file.flush()
        os.fsync(file.fileno())
    held_retry(lambda: new.replace(to))


def _read(file: Path | None = None) -> dict | None:
    try:
        said = json.loads((file or FILE).read_text("utf-8"))
        return said if type(said["life"]) is str and type(said["counts"]) is str else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _files() -> tuple[Path, Path]:
    """Two runs can be at work, the two of a pair: one file for each."""
    return FILE, FILE.with_name("at-work-2.json")


def _noted() -> list[tuple[Path, dict]]:
    return [(file, said) for file in _files() if (said := _read(file)) is not None]


def _by_a_start(said: dict) -> bool:
    """Whether the start that wrote this is still there."""
    if type(by := said.get("by")) is not int:
        return False
    with contextlib.suppress(OSError):
        return b"linux.start" in Path(f"/proc/{by}/cmdline").read_bytes()
    return False


@contextlib.contextmanager
def _alone():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def _note(mine: dict) -> Path:
    """Into the file that this run has already, or one that no other run needs."""
    with _alone():
        noted = {file: _read(file) for file in _files()}
        for fits in (lambda said: said and said["life"] == mine["life"], lambda said: not said, lambda said: not _by_a_start(said)):
            if file := next((file for file, said in noted.items() if fits(said)), None):
                break
        _write(mine, file or FILE)
        return file or FILE


@contextlib.contextmanager
def at_work(life: Path, counts: str):
    """Around a run's whole work. A run that ended by itself, or was stopped, is not noted any more.
    A program that is killed leaves the note, as a power cut does."""
    mine, file = {"life": str(life), "counts": counts, "by": os.getpid()}, FILE
    with contextlib.suppress(OSError):
        file = _note(mine)
    try:
        yield
    finally:
        if _read(file) == mine:
            with contextlib.suppress(OSError):
                file.unlink()


def _counts(life: Path) -> str | None:
    s = life_settings(life)
    return generation_token(s, VmPaths.for_life(s))


def wanted(settings: dict) -> bool:
    return settings.get(SWITCH, True) is not False


def go_on(settings: dict, say) -> list[subprocess.Popen]:
    """At the start of the page's program: the run that was at work, or the two of a pair. None of them: an empty list."""
    with _alone():
        return [one for file, said in _noted() if (one := _goes_on(file, said, settings, say))]


def _goes_on(file: Path, said: dict, settings: dict, say) -> subprocess.Popen | None:
    life = Path(said["life"])
    try:
        s = life_settings(life)
        if harness_running(s.lock_path):  # (this program was started anew, and the run never ended)
            return None
        now = _counts(life)
    except Exception as error:
        say(f"the run that was at work could not be looked at ({type(error).__name__})")
        return None
    with contextlib.suppress(OSError):
        file.unlink()
    if now is None or now != said["counts"]:
        say("the run that was at work was stopped since, so it stays stopped")
        return None
    if not wanted(settings) and said.get("by") != UPDATE:
        say("the run that was at work is not started again: that is switched off")
        return None
    say("the run that was at work when the VM went off is started again")
    log = (paths.DATA / "host" / ("continued.log" if file == FILE else "continued-2.log")).open("wb")
    with log:
        return subprocess.Popen(
            [sys.executable, "-m", "linux.start", "--life", str(life), "--window-generation", now],
            cwd=HERE, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip


def _owner(life: Path, *words: str) -> list[str]:
    return [sys.executable, "-m", "harness.owner", "--life", str(life), "stop", *words]


def _all(commands: list[list[str]], seconds: float) -> list[int | None]:
    """All of them at the same time. What each ended with, None for one that had not ended by then."""
    ways = {"cwd": HERE, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL}
    done, until = [subprocess.Popen(words, **ways) for words in commands], time.monotonic() + seconds
    for one in done:
        with contextlib.suppress(subprocess.TimeoutExpired):
            one.wait(max(0.1, until - time.monotonic()))
    return [one.returncode for one in done]


def stop_for_update(say) -> str:
    """The run at work and its computer, or the two of a pair, are stopped as "Stop" on the page does it, but never by force:
    when one does not end, the update waits for another day. They are noted to go on. Why not, or nothing."""
    if not (noted := _noted()):
        return "The run that works was not started in the usual way. Stop it on the page first."
    runs = [(file, said, Path(said["life"])) for file, said in noted]
    before = {life: _counts(life) for _, _, life in runs}
    settings = {life: life_settings(life) for life in before}
    controls = [Control(s.control_dir) for s in settings.values()]

    def emergency() -> bool:
        return any(control.emergency() is not None for control in controls)

    if emergency():
        return EMERGENCY
    say("An update: the run is asked to stop gently")
    if any(_all([_owner(life, "--request-only") for life in before], ASK_SECONDS)):
        return "The run could not be asked to stop."
    until = time.monotonic() + GENTLE_SECONDS
    while any(harness_running(s.lock_path) for s in settings.values()):
        if time.monotonic() > until:
            return "The run was asked to stop, and it has not ended yet. It was not ended by force."
        time.sleep(1)
    if emergency():
        return EMERGENCY
    _all([_owner(life, "--with-machine") for life in before], SHUTDOWN_SECONDS)
    _have_ended(settings.values())
    # The two stops above are this update's own. With one more, before or meanwhile, somebody stopped the run on purpose,
    # and it stays stopped.
    for file, said, life in runs:
        now = _counts(life)
        if before[life] == said["counts"] and _own(now) == _own(before[life]) + 2 and not emergency():
            _write({"life": str(life), "counts": now, "by": UPDATE}, file)
    return ""


def _have_ended(settings) -> None:
    until = time.monotonic() + 10
    while any(harness_running(s.lock_path) for s in settings) and time.monotonic() < until:
        time.sleep(0.2)
    time.sleep(1)  # (its start takes its own note away in this moment)


def _own(counts: str | None) -> int:
    """How often the run itself was stopped until then: "7-8bb7a016+3-...", or "0" when it never was."""
    found = re.match(r"([0-9]+)(-[0-9a-f]+)?(\+|$)", counts or "")
    return int(found[1]) if found else -9


def shutdown() -> int:
    """The VM goes off: the run at work, or the two of a pair, are stopped gently with their computers, and noted to go on."""
    runs = {file: Path(said["life"]) for file, said in _noted() if _counts(Path(said["life"])) == said["counts"]}
    if not runs:
        return 0
    print("The VM goes off: the run is stopped gently.", flush=True)
    _all([_owner(life, "--with-machine") for life in runs.values()], SHUTDOWN_SECONDS)
    _have_ended([life_settings(life) for life in runs.values()])
    for file, life in runs.items():
        if (now := _counts(life)) is not None:
            _write({"life": str(life), "counts": now, "by": "shutdown"}, file)
    return 0


def goes_off() -> bool:
    """Whether the whole VM is shutting down, not only this service. While it does, the bus that answers
    this may be gone already, and then there is no answer: that counts as going off, too."""
    done = subprocess.run(["/usr/bin/systemctl", "is-system-running"], capture_output=True, text=True, check=False)
    state = done.stdout.strip() or "no answer"
    print(f"This program ends. The VM: {state}.", flush=True)
    return state not in ("running", "degraded", "starting", "initializing")


def _has_a_way(table: Path = Path("/proc/net/route")) -> bool:
    """Whether the VM has a way to other networks. Debian's own network service does not wait for it."""
    with contextlib.suppress(OSError):
        return any(line.split()[1:2] == ["00000000"] for line in table.read_text().splitlines()[1:])
    return False


def _being_started() -> bool:
    """Whether the owner pressed Start in the meantime."""
    return any(_by_a_start(said) for _, said in _noted())


def _soon(settings: dict, say) -> None:
    until = time.monotonic() + SHOWS_ITSELF_SECONDS
    while paths.UPDATE_JOURNAL.exists() and time.monotonic() < until:  # (a new version first has to show itself)
        time.sleep(0.5)
    until = time.monotonic() + NETWORK_SECONDS
    while not _has_a_way() and time.monotonic() < until:
        time.sleep(0.5)
    if not _being_started():
        go_on(settings, say)


def begin(settings: dict, say) -> None:
    """Never holds up the page."""
    threading.Thread(target=_soon, args=(settings, say), daemon=True).start()


if __name__ == "__main__":
    sys.exit(shutdown() if sys.argv[1:] == ["shutdown"] and goes_off() else 0)
