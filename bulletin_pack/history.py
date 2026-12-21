"""History feature: a random cup final Fraserburgh won that the magazine hasn't featured.

Candidates are the deciding matches linked from the archive's Club Honours page
(thebrocharchive.co.uk/honours.php) in "Winners" rows of cup, shield and trophy competitions.
Finals already featured are in static/history_used.csv; each new pick is added there.
"""
from __future__ import annotations

import csv
import random
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup, Tag

ARCHIVE = "https://thebrocharchive.co.uk/"
HONOURS_URL = ARCHIVE + "honours.php"
MATCH_URL = ARCHIVE + "matchdetails.php?id={}"
BNA_SEARCH = "https://www.britishnewspaperarchive.co.uk/search/results/{start}/{end}?basicsearch={q}&exactsearch=false&retrievecountrycounts=false"
USED_FIELDS = ["match_id", "season", "competition", "match_date", "opponent", "issue"]
CUP_WORDS = ("cup", "shield", "trophy")


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("\xa0", " ")).strip()


# ----- candidates ---------------------------------------------------------------------
def parse_honours(html: str) -> list[dict[str, str]]:
    """Every cup final won: [{'match_id', 'season', 'competition'}], from the honours tables."""
    soup = BeautifulSoup(html, "html.parser")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if len(cells) < 3:
            continue
        comp, honour = clean(cells[0].get_text()), clean(cells[1].get_text()).lower()
        if honour != "winners" or not any(w in comp.lower() for w in CUP_WORDS):
            continue
        for a in cells[2].find_all("a", href=True):
            m = re.search(r"matchdetails\.php\?id=(\d+)", a["href"])
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                out.append({"match_id": m.group(1), "season": clean(a.get_text()), "competition": comp})
    return out


def season_start(season: str) -> int:
    m = re.match(r"(\d{4})", season)
    return int(m.group(1)) if m else 0


# ----- a match page -------------------------------------------------------------------
def _heading(soup: BeautifulSoup, name: str, text: str) -> Tag | None:
    for h in soup.find_all(name):
        if clean(h.get_text()).lower() == text.lower():
            return h
    return None


def _list_after(h: Tag) -> list[Tag]:
    ul = h.find_next(["ul", "ol"])
    return ul.find_all("li", recursive=False) if ul else []


