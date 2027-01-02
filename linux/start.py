"""Start a run: what `Start the model.cmd` does on Windows, in the same order.

    python -m linux.start --life <folder> [--window-generation <counts>]

First of all it reads the stop counts itself, before any other part of the harness runs. A stop that
is made after that is never undone by this start (harness/power.py). It notes the run as the one that
is at work, so that it can go on after the VM was started again (linux/again.py)."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from harness import place, power, startwindow

from . import again, paths

HERE = Path(__file__).resolve().parents[1]
MOVED, ALL_STOPPED = "moved", "all-stopped"


def say(words: str) -> None:
    print(words, flush=True)


def _count(path: Path) -> str:
    """As it stands there. "0": no stop was ever made. "": it cannot be read."""
    try:
        return path.read_text("ascii").splitlines()[0].strip()
    except FileNotFoundError:
        return "0"
    except (OSError, ValueError, IndexError):
        return ""


def _of_the_second(here: place.Place) -> dict:
    """The same of the second computer, for a run that has it (harness/power.py, SECOND_READ)."""
    second = place.second(here)
    if second.machine is None:
        return {}
    run = second.machine / "run"
    said = {power.SECOND_READ[0]: str(second.machine), power.SECOND_READ[1]: _count(run / "stop-generation") or "unreadable"}
    if (run / "window-generation").exists():
        said[power.SECOND_WINDOW_READ] = _count(run / "window-generation") or "unreadable"
    return said


def counts(life: Path) -> str | None:
    """The whole token of the stops until now, or None with the reason said."""
    own, here = _count(life / "data" / "control" / "stop-generation"), place.HERE
    if here.problem or here.folder is None:
        say(f"Where the AI's computer is could not be read ({here.problem}), so the run was not started.")
        return None
    env = {**os.environ, "HARNESS_COPY_COUNT_READ": _count(here.folder / "stop-generation") or "unreadable"}
    ask = [sys.executable, "-m", "harness.power", "--life", str(life), "generation"]
    if here.machine:
        run = here.machine / "run"
        if (run / "window-generation").exists():
            env["HARNESS_WINDOW_COUNT_READ"] = _count(run / "window-generation") or "unreadable"
        env |= _of_the_second(here)
        ask += ["--machine-folder-read", str(here.machine),
                "--machine-count-read", _count(run / "stop-generation")]  # fmt: skip
    done = subprocess.run(ask, cwd=HERE, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    began = done.stdout.strip()
    if not began or done.returncode:
        say("The stop count of this run could not be read, so it was not started.")
        return None
    if began in (MOVED, ALL_STOPPED):
        say("A stop was made as this start began, so the run was not started.")
        return None
    if began.partition("+")[0] != own:
        say("A stop was made as this start began, so the run was not started.")
        return None
    return began


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m linux.start", allow_abbrev=False)
    parser.add_argument("--life", type=Path, required=True)
    parser.add_argument("--window-generation", default="")
    given = parser.parse_args(argv)
    if not given.life.is_absolute():
        say("The run's folder needs its full path.")
        return 1
    if paths.UPDATE_JOURNAL.exists():
        say("The harness is being updated at this moment, so the run was not started. Try again in a few minutes.")
        return 1
    if (began := counts(given.life)) is None:
        return 1
    if given.window_generation and given.window_generation != began:
        say("A stop count changed after Start was requested, so the run was not started.")
        return 1
    if subprocess.call([sys.executable, "-m", "harness.startguard", "--life", str(given.life)], cwd=HERE):
        return 1
    machine = str(place.HERE.machine or "")
    if (second := place.second()).machine is not None:
        os.environ[power.SECOND_READ[0]] = str(second.machine)
    with again.at_work(given.life, began):
        return startwindow.main(["--life", str(given.life), "run", "--began-generation", began,
                                 "--machine-folder-read", machine])  # fmt: skip


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
