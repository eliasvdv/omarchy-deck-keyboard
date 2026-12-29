"""The keyboard itself: geometry, focus, long presses and typing rules.

No input or output here. Sizes are logical pixels before the window's zoom. The
helper owns every rectangle; the shell only paints them.
"""

import json
import math
import os
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent.parent / "data/emoji.json").read_bytes())
WIDTH = 1280 / 1.5
INNER = WIDTH - 4
ROW = 47
LONG_PRESS = 450
REPEAT = 200
NAV_DELAY, NAV_REPEAT = 400, 80
EXT = 48
CELL = 58
MAX_RECENT = 30
LOCATIONS = ("center-bottom", "lower-left", "upper-left", "center-top", "upper-right", "lower-right")
EXTENDED = {
    "a": "àáâãäåāăąæª", "c": "çćĉč", "d": "ďđð", "e": "èéêëēĕėęě", "g": "ĝğġģ", "h": "ĥħ",
    "i": "ìíîïĩīįı", "j": "ĵ", "k": "ķ", "l": "ĺļľł", "n": "ñńņň", "o": "òóôõöōőøœº",
    "r": "ŕř", "s": "śŝşšß", "t": "ţťŧþ", "u": "ùúûüũūŭůűų", "w": "ŵ", "y": "ýÿŷ", "z": "źżž",
    "0": "°", "1": "¹½¼", "2": "²", "3": "³¾", "-": "–—·", "=": "≠≈±", ".": "…•", "!": "¡",
    "?": "¿", "'": "‘’‚", '"': "“”„«»", "$": "€£¥¢", "%": "‰", "&": "§¶", "/": "÷", "*": "×",
}  # fmt: skip
CATEGORIES = ("Recent", "People", "Activity", "Animals", "Food", "Travel", "Objects", "Symbols", "Flags")
SHIFTED = dict(zip("`1234567890-=[]\\;',./", '~!@#$%^&*()_+{}|:"<>?'))
TOGGLES = {"Shift": "shift", "CapsLock": "caps"}
NAMES = {
    "Enter": "enter", "Backspace": "backspace", "Tab": "tab", "ArrowLeft": "left",
    "ArrowRight": "right", "ArrowUp": "up", "ArrowDown": "down",
}  # fmt: skip
PLAIN = {
    " ": "space", "`": "grave", "-": "minus", "=": "equal", "\\": "backslash", ";": "semicolon",
    "'": "apostrophe", ",": "comma", ".": "period", "/": "slash",
}  # fmt: skip
UNSHIFT = {v: k for k, v in SHIFTED.items()}
# kind: percentage of the row. Missing kinds share what is left.
SIZES = {
    "half": 3.3, "meta": 8.2, "close": 8.2, "tab": 7, "caps": 9.4, "lshift": 14, "rshift": 14,
    "enter": 11.7, "backspace": 11.7,
}  # fmt: skip


def chord(char):
    """The US key chord for one character, or None when it needs a Unicode path."""
    if len(char) != 1:
        return None
    if char in UNSHIFT:
        base = UNSHIFT[char]
        return "shift+" + PLAIN.get(base, base)
    if char in PLAIN:
        return PLAIN[char]
    if char in "[]" or (char.isascii() and char.isalnum()):
        return "shift+" + char.lower() if char.isupper() else char
    return None


def tones(index):
    """Every skin tone of one emoji, the untoned form first."""
    entry = DATA["emoji"][index]
    return entry if isinstance(entry, list) else [entry]


INDEX = {tones(i)[0]: i for i in range(len(DATA["emoji"]))}


def key(name, label=None, kind="char", *, icon="", left="", right="", alt=None):
    return {
        "key": name, "label": name if label is None else label, "kind": kind, "icon": icon,
        "left": left, "right": right, "alt": alt,
    }  # fmt: skip


def pair(char):
    return key(char, kind="half" if char == "`" else "char", alt=key(SHIFTED[char]))


