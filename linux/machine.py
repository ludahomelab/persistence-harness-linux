"""Start and stop the AI's computer: what vm/start.ps1, vm/stop.ps1 and vm/snapshot.ps1 do on
Windows, with the same arguments, the same order, the same checks and the same exit codes. -Second: all
of it is about the second computer of a pair (harness/place.py).

    python -m linux.machine start -Internet -ShownTimezone <zone> -TunnelUser <account>
                    -RefuseDuringEmergencyStop -Authorized [-ProfileCpus n -ProfileMemoryMB n]
        0 it is on   3 not known what runs   4 part of it still runs   5 the disk is not this run's
    python -m linux.machine stop [-ResumedFirst] [-GentleOnly] [-WaitSeconds n]
                    [-ForStart c -ForLife f -ForWindow w -MachineCount c]
        0 nothing of it runs   1 something may   2 refused   3 and 4 a later start has it   5 not
        confirmed (-GentleOnly)
    python -m linux.machine snapshot (-List | -Name <name> [-Delete] [-Exact]) [-ForLife f]

The words of the long comments in those three files hold here too. What differs is said here."""

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from harness import place, power, run_disks, startwindow
from harness.world.shell import ssh_options
from vm import stopcount

from . import ask, paths

GUEST_SECONDS = 20
CPUS, MEMORY_MB = 4, 4096
QEMU_IMG = Path("/usr/bin/qemu-img")
SOCKETS = ("qmp.sock", "control.sock", "view.sock", "events.sock", "nbd.sock", "storage.sock")
RECORDS = ("qemu.pid", "proxy.pid", "supervisor.pid")


def say(words: str) -> None:
    print(words, flush=True)


def vm_name(vm) -> str:
    """Nothing in the AI's computer says that it is the second one, and no name here does."""
    return (place.second() if vm.second else place.HERE).machine_name


class Exit(Exception):
    def __init__(self, code: int, words: str = ""):
        super().__init__(words)
        self.code, self.words = code, words


def leftovers(vm) -> list[tuple[str, int, int, str]]:
    """(role, number, creation time, program) of every process of this machine. OSError: not known."""
    found = {}
    supervisor = power.supervisor_record(vm)
    if supervisor:
        who = power.identity(supervisor["pid"])
        if who:
            found[supervisor["pid"]] = ("supervisor", *who)
    seen = power._machine_processes(vm)
    if not seen.complete:
        raise OSError("the programs that run here could not be listed")
    for pid, who in seen.verified.items():
        found[pid] = ("ai-computer", *who)
    others = power._vm_processes(vm)
    if others is None or any(created is None for _, _, created in others):
        raise OSError("a program of the machine could not be identified")
    for pid, image, created in others:
        found[pid] = ("tunnel" if Path(image).name == "ssh" else "proxy", created, image)
    return [(role, pid, created, image) for pid, (role, created, image) in found.items()]


