"""What vm/winproc.py and the few Windows calls of egress_proxy.py do, on Linux.

The same names with the same meaning, so that vm/supervise.py and vm/egress_proxy.py stay one text
for both. A "handle" here is a process's number; that it still names the same process is known by
its moment of creation, or because it is this program's own child. Only the standard library."""

from __future__ import annotations

import ctypes
import fcntl
import os
import select
import signal
import socket
import struct
import subprocess
from pathlib import Path

_LIBC = ctypes.CDLL(None, use_errno=True)
_PR_SET_PDEATHSIG = 1
_SIOCOUTQ = 0x5411
_CLOSED = 7


def relays(machine: Path) -> Path:
    """Where the harness keeps its connections to AIs in other harnesses (harness/peer_store.py), beside
    the machine's folder: for the web filter, which keeps the AI away from their relays."""
    return machine.parent / "data" / "storage" / "peer" / "peer.db"


class ExitUnconfirmed(OSError):
    """The child did not signal exit within the cleanup wait."""


_ours: dict[int, int | None] = {}


def created(handle: int) -> int | None:
    """A process's creation time in the kernel's ticks since the start, as harness/power.py compares it.
    One that this program started is known by it after its end, too, as by a handle on Windows."""
    if int(handle) in _ours:
        return _ours[int(handle)]
    try:
        said = Path(f"/proc/{int(handle)}/stat").read_text()
        return int(said.rsplit(")", 1)[1].split()[19]) or None
    except (OSError, ValueError, IndexError):
        return None


class _Kernel:
    """The two calls of Windows' kernel32 that supervise.py and egress_proxy.py make themselves."""

    @staticmethod
    def GetCurrentProcess() -> int:
        return os.getpid()

    @staticmethod
    def CloseHandle(_handle) -> bool:
        return True


k32 = _Kernel()


def kill_job() -> int:
    """On Windows a job ends its processes with their owner. Here each child asks the kernel for
    that itself (_dies_with), and the service they all are in ends them together once more."""
    return os.getpid()


def add_to_job(_job: int, pid: int) -> None:
    """A child that was started without _dies_with (asyncio's own) is in the service's group."""
    if created(pid) is None:
        raise OSError(f"process {pid} is not there")


def _dies_with() -> None:
    _LIBC.prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)


class Process:
    """A process held by a pidfd: a number that is used again can never be taken for it."""

    def __init__(self, pid: int, child: subprocess.Popen | None = None):
        self.pid = self.handle = pid
        self._child = child
        self._fd = os.pidfd_open(pid)
        self._code: int | None = None

    def _ended(self, seconds: float | None) -> bool:
        if self._fd < 0:
            return True
        return bool(select.select([self._fd], [], [], seconds)[0])

    def alive(self) -> bool:
        return not self._ended(0)

    def wait(self, seconds: float | None = None) -> int | None:
        if self._code is None and self._ended(seconds):
            self._code = self._child.wait() if self._child is not None else 0
        return self._code

    def kill(self) -> None:
        try:
            signal.pidfd_send_signal(self._fd, signal.SIGKILL)
        except (ProcessLookupError, OSError):
            pass

    def close(self) -> None:
        if self._fd >= 0:
            self.wait(0)
            os.close(self._fd)
            self._fd = -1

    def abort(self) -> None:
        self.kill()
        if self.wait(10) is None:
            raise ExitUnconfirmed(f"Exit of process {self.pid} was not confirmed")

    def created(self) -> int | None:
        return created(self.pid)


def open_process(pid: int) -> Process:
    """To wait for a process that this program did not start."""
    return Process(pid)


def spawn(argv: list[str], log_path: str | None = None, low: bool = False, job: int | None = None,
          *, guard=None) -> Process:
    """Start a program that ends with this one. `low` and `job` are Windows' ways to the same: here
    the service (linux/units/ph-machine.service) holds them all. `guard` is asked on both sides."""
    if guard is not None:
        guard()
    log = open(log_path, "ab") if log_path else subprocess.DEVNULL
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 preexec_fn=_dies_with)
    finally:
        if log_path:
            log.close()
    _ours.pop(child.pid, None)
    _ours[child.pid] = created(child.pid)
    process = Process(child.pid, child)
    try:
        if guard is not None:
            guard()
    except BaseException:
        try:
            process.abort()
        finally:
            process.close()
        raise
    return process


# ---- what egress_proxy.py asks of the network ---------------------------------------------------


def confirmed(sock: socket.socket) -> int | None:
    """How many of the bytes sent on this connection the far side has confirmed. None: it is over."""
    try:
        info = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
        waiting, = struct.unpack("i", fcntl.ioctl(sock.fileno(), _SIOCOUTQ, bytes(4)))
    except (OSError, ValueError):
        return None
    if len(info) < 216 or info[0] == _CLOSED:
        return None
    not_sent, = struct.unpack_from("<I", info, 144)
    out, again = struct.unpack_from("<QQ", info, 200)
    return out - again - (waiting - not_sent)


def interface_for(ip: str) -> int | None:
    """The card the kernel would send through to reach ip, asked of the kernel itself (netlink)."""
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, socket.NETLINK_ROUTE) as s:
            s.settimeout(2)
            s.bind((0, 0))
            route = struct.pack("=BBBBBBBBI", socket.AF_INET, 32, 0, 0, 0, 0, 0, 0, 0)
            route += struct.pack("=HH", 8, 1) + socket.inet_aton(ip)
            s.send(struct.pack("=IHHII", 16 + len(route), 26, 1, 1, 0) + route)
            answer = s.recv(8192)
        size, kind = struct.unpack_from("=IH", answer)
        if kind != 24:
            return None
        at = 16 + 12
        while at + 4 <= size:
            length, name = struct.unpack_from("=HH", answer, at)
            if length < 4:
                return None
            if name == 4:
                return struct.unpack_from("=i", answer, at + 4)[0]
            at += (length + 3) & ~3
    except (OSError, ValueError, struct.error):
        pass
    return None


def adapter_facts(index: int) -> dict | None:
    """The same words as on Windows. Physical is a card that hangs on a bus of this machine: the
    VM's own network card (virtio) does, a VPN's, a bridge or a container's pair does not."""
    try:
        name = socket.if_indextoname(index)
        folder = Path("/sys/class/net") / name
        card = (folder / "device").exists()
        kind = int((folder / "type").read_text())
        address = (folder / "address").read_text().strip()
        return {"guid": f"{name}-{address}", "alias": name[:100],
                "description": os.path.basename(os.path.realpath(folder / "device" / "driver"))[:100],
                "type": 6 if kind == 1 else 24 if kind == 772 else 131, "tunnel": 0,
                "hardware": card, "connector": card}  # fmt: skip
    except (OSError, ValueError):
        return None


def own_addresses() -> set[str]:
    """Every IPv4 address of this machine: the kernel's own list of them (/proc/net/fib_trie)."""
    found, last = set(), ""
    try:
        for line in Path("/proc/net/fib_trie").read_text().splitlines():
            words = line.split()
            if len(words) > 1 and words[0] in ("|--", "+--"):
                last = words[1].partition("/")[0]
            elif "/32" in line and "host" in line and "LOCAL" in line and last:
                found.add(last)
    except OSError:
        pass
    return found


SSH = "/usr/bin/ssh"
