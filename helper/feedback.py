"""Short trackpad ticks through Linux force feedback.

From Omarchy Steam Controller (MIT). Closing the owning fd also erases effects.
"""

import asyncio
import fcntl
import os
import struct
import time

from .device import EVENT

TICK = 22  # ms
GAIN = 24500
# Linux x86_64 struct ff_effect with a rumble union member. See linux/input.h.
RUMBLE = struct.Struct("=HhHHHHH2xHH28x")


class Feedback:
    def __init__(self, reader):
        self.reader = reader
        self.enabled = reader.ff and struct.calcsize("P") == 8
        self.effect_id = -1
        self.task = None
        self.last = 0

    def write(self, on):
        os.write(self.reader.fd, EVENT.pack(0, 0, 0x15, self.effect_id, int(on)))

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None
        if self.effect_id >= 0:
            try:
                self.write(False)
                fcntl.ioctl(self.reader.fd, 0x40044581, self.effect_id)
            except OSError:
                self.enabled = False
            self.effect_id = -1

    def tick(self):
        now = time.monotonic()
        if not self.enabled or now - self.last < 0.075:
            return
        self.stop()
        self.last = now
        self.task = asyncio.create_task(self.pulse())

    async def pulse(self):
        try:
            effect = bytearray(RUMBLE.pack(0x50, self.effect_id, 0, 0, 0, TICK, 0, GAIN, GAIN))
            fcntl.ioctl(self.reader.fd, 0x40304580, effect)
            self.effect_id = RUMBLE.unpack(effect)[1]
            self.write(True)
            await asyncio.sleep((TICK + 60) / 1000)
        except OSError:
            self.enabled = False
