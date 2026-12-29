# Deck Keyboard

An on-screen keyboard for [Omarchy](https://omarchy.org) that you type on the way you do on a handheld: **two trackpads, two cursors**, with every other key a button press away. It works with a mouse or touchscreen too.

![Deck Keyboard with a cursor for each thumb and accents open, and its emoji page](preview.png)

- One cursor per trackpad, each covering its own side of the keyboard
- Long press for accents and symbols (`é`, `ñ`, `ß`, `€`, `—`)
- Emoji page with 1,900 emoji, categories, skin tones and recents
- One-shot Shift, Shift lock, Caps Lock, Backspace repeat, Paste
- Six positions on screen
- Nothing runs while it is closed

## Install

```bash
omarchy plugin add https://github.com/eliasvdv/omarchy-deck-keyboard.git --enable
```

Then give it a key in `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + ALT + O", "Deck Keyboard", "omarchy-shell io.github.eliasvdv.deck-keyboard toggle")
```

`toggle`, `show` and `hide` all work, so any button, script or launcher can open it. With the [Steam Controller plugin](https://github.com/rblalock/omarchy-steam-controller), put this in `~/.config/omarchy-steam-controller/config.toml` to open it with X:

```toml
[commands]
deck_keyboard = ["omarchy-shell", "io.github.eliasvdv.deck-keyboard", "toggle"]

[default.bind]
"x.tap" = "command.deck_keyboard"
```

## Controls

| Control | Action |
| --- | --- |
| Left / right trackpad | Move that thumb's cursor |
| Click a pad, or its trigger while touching it | Type the key under the cursor |
| L2 / R2 without touching a pad | Shift while held / Enter |
| D-pad or left stick, then A | Move between keys and type |
| X / Y / B | Backspace (hold to repeat) / Space / close |
| Click the left stick | Caps Lock |
| Hold a letter | Accents: slide to one and let go |
| L1 / R1 on the emoji page | Previous / next category |
| Shift, then an arrow key | Up / down |
| Shift, then the close key | Move the keyboard |

With a mouse or finger, tap keys, hold them for accents and scroll the emoji page.

## Controllers

Trackpad typing supports Valve's 2026 Steam Controller, over USB, Bluetooth or its puck. It was developed with the puck, so USB and Bluetooth are untested. Other controllers are not read, but the mouse and touch controls work without one.

- Quit Steam first. While it runs it owns the controller, and has a keyboard of its own.
- If the controller only acts as a mouse, hold its Menu button for about half a second to switch it to gamepad mode.
- While the keyboard is open it takes the controller for itself, so a mapper such as the Steam Controller plugin does not also react. It hands it back on closing.

## What it touches

- Keys go through a Wayland virtual keyboard; accents and emoji through `wtype`. Both type into the focused window.
- Recent emoji and skin tones are saved in `~/.local/state/omarchy-deck-keyboard/state.json`. Nothing else is written, and no configuration is changed.
- No network access. Nothing you type is stored or logged, except the recent emoji above.
- It closes when the session locks.

The keys follow the US layout. Dependencies all ship with Omarchy: Python 3, `wtype`, `xkbcli`, Noto Sans, Noto Color Emoji and JetBrainsMono Nerd Font. If Steam is installed, its typing sound is played from there; otherwise typing is silent.

## Remove

```bash
omarchy plugin remove io.github.eliasvdv.deck-keyboard
rm -r ~/.local/state/omarchy-deck-keyboard
```

Take out the key binding you added as well.

## Development

```bash
python3 -B tests/test_keyboard.py
omarchy plugin validate .
```

`helper/keyboard.py` holds all layout and typing rules and has no input or output, so it can be tested without a controller. `ui/` only paints what the helper sends. `tools/build_emoji.py` rebuilds the emoji table from Unicode's `emoji-test.txt`.

## Credits and license

[MIT](LICENSE). Controller reading, virtual keyboard output and haptics are adapted from [Omarchy Steam Controller](https://github.com/rblalock/omarchy-steam-controller) (MIT). The emoji list is derived from [Unicode data files](https://www.unicode.org/license.txt), © 2024 Unicode, Inc.

The layout, sizes, colors and controls are modelled on the Steam Deck's keyboard. No Valve artwork, fonts, sounds or code are included. This project is not affiliated with or endorsed by Valve; Steam and Steam Deck are trademarks of Valve Corporation.
