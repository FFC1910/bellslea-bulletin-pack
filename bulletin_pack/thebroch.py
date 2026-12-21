"""Readers for thebroch.online and the Highland League table.

The list and table readers are taken from Brochfax (FFC1910/weekly-ceefax-review,
weekly_review/scrape.py) so both repos read the club site the same way. The match page
reader (line-up, subs, goals, venue, half-time score) is new.
"""
from __future__ import annotations

import re
import time
from datetime import date
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

BASE_URL = "https://www.thebroch.online/"
MATCHES_URL = "https://www.thebroch.online/results/1011"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}

COMPLETED_CODES = {"W", "D", "L", "WKW", "WKL"}
STATUS_SCORES = {"P-P": "P-P", "A-A": "A-A", "UF": "UF", "VD": "VOID"}


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


def fetch(url: str, *, params: dict[str, str] | None = None, retries: int = 3) -> str:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Could not fetch {url}: {last}")


def parse_long_date(text: str) -> date | None:
    """'Sunday 20th December 2026' or '20 Dec 2026' -> date."""
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\s+(\d{4})", text or "")
    if not m:
        return None
    month = MONTHS.get(m.group(2)[:3].lower())
    if not month:
        return None
    try:
        return date(int(m.group(3)), month, int(m.group(1)))
    except ValueError:
        return None


# ----- results and fixtures list (from Brochfax) -------------------------------------
def _team_label(raw: str) -> str:
    low = raw.lower()
    if "21" in low:
        return "Under 21s"
    if "18" in low:
        return "Under 18s"
    if "1st" in low or "first" in low:
        return "First Team"
    return clean(raw).replace("'", "")


def match_rows(start: date, end: date, kind: str = "all") -> list[dict[str, Any]]:
    """Rows of the club's results/fixtures list between two dates (inclusive)."""
    params = {
        "fstartdate": start.strftime("%d/%m/%Y"),
        "fenddate": end.strftime("%d/%m/%Y"),
        "fsea": "all",
        "frt": kind,  # "results" | "fixtures" | "all"
        "sort": "sdate",
        "order": "asc",
    }
    soup = BeautifulSoup(fetch(MATCHES_URL, params=params), "html.parser")
    return parse_match_rows(soup, start, end)


def parse_match_rows(soup: BeautifulSoup, start: date, end: date) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for tr in soup.select("table tr"):
        cells = tr.find_all("td")
        if len(cells) < 8:
            continue
        date_lines = [clean(x) for x in cells[0].stripped_strings]
        if not date_lines:
            continue
        d = parse_long_date(date_lines[0])
        if d is None or not (start <= d <= end):
            continue
        day_time = " ".join(date_lines[1:])
        tm = re.search(r"(\d{1,2})[:.](\d{2})\s*([ap]\.?m)", day_time, re.IGNORECASE)
        kickoff = ""
        if tm:
            hour = int(tm.group(1)) % 12 + (12 if tm.group(3).lower().startswith("p") else 0)
            kickoff = f"{hour:02d}:{tm.group(2)}"

        link = None
        for c in (cells[8] if len(cells) > 8 else None, cells[2], cells[0]):
            if c is not None and c.find("a", href=True):
                link = c.find("a", href=True)
                break
        url = urljoin(BASE_URL, link["href"].split("?", 1)[0]) if link else ""

        score_text = clean(cells[2].get_text(" "))
        code = clean(cells[3].get_text(" ")).upper()
        m = re.match(r"^(\d+)\s*-\s*(\d+)", score_text)
        played = bool(m) and code in COMPLETED_CODES | {""}
        rows.append(
            {
                "date": d.isoformat(),
                "kickoff": kickoff,
                "team": _team_label(clean(cells[1].get_text(" "))),
                "score_text": score_text,
                "code": code,
                "ffc": int(m.group(1)) if played else None,  # site shows Fraserburgh's score first
                "opp": int(m.group(2)) if played else None,
                "status": "" if played else STATUS_SCORES.get(score_text.upper(), ""),
                "opponent": clean(cells[4].get_text(" ")),
                "side": (clean(cells[5].get_text(" ")).upper() or "H")[:1],
                "venue": clean(cells[6].get_text(" ")),
                "competition": clean(cells[7].get_text(" ")),
                "url": url,
            }
        )
    return rows