def parse_match(html: str) -> dict[str, Any]:
    """Facts from a matchdetails.php page: teams, score, penalties, date, venue, stage, scorers,
    the Fraserburgh line-up and subs, the archive's short report and whether it has a photo."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, Any] = {"home": "", "away": "", "home_score": None, "away_score": None, "competition": "",
                           "stage": "", "date": "", "venue": "", "neutral": False, "penalties": "",
                           "scorers": [], "starting": [], "subs": [], "manager": "", "report": "",
                           "has_photo": False}
    title = clean(soup.title.get_text()) if soup.title else ""
    # "Keith 1–2 Fraserburgh FC | Aberdeenshire Shield | 24 Nov 1999 | Fraserburgh FC Archive"
    m = re.match(r"^(.+?)\s+(\d+)\s*[–-]\s*(\d+)\s+(.+?)\s*\|\s*(.+?)\s*\|\s*(\d{1,2} \w{3,9} \d{4})", title)
    if m:
        out.update(home=m.group(1), home_score=int(m.group(2)), away_score=int(m.group(3)), away=m.group(4),
                   competition=m.group(5))
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                out["date"] = datetime.strptime(m.group(6), fmt).date().isoformat()
                break
            except ValueError:
                pass

    h1 = soup.find("h1")
    header = h1.parent if h1 is not None else None
    if header is not None:
        for el in header.find_all(True):
            t = clean(el.get_text())
            if out["competition"] and t.startswith(out["competition"]) and "·" in t and not el.find(True):
                out["stage"] = clean(t.split("·", 1)[1])
            p = re.match(r"^Penalties:\s*(\d+)\s*[–-]\s*(\d+)$", t)
            if p and not el.find(True):
                out["penalties"] = f"{p.group(1)}-{p.group(2)}"
        for a in header.find_all("a", href=True):
            if "player.php" in a["href"] and not a.find_parent("h1"):
                out["scorers"].append(clean(a.get_text()))
        # The date-and-venue strip ("6 May 2006 | Kynoch Park, Keith · Neutral venue"). The date can
        # carry hidden extra text ("Saturday, 6 May 2006"), so the venue is the first piece of
        # text in the strip with no year in it.
        meta = header.find(class_=re.compile(r"match-meta"))
        if meta is None:
            date_el = next((el for el in header.find_all(True)
                            if re.search(r"\b\d{1,2} \w{3,9} \d{4}\b", clean(el.get_text()))
                            and not el.find("a") and el.name != "h1"
                            and len(clean(el.get_text())) < 40), None)
            meta = date_el.parent if date_el is not None else None
            while meta is not None and meta is not header and len(list(meta.stripped_strings)) < 2:
                meta = meta.parent
        parts = [clean(c.get_text(" ")) if isinstance(c, Tag) else clean(str(c))
                 for c in (meta.children if meta is not None else [])]
        for text in parts:
            if not text or re.search(r"\b\d{4}\b", text) or not re.search(r"[A-Za-z]", text):
                continue
            if text.lower().strip("· ") in ("neutral venue", "home", "away"):
                out["neutral"] = out["neutral"] or "neutral" in text.lower()
                continue
            out["neutral"] = out["neutral"] or "neutral" in text.lower()
            out["venue"] = clean(re.split(r"\s*·\s*", text)[0]).rstrip(".")
            break
        if meta is not None and "neutral venue" in clean(meta.get_text(" ")).lower():
            out["neutral"] = True

    # The Fraserburgh line-up: everything after the "Fraserburgh FC" team heading up to the next
    # h2 (the other team or the next section), read in page order so wrappers don't matter.
    ffc = next((h for h in soup.find_all("h2") if clean(h.get_text()).lower().startswith("fraserburgh")
                and h.find_next("h3") is not None), None)
    if ffc is not None:
        label = ""
        for el in ffc.find_all_next(["h2", "h3", "li"]):
            if el.name == "h2":
                break
            if el.name == "h3":
                # "Fraserburgh FC · Starting XI": the team name is there for phones only
                label = clean(el.get_text()).lower().split("·")[-1].strip()
                continue
            a = el.find("a")
            if a is None:
                continue
            name = clean(a.get_text())
            if label == "starting xi":
                num = clean(el.get_text(" ")).replace(name, "").strip()
                out["starting"].append({"no": num, "name": name})
            elif label.startswith("subs"):
                out["subs"].append(name)
            elif label == "manager" and not out["manager"]:
                out["manager"] = name

    rep = _heading(soup, "h2", "Match report")
    if rep is not None:
        head = clean(rep.get_text())
        for anc in rep.parents:
            text = clean(anc.get_text(" "))
            if len(text) > len(head) + 3:
                out["report"] = clean(text[text.find(head) + len(head):]) if head in text else text
                break
    out["has_photo"] = bool(soup.find("a", href=re.compile(r"images/matches/\d+\.jpg")))
    return out


# ----- picking ------------------------------------------------------------------------
def load_used(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_used(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=USED_FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in USED_FIELDS} for r in rows)


def choose(candidates: list[dict[str, str]], used_ids: set[str], today: date, min_years: int,
           seed: str) -> dict[str, str] | None:
    """A random final not yet used and at least `min_years` seasons old. The seed (issue number
    plus rerolls) keeps a pick the same when a pack is rebuilt."""
    pool = [c for c in candidates if c["match_id"] not in used_ids
            and season_start(c["season"]) <= today.year - min_years]
    return random.Random(seed).choice(pool) if pool else None


def magazine_season(season: str) -> str:
    """'1999-2000' -> '1999/00'."""
    m = re.match(r"(\d{4})-(\d{4})", season)
    return f"{m.group(1)}/{m.group(2)[-2:]}" if m else season


def ffc_view(m: dict[str, Any]) -> dict[str, Any]:
    """Score and opponent from Fraserburgh's side."""
    ffc_home = m["home"].lower().startswith("fraserburgh")
    us, them = (m["home_score"], m["away_score"]) if ffc_home else (m["away_score"], m["home_score"])
    opponent = m["away"] if ffc_home else m["home"]
    side = "N" if m["neutral"] else ("H" if ffc_home else "A")
    score = f"{us}-{them}" + (f" ({m['penalties']} on penalties)" if m["penalties"] else "")
    return {"opponent": opponent, "side": side, "score": score, "us": us, "them": them}


def bna_url(match_day: str, opponent: str, days: int = 3) -> str:
    d = date.fromisoformat(match_day)
    end = date.fromordinal(d.toordinal() + days)
    words = re.sub(r"[^A-Za-z ]", " ", opponent).split()
    q = " ".join(["fraserburgh"] + [w.lower() for w in words if w.lower() not in ("fc",)][:2])
    return BNA_SEARCH.format(start=d.isoformat(), end=end.isoformat(), q=quote(q))


def feature(pick: dict[str, str], page: dict[str, Any]) -> dict[str, Any]:
    v = ffc_view(page)
    comp = page["competition"] or pick["competition"]
    stage = page["stage"] or "Final"
    return {
        "match_id": pick["match_id"], "season": magazine_season(pick["season"]),
        "match_date": page["date"], "opponent": v["opponent"], "side": v["side"],
        "competition": f"{comp} {stage.lower()}" if stage.lower() == "final" else f"{comp} ({stage})",
        "score": v["score"], "venue": page["venue"],
        "scorers": ", ".join(page["scorers"]),
        "lineup_text": "; ".join(p["name"] for p in page["starting"]),
        "subs_text": "; ".join(page["subs"]),
        "manager": page["manager"], "archive_note": page["report"],
        "archive_url": MATCH_URL.format(pick["match_id"]),
        "photo_url": f"{ARCHIVE}images/matches/{pick['match_id']}.jpg" if page["has_photo"] else "",
        "bna_search_url": bna_url(page["date"], v["opponent"]) if page["date"] else "",
    }
