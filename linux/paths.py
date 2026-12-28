"""Where everything of the Linux version is. Only constants, so that the small program that runs as
root (rootd.py), the services and the installer can never mean different places."""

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

BOX_UNIT = "ph-box.service"
SCREEN_UNIT = "ph-screen.service"
MACHINE_UNIT = "ph-machine.service"
ROOT_UNIT = "ph-root.service"
APP_UNIT = "ph-app.service"

SCREEN_SIZE = (1280, 800)
