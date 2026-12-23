"""The fixtures workbook, laid out like the hand-kept 2026-7_Fixtures.ods, for copying and pasting.

Sheets:
  Cover             cover lines in the printed covers' style, for pasting
  Match Action      one block per game: score block, competition, date line, standfirst,
                    highlights link, report text, line-up, subs and goals
  First Team        day, date, opponent, H/A/N, competition, score ("-" if not played)
  First Team stats  player, starts, subs, total apps, goals (blank if none)
  Tables            Highland League from row 1, Under 21 from row 22, Under 18 from row 34 (or lower)
  Dev Teams         Under 21 and Under 18 games under month headings
  U21, U18          that team's fixtures and results in the First Team columns
  U21 stats, U18 stats  as First Team stats
  Round-up          draft Highland League round-up, the table with last period's positions, results
  History           the history feature's final, if one was picked
  Icon              the Broch Icons panel, if a player was chosen
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from odf.number import DateStyle, Day, Month, Text as NText, Year
from odf.opendocument import OpenDocumentSpreadsheet
from odf.style import (FontFace, ParagraphProperties, Style, TableCellProperties, TableColumnProperties,
                       TextProperties)
from odf.table import Table, TableCell, TableColumn, TableRow
from odf.text import P

import style

ROUNDS = {"1st round": "R1", "2nd round": "R2", "3rd round": "R3", "4th round": "R4", "5th round": "R5",
          "1st": "R1", "2nd": "R2", "3rd": "R3", "4th": "R4", "preliminary": "Prelim",
          "quarter-final": "QF", "quarter final": "QF", "semi-final": "SF", "semi final": "SF",
          "final": "Final", "league stage": ""}
SKIP = {"P-P", "A-A", "VOID"}


def short_competition(raw: str, names: dict[str, str]) -> str:
    """'Aberdeenshire Cup (1st Round)' -> 'Aberdeenshire Cup R1', as in the workbook."""
    if raw in names:
        return names[raw]
    m = re.match(r"^(.*?)\s*\((.*?)\)\s*$", raw)
    if not m:
        return raw
    base, stage = m.group(1), m.group(2).strip().lower()
    short = ROUNDS.get(stage, m.group(2))
    return f"{base} {short}".strip()


def dev_competition(row: dict[str, Any], names: dict[str, str]) -> str:
    prefix = "U21" if row["team"] == "Under 21s" else "U18"
    comp = short_competition(row["competition"], names)
    comp = comp.replace("SFA Youth Scottish Cup", "SFA Scottish Cup")
    return f"{prefix} {comp}"


def score_text(row: dict[str, Any], unplayed: str) -> str:
    if row.get("ffc") is None:
        return unplayed
    extra = " ".join(re.findall(r"\([^)]*\)", row.get("score_text", "")))
    return f"{row['ffc']}-{row['opp']}" + (f" {extra}" if extra else "")


FONT = "Stem"  # the magazine's font
FIXTURE_ALIGN = "lllclc"  # day, date, opponent, H/A (centred), competition, score (centred)
RED = "#ff0000"           # Fraserburgh's row in the league tables, as printed
STATS_ALIGN = "lcccc"     # player, then starts, subs, total and goals centred


class Book:
    """Cells in Stem 9pt, normal weight, as the hand-kept workbook. Sheets marked `lined` get the
    dotted line under every filled row, left-aligned or centred column by column."""

    def __init__(self, font: str = FONT) -> None:
        self.doc = OpenDocumentSpreadsheet()
        self.doc.fontfacedecls.addElement(FontFace(name=font, fontfamily=font, fontfamilygeneric="swiss",
                                                   fontpitch="variable"))
        # every cell uses the Default cell style, so setting its font sets the whole workbook's
        default = Style(name="Default", family="table-cell")
        default.addElement(TextProperties(fontname=font, fontnameasian=font, fontnamecomplex=font,
                                          fontsize="9pt", fontsizeasian="9pt", fontsizecomplex="9pt",
                                          fontweight="normal", fontweightasian="normal", fontweightcomplex="normal"))
        self.doc.styles.addElement(default)
        ds = DateStyle(name="ddmmyy")
        ds.addElement(Day(style="long"))
        ds.addElement(NText(text="/"))
        ds.addElement(Month(style="long"))
        ds.addElement(NText(text="/"))
        ds.addElement(Year())
        self.doc.automaticstyles.addElement(ds)
        self.cols: dict[str, Style] = {}
        self.cell_styles: dict[tuple, Style] = {}

    def col_style(self, width_cm: float) -> Style:
        key = f"col{int(width_cm * 10)}"
        if key not in self.cols:
            s = Style(name=key, family="table-column")
            s.addElement(TableColumnProperties(columnwidth=f"{width_cm}cm"))
            self.doc.automaticstyles.addElement(s)
            self.cols[key] = s
        return self.cols[key]

    def style(self, align: str = "l", bold: bool = False, lined: bool = False, is_date: bool = False,
              red: bool = False) -> Style:
        key = (align, bold, lined, is_date, red)
        if key not in self.cell_styles:
            kw = {"datastylename": "ddmmyy"} if is_date else {}
            st = Style(name=f"ce_{align}{'b' if bold else ''}{'l' if lined else ''}{'d' if is_date else ''}{'r' if red else ''}",
                       family="table-cell", parentstylename="Default", **kw)
            props = {"verticalalign": "middle"}
            if lined:
                props["borderbottom"] = "0.74pt dotted #000000"
            st.addElement(TableCellProperties(**props))
            st.addElement(ParagraphProperties(textalign="center" if align == "c" else "start"))
            if bold:
                st.addElement(TextProperties(fontweight="bold", fontweightasian="bold", fontweightcomplex="bold"))
            if red:
                st.addElement(TextProperties(color=RED))
            self.doc.automaticstyles.addElement(st)
            self.cell_styles[key] = st
        return self.cell_styles[key]

    def sheet(self, name: str, rows: list[list[Any]], widths: list[float], bold_rows: set[int] | None = None,
              align: str = "", lined: bool = False, red_rows: set[int] | None = None) -> None:
        """`align` gives each column 'l' (left) or 'c' (centred); `lined` puts the dotted line under
        every row that has something in it, across the full width of the sheet's columns."""
        t = Table(name=name)
        for w in widths:
            t.addElement(TableColumn(stylename=self.col_style(w)))
        for i, row in enumerate(rows):
            filled = any(v not in (None, "") for v in row)
            cells = list(row) + [""] * (len(widths) - len(row)) if (lined and filled) else list(row)
            tr = TableRow()
            for j, v in enumerate(cells):
                col_align = align[j] if j < len(align) else "l"
                tr.addElement(self.cell(v, self.style(col_align, bool(bold_rows and i in bold_rows),
                                                      lined and filled, isinstance(v, date),
                                                      bool(red_rows and i in red_rows))))
            t.addElement(tr)
        self.doc.spreadsheet.addElement(t)

    def cell(self, v: Any, st: Style) -> TableCell:
        if v is None or v == "":
            return TableCell(stylename=st)
        if isinstance(v, date):
            c = TableCell(valuetype="date", datevalue=v.isoformat(), stylename=st)
            c.addElement(P(text=f"{v:%d/%m/%y}"))
            return c
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            c = TableCell(valuetype="float", value=v, stylename=st)
            c.addElement(P(text=str(v)))
            return c
        c = TableCell(valuetype="string", stylename=st)
        c.addElement(P(text=str(v)))
        return c

    def save(self, path: str) -> None:
        self.doc.save(path)


