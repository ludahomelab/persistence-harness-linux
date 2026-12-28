"""Makes a copy of the Windows version ready to be used by other_side.py on a Windows PC of the tests, as its setup leaves it
for somebody without a computer for the AI: where things are, the small search model, and no run yet.

    <its own .venv>\\Scripts\\python.exe windows_side.py <its folder> <data folder>"""

import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE, DATA = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path[:0] = [str(TREE)]
linux = types.ModuleType("linux")  # (only its two small programs for this; everything else is the Windows version's)
linux.__path__ = [str(HERE.parents[1] / "linux")]
sys.modules["linux"] = linux


def main() -> None:
    from vm.private import private_folder

    private_folder(DATA)
    (DATA / "place.txt").write_text(f"machine=\nssh port=\nengine=\nmodel=\nembedding={DATA}\\search\n", "utf-8", newline="\n")
    (TREE / "place-pointer.txt").write_text(f"{DATA}\\place.txt\n", "ascii", newline="\n")
    from linux import first, search_model

    print("the runs:", first.make(DATA))
    search_model.FOLDER = DATA / "search"
    if search_model.main():
        raise SystemExit("the search model could not be loaded")
    print("ready")


if __name__ == "__main__":
    main()
