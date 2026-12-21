"""Highland League results from BBC Sport, with both teams' scorers.

https://www.bbc.co.uk/sport/football/scottish-highland-league/scores-fixtures/<YYYY-MM> lists a
whole month. The page carries its data as JSON (window.__INITIAL_DATA__), which is read here
rather than the page layout. Fraserburgh's own scorers still come from the club site; BBC adds
the other teams' scorers, half-time scores, own goals and red cards for the round-up and openers.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import requests

import style

MONTH_URL = "https://www.bbc.co.uk/sport/football/scottish-highland-league/scores-fixtures/{:%Y-%m}?filter=results"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0.0.0 Safari/537.36", "Accept-Language": "en-GB"}


def _minute(label: str) -> int:
    """"90'+1" -> 90, "45'" -> 45."""
    m = re.match(r"(\d+)", label or "")
    return int(m.group(1)) if m else 0


def _side(team: dict[str, Any]) -> dict[str, Any]:
    goals, reds = [], []
    for a in team.get("actions", []):
        for x in a.get("actions", []):
            kind = (x.get("type") or "").lower()
            when = (x.get("timeLabel") or {}).get("value", "")
            if a.get("actionType") == "goal":
                goals.append({"name": a.get("playerName", ""), "minute": _minute(when), "label": when,
                              "own_goal": kind == "own goal", "penalty": "penalty" in kind})
            elif "red" in kind or "two yellow" in kind:
                reds.append({"name": a.get("playerName", ""), "minute": _minute(when)})
    return {"name": style.club_name(team.get("fullName", "")),
            "score": int(team["score"]) if str(team.get("score", "")).isdigit() else None,
            "ht": int(team["runningScores"]["halftime"]) if str((team.get("runningScores") or {}).get("halftime", "")).isdigit()
            else None,
            "goals": goals, "reds": reds}


def parse_month(html: str) -> list[dict[str, Any]]:
    """Every game on a BBC Highland League scores-fixtures page."""
    m = re.search(r'window\.__INITIAL_DATA__\s*=\s*"(.*?)";\s*</script>', html, re.S)
    if not m:
        raise RuntimeError("no data on the BBC page")
    data = json.loads(json.loads('"' + m.group(1) + '"'))["data"]
    key = next((k for k in data if k.startswith("sport-data-scores-fixtures")), None)
    if key is None:
        raise RuntimeError("no scores-fixtures data on the BBC page")
    out = []
    for group in data[key]["data"].get("eventGroups", []):
        for sub in group.get("secondaryGroups", []):
            for e in sub.get("events", []):
                home, away = _side(e["home"]), _side(e["away"])
                out.append({"date": e["date"]["isoDate"], "stage": (e.get("stage") or {}).get("name", ""),
                            "status": e.get("status", ""), "home": home["name"], "away": away["name"],
                            "hg": home["score"], "ag": away["score"], "ht": (home["ht"], away["ht"]),
                            "home_goals": home["goals"], "away_goals": away["goals"],
                            "home_reds": home["reds"], "away_reds": away["reds"]})
    return out


def months_between(first: date, last: date) -> list[date]:
    out, d = [], date(first.year, first.month, 1)
    while d <= last:
        out.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


def fetch_games(after: str, through: str, pages: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Played Highland League games after `after` up to `through`, from BBC's month pages."""
    end = date.fromisoformat(through)
    try:
        start = date.fromordinal(date.fromisoformat(after).toordinal() + 1)
    except ValueError:
        start = date(end.year, end.month, 1)
    games = []
    for month in months_between(start, end):
        url = MONTH_URL.format(month)
        html = (pages or {}).get(url)
        if html is None:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            html = resp.text
        games += parse_month(html)
    return [g for g in games if g["status"] == "PostEvent" and g["hg"] is not None
            and after < g["date"] <= through]


def to_results(games: list[dict[str, Any]], league: str) -> list[dict[str, Any]]:
    """In the same shape as the Highland League site's results (for the round-up)."""
    return [{**g, "competition": league if g["stage"].lower() == "highland league" else g["stage"]} for g in games]


def broch_game(games: list[dict[str, Any]], match_day: str) -> dict[str, Any] | None:
    for g in games:
        if g["date"] == match_day and "fraserburgh" in (g["home"] + g["away"]).lower():
            return g
    return None


def hat_tricks(games: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for g in games:
        for side, team, rival in (("home_goals", g["home"], g["away"]), ("away_goals", g["away"], g["home"])):
            counts: dict[str, int] = {}
            for goal in g[side]:
                if not goal["own_goal"]:
                    counts[goal["name"]] = counts.get(goal["name"], 0) + 1
            for name, n in counts.items():
                if n >= 3:
                    out.append({"name": name, "goals": n, "team": team, "rival": rival, "date": g["date"]})
    return out
