"""Highlights from the club's YouTube channel and links to P&J match reports.

Both are best-effort: if a site can't be read, the pack is still built and the checklist
says what to look up by hand.
"""
from __future__ import annotations

import difflib
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

import requests

from thebroch import HEADERS

PJ_HIGHLAND_LEAGUE = "https://www.pressandjournal.co.uk/category/sport/football/highland-league/"
PJ_FEED = PJ_HIGHLAND_LEAGUE + "feed/"
YT_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id={}"

NS = {"a": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/",
      "yt": "http://www.youtube.com/xml/schemas/2015"}


def _key(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def opponent_words(opponent: str) -> list[str]:
    """Words that identify an opponent in a headline: 'Banks O Dee' -> ['banksodee', 'banks']."""
    stop = {"fc", "united", "city", "county", "thistle", "rangers", "athletic", "b"}
    words = [w for w in re.findall(r"[A-Za-z]+", opponent) if w.lower() not in stop and len(w) > 2]
    keys = [_key(opponent)] + [_key(w) for w in words]
    return [k for k in dict.fromkeys(keys) if k]


def mentions(text: str, opponent: str) -> bool:
    k = _key(text)
    return any(w in k for w in opponent_words(opponent))


# ----- YouTube highlights (Nicky Cordiner's channel) --------------------------------
# YouTube's feed only lists a channel's newest 15 uploads, and the channel posts other clubs'
# games too, so every daily run saves the Fraserburgh videos it sees in data/highlights.json and
# the pack looks them up there.
CHANNEL_PAGE = "https://www.youtube.com/{}"


def is_broch(title: str) -> bool:
    """Title mentions Fraserburgh (allowing for typos like 'Fraesrburgh') or the Broch."""
    words = re.findall(r"[a-z]+", title.lower())
    if "broch" in words:
        return True
    return any(difflib.SequenceMatcher(None, w, "fraserburgh").ratio() >= 0.8 for w in words if len(w) >= 9)


def resolve_channel_id(handle: str) -> str:
    """'@nickycordiner' -> 'UC...', read from the channel page."""
    resp = requests.get(CHANNEL_PAGE.format(handle), headers={**HEADERS, "Accept-Language": "en-GB"}, timeout=30)
    resp.raise_for_status()
    m = (re.search(r'"(?:externalId|channelId)":"(UC[\w-]{22})"', resp.text)
         or re.search(r'youtube\.com/channel/(UC[\w-]{22})', resp.text))
    if not m:
        raise RuntimeError(f"couldn't find the channel ID for {handle}")
    return m.group(1)


def youtube_videos(channel_id: str) -> list[dict[str, str]]:
    resp = requests.get(YT_FEED.format(channel_id), headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return parse_youtube_feed(resp.text)


def parse_youtube_feed(xml: str) -> list[dict[str, str]]:
    root = ET.fromstring(xml)
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.find("yt:videoId", NS)
        if vid is None:
            continue
        out.append({
            "video_id": vid.text, "title": e.findtext("a:title", "", NS),
            "url": f"https://youtu.be/{vid.text}",
            "published": (e.findtext("a:published", "", NS) or "")[:10],
            "thumb": f"https://i.ytimg.com/vi/{vid.text}/hqdefault.jpg",
        })
    return out


def update_highlights(store: dict[str, Any], handle: str) -> int:
    """Add the channel's latest Fraserburgh videos to the store; returns how many were new."""
    if store.get("channel") != handle or not store.get("channel_id"):
        store["channel"], store["channel_id"] = handle, resolve_channel_id(handle)
    known = {v["video_id"] for v in store.setdefault("videos", [])}
    new = [v for v in youtube_videos(store["channel_id"]) if v["video_id"] not in known and is_broch(v["title"])]
    store["videos"].extend(new)
    store["videos"].sort(key=lambda v: v.get("published", ""), reverse=True)
    return len(new)


def find_highlights(videos: list[dict[str, str]], match_day: date, opponent: str,
                    days_after: int = 21, skip: set[str] | None = None) -> dict[str, str] | None:
    """The Fraserburgh video for this match: one tagged with its date, else the first upload
    naming the opponent from match day to `days_after` days later. Videos in `skip` (already
    given to another game) are passed over."""
    videos = [v for v in videos if v.get("url") not in (skip or set())]
    for v in videos:
        if v.get("match_date") == match_day.isoformat():
            return v
    best = None
    for v in videos:
        try:
            pub = datetime.fromisoformat(v["published"]).date()
        except ValueError:
            continue
        if not (match_day <= pub <= match_day + timedelta(days=days_after)):
            continue
        if is_broch(v["title"]) and mentions(v["title"], opponent) and (best is None or pub < best[0]):
            best = (pub, v)
    return best[1] if best else None


def download(url: str, path: str) -> bool:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        with open(path, "wb") as fh:
            fh.write(resp.content)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: could not download {url}: {exc}")
        return False


# ----- Press and Journal ------------------------------------------------------------
def pj_articles() -> list[dict[str, str]] | None:
    """Recent P&J Highland League articles, or None if the site blocks the request.

    The P&J site sits behind a Cloudflare bot check, so this often returns None; the
    checklist then gives search links instead.
    """
    try:
        resp = requests.get(PJ_FEED, headers=HEADERS, timeout=30)
        if resp.status_code != 200 or "<rss" not in resp.text[:500]:
            return None
        root = ET.fromstring(resp.text)
    except Exception:  # noqa: BLE001
        return None
    items = []
    for it in root.iter("item"):
        items.append({"title": it.findtext("title", ""), "url": it.findtext("link", ""),
                      "published": it.findtext("pubDate", "")})
    return items


def pj_matches(articles: list[dict[str, str]], match_day: date, opponent: str) -> list[dict[str, str]]:
    out = []
    for a in articles:
        try:
            pub = datetime.strptime(a["published"][:16], "%a, %d %b %Y").date()
        except ValueError:
            pub = None
        if pub is not None and not (match_day <= pub <= match_day + timedelta(days=3)):
            continue
        if mentions(a["title"], "Fraserburgh") or mentions(a["title"], opponent):
            out.append(a)
    return out


def pj_search_url(opponent: str) -> str:
    q = f'site:pressandjournal.co.uk/fp/sport/football/highland-league Fraserburgh "{opponent}"'
    return "https://www.google.com/search?q=" + quote_plus(q)


def match_links(m: dict[str, Any], articles: list[dict[str, str]] | None) -> dict[str, Any]:
    d = date.fromisoformat(m["date"])
    return {
        "pj_found": pj_matches(articles, d, m["opponent"]) if articles is not None else None,
        "pj_search": pj_search_url(m["opponent"]),
    }


# ----- Under 21 / Under 18 tables kept by Brochfax -----------------------------------
BROCHFAX_TABLE = "https://raw.githubusercontent.com/FFC1910/weekly-ceefax-review/main/data/{}_table.json"


def brochfax_table(key: str) -> list[dict[str, Any]]:
    """The U21 or U18 table Brochfax reads from your COMET Live screenshots."""
    resp = requests.get(BROCHFAX_TABLE.format(key), timeout=30)
    resp.raise_for_status()
    return resp.json()["rows"]
