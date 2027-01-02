"""What ph-machine.service runs: the machine's supervisor (vm/supervise.py) with the arguments that
linux/start.py wrote just before, in the harness's own folder. It is that same account, so nothing is
gained by changing them. The file is used once."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402



def main(argv: list[str]) -> int:
    """`argv`: the computer's number, 1 when nothing is said."""
    machine = {str(one.number): one for one in paths.COMPUTERS}[argv[0] if argv else "1"].machine
    file = machine / "run" / "launch.json"
    words = json.loads(file.read_text("utf-8"))
    file.unlink()
    if not isinstance(words, list) or not all(isinstance(word, str) for word in words):
        raise ValueError("the arguments of the start could not be read")
    python = str(machine / "egress-python" / "python3")
    script = str(paths.CODE / "vm" / "supervise.py")
    os.execv(python, [python, "-I", script, str(machine), *words])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
