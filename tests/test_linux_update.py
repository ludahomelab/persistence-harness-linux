"""An update of the Linux harness from its page (linux/updater.py, transaction.py, updates_here.py, releases.py), without
a VM: with folders of the test's own. The same in a real VM is tests/linux_vm/update.py."""

import hashlib
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LINUX = sys.platform == "linux"
if LINUX:
    from linux import again, install, keep_data, paths, releases, rootd, transaction, updater, updates_here

COMMIT = "a" * 40


def text(**changed) -> bytes:
    return json.dumps({"form": 1, "version": "1.2.1-2", "commit": COMMIT, "built": 2000000000, "size": 10, "sha256": "b" * 64, "notes": "New."} | changed).encode()


def program(at: Path, version: str = "1.2.1-1", built: int = 1900000000, commit: str = COMMIT) -> Path:
    (at / "linux").mkdir(parents=True, exist_ok=True)
    if version:
        (at / "linux" / "release.json").write_text(json.dumps({"version": version, "notes": "What is new."}))
    (at / "BUILD.txt").write_text(f"The build:\ncommit {commit}\ntime {built} (2030)\n" if built else "$Format:commit %H$\n")
    return at


class Folders(unittest.TestCase):
    """Every place of linux/paths.py that an update knows, in a folder of the test."""

    def setUp(self):
        self.at = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("update", "run", "home/data/host", "units/multi-user.target.wants", "units/sockets.target.wants", "etc"):
            (self.at / name).mkdir(parents=True)
        update, run = self.at / "update", self.at / "run"
        places = {"CODE": self.at / "opt", "VENV": self.at / "opt-python", "HOME": self.at / "home", "DATA": self.at / "home" / "data",
                  "UPDATE": update, "UPDATE_JOURNAL": update / "journal.json", "UPDATE_LAST": update / "last.json", "UPDATE_RUN": run,
                  "UPDATE_STATE": run / "state.json", "UPDATE_SOCKET": run / "ask.sock", "KEPT": self.at / "home" / "kept"}  # fmt: skip
        self.enterContext(mock.patch.multiple(paths, **places))
        self.enterContext(mock.patch.multiple(
            transaction, UNITS=self.at / "units", BUSY=update / "busy", SAVED=update / "saved", WORK=update / "work", LOCK=update / "lock",
            NEW_CODE=self.at / "opt.new", NEW_VENV=self.at / "opt-python.new", OLD_CODE=self.at / "opt.old", FILES=(self.at / "etc" / "command",),
            systemctl=self.systemctl, as_harness=self.as_harness, data=self.keep, open_run=lambda: str(self.run_of("open")), at_work=lambda: self.work))  # fmt: skip
        self.asked, self.work, self.system = [], "", "running"

    def run_of(self, name):
        return self.at / "home" / "data" / "storage" / "prepared" / f"run-{name}"

    def systemctl(self, *words, **_more):
        self.asked.append(words)
        return self.system if words == ("is-system-running",) else ""

    def as_harness(self, *_argv, **_more):
        raise AssertionError("no program is started here")

    def keep(self, *words):
        """linux/keep_data.py in this process, with the folders of the test."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.multiple(sys, stdout=out, stderr=err):
            code = keep_data.main(list(words))
        return subprocess.CompletedProcess(words, code, out.getvalue(), err.getvalue())


@unittest.skipUnless(LINUX, "for Linux")
class Releases(unittest.TestCase):
    def test_what_a_release_says_is_read_only_when_every_part_of_it_is_right(self):
        found = releases.read(text())
        self.assertEqual((found.version, found.built), ("1.2.1-2", 2000000000))
        for wrong in ({"form": 2}, {"version": "1.2.1"}, {"version": "../x-1"}, {"version": 3}, {"commit": "abc"}, {"built": "1"}, {"built": True},
                      {"size": 0}, {"size": 10**10}, {"sha256": "B" * 64}, {"notes": "x" * 2001}, {"notes": None}):  # fmt: skip
            with self.subTest(wrong), self.assertRaises(releases.Problem):
                releases.read(text(**wrong))
        for wrong in (b"", b"[]", b"<html>", b"[" * 100000):
            with self.assertRaises(releases.Problem):
                releases.read(wrong)

    def test_the_address_of_the_program_is_never_the_answers(self):
        found = releases.read(text(address="https://example.com/x", file="x"))
        self.assertEqual(found.address, "https://github.com/ludahomelab/persistence-harness-linux/releases/download/linux-1.2.1-2/persistence-harness-linux.tar.gz")

    def test_newer_is_by_number_and_by_time(self):
        there = releases.read(text())
        old = releases.Here("1.2.1-1", COMMIT, 1900000000)
        self.assertTrue(releases.is_newer(there, old))
        self.assertTrue(releases.is_newer(there, releases.Here("", COMMIT, 1900000000)))  # (a version without a number)
        for now in (releases.Here("1.2.1-2", COMMIT, 1900000000), releases.Here("1.2.1-1", COMMIT, 2000000000), releases.Here("1.10.0-1", COMMIT, 1),
                    releases.Here("1.2.1-1", COMMIT, 2100000000)):  # fmt: skip
            self.assertFalse(releases.is_newer(there, now), now)
        self.assertLess(releases.order("1.2.1-9"), releases.order("1.2.1-10"))
        self.assertLess(releases.order("1.2.1-10"), releases.order("1.2.2-1"))

    def test_the_page_names_the_number_the_build_and_the_windows_version(self):
        with tempfile.TemporaryDirectory() as at:
            self.assertEqual(releases.shown("1.2.1", program(Path(at))), "1.2.1-1 for Linux, build aaaaaaa (made from Windows version 1.2.1)")

    def test_the_number_of_this_repository_fits_the_windows_version_it_is_made_from(self):
        number = releases.here(ROOT).version
        windows = json.loads((ROOT / "app" / "product.json").read_text("utf-8"))["version"]
        self.assertTrue(number.startswith(f"{windows}-"), f"{number}, {windows}")
        self.assertLessEqual(len(releases.here(ROOT).notes), releases.MOST_WORDS)

    def test_only_https_is_asked_and_an_account_without_rights_is_used(self):
        with mock.patch.object(releases.subprocess, "Popen") as started:
            releases.curl(releases.NEWEST, 100, 10, account=65534)
        argv, more = started.call_args.args[0], started.call_args.kwargs
        self.assertIn("--disable", argv)
        self.assertEqual([argv[argv.index(name) + 1] for name in ("--proto", "--proto-redir")], ["=https", "=https"])
        self.assertNotIn("--insecure", argv)
        self.assertEqual((more["user"], more["group"], more["extra_groups"]), (65534, 65534, []))
        self.assertEqual(more["env"].keys(), {"PATH", "LANG"})


@unittest.skipUnless(LINUX, "for Linux")
class Copy(Folders):
    """The copy of the databases that a new version could change."""

    def database(self, path: Path, rows: int = 1) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE t (x)")
            db.executemany("INSERT INTO t VALUES (?)", [(n,) for n in range(rows)])
        return path

    def rows(self, path: Path) -> int:
        with closing(sqlite3.connect(path)) as db:
            return db.execute("SELECT count(*) FROM t").fetchone()[0]

    def test_a_changed_format_is_taken_back(self):
        registry = self.database(paths.DATA / "storage" / "registry" / "run-selection.db")
        life = self.database(self.run_of("open") / "data" / "life.db", 5)
        settings = self.run_of("open") / "life.toml"
        settings.write_text("a = 1\n")
        self.assertEqual(self.keep("keep", str(self.run_of("open"))).returncode, 0)
        known = [path.stat().st_ino for path in (registry, life)]
        with closing(sqlite3.connect(registry)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("DROP TABLE t")
            db.execute("CREATE TABLE new_form (y)")
            db.execute("PRAGMA user_version=99")
        with closing(sqlite3.connect(life)) as db, db:
            db.execute("DELETE FROM t")
        Path(f"{life}-wal").write_bytes(b"left over")
        settings.unlink()
        for _ in range(2):  # (it may be broken off, and is then done once more)
            self.assertIn("back", self.keep("back").stdout)
            self.assertEqual((self.rows(registry), self.rows(life), settings.read_text()), (1, 5, "a = 1\n"))
            self.assertEqual([path.stat().st_ino for path in (registry, life)], known)  # (the registry of runs knows files by this)
        self.keep("away")
        self.assertFalse(paths.KEPT.exists())

    def test_what_was_not_yet_in_the_database_itself_is_in_the_copy(self):
        path = paths.DATA / "storage" / "drafts" / "x.db"
        path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE t (x)")
            db.execute("INSERT INTO t VALUES (1)")
            db.commit()
            self.assertTrue(Path(f"{path}-wal").stat().st_size)
            self.assertEqual(self.keep("keep", "").returncode, 0)
        path.unlink()
        self.keep("back")
        self.assertEqual(self.rows(path), 1)

    def test_disks_checkpoints_and_backups_are_passed_by(self):
        for place in ("data/checkpoints/x/life.db", "data/backups/life.db", "world/x.db"):
            self.database(self.run_of("open") / place)
        (self.run_of("open") / "disk.qcow2").write_bytes(b"QFI\xfb" + bytes(100))
        (self.run_of("open") / "link.db").symlink_to("/etc/passwd")
        must, more = keep_data.wanted(paths.DATA, str(self.run_of("open")))
        self.assertEqual((must, more), ([], []))

    def test_without_room_the_open_run_comes_first_and_then_nothing(self):
        self.database(self.run_of("open") / "data" / "life.db", 1000)
        self.database(self.run_of("other") / "data" / "life.db", 100000)
        said = json.loads(self.keep("size", str(self.run_of("open"))).stdout)
        self.assertGreater(said["all"], said["must"])
        free = mock.Mock(free=said["must"] + keep_data.ROOM)
        with mock.patch.object(keep_data.shutil, "disk_usage", return_value=free):
            self.assertEqual(self.keep("keep", str(self.run_of("open"))).returncode, 0)
            self.assertEqual(json.loads((paths.KEPT / "facts.json").read_text())["files"], ["storage/prepared/run-open/data/life.db"])
            free.free -= 1
            self.assertEqual(self.keep("keep", str(self.run_of("open"))).returncode, 1)
        self.assertFalse(paths.KEPT.exists())

    def test_half_a_copy_is_never_put_back(self):
        path = self.database(paths.DATA / "x.db")
        self.keep("keep", "")
        (paths.KEPT / "facts.json").unlink()
        path.unlink()
        self.assertIn("no copy", self.keep("back").stdout)
        self.assertFalse(path.exists())


@unittest.skipUnless(LINUX, "for Linux")
class Places(Folders):
    """The two versions change places, or do not."""

    def setUp(self):
        super().setUp()
        program(paths.CODE).joinpath("old.txt").write_text("old")
        program(transaction.NEW_CODE, "1.2.1-2", 2000000000).joinpath("new.txt").write_text("new")
        paths.VENV.mkdir()
        (self.at / "etc" / "command").write_text("old command")
        (self.at / "units" / "ph-app.service").write_text("old unit")
        (self.at / "units" / "multi-user.target.wants" / "ph-app.service").symlink_to("../ph-app.service")
        transaction.write(transaction.BUSY, {"page": True, "version": "1.2.1-2"})

    def begin(self):
        transaction.begin("1.2.1-2", must_copy=True, say=lambda _: None)

    def new_files(self):
        """What the installer of the new version then writes."""
        (self.at / "etc" / "command").write_text("new command")
        (self.at / "units" / "ph-app.service").write_text("new unit")
        (self.at / "units" / "ph-update.socket").write_text("new unit")
        (self.at / "units" / "sockets.target.wants" / "ph-update.socket").symlink_to("../ph-update.socket")

    def is_old(self):
        self.assertTrue((paths.CODE / "old.txt").exists())
        self.assertEqual((self.at / "etc" / "command").read_text(), "old command")
        self.assertEqual((self.at / "units" / "ph-app.service").read_text(), "old unit")
        self.assertTrue((self.at / "units" / "multi-user.target.wants" / "ph-app.service").is_symlink())
        self.assertFalse((self.at / "units" / "ph-update.socket").exists())
        self.assertFalse((self.at / "units" / "sockets.target.wants" / "ph-update.socket").is_symlink())
        self.assertFalse(paths.UPDATE_JOURNAL.exists())

    def test_a_good_update_leaves_only_the_new_version(self):
        transaction.NEW_VENV.mkdir()
        (transaction.NEW_VENV / "new.txt").write_text("new")
        self.begin()
        self.assertTrue(paths.UPDATE_JOURNAL.exists())
        self.assertTrue((paths.VENV / "new.txt").exists())
        self.new_files()
        transaction.done("1.2.1-2", "Fine.")
        transaction.clean()
        self.assertTrue((paths.CODE / "new.txt").exists())
        self.assertEqual({one.name for one in self.at.iterdir()} & {"opt.new", "opt.old", "opt-python.new"}, set())
        self.assertEqual({one.name for one in paths.UPDATE.iterdir()}, {"last.json"})
        self.assertFalse(paths.KEPT.exists())
        self.assertIs(transaction.read(paths.UPDATE_LAST)["good"], True)

    def test_an_update_that_goes_wrong_is_undone(self):
        self.begin()
        self.new_files()
        transaction.undo(lambda _: None)
        self.is_old()
        self.assertIn(("stop", paths.APP_UNIT), self.asked)

    def test_a_power_cut_at_any_moment_ends_in_the_old_version(self):
        """Every write that the disk is told of could be the last one."""
        real, moments = transaction.exchange, []

        def cut(*given):
            if moments:
                raise KeyboardInterrupt
            real(*given)

        for venv, after in ((False, 0), (True, 0), (True, 1)):
            with self.subTest(venv=venv, after=after):
                if venv:
                    transaction.NEW_VENV.mkdir(exist_ok=True)
                    (transaction.NEW_VENV / "new.txt").write_text("new")
                count = iter([None] * after)
                with mock.patch.object(transaction, "exchange", lambda *g: real(*g) if next(count, 1) is None else cut(*g)):
                    moments.append(1)
                    with self.assertRaises(KeyboardInterrupt):
                        self.begin()
                moments.clear()
                self.new_files()
                self.assertTrue(transaction.recover(lambda _: None, boot=True))
                self.is_old()
                self.assertFalse((paths.VENV / "new.txt").exists())
                self.assertIs(transaction.read(paths.UPDATE_LAST)["good"], False)
                self.assertFalse(transaction.BUSY.exists())
                program(transaction.NEW_CODE, "1.2.1-2", 2000000000)

    def test_the_way_back_may_itself_be_cut(self):
        self.begin()
        self.new_files()
        with mock.patch.object(transaction, "exchange", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            transaction.undo(lambda _: None)
        self.assertTrue(paths.UPDATE_JOURNAL.exists())
        transaction.recover(lambda _: None, boot=True)
        self.is_old()

    def test_while_the_vm_goes_off_it_waits_for_the_next_start(self):
        self.begin()
        self.system = "stopping"
        self.assertFalse(transaction.recover(lambda _: None))
        transaction.undo(lambda _: None)
        transaction.clean()
        self.assertTrue(paths.UPDATE_JOURNAL.exists() and transaction.NEW_CODE.exists() and paths.KEPT.exists())
        self.assertNotIn(("stop", paths.APP_UNIT), self.asked)
        self.assertTrue(transaction.recover(lambda _: None, boot=True))
        self.is_old()

    def test_a_run_that_was_started_in_the_last_moment_is_not_cut(self):
        self.work = "A run is at work"
        with self.assertRaises(transaction.TransactionError):
            self.begin()
        self.assertTrue((paths.CODE / "old.txt").exists())

    def test_without_room_for_the_copy_nothing_changes(self):
        with mock.patch.object(transaction, "data", lambda *_: subprocess.CompletedProcess([], 1, "", "3.0 GB are needed")):
            with self.assertRaisesRegex(transaction.TransactionError, "3.0 GB"):
                self.begin()
        self.assertFalse(paths.UPDATE_JOURNAL.exists())

    def test_only_one_at_a_time(self):
        with transaction.alone(), self.assertRaises(transaction.TransactionError), transaction.alone():
            pass

    def test_a_folder_that_was_not_brought_up_to_date_puts_nothing_back(self):
        given = mock.Mock(older=False)
        install.not_older(given)
        program(paths.CODE, "1.2.1-3", 2100000000)
        with self.assertRaisesRegex(install.InstallError, "git pull"):
            install.not_older(given)
        install.not_older(mock.Mock(older=True))
        program(paths.CODE, "", 0)  # (a version that does not say when it was made)
        install.not_older(given)


@unittest.skipUnless(LINUX, "for Linux")
class Updater(Folders):
    """Root's side."""

    def setUp(self):
        super().setUp()
        program(paths.CODE)
        self.ours, self.its = socket.socketpair()
        self.addCleanup(self.ours.close)
        self.addCleanup(self.its.close)
        self.its.setblocking(False)

    def archive(self, *members, version="1.2.1-2", built=2000000000) -> bytes:
        source = program(self.at / "source", version, built)
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as tar:
            tar.add(source, ".")
            for one in members:
                tar.addfile(one)
        return out.getvalue()

    def release(self, data: bytes, **changed) -> "releases.Release":
        return releases.read(text(size=len(data), sha256=hashlib.sha256(data).hexdigest(), **changed))

    def served(self, data: bytes):
        """In place of curl."""
        file = self.at / "served"
        file.write_bytes(data)
        return mock.patch.object(releases, "curl", lambda *_a, **_k: subprocess.Popen(["cat", file], stdout=subprocess.PIPE, stderr=subprocess.PIPE))

    def update(self, data: bytes, release, install=lambda *_: None) -> dict:
        with self.served(data), mock.patch.object(releases, "newest", lambda _=None: release), mock.patch.object(updater, "install", install), \
                mock.patch.object(updater, "say"):  # fmt: skip
            updater.update(self.its)
        return transaction.read(paths.UPDATE_LAST) or {}

    def test_the_line_is_a_wish_and_its_words_are_not_looked_at(self):
        self.assertTrue(updater.wanted(self.its))
        self.ours.sendall(b'{"address": "https://example.com", "version": "9.9.9-9"}\n' * 1000)
        self.assertTrue(updater.wanted(self.its))
        self.ours.close()
        self.assertFalse(updater.wanted(self.its))

    def test_a_good_release_goes_to_its_own_installer(self):
        data, given = self.archive(), []
        said = self.update(data, self.release(data), lambda source, _line: given.append(releases.here(source).version))
        self.assertEqual((given, said), (["1.2.1-2"], {}))

    def test_a_release_that_is_not_what_it_says_is_not_installed(self):
        data = self.archive()
        never = mock.Mock(side_effect=AssertionError("it was installed"))
        cases = {
            "damaged": (data[:-1] + b"x", self.release(data)),
            "cut": (data[:-5], self.release(data)),
            "longer": (data + b"more", self.release(data)),
            "another version": (d := self.archive(version="1.2.1-7"), self.release(d)),
            "another commit": (data, self.release(data, commit="c" * 40)),
            "older": (d := self.archive(version="1.2.1-1", built=1), self.release(d, version="1.2.1-1", built=1)),
        }
        link = tarfile.TarInfo("x")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        outside = tarfile.TarInfo("../../outside")
        for name, one in (("a link", link), ("a path that leads out", outside)):
            cases[name] = (d := self.archive(one), self.release(d))
        for name, (served, release) in cases.items():
            with self.subTest(name):
                said = self.update(served, release, never)
                self.assertIs(said["good"], False)
                self.assertIn("nothing was lost", said["words"])
                self.assertFalse((self.at / "outside").exists() or (self.at / "update" / "outside").exists())
                transaction.clean()
                self.assertFalse(transaction.WORK.exists())

    def test_when_the_line_is_closed_while_it_loads_it_ends(self):
        data = self.archive()
        self.ours.close()
        self.assertIn("called off", self.update(data, self.release(data), mock.Mock(side_effect=AssertionError))["words"])

    def test_what_nobody_thought_of_is_said_too(self):
        data = self.archive()
        self.assertIn("ZeroDivisionError", self.update(data, self.release(data), lambda *_: 1 / 0)["words"])

    def test_somebody_else_is_not_served(self):
        with mock.patch.object(updater, "peer_of", lambda _: 4711), mock.patch.object(updater, "update") as update, mock.patch.object(updater, "say"), \
                mock.patch.object(updater.pwd, "getpwnam", lambda _: mock.Mock(pw_uid=700)):  # fmt: skip
            door = socket.socket(socket.AF_UNIX)
            door.bind(str(paths.UPDATE_SOCKET))
            door.listen()
            self.addCleanup(door.close)
            with socket.socket(socket.AF_UNIX) as asks:
                asks.connect(str(paths.UPDATE_SOCKET))
                self.assertEqual(updater.serve(os.dup(door.fileno())), 0)
            update.assert_not_called()

    def test_rootd_has_no_word_for_an_update(self):
        for word in ("update", "install", "recover"):
            with self.assertRaises(rootd.Refused):
                rootd.Conn._do(mock.Mock(), mock.Mock(), {"do": word})


