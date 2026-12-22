"""The Player & Staff Sponsors spread (Bellslea Bulletin pages 40-41), with the latest sponsors.

The template (static/sponsors_spread.png) is the spread as last laid out in Affinity. Each card's
sponsor panel is painted over and re-lettered from sponsors.json in FFC1910/broch-squad-sponsors,
in Montserrat ExtraBold capitals as on the page. Photos, names and the panels round them stay as
they are, so when the squad itself changes (a new card, or one to take out) the spread needs a new
export from Affinity: the email says when.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "static" / "sponsors_spread.png"
FONT = ROOT / "static" / "montserrat" / "Montserrat-ExtraBold.ttf"
SPONSORS_JSON = "https://raw.githubusercontent.com/FFC1910/broch-squad-sponsors/main/output/sponsors.json"
PANEL = (10, 10, 10)
# the magazine name and page numbers under the footer rule, cleared so the spread can be used anywhere
FOOTER_TEXT = [(100, 3815, 540, 3870), (5160, 3815, 5590, 3870)]
WHITE = (255, 255, 255)

# Player cards, in page order: the top-left corner of each card's red AWAY label
PLAYER_CARDS = [
    ("Joe Barbour", 98, 854), ("Will Sim", 640, 854), ("Bryan Hay", 1183, 854),
    ("Jamie Maclellan", 1727, 854), ("Kieran Simpson", 2270, 854),
    ("Aidan Sopel", 2956, 851), ("Matthew Mahoney", 3496, 851), ("Aaron Fraser", 4035, 851),
    ("Fraser Stewart", 4576, 851),
    ("Paul Young", 98, 1488), ("Callan Gray", 641, 1488), ("Willie West", 1183, 1488),
    ("Ryan Sargent", 1727, 1488), ("Liam Strachan", 2270, 1488),
    ("Scott Barbour", 98, 2121), ("Jake Garden", 640, 2121), ("Logan Watt", 1183, 2121),
    ("Fraser Mackie", 1727, 2121), ("Sean Butcher", 2270, 2121),
    ("Flynn McKay", 98, 2755), ("Alex Gibb", 641, 2755), ("Joshua Hawkins", 1183, 2755),
    ("Rodrigo Vitols", 1727, 2755), ("Liam Gordon", 2270, 2755),
    ("Ross Aitken", 98, 3388), ("Lewis Duncan", 641, 3388), ("Angus Robbie", 1183, 3388),
    ("Dylan Robertson", 1727, 3388), ("Alexander Johnston", 2270, 3388),
]
CARD_W, LABEL_W, ROW_H = 482, 102, 69  # card width, HOME/AWAY label width, height of each row

# Staff cards: (name, left, right, top and bottom of the area under the word SPONSOR)
STAFF_CARDS = [
    ("Mark Cowie", 2956, 3568, 1782, 1910), ("James Duthie", 3630, 4242, 1782, 1910),
    ("Alex Mair", 4305, 4917, 1782, 1910), ("Antony Sherlock", 4979, 5591, 1782, 1910),
    ("Derek Strachan", 2956, 3568, 2582, 2708), ("Edward Flinn", 3630, 4242, 2582, 2708),
    ("Sarah Robertson", 4305, 4917, 2582, 2708), ("Dr Gayle Noble", 4979, 5591, 2582, 2708),
]


def caps(text: str) -> str:
    """Capitals as printed, keeping Mc (MIKE McLEAN)."""
    return re.sub(r"\bMC(?=[A-Z])", "Mc", text.upper())


def key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def fit(draw: ImageDraw.ImageDraw, text: str, width: int, height: int, size: int, min_size: int
        ) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """One line at `size` if it fits, else two balanced lines, shrinking until it fits the box."""
    words = text.split()
    for s in range(size, min_size - 1, -1):
        f = ImageFont.truetype(str(FONT), s)
        if draw.textlength(text, font=f) <= width and s * 1.1 <= height:
            return [text], f
        if len(words) > 1 and s * 2.1 <= height:
            best = min(range(1, len(words)), key=lambda i: max(
                draw.textlength(" ".join(words[:i]), font=f), draw.textlength(" ".join(words[i:]), font=f)))
            lines = [" ".join(words[:best]), " ".join(words[best:])]
            if max(draw.textlength(ln, font=f) for ln in lines) <= width:
                return lines, f
    return [text], ImageFont.truetype(str(FONT), min_size)


def letter(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, size: int, min_size: int,
           pad: int = 12) -> None:
    x0, y0, x1, y1 = box
    draw.rectangle(box, fill=PANEL)
    lines, f = fit(draw, text, x1 - x0 - 2 * pad, y1 - y0 - 4, size, min_size)
    gap = f.size * 1.02
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for i, ln in enumerate(lines):
        y = cy + (i - (len(lines) - 1) / 2) * gap
        draw.text((cx, y), ln, font=f, fill=WHITE, anchor="mm")


def render(data: dict[str, Any], out_dir: Path) -> tuple[Path, list[str]]:
    """Returns the spread and notes on any squad differences between the data and the cards."""
    im = Image.open(TEMPLATE).convert("RGB")
    d = ImageDraw.Draw(im)
    for box in FOOTER_TEXT:
        d.rectangle(box, fill=WHITE)
    notes: list[str] = []
    players = {key(p["name"]): p for p in data.get("players", [])}
    staff = {key(p["name"]): p for p in data.get("staff", [])}

    for name, ax, ay in PLAYER_CARDS:
        p = players.pop(key(name), None)
        if p is None:
            notes.append(f"{name} has a card on the spread but isn't in the sponsors list (left the club?): "
                         "the card still shows the old sponsors.")
            continue
        right = ax + CARD_W - 2
        for label_top, value in ((ay - ROW_H - 1, p.get("home")), (ay, p.get("away"))):
            letter(d, (ax + LABEL_W, label_top + 1, right, label_top + ROW_H - 1),
                   caps(value or "Available"), 31, 18)
    for name, x0, x1, y0, y1 in STAFF_CARDS:
        s = staff.pop(key(name), None)
        if s is None:
            notes.append(f"{name} has a card on the spread but isn't in the sponsors list: card left as it was.")
            continue
        letter(d, (x0 + 4, y0, x1 - 4, y1), caps(s.get("sponsor") or "Available"), 46, 24, pad=24)
    for p in players.values():
        notes.append(f"{p['name']} is in the sponsors list but has no card on the spread: add one in Affinity "
                     "and send a new export of the spread.")
    for s in staff.values():
        notes.append(f"{s['name']} (staff) is in the sponsors list but has no card on the spread.")

    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / "Player and Staff Sponsors.png"
    im.save(png)
    im.save(png.with_suffix(".pdf"), resolution=im.width / (420 / 25.4))  # two A4 pages wide
    return png, notes


if __name__ == "__main__":
    import json
    import sys
    import requests
    src = sys.argv[1] if len(sys.argv) > 1 else SPONSORS_JSON
    data = json.loads(Path(src).read_text("utf-8")) if Path(src).exists() else requests.get(src, timeout=60).json()
    png, notes = render(data, ROOT / "output" / "stats_page")
    print(png)
    print("\n".join(notes) or "Every card matched.")
