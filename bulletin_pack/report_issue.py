"""Handle a `report` issue: find the match, fact-check the text, save it for the pack.

The issue gives the match date in its title or on the first line of its body, in any of
these forms: 2026-12-05, 5/12/2026, 5/12/26, 5th December 2026, Saturday 5th December.
The rest of the body is the report.

    python bulletin_pack/report_issue.py --event "$GITHUB_EVENT_PATH"
    python bulletin_pack/report_issue.py --title "5/12/26" --body-file report.txt   # local test

Writes reports/<date>.txt and reports/<date>.json, and output/report_comment.md for the
workflow to post. Sets `issue_to_rebuild` if a pack already covers the match.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build  # noqa: E402
import factcheck  # noqa: E402
import schedule  # noqa: E402
import thebroch  # noqa: E402

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def find_date(text: str, today: date) -> tuple[date | None, str]:
    """First match date in `text`, and the exact text that gave it."""
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0)
    m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})\b", text)
    if m:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        return date(y, int(m.group(2)), int(m.group(1))), m.group(0)
    m = re.search(r"\b(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+"
                  r"([A-Za-z]{3,9})(?:\s+(\d{4}))?\b", text)
    if m and MONTHS.get(m.group(2)[:3].lower()):
        month = MONTHS[m.group(2)[:3].lower()]
        year = int(m.group(3)) if m.group(3) else today.year
        d = date(year, month, int(m.group(1)))
        if not m.group(3) and d > today:
            d = date(year - 1, month, int(m.group(1)))
        return d, m.group(0)
    return None, ""


def split_issue(title: str, body: str, today: date) -> tuple[date | None, str]:
    """(match date, report text) from an issue's title and body."""
    body = (body or "").replace("\r\n", "\n").strip()
    d, _ = find_date(title or "", today)
    lines = body.split("\n")
    if lines:
        first_date, src = find_date(lines[0], today)
        rest = lines[0].replace(src, " ")
        if first_date and len(re.findall(r"[\w']+", rest)) <= 3:  # a date line, not prose
            d = d or first_date
            lines = lines[1:]
    if d is None:
        d, _ = find_date(body[:200], today)
    return d, "\n".join(lines).strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--event")
    ap.add_argument("--title", default="")
    ap.add_argument("--body-file")
    args = ap.parse_args(argv)

    title, body = args.title, ""
    if args.event:
        ev = json.loads(Path(args.event).read_text("utf-8"))
        title, body = ev["issue"]["title"], ev["issue"]["body"] or ""
    elif args.body_file:
        body = Path(args.body_file).read_text("utf-8")

    out = build.OUTPUT
    out.mkdir(parents=True, exist_ok=True)
    comment_path = out / "report_comment.md"
    today = build.uk_today()
    d, text = split_issue(title, body, today)
    if d is None:
        comment_path.write_text("I couldn't find the match date. Put it in the title or on the first line "
                                "of the body, for example `2026-12-05` or `5th December 2026`.", "utf-8")
        build.set_output(ok="false")
        return 0
    if not text:
        comment_path.write_text(f"Found the date {d.isoformat()}, but no report text below it.", "utf-8")
        build.set_output(ok="false")
        return 0

    rows = [r for r in schedule.first_team(thebroch.match_rows(d, d, "all")) if r["date"] == d.isoformat()]
    played = [r for r in rows if r["ffc"] is not None and r["url"]]
    if not played:
        comment_path.write_text(f"There's no first-team result on the club site for {d.isoformat()} yet. "
                                "Edit the issue once it's up and it'll be checked again.", "utf-8")
        build.set_output(ok="false")
        return 0
    row = played[0]
    config = build.load_json(build.CONFIG, {})
    match = build.match_record(row, thebroch.parse_match_page(thebroch.fetch(row["url"])), config)
    try:
        squad = [p["name"] for p in thebroch.scrape_season_stats(schedule.season_of(d))]
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: no squad list ({exc})")
        squad = []
    result = factcheck.check_report(text, match, squad)

    build.REPORTS.mkdir(parents=True, exist_ok=True)
    (build.REPORTS / f"{d.isoformat()}.txt").write_text(text + "\n", "utf-8")
    (build.REPORTS / f"{d.isoformat()}.json").write_text(json.dumps(result, indent=2) + "\n", "utf-8")

    comment = factcheck.format_comment(result, match)
    state = build.load_json(build.STATE, {"issues": []})
    covering = next((i for i in state["issues"] if not i.get("seed")
                     and i["after"] < d.isoformat() <= i["through"]), None)
    if covering:
        comment += f"\n\nSaved as the report for issue {covering['issue']}; its pack is being rebuilt."
    else:
        comment += "\n\nSaved; it goes into the pack on build day."
    comment_path.write_text(comment, "utf-8")
    print(comment)
    build.set_output(ok="true", match_date=d.isoformat(),
                     issue_to_rebuild=str(covering["issue"]) if covering else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
