"""The second computer, for the other AI of a pair, in the Linux version (linux/computers.py)."""

import contextlib
import json
import os
import re
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
LINUX = sys.platform == "linux"

from harness import place, power, run_disks  # noqa: E402
from harness.run_machine import RunMachine  # noqa: E402

if LINUX:
    from linux import again, computer, computers, emergency, paths, programs, rootd, start


@unittest.skipUnless(LINUX, "for Linux")
class TheServices(unittest.TestCase):
    """Two boxes with the same walls: the second's files are the first's, but for what has to be its own."""

    OWN = (
        ("ph-screen.service", "ph-screen-2.service"), ("ph-machine.service", "ph-machine-2.service"),
        ("unix-export/ai-computer", "unix-export/ai-computer-2"), ("/run/persistence-harness-box/", "/run/persistence-harness-box-2/"),
        ("--machine=ai-computer", "--machine=ai-computer-2"), ("720896000", "720961536"),
        ("/run/persistence-harness/door:", "/run/persistence-harness/door-2:"), ("/tmp/.X11-unix/X0:", "/tmp/.X11-unix/X1:"),
        ("linux/launch.py", "linux/launch.py 2"),
    )  # fmt: skip

    def text(self, name):
        lines = (ROOT / "linux" / "units" / f"{name}.service").read_text().partition("[Unit]")[2].splitlines()
        return [line for line in lines if line and not line.startswith(("#", "Description="))]

    def test_the_second_is_the_first_but_for_what_is_its_own(self):
        for name in ("ph-box", "ph-machine"):
            first = "\n".join(self.text(name))
            for old, new in self.OWN:
                first = first.replace(old, new)
            self.assertEqual(first.splitlines(), self.text(f"{name}-2"))

    def test_both_computers_outlast_the_gentle_stop_of_the_runs(self):
        """When the VM goes off, all that stands after "After" ends later than the page's program, which stops the runs."""
        after = next(line for line in self.text("ph-app") if line.startswith("After=")).partition("=")[2].split()
        for one in paths.COMPUTERS:
            self.assertLessEqual({one.machine_unit, one.box_unit, one.screen_unit}, set(after))

    def test_nothing_is_shared(self):
        one, two = (vars(each) for each in paths.COMPUTERS)
        self.assertEqual([key for key in one if one[key] == two[key]], [])
        self.assertGreaterEqual(two["first_id"], one["first_id"] + paths.IDS)
        self.assertEqual(paths.SECOND.machine, place.beside(paths.FIRST.machine))
        box = "\n".join(self.text("ph-box-2"))
        for own in (paths.SECOND.door, paths.SECOND.x_socket, paths.SECOND.root, f"{paths.SECOND.first_id}:{paths.IDS}"):
            self.assertIn(str(own), box)
        self.assertNotRegex(box, rf"{paths.FIRST.door}:|X11-unix/X0:|{paths.FIRST.first_id}")

    def test_the_first_sees_only_its_own_screen(self):
        self.assertIn(f"--bind-ro={paths.FIRST.x_socket}:/run/harness/x11/X0", "\n".join(self.text("ph-box")))