@unittest.skipUnless(LINUX, "for Linux")
class Page(Folders):
    """The page's program: it looks, offers, asks and stops. It never installs."""

    def setUp(self):
        super().setUp()
        program(paths.CODE)
        self.working = ""
        self.newest = releases.read(text())
        self.enterContext(mock.patch.object(releases, "newest", self.answer))
        self.enterContext(mock.patch.object(updates_here.time, "sleep", lambda s, real=time.sleep: real(min(s, 0.02))))
        self.updates = self.program()

    def program(self):
        return updates_here.Updates(paths.DATA, lambda: self.working, lambda _: None, paths.CODE)

    def answer(self, *_):
        if isinstance(self.newest, Exception):
            raise self.newest
        return self.newest

    def post(self, act, **more):
        status, said = self.updates.answer("POST", updates_here.ROUTE, {"act": act, **more})
        return int(status), said

    def until(self, what, seconds=10):
        end = time.monotonic() + seconds
        while not (found := what()) and time.monotonic() < end:
            time.sleep(0.01)
        return found

    def look(self):
        self.post("look")
        self.until(lambda: not self.updates._looking)
        time.sleep(0.05)

    def root(self, act):
        """Root's end of the line, for one update. What came over the line is kept."""
        door = socket.socket(socket.AF_UNIX)
        door.bind(str(paths.UPDATE_SOCKET))
        door.listen()
        self.heard, self.closed = b"", False

        def serve():
            line, _ = door.accept()
            line.settimeout(5)
            try:
                act(line)
            finally:
                with_end = line.recv(100) if self.closed is None else b""
                self.heard += with_end
                line.close()
                door.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)

    def test_a_newer_version_is_offered_and_put_off(self):
        self.look()
        now = self.updates.look()
        self.assertEqual((now["state"], now["version"], now["notes"], now["run"]), ("offer", "1.2.1-2", "New.", ""))
        self.assertEqual(self.program().look()["state"], "offer")  # (also after a new start, without asking GitHub)
        self.assertEqual(self.post("later")[1]["update"], None)
        self.look()
        self.assertEqual(self.updates.look()["state"], "offer")  # (whoever looks by hand sees it)

    def test_the_newest_one_is_said_so(self):
        self.newest = releases.read(text(version="1.2.1-1", built=1900000000))
        self.look()
        _, said = self.updates.answer("GET", updates_here.ROUTE)
        self.assertEqual((said["update"], said["said"]), (None, "Version 1.2.1-1 is the newest one."))
        self.newest = releases.Problem("Not reached.", True)
        self.look()
        self.assertEqual(self.updates.answer("GET", updates_here.ROUTE)[1]["said"], "Not reached.")
        self.assertEqual(self.post("now")[0], 409)

    def test_an_offer_ends_when_that_version_is_installed(self):
        self.look()
        program(paths.CODE, "1.2.1-2", 2000000000)
        self.assertIsNone(self.program().look())

    def test_a_click_counts_for_the_run_that_was_shown(self):
        self.look()
        self.working = "Other run"
        status, said = self.post("now", run="Made-up run")
        self.assertEqual(status, 409)
        self.assertIn("Other run is working now", said["error"])

    def test_a_click_counts_for_the_version_that_was_shown(self):
        self.look()
        self.newest = releases.read(text(version="1.2.1-3", built=2000000001))
        self.assertEqual(self.post("now", run="")[0], 200)
        self.until(lambda: not self.updates._busy)
        now = self.updates.look()
        self.assertEqual((now["state"], now["version"], now["words"]), ("failed", "1.2.1-3", updates_here.MOVED))

    def test_the_run_is_stopped_only_when_all_is_ready_and_nothing_is_said_over_the_line(self):
        self.look()
        self.working, order = "Made-up run", []

        def stop(_say):
            order.append("stopped")
            self.working = ""
            return ""

        def root(line):
            transaction.tell("loading", "1.2.1-2", bytes=10, percent=50)
            time.sleep(0.2)
            order.append("ready")
            transaction.tell("stopping", "1.2.1-2")
            self.until(lambda: "stopped" in order)
            transaction.outcome(False, "1.2.1-2", "It did not show its page.")
            transaction.tell("")
            self.until(lambda: not self.updates._busy)
            self.heard = line.recv(100)

        self.root(root)
        with mock.patch.object(again, "stop_for_update", stop), mock.patch.object(again, "go_on") as go_on:
            self.assertEqual(self.post("now", run="Made-up run")[0], 200)
            self.assertEqual(self.until(lambda: self.updates.look()["percent"]), 50)
            self.assertEqual(self.post("now", run="Made-up run")[1]["error"], updates_here.AT_WORK)
            self.until(lambda: not self.updates._busy)
            go_on.assert_called_once()
        self.assertEqual((order, self.heard), (["ready", "stopped"], b""))
        now = self.updates.look()
        self.assertEqual((now["state"], now["words"]), ("failed", "It did not show its page."))
        self.assertIsNone(self.post("later")[1]["update"])

    def test_a_run_that_does_not_end_is_left_alone_and_the_wish_is_taken_back(self):
        self.look()
        self.working, ended = "Made-up run", []

        def root(line):
            transaction.tell("stopping", "1.2.1-2")
            ended.append(line.recv(100))  # (waits for the end of the line)
            transaction.tell("")

        self.root(root)
        with mock.patch.object(again, "stop_for_update", lambda _: "It has not ended yet."), mock.patch.object(again, "go_on"):
            self.post("now", run="Made-up run")
            self.until(lambda: ended)
            self.until(lambda: not self.updates._busy)
        self.assertEqual(ended, [b""])
        self.assertEqual(self.updates.look()["words"], "It has not ended yet.")

    def test_another_run_that_was_started_meanwhile_is_not_stopped(self):
        self.look()

        def root(line):
            self.working = "Second run"
            transaction.tell("stopping", "1.2.1-2")
            line.recv(100)
            transaction.tell("")

        self.root(root)
        with mock.patch.object(again, "stop_for_update") as stop:
            self.post("now", run="")
            self.until(lambda: self.updates._fault)
            stop.assert_not_called()
        self.assertIn("Second run was started", self.updates._fault)

    def test_what_has_to_be_known_before_the_click_stands_beside_the_button(self):
        says = updates_here.Updates._before_the_click
        self.assertEqual(says("- New.\n- IMPORTANT: a run cannot go back.\n- More."), "A run cannot go back.")
        self.assertEqual((says(""), says("- New. IMPORTANT: no line of its own.")), ("", ""))
        now = json.loads((ROOT / "linux" / "release.json").read_text("utf-8"))
        self.assertEqual(says(now["notes"]) != "", "IMPORTANT" in now["notes"])

    def test_the_new_version_says_that_it_is_there(self):
        transaction.outcome(True, "1.2.1-1", "Your runs and settings are as they were.")
        now = self.updates.look()
        self.assertEqual((now["state"], now["version"], now["notes"]), ("done", "1.2.1-1", "What is new."))
        self.assertIsNone(self.post("later")[1]["update"])

    def test_without_the_updater_it_says_so(self):
        self.look()
        self.post("now", run="")
        self.until(lambda: not self.updates._busy)
        self.assertIn("Restart the VM", self.updates.look()["words"])

    def test_other_wishes_are_not_understood(self):
        for body in ({}, {"act": "install"}, {"act": ["now"]}, {"act": "now; reboot"}):
            self.assertEqual(int(self.updates.answer("POST", updates_here.ROUTE, body)[0]), 400)