BACKSPACE = key("Backspace", "Backspace", "backspace", left="X")
ENTER = key("Enter", "Enter", "enter", left="R2")
SPACE = key(" ", "", "space", left="Y")
ARROWS = [
    key("ArrowLeft", "", "meta", icon="left", alt=key("ArrowUp", "", icon="up")),
    key("ArrowRight", "", "meta", icon="right", alt=key("ArrowDown", "", icon="down")),
]
CLOSE = key("VKClose", "", "close", icon="close", alt=key("VKMove", "Move"))
STANDARD = [
    [*map(pair, "`1234567890-="), BACKSPACE],
    [key("Tab", "Tab", "tab"), *map(key, "qwertyuiop"), *map(pair, "[]\\")],
    [key("CapsLock", "Caps", "caps", right="L3"), *map(key, "asdfghjkl"), *map(pair, ";'"), ENTER],
    [
        key("Shift", "Shift", "lshift", right="L2"),
        *map(key, "zxcvbnm"),
        *map(pair, ",./"),
        key("Shift", "Shift", "rshift", left="L2"),
    ],
    [
        key("SwitchKeys_Emoji", "", "meta", icon="emoji"),
        SPACE,
        *ARROWS,
        key("VKPaste", "Paste", "meta"),
        CLOSE,
    ],
]
EMOJI_BOTTOM = [key("SwitchKeys_ABC", "ABC", "meta"), SPACE, BACKSPACE, ENTER, *ARROWS, CLOSE]


def place(row, number, top, left=1, width=INNER):
    """CSS flex: fixed keys take a percentage plus padding, the others share the rest."""
    fixed = {i: SIZES[k["kind"]] / 100 * width + 3 for i, k in enumerate(row) if k["kind"] in SIZES}
    share = (width - sum(fixed.values())) / max(1, len(row) - len(fixed))
    x, result = left, []
    for i, k in enumerate(row):
        w = fixed.get(i, share)
        result.append(dict(k, row=number, col=i, count=len(row), x=x, y=top, w=w, h=ROW))
        x += w
    return result


def inside(r, x, y):
    return r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"]


class Slot:
    """One press at a time per source: gamepad or mouse, left pad, right pad."""

    def __init__(self):
        self.hold = None
        self.deadline = 0
        self.popup = None
        self.sent = False
        self.pressed = None
        self.mouse = False


class Pad:
    def __init__(self):
        self.active = self.down = False
        self.x = self.y = 0
        self.at = None