@unittest.skipUnless(LINUX, "for Linux")
class Made(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.first, self.second, self.data = self.home / "machine", self.home / "machine-2", self.home / "data"
        for folder in (self.first / "keys", self.first / "disks", self.data):
            folder.mkdir(parents=True)
        for name in computers.KEYS:
            (self.first / "keys" / name).write_text(f"secret of {name}")
            (self.first / "keys" / f"{name}.pub").write_text(f"public of {name}")
        (self.first / "keys" / "known_hosts").write_text("[127.0.0.1]:2222 ssh-ed25519 AAAA\n")
        (self.first / "disks" / run_disks.CLEAN).write_bytes(b"clean" * 1000)
        self.here = place.Place(machine=self.first, ssh_port=2222, machine_name="debian", folder=self.data)
        fakes = [paths.FIRST.__class__(**(vars(one) | {"machine": at})) for one, at in zip(paths.COMPUTERS, (self.first, self.second), strict=True)]
        for what in (mock.patch.object(paths, "FIRST", fakes[0]), mock.patch.object(paths, "SECOND", fakes[1]), mock.patch.object(paths, "COMPUTERS", tuple(fakes))):
            what.start()
            self.addCleanup(what.stop)

    def test_it_is_made_and_known_and_takes_no_space(self):
        self.assertIsNone(place.second(self.here).machine)
        self.assertEqual(computers.Second(self.data, {}, first=lambda: self.here).tell(), {"state": "ready"})
        second = place.second(self.here)
        self.assertEqual((second.problem, second.machine), ("", self.second))
        self.assertNotEqual(second.ssh_port, 2222)
        self.assertEqual((self.second / "keys" / "known_hosts").read_text(), f"[127.0.0.1]:{second.ssh_port} ssh-ed25519 AAAA\n")
        self.assertEqual(list((self.second / "disks").iterdir()), [])
        self.assertEqual(run_disks.clean_of(self.second), self.first / "disks" / run_disks.CLEAN)
        self.assertEqual((self.first / "disks" / run_disks.CLEAN).stat().st_nlink, 1)  # (or the version before would not take it)
        machine = RunMachine(here=lambda: self.here)
        self.assertEqual((machine.problem(), machine.second.problem()), ("", ""))
        self.assertTrue(machine.apart(machine.second))
        self.assertEqual([oct(path.stat().st_mode & 0o777) for path in (self.second, self.second / "keys")], ["0o700"] * 2)

    def test_a_disk_of_a_run_is_a_file_of_its_own(self):
        computers.make(self.here)
        life = self.home / "life"
        life.mkdir()
        room = mock.patch.object(run_disks.shutil, "disk_usage", return_value=types.SimpleNamespace(free=2**50))  # (not what is tested here)
        with room, mock.patch.object(run_disks, "_off"), run_disks.allotted(power.VmPaths.at(self.second), life, "a" * 32):
            run_disks.name_run(life, "a" * 32)
        disk = run_disks.disk_of(self.second, life)
        self.assertTrue(disk.is_relative_to(self.second))
        self.assertEqual(disk.read_bytes(), (self.first / "disks" / run_disks.CLEAN).read_bytes())

    def test_what_was_broken_off_is_finished(self):
        with mock.patch.object(computers.programs, "into", side_effect=OSError(28, "No space left on device")):
            said = computers.Second(self.data, {}, first=lambda: self.here).tell()
        self.assertEqual(said["state"], "cannot")
        self.assertFalse((self.data / place.SECOND).exists())
        self.assertEqual(computers.Second(self.data, {}, first=lambda: self.here).tell(), {"state": "ready"})

    def test_a_link_in_its_place_is_not_taken(self):
        computers.make(self.here)
        self.second.rename(self.home / "elsewhere")
        self.second.symlink_to(self.home / "elsewhere")
        self.assertIn("link", place.second(self.here).problem)

    def test_a_start_reads_the_counts_of_the_second(self):
        computers.make(self.here)
        self.assertEqual(start._of_the_second(self.here)[power.SECOND_READ[1]], "0")
        (self.second / "run" / "stop-generation").write_text("4-abcd\n")
        said = start._of_the_second(self.here)
        self.assertEqual((said[power.SECOND_READ[0]], said[power.SECOND_READ[1]]), (str(self.second), "4-abcd"))
        self.assertNotIn(power.SECOND_WINDOW_READ, said)

    def test_the_emergency_stop_marks_and_cuts_both(self):
        computers.make(self.here)
        with mock.patch.object(paths, "DATA", self.data):
            self.assertTrue(emergency.marks({}))
        self.assertTrue(all((folder / "emergency-stop.txt").is_file() and (folder / "run" / "stop-generation").is_file() for folder in (self.first, self.second)))
        seen = {n: (f"{folder}/egress-python/python3", ["python3", "-I", "/opt/vm/egress_proxy.py"]) for n, folder in enumerate((self.first, self.second), 1)}
        seen |= {n + 2: ("/usr/bin/ssh", ["ssh", "-i", f"{folder}/keys/harness_ed25519", "-R", "3128:x"]) for n, folder in enumerate((self.first, self.second), 1)}
        seen |= {9: ("/usr/bin/ssh", ["ssh", "-i", "/home/owner/key", "-R", "1:x"])}
        self.assertEqual(emergency.ways_out(seen), [1, 2, 3, 4])

    def test_the_programs_are_made_anew_for_both(self):
        computers.make(self.here)
        for folder in (self.first, self.second):
            programs.into(folder, Path(os.path.realpath(sys.executable)))
            self.assertTrue((folder / "box-linux" / "ai-computer").is_file())


@unittest.skipUnless(LINUX, "for Linux")
class Root(unittest.TestCase):
    """The program with root's rights: two boxes, and a number in the question says which."""

    def setUp(self):
        self.boxes = {one.number: rootd.Box(one) for one in paths.COMPUTERS}
        self.did = []
        for number, box in self.boxes.items():
            box.others = tuple(other for other in self.boxes.values() if other is not box)
            box.freeze = lambda still, number=number: self.did.append((number, still)) or {}
        self.conn = rootd.Conn.__new__(rootd.Conn)
        self.conn.server = types.SimpleNamespace(boxes=self.boxes)

    def ask(self, **said):
        return self.conn._answer(json.dumps(said).encode())

    def test_each_question_reaches_one(self):
        for more, number in (({}, 1), ({"computer": 1}, 1), ({"computer": 2}, 2)):
            self.assertTrue(self.ask(do="freeze", **more)["ok"])
            self.assertEqual(self.did.pop(), (number, True))

    def test_no_other_number_is_taken(self):
        for wrong in (0, 3, -1, "2", 2.0, True, None, [2]):
            self.assertEqual(self.ask(do="freeze", computer=wrong), {"ok": False, "why": "there is no such computer"}, wrong)
        self.assertEqual(self.did, [])

    def test_the_two_cannot_have_more_memory_than_there_is(self):
        whole = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20
        other = self.boxes[2]
        other.alive, other.memory_mb = (lambda: True), whole - 1500
        with self.assertRaisesRegex(rootd.Refused, "The other AI's computer may use"):
            self.boxes[1].on(None, 1, 1600)

    def test_a_screen_that_does_not_come_up_is_started_once_more(self):
        for fails, state, tries, good in ((0, "active", 1, True), (1, "failed", 2, True), (2, "failed", 3, True), (3, "failed", 3, False), (1, "active", 1, False)):
            left, asked = [fails], []

            def run(*argv, **_more):
                asked.append(argv[1])
                if argv[1] == "start" and left[0]:
                    left[0] -= 1
                    raise rootd.Refused("dependency")

            with (mock.patch.object(rootd, "run", run), mock.patch.object(rootd, "show", return_value={"ActiveState": state}),
                  mock.patch.object(rootd, "stop_unit") as stopped, mock.patch.object(rootd, "say"),
                  contextlib.nullcontext() if good else self.assertRaises(rootd.Refused)):  # fmt: skip
                self.boxes[2]._start()
            self.assertEqual((asked.count("start"), stopped.call_count), (tries, tries - 1), (fails, state))

    def test_only_its_own_line_lets_go(self):
        lines = object(), object()
        ended = []
        for number, line in zip(self.boxes, lines, strict=True):
            self.boxes[number].lease = line
            self.boxes[number].off = lambda number=number: ended.append(number)
        with mock.patch.object(rootd, "say"):
            for box in self.boxes.values():
                box.gone(lines[1])
        self.assertEqual(ended, [2])


@unittest.skipUnless(LINUX, "for Linux")
class GoesOn(unittest.TestCase):
    """Both of a pair go on after the VM was started again."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data, self.started, self.counts = Path(temp.name), [], {"one": "1", "two": "7"}
        for what in (
            mock.patch.object(again, "FILE", self.data / "host" / "at-work.json"),
            mock.patch.object(again.paths, "DATA", self.data),
            mock.patch.object(again, "life_settings", lambda life: mock.Mock(lock_path=life / "lock")),
            mock.patch.object(again, "harness_running", lambda _path: False),
            mock.patch.object(again, "_counts", lambda life: self.counts[life.name]),
            mock.patch.object(again.subprocess, "Popen", self.popen),
            mock.patch.object(again.time, "sleep"),
        ):
            what.start()
            self.addCleanup(what.stop)

    def popen(self, argv, **_more):
        self.started.append(argv)
        if "harness.owner" in argv:
            name = Path(argv[argv.index("--life") + 1]).name
            self.counts[name] = f"{int(self.counts[name]) + 1}"
        return mock.Mock(returncode=0)

    def at_work(self):
        """Both at once, as the page starts them, and the power goes."""
        with mock.patch.object(again, "_by_a_start", lambda said: True):
            for name in ("one", "two"):
                again._note({"life": str(self.data / name), "counts": self.counts[name], "by": 1})

    def lives(self):
        return sorted(Path(argv[argv.index("--life") + 1]).name for argv in self.started)

    def test_both_after_a_power_cut_and_each_once(self):
        self.at_work()
        again.go_on({}, lambda _: None)
        again.go_on({}, lambda _: None)
        self.assertEqual(self.lives(), ["one", "two"])

    def test_one_that_was_stopped_stays_stopped(self):
        self.at_work()
        self.counts["one"] = "2"
        again.go_on({}, lambda _: None)
        self.assertEqual(self.lives(), ["two"])

    def test_the_vm_goes_off_and_comes_back(self):
        self.at_work()
        with mock.patch("builtins.print"):
            again.shutdown()
        self.assertEqual(self.lives(), ["one", "two"])
        self.started.clear()
        again.go_on({}, lambda _: None)
        self.assertEqual(self.lives(), ["one", "two"])

    def test_an_update_stops_both_and_both_go_on(self):
        self.at_work()
        with mock.patch.object(again, "Control", lambda _: mock.Mock(emergency=lambda: None)):
            self.assertEqual(again.stop_for_update(lambda _: None), "")
        self.assertEqual(self.lives(), ["one", "one", "two", "two"])
        self.started.clear()
        again.go_on({again.SWITCH: False}, lambda _: None)
        self.assertEqual(self.lives(), ["one", "two"])

    def test_two_starts_in_one_moment_get_a_file_each(self):
        go, both = threading.Event(), threading.Barrier(2)

        def run(name):
            with again.at_work(self.data / name, self.counts[name]):
                both.wait(10)
                go.wait(10)

        with mock.patch.object(again, "_by_a_start", lambda said: True):
            threads = [threading.Thread(target=run, args=(name,)) for name in ("one", "two")]
            for thread in threads:
                thread.start()
            with contextlib.suppress(threading.BrokenBarrierError):
                for _ in range(100):
                    if len(again._noted()) == 2:
                        break
                    threading.Event().wait(0.05)
            self.assertEqual(sorted(Path(said["life"]).name for _, said in again._noted()), ["one", "two"])
            go.set()
            for thread in threads:
                thread.join(10)
        self.assertEqual(again._noted(), [])


@unittest.skipUnless(LINUX, "for Linux")
class Memory(unittest.TestCase):
    def test_what_each_of_two_gets(self):
        for total_gb, one, each in ((8, 4608, 2048), (12, 8192, 4096), (16, 8192, 6144), (32, 8192, 8192), (4, 2048, 2048)):
            with mock.patch.object(computer, "_bytes", lambda _name, gb=total_gb: gb * 2**30):
                self.assertEqual(computer.for_two(one), each, total_gb)


if __name__ == "__main__":
    unittest.main()