def guest(vm, account: str, command: str, seconds: float = GUEST_SECONDS) -> str | None:
    """One command in the AI's computer. None: no whole answer."""
    key = "harness_ed25519" if account == "user" else "harness-account_ed25519"
    reach = ssh_options("127.0.0.1", account, vm.root / "keys" / key, vm.ssh_port,
                        vm.root / "keys" / "known_hosts", "/usr/bin/ssh")
    try:
        done = subprocess.run(
            [*reach, command],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds,
            errors="replace", check=False,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


# ---- start -------------------------------------------------------------------------------------


def start(vm, given) -> int:
    run, began = vm.run, time.monotonic()
    try:
        left = leftovers(vm)
    except OSError as error:
        raise Exit(3, f"{error}. Nothing was started.") from None
    if left:
        named = "\n".join(f"  {role} {pid}" for role, pid, _, _ in left)
        raise Exit(4, f"still running from an earlier start, so nothing was started:\n{named}")
    for folder in (run, run / "screens", run / "view", vm.root / "logs" / "egress"):
        folder.mkdir(parents=True, exist_ok=True)
    for name in (*SOCKETS, *RECORDS):
        (run / name).unlink(missing_ok=True)
    if given.RefuseDuringEmergencyStop:
        if vm.mark.exists():
            raise Exit(1, "an emergency stop is in force, so nothing was started")
    else:
        vm.mark.unlink(missing_ok=True)
    (run / "shown-timezone.txt").write_text(given.ShownTimezone, "ascii")
    record = startwindow.last_start(vm) if given.Authorized else None
    life = record.get("life_folder") if record else given.ForLife
    if run_disks.separate(vm.root) and (why := run_disks.not_mine(vm.root, Path(life or "/"))):
        raise Exit(5, why)
    cpus = given.ProfileCpus or min(CPUS, os.cpu_count() or 1)
    memory = given.ProfileMemoryMB or MEMORY_MB
    machine = [
        "-I", str(paths.CODE / "linux" / "guest.py"), "-name", vm_name(vm), "-nodefaults",
        "-smp", str(cpus), "-m", str(memory),
        "-drive", f"file={run_disks.slot(vm.root)},format=qcow2,discard=unmap",
        "-netdev", f"hostfwd=tcp:127.0.0.1:{vm.ssh_port}-:22",
        "-pictures", str(run / "screens"), "-pictures", str(run / "view"),
        *(word for name in ("qmp", "control", "view")
          for word in ("-qmp", f"unix:{run}/{name}.sock,server=on,wait=off")),
    ]  # fmt: skip
    words = ["1" if given.Internet else "0", "1", f"--shown-timezone={given.ShownTimezone}",
             f"--tunnel-user={given.TunnelUser}", *(["--guarded"] if given.Authorized else []), *machine]  # fmt: skip
    (vm.root / "logs" / "qemu-stderr.log").write_bytes(b"")
    launch = run / "launch.json"
    launch.with_suffix(".new").write_text(json.dumps(words), "utf-8")
    launch.with_suffix(".new").replace(launch)
    if given.Authorized:
        asked = [str(cpus), str(memory)] if given.ProfileCpus else []
        ok, why = stopcount.authorized(run, resources=asked)
        if not ok or vm.mark.exists():
            raise Exit(1, f"start authorization failed ({why}), so nothing was started")
    number = paths.computer_of(vm.root).number
    ask.ask("machine", 60, to="stop", computer=number)
    ask.ask("machine", 60, to="start", computer=number)
    say("started under supervise.py; waiting for ssh...")
    _wait_for_ssh(vm, given, began)
    _say_of_the_internet(vm, given)
    return 0


def _wait_for_ssh(vm, given, began: float) -> None:
    seen = False
    while time.monotonic() - began < given.WaitSeconds:
        there = power.read_record(vm.run / "supervisor.pid") is not None
        if (seen or time.monotonic() - began > 30) and power.supervisor_absent(vm) and not there:
            log = (vm.root / "logs" / "qemu-stderr.log").read_text("utf-8", "replace")[-800:]
            raise Exit(1, f"the machine stopped: {log}")
        seen = seen or there
        if guest(vm, given.TunnelUser, "echo up") == "up":
            say(f"ssh answered after {time.monotonic() - began:.0f} seconds")
            return
        time.sleep(1)
    raise Exit(1, f"ssh did not answer within {given.WaitSeconds} seconds (the machine is still running)")


def _say_of_the_internet(vm, given) -> None:
    look = "ss -Htln 'sport = :3128'"
    if not given.Internet:
        say("no internet: no egress proxy was started" if not guest(vm, given.TunnelUser, look)
            else "WARNING: something listens on port 3128 inside although no way out was asked for")  # fmt: skip
        return
    until = time.monotonic() + 60
    while time.monotonic() < until:
        tunnels = [pid for pid, image, _ in power._vm_processes(vm) or [] if Path(image).name == "ssh"]
        if tunnels and guest(vm, given.TunnelUser, look):
            say(f"internet: the egress proxy's ssh tunnel runs (process {tunnels[0]}), and port 3128 "
                "inside is listened on")  # fmt: skip
            with contextlib.suppress(OSError, ValueError, AttributeError):
                if json.loads((vm.root / "internet.json").read_text())["on"] is True:
                    return
            say("The internet of this run is switched off: the proxy lets nothing out.")
            return
        time.sleep(1)
    say("WARNING: -Internet was asked for, but the tunnel and listener were not confirmed together; "
        "see logs/egress-stderr.log")  # fmt: skip


# ---- stop --------------------------------------------------------------------------------------


class Stop:
    def __init__(self, vm, given):
        self.vm, self.given, self.begun, self.forced = vm, given, False, ""
        bound = (given.ForStart, given.ForLife, given.ForWindow, given.MachineCount)
        self.bound, self.whole = any(bound), all(bound)

    def taken_over(self) -> None:
        """A conditional stop ends as soon as the machine is no longer that start's."""
        if not self.bound:
            return
        g, code = self.given, 2
        if self.whole:
            code = stopcount.window_status(self.vm.run, g.ForStart, g.ForLife, g.ForWindow, g.MachineCount)
        if code not in (0, 3):
            raise Exit(2, "The window's authority or the stop state could not be confirmed. Nothing further was done.")
        if code == 3:
            raise Exit(4, "a later start has taken the model's machine over, but this stop had already begun") \
                if self.begun else Exit(3, "a later start has taken the model's machine over: it is left to that start")  # fmt: skip

    def _end(self, roles: tuple[str, ...], why: str, original=None) -> None:
        for role, pid, created, image in leftovers(self.vm):
            if role not in roles or (role == "ai-computer" and (pid, created) != original):
                continue
            self.taken_over()
            self.begun = True
            outcome = power.end_process(pid, created, [image])
            if role == "ai-computer" and outcome == "ended":
                self.forced = "The AI's computer was ended during cleanup."
            say(f"{why}: {role} {pid}: {outcome}")

    def _gone(self, original, seconds: float) -> bool:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            who, known = power._looked_at(original[0])
            if known and (who is None or who[0] != original[1]):
                return True
            time.sleep(0.2)
        return False

    def _like_a_power_cut(self, original, why: str) -> None:
        if self.given.GentleOnly:
            raise Exit(5, "The machine did not shut itself down. Nothing was forced. The outcome is unconfirmed.")
        self.begun = True
        self.taken_over()
        try:
            power.qmp(self.vm.run / "control.sock", "quit", timeout=10)
            self.forced = "The AI's computer was ended after a quit request."
        except (OSError, ValueError) as error:
            say(f"The quit request was not confirmed ({error}).")
        self._gone(original, 60)
        cut = (f"{why}. For the model's machine that is like a power cut: what it had not yet written "
               "to its disk (up to about 30 seconds) may be lost")  # fmt: skip
        say(cut)
        with contextlib.suppress(OSError), (self.vm.root / "logs" / "power-cuts.log").open("a") as log:
            log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {cut}\n")

    def _reason(self, original) -> str:
        for _ in range(10):
            with contextlib.suppress(OSError, ValueError, TypeError, KeyError):
                record = json.loads((self.vm.run / "last-exit.json").read_text())
                if (record["pid"], record["created"]) == original:
                    return record["reason"]
            time.sleep(0.5)
        return "unknown"

    def run(self) -> int:
        vm, given = self.vm, self.given
        if given.GentleOnly and (given.ResumedFirst or not self.whole):
            raise Exit(2, "A gentle shutdown needs the start it belongs to. Nothing was requested.")
        self.taken_over()
        if not given.GentleOnly:
            self._end(("proxy", "tunnel"), "network process")
        seen = power._machine_processes(vm).verified
        original = next(((pid, who[0]) for pid, who in seen.items()), None) if len(seen) == 1 else None
        self.taken_over()
        left_by_itself = False
        if original is None:
            say("No running computer of the AI was confirmed for this machine.")
        else:
            left_by_itself = self._power_button(original)
        if given.GentleOnly and not left_by_itself:
            raise Exit(5, "The exit of the machine was not confirmed.")
        until = time.monotonic() + 5
        while time.monotonic() < until and not power.supervisor_absent(vm):
            time.sleep(0.2)
        self.taken_over()
        self._end(("supervisor", "proxy", "tunnel", "ai-computer"), "left over", original)
        return self._clean()

    def _power_button(self, original) -> bool:
        vm, given = self.vm, self.given
        frozen = vm.mark.exists() and not given.ResumedFirst
        state = None
        if not frozen:
            with contextlib.suppress(OSError, ValueError, IndexError):
                state = power.qmp(vm.run / "control.sock", "query-status", timeout=10)[0]
        paused = isinstance(state, dict) and state.get("running") is False
        if frozen or paused:
            if given.ForStart:
                raise Exit(2)
            why = ("an emergency stop is marked: it was ended without letting it run again" if frozen
                   else "it was paused: it was ended without letting it run again")  # fmt: skip
            self._like_a_power_cut(original, why)
            return False
        self.begun = True
        self.taken_over()
        try:
            power.qmp(vm.run / "control.sock", "system_powerdown", timeout=10)
            say(f"The power button was pressed. Waiting up to {given.WaitSeconds} seconds for it to shut down.")
        except (OSError, ValueError):
            say(f"The shutdown request was not confirmed. Waiting up to {given.WaitSeconds} seconds.")
        if self._gone(original, given.WaitSeconds):
            say("The AI's computer shut itself down." if self._reason(original) == "guest-shutdown"
                else "The AI's computer is off. That it shut down cleanly was not verified.")  # fmt: skip
            return True
        self._like_a_power_cut(original, f"It did not shut down within {given.WaitSeconds} seconds")
        return False

    def _clean(self) -> int:
        until, left = time.monotonic() + 10, None
        while time.monotonic() < until:
            with contextlib.suppress(OSError):
                left = leftovers(self.vm)
                if not left:
                    break
            time.sleep(0.5)
        if left is None or left:
            named = ", ".join(f"{role} {pid}" for role, pid, _, _ in left or [])
            raise Exit(1, f"Machine shutdown unconfirmed. Records and any emergency stop mark are kept. {named}")
        with contextlib.suppress(OSError):
            ask.ask("machine", 60, to="stop", computer=paths.computer_of(self.vm.root).number)
        for name in (*SOCKETS, *RECORDS):
            self.taken_over()
            (self.vm.run / name).unlink(missing_ok=True)
        self.taken_over()
        if not self.given.ForStart:
            self.vm.mark.unlink(missing_ok=True)
        if self.forced:
            say(self.forced)
        say("nothing of the machine runs (checked)")
        return 0


# ---- snapshots -----------------------------------------------------------------------------------


def snapshot(vm, given) -> int:
    def whose() -> None:
        if run_disks.separate(vm.root) and (why := run_disks.not_mine(vm.root, Path(given.ForLife or "/"))):
            raise Exit(1, why)

    def image(*words) -> int:
        return subprocess.call([str(QEMU_IMG), "snapshot", *words, str(run_disks.slot(vm.root))])

    whose()
    if given.List:
        return image("-l")
    if not given.Name or not re.fullmatch("[A-Za-z0-9_-]+", given.Name):
        raise Exit(1, "use only letters, digits, - and _ in the name")
    if leftovers(vm):
        raise Exit(1, "the machine is running: stop it first")
    whose()
    if given.Delete:
        return image("-d", given.Name)
    name = given.Name if given.Exact else f"{given.Name}_{datetime.now():%Y%m%d-%H%M%S}"
    if code := image("-c", name):
        return code
    say(f"snapshot {name} taken")
    return 0


def _arguments(argv: list[str]):
    parser = argparse.ArgumentParser(prog="python -m linux.machine", allow_abbrev=False)
    parser.add_argument("do", choices=["start", "stop", "snapshot"])
    for name in ("Internet", "RefuseDuringEmergencyStop", "Authorized", "ResumedFirst", "GentleOnly",
                 "List", "Delete", "Exact", "Second"):  # fmt: skip
        parser.add_argument(f"-{name}", action="store_true")
    for name in ("ShownTimezone", "TunnelUser", "ForStart", "ForLife", "ForWindow", "MachineCount", "Name"):
        parser.add_argument(f"-{name}", default="")
    for name in ("ProfileCpus", "ProfileMemoryMB", "WaitSeconds"):
        parser.add_argument(f"-{name}", type=int, default=0)
    given = parser.parse_args(argv)
    given.WaitSeconds = given.WaitSeconds or (300 if given.do == "start" else 120)
    given.ShownTimezone = given.ShownTimezone or "local"
    given.TunnelUser = given.TunnelUser or "user"
    return given


def main(argv: list[str] | None = None) -> int:
    given = _arguments(sys.argv[1:] if argv is None else argv)
    here = place.second() if given.Second else place.HERE
    if here.machine is None:
        say(f"It is not known where the machine is: {here.problem or 'none is set up'}.")
        return 1
    vm = power.VmPaths.at(here.machine)
    try:
        match given.do:
            case "start":
                return start(vm, given)
            case "stop":
                return Stop(vm, given).run()
        return snapshot(vm, given)
    except Exit as end:
        if end.words:
            say(end.words)
        return end.code
    except (OSError, run_disks.DiskError) as error:
        say(str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
