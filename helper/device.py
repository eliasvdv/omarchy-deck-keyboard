"""Read the Steam Controller's gamepad node. Discovery reads sysfs metadata only.

From Omarchy Steam Controller (MIT), reduced to buttons, sticks and trackpads.
"""

import fcntl
import os
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

# Device IDs in Linux hid-ids.h. Capability checks also exclude receiver keyboards.
PRODUCTS = {0x1302: "USB", 0x1303: "Bluetooth", 0x1304: "Puck", 0x1305: "Receiver"}
KEYS = {
    0x121: "left_pad_click",
    0x122: "right_pad_click",
    0x126: "quick",
    0x130: "a",
    0x131: "b",
    0x133: "x",
    0x134: "y",
    0x136: "lb",
    0x137: "rb",
    0x138: "lt",
    0x139: "rt",
    0x13A: "view",
    0x13B: "menu",
    0x13C: "steam",
    0x13D: "ls",
    0x13E: "rs",
    0x220: "up",
    0x221: "down",
    0x222: "left",
    0x223: "right",
    0x224: "l4",
    0x225: "r4",
    0x226: "l5",
    0x227: "r5",
}
AXES = {
    0: "lx",
    1: "ly",
    3: "rx",
    4: "ry",
    16: "left_x",
    17: "left_y",
    18: "right_x",
    19: "right_y",
    20: "rt_axis",
    21: "lt_axis",
}
EVENT = struct.Struct("@llHHi")
ROOT = Path("/sys/class/input")


def read(p: Path) -> str:
    try:
        return p.read_text().strip()
    except OSError:
        return ""


def bits(dev, name):
    """sysfs omits the leading zeros of each native-word bitmap chunk."""
    return sum(
        int(x, 16) << (i * struct.calcsize("L") * 8)
        for i, x in enumerate(reversed(read(dev / "capabilities" / name).split()))
    )


@dataclass(frozen=True)
class Pad:
    path: Path = field(repr=False)
    parent: Path = field(repr=False)
    product: int
    keys: int
    axes: int
    rumble: bool


def discover(root=ROOT, nodes=Path("/dev/input")):
    pads = []
    for event in sorted(root.glob("event[0-9]*"), key=lambda e: int(e.name[5:])):
        dev = event / "device"
        if read(dev / "id/vendor") != "28de":
            continue
        try:
            product = int(read(dev / "id/product"), 16)
            if product not in PRODUCTS:
                continue
            axes, keys = bits(dev, "abs"), bits(dev, "key")
            parent = (dev / "device").resolve(strict=True)
            if keys & (1 << 0x130) and keys & (1 << 0x225) and axes & 0x3F001B == 0x3F001B:
                rumble = bool(bits(dev, "ff") & (1 << 0x50))
                pads.append(Pad(nodes / event.name, parent, product, keys, axes, rumble))
        except (OSError, ValueError):
            continue  # vanished between directory enumeration and metadata read
    return pads


class Reader:
    """Nonblocking evdev reader. Reject node reuse before consuming events."""

    def __init__(self, pad):
        self.ff = pad.rumble
        self.grabbed = False
        path = pad.path
        flags = os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
        try:
            self.fd = os.open(path, flags | (os.O_RDWR if self.ff else os.O_RDONLY))
        except PermissionError:
            self.ff = False
            self.fd = os.open(path, flags | os.O_RDONLY)
        try:
            _, vendor, product, _ = struct.unpack("HHHH", fcntl.ioctl(self.fd, 0x80084502, bytes(8)))
            link = ROOT / path.name / "device/device"
            if (vendor, product) != (0x28DE, pad.product) or link.resolve() != pad.parent:
                raise OSError("Controller changed")
            # EVIOCGBIT(EV_ABS), EVIOCGBIT(EV_KEY). A receiver keyboard must never match.
            axes = int.from_bytes(fcntl.ioctl(self.fd, 0x80084523, bytes(8)), "little")
            keys = int.from_bytes(fcntl.ioctl(self.fd, 0x80604521, bytes(96)), "little")
            if keys != pad.keys or axes != pad.axes:
                raise OSError("Controller capabilities changed")
            fcntl.ioctl(self.fd, 0x400445A0, struct.pack("i", time.CLOCK_MONOTONIC))
            self.ranges = {name: self.abs(code)[1:3] for code, name in AXES.items()}
            self.pending = []
            self.dropped = False
        except BaseException:
            self.close()
            raise

    def abs(self, code):
        return struct.unpack("6i", fcntl.ioctl(self.fd, 0x80184540 + code, bytes(24)))

    def grab(self, on):
        """Keep other readers, such as a controller-to-mouse mapper, from acting on typing."""
        if on != self.grabbed:
            fcntl.ioctl(self.fd, 0x40044590, int(on))
            self.grabbed = on

    def snapshot(self):
        state = {name: self.abs(code)[0] for code, name in AXES.items()}
        mask = int.from_bytes(fcntl.ioctl(self.fd, 0x80604518, bytes(96)), "little")
        state.update({name: int(bool(mask & (1 << code))) for code, name in KEYS.items()})
        return state

    def frames(self):
        """Yield only complete evdev frames. None requests state resynchronization."""
        try:
            data = os.read(self.fd, EVENT.size * 256)
        except BlockingIOError:
            return
        if not data:
            raise OSError("Disconnected")
        for sec, us, typ, code, value in EVENT.iter_unpack(data):
            if typ == 0 and code == 3:
                self.dropped = True
                self.pending.clear()
            elif typ == 0 and code == 0:
                if self.dropped or self.pending:
                    yield sec * 1000 + us // 1000, None if self.dropped else self.pending
                self.dropped, self.pending = False, []
            elif not self.dropped:
                if typ == 3 and code in AXES:
                    self.pending.append((AXES[code], value))
                elif typ == 1 and code in KEYS and value in (0, 1):
                    self.pending.append((KEYS[code], value))
                if len(self.pending) > 512:
                    self.dropped = True
                    self.pending.clear()

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1
