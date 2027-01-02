"""The Linux version's own parts, as far as they can be tried without root and without a box. The rest is tried in a
real Debian 13 virtual machine (tests/linux_vm). All data here is made up."""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

LINUX = sys.platform == "linux"
if LINUX:
    from linux import again, app_side, cli, neighbours, private, releases, rootd, signing, words
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(LINUX, "for Linux")
class WhatTheProgramAsksOf(unittest.TestCase):
    def test_all_that_the_host_uses_of_dictation_is_there(self):
        """A merge of a newer version may use more of it, and then the page's program goes on without its models."""
        host = (ROOT / "app" / "host.py").read_text("utf-8")
        used = set(re.findall(r"self\.dictation\.([a-z_.]+)", host))
        self.assertIn("files.tidy", used)
        for names in used:
            there = app_side.Dictation()
            for name in names.split("."):
                there = getattr(there, name)


class Refused(Exception):
    pass


@unittest.skipUnless(LINUX, "for Linux")
class Words(unittest.TestCase):
    """The page's words are changed as it is handed out, so the files must hold what is looked for."""

    def test_every_sentence_is_there(self):
        from app import away, devices, entry
        from harness import peer_crypt

        pages = [*(ROOT / "ui" / "static").glob("*"), *(ROOT / "app" / "static").glob("*")]
        there = [f.read_text("utf-8") for f in pages if f.suffix in (".js", ".html")]
        there += [*entry.OTHER_ACCOUNT, *entry.USE_THE_WINDOW, away.NOT_ASKED, devices.WRONG]
        with mock.patch.dict(sys.modules, {"nacl.public": None}):
            there.append(peer_crypt.missing())
        for old, _ in words.SENTENCES:
            self.assertTrue(any(old in text for text in there), old)

    def test_the_program_text_stays_a_program(self):
        node = next((p for p in ("/usr/bin/node", "/opt/node22/bin/node", "/usr/local/bin/node") if Path(p).exists()), None)
        if not node:
            self.skipTest("Node is not here to read it")
        with tempfile.TemporaryDirectory() as folder:
            for file in [*(ROOT / "ui" / "static").glob("*.js"), *(ROOT / "app" / "static").glob("*.js")]:
                changed = Path(folder, file.name)
                changed.write_bytes(words.of_a_file(file.name, file.read_bytes()))
                done = subprocess.run([node, "--check", changed], capture_output=True, text=True, check=False)
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_refusal_is_put_right_and_the_run_s_text_is_not(self):
        from harness.control import one_log_line

        line = "it starts with the machine: vm\\start.ps1 -Internet. Use Emergency stop.cmd"
        self.assertEqual(one_log_line(line), line)
        with mock.patch.dict(os.environ, {"PERSISTENCE_HARNESS_IN_VM": "1"}):
            self.assertEqual(one_log_line(line), "it starts with the machine: Start on the page. Use “sudo persistence-harness emergency-stop”")
        told = words.of_an_answer({"done": True, "lines": ["nothing is started until Start the model.cmd", 1]})
        self.assertEqual(told["lines"], ["nothing is started until Start on the page", 1])
        said = words.of_an_answer({"error": "Not on this PC.", "text": "I have a PC."})
        self.assertEqual(said, {"error": "Not in this VM.", "text": "I have a PC."})

    def test_the_page_of_a_connection_to_another_ai(self):
        from harness import peer_crypt

        with mock.patch.dict(sys.modules, {"nacl.public": None}):
            missing = peer_crypt.missing()
        now = {"name": "PC", "problem": "The keys of this connection cannot be read on this PC."}
        said = words.of_an_answer({"missing": missing, "relays": [], "connection": now})
        self.assertIn("sudo ./install.sh", said["missing"])
        self.assertNotIn(".cmd", said["missing"])
        self.assertEqual(said["connection"], {"name": "PC", "problem": "The keys of this connection cannot be read in this VM."})
        self.assertIsNone(words.of_an_answer({"missing": "", "relays": [], "connection": None})["connection"])

    def test_what_a_refused_connection_says_fits_a_vm(self):
        from harness import peer_link
        from harness.peer_transport import NO_ANSWER

        said = words.of_an_answer({"error": "The relay cannot be reached. Ask the other owner whether it is on, and whether this PC can get to it."})
        self.assertTrue(said["error"].endswith("whether this VM can get to it."))
        for url in ("http://192.168.1.20", "http://192.168.1.20:8787", "https://relay.example.com"):
            told = peer_link._to_change(url, NO_ANSWER)
            self.assertEqual(words.of_an_answer({"error": told})["error"], told)
        self.assertEqual(peer_link.relay_address("https://relay.example.com"), "https://relay.example.com")

    def test_the_help_names_nothing_that_is_not_here(self):
        text = (ROOT / "app" / "docs" / "HOW-TO-LINUX.md").read_text("utf-8")
        for not_here in ("Start menu", "beside the clock", "PowerShell", "PC"):
            self.assertNotIn(not_here, text)


