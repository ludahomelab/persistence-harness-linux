"""harness/world/disk_hold.py for the box: the AI's disk held still while it is copied.

On Windows the machine's own root asks its kernel for it (fsfreeze). A box has no right to that, so
rootd.py does the same from outside. What it promises is the same: whatever writes waits, nobody can
tell it from a slow disk, and it can never stay held. It lets go by itself after HELD_FOR, and at
once when this connection ends."""

import contextlib
import json

from harness import place
from harness.world.disk_hold import HELD_FOR
from harness.world.files import FilesUnavailable

from . import ask

ANSWER_SECONDS = 40


class DiskHold:
    def __init__(self, shell, look=lambda: None):
        self.held = False
        second = place.second()
        self._computer = 2 if second.ssh_port is not None and shell.port == second.ssh_port else 1
        look()
        try:
            self._sock = ask.connect(ANSWER_SECONDS)
        except ask.RootError as error:
            raise FilesUnavailable(str(error)) from None
        self._lines = self._sock.makefile("rwb")
        try:
            self.held = self._say("hold", seconds=HELD_FOR).get("held") is True
        except ask.RootError:
            self.end()

    def _say(self, do: str, **more) -> dict:
        try:
            self._lines.write(json.dumps({"do": do, "computer": self._computer, **more}).encode() + b"\n")
            self._lines.flush()
        except OSError as error:
            raise ask.RootError(str(error)) from None
        return ask.said(self._lines)

    def release(self) -> bool:
        """The copy is made: let go. Whether nothing could be written until now."""
        try:
            if not self.held:
                return False
            return self._say("release").get("whole") is True
        except ask.RootError as error:
            raise FilesUnavailable(str(error)) from None
        finally:
            self.end()

    def end(self) -> None:
        self.held = False
        with contextlib.suppress(OSError):
            self._lines.close()
        self._sock.close()
