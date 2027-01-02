"""The emergency stop's second way, when the first (harness/power.py) did not begin or did not end.

    /usr/bin/python3 -I /opt/persistence-harness/linux/emergency.py

It needs nothing of the harness: not its Python packages, not its settings, not the page. Only the
standard library, the kernel's own list of processes, and the small service that runs as root. Each
step goes on whatever became of the one before:

    0  the marks and the counts that keep everything stopped, also for a start already on its way
    1  the AI's way out is cut: the web filter and its tunnel are ended
    2  every program of the harness that thinks or starts something is ended
    3  the AI's computer is frozen where it is; if that fails, it is ended

What is left is looked for once more, and said. 0: everything is stopped."""

import json
import os
import pwd
import re
import signal
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402

THINKS = ("harness.run", "harness.supervise", "harness.startwindow", "linux.start", "linux.machine")


def say(words: str) -> None:
    print(words, flush=True)


def _uid() -> int:
    return pwd.getpwnam(paths.HARNESS).pw_uid


def programs() -> dict[int, tuple[str, list[str]]]:
    """Every process of the harness's own account: its program file and its words."""
    found = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            if entry.stat().st_uid != _uid():
                continue
            words = (entry / "cmdline").read_bytes().decode("utf-8", "replace").split("\0")[:-1]
            if words:
                found[int(entry.name)] = os.readlink(entry / "exe"), words
        except OSError:
            continue
    return found


def _module(words: list[str]) -> str:
    return words[words.index("-m") + 1] if "-m" in words[:-1] else ""


def thinking(seen: dict) -> list[int]:
    return [pid for pid, (_, words) in seen.items() if _module(words) in THINKS]


def ways_out(seen: dict, keeper: bool = False) -> list[int]:
    """The web filter and its tunnel. Their keeper (vm/supervise.py) begins none again while the mark is
    there, and the AI's computer ends with it. So it is left, or all that was open there would be lost.
    `keeper`: the mark could not be written, and then it goes, too."""
    own = tuple(f"{one.machine}/egress-python/" for one in paths.COMPUTERS)
    keys = [f"{one.machine}/keys/" for one in paths.COMPUTERS]
    return [
        pid for pid, (image, words) in seen.items()
        if (image.startswith(own) and (keeper or not any(word.endswith("/supervise.py") for word in words)))
        or (image.endswith("/ssh") and "-R" in words and any(one in " ".join(words) for one in keys))
    ]  # fmt: skip


def lives(seen: dict) -> list[Path]:
    """Every run that one of these programs names."""
    found = {}
    for _, words in seen.values():
        for at, word in enumerate(words[:-1]):
            if word == "--life" and words[at + 1].startswith("/"):
                found[Path(words[at + 1])] = None
    return [life for life in found if (life / "life.toml").is_file()]


def _write(path: Path, text: str) -> None:
    """As the harness's account would: this can run as root, and the folder is not root's."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(f"{path.name}.{os.getpid()}")
    new.write_text(text, "ascii")
    new.replace(path)


def _count(path: Path) -> None:
    try:
        number = int(re.match(r"[0-9]+", path.read_text("ascii"))[0])
    except (OSError, ValueError, TypeError):
        number = int(time.time())
    _write(path, f"{number + 1}-{os.urandom(4).hex()}\n")


def marks(seen: dict) -> bool:
    runs = lives(seen)
    of = f" (life {runs[0]})" if runs else ""  # (harness/power.py, _marked_by_other)
    good, mark = True, f"emergency stop at {time.strftime('%Y-%m-%d %H:%M:%S')}{of}\nid {os.urandom(8).hex()}\n"
    places = [(life / "data" / "control" / "emergency", life / "data" / "control" / "stop-generation")
              for life in runs]  # fmt: skip
    places += [(one.machine / "emergency-stop.txt", one.machine / "run" / "stop-generation")
               for one in paths.COMPUTERS if one is paths.FIRST or one.machine.is_dir()]  # fmt: skip
    for file, count in places:
        try:
            _write(file, mark)
            _count(count)
        except OSError as error:
            good = False
            say(f"  a mark could not be written ({error.strerror})")
    try:
        _count(paths.DATA / "stop-generation")
    except OSError:
        good = False
    return good


def end(pids: list[int]) -> None:
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            continue
        except OSError as error:
            say(f"  process {pid} could not be ended ({error.strerror})")


def ask(do: str, **more) -> tuple[dict | None, str]:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(40)
            s.connect(str(paths.ROOT_SOCKET))
            s.sendall(json.dumps({"do": do, **more}).encode() + b"\n")
            with s.makefile("rb") as lines:
                said = json.loads(lines.readline(65536))
        return (said, "") if said.get("ok") is True else (None, str(said.get("why")))
    except (OSError, ValueError) as error:
        return None, f"the service that runs as root did not answer ({type(error).__name__})"


def _as_the_harness() -> None:
    """Root needs none of its rights here: the marks are the harness's own files."""
    if os.geteuid() == 0:
        who = pwd.getpwnam(paths.HARNESS)
        os.setgroups([who.pw_gid])
        os.setresgid(who.pw_gid, who.pw_gid, who.pw_gid)
        os.setresuid(who.pw_uid, who.pw_uid, who.pw_uid)


def main() -> int:
    _as_the_harness()
    os.umask(0o077)
    say("EMERGENCY STOP, the second way")
    seen = programs()
    say("0. Marks that keep everything stopped")
    good = marks(seen)
    say("1. The AI's way out is cut")
    end(ways_out(seen, not good))
    say("2. The run is ended")
    end(thinking(seen))
    say("3. The AI's computer is frozen, and the second one if there is one")
    for one in paths.COMPUTERS:
        status, why = ask("status", computer=one.number)
        if status and status["on"] and not status["frozen"]:
            frozen, why = ask("freeze", computer=one.number)
            if frozen is None:
                say(f"  not frozen ({why}), so it is ended")
                ask("off", computer=one.number)
    end(ways_out(programs(), not good))  # (its keeper may have begun a new one in the meantime)
    time.sleep(0.5)
    end(thinking(programs()))
    time.sleep(0.5)
    left = programs()
    found = [ask("status", computer=one.number) for one in paths.COMPUTERS]
    unknown = next((why for status, why in found if status is None), None)
    still = [name for name, there in (
        ("a program of a run", thinking(left)),
        ("a way out of the AI", ways_out(left, not good)),
        ("the AI's computer", any(status is not None and status["on"] and not status["frozen"] for status, _ in found)),
    ) if there]  # fmt: skip
    if unknown is not None:
        say(f"RESULT: NOT KNOWN whether the AI's computer still works: {unknown}. Shut the VM down in Proxmox.")
        return 1
    if still:
        say(f"RESULT: NOT everything is stopped. Still there: {', '.join(still)}. Shut the VM down in Proxmox.")
        return 1
    say("RESULT: everything is stopped." if good else "RESULT: everything is stopped, but NOT every mark was written.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
