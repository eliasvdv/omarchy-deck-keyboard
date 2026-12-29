"""Type through zwp_virtual_keyboard_v1 on a dedicated Wayland connection.

From Omarchy Steam Controller (MIT), reduced to the keyboard. Closing the socket
removes the virtual device. No /dev/uinput. US key names describe the virtual
keyboard only; the physical keyboard layout is never changed.
"""

import array
import os
import socket
import struct
import subprocess
import time
from functools import lru_cache
from pathlib import Path

MODIFIERS = {"shift": 1, "ctrl": 4, "alt": 8, "super": 64}
KEY_CODES = {
    "esc": 1,
    "minus": 12,
    "equal": 13,
    "backspace": 14,
    "tab": 15,
    "[": 26,
    "]": 27,
    "enter": 28,
    "semicolon": 39,
    "apostrophe": 40,
    "grave": 41,
    "backslash": 43,
    "comma": 51,
    "period": 52,
    "slash": 53,
    "space": 57,
    "f11": 87,
    "f12": 88,
    "home": 102,
    "up": 103,
    "pageup": 104,
    "left": 105,
    "right": 106,
    "end": 107,
    "down": 108,
    "pagedown": 109,
    "insert": 110,
    "delete": 111,
    "mute": 113,
    "volumedown": 114,
    "volumeup": 115,
    "nextsong": 163,
    "playpause": 164,
    "previoussong": 165,
    **{f"f{i}": 58 + i for i in range(1, 11)},
}
for start, row in [(2, "1234567890"), (16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm")]:
    KEY_CODES.update({key: start + i for i, key in enumerate(row)})


def chord(value):
    *mods, key = value.lower().split("+")
    if not set(mods) <= MODIFIERS.keys() or len(mods) != len(set(mods)) or key not in KEY_CODES:
        raise ValueError("Expected modifiers and one supported key")
    return sum(MODIFIERS[m] for m in mods), KEY_CODES[key]


def stamp():
    return (time.monotonic_ns() // 1_000_000) & 0xFFFFFFFF


def words(*values):
    return struct.pack(f"={len(values)}I", *(v & 0xFFFFFFFF for v in values))


def message(obj, opcode, *args):
    return words(obj, (8 + len(args) * 4) << 16 | opcode, *args)


@lru_cache(maxsize=1)
def keymap():
    try:
        result = subprocess.run(
            ["xkbcli", "compile-keymap", "--layout", "us"], check=True, capture_output=True, timeout=2
        )
    except subprocess.SubprocessError as error:
        raise OSError("Could not compile a virtual keyboard layout") from error
    return result.stdout + b"\0"


SEAT = "wl_seat"
KEYBOARD = "zwp_virtual_keyboard_manager_v1"


class Wayland:
    """Bounded writes. On any timeout the caller closes the whole connection."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.buffer = bytearray()
        self.globals = {}
        self.active = False
        try:
            self.sock.settimeout(0.12)
            name = os.environ.get("WAYLAND_DISPLAY")
            if not name:
                raise OSError("Missing WAYLAND_DISPLAY")
            self.sock.connect(str(Path(os.environ.get("XDG_RUNTIME_DIR", "/run")) / name))
            self.sock.sendall(message(1, 1, 2))  # wl_display.get_registry
            self.sync(3)
            self.create()
        except BaseException:
            self.sock.close()
            raise

    def sync(self, callback, timeout=0.5):
        self.last_id = callback
        self.sock.sendall(message(1, 0, callback))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if callback in self.receive():
                    return
            except TimeoutError:
                continue
        raise TimeoutError("Compositor did not acknowledge the input connection")

    def receive(self):
        data = self.sock.recv(65536)
        if not data:
            raise OSError("Display closed")
        self.buffer.extend(data)
        replies = []
        while len(self.buffer) >= 8:
            obj, op, size = struct.unpack_from("=IHH", self.buffer)
            if size < 8 or size % 4:
                raise OSError("Malformed Wayland message")
            if size > len(self.buffer):
                break
            body = self.buffer[8:size]
            del self.buffer[:size]
            if obj == 1 and op == 0:
                raise OSError("Compositor refused virtual input")
            if obj == 2 and op == 0:
                number, length = struct.unpack_from("=II", body)
                interface = body[8 : 8 + length - 1].decode("ascii")
                self.globals.setdefault(interface, number)
            if (
                obj == 2
                and op == 1
                and struct.unpack_from("=I", body)[0]
                in (self.globals.get(i) for i in (SEAT, KEYBOARD))
            ):
                raise OSError("Seat or virtual input manager disappeared")
            replies.append(obj)
        return replies

    def create(self):
        # Registry binds always use v1. The IDs are connection-local, never reused.
        for ident, interface in enumerate((SEAT, KEYBOARD), 4):
            if interface not in self.globals:
                raise OSError(f"Missing {interface}")
            name = interface.encode() + b"\0"
            body = (
                words(self.globals[interface], len(name)) + name + bytes(-len(name) % 4) + words(1, ident)
            )
            self.sock.sendall(words(2, (8 + len(body)) << 16) + body)
        self.sock.sendall(message(5, 0, 4, 6))
        layout = keymap()
        fd = os.memfd_create("deck-keyboard-keymap")
        try:
            os.write(fd, layout)
            os.lseek(fd, 0, os.SEEK_SET)
            payload = message(6, 0, 1, len(layout))
            rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))]
            sent = self.sock.sendmsg([payload], rights)
            if sent != len(payload):
                raise OSError("Incomplete Wayland keymap")
        finally:
            os.close(fd)
        self.sync(7)
        self.active = True

    def key(self, value):
        mods, code = chord(value)
        now = stamp()
        packet = message(6, 1, now, code, 1) + message(6, 1, now, code, 0)
        if mods:
            packet = message(6, 2, mods, 0, 0, 0) + packet + message(6, 2, 0, 0, 0, 0)
        self.sock.sendall(packet)

    def close(self):
        try:
            if self.active:
                self.active = False
                # Let the compositor consume the last key before the device goes.
                self.sock.settimeout(0.050)
                self.sync(self.last_id + 1, timeout=0.050)
                self.sock.sendall(message(6, 2, 0, 0, 0, 0) + message(6, 3))
        except OSError:
            pass
        finally:
            self.sock.close()