@unittest.skipUnless(LINUX, "for Linux")
class WhoAsks(unittest.TestCase):
    def test_a_connection_of_this_account_and_of_nobody(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            to = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", to)) as line:
                port = line.getsockname()[1]
                self.assertEqual(neighbours.account_of(port, to), os.geteuid())
                self.assertTrue(neighbours.Neighbours().ours(port, to))
        self.assertIsNone(neighbours.account_of(1, 2))
        self.assertFalse(neighbours.Neighbours().ours(1, 2))
        self.assertFalse(neighbours.Service().made(1, 2))

    def test_the_table_is_read_as_the_kernel_writes_it(self):
        row = "   0: 0100007F:C001 0100007F:BA0E {} 00000000:00000000 00:00000000 00000000 {:>5}        0 1 1 0 20 0 0 10 -1\n"
        head = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
        with tempfile.TemporaryDirectory() as folder:
            table = Path(folder, "tcp")
            table.write_text(head + row.format("01", 0))
            self.assertTrue(neighbours.Service(table).made(0xC001, 0xBA0E))
            table.write_text(head + row.format("01", 1000))
            self.assertFalse(neighbours.Service(table).made(0xC001, 0xBA0E))
            table.write_text(head + row.format("06", 0))  # (one that ended already)
            self.assertFalse(neighbours.Service(table).made(0xC001, 0xBA0E))


@unittest.skipUnless(LINUX, "for Linux")
class Folders(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_a_new_one_is_closed(self):
        made = private.private_folder(self.folder / "a" / "b", Refused)
        self.assertEqual(made.stat().st_mode & 0o777, 0o700)

    def test_a_link_an_open_one_and_the_whole_disk_are_refused(self):
        (self.folder / "real").mkdir()
        (self.folder / "link").symlink_to(self.folder / "real")
        wide = self.folder / "wide"
        wide.mkdir()
        (wide / "something").touch()
        wide.chmod(0o777)
        for path in (self.folder / "link", wide, Path("/")):
            with self.assertRaises(Refused):
                private.private_folder(path, Refused)
        self.assertEqual(wide.stat().st_mode & 0o777, 0o777)


@unittest.skipUnless(LINUX and Path("/usr/bin/openssl").exists(), "for Linux, with openssl")
class Signatures(unittest.TestCase):
    def test_a_signature_fits_its_key(self):
        import hashlib

        key, digest = signing.new(), hashlib.sha256(b"made up").digest()
        said = signing.sign(key, digest)
        self.assertEqual((len(key), len(said)), (104, 64))

        def whole(number: bytes) -> bytes:
            number = number.lstrip(b"\0")
            number = b"\0" + number if number[0] & 0x80 else number
            return b"\x02" + bytes([len(number)]) + number

        inside = whole(said[:32]) + whole(said[32:])
        public = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200") + b"\x04" + key[8:72]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "sig").write_bytes(b"\x30" + bytes([len(inside)]) + inside)
            Path(folder, "pub").write_bytes(public)
            Path(folder, "digest").write_bytes(digest)
            done = subprocess.run(
                ["/usr/bin/openssl", "pkeyutl", "-verify", "-pubin", "-keyform", "DER", "-inkey", "pub", "-sigfile", "sig", "-in", "digest"],
                cwd=folder, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)


@unittest.skipUnless(LINUX, "for Linux")
class GoingOn(unittest.TestCase):
    """After a restart: only what was at work, and only if nobody stopped it since."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.said, self.started = [], []
        self.counts, self.running = "3.0.0.abcdef01", False
        for what in (
            mock.patch.object(again, "FILE", self.data / "host" / "at-work.json"),
            mock.patch.object(again.paths, "DATA", self.data),
            mock.patch.object(again, "life_settings", lambda life: mock.Mock(lock_path=life / "lock")),
            mock.patch.object(again, "harness_running", lambda _path: self.running),
            mock.patch.object(again, "_counts", lambda _life: self.counts),
            mock.patch.object(again.subprocess, "Popen", lambda argv, **_more: self.started.append(argv)),
        ):
            what.start()
            self.addCleanup(what.stop)

    def cut(self):
        """A run was at work, and the power went."""
        again._write({"life": str(self.data / "life"), "counts": self.counts, "by": 1})

    def test_nothing_was_at_work(self):
        again.go_on({}, self.said.append)
        self.assertEqual((self.started, self.said), ([], []))

    def test_after_a_power_cut_it_goes_on_once(self):
        self.cut()
        again.go_on({}, self.said.append)
        again.go_on({}, self.said.append)
        self.assertEqual(len(self.started), 1)
        self.assertIn(str(self.data / "life"), self.started[0])

    def test_what_was_stopped_stays_stopped(self):
        self.cut()
        self.counts = "3.1.0.abcdef01"
        again.go_on({}, self.said.append)
        self.assertEqual(self.started, [])

    def test_switched_off(self):
        self.cut()
        again.go_on({again.SWITCH: False}, self.said.append)
        self.assertEqual(self.started, [])
        self.assertFalse(again.FILE.exists())

    def test_one_that_never_ended_is_left_alone(self):
        self.cut()
        self.running = True
        again.go_on({}, self.said.append)
        self.assertEqual(self.started, [])
        self.assertTrue(again.FILE.exists())

    def test_one_that_ended_by_itself_is_not_noted_any_more(self):
        with again.at_work(self.data / "life", self.counts):
            self.assertTrue(again.FILE.exists())
        self.assertFalse(again.FILE.exists())

    def test_it_waits_for_the_network(self):
        table = self.data / "route"
        table.write_text("Iface\tDestination\tGateway\nens18\t0000A8C0\t00000000\n")
        self.assertFalse(again._has_a_way(table))
        table.write_text("Iface\tDestination\tGateway\nens18\t00000000\t0100A8C0\n")
        self.assertTrue(again._has_a_way(table))
        self.assertFalse(again._has_a_way(self.data / "none"))

    def test_only_a_vm_that_goes_off_stops_the_run(self):
        with mock.patch("builtins.print"):
            for said, off in (("running", False), ("degraded", False), ("starting", False), ("stopping", True), ("", True)):
                with mock.patch.object(again.subprocess, "run", lambda *a, _said=said, **k: mock.Mock(stdout=_said + "\n")):
                    self.assertEqual(again.goes_off(), off, said)

    def test_a_damaged_note_starts_nothing(self):
        again.FILE.parent.mkdir()
        for text in ("", "[]", '{"life": 1}', json.dumps({"life": "x"})):
            again.FILE.write_text(text)
            again.go_on({}, self.said.append)
        self.assertEqual(self.started, [])


@unittest.skipUnless(LINUX, "for Linux")
class NotHere(unittest.TestCase):
    def test_what_is_left_out_says_so(self):
        told = app_side.Dictation()
        self.assertEqual(int(told.answer("GET", "/api/dictation")[0]), 404)
        self.assertEqual(int(told.answer("POST", "/api/dictation/add", {})[0]), 409)
        product = app_side.allowed({"name": "x", "chatgpt_plan": True, "claude_code": True, "update_address": "y"})
        self.assertEqual((product["chatgpt_plan"], product["claude_code"], product["update_address"]), (False, False, releases.NEWEST))

    def test_the_command_asks_for_sudo(self):
        with mock.patch.object(cli.os, "geteuid", lambda: 1000), mock.patch.object(cli.sys, "stderr"):
            self.assertEqual(cli.main(["status"]), 1)


@unittest.skipUnless(LINUX, "for Linux")
class WhoMayAsk(unittest.TestCase):
    """What the console says of Tailscale accounts, before anybody meets a page that turns them away."""

    def said(self, act, also="", own="own@example.com", **given):
        lines, status = [], json.dumps({"Self": {"UserID": 7}, "User": {"7": {"LoginName": own}}} if own else {})
        with mock.patch.object(cli, "say", lambda words="": lines.append(words)), \
                mock.patch.object(cli, "owner", lambda *_a: {"also": also}), \
                mock.patch.object(cli.subprocess, "run", lambda *_a, **_k: mock.Mock(stdout=status)):
            act(SimpleNamespace(**given)) if given else act()
        return "\n".join(lines)

    def test_the_own_account_and_the_way_for_another(self):
        said = self.said(cli._who_may_ask)
        self.assertIn("own@example.com", said)
        self.assertLess(said.index("Share"), said.index("account name@example.com"))
        self.assertLess(said.index("account name@example.com"), said.index("harness connect"))

    def test_both_accounts_once_another_is_let_in(self):
        said = self.said(cli._who_may_ask, also="other@example.com")
        self.assertIn("own@example.com", said)
        self.assertIn("other@example.com", said)
        self.assertNotIn("name@example.com", said)

    def test_a_tailscale_that_does_not_say(self):
        self.assertIn("the account of this VM", self.said(cli._who_may_ask, own=""))

    def test_after_an_account_was_named_the_next_step_is_said(self):
        self.assertIn("harness connect", self.said(cli.account, also="other@example.com", name="other@example.com", none=False))
        self.assertNotIn("harness connect", self.said(cli.account, also="other@example.com", name="", none=False))


@unittest.skipUnless(LINUX, "for Linux")
class SignIn(unittest.TestCase):
    """The one command that is left after the installer for Proxmox."""

    def said(self, state="signed_out", also="", terminal=True, code=0):
        lines, ran, states = [], [], iter([state, "ready", "ready", "ready"])

        def run(argv, **_):
            ran.append(argv)
            return mock.Mock(returncode=code)

        with mock.patch.object(cli, "say", lambda words="": lines.append(words)), mock.patch.object(cli, "PROGRAM", Path("/bin/sh")), \
                mock.patch.object(cli, "owner", lambda *_a: {"state": next(states), "also": also}), \
                mock.patch.object(cli.sys, "stdin", mock.Mock(isatty=lambda: terminal)), \
                mock.patch.object(cli.subprocess, "run", run), mock.patch("builtins.input", lambda *_a: ""):
            cli._sign_in()
        return "\n".join(lines), ran

    def test_the_vm_is_signed_in_and_shared(self):
        said, ran = self.said(also="you@example.com")
        self.assertEqual(ran, [["/bin/sh", "up", f"--operator={cli.paths.HARNESS}"]])
        self.assertLess(said.index("MagicDNS"), said.index("as you@example.com"))

    def test_nothing_to_share_without_another_account(self):
        self.assertNotIn("Share", self.said()[0])

    def test_only_when_it_is_signed_out_and_somebody_is_there(self):
        self.assertEqual(self.said(state="ready"), ("", []))
        self.assertEqual(self.said(terminal=False), ("", []))

    def test_a_sign_in_that_failed_is_said(self):
        with self.assertRaises(cli.Trouble):
            self.said(code=1)


@unittest.skipUnless(LINUX, "for Linux")
class StopUnit(unittest.TestCase):
    """While the VM goes off, a stop asked of systemd would wait for the one who asks."""

    def asked(self, states, system):
        calls = []

        def run(*argv, **_):
            calls.append(argv[1])
            return system + "\n" if argv[1] == "is-system-running" else ""

        states = iter(states)
        with mock.patch.object(rootd, "run", run), mock.patch.object(rootd, "show", lambda *_: {"ActiveState": next(states)}):
            rootd.stop_unit("ph-box.service", 1)
        return calls

    def test_each_way(self):
        self.assertEqual(self.asked(["inactive"], "running"), [])
        self.assertEqual(self.asked(["active"], "running"), ["is-system-running", "stop"])
        self.assertEqual(self.asked(["active", "deactivating", "inactive"], "stopping"), ["is-system-running", "kill"])


if __name__ == "__main__":
    unittest.main()
