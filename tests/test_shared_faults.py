"""Faults that came with the code all three versions share, and that the Mac version found first (docs/FROM-WINDOWS.md).
Each test here failed on the Linux version before its repair. All data here is made up."""

import asyncio
import json
import os
import socket
import stat
import sys
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
LINUX = sys.platform == "linux"
if LINUX:
    sys.path.insert(1, str(ROOT / "vm"))
    import egress_proxy

    from harness import backup, backup_places, backup_return, place, run_removal
    from ui import copies


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()


@unittest.skipUnless(LINUX, "for Linux")
class Deleting(Folder):
    def test_nothing_outside_the_run_is_changed(self):
        """A link that cannot be taken away once: what it leads to keeps its rights."""
        outside, run = self.folder / "outside.txt", self.folder / "run"
        outside.write_text("the owner's own")
        outside.chmod(0o640)
        run.mkdir()
        (run / "link").symlink_to(outside)
        real = os.unlink

        def no(path, *given, **more):
            if str(path).endswith("link"):
                raise PermissionError(13, "Permission denied", path)
            return real(path, *given, **more)

        with mock.patch("os.unlink", no), self.assertRaises(OSError):
            run_removal._delete(run)
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o640)
        run_removal._delete(run)
        self.assertEqual((run.exists(), outside.read_text()), (False, "the owner's own"))

    def test_a_run_is_kept_while_another_one_uses_a_file_of_it(self):
        used, other = self.folder / "used", self.folder / "other"
        used.mkdir()
        other.mkdir()
        (other / "life.toml").write_text(f'model_file = "{used}/model.gguf"\n')
        rows = [SimpleNamespace(run=SimpleNamespace(run_id=name, name=name, kind="prepared"), folder=self.folder / name,
                                deleting=False) for name in ("used", "other")]
        removal = run_removal.Removal(SimpleNamespace(listed=lambda: rows), None, self.folder, None)
        self.assertIn("The run other uses a file", removal.refusal(rows[0]))
        self.assertEqual(removal.refusal(rows[1]), "")


@unittest.skipUnless(LINUX, "for Linux")
class Backups(Folder):
    def setUp(self):
        super().setUp()
        kept = self.folder / "data"
        kept.mkdir()
        here = mock.patch.object(place, "HERE", place.Place(folder=kept))
        here.start()
        self.addCleanup(here.stop)
        self.page = copies.Copies(SimpleNamespace(folders=dict), self.folder / "branches", (kept,), list)

    def test_a_folder_can_be_chosen(self):
        wanted = str(self.folder / "other disk" / "backups")
        self.assertEqual(backup_places.problems(wanted), [])
        for typed in (wanted, wanted + "/", f"  {wanted}//"):
            said = self.page.choose({"folder": typed})
            self.assertEqual((said["new_runs"], said["problems"]), (wanted, []))
        self.assertEqual(backup_places.for_new(), Path(wanted))
        self.assertEqual(self.page.choose({"folder": ""})["new_runs"], "")

    def test_what_is_no_folder_for_them_is_refused(self):
        (self.folder / "link").symlink_to(self.folder)
        for wrong in ("backups", "~/backups", "/", "//", "E:\\Backups", f"{self.folder}/a/../b", f"{self.folder}/link/b",
                      f"{self.folder}/data/b"):
            with self.assertRaises(copies.CopiesRefused, msg=wrong):
                self.page.choose({"folder": wrong})
        self.assertIsNone(backup_places.for_new())

    def test_one_the_harness_may_not_write_to_is_refused_at_once(self):
        with mock.patch("os.access", lambda path, _asked: Path(path) != self.folder):
            said = backup_places.problems(str(self.folder / "backups"))
        self.assertIn("may not write", " ".join(said))
        self.assertIn(f"sudo install -d -m 700 -o persistence -g persistence {self.folder}/backups", " ".join(said))

    def test_the_backups_of_a_lost_run_are_found(self):
        parent = self.folder / "backups"
        backup_places.set_for_new(parent)
        run = self.folder / "runs" / "one"
        (run / "data").mkdir(parents=True)
        placed = backup_places.give(run, "One")
        self.assertTrue(placed.made and (placed.folder / backup.LIFE_MARK).is_file())
        settings = run / "life.toml"
        settings.write_text('world = "none"\n')
        backup.keep_settings(SimpleNamespace(data_dir=run / "data", world="none"), placed)
        (placed.folder / "life-2026-12-28.db").write_bytes(b"made up")
        with mock.patch.object(backup_return, "_settings_file", lambda *_a, **_k: {"world": "none"}):
            self.assertEqual(backup_return.lost(backup_return.parents()), [])
            settings.unlink()
            found = backup_return.lost(backup_return.parents())
        self.assertEqual([(one.name, one.newest, one.folder) for one in found], [("One", "2026-12-28", placed.folder)])

    def test_the_folder_of_another_account_comes_with_the_line_that_opens_it(self):
        said = copies._locked(Path("/srv/it's/Run 0a1b2c3d"))["line"]
        self.assertEqual(said, "sudo chown -R persistence: '/srv/it'\"'\"'s/Run 0a1b2c3d'")

    def test_a_folder_that_went_away_is_said_in_words_that_fit(self):
        gone = backup_places.Placed(self.folder / "gone", "One", made=True)
        self.assertEqual(backup_places.missing(gone), "it is not there any more (is its disk connected?)")


