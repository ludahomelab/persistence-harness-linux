"""Who is at the other end of a connection inside this VM. The kernel says so, not the caller.

/proc/net/tcp names the account that made each socket. Nothing in the AI's box can appear there:
it has a network of its own, and no way to this one."""

import os
import socket
import struct
import sys
from pathlib import Path

ESTABLISHED = "01"


def _here(port: int) -> str:
    """127.0.0.1 and this port, as the kernel's table writes them."""
    return f"{int.from_bytes(socket.inet_aton('127.0.0.1'), sys.byteorder):08X}:{port:04X}"


def account_of(port: int, to: int, table: Path = Path("/proc/net/tcp")) -> int | None:
    """The account that holds the connection from this port to that one here, or None."""
    wanted = _here(port), _here(to)
    try:
        rows = table.read_text("ascii").splitlines()[1:]
    except OSError:
        return None
    for row in rows:
        words = row.split()
        if (words[1], words[2]) == wanted and words[3] == ESTABLISHED:
            return int(words[7])
    return None


def peer_of(connection: socket.socket) -> int | None:
    """The account at the other end of a Unix socket."""
    size = struct.calcsize("3i")
    return struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size))[1]


class Neighbours:
    """Whether a connection was made by a program of this very account. Not known counts as no."""

    def __init__(self, table: Path = Path("/proc/net/tcp")):
        self._table = table

    def ours(self, port: int, to: int) -> bool:
        return account_of(port, to, self._table) == os.geteuid()


class Service:
    """Whether a connection was made by Tailscale's service. It runs as root here. Which of root's
    programs it was, an ordinary account is not told; whoever is root in this VM owns it all."""

    def __init__(self, table: Path = Path("/proc/net/tcp")):
        self._table = table

    def made(self, port: int, to: int) -> bool:
        return account_of(port, to, self._table) == 0
