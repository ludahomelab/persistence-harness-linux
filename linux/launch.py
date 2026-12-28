"""What ph-machine.service runs: the machine's supervisor (vm/supervise.py) with the arguments that
linux/start.py wrote just before, in the harness's own folder. It is that same account, so nothing is
gained by changing them. The file is used once."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402

FILE = paths.MACHINE / "run" / "launch.json"


def main() -> int:
    words = json.loads(FILE.read_text("utf-8"))
    FILE.unlink()
    if not isinstance(words, list) or not all(isinstance(word, str) for word in words):
        raise ValueError("the arguments of the start could not be read")
    python = str(paths.MACHINE / "egress-python" / "python3")
    script = str(paths.CODE / "vm" / "supervise.py")
    os.execv(python, [python, "-I", script, str(paths.MACHINE), *words])


if __name__ == "__main__":
    sys.exit(main())
