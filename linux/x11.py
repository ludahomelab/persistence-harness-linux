"""The screen of the AI's computer, seen and worked from outside its box.

In the Windows version QEMU gives pictures of a virtual screen and presses its virtual keys. Here
the screen is the VM's own (Xorg), and this small X client does the same two things: it reads the
picture (GetImage, with the pointer drawn in from XFIXES) and it sends keys, buttons and movement
(XTEST). Nothing of it runs inside the AI's box.

Only the standard library. The server's other clients belong to the AI, so nothing the server says
is believed without a limit: every read has a deadline and a largest size, and a server that is held
by another client (GrabServer) does not hold this one (XTestGrabControl) or is given up on."""

from __future__ import annotations

import os
import socket
import struct
import time
import zlib

LARGEST_REPLY = 64 * 2**20
CURSOR_MOST = 256
PNG_LEVEL = 3

# QEMU's key names (qcode), as harness/world/desktop.py sends them, to Linux' own key numbers
# (linux/input-event-codes.h). X's number is that one plus 8 on every Linux keyboard map.
_ROWS = {
    1: "esc 1 2 3 4 5 6 7 8 9 0 minus equal backspace tab q w e r t y u i o p "
    "bracket_left bracket_right ret ctrl a s d f g h j k l semicolon apostrophe grave_accent "
    "shift backslash z x c v b n m comma dot slash shift_r kp_multiply alt spc caps_lock "
    "f1 f2 f3 f4 f5 f6 f7 f8 f9 f10",
}
KEYS = {name: number for first, row in _ROWS.items() for number, name in enumerate(row.split(), first)}
KEYS |= {
    "f11": 87, "f12": 88, "print": 99, "home": 102, "up": 103, "pgup": 104, "left": 105,
    "right": 106, "end": 107, "down": 108, "pgdn": 109, "insert": 110, "delete": 111,
    "meta_l": 125, "menu": 127, "compose": 127, "ctrl_r": 97, "alt_r": 100,
}  # fmt: skip
BUTTONS = {"left": 1, "middle": 2, "right": 3, "wheel-up": 4, "wheel-down": 5}

_KEY_DOWN, _KEY_UP, _BUTTON_DOWN, _BUTTON_UP, _MOTION = 2, 3, 4, 5, 6


class ScreenError(OSError):
    """The screen gave no picture, or took no input."""


def _pad(data: bytes) -> bytes:
    return data + bytes(-len(data) % 4)


