"""One question to the program that runs as root (rootd.py), from the harness's own account."""

import json
import socket

from . import paths


class RootError(OSError):
    """It did not do it, or did not answer. The words say why."""


def connect(seconds: float) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(seconds)
    try:
        s.connect(str(paths.ROOT_SOCKET))
    except OSError as error:
        s.close()
        raise RootError(f"the service {paths.ROOT_UNIT} did not answer ({error.strerror})") from None
    return s


def said(lines) -> dict:
    try:
        answer = json.loads(lines.readline(65536) or b"{}")
    except (OSError, ValueError) as error:
        raise RootError(f"the service {paths.ROOT_UNIT} did not answer ({type(error).__name__})") from None
    if answer.get("ok") is not True:
        raise RootError(str(answer.get("why", f"the service {paths.ROOT_UNIT} ended")))
    return answer


def ask(do: str, seconds: float = 30, **more) -> dict:
    with connect(seconds) as s, s.makefile("rwb") as lines:
        lines.write(json.dumps({"do": do, **more}).encode() + b"\n")
        lines.flush()
        return said(lines)
