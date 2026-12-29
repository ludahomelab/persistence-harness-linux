"""The run's archive while the page has it open. Off Windows a program that opens and closes an SQLite file as a plain
file gives up every lock that it holds there. The next program to close the archive then deletes its log under the page,
which reads old or mixed entries from then on. All data here is made up."""

import hashlib
import importlib.util
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from harness import checkpoint_load
from ui.db import ReadOnlyDb

ROOT = Path(__file__).resolve().parents[1]
LINUX = sys.platform == "linux"
# A run at work: a program of its own, that writes into the archive and ends.
RUN = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA journal_mode=WAL")
db.execute("CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, text TEXT)")
for _ in range(int(sys.argv[2])):
    db.execute("BEGIN")
    db.executemany("INSERT INTO items(text) VALUES(?)", [("made up " * 200,)] * 20)
    db.execute("UPDATE items SET text = text || 'x'")
    db.execute("COMMIT")
db.close()
"""


def checkpoint_script():
    said = importlib.util.spec_from_file_location("checkpoint_script", ROOT / "scripts" / "checkpoint.py")
    module = importlib.util.module_from_spec(said)
    sys.modules[said.name] = module
    said.loader.exec_module(module)
    return module


@unittest.skipUnless(LINUX, "for Linux")
class WhileThePageIsOpen(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.life = Path(temp.name).resolve() / "run"
        self.archive = self.life / "data" / "life.db"
        self.archive.parent.mkdir(parents=True)
        self.run_works()
        self.page = ReadOnlyDb(self.archive)
        self.addCleanup(self.page.close)
        self.script = checkpoint_script()

    def run_works(self, rounds=2):
        subprocess.run([sys.executable, "-c", RUN, self.archive, str(rounds)], check=True)

    def log(self):
        return os.stat(f"{self.archive}-wal").st_ino

    def look(self):
        """What the page shows, and what is there."""
        ask = "SELECT COUNT(*), MAX(id), SUM(LENGTH(text)) FROM items"
        shown = tuple(self.page.rows(ask)[0])
        with sqlite3.connect(f"{self.archive.as_uri()}?mode=ro", uri=True) as db:
            there = db.execute(ask).fetchone()
        db.close()
        return shown, there

    def the_page_goes_on(self):
        """The run is started and stopped twice more, and the page reads what is there."""
        shown, there = self.look()
        self.assertEqual(shown, there)
        log = self.log()
        self.run_works()
        self.assertEqual(self.log(), log, "the archive's log was deleted while the page had it open")
        self.run_works(5)
        shown, there = self.look()
        self.assertEqual(shown, there)

    def test_nothing_happens_to_it(self):
        self.look()
        self.the_page_goes_on()

    def test_back_to_a_checkpoint(self):
        self.look()
        stage = self.life.parent / "stage"
        (stage / "data").mkdir(parents=True)
        self.script.copy_database(self.archive, stage / "data" / "life.db")
        self.run_works()
        self.look()
        digest = hashlib.sha256((stage / "data" / "life.db").read_bytes()).hexdigest()
        loading = checkpoint_load.Loading(self.life, self.script, lambda _name: False)
        loading._files(stage, {"data/life.db": digest})
        self.assertEqual(self.look()[0][0], 40)
        self.the_page_goes_on()

    def test_a_checkpoint_of_a_stopped_run(self):
        self.look()
        saved = self.life.parent / "saved.db"
        self.script._copy_sqlite(self.archive, saved)
        with sqlite3.connect(saved) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM items").fetchone(), (40,))
        db.close()
        self.the_page_goes_on()

    def test_a_log_that_was_deleted_all_the_same(self):
        """The second guard: the page sees that the files are others now, and opens them anew."""
        self.look()
        with self.archive.open("rb"):
            pass
        self.run_works()
        self.run_works(5)
        shown, there = self.look()
        self.assertEqual(shown, there)


if __name__ == "__main__":
    unittest.main()
