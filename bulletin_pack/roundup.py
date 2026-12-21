"""Drafts for the Highland League round-up and the Match Action openers.

League results come from BBC Sport's month pages (see bbc.py), which give every team's scorers.
If BBC can't be read, the Highland League site's Fixtures page is used instead: it only shows
the current month, so every daily run saves its results to data/hfl_results.json. The table at the start of the period is
worked out by taking that period's league results off the current table.

Everything here is a draft from plain rules, no AI: the editor rewrites it as they like.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from bs4 import BeautifulSoup

import style

FIXTURES_URL = "https://www.highlandfootballleague.com/Fixtures/"
LEAGUE = "Breedon Highland Football League"


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def parse_fixtures(html: str) -> list[dict[str, Any]]:
    """Every played game on the page: date, competition, home, away and goals."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, Any]] = []
    day = comp = ""
    for el in soup.find_all(id=re.compile(r"_(lblFixtureDate|lblCompetitionname|lblHomeClub|lblhomegoals|"
                                          r"lblawaygoals|lblAwayClub)$", re.I)):
        kind = el["id"].rsplit("_", 1)[1].lower()
        text = clean(el.get_text())
        if kind == "lblfixturedate" and text:
            try:
                day = datetime.strptime(text, "%A %d %b %Y").date().isoformat()
            except ValueError:
                pass
        elif kind == "lblcompetitionname" and text:
            comp = clean(text.split(" - ")[0])
        elif kind == "lblhomeclub":
            out.append({"date": day, "competition": comp, "home": style.club_name(text), "away": "",
                        "hg": None, "ag": None})
        elif out and kind == "lblhomegoals":
            out[-1]["hg"] = int(text) if text.isdigit() else None
        elif out and kind == "lblawaygoals":
            out[-1]["ag"] = int(text) if text.isdigit() else None
        elif out and kind == "lblawayclub":
            out[-1]["away"] = style.club_name(text)
    return [g for g in out if g["home"] and g["away"]]


def merge_results(store: dict[str, Any], games: list[dict[str, Any]]) -> int:
    """Add played games to the store (keyed by date and teams); returns how many were new."""
    have = {(g["date"], g["home"], g["away"]) for g in store.setdefault("games", [])}
    new = 0
    for g in games:
        if g["hg"] is None or g["ag"] is None:
            continue
        key = (g["date"], g["home"], g["away"])
        if key not in have:
            store["games"].append(g)
            have.add(key)
            new += 1
    store["games"].sort(key=lambda g: (g["date"], g["home"]))
    return new


def league_games(store: dict[str, Any], after: str, through: str) -> list[dict[str, Any]]:
    return [g for g in store.get("games", []) if g["competition"] == LEAGUE and after < g["date"] <= through]


def _same(a: str, b: str) -> bool:
    k = lambda s: re.sub(r"[^a-z]", "", style.club_name(s).lower())
    return k(a) == k(b)


