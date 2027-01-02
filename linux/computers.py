"""The second computer, for the other AI of a pair (two models in one run), and where the two differ. In place of
app/second_machine.py, which loads and builds a whole second one for Windows.

Here nothing has to be loaded, and no administrator is needed: the second computer begins from the same clean system as the
first, which no AI has ever used. That file is there once (harness/run_disks.py, clean_of), so a second computer takes no
space until a run has one. Then its disk is as large as any other run's.

What it does not share: its folder, each run's disk, its box with accounts of its own, its screen, its web filter and
tunnel, its marks and its stop counts. What is the same: the keys, which only prove to the harness that the box is the
one it made. Neither AI can come near the other's door, since neither box has a network."""

import os
import shutil
import socket
import threading
from contextlib import suppress
from pathlib import Path

from harness import place
from harness.run_machine import RunMachine

from . import paths, programs

KEYS = ("harness_ed25519", "harness-account_ed25519", "vm_host_ed25519")
PORTS = range(2223, 2243)
FOLDERS = "run run/screens run/view logs logs/egress disk disks".split()  # (as linux/install.py makes those of the first one)
READY, CANNOT = "ready", "cannot"


def _port(not_this: int) -> int:
    for port in PORTS:
        if port == not_this:
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s, suppress(OSError):
            s.bind(("127.0.0.1", port))
            return port
    raise OSError(None, "no port inside the VM is free for it")


def _written(path: Path, text: str) -> None:
    new = path.with_name(path.name + ".new")
    with new.open("w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    new.replace(path)


def make(first: place.Place) -> None:
    """place-2.txt is written last: until then nothing knows of a second one. It can be done again."""
    machine = place.beside(first.machine)
    if machine != paths.SECOND.machine:
        raise OSError(None, f"the first computer is not in {paths.FIRST.machine}")
    for folder in (machine, *(machine / name for name in FOLDERS)):
        folder.mkdir(mode=0o700, exist_ok=True)
    keys = machine / "keys"
    keys.mkdir(mode=0o700, exist_ok=True)
    for name in KEYS:
        for file in (first.machine / "keys" / name, first.machine / "keys" / f"{name}.pub"):
            if file.is_file() and not (keys / file.name).is_file():
                shutil.copyfile(file, keys / file.name)
                os.chmod(keys / file.name, 0o600)
    port = _port(first.ssh_port)
    known = (first.machine / "keys" / "known_hosts").read_text("ascii").replace(f"]:{first.ssh_port} ", f"]:{port} ")
    _written(keys / "known_hosts", known)
    programs.into(machine, Path(os.path.realpath("/usr/bin/python3")))
    _written(first.folder / place.SECOND,
             f"machine={machine}\nssh port={port}\nmachine name={first.machine_name}\nengine=\nmodel=\nembedding=\n")  # fmt: skip


class Second:
    """For the page, as app/second_machine.py is: it is made ready when the program starts."""

    def __init__(self, _data: Path, _product: dict, *, first=lambda: place.HERE):
        self._first, self._turn = first, threading.Lock()
        threading.Thread(target=self.tell, daemon=True).start()

    def tell(self) -> dict:
        with self._turn:
            first = self._first()
            there = RunMachine(here=lambda: first)
            if why := there.problem():
                return {"state": CANNOT, "text": f"The first computer has to be in order. {why}"}
            if there.second.problem() and not there.second.lost:
                try:
                    make(first)
                except (OSError, ValueError) as error:
                    return {"state": CANNOT, "text": f"The second computer could not be made ready: {error}."}
            why = there.second.problem()
            return {"state": CANNOT, "text": why} if why else {"state": READY}

    def begin(self, _agreed: list[str]) -> None:
        self.tell()

    def answer(self, _key: str, _yes: bool) -> bool:
        return False

    def working(self) -> list[str]:
        return []

    def loading(self) -> None:
        return None

    def stop(self) -> None:
        """Nothing of it goes on by itself."""
