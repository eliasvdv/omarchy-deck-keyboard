import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from helper import keyboard as K  # noqa: E402
from helper.control import Control  # noqa: E402
from helper.output import chord as valid_chord  # noqa: E402


class KeyboardTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.now = 1000
        self.k = K.Keyboard(lambda *a: self.events.append(a))
        self.control = Control(self.k)
        self.k.show()
        self.control.start({})

    def frame(self, *changes, after=20):
        self.now += after
        self.k.tick(self.now)
        self.control.frame(list(changes), self.now)

    def tap(self, key, held=20):
        self.frame((key, 1))
        self.wait(held)
        self.frame((key, 0))

    def wait(self, ms):
        end = self.now + ms
        while self.now < end:
            self.now += 10
            self.k.tick(self.now)

    @property
    def typed(self):
        return [a[2] for a in self.events if a[0] == "type"]

    def key(self, name):
        return next(k for k in self.k.keys if k["key"] == name)

    def aim(self, side, name, after=20):
        target = name if isinstance(name, dict) else self.key(name)
        self.aim_at(side, target["x"] + target["w"] / 2, target["y"] + 22, after)

    def aim_at(self, side, x, y, after=20):
        zx, zy, zw, zh = self.k.zone(side)
        self.frame(
            (side + "_x", int(((x - zx) / zw * 2 - 1) * 32767) or 1),
            (side + "_y", int(-((y - zy) / zh * 2 - 1) * 32767) or 1),
            after=after,
        )

    def lift(self, side):
        self.frame((side + "_x", 0), (side + "_y", 0))

    def test_every_us_character_has_a_valid_chord(self):
        for c in map(chr, range(32, 127)):
            self.assertIsNotNone(K.chord(c), c)
            valid_chord(K.chord(c))

    def test_both_thumbs_type_with_click_and_trigger(self):
        self.aim("left", "s")
        self.aim("right", "k")
        self.tap("left_pad_click")
        self.tap("right_pad_click")
        self.tap("lt")
        self.tap("rt")
        self.assertEqual(self.typed, ["s", "k", "s", "k"])

    def test_triggers_without_thumbs_are_shift_and_enter(self):
        self.frame(("lt", 1))
        self.tap("a")
        self.frame(("lt", 0))
        self.tap("a")
        self.tap("rt")
        self.assertEqual(self.typed, ["shift+g", "g", "enter"])

    def test_buttons(self):
        self.tap("y")
        self.tap("x")
        self.tap("ls")
        self.tap("a")
        self.tap("b")
        self.assertEqual(self.typed, ["space", "backspace", "shift+g"])
        self.assertFalse(self.k.open)

    def test_backspace_repeat_timing(self):
        self.tap("x", held=900)  # 0, 450, 650, 850
        self.assertEqual(self.typed, ["backspace"] * 4)
        self.wait(1000)
        self.assertEqual(len(self.typed), 4)

    def test_shift_cycle_one_shot_lock_off(self):
        shift = self.key("Shift")
        states = []
        for _ in range(3):
            self.aim("left", shift)
            self.tap("left_pad_click")
            states.append(self.k.shift)
        self.assertEqual(states, [1, 2, 0])
        self.tap("left_pad_click")
        self.aim("left", "1")
        self.tap("left_pad_click")
        self.assertEqual((self.typed, self.k.shift), (["shift+1"], 0))

    def test_long_press_accents_on_a_pad(self):
        self.aim("left", "e")
        self.frame(("left_pad_click", 1))
        self.wait(500)
        popup = self.k.slots[1].popup
        self.assertEqual("".join(popup["chars"]), "eèéêëēĕėęě")
        self.assertEqual(self.typed, [])
        self.aim_at("left", popup["x"] + 48 * 2.5, popup["y"] + 22)
        self.frame(("left_pad_click", 0))
        self.assertEqual(self.typed, ["é"])
        self.assertIsNone(self.k.slots[1].popup)

    def test_long_press_accents_with_buttons_and_caps(self):
        self.k.focus = self.key("o")
        self.k.caps = 2
        self.frame(("a", 1))
        self.wait(500)
        self.assertEqual("".join(self.k.slots[0].popup["chars"]), "".join(reversed("OÒÓÔÕÖŌŐØŒº")))
        self.tap("left")
        self.frame(("a", 0))
        self.assertEqual(self.typed, ["Ò"])

    def test_every_popup_fits_and_has_single_characters(self):
        for self.k.caps, number in ((0, 0), (2, 0), (0, 1), (0, 2)):
            for k in [k for k in self.k.keys if self.k.extended(k)]:
                slot = self.k.slots[number]
                slot.hold = k
                self.k.expire(number, 0)
                self.assertGreaterEqual(slot.popup["x"], 0)
                self.assertLessEqual(slot.popup["x"] + slot.popup["w"], K.WIDTH)
                chars = slot.popup["chars"]
                self.assertTrue(all(len(c) == 1 for c in chars), chars)
                self.assertEqual(len(chars), len(set(chars)))
                self.k.finish(slot)

    def test_sliding_off_types_the_pressed_key(self):
        self.aim("left", "d")
        self.frame(("left_pad_click", 1))
        self.aim("left", "f")
        self.frame(("left_pad_click", 0))
        self.assertEqual(self.typed, ["d"])

    def test_navigation_wraps_and_keeps_column(self):
        for _ in range(6):
            self.tap("left")
        self.assertEqual(self.k.focus["key"], "Enter")
        self.tap("right")
        self.assertEqual(self.k.focus["key"], "CapsLock")
        self.k.focus = self.key("g")
        self.k.want_x = self.k.center(self.k.focus)
        self.tap("down")
        self.tap("down")
        self.assertEqual(self.k.focus["key"], " ")
        self.tap("up")
        self.tap("up")
        self.assertEqual(self.k.focus["key"], "g")

    def test_stick_navigates(self):
        self.frame(("lx", 32767))
        self.wait(100)
        self.frame(("lx", 0))
        self.assertEqual(self.k.focus["key"], "h")

    def test_arrows_shift_to_vertical(self):
        self.aim("right", "ArrowLeft")
        self.tap("right_pad_click")
        self.k.shift = 1
        self.tap("right_pad_click")
        self.assertEqual(self.typed, ["left", "up"])

    def test_move_and_paste(self):
        self.k.type(self.key("VKPaste"))
        self.k.shift = 1
        self.k.type(self.key("VKClose"))
        self.assertTrue(self.k.open)
        self.assertEqual((self.typed, self.k.view()["location"]), (["shift+insert"], "lower-left"))
        self.k.type(self.key("VKClose"))
        self.assertFalse(self.k.open)

    def test_emoji_page_types_and_remembers(self):
        self.k.type(self.key("SwitchKeys_Emoji"))
        self.tap("rb")
        self.assertEqual(self.k.category, 1)
        self.tap("down")
        self.tap("a")
        first = self.typed[-1]
        self.assertFalse(first.isascii())
        self.tap("lb")
        self.assertEqual([k["key"] for k in self.k.keys if k["kind"] == "emoji"][0], first)
        for _ in range(12):
            self.tap("rb")
        self.assertEqual(self.k.category, 8)
        self.k.type(self.key("SwitchKeys_ABC"))
        self.assertEqual(self.k.page, "abc")

    def test_emoji_grid_can_be_walked_end_to_end(self):
        self.k.type(self.key("SwitchKeys_Emoji"))
        self.tap("rb")
        for direction in ("down", "down", "down"):
            self.tap(direction)
        self.frame(("right", 1))
        self.wait(5000)
        self.frame(("right", 0))
        self.k.view(), self.k.painted()
        self.assertEqual(self.k.focus["kind"], "emoji")

    def test_mouse(self):
        k = self.key("h")
        self.k.pointer("down", k["x"] + 9, k["y"] + 9, 0)
        self.k.pointer("up", k["x"] + 9, k["y"] + 9, 50)
        self.assertEqual(self.typed, ["h"])

    def test_button_that_opened_it_is_ignored_until_released(self):
        self.control.start({"x": 1})
        self.assertFalse(self.control.settled)
        self.frame(("x", 0))
        self.assertTrue(self.control.settled)
        self.assertEqual(self.typed, [])
        self.tap("x")
        self.assertEqual(self.typed, ["backspace"])

    def test_not_settled_while_touched_or_deflected(self):
        self.control.start({"left_x": 900})
        self.assertFalse(self.control.settled)
        self.control.start({"rx": 20000})
        self.assertFalse(self.control.settled)
        self.control.start({"rx": 900})
        self.assertTrue(self.control.settled)

    def test_skin_tones_and_recents_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder) / "state/state.json"
            first = K.Keyboard(lambda *a: None, store)
            first.show()
            index = next(i for i in range(len(K.DATA["emoji"])) if len(K.tones(i)) == 6)
            first.tints[index] = 3
            first.emoji(index, K.tones(index)[3])
            again = K.Keyboard(lambda *a: None, store)
            self.assertEqual((again.recent, again.tints), ([index], {index: 3}))
            for bad in ("", "[]", '{"recent":[[1]],"tints":{}}', '{"recent":["<img>"],"tints":{"x":9}}'):
                store.write_text(bad)
                self.assertEqual(K.Keyboard(lambda *a: None, store).recent, [])


if __name__ == "__main__":
    unittest.main()
