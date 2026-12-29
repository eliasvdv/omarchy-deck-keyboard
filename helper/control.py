"""Turn controller state into keyboard input."""

from .device import KEYS

ARROWS = ("up", "down", "left", "right")
PRESS, LET_GO = 0.55, 0.4  # left stick, with hysteresis


class Control:
    def __init__(self, keyboard):
        self.keyboard = keyboard
        self.physical = set()
        self.ignored = set()
        self.axes, self.ranges = {}, {}
        self.arrow = None

    def start(self, state, ranges=None):
        """Buttons already down belong to whatever opened the keyboard."""
        self.ranges = ranges or {}
        self.physical = {k for k in KEYS.values() if state.get(k)}
        self.ignored = set(self.physical)
        self.axes = {k: v for k, v in state.items() if k not in KEYS.values()}
        self.arrow = None

    @property
    def idle(self):
        return not self.physical

    @property
    def settled(self):
        """Nothing held, touched or deflected, so taking over leaves no other reader mid-gesture."""
        pads = any(self.axes.get(a) for a in ("left_x", "left_y", "right_x", "right_y"))
        return self.idle and not pads and all(abs(self.value(a)) < 0.2 for a in ("lx", "ly", "rx", "ry"))

    def value(self, name):
        low, high = self.ranges.get(name, (-32767, 32767))
        limit = max(abs(low), abs(high)) or 1
        return max(-1.0, min(1.0, self.axes.get(name, 0) / limit))

    def frame(self, changes, now):
        if not self.keyboard.open:
            for name, value in changes:
                if name in KEYS.values():
                    (self.physical.add if value else self.physical.discard)(name)
            return
        moved, edges = set(), []
        for name, value in changes:
            if name in KEYS.values():
                edges.append((name, bool(value)))
            else:
                self.axes[name] = value
                moved.add(name)
        # Aim first: a click in the same frame belongs to the new position.
        for side in ("left", "right"):
            if moved & {side + "_x", side + "_y"}:
                self.keyboard.pad(side, self.value(side + "_x"), -self.value(side + "_y"))
        if moved & {"lx", "ly"}:
            self.stick(now)
        for name, down in edges:
            (self.physical.add if down else self.physical.discard)(name)
            if name in self.ignored:
                if not down:
                    self.ignored.discard(name)
            elif self.keyboard.open:
                self.keyboard.edge(name, down, now)

    def stick(self, now):
        x, y = self.value("lx"), self.value("ly")
        amounts = dict(zip(ARROWS, (-y, y, -x, x)))
        best = max(amounts, key=amounts.get)
        if self.arrow and amounts[self.arrow] < LET_GO:
            self.keyboard.edge(self.arrow, False, now)
            self.arrow = None
        if self.arrow is None and amounts[best] > PRESS:
            self.arrow = best
            self.keyboard.edge(best, True, now)