class Display:
    """One connection. Not for more than one thread at a time."""

    def __init__(self, path: str, cookie: bytes, timeout: float = 5.0):
        self.timeout = timeout
        self._sequence = 0
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self._deadline = time.monotonic() + timeout
            self._sock.settimeout(timeout)
            self._sock.connect(path)
            self._begin(cookie)
            self._xtest = self._extension(b"XTEST")
            self._xfixes = self._extension(b"XFIXES")
            if not self._xtest:
                raise ScreenError("the screen has no XTEST")
            # Impervious to a client of the AI's that holds the server (XTestGrabControl).
            self._send(struct.pack("<BBHB3x", self._xtest, 3, 2, 1))
            if self._xfixes:
                self._ask(struct.pack("<BBHII", self._xfixes, 0, 3, 5, 0))
        except BaseException:
            self._sock.close()
            raise

    def close(self) -> None:
        self._sock.close()

    # ---- the wire ----------------------------------------------------------------------------

    def _read(self, size: int) -> bytes:
        if size > LARGEST_REPLY:
            raise ScreenError("the screen's answer is too large")
        parts, left = [], size
        while left:
            rest = self._deadline - time.monotonic()
            if rest <= 0:
                raise ScreenError("the screen did not answer in time")
            self._sock.settimeout(rest)
            try:
                part = self._sock.recv(min(left, 2**20))
            except TimeoutError:
                raise ScreenError("the screen did not answer in time") from None
            if not part:
                raise ScreenError("the screen closed the connection")
            parts.append(part)
            left -= len(part)
        return b"".join(parts)

    def _begin(self, cookie: bytes) -> None:
        name = b"MIT-MAGIC-COOKIE-1"
        head = struct.pack("<BxHHHH2x", 0x6C, 11, 0, len(name), len(cookie))
        self._sock.sendall(head + _pad(name) + _pad(cookie))
        good, reason, _major, _minor, words = struct.unpack("<BBHHH", self._read(8))
        rest = self._read(words * 4)
        if good != 1:
            raise ScreenError("the screen refused the connection: " + rest[:reason].decode("latin-1"))
        vendor, _request, screens, formats = struct.unpack_from("<HHBB", rest, 16)
        at = 32 + vendor + (-vendor % 4) + 8 * formats
        if not screens:
            raise ScreenError("there is no screen")
        self.root, = struct.unpack_from("<I", rest, at)
        self.width, self.height = struct.unpack_from("<HH", rest, at + 20)
        self.depth = rest[at + 38]

    def _send(self, request: bytes) -> None:
        self._sequence = (self._sequence + 1) & 0xFFFF
        self._sock.sendall(request)

    def _ask(self, request: bytes) -> bytes:
        """A request and its answer: 32 bytes and what follows. Events in between are passed over."""
        self._deadline = time.monotonic() + self.timeout
        self._send(request)
        while True:
            head = self._read(32)
            kind, = struct.unpack_from("<B", head)
            number, words = struct.unpack_from("<HI", head, 2)
            if kind == 0:
                raise ScreenError(f"the screen refused a request (error {head[1]})")
            if kind == 1:
                more = self._read(words * 4)
                if number == self._sequence:
                    return head + more

    def _extension(self, name: bytes) -> int:
        size = 2 + (len(name) + 3) // 4
        answer = self._ask(struct.pack("<BxHH2x", 98, size, len(name)) + _pad(name))
        return answer[9] if answer[8] else 0

    def _settled(self) -> None:
        """Everything sent before has been done: GetInputFocus answers after it."""
        self._ask(struct.pack("<BxH", 43, 1))

    # ---- the picture ---------------------------------------------------------------------------

    def picture(self) -> bytes:
        """The whole screen as a PNG picture, with the pointer where it is."""
        geometry = self._ask(struct.pack("<BxHI", 14, 2, self.root))
        width, height = struct.unpack_from("<HH", geometry, 16)
        if not 0 < width <= 8192 or not 0 < height <= 8192 or self.depth not in (24, 32):
            raise ScreenError("the screen has a size or depth that cannot be read")
        self.width, self.height = width, height
        answer = self._ask(
            struct.pack("<BBHIhhHHI", 73, 2, 5, self.root, 0, 0, width, height, 0xFFFFFFFF)
        )
        pixels = bytearray(answer[32:32 + width * height * 4])
        if len(pixels) != width * height * 4:
            raise ScreenError("the picture of the screen is not whole")
        if self._xfixes:
            self._draw_pointer(pixels, width, height)
        return png(pixels, width, height)

    def _draw_pointer(self, pixels: bytearray, width: int, height: int) -> None:
        answer = self._ask(struct.pack("<BBH", self._xfixes, 4, 1))
        x, y, wide, high, hot_x, hot_y = struct.unpack_from("<hhHHHH", answer, 8)
        if not 0 < wide <= CURSOR_MOST or not 0 < high <= CURSOR_MOST:
            return
        if len(answer) < 32 + wide * high * 4:
            return
        left, top = x - hot_x, y - hot_y
        for row in range(max(0, -top), min(high, height - top)):
            for column in range(max(0, -left), min(wide, width - left)):
                at = 32 + 4 * (row * wide + column)
                alpha = answer[at + 3]
                if alpha:
                    to = 4 * ((top + row) * width + left + column)
                    for part in range(3):
                        under = pixels[to + part] * (255 - alpha) // 255
                        pixels[to + part] = min(255, answer[at + part] + under)

    # ---- the hands -------------------------------------------------------------------------------

    def _fake(self, kind: int, detail: int, x: int = 0, y: int = 0) -> None:
        self._send(
            struct.pack("<BBHBB2xII8xhh8x", self._xtest, 2, 9, kind, detail, 0,
                        self.root if kind == _MOTION else 0, x, y)
        )

    def move(self, x: int, y: int) -> None:
        self._fake(_MOTION, 0, x, y)

    def button(self, name: str, down: bool) -> None:
        self._fake(_BUTTON_DOWN if down else _BUTTON_UP, BUTTONS[name])

    def key(self, name: str, down: bool) -> None:
        self._fake(_KEY_DOWN if down else _KEY_UP, KEYS[name] + 8)

    def done(self) -> None:
        self._settled()


def png(pixels: bytearray, width: int, height: int) -> bytes:
    """BGRX, as the server gives it, to a PNG picture."""
    line = width * 3
    rgb = bytearray(line * height)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
    raw = b"".join(b"\0" + rgb[at:at + line] for at in range(0, len(rgb), line))

    def chunk(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    head = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    body = zlib.compress(raw, PNG_LEVEL)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", body) + chunk(b"IEND", b"")


def xauthority(cookie: bytes, number: str = "0") -> bytes:
    """An Xauthority file that fits every host name (FamilyWild)."""
    def text(part: bytes) -> bytes:
        return struct.pack(">H", len(part)) + part

    return struct.pack(">H", 0xFFFF) + b"".join(
        map(text, (b"", number.encode(), b"MIT-MAGIC-COOKIE-1", cookie))
    )


def new_cookie() -> bytes:
    return os.urandom(16)
