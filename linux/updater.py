#!/usr/bin/python3 -I
"""Puts a new version of the harness in, when the owner pressed "Update now" on the page. As root.

    updater.py serve            by ph-update.service, which ph-update.socket starts when somebody connects
    updater.py recover [--boot] what a broken-off update left is put right

The page's program may not change the program: that is root's. So it connects to a socket that only its account can
open, and that is all it can do. Nothing that comes over that line is ever looked at: no version, no address, no name,
no option. What is loaded, and from where, is written in linux/releases.py. The line itself is the wish: when it is
closed before the versions change places, nothing is changed.

    1  the newest release is looked for, loaded by a program without rights, and compared with what it says of itself
    2  its own installer makes everything ready while the run works on (linux/install.py --update)
    3  the page's program is told so, stops the run gently, and this waits. It never stops a run itself
    4  the versions change places, or stay as they were (linux/transaction.py)

rootd.py has nothing to do with this and takes no new word for it. Standard library only."""

import contextlib
import hashlib
import os
import pwd
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths, releases, transaction  # noqa: E402
from linux.neighbours import peer_of  # noqa: E402

NOBODY = "nobody"
LOAD_SECONDS = 3600
MOST_FILES, MOST_BYTES = 20000, 600 * 2**20
OFF = "It was called off before anything was changed."


class Stopped(Exception):
    """Nothing was changed. The words are for the owner."""


def say(words: str) -> None:
    print(words, flush=True)


def wanted(line: socket.socket) -> bool:
    """Whether the other end still holds the line. What it says is thrown away."""
    with contextlib.suppress(BlockingIOError):
        while line.recv(4096):
            pass
        return False
    return True


def load(release: releases.Release, to: Path, line: socket.socket) -> None:
    """The program, by curl as an account that owns nothing. Root only keeps what it hands over."""
    account = pwd.getpwnam(NOBODY).pw_uid
    program, summed, got, told = releases.curl(release.address, release.size, LOAD_SECONDS, account=account), hashlib.sha256(), 0, -1
    with to.open("wb") as file, program:
        while piece := program.stdout.read1(2**20):
            got += len(piece)
            if got > release.size or not wanted(line):
                program.kill()
                raise Stopped(OFF if got <= release.size else "What was loaded is larger than the release says.")
            summed.update(piece)
            file.write(piece)
            if (percent := got * 100 // release.size) != told:
                told = percent
                transaction.tell("loading", release.version, bytes=release.size, percent=percent)
        said = program.stderr.read().decode("utf-8", "replace")
    releases.after(program.returncode, said)
    if got != release.size or summed.hexdigest() != release.sha256:
        raise Stopped("What was loaded is damaged, or it is not the release. It was deleted.")


def unpack(archive: Path, to: Path, release: releases.Release) -> None:
    to.mkdir(mode=0o700)
    files = whole = 0
    with tarfile.open(archive, "r:gz") as tar:
        for one in tar:
            files, whole = files + 1, whole + one.size
            if files > MOST_FILES or whole > MOST_BYTES or not (one.isfile() or one.isdir()):
                raise Stopped("The release is not put together as a release is.")
            tar.extract(one, to, numeric_owner=True, filter="data")
    here = releases.here(to)
    if (here.version, here.commit, here.built) != (release.version, release.commit, release.built):
        raise Stopped("The release holds another version than it says.")


def install(source: Path, line: socket.socket) -> None:
    """The new version's own installer. Its last words are the owner's, all of them are in the log."""
    line.setblocking(True)
    argv = ["/usr/bin/python3", "-I", "-B", str(source / "linux" / "install.py"), "--update", "--wish", str(line.fileno())]
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}
    last = ""
    with subprocess.Popen(argv, cwd="/", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", pass_fds=[line.fileno()]) as program:  # fmt: skip
        for words in program.stdout:
            say(words.rstrip())
            if words.startswith("Not finished: "):
                last = words.partition(": ")[2].strip()
            elif last and words.strip():
                last += " " + words.strip()
    if program.returncode:
        raise Stopped(f"{(last or 'The installer of the new version ended early')[:700].rstrip('.')}.")


def update(line: socket.socket) -> None:
    """One update, from the wish to its end."""
    version = releases.here().version or "?"
    transaction.write(transaction.BUSY, {"page": True, "version": version})
    transaction.tell("loading", version, bytes=0, percent=0)
    try:
        release = releases.newest(pwd.getpwnam(NOBODY).pw_uid)
        if not releases.is_newer(release, releases.here()):
            raise Stopped("There is no newer version than the one that is installed.")
        version = release.version
        transaction.write(transaction.BUSY, {"page": True, "version": version})
        transaction.tell("loading", version, bytes=release.size, percent=0)
        say(f"Version {version} is loaded, commit {release.commit}.")
        if shutil.disk_usage(paths.UPDATE).free < release.size * 10 + 2 * 10**8:
            raise Stopped("There is not enough free space on the VM's disk.")
        shutil.rmtree(transaction.WORK, ignore_errors=True)
        transaction.WORK.mkdir(mode=0o700)
        load(release, transaction.WORK / releases.PROGRAM, line)
        unpack(transaction.WORK / releases.PROGRAM, transaction.WORK / "source", release)
        install(transaction.WORK / "source", line)
        say(f"Version {version} is installed.")
    except Exception as error:
        known = isinstance(error, (Stopped, releases.Problem, transaction.TransactionError))
        words = str(error) if known else f"Something went wrong ({type(error).__name__}: {str(error)[:200]})."
        say(f"Version {version} was not installed: {words}")
        if not paths.UPDATE_JOURNAL.exists():  # (else ExecStopPost= comes, undoes it and says so)
            transaction.outcome(False, version, f"{words} The version you had is in use, and nothing was lost.")


def serve(number: int = 3) -> int:
    """The socket comes from systemd as file 3. One line, one update."""
    with socket.socket(fileno=number) as door:
        door.settimeout(10)
        try:
            line, _ = door.accept()
        except OSError:
            return 0
    with line:
        if peer_of(line) not in (0, pwd.getpwnam(paths.HARNESS).pw_uid):
            say("Somebody else asked for an update. Nothing is done.")
            return 0
        line.setblocking(False)
        time.sleep(0.5)  # (one that was left waiting from before is closed by now)
        if not wanted(line):
            return 0
        with transaction.alone():
            transaction.recover(say)
            try:
                update(line)
            finally:
                transaction.tell("")
                transaction.clean()
    return 0


def main(argv: list[str]) -> int:
    os.umask(0o022)
    try:
        match argv:
            case ["serve"]:
                return serve()
            case ["recover", *more] if more in ([], ["--boot"]):
                with transaction.alone():
                    transaction.recover(say, boot=bool(more))
                return 0
    except transaction.TransactionError as error:
        say(str(error))
        return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