class Keyboard:
    def __init__(self, effect, store=None):
        self.effect = effect
        self.store = store
        self.open = False
        self.location = 0
        self.recent, self.tints = [], {}
        self.revision = 0
        self.load()
        self.clear()

    # --- State ---
    def clear(self):
        self.page = "abc"
        self.shift = self.caps = 0
        self.category = 0
        self.scroll = 0.0
        self.slots = [Slot(), Slot(), Slot()]
        self.pads = {"left": Pad(), "right": Pad()}
        self.hover = None
        self.using_mouse = False
        self.backspace = 0
        self.nav = None
        self.sound = 0
        self.layout()
        self.focus = next(k for k in self.keys if k["key"] == "g")
        self.want_x = self.center(self.focus)

    def load(self):
        try:
            with self.store.open(encoding="utf-8") as stream:
                data = json.loads(stream.read(256 * 1024))
            self.recent = [INDEX[text] for text in data["recent"][:MAX_RECENT] if text in INDEX]
            self.tints = {INDEX[k]: v for k, v in data["tints"].items() if k in INDEX and v in range(6)}
        except (AttributeError, OSError, ValueError, KeyError, TypeError):
            self.recent, self.tints = [], {}

    def save(self):
        if not self.store:
            return
        try:
            self.store.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary = self.store.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(
                    {
                        "recent": [tones(i)[0] for i in self.recent],
                        "tints": {tones(i)[0]: tone for i, tone in self.tints.items()},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(temporary, self.store)
        except OSError:
            pass

    def changed(self):
        self.effect("keyboard")

    def show(self):
        self.clear()
        self.location = 0
        self.open = True
        self.changed()

    def close(self):
        if self.open:
            self.open = False
            self.release()
            self.changed()

    def toggle(self):
        self.close() if self.open else self.show()

    def release(self):
        """Drop presses without typing. The keyboard itself stays open."""
        self.slots = [Slot(), Slot(), Slot()]
        self.backspace = 0
        self.nav = None
        if self.shift == 2:
            self.shift = 0
        for pad in self.pads.values():
            pad.active = pad.down = False
            pad.at = None
        if self.open:
            self.changed()

    @property
    def upper(self):
        return bool(self.shift) != bool(self.caps)

    # --- Geometry ---
    @property
    def height(self):
        return 239 if self.page == "abc" else 230

    def layout(self):
        self.revision += 1
        if self.page == "abc":
            self.keys = [k for i, row in enumerate(STANDARD) for k in place(row, i, 3 + i * ROW)]
            self.columns = []
            return
        width = (INNER - 2 * 84) / len(CATEGORIES)
        self.keys = [
            dict(
                key("SwitchKeys_" + name, "", "category", icon="cat_" + name),
                row=-1, col=i, count=len(CATEGORIES), x=85 + i * width, y=3, w=width, h=ROW,
            )
            for i, name in enumerate(CATEGORIES)
        ]  # fmt: skip
        # Three rows, filled downwards, one block of columns per category.
        starts = [*DATA["starts"], len(DATA["emoji"])]
        blocks = [self.recent] + [list(range(a, b)) for a, b in zip(starts, starts[1:])]
        self.columns, self.offsets = [], []
        for number, block in enumerate(blocks):
            self.offsets.append(len(self.columns))
            for i in range(0, len(block), 3):
                self.columns.append((number, block[i : i + 3]))
        self.limit = max(0, len(self.columns) * CELL - INNER)
        self.scroll = max(0, min(self.limit, self.scroll))
        first = int(self.scroll // CELL)
        for col in range(first, min(len(self.columns), first + math.ceil(INNER / CELL) + 1)):
            number, block = self.columns[col]
            for row, index in enumerate(block):
                forms = tones(index)
                text = forms[self.tints.get(index, 0) if len(forms) > 1 else 0]
                self.keys.append(
                    dict(
                        key(text, kind="emoji"),
                        row=row, col=col, count=len(self.columns), index=index, category=number,
                        tint=len(forms) > 1, x=1 + col * CELL - self.scroll, y=3 + ROW + row * 44, w=55, h=44,
                    )
                )  # fmt: skip
        self.keys += place(EMOJI_BOTTOM, 4, 3 + ROW + 132)

    def at(self, x, y, slot=None):
        for owner, item in enumerate(self.slots):
            if item.popup and (slot is None or owner == slot):
                for i, char in enumerate(item.popup["chars"]):
                    r = {"x": item.popup["x"] + i * EXT, "y": item.popup["y"], "w": EXT, "h": 44}
                    if inside(r, x, y):
                        return "ext", owner, i
        return next((k for k in self.keys if inside(k, x, y)), None)

    def center(self, k):
        return k["x"] + k["w"] / 2

    # --- Typing ---
    def active(self, k):
        """Resolve the shifted half of a key: (name, already shifted)."""
        return (k["alt"]["key"], True) if self.shift and k["alt"] else (k["key"], False)

    def extended(self, k):
        if k["kind"] == "emoji":
            return list(tones(k["index"])) if k["tint"] else []
        name, _ = self.active(k)
        if len(name) != 1 or name == " ":
            return []
        chars = name + (k["alt"]["key"] if k["alt"] else "") + EXTENDED.get(name, "")
        return list(dict.fromkeys(chars))

    def type(self, target):
        if target is None:
            return
        if isinstance(target, tuple):
            popup = self.slots[target[1]].popup
            if not popup:
                return
            text = popup["chars"][target[2]]
            if popup["emoji"] is not None:
                self.tints[popup["emoji"]] = popup["tints"][target[2]]
                self.emoji(popup["emoji"], text)
                return
            self.send(text, False)
            return
        if target["kind"] == "emoji":
            self.emoji(target["index"], target["key"])
            return
        self.send(*self.active(target))

    def emoji(self, index, text):
        self.recent = [index, *(i for i in self.recent if i != index)][:MAX_RECENT]
        self.save()
        self.effect("type", "text", text)
        self.after()
        before = len(self.columns)
        self.layout()
        self.scroll += (len(self.columns) - before) * CELL if self.category else 0
        self.layout()
        self.refocus()

    def send(self, name, shifted):
        if name in TOGGLES:
            if name == "Shift":
                self.shift = {0: 1, 1: 2, 2: 0}[self.shift]
            else:
                self.caps = 0 if self.caps else 2
            self.changed()
            return
        if name.startswith("SwitchKeys_"):
            self.switch(name[11:])
        elif name == "VKClose":
            self.close()
            return
        elif name == "VKMove":
            self.move()
        elif name == "VKPaste":
            self.effect("type", "key", "shift+insert")
        elif name in NAMES:
            shift = "shift+" if self.shift and name in ("Tab", "Enter") else ""
            self.effect("type", "key", shift + NAMES[name])
        else:
            text = name.upper() if self.upper and not shifted else name
            code = chord(text)
            self.effect("type", "key" if code else "text", code or text)
        self.after()

    def after(self):
        if self.shift == 1:
            self.shift = 0
        self.changed()

    def switch(self, page):
        if page == "ABC":
            self.page = "abc"
            self.layout()
            self.focus = next(k for k in self.keys if k["key"] == "SwitchKeys_Emoji")
        else:
            self.page = "emoji"
            self.pick(0 if page == "Emoji" else CATEGORIES.index(page))
            self.refocus()
        self.want_x = self.center(self.focus)

    def pick(self, number):
        self.category = number
        self.layout()
        self.scroll = self.offsets[number] * CELL
        self.layout()

    def move(self):
        self.location = (self.location + 1) % len(LOCATIONS)
        self.changed()

    def refocus(self):
        old = self.focus
        same = [k for k in self.keys if (k["row"], k["col"]) == (old["row"], old["col"])]
        self.focus = same[0] if same else next(k for k in self.keys if k["row"] == self.keys[-1]["row"])

    # --- Press, long press and release ---
    def press(self, number, target, now, mouse=False):
        if target is None:
            return
        slot = self.slots[number]
        self.sound += 1
        if slot.hold:
            self.type(slot.hold)
            self.finish(slot)
        slot.pressed, slot.mouse = target, mouse
        if isinstance(target, dict) and (mouse or self.extended(target)):
            slot.hold, slot.deadline = target, now + LONG_PRESS
        else:
            self.type(target)
        self.changed()

    def lift(self, number, target):
        slot = self.slots[number]
        if target is not None and not slot.sent and slot.hold:
            own = isinstance(target, tuple) and target[1] == number
            same = isinstance(target, dict) and self.same(target, slot.hold)
            self.type(target if own or same else slot.hold)
        self.finish(slot)
        self.changed()

    def same(self, a, b):
        return isinstance(a, dict) and isinstance(b, dict) and (a["row"], a["col"]) == (b["row"], b["col"])

    def finish(self, slot):
        slot.hold = slot.popup = slot.pressed = None
        slot.deadline = 0
        slot.sent = slot.mouse = False

    def expire(self, number, now):
        slot = self.slots[number]
        slot.deadline = 0
        k = slot.hold
        if k["key"] == "Backspace":
            slot.sent = True
            slot.deadline = now + REPEAT
            self.type(k)
            return
        chars = self.extended(k)
        if not chars:
            return
        emoji = k["kind"] == "emoji"
        tints = list(range(6))
        if emoji:
            right = self.center(k) < WIDTH / 2
            if not right:
                chars, tints = chars[1:] + chars[:1], tints[1:] + tints[:1]
        else:
            right = k["col"] < k["count"] / 2
            if self.upper and not self.active(k)[1]:
                chars = list(dict.fromkeys("ẞ" if c == "ß" else c.upper() for c in chars))
            if not right:
                chars.reverse()
        width = len(chars) * EXT
        if number:  # Each pad keeps its popup on its own half.
            low, high = (0, WIDTH / 2) if number == 1 else (WIDTH / 2, WIDTH)
            x = k["x"] if right else k["x"] + k["w"] - width
            x = max(low, min(max(low, high - width), x))
        else:
            x = k["x"] + 5 if right else k["x"] + k["w"] - 5 - width
        x = max(0, min(WIDTH - width, x))
        slot.popup = {
            "chars": chars, "x": x, "y": k["y"] + (44 if k["row"] == 0 else -44), "w": width, "h": 44,
            "index": 0 if right else len(chars) - 1, "emoji": k["index"] if emoji else None, "tints": tints,
        }  # fmt: skip
        for side, pad in self.pads.items():
            if pad.active and self.number(side) == number:
                pad.at = None
                self.hit(side)
        self.changed()

    # --- Trackpads ---
    @staticmethod
    def number(side):
        return 1 if side == "left" else 2

    def pad(self, side, x, y):
        """x right, y down, both -1 to 1. Origin means the thumb is off the pad."""
        pad = self.pads[side]
        if x == y == 0:
            if pad.active:
                pad.active = False
                pad.at = None
                self.changed()
            return
        pad.active = True
        pad.px, pad.py = .5 * (1 + max(-1, min(1, x))), .5 * (1 + max(-1, min(1, y)))
        self.using_mouse = False
        self.hit(side)
        self.changed()

    def zone(self, side):
        popup = self.slots[self.number(side)].popup
        if popup:
            return popup["x"], popup["y"], popup["w"], popup["h"]
        return (0 if side == "left" else WIDTH * .45), 0, WIDTH * .55, self.height

    def hit(self, side):
        pad = self.pads[side]
        zx, zy, zw, zh = self.zone(side)
        pad.x, pad.y = zx + zw * pad.px, zy + zh * pad.py
        found = self.at(pad.x, pad.y, self.number(side))
        if found != pad.at and not self.same(found, pad.at):
            self.effect("feedback", "tick")
        pad.at = found

    def click(self, side, down, now):
        pad = self.pads[side]
        pad.down = down
        if not hasattr(pad, "px"):
            return
        target = self.at(pad.x, pad.y, self.number(side))
        if down:
            self.press(self.number(side), target, now)
        else:
            self.lift(self.number(side), target)

    # --- Buttons ---
    def focused(self):
        popup = self.slots[0].popup
        return ("ext", 0, popup["index"]) if popup else self.focus

    def edge(self, name, down, now):
        """Return True when the keyboard owns this control."""
        if name in ("up", "down", "left", "right"):
            if down:
                self.nav = [name, now + NAV_DELAY]
                self.step(name, False)
            elif self.nav and self.nav[0] == name:
                self.nav = None
        elif name in ("left_pad_click", "right_pad_click"):
            self.click(name.split("_")[0], down, now)
        elif name in ("lt", "rt"):
            side = "left" if name == "lt" else "right"
            pad = self.pads[side]
            if pad.active if down else pad.down:
                self.click(side, down, now)
            elif name == "lt":
                self.shift = 2 if down else 0
                self.changed()
            elif down:
                self.press(0, next(k for k in self.keys if k["key"] == "Enter"), now)
            else:
                self.lift(0, None)
        elif name == "a":
            self.press(0, self.focused(), now) if down else self.lift(0, self.focused())
        elif name == "b":
            if down:
                self.close()
        elif name == "x":
            self.backspace = now + LONG_PRESS if down else 0
            if down:
                self.press(0, next(k for k in self.keys if k["key"] == "Backspace"), now)
            else:
                self.lift(0, None)
        elif name == "y":
            if down:
                self.press(0, next(k for k in self.keys if k["key"] == " "), now)
            else:
                self.lift(0, None)
        elif name == "ls":
            if not down:
                self.caps = 0 if self.caps else 2
                self.changed()
        elif name in ("lb", "rb") and self.page == "emoji":
            number = self.category + (1 if name == "rb" else -1)
            if down and 0 <= number < len(CATEGORIES):
                self.pick(number)
                self.focus = self.keys[number]
                self.want_x = self.center(self.focus)
                self.changed()
        else:
            return False
        return True

    def step(self, name, repeat):
        self.using_mouse = False
        popup = self.slots[0].popup
        if popup:
            if name in ("left", "right"):
                step = 1 if name == "right" else -1
                popup["index"] = max(0, min(len(popup["chars"]) - 1, popup["index"] + step))
                self.changed()
            return
        old = self.focus
        if name in ("left", "right"):
            step = 1 if name == "right" else -1
            col = old["col"] + step
            if not 0 <= col < old["count"]:
                if repeat:
                    return
                col %= old["count"]
            self.focus = self.find(old["row"], col, old["kind"] == "emoji")
            self.want_x = self.center(self.focus)
        else:
            rows = sorted({k["row"] for k in self.keys})
            index = rows.index(old["row"]) + (1 if name == "down" else -1)
            if not 0 <= index < len(rows):
                return
            row = [k for k in self.keys if k["row"] == rows[index]]
            self.focus = min(row, key=lambda k: abs(self.center(k) - self.want_x))
        if self.focus["kind"] == "emoji":
            self.reveal()
        self.changed()

    def find(self, row, col, emoji):
        if emoji:
            self.expose(col)
        found = [k for k in self.keys if k["row"] == row and k["col"] == col]
        # The last column of a category can be short.
        return found[0] if found else [k for k in self.keys if k["col"] == col and k["kind"] == "emoji"][-1]

    def expose(self, col):
        low, high = col * CELL + CELL - INNER, col * CELL
        self.scroll = max(low, min(high, self.scroll))
        self.layout()

    def reveal(self):
        row, col = self.focus["row"], self.focus["col"]
        self.expose(col)
        self.focus = self.find(row, col, True)
        self.category = self.focus["category"]
        self.want_x = self.center(self.focus)

    # --- Mouse and touch ---
    def pointer(self, phase, x, y, now):
        target = self.at(x, y)
        self.using_mouse = True
        self.hover = None if phase == "leave" else target
        slot = self.slots[0]
        if phase == "down":
            self.press(0, target, now, mouse=True)
        elif phase == "up" and slot.mouse:
            self.lift(0, target)
        elif slot.hold and slot.mouse and not slot.popup and not self.same(target, slot.hold):
            self.finish(slot)
        self.changed()

    def wheel(self, amount):
        if self.page == "emoji":
            self.scroll += amount
            self.layout()
            self.refocus()
            self.changed()

    # --- Time ---
    @property
    def timed(self):
        return self.open and bool(self.nav or self.backspace or any(s.deadline for s in self.slots))

    def tick(self, now):
        for number, slot in enumerate(self.slots):
            if slot.deadline and now >= slot.deadline:
                self.expire(number, now)
        if self.backspace and now >= self.backspace:
            self.backspace = now + REPEAT
            self.type(BACKSPACE)
        if self.nav and now >= self.nav[1]:
            self.nav[1] = now + NAV_REPEAT
            self.step(self.nav[0], True)

    # --- View ---
    def ident(self, target):
        if isinstance(target, tuple):
            return f"ext:{target[1]}:{target[2]}"
        return f"{target['row']}:{target['col']}" if target else ""

    def view(self):
        if not self.open:
            return {"type": "keyboard", "open": False}
        lit = {self.ident(p.at) for p in self.pads.values() if p.active and p.at}
        if self.hover and self.using_mouse:
            lit.add(self.ident(self.hover))
        elif not any(p.active for p in self.pads.values()):
            lit.add(self.ident(self.focused()))
        return {
            "type": "keyboard",
            "open": True,
            "page": self.page,
            "revision": self.revision,
            "width": round(WIDTH, 3),
            "height": self.height,
            "location": LOCATIONS[self.location],
            "shift": self.shift,
            "caps": self.caps,
            "upper": self.upper,
            "category": self.category,
            "sound": self.sound,
            "lit": sorted(lit),
            "pressed": sorted(self.ident(s.pressed) for s in self.slots if s.pressed),
            "popups": [
                {"slot": n, **{k: s.popup[k] for k in ("chars", "x", "y", "w", "h")}}
                for n, s in enumerate(self.slots)
                if s.popup
            ],
            "cursors": [
                {"x": round(p.x, 2), "y": round(p.y, 2), "down": p.down, "zone": list(self.zone(side))}
                for side, p in self.pads.items()
                if p.active
            ],
            # A pad under a thumb owns its trigger, so its hint is hidden.
            "hide": [t for side, t in (("left", "L2"), ("right", "R2")) if self.pads[side].active],
        }

    def painted(self):
        fields = ("key", "label", "kind", "icon", "left", "right", "alt", "x", "y", "w", "h")
        return [{**{f: k[f] for f in fields}, "id": self.ident(k)} for k in self.keys]
