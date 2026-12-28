"""This account's processes, in the form that harness/power.py reads on Windows.

Windows answers with ProcessId, Name, ExecutablePath and CommandLine. Linux has the same facts in
/proc. Every process of the harness runs as the harness's own account, so those of others are left
out: they are none of its own, and their program file cannot be read."""

import os
import subprocess
from pathlib import Path

PROC = Path("/proc")


def _of(pid: int) -> dict | None:
    folder = PROC / str(pid)
    try:
        if folder.stat().st_uid != os.getuid():
            return None
        words = (folder / "cmdline").read_bytes().split(b"\0")[:-1]
        if not words:
            return None
        image = os.readlink(folder / "exe").removesuffix(" (deleted)")
    except (OSError, ValueError):
        return None
    return {
        "ProcessId": pid,
        "Name": os.path.basename(image),
        "ExecutablePath": image,
        "CommandLine": subprocess.list2cmdline([os.fsdecode(word) for word in words]),
    }


def rows(names=(), pid: int | None = None) -> list[dict]:
    """Those whose program file has one of these names, or the one with this number. A name that
    Windows' programs have (python.exe, ssh.exe) stands for the same program here."""
    if pid is not None:
        found = _of(pid)
        return [found] if found else []
    wanted = {name.removesuffix(".exe").removesuffix("w") for name in names}
    found = (_of(int(entry.name)) for entry in PROC.iterdir() if entry.name.isdigit())
    return [
        row for row in found
        if row and (row["Name"] in wanted or ("python" in wanted and row["Name"].startswith("python")))
    ]


def named(program: str, parents: bool = False) -> list:
    """The numbers of the processes with this program file's name; with `parents`, their parents' too."""
    out = []
    for row in rows([program]):
        if not parents:
            out.append(row["ProcessId"])
            continue
        try:
            said = (PROC / str(row["ProcessId"]) / "stat").read_text()
            out.append((row["ProcessId"], int(said.rsplit(")", 1)[1].split()[1])))
        except (OSError, ValueError, IndexError):
            continue
    return out
