"""Cover lines, in the style of the printed covers:

    INSIDE
    ANOTHER SHIELD TRIUMPH                  <- history feature headline (draft)
    A LOOK BACK TO THE 1996 ABERDEENSHIRE SHIELD
    (your own feature headlines)
    BROCH ICONS
    BRIAN SIM
    MATCH ACTION / PREVIEWS / SEASON SPOTLIGHT
    + REGULAR COLUMNISTS
    MICHAEL MURRAY / MARK COWIE / ...
"""
from __future__ import annotations

from datetime import date
from typing import Any

DEFAULT_COLUMNISTS = ["MICHAEL MURRAY", "MARK COWIE", "KIERAN SIMPSON", "MATTHEW WEST", "MICHAEL McLEAN"]
DEFAULT_FIXED = ["MATCH ACTION", "PREVIEWS", "SEASON SPOTLIGHT"]


def history_lines(f: dict[str, Any] | None) -> tuple[str, str]:
    """('HIGHLAND LEAGUE CUP TRIUMPH', 'A LOOK BACK TO THE 2006 HIGHLAND LEAGUE CUP FINAL')."""
    if not f:
        return "", ""
    comp = f["competition"]
    base = comp[: -len(" final")] if comp.lower().endswith(" final") else comp.split("(")[0].strip()
    year = date.fromisoformat(f["match_date"]).year if f.get("match_date") else ""
    short = base if len(base) <= 22 else " ".join(base.split()[-2:])  # "Aberdeenshire Charity Cup" -> "Charity Cup"
    headline = f"{short} triumph"
    return headline.upper(), f"A look back to the {year} {base} final".upper().replace("  ", " ")


def cover_lines(issue: int, month_label: str, history: dict[str, Any] | None, icon_name: str,
                config: dict[str, Any]) -> list[tuple[str, str]]:
    """(label, text) rows for the Cover sheet."""
    head, sub = history_lines(history)
    rows = [("Issue", str(issue)), ("Month", month_label), ("", ""), ("", "INSIDE")]
    if head:
        rows += [("History headline (draft)", head), ("History sub-line", sub)]
    rows += [("Your features", "(headline and sub-line for each of your own features)")]
    rows += [("Broch Icons", "BROCH ICONS"), ("Icon", icon_name.upper() if icon_name else "(comment `icon <number>`)")]
    for line in config.get("cover_fixed", DEFAULT_FIXED):
        rows.append(("", line))
    rows.append(("", "+ REGULAR COLUMNISTS"))
    for name in config.get("cover_columnists", DEFAULT_COLUMNISTS):
        rows.append(("Columnist", name))
    return rows


def issue_row(issue: int, month_label: str, cover_img: str, history: dict[str, Any] | None,
              icon_name: str) -> dict[str, Any]:
    head, sub = history_lines(history)
    row = {"issue_no": issue, "month_label": month_label, "cover_img": cover_img}
    lines = [(head, sub), ("", ""), ("BROCH ICONS", icon_name.upper() if icon_name else "")]
    for i, (h, s) in enumerate(lines, 1):
        row[f"cover_line{i}"], row[f"cover_sub{i}"] = h, s
    return row


ISSUE_FIELDS = ["issue_no", "month_label", "cover_img"] + [f"cover_{k}{i}" for i in range(1, 6)
                                                            for k in ("line", "sub")] + ["cover_star_caption"]
