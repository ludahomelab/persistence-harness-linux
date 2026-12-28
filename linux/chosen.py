"""The folder of the run whose page is open now, for the owner's command in the console."""

import sqlite3
import sys

from app import first_run
from app.host import REGISTRY
from harness import no_run

from . import paths


def folder():
    db = sqlite3.connect(f"file:{paths.DATA / 'storage' / REGISTRY}?mode=ro", uri=True, timeout=10)
    try:
        key, kind = db.execute(
            "SELECT run_key, kind FROM runs WHERE run_key=(SELECT run_id FROM choices ORDER BY version DESC LIMIT 1)"
        ).fetchone()
    finally:
        db.close()
    if key == no_run.KEY:
        return None
    if kind == "initial":
        return paths.DATA / first_run.FOLDER
    home, start = {"prepared": ("prepared", "run-"), "branch": ("branches", "branch-")}[kind]
    return paths.DATA / "storage" / home / f"{start}{key}"


if __name__ == "__main__":
    found = folder()
    if found is None or not found.is_dir():
        sys.exit("No run is open. Make one on the page.")
    print(found)
