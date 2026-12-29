"""Does any program of the harness open a database of a run as a plain file, while it has it open through SQLite? Off
Windows that takes away its locks (tests/test_open_archive.py). In the test VM every program of the harness writes down
what it opens, by Python's own audit events.

    python3 opens.py on      from now on (after the installer)
    python3 opens.py said    what was seen, and whether it is in order

As root on the test machine."""

import json
import os
import pwd
import subprocess
import sys
from collections import Counter
from pathlib import Path

SITE = "/opt/persistence-harness-python/lib"
SEEN = Path("/var/lib/persistence-harness/seen-by-the-test")
HOOK = r"""
import json, os, re, sys, threading, time, traceback
SEEN = "/var/lib/persistence-harness/seen-by-the-test"
LIVE = re.compile(r"/data/storage/[^/?]+/[^/?]+/data/(?:machine-files/)?[^/?]+\.db(?:-wal|-shm)?(?=$|\?)")
busy = threading.local()
BEGAN = time.time_ns()  # a number of a program comes back after a restart of the VM
def watch(event, args):
    if event not in ("open", "sqlite3.connect") or getattr(busy, "now", False):
        return
    said = args[0]
    said = os.fsdecode(said) if isinstance(said, (str, bytes, os.PathLike)) else ""
    if ".db" not in said or not LIVE.search(said):
        return
    busy.now = True
    try:
        at = [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in traceback.extract_stack(limit=9)[:-1]]
        with open(f"{SEEN}/{BEGAN}-{os.getpid()}.jsonl", "a") as out:
            out.write(json.dumps({"event": event, "what": said, "at": at, "program": " ".join(sys.orig_argv)[:160]}) + "\n")
    except OSError:
        pass
    finally:
        busy.now = False
sys.addaudithook(watch)
"""


def on() -> None:
    who = pwd.getpwnam("persistence")
    SEEN.mkdir(exist_ok=True)
    os.chown(SEEN, who.pw_uid, who.pw_gid)
    folder = next(Path(SITE).glob("python3*/site-packages"))
    (folder / "ph_test_opens.py").write_text(HOOK)
    (folder / "ph_test_opens.pth").write_text("import ph_test_opens\n")
    subprocess.run(["systemctl", "restart", "ph-app"], check=True)


def name(what: str) -> str:
    return what.removeprefix("file:").partition("?")[0]


def read(file: Path) -> tuple[list, int]:
    """The lines of one program, and how many a power cut spoiled: zeros where the disk had not written yet, or a last
    line that is cut off. Any other line that cannot be read is an error."""
    rows, spoiled, lines = [], 0, file.read_bytes().split(b"\n")
    for number, line in enumerate(lines):
        if not line:
            continue
        if b"\0" in line or (number == len(lines) - 1):
            spoiled += 1
            continue
        rows.append(json.loads(line))
    return rows, spoiled


def said() -> int:
    programs, lost, plain, both, writers = 0, 0, Counter(), Counter(), Counter()
    for file in SEEN.glob("*.jsonl"):
        rows, spoiled = read(file)
        programs, lost = programs + 1, lost + spoiled
        by_sqlite = {name(row["what"]) for row in rows if row["event"] == "sqlite3.connect"}
        for row in rows:
            what, at = name(row["what"]), " < ".join(reversed(row["at"][-4:]))
            if row["event"] == "open":
                known = what.removesuffix("-wal").removesuffix("-shm") in by_sqlite
                (both if known else plain)[f"{Path(what).name}: {at} ({row['program'][-60:]})"] += 1
            elif "mode=ro" not in row["what"]:
                writers[f"{Path(what).name}: {' < '.join(reversed(row['at'][-3:]))} ({row['program'][-60:]})"] += 1
    for title, found in (("may write", writers), ("plain, by a program without a connection of its own", plain), ("PLAIN AND THROUGH SQLITE", both)):
        print(f"-- {title}: {len(found)}")
        for line, times in found.most_common(40):
            print(f"   {times:5} {line[:330]}")
    good = programs and not both
    print(f"{'PASS' if good else 'FAIL'}  no program opens a database of a run as a plain file while it has it open: {programs} programs looked at, "
          f"{lost} lines lost to a power cut")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(on() if sys.argv[1] == "on" else said())