def table_before(table: list[dict[str, Any]], games: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The table as it stood before `games`, by taking their results off `table`."""
    rows = [{**r, "club": style.club_name(r["club"])} for r in table]
    for g in games:
        for side, us, them in (("home", g["hg"], g["ag"]), ("away", g["ag"], g["hg"])):
            r = next((r for r in rows if _same(r["club"], g[side])), None)
            if r is None:
                continue
            r["p"] -= 1
            r["gf"] -= us
            r["ga"] -= them
            r["gd"] = r["gf"] - r["ga"]
            if us > them:
                r["w"] -= 1
                r["pts"] -= 3
            elif us == them:
                r["d"] -= 1
                r["pts"] -= 1
            else:
                r["l"] -= 1
    rows.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["club"]))
    for i, r in enumerate(rows, 1):
        r["pos"] = i
    return rows


def _ord(n: int) -> str:
    return style.ordinal(n)


def _form(games: list[dict[str, Any]], club: str) -> dict[str, int]:
    f = {"p": 0, "w": 0, "d": 0, "l": 0, "pts": 0, "gf": 0, "ga": 0}
    for g in games:
        for side, us, them in (("home", g["hg"], g["ag"]), ("away", g["ag"], g["hg"])):
            if _same(g[side], club):
                f["p"] += 1
                f["gf"] += us
                f["ga"] += them
                if us > them:
                    f["w"] += 1
                    f["pts"] += 3
                elif us == them:
                    f["d"] += 1
                    f["pts"] += 1
                else:
                    f["l"] += 1
    return f


def _record(f: dict[str, int]) -> str:
    for n, word in ((f["w"], "won"), (f["d"], "drew"), (f["l"], "lost")):
        if n and n == f["p"]:
            return f"{word} all {n}" if n > 1 else word
    parts = []
    for n, word in ((f["w"], "won"), (f["d"], "drew"), (f["l"], "lost")):
        if n:
            parts.append(f"{word} {n}")
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] if parts else "didn't play"


def draft_roundup(table: list[dict[str, Any]], games: list[dict[str, Any]], period: str,
                  hat_tricks: list[dict[str, Any]] | None = None) -> str:
    """A draft of the Highland League round-up for the period ('December', 'December and January')."""
    if not table or not games:
        return ""
    now = [{**r, "club": style.club_name(r["club"])} for r in table]
    before = {r["club"]: r for r in table_before(table, games)}
    pos_before = lambda c: next((r["pos"] for n, r in before.items() if _same(n, c)), None)
    out: list[str] = []

    top, second = now[0], now[1]
    gap = top["pts"] - second["pts"]
    was_top = pos_before(top["club"]) == 1
    lead = (f"{top['club']} {'stay' if was_top else 'go'} top on {top['pts']} points from {top['p']} games, "
            f"{gap} point{'s' if gap != 1 else ''} clear of {second['club']}" if gap else
            f"{top['club']} and {second['club']} are level at the top on {top['pts']} points")
    hand = second["p"] - top["p"]
    if hand > 0:
        lead += f", with {'a game' if hand == 1 else f'{hand} games'} in hand"
    elif hand < 0:
        lead += f", though {second['club']} have {'a game' if hand == -1 else f'{-hand} games'} in hand"
    out.append(lead + ".")

    broch = next((r for r in now if _same(r["club"], "Fraserburgh")), None)
    if broch:
        f = _form(games, "Fraserburgh")
        was = pos_before("Fraserburgh")
        move = ("stay" if was == broch["pos"] else ("climb" if was and was > broch["pos"] else "drop"))
        where = f"{_ord(broch['pos'])}" if move == "stay" else f"from {_ord(was)} to {_ord(broch['pos'])}"
        rec = _record(f)
        games_word = f"game{'s' if f['p'] != 1 else ''}"
        if f["p"] == 1:
            lead_in = f"Fraserburgh {rec} their only league game in "
        elif " all " in rec:
            lead_in = f"Fraserburgh {rec} of their league {games_word} in "
        else:
            lead_in = f"Fraserburgh {rec} of their {f['p']} league {games_word} in "
        out.append(lead_in +
                   f"{period}, scoring {f['gf']} and conceding {f['ga']}, and {move} {where} on {broch['pts']} points.")

    best = max(now, key=lambda r: (_form(games, r["club"])["pts"], _form(games, r["club"])["gf"]))
    bf = _form(games, best["club"])
    if not _same(best["club"], "Fraserburgh") and bf["p"]:
        out.append(f"{best['club']} were the form side, taking {bf['pts']} points from {bf['p']} games.")

    movers = []
    for r in now:
        b = pos_before(r["club"])
        if b and b - r["pos"] >= 3:
            movers.append(f"{r['club']} (up from {_ord(b)} to {_ord(r['pos'])})")
    fallers = []
    for r in now:
        b = pos_before(r["club"])
        if b and r["pos"] - b >= 3:
            fallers.append(f"{r['club']} (down from {_ord(b)} to {_ord(r['pos'])})")
    if movers:
        out.append("Climbers: " + ", ".join(movers) + ".")
    if fallers:
        out.append("Falling: " + ", ".join(fallers) + ".")

    big = max(games, key=lambda g: (abs(g["hg"] - g["ag"]), g["hg"] + g["ag"]))
    high = max(games, key=lambda g: (g["hg"] + g["ag"], -abs(g["hg"] - g["ag"])))
    win = lambda g: (g["home"], g["hg"], g["ag"], g["away"]) if g["hg"] >= g["ag"] else (g["away"], g["ag"], g["hg"], g["home"])
    w = win(big)
    out.append(f"The biggest win was {w[0]}'s {w[1]}-{w[2]} over {w[3]} on "
               f"{style.long_date(date.fromisoformat(big['date']))}.")
    if high is not big and high["hg"] + high["ag"] >= 7:
        out.append(f"The highest-scoring game was {high['home']} {high['hg']}-{high['ag']} {high['away']}, "
                   f"{high['hg'] + high['ag']} goals on {style.long_date(date.fromisoformat(high['date']))}.")

    if hat_tricks:
        bits = []
        for h in hat_tricks:
            d = date.fromisoformat(h["date"])
            what = "a hat-trick" if h["goals"] == 3 else f"{h['goals']} goals"
            bits.append(f"{h['name']} scored {what} for {h['team']} against {h['rival']} on {style.long_date(d)}")
        out.append("; ".join(bits[:3]) + ".")
        out[-1] = out[-1][0].upper() + out[-1][1:]

    bottom = now[-1]
    bf = _form(games, bottom["club"])
    out.append(f"At the bottom, {bottom['club']} have {bottom['pts']} points"
               + (f" after taking {bf['pts']} from {bf['p']} games in {period}." if bf["p"] else "."))
    return " ".join(out)


# ----- openers ------------------------------------------------------------------------
def describe(m: dict[str, Any]) -> str:
    """'a convincing 4-0 win over Rothes at Bellslea' for one Fraserburgh game."""
    us, them, rival = m["ffc"], m["opp"], m["opponent"]
    comp = m.get("competition", "")
    base = comp.split("(")[0].strip()
    rnd = comp.split("(", 1)[1].rstrip(")").strip().lower() if "(" in comp else ""
    stage = "" if "league" in base.lower() and not rnd else (
        f" in the {base}" if not rnd or rnd == "league stage" else f" in the {base} {rnd}")
    side = m.get("side")
    where = {"H": "at Bellslea", "A": "away from home"}.get(side, f"at {m.get('venue') or 'a neutral venue'}")
    minutes = [int(re.match(r"\d+", g["minute"]).group()) for g in m.get("goals", [])
               if re.match(r"\d+", g.get("minute", ""))]
    late = bool(minutes) and max(minutes) >= 85
    against = [g["minute"] for g in m.get("opp_goals", []) if not g.get("own_goal")]
    late_against = bool(against) and max(against) >= 85 and max(against) > max(minutes, default=0)
    behind_at_ht = m.get("ht_us") is not None and m.get("ht_them") is not None and m["ht_us"] < m["ht_them"]
    margin = us - them
    if margin > 0 and rnd == "final":
        return f"lifting the {base} with a {us}-{them} win over {rival} in the final {where}"
    if margin > 0 and behind_at_ht:
        return f"coming from behind to beat {rival} {us}-{them}{stage} {where}"
    if margin > 0:
        if margin == 1 and late:
            core = f"a late winner to beat {rival} {us}-{them}"
        else:
            adj = "comprehensive" if margin >= 4 else ("convincing" if margin >= 2 else "narrow")
            core = f"a {adj} {us}-{them} win over {rival}"
    elif margin == 0:
        if late_against:
            core = f"conceding a late equaliser in a {us}-{them} draw with {rival}"
        elif late:
            core = f"a late equaliser to draw {us}-{them} with {rival}"
        else:
            core = f"a {us}-{them} draw with {rival}"
    else:
        if margin == -1 and late_against:
            core = f"a late {us}-{them} defeat to {rival}"
        else:
            core = f"{'a heavy' if margin <= -3 else 'a'} {us}-{them} defeat to {rival}"
    return f"{core}{stage} {where}"


def opener_lines(matches: list[dict[str, Any]], period: str) -> list[str]:
    """One sentence for the whole run, then one per game, for the editor to pick from."""
    if not matches:
        return []
    parts = [describe(m) for m in matches]
    if len(parts) == 1:
        whole = f"{period} brought {parts[0]}."
    elif len(parts) == 2:
        whole = f"{period} began with {parts[0]}, before {parts[1]}."
    else:
        whole = f"{period} began with {parts[0]}, followed by {', '.join(parts[1:-1])}, before {parts[-1]}."
    whole = whole[0].upper() + whole[1:]
    per_game = [f"{style.long_date(date.fromisoformat(m['date']))}: {p[0].upper() + p[1:]}."
                for m, p in zip(matches, parts)]
    return [whole] + per_game
