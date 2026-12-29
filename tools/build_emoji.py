"""Rebuild data/emoji.json from Unicode's emoji-test.txt.

https://www.unicode.org/Public/emoji/16.0/emoji-test.txt
Usage: python3 tools/build_emoji.py emoji-test.txt
"""

import json
import sys
from pathlib import Path

TONES = "🏻🏼🏽🏾🏿"
GROUPS = [
    ("Smileys & Emotion", "People & Body"),
    ("Activities",),
    ("Animals & Nature",),
    ("Food & Drink",),
    ("Travel & Places",),
    ("Objects",),
    ("Symbols",),
    ("Flags",),
]


def plain(text):
    return "".join(c for c in text if c not in TONES and c != "\ufe0f")


groups, group = {}, None
for line in Path(sys.argv[1]).read_text().splitlines():
    if line.startswith("# group: "):
        group = groups.setdefault(line[9:], [])
    elif line and line[0] != "#" and "; fully-qualified" in line:
        group.append("".join(chr(int(c, 16)) for c in line.split(";")[0].split()))

emoji, starts = [], []
for names in GROUPS:
    starts.append(len(emoji))
    found = [text for name in names for text in groups[name]]
    tones = {}
    for text in found:
        used = {c for c in text if c in TONES}
        if len(used) == 1:
            tones.setdefault(plain(text), {})[used.pop()] = text
    for text in found:
        if not set(text) & set(TONES):
            variants = tones.get(plain(text), {})
            emoji.append([text, *(variants[t] for t in TONES)] if len(variants) == 5 else text)
out = Path(__file__).resolve().parent.parent / "data/emoji.json"
out.write_text(json.dumps({"emoji": emoji, "starts": starts}, ensure_ascii=False, separators=(",", ":")) + "\n")
print(len(emoji), "emoji,", sum(isinstance(e, list) for e in emoji), "with skin tones", starts)
