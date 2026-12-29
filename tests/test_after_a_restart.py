"""The system numbers its disks anew at each start, so a run is known by what stays: its place, the number of each file
and the moment it was made. Runs of a version that wrote the number of the disk down come along. All data here is made
up."""

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from harness import owner_automation, place, run_library, run_selection
from harness.config import Settings
from harness.run_selection import RunChanged, SelectionConflict, SelectionError
from harness.world import runs as cut_runs

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("a" * 32, "b" * 32)
SETTINGS = b'lock_settings = true\ndoor = "none"\n# made up\n'


def as_written_before(number: int):
    """As every version up to 1.2.1-1 did it, on a disk with this number."""
    return mock.patch.multiple(place, disk=lambda _info: number, made=lambda _path, _info: None)


@unittest.skipUnless(sys.platform == "linux", "for Linux")
class Runs(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=os.environ.get("RESTART_TEST_FOLDER"))
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name).resolve() / "data"
        self.data.mkdir()
        self.storage = self.data / "storage"
        self.now = self.data.stat().st_dev

    def runs(self, **more):
        return run_selection.RunSelection.of_application(
            None, self.storage / "registry", initial=self.data / "first-run", prepared=self.storage / "prepared",
            branches=self.storage / "branches", **more)  # fmt: skip

    def folder(self, key):
        return self.storage / "prepared" / f"run-{key}"

    def make(self, number):
        """Two runs, the first with an archive, as a version from before made them."""
        from linux import first

        with as_written_before(number):
            first.make(self.data)
            with self.runs()._connect() as db:
                for key in KEYS:
                    run = self.folder(key)
                    for folder in (run, run / "data", run / "world"):
                        folder.mkdir()
                    (run / "life.toml").write_bytes(SETTINGS)
                    if key == KEYS[0]:
                        with closing(sqlite3.connect(run / "data" / "life.db")) as archive:
                            archive.execute("CREATE TABLE state (key TEXT, value TEXT)")
                    signature, archive, *_ = run_selection._inspect(run, stopped=False)
                    db.execute("INSERT INTO runs (run_key,name,kind,signature,archive) VALUES (?,'Made up','prepared',?,?)", (key, signature, archive))  # fmt: skip

    def resolve(self, key, service=None):
        service = service or self.runs()
        with service._connect() as db:
            return service._resolve(db, key, KEYS[0], stopped=False)[0]

    def registered(self):
        with closing(sqlite3.connect(self.storage / "registry" / "run-selection.db")) as db:
            return db.execute("SELECT roots FROM binding").fetchall() + db.execute("SELECT * FROM runs WHERE run_key IN (?,?) ORDER BY run_key", KEYS).fetchall()  # (the place for no run is made anew at each start)

    def test_what_is_written_down_has_no_number_of_a_disk(self):
        file = self.data / "file.txt"
        file.write_text("made up")
        first, inode, made = run_library._identity(file)
        self.assertEqual((first, inode), (0, file.stat().st_ino))
        self.assertAlmostEqual(made / 1e9, time.time(), delta=60)
        file.write_text("changed")
        self.assertEqual(run_library._identity(file), (0, inode, made))

    def test_no_other_place_keeps_the_number_of_a_disk(self):
        # (backup_places and ownerview compare two at one moment, run_prepare within one start of the program)
        known = {"harness/place.py": 2, "harness/backup_places.py": 2, "harness/ownerview.py": 1, "harness/run_prepare.py": 1}
        found = {}
        for part in ("app", "harness", "ui", "linux", "scripts", "vm"):
            for path in (ROOT / part).rglob("*.py"):
                if count := path.read_text("utf-8").count("st_dev") - path.read_text("utf-8").count("(st_dev)"):
                    found[path.relative_to(ROOT).as_posix()] = count
        self.assertEqual(found, known)

    def test_runs_from_before_come_along(self):
        """With the number that the disk has now, and with others that it may have had."""
        for number in (self.now, os.makedev(8, 1), os.makedev(8, 33), os.makedev(253, 1), os.makedev(259, 3), 51):
            with self.subTest(number=number):
                self.make(number)
                before = self.registered()
                for key in KEYS:
                    self.assertEqual(self.resolve(key), self.folder(key))
                after = self.registered()
                self.assertNotEqual(before, after)
                self.runs()
                self.assertEqual(self.registered(), after)
                with mock.patch.object(place, "known_before", side_effect=AssertionError):  # (it is done once)
                    for key in KEYS:
                        self.resolve(key)
                shutil.rmtree(self.data)
                self.data.mkdir()

    def test_a_run_that_is_not_there_at_first_comes_along_later(self):
        self.make(os.makedev(8, 17))
        away = self.data / "away"
        self.folder(KEYS[1]).rename(away)
        with self.assertRaises(SelectionError):
            self.resolve(KEYS[1])
        away.rename(self.folder(KEYS[1]))
        self.assertEqual(self.resolve(KEYS[1]), self.folder(KEYS[1]))

    def test_what_differs_in_more_is_refused(self):
        for number in (self.now, os.makedev(8, 17)):
            with self.subTest(number=number):
                self.make(number)
                (self.folder(KEYS[1]) / "life.toml").write_bytes(SETTINGS + b"# more\n")
                archive = self.folder(KEYS[0]) / "data" / "life.db"
                shutil.copy2(archive, archive.with_name("other.db"))
                archive.with_name("other.db").replace(archive)
                for _ in range(2):
                    with self.assertRaises(RunChanged):
                        self.resolve(KEYS[1])
                    with self.assertRaises(SelectionConflict):
                        self.resolve(KEYS[0])
                shutil.rmtree(self.data)
                self.data.mkdir()

    def test_another_place_is_refused(self):
        """A copy of everything under the same name, before and after the runs were taken over."""
        for renewed in (False, True):
            with self.subTest(renewed=renewed):
                self.make(self.now)
                if renewed:
                    self.runs()
                shutil.copytree(self.data, self.data.with_name("copy"))
                self.data.rename(self.data.with_name("was"))
                self.data.with_name("copy").rename(self.data)
                with self.assertRaises(SelectionConflict):
                    self.runs()
                shutil.rmtree(self.data)
                self.data.with_name("was").rename(self.data)
                self.assertEqual(self.resolve(KEYS[0]), self.folder(KEYS[0]))
                shutil.rmtree(self.data)
                self.data.mkdir()

    def test_another_file_with_the_same_number_is_refused(self):
        """File systems give the numbers of files again. The moment it was made tells them apart."""
        self.make(self.now)
        self.resolve(KEYS[0])
        real = place.made
        with mock.patch.object(place, "made", lambda path, info: (at := real(path, info)) and at + 1), self.assertRaises(SelectionConflict):
            self.runs()

    def test_a_save_of_settings_that_was_broken_off(self):
        """Both ends of it, from before: the settings that it had, or the new ones."""
        for new in (False, True):
            with self.subTest(new=new):
                number, changed = os.makedev(8, 17), SETTINGS + b"# more\n"
                self.make(number)
                run = self.folder(KEYS[1])
                with as_written_before(number), self.runs()._connect() as db:
                    db.execute("INSERT INTO settings_saves VALUES (?,?)", (KEYS[1], run_selection._with_settings(run, changed)))
                if new:
                    (run / "life.toml").write_bytes(changed)
                for _ in range(2):
                    self.assertEqual(self.resolve(KEYS[1]), run)
                shutil.rmtree(self.data)
                self.data.mkdir()

    def test_two_disks(self):
        """The places for the runs on two disks, and one more was put in front: both have moved on by one."""
        text = "((<disk 2065>, 5, None), (<disk 2081>, 6, None))"
        with place._before():
            self.assertEqual(repr(place.disk(os.stat_result((0, 5, 2065, *(0,) * 7)))), "<disk 2065>")
        for was in ("((2049, 5, None), (2065, 6, None))", "((2081, 5, None), (2065, 6, None))", "((2065, 5, None), (66305, 6, None))"):
            self.assertTrue(place.known_before(lambda: text, was.__eq__), was)
        self.assertFalse(place.known_before(lambda: text, "((2049, 5, None), (2065, 7, None))".__eq__))

    def test_planned_messages_and_the_plan_of_checks(self):
        self.make(self.now)
        run, home = self.folder(KEYS[0]), self.storage / "drafts"
        settings = Settings(data_dir=run / "data", world_dir=run / "world", lock_settings=True)
        for number in (self.now, os.makedev(8, 17)):
            with self.subTest(number=number):
                now = time.time()
                with as_written_before(number), mock.patch.object(owner_automation.owner, "messages_disabled", return_value=False):
                    before = owner_automation.OwnerAutomation(settings, run, home)
                    before.create(hashlib.md5(str(number).encode()).hexdigest(), "Made up.", now + 3600, now)
                    before.set_check_plan(7, before.check_plan().revision)
                after = owner_automation.OwnerAutomation(settings, run, home)
                self.assertNotEqual(after.run_key, before.run_key)
                self.assertEqual({one.run_key for one in after.messages()}, {after.run_key})
                self.assertEqual(after.check_plan().every_days, 7)
                (home / owner_automation.FILE).unlink()
        with as_written_before(self.now):
            other = owner_automation.OwnerAutomation(settings, run, home)
            other.run_key = "c" * 32  # (another run's)
            other.set_check_plan(7, 0)
        after = owner_automation.OwnerAutomation(settings, run, home)
        self.assertEqual(after.check_plan().every_days, 0)

    def test_the_record_of_commands(self):
        folder = self.data / cut_runs.FOLDER
        folder.mkdir()
        ledger, token = cut_runs.Ledger(folder), "0" * 32
        for number in (self.now, os.makedev(8, 17)):
            with as_written_before(number):
                was = ledger._identity()
            (folder / f"{token}.json").write_text(json.dumps({"token": token, "began": 1.0, "ledger": was}))
            self.assertEqual([one["token"] for one in ledger.entries()], [token] if cut_runs._TOKEN.fullmatch(token) else [])
        (folder / f"{token}.json").write_text(json.dumps({"token": token, "began": 1.0, "ledger": "0" * 64}))
        self.assertEqual(ledger.entries(), [])


if __name__ == "__main__":
    unittest.main()
