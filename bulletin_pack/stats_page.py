"""The "For the Record" stats page, filled in on the Monday after each first-team match and emailed.

The template (static/for_the_record.png) is the page with only its headers. This draws the first
team's fixtures and results down the left, the Highland League table top right and goals and
appearances below it: Stem, a dotted line under every row, Fraserburgh's table row in red.

    python bulletin_pack/stats_page.py               # only on the Monday after a first-team match
    python bulletin_pack/stats_page.py --force       # make it now
    python bulletin_pack/stats_page.py --date 2026-12-21

Stem is a paid font, so it isn't kept in this (public) repo: the workflow copies it from the
"fonts" folder in the Bulletin's Google Drive folder into static/fonts. Without it the page is
drawn in Inter and the email says so.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bulletin_pack import schedule, style, thebroch  # noqa: E402
from bulletin_pack.workbook import SKIP, score_text, short_competition  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "static" / "for_the_record.png"
FONT_DIR = ROOT / "static" / "fonts"
OUT = ROOT / "output" / "stats_page"
RED = (255, 0, 0)
BLACK = (0, 0, 0)
PT = 43  # 9pt at this template's resolution (2850 px across an A4 page)

# Blank areas of the template, in pixels: (left, top, right, bottom)
FIXTURES_BOX = (95, 385, 1475, 3755)
TABLE_BOX = (1545, 395, 2755, 1615)
STATS_BOX = (1545, 1820, 2755, 3755)

FALLBACKS = {
    "regular": ["/usr/share/fonts/opentype/inter/Inter-Regular.otf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "bold": ["/usr/share/fonts/opentype/inter/Inter-Bold.otf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}


def find_font(weight: str) -> tuple[str, bool]:
    """(path, is_stem). Takes Stem from static/fonts when it's there."""
    if FONT_DIR.exists():
        files = sorted(p for p in FONT_DIR.iterdir() if p.suffix.lower() in (".otf", ".ttf")
                       and "stem" in p.name.lower() and "italic" not in p.name.lower())
        want = [p for p in files if ("bold" in p.name.lower()) == (weight == "bold")
                and not any(w in p.name.lower() for w in ("light", "thin", "medium", "black", "semi", "extra"))]
        if want or files:
            return str((want or files)[0]), True
    for p in FALLBACKS[weight]:
        if os.path.exists(p):
            return p, False
    raise FileNotFoundError("no font to draw the stats page with")


def due(rows: list[dict[str, Any]], today: date) -> list[dict[str, Any]]:
    """The first-team games played in the week up to yesterday, if today is a Monday."""
    if today.weekday() != 0:
        return []
    start = today - timedelta(days=6)
    return [r for r in schedule.first_team(rows)
            if r.get("ffc") is not None and start <= date.fromisoformat(r["date"]) < today]


def fixture_lines(rows: list[dict[str, Any]], names: dict[str, str]) -> list[list[str]]:
    out = []
    for r in rows:
        if r["team"] != "First Team" or r.get("status") in SKIP:
            continue
        d = date.fromisoformat(r["date"])
        out.append([f"{d:%a}", f"{d:%d/%m/%y}", r["opponent"], r["side"],
                    short_competition(r["competition"], names), score_text(r, "-")])
    return out


def row_size(box: tuple[int, int, int, int], rows: int) -> int:
    h = min((box[3] - box[1]) / max(rows, 1), PT * 1.75)
    return int(min(PT, h * 0.62))


class Grid:
    """Rows of cells in a box: cols are (share of the width, 'l' or 'c')."""

    def __init__(self, draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], cols: list[tuple[float, str]],
                 rows: int, fonts: dict[str, str], size: int = 0) -> None:
        self.d, self.box, self.n = draw, box, rows
        x0, y0, x1, y1 = box
        self.h = min((y1 - y0) / max(rows, 1), PT * 1.75)
        size = size or row_size(box, rows)
        self.font = ImageFont.truetype(fonts["regular"], size)
        self.bold = ImageFont.truetype(fonts["bold"], size)
        total = sum(w for w, _ in cols)
        self.cols, x = [], float(x0)
        for w, a in cols:
            span = (x1 - x0) * w / total
            self.cols.append((x, x + span, a))
            x += span

    def row(self, i: int, cells: list[Any], bold: bool = False, colour: tuple[int, int, int] = BLACK) -> None:
        x0, y0, x1, _ = self.box
        top = y0 + i * self.h
        base = top + self.h * 0.72  # text sits on a common baseline
        f = self.bold if bold else self.font
        for (a, b, al), v in zip(self.cols, cells):
            t = "" if v is None else str(v)
            if not t:
                continue
            w = self.d.textlength(t, font=f)
            while w > (b - a) - 8 and len(t) > 3:  # never run into the next column
                t = t[:-2] + "…"
                w = self.d.textlength(t, font=f)
            x = a + 4 if al == "l" else a + (b - a - w) / 2
            self.d.text((x, base), t, font=f, fill=colour, anchor="ls")
        y = int(top + self.h - 2)
        for x in range(int(x0), int(x1), 9):  # dotted rule under the row
            self.d.rectangle([x, y, x + 3, y + 2], fill=BLACK)


