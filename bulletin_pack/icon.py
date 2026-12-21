"""Broch Icons panel: a player's record from his archive profile, thebrocharchive.co.uk/player.php?id=<id>.

Apps are starts plus subs ("426 (30)" -> 456). Honours are the timeline's "winners medal"
entries, grouped by competition, with the season taken from the archive's honours page for
the deciding match (a final can fall in the next season), or the season link for league titles.
Milestones: debut, first goal, every 50 appearances from 100, medals (noting a goal in the
final), last goal and last appearance.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from bs4 import BeautifulSoup

from history import ARCHIVE, clean, magazine_season, parse_match

PLAYER_URL = ARCHIVE + "player.php?id={}"


def _apps(text: str) -> int:
    nums = [int(n) for n in re.findall(r"\d+", text or "")]
    return sum(nums[:2])


def _short(d: str) -> str:
    """'2026-12-16' -> '16 Dec 2026'."""
    try:
        x = date.fromisoformat(d)
        return f"{x.day} {x:%b %Y}"
    except ValueError:
        return d


def _season_of(d: str) -> str:
    x = date.fromisoformat(d)
    start = x.year if x.month >= 6 else x.year - 1
    return f"{start}-{start + 1}"


def _opponent(match_text: str) -> str:
    """'Keith 2–3 Fraserburgh FC' -> 'Keith'."""
    m = re.match(r"^(.+?)\s+\d+\s*[–-]\s*\d+\s+(.+)$", clean(match_text))
    if not m:
        return ""
    home, away = m.group(1), m.group(2)
    return away if home.lower().startswith("fraserburgh") else home


def parse_player(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    out: dict[str, Any] = {"name": clean(h1.get_text()) if h1 else "", "apps": 0, "starts_subs": "", "goals": 0,
                           "born": "", "signed": "", "left": "", "nationality": "", "photo": "",
                           "photo_licensed": False, "timeline": []}
    for wrap in soup.select("dl.profile-stats > div"):
        dt, dd = wrap.find("dt"), wrap.find("dd")
        if not dt or not dd:
            continue
        label, value = clean(dt.get_text()).lower(), clean(dd.get_text())
        if label == "apps":
            out["apps"], out["starts_subs"] = _apps(value), value
        elif label == "goals":
            out["goals"] = int(value) if value.isdigit() else 0
    facts = soup.select_one("dl.match-facts")
    if facts is not None:
        for dt in facts.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            label = clean(dt.get_text()).lower()
            if label == "born" and dd:
                out["born"] = clean(dd.get_text())
            elif label == "nationality" and dd:
                out["nationality"] = clean(dd.get_text())
    spells = soup.select(".club-spell .spell-dates")
    if spells:
        first = clean(spells[0].get_text(" "))
        last = clean(spells[-1].get_text(" "))
        m = re.search(r"Joined:\s*(\d{1,2} \w{3} \d{4})", first)
        out["signed"] = m.group(1) if m else ""
        m = re.search(r"Left:\s*(\d{1,2} \w{3} \d{4})", last)
        out["left"] = m.group(1) if m else ""
    fig = soup.select_one("figure.player-portrait")
    if fig is not None:
        out["photo_licensed"] = fig.has_attr("data-licensed-photo")
    for li in soup.select("ol.player-timeline > li"):
        art = li.find("article") or li
        h3 = art.find("h3")
        link = art.find("a", class_="timeline-match")
        when = art.find("time")
        date_p = art.find("p", class_="timeline-date")
        season_a = date_p.find("a") if date_p else None
        detail = date_p.get_text(" ") if date_p else ""
        parts = [clean(p) for p in detail.split("·")]
        mid = re.search(r"matchdetails\.php\?id=(\d+)", link["href"]) if link else None
        out["timeline"].append({
            "event": clean(h3.get_text()) if h3 else "",
            "match": clean(link.get_text()) if link else "",
            "match_id": mid.group(1) if mid else "",
            "date": when.get("datetime", "") if when else "",
            "competition": parts[1] if len(parts) > 1 else "",
            "season": clean(season_a.get_text()) if season_a else "",
        })
    if not out["signed"]:
        out["signed"] = next((_short(t["date"]) for t in out["timeline"] if t["event"] == "Signed"), "")
    if not out["born"]:
        out["born"] = next((_short(t["date"]) for t in out["timeline"] if t["event"] == "Born"), "")
    return out


def honours_and_milestones(player: dict[str, Any], final_seasons: dict[str, str],
                           final_scorers: dict[str, list[str]]) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Honours grouped by competition (first win first), and (year, text) milestones in date order.

    final_seasons: deciding match id -> season, from the honours page.
    final_scorers: deciding match id -> Fraserburgh scorers, from the match pages.
    """
    honours: dict[str, list[str]] = {}
    milestones: list[tuple[str, str]] = []
    surname = player["name"].split()[-1].lower() if player["name"] else ""
    for t in player["timeline"]:
        ev = t["event"]
        year = t["date"][:4] if t["date"] else (season_short(t["season"]) if t["season"] else "")
        vs = f" vs {_opponent(t['match'])}" if t["match"] else ""
        m = re.match(r"^(.+?) winners medal$", ev, re.I)
        if m:
            comp = m.group(1)
            season = t["season"] or final_seasons.get(t["match_id"]) or (_season_of(t["date"]) if t["date"] else "")
            honours.setdefault(comp, []).append(season)
            scored = any(n.split()[-1].lower() == surname for n in final_scorers.get(t["match_id"], []))
            text = f"{comp} winner" + (f", scored in the final{vs}" if scored else "")
            milestones.append((year, text))
            continue
        for piece in [p.strip() for p in ev.split("·")]:
            low = piece.lower()
            n = re.match(r"^(\d+) competitive appearances$", low)
            if low == "first competitive appearance":
                milestones.append((year, f"Debut{vs}"))
            elif low == "first competitive goal":
                milestones.append((year, f"First goal{vs}"))
            elif n:
                milestones.append((year, f"{n.group(1)}th appearance{vs}"))
            elif low in ("last goal", "latest goal"):
                milestones.append((year, f"{piece}{vs}"))
            elif low in ("last appearance", "latest appearance"):
                milestones.append((year, f"{piece}{vs}"))
    groups = [{"competition": c, "seasons": s} for c, s in honours.items()]
    return groups, milestones


def season_short(season: str) -> str:
    """'2012-2013' -> '2012-13' (the magazine's honours style)."""
    return magazine_season(season).replace("/", "-")


def icon_record(player_id: str, player: dict[str, Any], groups: list[dict[str, Any]],
                milestones: list[tuple[str, str]], photo_img: str) -> dict[str, Any]:
    honours_text = " | ".join(f"{g['competition']} ({', '.join(season_short(s) for s in g['seasons'])})"
                              for g in groups)
    milestones_text = " | ".join(f"{y} | {t}" for y, t in milestones)
    return {"player_id": player_id, "player_name": player["name"].upper(), "photo_img": photo_img,
            "apps": player["apps"], "goals": player["goals"], "born": player["born"],
            "signed": player["signed"], "left": player["left"], "honours_text": honours_text,
            "milestones_text": milestones_text}


def final_ids(player: dict[str, Any]) -> list[str]:
    return [t["match_id"] for t in player["timeline"]
            if t["match_id"] and re.search(r"winners medal$", t["event"], re.I)]


def scorers_of(html: str) -> list[str]:
    return parse_match(html)["scorers"]