@unittest.skipUnless(LINUX, "for Linux")
class GoesOn(unittest.TestCase):
    def test_a_run_that_somebody_else_stops_meanwhile_stays_stopped(self):
        for name, others, emergency, before, noted in (("nobody", 0, None, 5, True), ("the owner", 1, None, 5, False),
                                                       ("an emergency stop", 0, "yes", 5, False), ("before the click", 0, None, 6, False)):  # fmt: skip
            counts = [before]

            def stop(argv, counts=counts, others=others, **_):
                counts[0] += 1 + (others if "--request-only" in argv else 0)
                return mock.Mock(returncode=0)

            with self.subTest(name), tempfile.TemporaryDirectory() as at, mock.patch.object(again, "FILE", Path(at, "at-work.json")), \
                    mock.patch.object(again, "life_settings"), mock.patch.object(again, "harness_running", lambda _: False), \
                    mock.patch.object(again, "_counts", lambda _, counts=counts: f"{counts[0]}-8bb7a016+3-b1262e16"), mock.patch.object(again.subprocess, "Popen", stop), \
                    mock.patch.object(again, "Control", lambda _, emergency=emergency: mock.Mock(emergency=lambda: emergency)), \
                    mock.patch.object(again.time, "sleep"):  # fmt: skip
                again._write({"life": "/x", "counts": "5-8bb7a016+3-b1262e16", "by": 1})
                self.assertEqual(again.stop_for_update(lambda _: None), again.EMERGENCY if emergency else "")
                self.assertEqual(counts[0], before if emergency else before + 2 + others)
                self.assertEqual(again._read().get("by") == "update", noted)

    def test_the_harness_counts_the_two_stops_as_two(self):
        from harness.control import Control

        with tempfile.TemporaryDirectory() as at:
            control = Control(Path(at))
            self.assertEqual(again._own(control.generation()), 0)
            for _ in range(2):
                control.request_stop()
            self.assertEqual(again._own(f"{control.generation()}+1-b1262e16"), 2)
        self.assertLess(again._own(None), 0)

    def test_after_an_update_the_run_goes_on_although_that_is_switched_off_for_restarts(self):
        for by, starts in (("shutdown", False), ("update", True)):
            with self.subTest(by), tempfile.TemporaryDirectory() as at, mock.patch.object(again, "FILE", Path(at, "at-work.json")), \
                    mock.patch.object(again, "life_settings"), mock.patch.object(again, "harness_running", lambda _: False), \
                    mock.patch.object(again, "_counts", lambda _: "5"), mock.patch.object(again.subprocess, "Popen") as started, \
                    mock.patch.object(again.paths, "DATA", Path(at)):  # fmt: skip
                Path(at, "host").mkdir()
                again._write({"life": "/x", "counts": "5", "by": by})
                again.go_on({again.SWITCH: False}, lambda _: None)
                self.assertEqual(started.called, starts)


if __name__ == "__main__":
    unittest.main()
