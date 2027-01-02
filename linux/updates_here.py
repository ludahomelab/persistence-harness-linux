"""A new version of the Linux harness, as the page sees it: in place of app/updates.py and of the Windows program's
window. It looks, says so, and hands the owner's click on. It cannot install anything: this program's account may not
change the program. It asks root's updater by connecting to a socket, and says nothing there (linux/updater.py).

Who may press the button: every device that the owner let in, as for everything else on the page. Such a device has
full control of the harness anyway, there is no window at the VM that could be kept for it, and all that the button
can bring is the newest release of the owner's own repository. The AI has no way to this page or to the socket.

A click counts for the version and for the run that were shown, and no other. The run is stopped gently, and only when
everything is loaded, checked and made ready. It goes on by itself afterwards, if it was at work."""

import contextlib
import json
import socket
import threading
import time
from http import HTTPStatus
from pathlib import Path

from app.updates import ACTS, NEVER, NOTHING, OTHER, ROUTE

from . import again, paths, releases

DAY, AGAIN, SOON, LOOKS = 86400, 3600, 90, 600
SAID_FOR = 7 * DAY
READY_SECONDS = 3 * 3600
AT_WORK = "An update is at work already."
MOVED = "A newer version came out in the meantime. Look at what is new, and choose again."
STARTED = "{} was started in the meantime, so nothing was installed and it goes on. Choose again if it may be stopped."
NO_ANSWER = "The updater did not take the wish. Restart the VM, or update in its console as the setup guide says."


