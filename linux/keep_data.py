#!/usr/bin/python3 -I
"""A copy of what a new version could change before it is known to work: the databases and the small settings files.

    keep_data.py size <open run>    how many bytes: {"must": n, "all": n}
    keep_data.py keep <open run>    make the copy (paths.KEPT); the other runs' databases only if they fit
    keep_data.py back               put it back, over what is there
    keep_data.py away               delete it

Run by the installer as the harness's own account, never as root: everything here belongs to that account. The page's
program is stopped meanwhile, so each file is whole. A run's disks, checkpoints and backups are not in it: no version
touches them when it starts. Standard library only."""

import filecmp
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402

PASSED_BY = {"checkpoints", "backups", "world", "pictures", "logs", "models", "files"}
BESIDE = ("-wal", "-shm", "-journal")
SMALL, SETTINGS = 2**20, (".json", ".toml", ".txt")
ROOM = 300 * 2**20  # (this much stays free in any case)
FACTS = "facts.json"


def _database(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(16) == b"SQLite format 3\0"


def wanted(data: Path, chosen: str) -> tuple[list[Path], list[Path]]:
    """What must be in the copy, and the databases of runs that are not open."""
    must, more = [], []
    homes = {data / "storage" / name for name in ("prepared", "branches")}
    for at, folders, files in os.walk(data):
        at = Path(at)
        folders[:] = [name for name in folders if name not in PASSED_BY and not (at / name).is_symlink()]
        run = next((one for one in (at, *at.parents) if one.parent in homes), None)
        to = must if run is None or str(run) == chosen else more
        names = set(files)
        for name in files:
            path = at / name
            if path.is_symlink() or not path.is_file():
                continue
            if any(name.endswith(end) and name[: -len(end)] in names for end in BESIDE):
                continue  # (goes with its database)
            if _database(path):
                to += [path, *(at / (name + end) for end in BESIDE if name + end in names)]
            elif path.suffix in SETTINGS and path.stat().st_size <= SMALL:
                to.append(path)
    return must, more


def _bytes(files: list[Path]) -> int:
    return sum(path.stat().st_size for path in files)


def keep(data: Path, kept: Path, chosen: str) -> str:
    """Why there is no copy, or nothing."""
    away(kept)
    must, more = wanted(data, chosen)
    free = shutil.disk_usage(data).free - ROOM
    if _bytes(must) > free:
        return f"{_bytes(must) / 1e9:.1f} GB are needed for a copy of the runs' databases"
    files = must + more if _bytes(must) + _bytes(more) <= free else must
    kept.mkdir(mode=0o700)
    for number, path in enumerate(files):
        shutil.copy2(path, kept / str(number))
    facts = {"data": str(data), "files": [str(path.relative_to(data)) for path in files]}
    os.sync()
    new = kept / f"{FACTS}.new"
    with new.open("w", encoding="utf-8") as file:
        json.dump(facts, file)
        file.flush()
        os.fsync(file.fileno())
    new.replace(kept / FACTS)
    return ""


def _put_back(copy: Path, path: Path) -> None:
    """What is as it was stays untouched. Else its content is written into the same file: the harness knows some files by
    their number on the disk (harness/run_library.py), and another file under the same name would not be taken for it."""
    if path.is_file() and not path.is_symlink():
        if filecmp.cmp(copy, path, shallow=False):
            return
        with copy.open("rb") as source, path.open("r+b") as target:
            shutil.copyfileobj(source, target, 2**20)
            target.truncate()
        shutil.copystat(copy, path)
        return
    path.unlink(missing_ok=True)
    shutil.copy2(copy, path)


def back(data: Path, kept: Path) -> bool:
    """False: there is no whole copy. It can be done again when it was broken off."""
    try:
        facts = json.loads((kept / FACTS).read_text("utf-8"))
    except (OSError, ValueError):
        return False
    names = set(facts["files"])
    for number, name in enumerate(facts["files"]):
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        for end in BESIDE:
            if name + end not in names:
                (data / (name + end)).unlink(missing_ok=True)
        _put_back(kept / str(number), path)
    os.sync()
    return True


def away(kept: Path) -> None:
    (kept / FACTS).unlink(missing_ok=True)
    shutil.rmtree(kept, ignore_errors=True)


def main(argv: list[str]) -> int:
    match argv:
        case ["size", chosen]:
            must, more = wanted(paths.DATA, chosen)
            print(json.dumps({"must": _bytes(must), "all": _bytes(must + more)}))
        case ["keep", chosen]:
            if why := keep(paths.DATA, paths.KEPT, chosen):
                print(why, file=sys.stderr)
                return 1
        case ["back"]:
            print("back" if back(paths.DATA, paths.KEPT) else "no copy")
        case ["away"]:
            away(paths.KEPT)
        case _:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main(sys.argv[1:]))
