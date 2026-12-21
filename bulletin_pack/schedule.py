"""When each pack is built.

The magazine comes out on the Thursday of the week after the month's last first-team
match. Weeks run Monday to Sunday; the pack is built on the Monday of that week.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

SKIP_STATUSES = {"P-P", "A-A", "VOID"}


def season_of(d: date) -> str:
    """Season label as the club site writes it: 2026-2027 (seasons start on 1 June)."""
    start = d.year if d.month >= 6 else d.year - 1
    return f"{start}-{start + 1}"


def season_bounds(d: date) -> tuple[date, date]:
    start = d.year if d.month >= 6 else d.year - 1
    return date(start, 6, 1), date(start + 1, 5, 31)


def magazine_season(season: str) -> str:
    """'2026-2027' -> '2026/27'."""
    a, b = season.split("-")
    return f"{a}/{b[-2:]}"


def build_day_after(match_day: date) -> date:
    """Monday of the week after the match."""
    return match_day + timedelta(days=7 - match_day.weekday())


def publish_day(build_day: date) -> date:
    return build_day + timedelta(days=3)


def first_team(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["team"] == "First Team" and r.get("status") not in SKIP_STATUSES]


def last_match_of_month(rows: list[dict[str, Any]], year: int, month: int) -> date | None:
    days = [date.fromisoformat(r["date"]) for r in first_team(rows)]
    days = [d for d in days if d.year == year and d.month == month]
    return max(days) if days else None


def month_after(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def due_month(rows: list[dict[str, Any]], today: date) -> tuple[int, int, date] | None:
    """(year, month, last match) if that month's pack is due on `today`.

    Due from build day up to the day before publication, so a missed scheduled run is
    caught up the next morning (the builder skips months that are already built). Only
    this month and the previous one can be due.
    """
    prev = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    for year, month in (prev, (today.year, today.month)):
        last = last_match_of_month(rows, year, month)
        if last and build_day_after(last) <= today < publish_day(build_day_after(last)):
            return year, month, last
    return None


def upcoming(rows: list[dict[str, Any]], today: date, months: int = 3) -> list[dict[str, Any]]:
    """The next few build and publication days, for the run summary."""
    out = []
    y, m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    for _ in range(months + 1):
        last = last_match_of_month(rows, y, m)
        if last and build_day_after(last) >= today:
            b = build_day_after(last)
            out.append({"month": f"{y}-{m:02d}", "last_match": last.isoformat(),
                        "build": b.isoformat(), "publish": publish_day(b).isoformat()})
        y, m = month_after(y, m)
    return out
