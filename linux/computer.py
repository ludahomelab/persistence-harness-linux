"""Processors, memory and disk of this VM, for app/hardware.py. It only looks."""

import os
import re
import shutil
from pathlib import Path

GB = 2**30
# What stays for the harness (measured at up to 1.9 GB with its search memory), the page, the screen
# and Debian itself beside the AI's box.
KEPT_MB = 3584
FIXED = 3
LEAST_MB = 2048


def _words(path: str, name: str) -> str | None:
    try:
        found = re.search(rf"^{name}\s*:\s*(.+)$", Path(path).read_text("utf-8", "replace"), re.M)
    except OSError:
        return None
    return found[1].strip() if found else None


def _bytes(name: str) -> int | None:
    said = _words("/proc/meminfo", name)
    return int(said.split()[0]) * 1024 if said else None


def processor() -> dict:
    cores = _words("/proc/cpuinfo", "cpu cores")
    count = len(os.sched_getaffinity(0))
    return {
        "name": _words("/proc/cpuinfo", "model name"),
        "cores": min(count, int(cores)) if cores else count,
        "threads": count,
    }


def memory() -> dict:
    def gb(n):
        return None if n is None else round(n / GB, 1)

    total = gb(_bytes("MemTotal"))
    return {"installed_gb": total, "usable_gb": total, "free_gb": gb(_bytes("MemAvailable"))}


def drives() -> list[dict]:
    from . import paths

    use = shutil.disk_usage(paths.HOME if paths.HOME.exists() else "/")
    return [{"drive": "/", "fixed": True, "filesystem": "ext4",
             "total_gb": round(use.total / GB, 1), "free_gb": round(use.free / GB, 1)}]  # fmt: skip


def volume(_root: str) -> tuple[int, str]:
    return FIXED, "ext4"


def machine_size() -> dict:
    """What is proposed for the AI's box: all but what the VM needs itself, within limits. It can be
    changed for each run, on its page."""
    cpus = max(1, min(6, len(os.sched_getaffinity(0)) - 1))
    total = (_bytes("MemTotal") or 0) // 2**20
    return {"cpus": cpus, "memory_mb": max(LEAST_MB, min(8192, (total - KEPT_MB) // 512 * 512))}


def for_two(memory_mb: int) -> int:
    """How much memory each of the two computers of a pair is given when nobody chose it: what one would get, or half of
    what there is. The processors are shared, so they stay."""
    total = (_bytes("MemTotal") or 0) // 2**20
    return min(memory_mb, max(LEAST_MB, (total - KEPT_MB) // 1024 * 512))
