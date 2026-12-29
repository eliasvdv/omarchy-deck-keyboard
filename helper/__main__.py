"""Runs only while the keyboard is on screen.

Reads pointer events as JSON lines on stdin, writes what to paint as JSON lines
on stdout, and exits when the keyboard closes or the shell goes away.
"""

import asyncio
import json
import math
import os
import sys
import time
from pathlib import Path

from .control import Control
from .device import Reader, discover
from .feedback import Feedback
from .keyboard import Keyboard
from .output import Wayland

LINE = 4096
QUEUE = 256


def millis():
    return time.monotonic_ns() // 1_000_000


class Helper:
    def __init__(self):
        state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
        self.keyboard = Keyboard(self.effect, state / "omarchy-deck-keyboard/state.json")
        self.control = Control(self.keyboard)
        self.loop = asyncio.get_running_loop()
        self.done = asyncio.Event()
        self.queue = asyncio.Queue(QUEUE)
        self.output = Wayland()
        self.reader = self.feedback = self.paint_timer = None
        self.revision = 0

    # --- Effects from the keyboard ---
    def effect(self, kind, *args):
        if kind == "keyboard":
            # Thumbs report faster than a screen refreshes. Paint at most every 8 ms.
            if self.paint_timer is None:
                self.paint_timer = self.loop.call_later(0.008, self.paint)
        elif kind == "feedback" and self.feedback:
            self.feedback.tick()
        elif kind == "type" and not self.queue.full():
            self.queue.put_nowait(args)

    def emit(self, value):
        try:
            sys.stdout.write(json.dumps(value, separators=(",", ":"), ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except OSError:
            self.done.set()

    def paint(self):
        self.paint_timer = None
        view = self.keyboard.view()
        if not view["open"]:
            self.done.set()
        elif self.revision != view["revision"]:
            self.revision = view["revision"]
            view["keys"] = self.keyboard.painted()
        self.emit(view)

    async def type(self):
        """One at a time, so accents and emoji stay in order with plain keys."""
        while True:
            kind, value = await self.queue.get()
            try:
                if kind == "key":
                    self.output.key(value)
                else:
                    await self.text(value)
            except OSError as error:
                self.emit({"type": "error", "message": f"Could not type: {error}"})
                self.done.set()
            finally:
                self.queue.task_done()

    async def text(self, value):
        proc = await asyncio.create_subprocess_exec(
            "wtype", "--", value, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        try:
            if await asyncio.wait_for(proc.wait(), 3):
                raise OSError("wtype failed")
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise OSError("wtype did not answer") from None

    # --- Requests from the shell ---
    def request(self, line):
        try:
            req = json.loads(line)
            op = req["op"]
            if op == "close":
                self.keyboard.close()
            elif op == "wheel":
                self.keyboard.wheel(max(-900.0, min(900.0, number(req["amount"]))))
            elif op in ("down", "up", "move", "leave"):
                self.keyboard.pointer(op, number(req["x"]), number(req["y"]), millis())
        except (ValueError, KeyError, TypeError):
            pass

    async def listen(self):
        stream = asyncio.StreamReader(limit=LINE)
        await self.loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(stream), sys.stdin)
        while True:
            try:
                line = await stream.readline()
            except ValueError:
                continue  # an oversized line was dropped
            if not line:
                self.done.set()
                return
            self.request(line)

    # --- Controller ---
    def attach(self):
        for pad in discover():
            try:
                reader = Reader(pad)
            except OSError:
                continue
            try:
                self.control.start(reader.snapshot(), reader.ranges)
            except OSError:
                reader.close()
                continue
            self.reader, self.feedback = reader, Feedback(reader)
            self.loop.add_reader(reader.fd, self.read)
            self.grab()
            return

    def detach(self):
        if self.reader:
            self.loop.remove_reader(self.reader.fd)
            self.feedback.stop()
            self.reader.close()
            self.reader = self.feedback = None
            self.keyboard.release()

    def grab(self):
        # Other programs must see the release of whatever opened the keyboard.
        if not self.reader.grabbed and self.control.settled:
            try:
                self.reader.grab(True)
            except OSError:
                self.reader.grabbed = True  # someone else holds it; do not retry

    def read(self):
        try:
            for _, changes in self.reader.frames():
                if changes is None:
                    self.keyboard.release()
                    self.control.start(self.reader.snapshot(), self.reader.ranges)
                else:
                    self.control.frame(changes, millis())
            self.grab()
        except OSError:
            self.detach()

    async def clock(self):
        retry = 0
        while True:
            now = millis()
            if self.reader is None and now >= retry:
                self.attach()
                retry = now + 2000
            self.keyboard.tick(now)
            await asyncio.sleep(0.01 if self.keyboard.timed else 0.03)

    async def run(self):
        self.keyboard.show()
        tasks = [asyncio.create_task(job()) for job in (self.type, self.listen, self.clock)]
        stop = asyncio.create_task(self.done.wait())
        try:
            await asyncio.wait([*tasks, stop], return_when=asyncio.FIRST_COMPLETED)
            for task in tasks:
                if task.done() and task.exception():
                    raise task.exception()
            try:
                await asyncio.wait_for(self.queue.join(), 4)
            except TimeoutError:
                pass
            # Hand the controller back once the closing button is up again.
            end = millis() + 1500
            while self.reader and not self.control.idle and millis() < end:
                await asyncio.sleep(0.01)
        finally:
            for task in (*tasks, stop):
                task.cancel()
            self.detach()
            self.output.close()


def number(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


async def main():
    await Helper().run()


try:
    asyncio.run(main())
except OSError as error:
    print(json.dumps({"type": "error", "message": str(error)}), flush=True)
    sys.exit(1)
except KeyboardInterrupt:
    pass