def table_block(title: str, rows: list[dict[str, Any]], first_header: str = "") -> list[list[Any]]:
    out: list[list[Any]] = [[first_header, title, "P", "W", "D", "L", "GD", "Pts"]]
    for r in rows:
        out.append([r["pos"], style.club_name(r["club"]), r["p"], r["w"], r["d"], r["l"], r["gd"], r["pts"]])
    return out


def match_action_rows(games: list[dict[str, Any]]) -> tuple[list[list[Any]], set[int]]:
    """One block per game, from match.csv rows (after overrides) plus the report text.

    Label in column A, the thing to paste in column B (the score block spreads over B to E).
    """
    out: list[list[Any]] = []
    heads: set[int] = set()

    def listed(label: str, items: list[str]) -> None:
        # Heading on its own row in column B, then the items under it, ready to copy as one block.
        out.append(["", label])
        for item in items:
            out.append(["", item])

    for g in games:
        heads.add(len(out))
        out.append([g["heading"]])
        out.append(["Score block", g["home_team"], g["home_score"], g["away_score"], g["away_team"]])
        out.append(["Competition", g["competition"]])
        out.append(["Date", g["match_date"]])
        out.append(["Standfirst", g["standfirst"]])
        out.append(["Highlights", g.get("highlights_url") or "none found yet"])
        out.append(["Report", g.get("report") or "not in yet: open a report issue for this game"])
        listed("Line-up", [f"{p[0]} {p[1]}".strip() for p in g["starters"]])
        listed("Subs", [f"{p[0]} {p[1]}".strip() for p in g["subs"]])
        listed("Goals", [f"{m}’ {n}" if m else n for m, n in g["goals"]] or ["none"])
        captions = [c for c in g["captions"] if c]
        if captions:
            listed("Captions", captions)
        out.append([])
    return out, heads


