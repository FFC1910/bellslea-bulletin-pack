"""Build the Bellslea Bulletin data pack.

    python bulletin_pack/build.py                 # daily run: builds only on build day
    python bulletin_pack/build.py --date 2026-12-21 --dry-run   # as if it were that day, no state change
    python bulletin_pack/build.py --issue 36      # rebuild an issue already built
    python bulletin_pack/build.py --force         # build the latest due month now

The pack goes to output/bulletin-<issue>-datapack/ and output/bulletin-<issue>-datapack.zip.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import time
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import archive_http  # noqa: E402
import bbc  # noqa: E402
import cover  # noqa: E402
import covers  # noqa: E402
import external  # noqa: E402
import factcheck  # noqa: E402
import history  # noqa: E402
import icon  # noqa: E402
import lineups  # noqa: E402
import roundup  # noqa: E402
import schedule  # noqa: E402
import style  # noqa: E402
import thebroch  # noqa: E402
import workbook  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
STATE = ROOT / "data" / "state.json"
REPORTS = ROOT / "reports"
OVERRIDES = ROOT / "overrides"
STATIC = ROOT / "static"
HISTORY_USED = STATIC / "history_used.csv"
HIGHLIGHTS = ROOT / "data" / "highlights.json"
HFL_RESULTS = ROOT / "data" / "hfl_results.json"
OUTPUT = ROOT / "output"

MAX_STARTERS, MAX_SUBS, MAX_GOALS, MAX_PHOTOS = 11, 9, 10, 4
MAX_FIXTURES, MAX_TABLE, MAX_PLAYERS = 60, 18, 45


def load_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def uk_today() -> date:
    return datetime.now(ZoneInfo("Europe/London")).date()


# ----- data ---------------------------------------------------------------------------
def season_rows(day: date) -> list[dict[str, Any]]:
    start, end = schedule.season_bounds(day)
    return thebroch.match_rows(start, end, "all")


def match_record(row: dict[str, Any], page: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """One first-team game, from the list row plus its result page."""
    side = row["side"]
    ffc, opp = row["ffc"], row["opp"]
    home_team = page["home_team"] or (style.BROCH if side != "A" else row["opponent"])
    away_team = page["away_team"] or (row["opponent"] if side != "A" else style.BROCH)
    home_score = page["home_score"] if page["home_score"] is not None else (ffc if side != "A" else opp)
    away_score = page["away_score"] if page["away_score"] is not None else (opp if side != "A" else ffc)
    extra = " ".join(re.findall(r"\(([^)]*)\)", row["score_text"])) or (
        "aet" if re.search(r"\baet\b", row["score_text"], re.I) else "")
    rec = {
        "date": row["date"], "opponent": row["opponent"], "side": side,
        "venue": page["venue"] or row["venue"], "competition": page["competition"] or row["competition"],
        "ffc": ffc, "opp": opp, "extra": extra.upper(),
        "home_team": home_team, "away_team": away_team, "home_score": home_score, "away_score": away_score,
        "half_time": page["half_time"], "starters": page["starters"], "subs": page["subs"],
        "goals": page["goals"], "url": row["url"],
    }
    rec["competition_label"] = style.competition_label(rec["competition"], config["competition_names"])
    return rec


def report_for(match_day: str) -> tuple[str, dict[str, Any] | None]:
    text_path = REPORTS / f"{match_day}.txt"
    check_path = REPORTS / f"{match_day}.json"
    text = text_path.read_text("utf-8").strip() if text_path.exists() else ""
    return text, load_json(check_path, None)


# ----- CSV writing --------------------------------------------------------------------
def win_path(config: dict[str, Any], *parts: str) -> str:
    return "\\".join([config["pack_dir_windows"].rstrip("\\"), *parts])


def write_csv(path: Path, header: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in header})


def match_header() -> list[str]:
    h = ["n", "home_team", "home_score", "away_team", "away_score", "competition", "match_date", "standfirst"]
    h += [f"start{i}_{f}" for i in range(1, MAX_STARTERS + 1) for f in ("no", "name")]
    h += [f"sub{i}_{f}" for i in range(1, MAX_SUBS + 1) for f in ("no", "name")]
    h += [f"goal{i}_{f}" for i in range(1, MAX_GOALS + 1) for f in ("min", "name")]
    h += [f"photo{i}_{f}" for i in range(1, MAX_PHOTOS + 1) for f in ("img", "caption")]
    h += ["highlights_url", "highlights_thumb_img"]
    return h


def match_row(n: int, m: dict[str, Any], config: dict[str, Any], highlights: dict[str, str] | None,
              thumb_saved: bool) -> dict[str, Any]:
    d = date.fromisoformat(m["date"])
    row: dict[str, Any] = {
        "n": n, "home_team": style.club_name(m["home_team"]).upper(), "home_score": m["home_score"],
        "away_team": style.club_name(m["away_team"]).upper(), "away_score": m["away_score"],
        "competition": m["competition_label"], "match_date": style.score_block_date(d),
        "standfirst": style.standfirst(m),
    }
    for i, p in enumerate(m["starters"][:MAX_STARTERS], 1):
        row[f"start{i}_no"], row[f"start{i}_name"] = p["no"], p["name"]
    for i, p in enumerate(m["subs"][:MAX_SUBS], 1):
        row[f"sub{i}_no"], row[f"sub{i}_name"] = p["no"], p["name"]
    for i, g in enumerate(m["goals"][:MAX_GOALS], 1):
        row[f"goal{i}_min"], row[f"goal{i}_name"] = (f"{g['minute']}'" if g["minute"] else ""), g["name"]
    for i in range(1, MAX_PHOTOS + 1):
        row[f"photo{i}_img"] = win_path(config, "photos", f"match_{n}_{i}.jpg")
    if highlights:
        row["highlights_url"] = highlights["url"]
        if thumb_saved:
            row["highlights_thumb_img"] = win_path(config, "photos", f"match_{n}_hl.jpg")
    return row


def table_fields(table: list[dict[str, Any]]) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for i, t in enumerate(table[:MAX_TABLE], 1):
        row.update({f"lt{i}_pos": t["pos"], f"lt{i}_team": style.club_name(t["club"]), f"lt{i}_p": t["p"],
                    f"lt{i}_w": t["w"], f"lt{i}_d": t["d"], f"lt{i}_l": t["l"], f"lt{i}_gd": t["gd"],
                    f"lt{i}_pts": t["pts"], f"lt{i}_is_broch": "1" if style.is_broch(t["club"]) else ""})
    return row


def table_header() -> list[str]:
    return [f"lt{i}_{f}" for i in range(1, MAX_TABLE + 1)
            for f in ("pos", "team", "p", "w", "d", "l", "gd", "pts", "is_broch")]


def record_header() -> list[str]:
    h = ["season"]
    h += [f"fx{i}_{f}" for i in range(1, MAX_FIXTURES + 1)
          for f in ("day", "date", "opponent", "venue", "comp", "score")]
    h += table_header()
    h += [f"pl{i}_{f}" for i in range(1, MAX_PLAYERS + 1) for f in ("name", "start", "sub", "apps", "goals")]
    return h


def fixture_score(r: dict[str, Any]) -> str:
    if r["ffc"] is not None:
        return f"{r['ffc']}-{r['opp']}"
    return r.get("status") or ""


def record_row(season: str, fixtures: list[dict[str, Any]], table: list[dict[str, Any]],
               players: list[dict[str, Any]]) -> dict[str, Any]:
    row: dict[str, Any] = {"season": schedule.magazine_season(season)}
    for i, r in enumerate(fixtures[:MAX_FIXTURES], 1):
        d = date.fromisoformat(r["date"])
        row.update({f"fx{i}_day": f"{d:%a}", f"fx{i}_date": f"{d:%d/%m/%y}", f"fx{i}_opponent": r["opponent"],
                    f"fx{i}_venue": r["side"], f"fx{i}_comp": r["competition"], f"fx{i}_score": fixture_score(r)})
    row.update(table_fields(table))
    for i, p in enumerate(players[:MAX_PLAYERS], 1):
        row.update({f"pl{i}_name": p["name"], f"pl{i}_start": p["start"], f"pl{i}_sub": p["sub"],
                    f"pl{i}_apps": p["apps"], f"pl{i}_goals": p["goals"]})
    return row


def period_name(first: str, through: str) -> str:
    """'December', or 'December and January' when a pack covers two months (from its first game)."""
    end = date.fromisoformat(through)
    try:
        start = date.fromisoformat(first)
    except ValueError:
        start = end
    months: list[str] = []
    d = date(start.year, start.month, 1)
    while d <= end:
        months.append(f"{d:%B}")
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    if not months:
        return f"{end:%B}"
    return months[0] if len(months) == 1 else ", ".join(months[:-1]) + " and " + months[-1]


def match_action_games(pack: Path) -> list[dict[str, Any]]:
    """The Match Action blocks for the workbook, read back from match.csv and text/."""
    with (pack / "match.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    games = []
    for r in rows:
        n = r["n"]
        report = pack / "text" / f"match_{n}_report.txt"
        games.append({
            "heading": f"{n}. {r['home_team'].title()} {r['home_score']}-{r['away_score']} {r['away_team'].title()}",
            "home_team": r["home_team"], "home_score": int(r["home_score"]) if r["home_score"].isdigit() else r["home_score"],
            "away_score": int(r["away_score"]) if r["away_score"].isdigit() else r["away_score"],
            "away_team": r["away_team"], "competition": r["competition"], "match_date": r["match_date"],
            "standfirst": r["standfirst"], "highlights_url": r.get("highlights_url", ""),
            "report": report.read_text("utf-8").strip() if report.exists() else "",
            "starters": [(r[f"start{i}_no"], r[f"start{i}_name"]) for i in range(1, MAX_STARTERS + 1)
                         if r.get(f"start{i}_name")],
            "subs": [(r[f"sub{i}_no"], r[f"sub{i}_name"]) for i in range(1, MAX_SUBS + 1) if r.get(f"sub{i}_name")],
            "goals": [(r[f"goal{i}_min"].rstrip("'’"), r[f"goal{i}_name"]) for i in range(1, MAX_GOALS + 1)
                      if r.get(f"goal{i}_name")],
            "captions": [r.get(f"photo{i}_caption", "") for i in range(1, MAX_PHOTOS + 1)],
        })
    return games


def apply_overrides(pack: Path, issue: int) -> list[str]:
    """Copy overrides/<issue>/ over the pack; fields.csv changes single CSV cells."""
    src = OVERRIDES / str(issue)
    applied: list[str] = []
    if not src.exists():
        return applied
    for f in sorted(src.rglob("*")):
        rel = f.relative_to(src)
        if f.is_dir() or rel.as_posix() in ("fields.csv", "README.md") or f.name == ".gitkeep":
            continue
        dest = pack / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        applied.append(rel.as_posix())
    fields = src / "fields.csv"
    if fields.exists():
        with fields.open(encoding="utf-8") as fh:
            changes = list(csv.DictReader(fh))
        for ch in changes:
            target = pack / ch["file"]
            if not target.exists():
                print(f"Warning: override for missing file {ch['file']}")
                continue
            with target.open(encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                header, rows = list(reader.fieldnames or []), list(reader)
            if ch["field"] not in header:
                print(f"Warning: {ch['file']} has no field {ch['field']}")
                continue
            for r in rows:
                if str(r.get("n", "1")) == str(ch.get("n") or "1") or "n" not in header:
                    r[ch["field"]] = ch["value"]
            with target.open("w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=header)
                w.writeheader()
                w.writerows(rows)
            applied.append(f"{ch['file']} n={ch.get('n') or '1'} {ch['field']}")
    return applied


# ----- archive pages (thebrocharchive.co.uk) -------------------------------------------
_ARCHIVE_CACHE: dict[str, bytes] = {}


ARCHIVE_RETRY_WAITS = (60, 180)  # seconds; the archive's bot check sometimes clears after a pause


def archive_page(url: str, offline: dict[str, Any]) -> str:
    if url in offline:
        return offline[url]
    if offline:  # a test run: never go to the live archive
        raise archive_http.ArchiveFetchError(f"not in the saved pages: {url}")
    if url not in _ARCHIVE_CACHE:
        waits = list(ARCHIVE_RETRY_WAITS) if not offline else []
        while True:
            try:
                _ARCHIVE_CACHE[url] = archive_http.fetch(url)
                break
            except archive_http.ArchiveFetchError as exc:
                if not waits or "bot check" not in str(exc):
                    raise
                wait = waits.pop(0)
                print(f"The archive showed a bot check; trying again in {wait} seconds.", flush=True)
                time.sleep(wait)
    return _ARCHIVE_CACHE[url].decode("utf-8", "ignore")


# ----- history feature ----------------------------------------------------------------
def pick_history(plan: dict[str, Any], config: dict[str, Any], pack: Path,
                 offline: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """The issue's history final: the one already chosen for it, or a new random pick."""
    h = plan.setdefault("history", {"match_id": "", "rerolls": 0, "rejected": []})
    used = history.load_used(HISTORY_USED)
    try:
        honours = offline["honours"] if "honours" in offline else archive_page(history.HONOURS_URL, offline)
        candidates = history.parse_honours(honours)
        pick = next((c for c in candidates if c["match_id"] == h["match_id"]), None)
        if pick is None:
            taken = {u["match_id"] for u in used if str(u.get("issue")) != str(plan["issue"])} | set(h["rejected"])
            pick = history.choose(candidates, taken, date.fromisoformat(plan["built"]),
                                  int(config.get("history_min_years", 10)), f"{plan['issue']}-{h['rerolls']}")
        if pick is None:
            return None, "Every cup final has been featured (or rejected); nothing left to pick."
        url = history.MATCH_URL.format(pick["match_id"])
        page_html = archive_page(url, offline)
        feature = history.feature(pick, history.parse_match(page_html))
        if not feature["lineup_text"] and not offline:  # show the markup in the log, to fix the reader
            i = page_html.find("Starting XI")
            print("No line-up read from the archive page; its markup there is:\n"
                  + page_html[max(0, i - 1500): i + 1500] if i >= 0 else "No 'Starting XI' on the page.")
    except Exception as exc:  # noqa: BLE001
        return None, (f"Couldn't pick the history final from the archive ({str(exc)[:150]}). "
                      "Comment `rebuild` on this issue to try again later.")
    h["match_id"] = pick["match_id"]
    feature["photo_img"] = ""
    if feature["photo_url"] and not offline:
        try:
            (pack / "photos" / "history.jpg").write_bytes(archive_http.fetch(feature["photo_url"]))
            feature["photo_img"] = win_path(config, "photos", "history.jpg")
        except Exception:  # noqa: BLE001
            pass
    plan["history_used_row"] = {"match_id": pick["match_id"], "season": pick["season"],
                                "competition": pick["competition"], "match_date": feature["match_date"],
                                "opponent": feature["opponent"], "issue": str(plan["issue"])}
    return feature, ""


