"""What the page's program (app/) does differently on Linux, in one place: things that exist only on
Windows are said not to be here, instead of failing half way."""

from http import HTTPStatus
from pathlib import Path

from . import releases

CODE = Path(__file__).resolve().parents[1]

NO_DICTATION = (
    "Dictation is not in the Linux version: its speech program is made for Windows. Use the "
    "dictation of your phone's or computer's own keyboard instead."
)
NO_ENGINE = (
    "In the Linux version no model runs in this VM. Start the model on another computer, then add "
    "that computer's address here as a server, or add a model from a cloud provider."
)
MODEL_ACTS = ("remove", "server")  # what of app/models.py makes sense here
NO_SETUP = "There is no setup to open again here. Run the installer once more in the VM to repair it"
WITH_THE_VM = (
    "It starts with the VM. To change that, open the VM's console and type: "
    "sudo persistence-harness autostart off"
)


class NoFiles:
    """In place of app/dictation_files.py."""

    def tidy(self) -> None:
        """Nothing is there to be tidied."""


class Dictation:
    """In place of app/dictation.py."""

    def __init__(self, _data=None):
        self.files = NoFiles()

    def answer(self, method: str, _path: str, _body=None, _asker=None) -> tuple:
        if method == "GET":  # (then the page shows no microphone and no page for it, ui/static/microphone.js)
            return HTTPStatus.NOT_FOUND, {"error": NO_DICTATION}
        return HTTPStatus.CONFLICT, {"error": NO_DICTATION}

    def working(self) -> list[str]:
        return []

    def loading(self) -> None:
        return None

    def stop(self) -> None:
        """Nothing is there to be ended."""


class Setup:
    """In place of app/setup.py: the installer in the VM has done all of it."""

    routes = frozenset({"/"})

    def __init__(self, *_given, **_more):
        pass

    def working(self) -> list[str]:
        return []

    def stop(self) -> None:
        """Nothing is there to be ended."""

    def answer(self, *_given) -> tuple:
        words = f"<!doctype html><title>Not installed whole</title><p>{NO_SETUP}."
        return HTTPStatus.SERVICE_UNAVAILABLE, words.encode(), "text/html; charset=utf-8"


def stays(_name: str, _wanted: bool) -> None:
    """The page cannot change what starts with the VM: that is root's."""
    raise OSError(1, WITH_THE_VM)


def allowed(product: dict) -> dict:
    """The two ways to a cloud plan whose sign-in opens a window on the PC itself. A VM without
    anybody in front of it cannot do that. The cloud by a key is not touched. The number is the Linux
    version's own, and new ones are looked for in its own place (linux/updates_here.py)."""
    return product | {
        "chatgpt_plan": False,
        "claude_code": False,
        "address": releases.REPOSITORY,
        "update_address": releases.NEWEST,
        "shown": releases.shown(product.get("version", "?"), CODE),
    }
