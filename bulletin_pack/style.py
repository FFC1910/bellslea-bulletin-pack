"""House style shared with the bots: full dates, lowercase ordinals, UPPERCASE score blocks."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

BROCH = "Fraserburgh"


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def long_date(d: date) -> str:
    """Saturday 7th November"""
    return f"{d:%A} {ordinal(d.day)} {d:%B}"


def score_block_date(d: date) -> str:
    """SATURDAY 7th NOVEMBER (ordinal stays lowercase)"""
    return f"{d:%A}".upper() + f" {ordinal(d.day)} " + f"{d:%B}".upper()


def competition_label(raw: str, names: dict[str, str]) -> str:
    """'Aberdeenshire Cup (Final)' -> 'ABERDEENSHIRE CUP FINAL'; mapped names win."""
    if raw in names:
        return names[raw]
    base = re.sub(r"\s*\(.*?\)\s*", " ", raw).strip()
    stage = " ".join(re.findall(r"\((.*?)\)", raw))
    if base in names:
        base = names[base]
    return re.sub(r"\s+", " ", f"{base} {stage}").strip().upper()


def club_name(name: str) -> str:
    """'Brora Rangers FC' -> 'Brora Rangers'."""
    return re.sub(r"\s+F\.?C\.?$", "", name.strip())


def is_broch(name: str) -> bool:
    return club_name(name).lower() == BROCH.lower()


def scorer_list(goals: list[dict[str, str]]) -> str:
    """'Scott Barbour (2), Logan Watt and Sean Butcher' in order of first goal."""
    counts: dict[str, int] = {}
    for g in goals:
        counts[g["name"]] = counts.get(g["name"], 0) + 1
    parts = [f"{n} ({c})" if c > 1 else n for n, c in counts.items()]
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def standfirst(m: dict[str, Any]) -> str:
    """Filled-in UPPERCASE standfirst; the editor can overwrite it."""
    ffc, opp, rival = m["ffc"], m["opp"], m["opponent"]
    final = "final" in m["competition"].lower()
    where = f"IN THE {m['competition_label']}" if final else ""
    venue = f"AT {m['venue']}" if m.get("venue") else ""
    tail = " ".join(x for x in (where, venue) if x)
    extra = f" {m['extra']}" if m.get("extra") else ""
    if ffc > opp:
        first = f"{BROCH} defeated {rival} {ffc}-{opp}{extra}"
    elif ffc < opp:
        first = f"{BROCH} lost {ffc}-{opp}{extra} to {rival}"
    else:
        first = f"{BROCH} drew {ffc}-{opp}{extra} with {rival}"
    text = f"{first} {tail}".strip() + "."
    if m["goals"]:
        noun = "Goals" if len(m["goals"]) > 1 else "The goal"
        verb = "from" if len(m["goals"]) > 1 else "came from"
        text += f" {noun} {verb} {scorer_list(m['goals'])}."
    return text.upper()