def render(rows: list[dict[str, Any]], table: list[dict[str, Any]], players: list[dict[str, Any]],
           names: dict[str, str], out_dir: Path) -> tuple[Path, Path, bool]:
    fonts, stem = {}, True
    for w in ("regular", "bold"):
        fonts[w], ok = find_font(w)
        stem = stem and ok
    im = Image.open(TEMPLATE).convert("RGB")
    d = ImageDraw.Draw(im)

    fx = fixture_lines(rows, names)
    # one type size for the whole page: whichever section is fullest sets it
    size = min(row_size(FIXTURES_BOX, len(fx)), row_size(TABLE_BOX, len(table) + 1),
               row_size(STATS_BOX, len(players) + 1))
    g = Grid(d, FIXTURES_BOX, [(0.9, "l"), (2.0, "l"), (4.3, "l"), (0.6, "c"), (6.0, "l"), (1.3, "c")],
             len(fx), fonts, size)
    for i, r in enumerate(fx):
        g.row(i, r)

    g = Grid(d, TABLE_BOX, [(0.9, "c"), (5.2, "l")] + [(1.0, "c")] * 4 + [(1.1, "c"), (1.1, "c")],
             len(table) + 1, fonts, size)
    g.row(0, ["", "", "P", "W", "D", "L", "GD", "Pts"], bold=True)
    for i, t in enumerate(table, 1):
        club = style.club_name(t["club"])
        g.row(i, [t["pos"], club, t["p"], t["w"], t["d"], t["l"], t["gd"], t["pts"]],
              colour=RED if club.lower() == "fraserburgh" else BLACK)

    g = Grid(d, STATS_BOX, [(4.4, "l"), (1.4, "c"), (1.4, "c"), (2.0, "c"), (1.4, "c")], len(players) + 1, fonts, size)
    g.row(0, ["Player", "Start", "Sub", "Total apps", "Goals"], bold=True)
    for i, p in enumerate(players, 1):
        g.row(i, [p["name"], p["start"], p["sub"], p["apps"], p["goals"] or ""])

    out_dir.mkdir(parents=True, exist_ok=True)
    png, pdf = out_dir / "For the Record.png", out_dir / "For the Record.pdf"
    im.save(png)
    im.save(pdf, resolution=im.width / (210 / 25.4))  # A4 wide
    return png, pdf, stem


def send(subject: str, body: str, files: list[Path]) -> str:
    """Email the page with the MAIL_* secrets. Gmail by default: MAIL_USERNAME is the Gmail address,
    MAIL_PASSWORD an app password for it, MAIL_TO who gets it (commas for more than one)."""
    import smtplib
    from email.message import EmailMessage
    user, password, to = (os.environ.get(k, "").strip() for k in ("MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_TO"))
    if not (user and password and to):
        return "not emailed: the MAIL_USERNAME, MAIL_PASSWORD and MAIL_TO secrets aren't all set"
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(body)
    for f in files:
        kind = ("application", "pdf") if f.suffix == ".pdf" else ("image", "png")
        msg.add_attachment(f.read_bytes(), maintype=kind[0], subtype=kind[1], filename=f.name)
    host = os.environ.get("MAIL_SERVER", "").strip() or "smtp.gmail.com"
    port = int(os.environ.get("MAIL_PORT", "").strip() or 465)
    with smtplib.SMTP_SSL(host, port, timeout=60) as smtp:
        smtp.login(user, password)
        smtp.send_message(msg)
    return f"emailed to {to}"


def set_output(**values: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            for k, v in values.items():
                f.write(f"{k}={v}\n")


def main(argv: list[str] | None = None) -> int:
    import json
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="run as if today were this date (YYYY-MM-DD)")
    ap.add_argument("--force", action="store_true", help="make the page even if it isn't the Monday after a match")
    ap.add_argument("--email", action="store_true", help="email it (needs the MAIL_* secrets)")
    args = ap.parse_args(argv)
    today = date.fromisoformat(args.date) if args.date else date.today()
    start, end = schedule.season_bounds(today)
    rows = thebroch.match_rows(start, end, "all")
    games = due(rows, today)
    if not games and not args.force:
        print(f"{today}: no first-team game last week (or not a Monday); no stats page.")
        set_output(made="false")
        return 0
    config = json.loads((ROOT / "config.json").read_text("utf-8"))
    table = thebroch.scrape_hfl_table()
    players = thebroch.scrape_season_stats(schedule.season_of(today))
    png, pdf, stem = render(rows, table, players, config.get("workbook_competitions", {}), OUT)
    last = games[-1] if games else max((r for r in schedule.first_team(rows) if r.get("ffc") is not None),
                                       key=lambda r: r["date"], default=None)
    result = (f"{last['opponent']} ({last['side']}) {last['ffc']}-{last['opp']} on "
              f"{style.long_date(date.fromisoformat(last['date']))}") if last else "no result yet"
    body = [f"The For the Record page, up to date after {result}.", "",
            f"{len(fixture_lines(rows, {}))} fixtures and results, {len(table)} clubs in the table, "
            f"{len(players)} players in goals & appearances."]
    if not stem:
        body += ["", "Stem wasn't found, so this one is drawn in Inter. Put the Stem font files in the "
                     "'fonts' folder of the Bulletin's Google Drive folder and later ones will use it."]
    print("\n".join(body))
    set_output(made="true")
    if args.email:
        status = send(f"For the Record – after {result}", "\n".join(body) + "\n", [pdf, png])
        print(status)
        if status.startswith("not emailed"):
            print(f"::warning::For the Record page {status}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