class Updates:
    """run(): the name of the run that works, or ""."""

    def __init__(self, data: Path, run, say, code: Path = paths.CODE):
        self._file, self._settings = data / "host" / "updates.json", data / "settings.json"
        self._run, self._say, self._code = run, say, code
        self._guard = threading.Lock()
        self._kept = self._read()
        self._offer = self._from_before()
        self._said, self._fault, self._busy, self._looking = "", "", False, False
        self.wish: dict = {"id": 0, "act": "", "run": ""}  # (what app/host.py tells a window; there is none)
        self.window = lambda: True

    # ---- what is kept over a new start of this program ----------------------------------------------

    def _read(self) -> dict:
        try:
            said = json.loads(self._file.read_text("utf-8"))
            return said if isinstance(said, dict) else {}
        except (OSError, ValueError):
            return {}

    def _keep(self, **more) -> None:
        self._kept |= more
        new = self._file.with_suffix(".new")
        with contextlib.suppress(OSError):
            new.write_text(json.dumps(self._kept), "utf-8")
            new.replace(self._file)

    def _from_before(self) -> releases.Release | None:
        with contextlib.suppress(releases.Problem):
            return self._newer(releases.read(json.dumps(self._kept.get("offer")).encode()))
        return None

    def _newer(self, found: releases.Release) -> releases.Release | None:
        return found if releases.is_newer(found, releases.here(self._code)) else None

    # ---- looking ------------------------------------------------------------------------------------

    def begin(self) -> None:
        threading.Thread(target=self._daily, daemon=True).start()

    def _wanted(self) -> bool:
        with contextlib.suppress(OSError, ValueError, AttributeError):
            return json.loads(self._settings.read_text("utf-8")).get("look_for_updates", True) is not False
        return True

    def _daily(self) -> None:
        time.sleep(SOON)
        while True:
            looked = self._kept.get("looked")
            due = type(looked) is not int or not 0 <= time.time() - looked < DAY
            if due and self._wanted() and not self._busy:
                self._find()
            time.sleep(LOOKS)

    def _find(self) -> str:
        """What there is to say of a look, for whoever looked by hand."""
        self._looking = True
        try:
            try:
                found = releases.newest()
            except releases.Problem as problem:
                self._keep(looked=int(time.time()) - DAY + AGAIN)
                return str(problem)
            self._keep(looked=int(time.time()))
            self._offer = self._newer(found)
            self._keep(offer=vars(found) | {"form": 1} if self._offer else None)
            if self._offer:
                return ""
            return f"Version {releases.here(self._code).version} is the newest one."
        finally:
            self._looking = False

    # ---- how it stands ------------------------------------------------------------------------------

    @staticmethod
    def _of_root(path: Path) -> dict:
        try:
            said = json.loads(path.read_text("utf-8"))
            return said if isinstance(said, dict) else {}
        except (OSError, ValueError):
            return {}

    def _now(self) -> dict | None:
        root, offer = self._of_root(paths.UPDATE_STATE), self._offer
        if root.get("state") in ("loading", "stopping", "installing"):
            return {"state": root["state"], "version": root.get("version", ""), "notes": "", "words": "",
                    "bytes": root.get("bytes", 0), "percent": root.get("percent", 0)}  # fmt: skip
        shown = {"version": offer.version if offer else "", "notes": offer.notes if offer else "", "bytes": offer.size if offer else 0,
                 "percent": 0}  # fmt: skip
        if self._busy:
            return shown | {"state": "loading", "words": ""}
        if self._fault and offer:
            return shown | {"state": "failed", "words": self._fault}
        last = self._of_root(paths.UPDATE_LAST)
        if last.get("id") and last["id"] != self._kept.get("closed") and 0 <= time.time() - last.get("at", 0) < SAID_FOR:
            said = {"version": last.get("version", ""), "words": last.get("words", "")}
            if last.get("good"):
                return shown | said | {"state": "done", "notes": releases.here(self._code).notes}
            if offer:
                return shown | said | {"state": "failed"}
        if offer is None or (self._kept.get("later") == offer.version and time.time() - self._kept.get("later_at", 0) < DAY):
            return None
        return shown | {"state": "offer", "words": self._before_the_click(shown["notes"])}

    @staticmethod
    def _before_the_click(notes: str) -> str:
        """What has to be known before the click stands beside the button, and not only behind "What is new"."""
        start = "- IMPORTANT: "
        said = [line.removeprefix(start).strip() for line in notes.splitlines() if line.startswith(start)]
        return " ".join(f"{one[:1].upper()}{one[1:]}" for one in said)

    def look(self) -> dict | None:
        now = self._now()
        return None if now is None else now | {"run": self._run()}

    def told(self, _body: dict) -> tuple[dict, None]:
        """No window here says anything."""
        return {}, None

    # ---- what the page asks for ---------------------------------------------------------------------

    def answer(self, method: str, path: str, body: dict | None = None, _asker=None) -> tuple:
        if (method, path) == ("POST", ROUTE):
            body = body or {}
            if (act := body.get("act")) not in ACTS:
                return HTTPStatus.BAD_REQUEST, {"error": "that request was not understood"}
            if why := {"look": self._look, "later": self._later, "now": self._install_now}[act](body):
                return HTTPStatus.CONFLICT, {"error": why}
        elif (method, path) != ("GET", ROUTE):
            return HTTPStatus.NOT_FOUND, {"error": "there is nothing here"}
        return HTTPStatus.OK, {"possible": True, "update": self.look(), "said": self._said}

    def _look(self, _body: dict) -> str:
        """Settings, "Check now"."""
        if not releases.here(self._code).version:
            return NEVER
        with self._guard:
            if self._busy or self._looking:
                return ""
            self._looking, self._said = True, ""

        def find() -> None:
            self._keep(later="", closed=self._of_root(paths.UPDATE_LAST).get("id"))
            self._fault, said = "", self._find()
            self._said = said

        threading.Thread(target=find, daemon=True).start()
        return ""

    def _later(self, _body: dict) -> str:
        if self._busy:
            return AT_WORK
        self._fault, self._said = "", ""
        now = self._now() or {}
        self._keep(closed=self._of_root(paths.UPDATE_LAST).get("id"))
        if now.get("state") in ("offer", "failed"):
            self._keep(later=now["version"], later_at=int(time.time()))
        return ""

    def _install_now(self, body: dict) -> str:
        with self._guard:
            if self._busy or self._of_root(paths.UPDATE_STATE).get("state"):
                return AT_WORK
            offer, named = self._offer, self._run()
            if offer is None or (self._now() or {}).get("state") not in ("offer", "failed"):
                return NOTHING
            if named and body.get("run") != named:
                return OTHER.format(named)
            self._busy, self._fault, self._said = True, "", ""
        self._keep(later="", closed=self._of_root(paths.UPDATE_LAST).get("id"))
        threading.Thread(target=self._install, args=(offer, named), daemon=True).start()
        return ""

    # ---- the update, from this side -----------------------------------------------------------------

    def _install(self, offer: releases.Release, named: str) -> None:
        """The other end is root's. It ends this very program on the way, so what comes after a good update is said by
        the next one. Here are only the ways it does not come to that."""
        stopped = False
        try:
            if why := self._still(offer):
                self._fault = why
                return
            before = self._of_root(paths.UPDATE_LAST).get("id")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as line:
                line.settimeout(20)
                line.connect(str(paths.UPDATE_SOCKET))
                began, heard = time.monotonic(), False
                while time.monotonic() - began < READY_SECONDS:
                    time.sleep(1)
                    state = self._of_root(paths.UPDATE_STATE).get("state")
                    heard = heard or bool(state)
                    if self._of_root(paths.UPDATE_LAST).get("id") != before:
                        break  # (it ended, and says why)
                    if not heard and time.monotonic() - began > 60:
                        self._fault = NO_ANSWER
                        break
                    if state == "stopping" and not stopped and (now := self._run()):
                        if now != named:
                            self._fault = STARTED.format(now)
                            break
                        self._say("the update is ready, and the run is stopped for it")
                        stopped = True
                        if why := again.stop_for_update(self._say):
                            self._fault = why
                            break
        except OSError as error:
            self._fault = f"{NO_ANSWER} ({error.strerror})"
        except Exception as error:
            self._say(f"update: {type(error).__name__}: {error}")
            self._fault = f"Something went wrong ({type(error).__name__}). Nothing was changed."
        finally:
            if stopped:
                self._goes_on()
            self._busy = False

    def _still(self, offer: releases.Release) -> str:
        """The click was for this version. Root takes the newest one, whatever that is, so it has to be the same."""
        try:
            found = self._newer(releases.newest())
        except releases.Problem as problem:
            return f"{problem} Nothing was changed."
        if found is not None and found == offer:
            return ""
        self._offer = found
        self._keep(offer=vars(found) | {"form": 1} if found else None)
        return MOVED if found else "This version is not offered any more. Nothing was changed."

    def _goes_on(self) -> None:
        """The run was stopped, and the versions did not change places: it goes on with the one that is there."""
        until = time.monotonic() + 120
        while self._of_root(paths.UPDATE_STATE).get("state") and time.monotonic() < until:
            time.sleep(0.5)
        again.go_on({}, self._say)

