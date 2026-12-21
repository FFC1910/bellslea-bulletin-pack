"""Shirt numbers from the matchday bot (FFC1910/broch-matchday-bot).

The club site's line-ups often have numbering mistakes (two players with the same number,
old numbers). The matchday bot saves each line-up it posts to Facebook, with the numbers from
BBC Sport, the Comet sheet or the app, to data/lineups/<date>.json. The pack uses that when it
exists and keeps the club site's goals and substitution minutes by matching players by name.

That repo is private, so reading it needs a token in the MATCHDAY_LINEUPS_TOKEN secret.
"""
from __future__ import annotations

import base64
import json
import os
import re
import unicodedata
from typing import Any

import requests

API = "https://api.github.com/repos/{repo}/contents/data/lineups/{date}.json"


class NoToken(RuntimeError):
    pass


_CHECKED: dict[str, bool] = {}


def _check_access(repo: str, token: str) -> None:
    """GitHub says 'not found' for a private repo the token can't see, so check once that the
    token can read the bot's own state file before taking a 404 to mean 'no line-up saved'."""
    if _CHECKED.get(repo):
        return
    resp = requests.get(f"https://api.github.com/repos/{repo}/contents/data/posted_lineups.json", timeout=30,
                        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    if resp.status_code in (401, 403, 404):
        raise RuntimeError(f"the MATCHDAY_LINEUPS_TOKEN can't read {repo} (HTTP {resp.status_code}); "
                           "it may have expired or not include that repo")
    resp.raise_for_status()
    _CHECKED[repo] = True


def fetch_posted(match_date: str, repo: str, token: str | None = None) -> dict[str, Any] | None:
    """The matchday bot's saved line-up for a date, or None if it didn't post one."""
    token = token or os.environ.get("MATCHDAY_LINEUPS_TOKEN", "")
    if not token:
        raise NoToken("no MATCHDAY_LINEUPS_TOKEN secret")
    _check_access(repo, token)
    resp = requests.get(API.format(repo=repo, date=match_date), timeout=30,
                        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return json.loads(base64.b64decode(resp.json()["content"]).decode("utf-8"))


def _key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", s).strip()


def _keys(name: str) -> list[str]:
    """Full name, then initial + surname ('w sim'), then surname alone."""
    parts = _key(name).split()
    if not parts:
        return []
    out = [" ".join(parts)]
    if len(parts) > 1:
        out += [f"{parts[0][0]} {parts[-1]}", parts[-1]]
    return out


def duplicate_numbers(players: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, int] = {}
    for p in players:
        n = str(p.get("no", "")).strip()
        if n:
            seen[n] = seen.get(n, 0) + 1
    return sorted((n for n, c in seen.items() if c > 1), key=lambda x: int(x) if x.isdigit() else 99)


def merge(match: dict[str, Any], posted: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The match with the posted line-up's players and numbers, keeping the club site's goals and
    substitution minutes. Returns notes on anything that didn't line up."""
    site = match["starters"] + match["subs"]
    by_key: dict[str, dict[str, Any]] = {}
    surname_count: dict[str, int] = {}
    for p in site:
        ks = _keys(p["name"])
        if ks:
            surname_count[ks[-1]] = surname_count.get(ks[-1], 0) + 1
    for p in site:
        for i, k in enumerate(_keys(p["name"])):
            if i == 2 and surname_count.get(k, 0) > 1:  # two Sims: surname alone is ambiguous
                continue
            by_key.setdefault(k, p)

    used_site: set[int] = set()
    changed = 0

    def convert(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        nonlocal changed
        out = []
        for e in entries:
            name = str(e.get("name", "")).strip()
            hit = next((by_key[k] for k in _keys(name) if k in by_key and id(by_key[k]) not in used_site), None)
            number = str(e.get("number", "")).strip()
            if hit is not None:
                used_site.add(id(hit))
                if str(hit.get("no", "")) != number:
                    changed += 1
                out.append({**hit, "no": number})
            else:
                out.append({"no": number, "name": name, "goals": [], "off": "", "on": "", "replaced": "",
                            "used": True, "not_on_site": True})
        return out

    starters, subs = convert(posted.get("starters", [])), convert(posted.get("subs", []))
    notes = []
    extra = [p["name"] for p in starters + subs if p.get("not_on_site")]
    missing = [p["name"] for p in site if id(p) not in used_site]
    if extra:
        notes.append("on the matchday graphic but not the club site: " + ", ".join(extra))
    if missing:
        notes.append("on the club site but not the matchday graphic: " + ", ".join(missing))
    if changed:
        notes.append(f"{changed} shirt number{'s' if changed != 1 else ''} corrected from the matchday graphic")
    return {**match, "starters": starters, "subs": subs}, notes
