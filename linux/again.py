"""Going on after the VM was started again, and stopping gently before it goes off.

While a run works, one small file names it, with the stop counts of that moment. When the VM shuts
down, the run is stopped gently with its computer, and the file then holds the counts after that
stop. When the page's program starts and finds the file, it starts that run again, but only if no
stop of any kind was counted since: a run that you stopped, or that an emergency stop ended, stays
stopped. After a power cut it is the same file that says which run it was.

    python -m linux.again shutdown     (by ph-app.service, while the VM goes off)"""

import contextlib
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
GENTLE_SECONDS = 900  # (the harness itself lets a reply or a tool finish for two minutes, then saves)
SHOWS_ITSELF_SECONDS = 1200
EMERGENCY = "An emergency stop is in force. Everything stays as it is, and nothing was installed."


def _write(said: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    new = FILE.with_suffix(f".{os.getpid()}")
    with new.open("w", encoding="utf-8") as file:
        json.dump(said, file)
        file.flush()
        os.fsync(file.fileno())
    held_retry(lambda: new.replace(FILE))


def _read() -> dict | None:
    try:
        said = json.loads(FILE.read_text("utf-8"))
        return said if type(said["life"]) is str and type(said["counts"]) is str else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


@contextlib.contextmanager
def at_work(life: Path, counts: str):
    """Around a run's whole work. A run that ended by itself, or was stopped, is not noted any more.
    A program that is killed leaves the note, as a power cut does."""
    mine = {"life": str(life), "counts": counts, "by": os.getpid()}
    with contextlib.suppress(OSError):
        _write(mine)
    try:
        yield
    finally:
        if _read() == mine:
            with contextlib.suppress(OSError):
                FILE.unlink()


def _counts(life: Path) -> str | None:
    s = life_settings(life)
    return generation_token(s, VmPaths.for_life(s))


def wanted(settings: dict) -> bool:
    return settings.get(SWITCH, True) is not False


def go_on(settings: dict, say) -> subprocess.Popen | None:
    """At the start of the page's program. None: there is nothing to go on with."""
    if (said := _read()) is None:
        return None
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
        FILE.unlink()
    if now is None or now != said["counts"]:
        say("the run that was at work was stopped since, so it stays stopped")
        return None
    if not wanted(settings) and said.get("by") != UPDATE:
        say("the run that was at work is not started again: that is switched off")
        return None
    say("the run that was at work when the VM went off is started again")
    log = (paths.DATA / "host" / "continued.log").open("wb")
    with log:
        return subprocess.Popen(
            [sys.executable, "-m", "linux.start", "--life", str(life), "--window-generation", now],
            cwd=HERE, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        )  # fmt: skip


def stop_for_update(say) -> str:
    """The run at work and its computer are stopped as "Stop" on the page does it, but never by force: when the run
    does not end, the update waits for another day. It is noted to go on. Why not, or nothing."""
    if (said := _read()) is None:
        return "The run that works was not started in the usual way. Stop it on the page first."
    life = Path(said["life"])
    s, before = life_settings(life), _counts(life)
    control = Control(s.control_dir)
    if control.emergency() is not None:
        return EMERGENCY
    owner = [sys.executable, "-m", "harness.owner", "--life", str(life), "stop"]
    say("An update: the run is asked to stop gently")
    if subprocess.run([*owner, "--request-only"], cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=False).returncode:
        return "The run could not be asked to stop."
    until = time.monotonic() + GENTLE_SECONDS
    while harness_running(s.lock_path):
        if time.monotonic() > until:
            return "The run was asked to stop, and it has not ended yet. It was not ended by force."
        time.sleep(1)
    if control.emergency() is not None:
        return EMERGENCY
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run([*owner, "--with-machine"], cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       timeout=SHUTDOWN_SECONDS, check=False)  # fmt: skip
    until = time.monotonic() + 10
    while harness_running(s.lock_path) and time.monotonic() < until:
        time.sleep(0.2)
    time.sleep(1)  # (its start takes its own note away in this moment)
    # The two stops above are this update's own. With one more, before or meanwhile, somebody stopped the run on purpose,
    # and it stays stopped.
    now = _counts(life)
    if before == said["counts"] and _own(now) == _own(before) + 2 and control.emergency() is None:
        _write({"life": str(life), "counts": now, "by": UPDATE})
    return ""


def _own(counts: str | None) -> int:
    """How often the run itself was stopped until then: "7-8bb7a016+3-...", or "0" when it never was."""
    found = re.match(r"([0-9]+)(-[0-9a-f]+)?(\+|$)", counts or "")
    return int(found[1]) if found else -9


def shutdown() -> int:
    """The VM goes off: the run at work is stopped gently with its computer, and noted to go on."""
    if (said := _read()) is None:
        return 0
    life = Path(said["life"])
    if _counts(life) != said["counts"]:
        return 0
    print("The VM goes off: the run is stopped gently.", flush=True)
    stop = [sys.executable, "-m", "harness.owner", "--life", str(life), "stop", "--with-machine"]
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run(stop, cwd=HERE, stdin=subprocess.DEVNULL, timeout=SHUTDOWN_SECONDS, check=False)
    until = time.monotonic() + 10
    while harness_running(life_settings(life).lock_path) and time.monotonic() < until:
        time.sleep(0.2)
    time.sleep(1)  # (its start takes its own note away in this moment)
    if (now := _counts(life)) is not None:
        _write({"life": str(life), "counts": now, "by": "shutdown"})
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
    by = (_read() or {}).get("by")
    if type(by) is not int:
        return False
    with contextlib.suppress(OSError):
        return b"linux.start" in Path(f"/proc/{by}/cmdline").read_bytes()
    return False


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