def build_icon(plan: dict[str, Any], config: dict[str, Any], pack: Path,
               offline: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """The Broch Icons panel for the player chosen for this issue (plan['icon'])."""
    pid = str(plan.get("icon") or "").strip()
    if not pid:
        return None, None, ""
    try:
        player = icon.parse_player(archive_page(icon.PLAYER_URL.format(pid), offline))
        if not player["name"]:
            return None, None, f"Archive player {pid} has no profile; check the number."
        honours = history.parse_honours(offline["honours"] if "honours" in offline
                                        else archive_page(history.HONOURS_URL, offline))
        seasons = {h["match_id"]: h["season"] for h in honours}
        scorers: dict[str, list[str]] = {}
        for mid in icon.final_ids(player):
            try:
                scorers[mid] = icon.scorers_of(archive_page(history.MATCH_URL.format(mid), offline))
            except Exception:  # noqa: BLE001
                scorers[mid] = []
        groups, milestones = icon.honours_and_milestones(player, seasons, scorers)
    except Exception as exc:  # noqa: BLE001
        return None, None, (f"Couldn't read archive player {pid} ({str(exc)[:150]}). "
                            "Comment `rebuild` on this issue to try again later.")
    photo_img = ""
    if not offline:
        try:
            (pack / "photos" / "icon.jpg").write_bytes(archive_http.fetch(f"{history.ARCHIVE}images/players/{pid}.jpg"))
            photo_img = win_path(config, "photos", "icon.jpg")
        except Exception:  # noqa: BLE001
            pass
    record = icon.icon_record(pid, player, groups, milestones, photo_img)
    detail = {"player": player, "groups": groups, "milestones": milestones, "url": icon.PLAYER_URL.format(pid)}
    return record, detail, ""


def record_history(plan: dict[str, Any]) -> None:
    """Put this issue's pick in static/history_used.csv (replacing an earlier pick for it)."""
    row = plan.get("history_used_row")
    if not row:
        return
    used = [u for u in history.load_used(HISTORY_USED) if str(u.get("issue")) != str(plan["issue"])]
    used.append(row)
    history.save_used(HISTORY_USED, used)


# ----- the pack -----------------------------------------------------------------------
def checklist(issue: int, plan: dict[str, Any], matches: list[dict[str, Any]], extras: list[dict[str, Any]],
              config: dict[str, Any], notes: list[str], overrides: list[str]) -> str:
    L = [f"# Bellslea Bulletin {issue} ({plan['month_label'].title()}): data pack checklist", "",
         f"Built {plan['built']} for publication on {style.long_date(date.fromisoformat(plan['publish']))}. "
         f"Covers first-team games from {style.long_date(date.fromisoformat(matches[0]['date']))} "
         f"to {style.long_date(date.fromisoformat(plan['through']))}." if matches else "No first-team games.",
         ""]
    if notes:
        L += ["## Warnings", ""] + [f"- {n}" for n in notes] + [""]
    L += ["## Match Action spreads", ""]
    for n, (m, x) in enumerate(zip(matches, extras), 1):
        d = date.fromisoformat(m["date"])
        title = (f"{style.club_name(m['home_team'])} {m['home_score']}-{m['away_score']} "
                 f"{style.club_name(m['away_team'])}")
        L += [f"### {n}. {title} ({style.long_date(d)}, {m['competition']})", ""]
        if x["report_words"]:
            mism = x["report_mismatches"]
            state = "no mismatches" if not mism else f"**{mism} mismatch{'es' if mism != 1 else ''}**, see the report issue"
            L.append(f"- [x] Report: `text/match_{n}_report.txt` ({x['report_words']} words, {state})")
        else:
            L.append(f"- [ ] **Report missing.** Paste your rewrite into a new issue labelled `report` "
                     f"with the date {d.isoformat()}, then re-run the pack.")
        pj = x["links"]["pj_found"]
        if pj:
            L += [f"  - P&J: [{a['title']}]({a['url']})" for a in pj]
        else:
            why = "the P&J site blocked the automatic check" if pj is None else "nothing found automatically"
            L.append(f"  - P&J ({why}): [Highland League page]({external.PJ_HIGHLAND_LEAGUE}) · "
                     f"[search for this match]({x['links']['pj_search']})")
        L.append(f"- [ ] Photos: save four picks as `photos/match_{n}_1.jpg` to `photos/match_{n}_4.jpg` "
                 f"([SmugMug]({config['smugmug_url']})) and write the captions")
        if x["highlights"]:
            L.append(f"- [x] Highlights: [{x['highlights']['title']}]({x['highlights']['url']})")
        else:
            L.append(f"- [ ] Highlights: none found on Nicky Cordiner's channel yet; it's checked daily, or add "
                     "`highlights_url` by override")
        flag = any("twice" in n or "not the" in n for n in m.get("lineup_notes", []))
        L.append(f"- [{' ' if flag else 'x'}] Line-up and numbers from {m.get('lineup_source', 'the club site')}"
                 + (": " + "; ".join(m["lineup_notes"]) if m.get("lineup_notes") else ""))
        L.append(f"- Standfirst (overwrite if you like): {style.standfirst(m)}")
        L.append(f"- Club site: {m['url']}")
        L.append("")
    f = plan.get("history_feature")
    L += ["## History feature", ""]
    if f:
        d = date.fromisoformat(f["match_date"]) if f["match_date"] else None
        L += [f"- [x] Picked: **{f['season']} {f['competition']}**, Fraserburgh {f['score']} {f['opponent']}"
              f"{', ' + f['venue'] if f['venue'] else ''}{', ' + style.long_date(d) + ' ' + str(d.year) if d else ''}",
              f"  - Archive: {f['archive_url']}",
              f"  - Line-up: {len([x for x in f['lineup_text'].split('; ') if x])} starters, "
              f"{len([x for x in f['subs_text'].split('; ') if x])} subs"
              + (f", manager {f['manager']}" if f.get("manager") else "")
              + ("; archive note included" if f.get("archive_note") else ""),
              f"- [ ] Report: [British Newspaper Archive search]({f['bna_search_url']}) "
              "(match day to three days after; copy the report under your subscription)",
              "- Not happy with it? Comment `reroll` on this issue and another final is picked.", ""]
    else:
        L += ["- [ ] No final picked; see the warnings.", ""]
    ic = plan.get("icon_detail")
    L += ["## Broch Icons", ""]
    if ic:
        p = ic["player"]
        L += [f"- [x] **{p['name']}**: {p['apps']} apps ({p['starts_subs']}), {p['goals']} goals, "
              f"{len(ic['groups'])} honours, {len(ic['milestones'])} milestones. Archive: {ic['url']}",
              "- [ ] Add by hand: testimonials and notable goals (not on the archive profile)"]
        if p["photo_licensed"]:
            L.append("- [ ] The archive marks his photo as licensed: check it may be reused in print")
        L += ["- To change player, comment `icon <archive number or player link>` on this issue.", ""]
    else:
        L += ["- [ ] No player chosen. Comment `icon <archive number or player link>` on this issue "
              "(for example `icon 729` for Marc Dickson) and the panel is filled in.", ""]
    L += ["## Drafts to edit", "",
          "- [ ] Cover lines: issue, month, history headline, Broch Icons and the regular blocks on the Cover "
          "sheet and `text/cover.txt`; add your own feature headlines",
          "- [ ] Openers: a line for the whole run and one per game, top of the Match Action sheet and "
          "`text/openers.txt`",
          "- [ ] Highland League round-up: draft paragraph, results and the table's movement on the Round-up "
          "sheet and `text/roundup.txt`", ""]
    got = plan.get("back_issues", [])
    L += ["## Back issues", "",
          (f"- [x] Covers of issues {', '.join(str(n) for n in got)} in `photos/back_issue_<n>.jpg` (newest first in "
           "`back_issues.csv`)" if len(got) == 3 else
           f"- [ ] Only {len(got)} of the 3 back-issue covers found; see the warnings"), ""]
    L += ["## Other pages", "",
          f"- [x] Fixtures workbook (`{plan['workbook']}`): Match Action blocks for each game, First Team, "
          "stats, tables, Dev Teams, U21 and U18 fixtures and stats, History and Icon, for copying and pasting",
          f"- [x] For the Record (`record.csv`): {plan['fixtures']} fixtures, {plan['players']} players, "
          f"league table as of {style.long_date(date.fromisoformat(plan['built']))}",
          f"- [x] Highland League round-up table (`league_table.csv`): {plan['table_title']}",
          "- [ ] Round-up text, cover, openers and the rest: by hand for now", ""]
    if overrides:
        L += ["## Overrides applied", ""] + [f"- {o}" for o in overrides] + [""]
    L += ["## In Affinity", "",
          "1. Unzip into the `datapack` folder beside `Magazine_MASTER.afpub`, replacing last issue's "
          "(skip if the Google Drive delivery is set up). Keep any photos you've already saved there.",
          "2. Open each template in `templates`, refresh its data source in the Data Merge Manager, and Generate.",
          "3. Copy the generated pages into this issue's copy of `Magazine_MASTER.afpub`.", "",
          "To change anything in the pack, commit to `overrides/" + str(issue) + "/`, then comment `rebuild` "
          "on this issue.", ""]
    return "\n".join(L)


def build(plan: dict[str, Any], rows: list[dict[str, Any]], config: dict[str, Any], out_root: Path,
          offline: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the pack described by `plan` (issue, month_label, after, through, built, publish)."""
    issue = plan["issue"]
    name = f"bulletin-{issue}-datapack"
    pack = out_root / name
    if pack.exists():
        shutil.rmtree(pack)
    for sub in ("text", "photos", "static"):
        (pack / sub).mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    offline = offline or {}

    games = [r for r in schedule.first_team(rows)
             if plan["after"] < r["date"] <= plan["through"] and r["ffc"] is not None]
    matches: list[dict[str, Any]] = []
    for r in games:
        if not r["url"]:
            notes.append(f"No result page for {r['date']} {r['opponent']}; its spread was left out.")
            continue
        html = offline.get(r["url"]) or thebroch.fetch(r["url"])
        m = match_record(r, thebroch.parse_match_page(html), config)
        m["lineup_source"], m["lineup_notes"] = "the club site", []
        try:
            posted = (offline.get(f"lineup:{r['date']}") if offline
                      else lineups.fetch_posted(r["date"], config.get("matchday_repo", "FFC1910/broch-matchday-bot")))
        except lineups.NoToken:
            posted = None
            token_note = ("Shirt numbers come from the club site because the MATCHDAY_LINEUPS_TOKEN secret isn't set "
                          "(see the README).")
            if token_note not in notes:
                notes.append(token_note)
        except Exception as exc:  # noqa: BLE001
            posted = None
            notes.append(f"Couldn't read the matchday bot's line-up for {r['date']} ({str(exc)[:120]}).")
        if posted:
            m, m["lineup_notes"] = lineups.merge(m, posted)
            m["lineup_source"] = f"the matchday graphic ({posted.get('source', 'matchday bot')})"
        dups = lineups.duplicate_numbers(m["starters"] + m["subs"])
        if dups:
            m["lineup_notes"].append(f"number{'s' if len(dups) > 1 else ''} {', '.join(dups)} "
                                     f"appear{'s' if len(dups) == 1 else ''} twice; check the shirt numbers")
        matches.append(m)
    unplayed = [r for r in schedule.first_team(rows) if plan["after"] < r["date"] <= plan["through"]
                and r["ffc"] is None]
    for r in unplayed:
        notes.append(f"{r['date']} {r['opponent']} has no result on the club site yet.")

    videos = offline["videos"] if "videos" in offline else load_json(HIGHLIGHTS, {}).get("videos", [])
    if plan.get("highlights_note"):
        notes.append(plan["highlights_note"])
    articles = offline.get("articles") if "articles" in offline else external.pj_articles()

    squad: list[str] = []
    try:
        players = offline["players"] if "players" in offline else thebroch.scrape_season_stats(
            schedule.season_of(date.fromisoformat(plan["through"])))
        squad = [p["name"] for p in players]
    except Exception as exc:  # noqa: BLE001
        players = []
        notes.append(f"Couldn't read appearances and goals ({str(exc)[:150]}); the record page has no player rows.")
    try:
        table = offline["table"] if "table" in offline else thebroch.scrape_hfl_table()
    except Exception as exc:  # noqa: BLE001
        table = []
        notes.append(f"Couldn't read the Highland League table ({str(exc)[:150]}).")

    youth: dict[str, list[dict[str, Any]]] = {}
    for key in ("u21", "u18"):
        try:
            youth[key] = offline[key] if key in offline else external.brochfax_table(key)
        except Exception as exc:  # noqa: BLE001
            youth[key] = []
            notes.append(f"Couldn't read the {key.upper()} table from Brochfax ({str(exc)[:150]}).")

    youth_stats: dict[str, list[dict[str, Any]]] = {}
    for team in ("Under 21s", "Under 18s"):
        try:
            youth_stats[team] = offline[team] if team in offline else thebroch.scrape_season_stats(
                schedule.season_of(date.fromisoformat(plan["through"])), team)
        except Exception as exc:  # noqa: BLE001
            youth_stats[team] = []
            notes.append(f"Couldn't read {team} appearances and goals ({str(exc)[:150]}).")

    feature, history_note = pick_history(plan, config, pack, offline)
    if history_note:
        notes.append(history_note)
    icon_row, icon_detail, icon_note = build_icon(plan, config, pack, offline)
    if icon_note:
        notes.append(icon_note)

    match_rows, extras = [], []
    taken_videos: set[str] = set()
    for n, m in enumerate(matches, 1):
        d = date.fromisoformat(m["date"])
        hl = external.find_highlights(videos, d, m["opponent"], int(config.get("highlights_days_after", 21)),
                                      skip=taken_videos)
        if hl:
            taken_videos.add(hl["url"])
        thumb = False
        if hl and hl.get("thumb") and not offline:
            thumb = external.download(hl["thumb"], str(pack / "photos" / f"match_{n}_hl.jpg"))
        match_rows.append(match_row(n, m, config, hl, thumb))
        text, _ = report_for(m["date"])
        result = None
        if text:
            (pack / "text" / f"match_{n}_report.txt").write_text(text + "\n", "utf-8")
            result = factcheck.check_report(text, m, squad)
        extras.append({"highlights": hl, "links": external.match_links(m, articles),
                       "report_words": result["words"] if result else 0,
                       "report_mismatches": result["mismatches"] if result else 0})
    write_csv(pack / "match.csv", match_header(), match_rows)

    through = date.fromisoformat(plan["through"])
    season = schedule.season_of(through)
    fixtures = [r for r in rows if r["team"] == "First Team"]
    write_csv(pack / "record.csv", record_header(), [record_row(season, fixtures, table, players)])
    title = f"LEAGUE TABLE: BEGINNING OF {plan['month_label'].split()[0]}"
    write_csv(pack / "league_table.csv", ["table_title"] + table_header(),
              [{"table_title": title, **table_fields(table)}])
    icon_name = icon_detail["player"]["name"] if icon_detail else ""
    write_csv(pack / "issue.csv", cover.ISSUE_FIELDS,
              [cover.issue_row(issue, plan["month_label"], win_path(config, "photos", "cover.jpg"), feature,
                               icon_name)])
    cover_rows = cover.cover_lines(issue, plan["month_label"], feature, icon_name, config)
    (pack / "text" / "cover.txt").write_text("\n".join(t for _, t in cover_rows if t) + "\n", "utf-8")
    season_short = f"{season[:4]}-{season[-1]}"  # 2026-2027 -> 2026-7, as the hand-kept file
    # League results: BBC Sport (with every team's scorers) first, the saved Highland League
    # site results if BBC can't be read.
    try:
        bbc_games = offline["bbc_games"] if "bbc_games" in offline else bbc.fetch_games(plan["after"], plan["through"])
    except Exception as exc:  # noqa: BLE001
        bbc_games = []
        notes.append(f"Couldn't read BBC Sport's Highland League results ({str(exc)[:120]}); the round-up uses "
                     "the Highland League site's and has no other teams' scorers.")
    if bbc_games:
        league = [g for g in bbc.to_results(bbc_games, roundup.LEAGUE) if g["competition"] == roundup.LEAGUE]
    else:
        league = roundup.league_games(offline["hfl_results"] if "hfl_results" in offline
                                      else load_json(HFL_RESULTS, {}), plan["after"], plan["through"])
    for m in matches:  # half-time score and the other side's goals, for the openers
        g = bbc.broch_game(bbc_games, m["date"])
        if g:
            home = "fraserburgh" in g["home"].lower()
            m["ht_us"], m["ht_them"] = (g["ht"] if home else g["ht"][::-1])
            m["opp_goals"] = g["away_goals" if home else "home_goals"]
    period = period_name(min([m["date"] for m in matches] + [g["date"] for g in league] + [plan["through"]]),
                         plan["through"])
    roundup_text = (roundup.draft_roundup(table, league, period, bbc.hat_tricks(league) if bbc_games else None)
                    if table and league else "")
    if not roundup_text:
        notes.append("No Highland League results saved for this period, so there's no round-up draft.")
    openers = roundup.opener_lines(matches, period)
    (pack / "text" / "roundup.txt").write_text(roundup_text + "\n", "utf-8")
    (pack / "text" / "openers.txt").write_text("\n\n".join(openers) + "\n", "utf-8")
    roundup_detail = {"text": roundup_text, "games": league, "table": table,
                      "before": roundup.table_before(table, league) if table else [], "period": period}

    # Back issues: the three previous covers, copied into the pack
    back, cover_notes = covers.back_issues(issue, STATIC / "covers",
                                           None if not offline else offline.get("drive_dir", ""),
                                           config.get("back_issues_skip", []))
    notes.extend(cover_notes)
    back_row: dict[str, Any] = {}
    for i, n in enumerate(back, 1):
        src = covers.cover_path(STATIC / "covers", n)
        back_row[f"cover{i}_issue"] = n
        if src.exists():
            shutil.copy2(src, pack / "photos" / f"back_issue_{n}.jpg")
            back_row[f"cover{i}_img"] = win_path(config, "photos", f"back_issue_{n}.jpg")
    write_csv(pack / "back_issues.csv", [f"cover{i}_{f}" for i in (1, 2, 3) for f in ("issue", "img")], [back_row])
    plan["back_issues"] = [n for n in back if covers.cover_path(STATIC / "covers", n).exists()]

    history_fields = ["match_date", "opponent", "side", "competition", "score", "venue", "scorers", "season",
                      "archive_url", "bna_search_url", "photo_img", "lineup_text", "subs_text", "manager",
                      "archive_note"]
    write_csv(pack / "history_match.csv", history_fields, [feature] if feature else [])
    write_csv(pack / "icon.csv", ["player_id", "player_name", "photo_img", "apps", "goals", "born", "signed", "left",
                                  "honours_text", "milestones_text"], [icon_row] if icon_row else [])
    if STATIC.exists():
        for f in STATIC.glob("*.csv"):  # (static/covers stays out: only the three above go in)
            shutil.copy2(f, pack / "static" / f.name)
    overrides = apply_overrides(pack, issue)
    # The workbook is made last, from the pack as it now stands, so overrides show up in it too.
    workbook.build_workbook(str(pack / f"{season_short}_Fixtures.ods"), rows, players, table,
                            youth["u21"], youth["u18"], matches, config.get("workbook_competitions", {}),
                            youth_stats, feature, icon_detail, match_action_games(pack), roundup_detail,
                            openers, cover_rows)

    plan = {**plan, "fixtures": min(len(fixtures), MAX_FIXTURES), "players": min(len(players), MAX_PLAYERS),
            "table_title": title, "matches": len(matches), "back_issues": plan.get("back_issues", []), "history_feature": feature, "icon_detail": icon_detail, "workbook": f"{season_short}_Fixtures.ods"}
    if len(fixtures) > MAX_FIXTURES:
        notes.append(f"{len(fixtures)} fixtures this season; only the first {MAX_FIXTURES} fit the record page.")
    if len(players) > MAX_PLAYERS:
        notes.append(f"{len(players)} players used; only {MAX_PLAYERS} fit the record page.")
    for m in matches:
        if len(m["subs"]) > MAX_SUBS:
            notes.append(f"{m['date']}: {len(m['subs'])} subs named; only {MAX_SUBS} fit.")
        if len(m["goals"]) > MAX_GOALS:
            notes.append(f"{m['date']}: {len(m['goals'])} goals; only {MAX_GOALS} fit.")
    text = checklist(issue, plan, matches, extras, config, notes, overrides)
    (pack / "CHECKLIST.md").write_text(text, "utf-8")
    (pack / "ISSUE.txt").write_text(f"{issue}\n", "utf-8")

    zip_path = shutil.make_archive(str(out_root / name), "zip", root_dir=out_root, base_dir=name)
    return {**plan, "pack": str(pack), "zip": zip_path, "history_feature": feature, "checklist": text, "notes": notes,
            "missing_reports": [m["date"] for m, x in zip(matches, extras) if not x["report_words"]]}


# ----- planning -----------------------------------------------------------------------
def month_label(year: int, month: int) -> str:
    y, m = schedule.month_after(year, month)
    return date(y, m, 1).strftime("%B %Y").upper()


def plan_for(rows: list[dict[str, Any]], state: dict[str, Any], today: date, *, force: bool,
             issue: int | None) -> dict[str, Any] | None:
    issues = state.get("issues", [])
    if issue is not None:
        prev = next((i for i in issues if i["issue"] == issue), None)
        if prev is None:
            raise SystemExit(f"Issue {issue} hasn't been built yet; nothing to rebuild.")
        return {**json.loads(json.dumps(prev)), "rebuild": True}
    due = schedule.due_month(rows, today)
    if due is None and force:
        # the most recent month whose build day has passed
        for back in range(0, 3):
            y, m = today.year, today.month - back
            while m < 1:
                y, m = y - 1, m + 12
            last = schedule.last_match_of_month(rows, y, m)
            if last and last < today:
                due = (y, m, last)
                break
    if due is None:
        return None
    year, month, last = due
    if f"{year}-{month:02d}" in state.get("skip_months", []) and not force:
        print(f"{year}-{month:02d} is in skip_months; its games go into the next pack.")
        return None
    latest = max(issues, key=lambda i: i["issue"]) if issues else None
    if latest and latest["through"] >= last.isoformat():
        print(f"Issue {latest['issue']} already covers up to {latest['through']}; nothing new to build.")
        return None
    b = schedule.build_day_after(last)
    return {
        "issue": (latest["issue"] + 1) if latest else 1,
        "month_label": month_label(year, month),
        "after": latest["through"] if latest else "0000-00-00",
        "through": last.isoformat(),
        "built": today.isoformat(),
        "build_day": b.isoformat(),
        "publish": schedule.publish_day(b).isoformat(),
        "rebuild": False,
    }


def set_output(**values: Any) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        for k, v in values.items():
            if isinstance(v, str) and "\n" in v:
                fh.write(f"{k}<<__EOF__\n{v}\n__EOF__\n")
            else:
                fh.write(f"{k}={v}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="run as if today were this date (YYYY-MM-DD)")
    ap.add_argument("--force", action="store_true", help="build the latest month now, even if not build day")
    ap.add_argument("--issue", type=int, help="rebuild an issue that was already built")
    ap.add_argument("--dry-run", action="store_true", help="don't record the build in data/state.json")
    ap.add_argument("--reroll", action="store_true", help="with --issue: pick a different history final")
    ap.add_argument("--icon", help="archive player number (or player.php link) for the Broch Icons panel")
    args = ap.parse_args(argv)

    config = load_json(CONFIG, {})
    state = load_json(STATE, {"issues": []})
    today = date.fromisoformat(args.date) if args.date else uk_today()
    rows = season_rows(today)

    # Every run saves the channel's newest Fraserburgh videos, so none drop out of YouTube's
    # 15-video feed before the pack needs them.
    highlights_note = ""
    store = load_json(HIGHLIGHTS, {})
    try:
        added = external.update_highlights(store, config.get("youtube_channel", "@nickycordiner"))
        print(f"Highlights: {added} new Fraserburgh video(s), {len(store['videos'])} saved.")
        if not args.dry_run:
            HIGHLIGHTS.write_text(json.dumps(store, indent=2) + "\n", "utf-8")
    except Exception as exc:  # noqa: BLE001
        highlights_note = f"Couldn't check YouTube for new highlights today ({type(exc).__name__}); saved ones are used."
        print(highlights_note)

    # ...and the Highland League's results, for the round-up (the site only shows the current month)
    results_store = load_json(HFL_RESULTS, {})
    try:
        added = roundup.merge_results(results_store, roundup.parse_fixtures(thebroch.fetch(roundup.FIXTURES_URL)))
        print(f"Highland League results: {added} new, {len(results_store.get('games', []))} saved.")
        if not args.dry_run:
            HFL_RESULTS.write_text(json.dumps(results_store, indent=1) + "\n", "utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"Couldn't read the Highland League results today ({type(exc).__name__}).")

    for u in schedule.upcoming(rows, today):
        print(f"{u['month']}: last first-team match {u['last_match']}, build {u['build']}, publish {u['publish']}")

    plan = plan_for(rows, state, today, force=args.force, issue=args.issue)
    if plan is None:
        print(f"{today}: not a build day.")
        set_output(built="false")
        return 0
    if plan.get("rebuild"):
        plan["built"] = today.isoformat()
        rows = season_rows(date.fromisoformat(plan["through"]))
        if args.reroll:
            h = plan.setdefault("history", {"match_id": "", "rerolls": 0, "rejected": []})
            if h.get("match_id"):
                h["rejected"].append(h["match_id"])
            h["match_id"] = ""
            h["rerolls"] = h.get("rerolls", 0) + 1

    if highlights_note:
        plan["highlights_note"] = highlights_note
    if args.icon:
        m = re.search(r"(\d+)\s*$", args.icon.strip()) or re.search(r"id=(\d+)", args.icon)
        plan["icon"] = m.group(1) if m else ""
    result = build(plan, rows, config, OUTPUT)
    print(result["checklist"])

    if not args.dry_run:
        keep = {k: plan[k] for k in ("issue", "month_label", "after", "through", "build_day", "publish", "built")}
        keep["history"] = plan.get("history", {})
        if plan.get("icon"):
            keep["icon"] = plan["icon"]
        issues = [i for i in state.setdefault("issues", []) if i["issue"] != plan["issue"]]
        state["issues"] = sorted(issues + [keep], key=lambda i: i["issue"])
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2) + "\n", "utf-8")
        record_history(plan)

    set_output(built="true", issue=str(plan["issue"]), month_label=plan["month_label"],
               zip=result["zip"], checklist_path=str(Path(result["pack"]) / "CHECKLIST.md"),
               rebuild=str(bool(plan.get("rebuild"))).lower())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