# ----- a single match page (new) -------------------------------------------------------
def _player_name(td: Tag) -> str:
    a = td.find("a", title=True)
    if a is not None:
        return clean(a["title"])
    full = td.find(class_="ItemFullName1")
    if full is not None:
        short = full.find_next_sibling(class_="ItemShortName1")
        rest = clean("".join(str(s) for s in td.find_all(string=True, recursive=True)
                             if s.parent not in (full, short)))
        return clean(f"{full.get_text()} {rest}")
    return clean(td.get_text(" "))


def _minutes(text: str) -> list[str]:
    return [m.replace(" ", "") for m in re.findall(r"(\d{1,3}(?:\s*\+\s*\d{1,2})?)\s*'", text)]


def parse_match_page(html: str) -> dict[str, Any]:
    """Everything the Match Action spread needs from a thebroch.online result page.

    Returns home/away team names and scores as shown on the page, date, competition,
    venue, half-time score, the Fraserburgh starters and subs (with shirt numbers and
    sub minutes) and the Fraserburgh goals in order.
    """
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, Any] = {
        "home_team": "", "away_team": "", "home_score": None, "away_score": None,
        "date": "", "competition": "", "venue": "", "venue_note": "", "season": "",
        "half_time": "", "referee": "", "starters": [], "subs": [], "goals": [],
    }

    # The page header always puts Fraserburgh in the "home" box (only the alignment flips
    # for away games), so home and away come from the title: "Invergordon 0-7 Fraserburgh".
    title = clean(soup.title.get_text()) if soup.title else ""
    m = re.match(r"^(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+?)\s+-\s+Results", title)
    if m:
        out["home_team"], out["away_team"] = m.group(1), m.group(4)
        out["home_score"], out["away_score"] = int(m.group(2)), int(m.group(3))
    else:
        m = re.match(r"^(.+?)\s+v(?:s)?\.?\s+(.+?)\s+-\s+", title)
        if m:
            out["home_team"], out["away_team"] = m.group(1), m.group(2)

    for h6 in soup.find_all("h6"):
        d = parse_long_date(clean(h6.get_text()))
        if d:
            out["date"] = d.isoformat()
            break

    for tr in soup.select("table.TableSimple1 tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) != 2:
            continue
        label = clean(tds[0].get_text()).rstrip(":").lower()
        if label == "competition":
            out["competition"] = clean(tds[1].get_text(" "))
        elif label == "season":
            out["season"] = clean(tds[1].get_text(" "))
        elif label == "venue":
            divs = [clean(d.get_text()) for d in tds[1].find_all("div")] or [clean(tds[1].get_text())]
            out["venue"] = divs[0]
            out["venue_note"] = divs[1].strip("()") if len(divs) > 1 else ""
        elif label == "half time score":
            out["half_time"] = clean(tds[1].get_text())
        elif label == "referee":
            out["referee"] = clean(tds[1].get_text())

    lineup_h = next((h for h in soup.find_all("h6") if clean(h.get_text()).lower() == "line-up"), None)
    if lineup_h is not None:
        table = lineup_h.find_next("table")
        section = "starters"
        for tr in table.find_all("tr", recursive=False) if table else []:
            tds = tr.find_all("td", recursive=False)
            if len(tds) == 1 and "subs" in clean(tds[0].get_text()).lower():
                section = "subs"
                continue
            if len(tds) < 2:
                continue
            number = clean(tds[0].get_text())
            name = _player_name(tds[1])
            events = tds[2] if len(tds) > 2 else None
            ev_text = clean(events.get_text(" ")) if events else ""
            player = {"no": number, "name": name, "goals": [], "off": "", "on": "", "replaced": "",
                      "used": True}
            if events is not None:
                for img in events.find_all("img"):
                    kind = (img.get("alt") or img.get("title") or "").lower()
                    tail = ""
                    for sib in img.next_siblings:
                        if isinstance(sib, Tag) and sib.name == "img":
                            break
                        tail += sib.get_text(" ") if isinstance(sib, Tag) else str(sib)
                    mins = _minutes(tail)
                    if kind == "goal":
                        player["goals"].extend(mins)
                    elif kind == "sub off":
                        player["off"] = mins[0] if mins else ""
                    elif kind == "sub on":
                        player["on"] = mins[0] if mins else ""
                        a = img.find_next("a", title=True)
                        player["replaced"] = clean(a["title"]) if a is not None else ""
            if section == "subs":
                player["used"] = bool(player["on"]) or "unused" not in ev_text.lower()
            out[section].append(player)

    goals_h = next((h for h in soup.find_all("h6") if clean(h.get_text()).lower().startswith("goalscorer")), None)
    if goals_h is not None:
        block = goals_h.find_next_sibling() or goals_h.parent
        for entry in block.select(".indent1 > div") if block else []:
            text = clean(entry.get_text(" "))
            mins = _minutes(text)
            a = entry.find("a", title=True)
            if a is not None:
                name = clean(a["title"])
            else:  # own goals and unnamed scorers have no player link
                name = clean(re.sub(r"\d{1,3}(?:\s*\+\s*\d{1,2})?\s*'", "", text)).strip(" .")
            out["goals"].append({"minute": mins[0] if mins else "", "name": name})
    return out


# ----- season appearances and goals (new) -------------------------------------------
# The club's own first-team pages count competitive games only (no friendlies or
# testimonials), which is how the magazine's For the Record page counts them too.
APPEARANCES_URL = "https://www.thebroch.online/appearances/1014"
GOALS_URL = "https://www.thebroch.online/goals/1015"
STATS_PAGES = {  # team -> (appearances page, goals page)
    "First Team": (APPEARANCES_URL, GOALS_URL),
    "Under 21s": ("https://www.thebroch.online/appearances/1032", "https://www.thebroch.online/goals/1034"),
    "Under 18s": ("https://www.thebroch.online/appearances/1033", "https://www.thebroch.online/goals/1035"),
}


def _season_value(soup: BeautifulSoup, season: str) -> str | None:
    sel = soup.find("select", {"name": "fsea"})
    for opt in sel.find_all("option") if sel else []:
        if clean(opt.get_text()) == season:
            return opt.get("value")
    return None


def _stat_table(html: str) -> list[list[str]]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    rows = []
    for tr in table.find_all("tr") if table else []:
        cells = [clean(td.get_text(" ")) for td in tr.find_all("td")]
        if len(cells) >= 3 and cells[0] and re.fullmatch(r"\d+", cells[-1]):
            rows.append(cells)
    return rows


def scrape_season_stats(season: str, team: str = "First Team") -> list[dict[str, Any]]:
    """Starts, sub appearances, total and goals for a season ('2026-2027') and team."""
    apps_url, goals_url = STATS_PAGES[team]
    first = fetch(apps_url)
    value = _season_value(BeautifulSoup(first, "html.parser"), season)
    if value is None:
        raise RuntimeError(f"Season {season} is not on the club's {team} appearances page")
    apps_html = fetch(apps_url, params={"fsea": value})
    goals_html = fetch(goals_url, params={"fsea": value})
    return merge_season_stats(_stat_table(apps_html), _stat_table(goals_html))


def merge_season_stats(apps: list[list[str]], goals: list[list[str]]) -> list[dict[str, Any]]:
    goal_map = {(g[1], g[0]): int(g[-1]) for g in goals}
    players = []
    for surname, forename, start, sub, total, *_ in apps:
        players.append({"name": clean(f"{forename} {surname}"), "start": int(start), "sub": int(sub),
                        "apps": int(total), "goals": goal_map.pop((forename, surname), 0)})
    for (forename, surname), n in goal_map.items():  # a scorer missing from the apps list
        players.append({"name": clean(f"{forename} {surname}"), "start": 0, "sub": 0, "apps": 0, "goals": n})
    players.sort(key=lambda p: (-p["apps"], -p["goals"], p["name"].split()[-1]))
    return players


# ----- Highland League table (from Brochfax) -------------------------------------------
HFL_TABLE_URL = "https://www.highlandfootballleague.com/LeagueTable/"
HFL_COMPETITION = "Breedon Highland Football League"


def _int(text: str) -> int | None:
    m = re.search(r"-?\d+", text or "")
    return int(m.group()) if m else None


def parse_hfl_table(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, Any]] = []
    for tr in soup.find_all("tr"):
        cells = [clean(td.get_text(" ")) for td in tr.find_all("td")]
        if len(cells) < 10 or not cells[0]:
            continue
        nums = [_int(c) for c in cells[1:10]]
        if any(n is None for n in nums):
            continue
        pos, p, w, d, l, gf, ga, gd, pts = nums
        rows.append({"pos": pos, "club": cells[0], "p": p, "w": w, "d": d, "l": l,
                     "gf": gf, "ga": ga, "gd": gd, "pts": pts})
    rows.sort(key=lambda r: r["pos"])
    return rows


def scrape_hfl_table() -> list[dict[str, Any]]:
    """The current Breedon Highland League table (the site's default competition)."""
    html = fetch(HFL_TABLE_URL)
    if HFL_COMPETITION.lower() not in html.lower():
        raise RuntimeError("The Highland League site is not showing the league table")
    return parse_hfl_table(html)
