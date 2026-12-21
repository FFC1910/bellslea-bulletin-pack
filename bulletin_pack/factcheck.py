"""Checks a match report rewrite against the stored match data.

Plain text comparisons only: no AI service is called. Each finding is either a
"mismatch" (the text contradicts the data) or a "check" (worth a look, may be fine,
for example an opposition player's name or an opposition goal minute).
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from external import mentions

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
COMPETITIONS = ["Highland League Cup", "Aberdeenshire Cup", "Aberdeenshire Shield", "Scottish Cup",
                "Qualifying Cup", "Evolution Trophy", "Trust Trophy", "Challenge Cup"]
TARGET_WORDS = 450

# Overlapping pairs of capitalised words, so "Substitute Sean Butcher" also yields "Sean Butcher"
NAME_RE = re.compile(r"(?=\b([A-Z][a-z]+(?:-[A-Z][a-z]+)?)\s+((?:Mc|Mac|O')?[A-Z][a-z]+(?:-[A-Z][a-z]+)?)\b)")
CLUBS = ["Brora Rangers", "Inverurie Loco Works", "Formartine United", "Banks O Dee", "Clachnacuddin",
         "Strathspey Thistle", "Huntly", "Forres Mechanics", "Deveronvale", "Turriff United", "Buckie Thistle",
         "Keith", "Nairn County", "Wick Academy", "Lossiemouth", "Rothes", "Invergordon", "Brechin City",
         "Peterhead", "Cove Rangers", "Elgin City", "Inverness Caledonian Thistle", "Ross County",
         "Aberdeen", "Hall Russell United", "Montrose", "Stirling Albion", "Caledonian Braves", "Dundee"]
NOT_FIRST_NAMES = set(WEEKDAYS) | set(MONTHS) | {
    "The", "Fraserburgh", "Broch", "Bellslea", "Highland", "League", "Aberdeenshire", "Scottish",
    "Breedon", "Cup", "Shield", "After", "With", "When", "Then", "But", "And", "His", "Their", "It",
    "In", "On", "At", "For", "From", "Into", "Mark", "Head", "Boss", "Manager", "Captain", "Keeper",
    "Christie", "Recreation", "Victoria", "Kynoch", "Princess", "Harlaw", "Grant", "Mosset", "Station",
    "Substitute", "Sub", "Striker", "Defender", "Midfielder", "Winger", "Goalkeeper", "Skipper", "Teenager",
    "Youngster", "Veteran", "Forward", "Centre", "Left", "Right", "Full", "Fellow", "New", "Former", "Old",
    "Rangers", "United", "Thistle", "City", "County", "Academy", "Mechanics", "Loco", "Works", "Park",
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def _scores(text: str) -> list[str]:
    return [f"{a}-{b}" for a, b in re.findall(r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\b", text)]


def _minutes(text: str) -> list[tuple[int, str]]:
    """(position, minute) for '27th minute', '27 minutes', "27'", 'minute 27'."""
    out = []
    for rx in (r"\b(\d{1,3})(?:st|nd|rd|th)?[\s-]+minutes?\b", r"\b(\d{1,3})\s*(?:'|’)(?!\w)",
               r"\bminute\s+(\d{1,3})\b", r"\b(\d{1,3})\s*mins?\b"):
        for m in re.finditer(rx, text, re.IGNORECASE):
            out.append((m.start(), m.group(1)))
    return sorted(set(out))


def _same_sentence(text: str, a: int, b: int) -> bool:
    lo, hi = sorted((a, b))
    return not re.search(r"[.!?](?:\s|$)", text[lo:hi])


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'’-]+\b", text))


def check_report(text: str, match: dict[str, Any], squad: list[str] | None = None) -> dict[str, Any]:
    """Compare a report with a match (as built by build.match_record)."""
    findings: list[dict[str, str]] = []

    def add(level: str, msg: str) -> None:
        findings.append({"level": level, "text": msg})

    ffc, opp = match["ffc"], match["opp"]
    final_scores = {f"{ffc}-{opp}", f"{opp}-{ffc}"}
    ht = match.get("half_time") or ""
    ht_scores = set()
    if re.fullmatch(r"\d+-\d+", ht):
        a, b = ht.split("-")
        ht_scores = {f"{a}-{b}", f"{b}-{a}"}
    found = _scores(text)
    if not final_scores & set(found):
        add("mismatch", f"The final score {ffc}-{opp} isn't in the text.")
    for s in dict.fromkeys(found):
        if s not in final_scores | ht_scores:
            add("check", f"Score {s} appears in the text (final {ffc}-{opp}, half-time {ht or 'not recorded'}).")

    d = date.fromisoformat(match["date"])
    day = WEEKDAYS[d.weekday()]
    for w in WEEKDAYS:
        if re.search(rf"\b{w}\b", text) and w != day:
            add("mismatch", f"The text says {w}; the match was on a {day}.")
    for m in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(MONTHS)})\b", text):
        if (int(m.group(1)), MONTHS.index(m.group(2)) + 1) != (d.day, d.month):
            add("check", f"Date '{m.group(0)}' in the text; the match was on {d.day} {MONTHS[d.month - 1]}.")

    if not mentions(text, match["opponent"]):
        add("mismatch", f"The opponent, {match['opponent']}, isn't named.")

    comp = match["competition"]
    for c in COMPETITIONS:
        if re.search(rf"\b{re.escape(c)}\b", text, re.IGNORECASE) and c.lower() not in comp.lower():
            if not (c == "Aberdeenshire Cup" and "Shield" in comp):
                add("mismatch", f"The text mentions the {c}; this was {comp}.")
    if "final" in comp.lower() and not re.search(r"\bfinal\b", text, re.IGNORECASE):
        add("check", f"This was {comp}, but the text never says 'final'.")

    players = match["starters"] + match["subs"]
    lineup = {_norm(p["name"].split()[-1]): p for p in players}
    played = {_norm(p["name"].split()[-1]) for p in players if p.get("used", True)}
    squad_surnames = {_norm(n.split()[-1]): n for n in (squad or [])}
    flagged = set()
    for m in NAME_RE.finditer(text):
        first, last = m.group(1), m.group(2)
        if first in NOT_FIRST_NAMES or last in NOT_FIRST_NAMES:
            continue
        full = f"{first} {last}"
        key = _norm(last)
        if any(_norm(full) in _norm(c) for c in CLUBS + [match["opponent"]]):
            continue
        if full in flagged:
            continue
        flagged.add(full)
        if key in lineup:
            known = lineup[key]["name"]
            if _norm(known.split()[0]) != _norm(first):
                add("mismatch", f"'{full}': the Fraserburgh line-up has {known}.")
            elif key not in played:
                add("check", f"{known} was an unused sub.")
        elif key in squad_surnames:
            add("mismatch", f"{squad_surnames[key]} is in the squad but not in this match's line-up.")
        else:
            add("check", f"'{full}' isn't in the Fraserburgh line-up (opposition player or staff?).")

    goal_minutes: dict[str, list[str]] = {}
    for g in match["goals"]:
        goal_minutes.setdefault(g["name"], []).append(g["minute"].split("+")[0])
    known_minutes = {m for ms in goal_minutes.values() for m in ms}
    known_minutes |= {p[k].split("+")[0] for p in players for k in ("on", "off") if p.get(k)}
    mins = _minutes(text)
    for name, ms in goal_minutes.items():
        surname = name.split()[-1]
        if name.lower().startswith("own goal"):
            continue
        hits = [mt.start() for mt in re.finditer(rf"\b{re.escape(surname)}\b", text)]
        if not hits:
            add("mismatch", f"Scorer {name} isn't named.")
            continue
        near = {mn for pos, mn in mins if any(_same_sentence(text, pos, h) for h in hits)}
        if near and not near & set(ms):
            add("mismatch", f"{name} scored in minute {', '.join(ms)}; the text near his name says {', '.join(sorted(near, key=int))}.")
    for _, mn in mins:
        if mn not in known_minutes:
            add("check", f"Minute {mn} in the text matches no Fraserburgh goal or substitution (opposition goal?).")

    words = word_count(text)
    if words < TARGET_WORDS - 70 or words > TARGET_WORDS + 70:
        add("check", f"{words} words (target about {TARGET_WORDS}).")

    seen = set()
    unique = []
    for f in findings:
        if f["text"] not in seen:
            seen.add(f["text"])
            unique.append(f)
    return {"words": words, "findings": unique,
            "mismatches": sum(f["level"] == "mismatch" for f in unique)}


def format_comment(result: dict[str, Any], match: dict[str, Any]) -> str:
    title = f"{match['home_team']} {match['home_score']}-{match['away_score']} {match['away_team']}"
    lines = [f"**Fact-check: {title}, {match['date']}**", "",
             f"Word count: {result['words']} (target about {TARGET_WORDS}).", ""]
    mism = [f for f in result["findings"] if f["level"] == "mismatch"]
    checks = [f for f in result["findings"] if f["level"] == "check" and "words (target" not in f["text"]]
    if not mism and not checks:
        lines.append("No problems found against the match data.")
    if mism:
        lines.append("Mismatches:")
        lines += [f"- {f['text']}" for f in mism]
        lines.append("")
    if checks:
        lines.append("Worth a look:")
        lines += [f"- {f['text']}" for f in checks]
        lines.append("")
    lines.append("To change the text, edit the issue body; it is checked again and re-saved.")
    return "\n".join(lines)