@unittest.skipUnless(LINUX, "for Linux")
class CuttingOff(unittest.TestCase):
    def test_a_connection_that_is_cut_off_ends_hard(self):
        """What was not delivered yet is thrown away, and the other side is told so."""

        async def go():
            ended, begun = asyncio.get_running_loop().create_future(), asyncio.Event()

            async def other(reader, _writer):
                begun.set()
                try:
                    await asyncio.sleep(0.2)
                    while await reader.read(65536):
                        pass
                    ended.set_result("an ordinary end")
                except ConnectionResetError:
                    ended.set_result("reset")

            server = await asyncio.start_server(other, "127.0.0.1", 0)
            _reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
            await begun.wait()
            writer.write(b"x" * 300_000)
            egress_proxy.cut_off(writer)
            return await asyncio.wait_for(ended, 5)

        self.assertEqual(asyncio.run(go()), "reset")


@unittest.skipUnless(LINUX, "for Linux")
class PageServers(unittest.TestCase):
    def test_none_waits_for_the_computer_s_own_name(self):
        from app import front
        from harness import claude_code_check
        from ui import server

        def never(*_given):
            raise AssertionError("it asks for the computer's own name, which can take many seconds")

        with mock.patch("socket.getfqdn", never), mock.patch("socket.gethostbyaddr", never):
            for kind in (front.Front, server.WindowServer, claude_code_check._StandIn):
                one = kind.__new__(kind)
                super(server.ThreadingHTTPServer, one).__init__(("127.0.0.1", 0), BaseHTTPRequestHandler)
                self.addCleanup(one.socket.close)
                self.assertEqual((one.server_name, one.server_port), one.socket.getsockname())


@unittest.skipUnless(LINUX, "for Linux")
class TheModelsServer(Folder):
    """The AI's commands do not reach the server of its own model, also where that has a public address."""

    def setUp(self):
        super().setUp()
        self.machine, self.life = self.folder / "machine" / "run", self.folder / "runs" / "one"
        self.machine.mkdir(parents=True)
        (self.life / "data" / "control").mkdir(parents=True)
        self.names = {"models.example.com": ["93.184.216.34"], "other.example.com": ["93.184.216.35"]}
        self.model("https://models.example.com/v1")
        names = mock.patch.object(egress_proxy, "dns_a", lambda name, *_: (self.names[name], 60))
        store = mock.patch("relay_wall.store", lambda: None)
        for one in (names, store):
            one.start()
            self.addCleanup(one.stop)
        (self.machine / "start-authorized.json").write_text(json.dumps({"life_folder": str(self.life)}))
        self.uplink = SimpleNamespace(own=set(), public=set(), local=None, check_way_out=lambda: None, check_known=lambda: None)
        self.wall = egress_proxy.relay_wall(self.uplink, self.machine)
        ways = mock.patch.object(egress_proxy, "source_for", lambda _ip: None)
        ways.start()
        self.addCleanup(ways.stop)
        self.rule = egress_proxy.Rule([], self.uplink, self.wall)

    def model(self, url):
        (self.life / "life.toml").write_text(f'server_url = "{url}"\n')

    def refused(self, ask) -> str:
        with self.assertRaises(egress_proxy.Refused) as no:
            ask()
        self.assertNotIn("harness", no.exception.shown)
        return str(no.exception)

    def test_it_is_shut_by_name_and_address(self):
        self.wall.ready()
        self.assertIn("its model", self.refused(lambda: self.rule.check_name("Models.example.com.")))
        self.assertIn("its model", self.refused(lambda: self.rule.check("93.184.216.34", 443)))
        self.rule.check_name("other.example.com")
        self.rule.check("93.184.216.35", 443)

    def test_another_model_for_the_run_is_followed(self):
        self.wall.ready()
        self.model("https://other.example.com/v1")
        self.wall.ready()
        self.refused(lambda: self.rule.check_name("other.example.com"))
        self.rule.check_name("models.example.com")

    def test_settings_that_cannot_be_read_shut_everything_and_none_shut_nothing(self):
        (self.life / "life.toml").write_text("not = settings = at all")
        self.wall.ready()
        self.refused(lambda: self.rule.check_name("example.org"))
        (self.machine / "start-authorized.json").unlink()  # (the machine alone, without a run)
        self.wall.ready()
        self.rule.check_name("example.org")


if __name__ == "__main__":
    unittest.main()