def build_workbook(path: str, rows: list[dict[str, Any]], players: list[dict[str, Any]],
                   hfl: list[dict[str, Any]], u21: list[dict[str, Any]], u18: list[dict[str, Any]],
                   matches: list[dict[str, Any]], names: dict[str, str],
                   youth_stats: dict[str, list[dict[str, Any]]] | None = None,
                   history_feature: dict[str, Any] | None = None,
                   icon_detail: dict[str, Any] | None = None,
                   match_action: list[dict[str, Any]] | None = None,
                   roundup_detail: dict[str, Any] | None = None,
                   openers: list[str] | None = None,
                   cover_rows: list[tuple[str, str]] | None = None) -> None:
    book = Book()
    if cover_rows:
        book.sheet("Cover", [list(r) for r in cover_rows], [4.6, 14.0],
                   bold_rows={i for i, (_, t) in enumerate(cover_rows) if t == "INSIDE"})
    if match_action or openers:
        rows_ma, heads_ma = match_action_rows(match_action or [])
        if openers:
            top = [["Openers (drafts)"], ["Whole run", openers[0]]] + [["", o] for o in openers[1:]] + [[]]
            heads_ma = {0} | {h + len(top) for h in heads_ma}
            rows_ma = top + rows_ma
        book.sheet("Match Action", rows_ma, [3.0, 13.0, 1.2, 1.2, 6.0], bold_rows=heads_ma)

    def fixtures(team: str) -> list[list[Any]]:
        out: list[list[Any]] = [[], []]  # starts on row 3, as the hand-kept sheet
        for r in rows:
            if r["team"] != team or r.get("status") in SKIP:
                continue
            d = date.fromisoformat(r["date"])
            out.append([f"{d:%a}", d, r["opponent"], r["side"], short_competition(r["competition"], names),
                        score_text(r, "-")])
        return out

    def stats(people: list[dict[str, Any]]) -> list[list[Any]]:
        out: list[list[Any]] = [["Player", "Start", "Sub", "Total apps", "Goals"]]
        for p in people:
            out.append([p["name"], p["start"], p["sub"], p["apps"], p["goals"] or ""])
        return out

    fixture_widths = [1.2, 2.0, 4.6, 0.8, 5.6, 2.4]
    stats_widths = [4.4, 1.4, 1.4, 2.0, 1.4]
    book.sheet("First Team", fixtures("First Team"), fixture_widths, align=FIXTURE_ALIGN, lined=True)
    book.sheet("First Team stats", stats(players), stats_widths, bold_rows={0}, align=STATS_ALIGN, lined=True)

    # Tables: Highland League at row 1, Under 21 from row 22 and Under 18 from row 34 as in the
    # hand-kept file, moved down if a table above is longer, always with a blank row between
    tables = table_block("", hfl)
    heads = {0}
    for title, rows_, at in (("Under 21", u21, 21), ("Under 18", u18, 33)):
        tables += [[]] * max(at - len(tables), 1)
        heads.add(len(tables))
        tables += table_block(title, rows_, "Pos")
    ours = {i for i, r in enumerate(tables) if len(r) > 1 and str(r[1]).strip().lower() == "fraserburgh"}
    book.sheet("Tables", tables, [1.0, 4.6, 1.0, 1.0, 1.0, 1.0, 1.2, 1.2], bold_rows=heads, align="clcccccc",
               lined=True, red_rows=ours)

    dev: list[list[Any]] = []
    heads = set()
    month = None
    for r in rows:
        if r["team"] not in ("Under 21s", "Under 18s") or r.get("status") in SKIP:
            continue
        d = date.fromisoformat(r["date"])
        if (d.year, d.month) != month:
            month = (d.year, d.month)
            heads.add(len(dev))
            dev.append([f"{d:%B}"])
        dev.append([f"{d:%a} {style.ordinal(d.day)}", r["opponent"], r["side"], dev_competition(r, names),
                    score_text(r, "")])
    book.sheet("Dev Teams", dev, [2.2, 4.6, 0.8, 6.0, 3.0], bold_rows=heads, align="llclc", lined=True)

    youth_stats = youth_stats or {}
    for team, short in (("Under 21s", "U21"), ("Under 18s", "U18")):
        book.sheet(short, fixtures(team), fixture_widths, align=FIXTURE_ALIGN, lined=True)
        book.sheet(f"{short} stats", stats(youth_stats.get(team, [])), stats_widths, bold_rows={0},
                   align=STATS_ALIGN, lined=True)

    if roundup_detail and (roundup_detail.get("text") or roundup_detail.get("games")):
        rd = roundup_detail
        before = {r["club"]: r["pos"] for r in rd.get("before", [])}
        rr: list[list[Any]] = [[f"Highland League round-up: {rd['period']} (draft)"], [rd.get("text", "")], [],
                               ["Table now", "", "P", "W", "D", "L", "GD", "Pts", "Was"]]
        heads = {0, 3}
        for t in rd.get("table", []):
            club = style.club_name(t["club"])
            rr.append([t["pos"], club, t["p"], t["w"], t["d"], t["l"], t["gd"], t["pts"],
                       before.get(club, "")])
        rr.append([])
        heads.add(len(rr))
        rr.append([f"League results, {rd['period']}"])
        day = ""
        for g in rd.get("games", []):
            d = date.fromisoformat(g["date"])
            label = f"{d:%a} {style.ordinal(d.day)} {d:%b}"
            rr.append([label if label != day else "", f"{g['home']} {g['hg']}-{g['ag']} {g['away']}"])
            day = label
        book.sheet("Round-up", rr, [2.6, 12.0, 1.0, 1.0, 1.0, 1.0, 1.2, 1.2, 1.2], bold_rows=heads)

    if history_feature:
        f = history_feature
        d = date.fromisoformat(f["match_date"]) if f["match_date"] else None
        hist: list[list[Any]] = [
            ["Season", f["season"]], ["Competition", f["competition"]],
            ["Date", f"{style.long_date(d)} {d.year}" if d else ""],
            ["Result", f"Fraserburgh {f['score']} {f['opponent']}"], ["Venue", f["venue"]],
            ["Scorers", f["scorers"]], ["Line-up", f["lineup_text"].replace("; ", ", ")],
            ["Subs used", f["subs_text"].replace("; ", ", ")], ["Manager", f["manager"]],
            ["Archive note", f["archive_note"]], ["Archive page", f["archive_url"]],
            ["Newspaper search", f["bna_search_url"]],
        ]
        book.sheet("History", hist, [3.4, 16.0], bold_rows=set())

    if icon_detail:
        import icon as icon_mod
        p = icon_detail["player"]
        rows_: list[list[Any]] = [[p["name"].upper()], ["Apps", p["apps"]], ["Goals", p["goals"]],
                                  ["Born", p["born"]], ["Signed", p["signed"]], ["Left", p["left"]], [],
                                  ["Honours"]]
        heads = {0, 7}
        for g in icon_detail["groups"]:
            rows_.append([g["competition"], ", ".join(icon_mod.season_short(x) for x in g["seasons"])])
        rows_ += [[]]
        heads.add(len(rows_))
        rows_.append(["Milestones"])
        rows_ += [[y, t] for y, t in icon_detail["milestones"]]
        book.sheet("Icon", rows_, [4.4, 14.0], bold_rows=heads)
    book.save(path)
