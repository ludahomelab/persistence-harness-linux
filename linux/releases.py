"""Which version this is, and which is the newest: for the page's program and for the updater (root).

A version of the Linux harness is a number of its own: 1.2.1-3 is the third one made from Windows version 1.2.1
(linux/release.json). It is a release at GitHub, and only .github/workflows/release.yml makes one, after every test
passed on exactly that commit. A release has two files: update.json, which names the commit, its time and the SHA-256
of the other one, and the program itself.

How far this can be trusted:
  - asked is one address, written here, over https. Nothing about this VM goes there. No other address, name or path
    is ever taken from an answer: what is to be loaded has a fixed name in the same place;
  - an older version is never taken for a new one. The time of the commit decides, which is inside the program too;
  - whoever can make releases in that repository (its owner's account at GitHub, or GitHub) can make an update. A key
    of the owner's, kept off GitHub, would close that. There is none yet (docs/DECISIONS.md).

Standard library and curl only."""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import paths

REPOSITORY = "https://github.com/ludahomelab/persistence-harness-linux"
NEWEST = f"{REPOSITORY}/releases/latest/download/update.json"
PROGRAM = "persistence-harness-linux.tar.gz"
MOST_TEXT, MOST_PROGRAM, MOST_WORDS = 65536, 200 * 2**20, 2000
VERSION = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}-[0-9]{1,4}")
BUILD = re.compile(r"^commit ([0-9a-f]{40})\s*\ntime ([0-9]{9,11})\b", re.M)
NO_WAY = (5, 6, 7, 16, 18, 28, 35, 52, 55, 56, 92)  # (curl's numbers for: no name, no connection, too slow, broken off)


class Problem(Exception):
    """Nothing was loaded. The words are for the owner. `offline`: it may work another time."""

    def __init__(self, words: str, offline: bool = False):
        super().__init__(words)
        self.offline = offline


@dataclass(frozen=True)
class Release:
    version: str
    commit: str
    built: int
    size: int
    sha256: str
    notes: str

    @property
    def address(self) -> str:
        return f"{REPOSITORY}/releases/download/linux-{self.version}/{PROGRAM}"


def order(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.split(r"[.-]", version))


def read(text: bytes) -> Release:
    """What update.json says, if it is one in every detail."""
    try:
        said = json.loads(text)
        found = Release(said["version"], said["commit"], said["built"], said["size"], said["sha256"], said["notes"])
        good = (
            said["form"] == 1
            and VERSION.fullmatch(found.version)
            and re.fullmatch("[0-9a-f]{40}", found.commit)
            and re.fullmatch("[0-9a-f]{64}", found.sha256)
            and type(found.built) is int and found.built > 0
            and type(found.size) is int and 0 < found.size <= MOST_PROGRAM
            and type(found.notes) is str and len(found.notes) <= MOST_WORDS
        )  # fmt: skip
    except (ValueError, KeyError, TypeError, RecursionError):
        good = False
    if not good:
        raise Problem("What the project's page said about the newest version was not understood.")
    return found


@dataclass(frozen=True)
class Here:
    """A folder with the program. "" and 0 where it does not say it: every version before 1.2.1-1."""

    version: str = ""
    commit: str = ""
    built: int = 0
    notes: str = ""


def here(code: Path | None = None) -> Here:
    """Of the installed program, or of the one in this folder."""
    code, version, notes = code or paths.CODE, "", ""
    try:
        said = json.loads((code / "linux" / "release.json").read_text("utf-8"))
        if VERSION.fullmatch(said["version"]):
            version, notes = said["version"], str(said["notes"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        build = BUILD.search((code / "BUILD.txt").read_text("utf-8"))
    except (OSError, ValueError):
        build = None
    return Here(version, build[1] if build else "", int(build[2]) if build else 0, notes)


def is_newer(there: Release, now: Here) -> bool:
    """By both: the number that the owner sees, and the time of the commit. So a program that was installed by hand
    from a later commit than the newest release is never put back."""
    return there.built > now.built and (not now.version or order(there.version) > order(now.version))


def shown(windows: str, code: Path | None = None) -> str:
    """The line on the page."""
    now = here(code)
    words = f"{now.version} for Linux" if now.version else "not known"
    return f"{words}{f', build {now.commit[:7]}' if now.commit else ''} (made from Windows version {windows})"


def curl(address: str, most: int, seconds: int, *, out=subprocess.PIPE, account: int | None = None) -> subprocess.Popen:
    """One https address, read by a program without rights of its own when root asks (`account`)."""
    argv = [
        "/usr/bin/curl", "--disable", "--fail", "--silent", "--show-error", "--location", "--proto", "=https",
        "--proto-redir", "=https", "--tlsv1.2", "--max-redirs", "4", "--connect-timeout", "20", "--max-time", str(seconds),
        "--speed-limit", "1000", "--speed-time", "60", "--max-filesize", str(most), "--url", address,
    ]  # fmt: skip
    more = {} if account is None else {"user": account, "group": account, "extra_groups": []}
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    try:
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.PIPE, env=env, cwd="/", **more)
    except OSError as error:
        raise Problem(f"The program that loads from the internet did not start ({error.strerror}).") from None


def after(code: int, said: str) -> None:
    """What curl's end means."""
    if code == 0:
        return
    last = re.sub(r"\s+", " ", said).strip()[-200:]
    if code in NO_WAY:
        raise Problem(f"The project's page at GitHub could not be reached, or the connection broke off ({last}).", True)
    if code == 22 and re.search(r"error: 5\d\d", said):
        raise Problem("GitHub has a problem at the moment.", True)
    raise Problem(f"The project's page at GitHub gave no version ({last}).", code == 22)


def newest(account: int | None = None) -> Release:
    program = curl(NEWEST, MOST_TEXT, 60, account=account)
    text, said = program.communicate()
    after(program.returncode, said.decode("utf-8", "replace"))
    return read(text[: MOST_TEXT + 1])


def main() -> int:
    """`python3 -m linux.releases make <folder>`: what a release consists of, from the commit that is checked out."""
    import hashlib
    import sys

    _, _, folder = sys.argv
    root, out = Path(__file__).resolve().parents[1], Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    program = out / PROGRAM
    git = ["git", "-C", str(root)]
    subprocess.run([*git, "archive", "--format=tar.gz", f"--output={program}", "HEAD"], check=True)
    commit, built = subprocess.run([*git, "log", "-1", "--format=%H %ct"], capture_output=True, text=True, check=True).stdout.split()
    now = here(root)
    said = {"form": 1, "version": now.version, "commit": commit, "built": int(built), "size": os.stat(program).st_size,
            "sha256": hashlib.sha256(program.read_bytes()).hexdigest(), "notes": now.notes}  # fmt: skip
    text = json.dumps(said, indent=1).encode()
    read(text)
    (out / "update.json").write_bytes(text)
    print(now.version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
