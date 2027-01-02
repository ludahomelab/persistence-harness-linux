"""Where everything of the Linux version is. Only constants, so that the small program that runs as
root (rootd.py), the services and the installer can never mean different places."""

from dataclasses import dataclass
from pathlib import Path

CODE = Path("/opt/persistence-harness")          # the program: root's, nobody else may change it
VENV = Path("/opt/persistence-harness-python")   # its Python packages: root's
HOME = Path("/var/lib/persistence-harness")      # all that the harness keeps: its own account's
DATA = HOME / "data"                             # runs, settings, archive
MACHINE = HOME / "machine"                       # the AI's computer: disks, keys, logs, controls
SETTINGS = Path("/etc/persistence-harness")      # what the installer was told: root's

RUN = Path("/run/persistence-harness")           # root:persistence, not for others
ROOT_SOCKET = RUN / "root.sock"                  # the harness asks rootd here
COOKIE = RUN / "screen-cookie"                   # the key to the screen, for the harness
DOOR = RUN / "door"                              # the one way into the AI's box (a socket file)
BOX = Path("/run/persistence-harness-box")       # root's alone: the AI's disk is mounted here
BOX_ROOT = BOX / "root"
SCREEN = Path("/run/persistence-harness-screen")  # the screen's own key file
X_SOCKET = Path("/tmp/.X11-unix/X0")
NBD_SOCKET = MACHINE / "run" / "nbd.sock"
NBD_DEVICE = Path("/dev/nbd0")

HARNESS = "persistence"                          # the account the harness runs as
SCREEN_USER = "persistence-screen"               # the account the screen (Xorg) runs as
FIRST_ID, IDS = 720896000, 65536                 # what the box's accounts 0 to 65535 are outside it

# An update of the harness itself (linux/transaction.py). Root's, and readable: the page shows how it stands.
UPDATE = Path("/var/lib/persistence-harness-update")
UPDATE_JOURNAL = UPDATE / "journal.json"         # there only while the old and the new version change places
UPDATE_LAST = UPDATE / "last.json"               # what became of the last one
UPDATE_RUN = Path("/run/persistence-harness-update")
UPDATE_STATE = UPDATE_RUN / "state.json"
UPDATE_SOCKET = UPDATE_RUN / "ask.sock"          # to be connected here is the whole request
KEPT = HOME / "kept-for-update"                  # a copy of the databases, until the new version has shown itself

BOX_UNIT = "ph-box.service"
SCREEN_UNIT = "ph-screen.service"
MACHINE_UNIT = "ph-machine.service"
ROOT_UNIT = "ph-root.service"
APP_UNIT = "ph-app.service"
UPDATE_UNIT = "ph-update.service"
UPDATE_SOCKET_UNIT = "ph-update.socket"
RECOVER_UNIT = "ph-update-recover.service"

SCREEN_SIZE = (1280, 800)


@dataclass(frozen=True)
class Computer:
    """One computer for an AI. The second one is for the other AI of a pair (linux/computers.py). It shares nothing with
    the first: a folder, a screen, a disk device, a box with accounts of its own, and its own services."""

    number: int
    machine: Path
    cookie: Path
    door: Path
    box: Path
    screen: Path
    x_socket: Path
    device: Path
    first_id: int
    box_unit: str
    screen_unit: str
    machine_unit: str

    @property
    def root(self) -> Path:
        return self.box / "root"

    @property
    def nbd_socket(self) -> Path:
        return self.machine / "run" / "nbd.sock"


FIRST = Computer(1, MACHINE, COOKIE, DOOR, BOX, SCREEN, X_SOCKET, NBD_DEVICE, FIRST_ID, BOX_UNIT, SCREEN_UNIT, MACHINE_UNIT)
SECOND = Computer(
    2, HOME / "machine-2", RUN / "screen-cookie-2", RUN / "door-2", Path("/run/persistence-harness-box-2"),
    Path("/run/persistence-harness-screen-2"), Path("/tmp/.X11-unix/X1"), Path("/dev/nbd2"), FIRST_ID + IDS,
    "ph-box-2.service", "ph-screen-2.service", "ph-machine-2.service",
)  # fmt: skip
COMPUTERS = (FIRST, SECOND)


def computer_of(machine: Path) -> Computer:
    """The one whose folder this is."""
    return SECOND if Path(machine) == SECOND.machine else FIRST
