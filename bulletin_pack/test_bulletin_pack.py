"""Offline tests, using saved thebroch.online pages from November 2026."""
from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from bs4 import BeautifulSoup  # noqa: E402

import build  # noqa: E402
import external  # noqa: E402
import factcheck  # noqa: E402
import history  # noqa: E402
import icon  # noqa: E402
import lineups  # noqa: E402
import roundup  # noqa: E402
import bbc  # noqa: E402
import covers  # noqa: E402
import cover  # noqa: E402
import report_issue  # noqa: E402
import schedule  # noqa: E402
import style  # noqa: E402
import thebroch  # noqa: E402

FIX = HERE / "test_fixtures"
CONFIG = {"pack_dir_windows": r"G:\My Drive\2026-27 Broch\Bellslea Bulletin 2026-27\datapack",
          "youtube_channel_id": "x", "smugmug_url": "https://example.invalid",
          "competition_names": {"Highland League": "BREEDON HIGHLAND LEAGUE"}}


def page(name: str) -> dict:
    return thebroch.parse_match_page((FIX / name).read_text("utf-8"))


def nov_rows() -> list[dict]:
    soup = BeautifulSoup((FIX / "results_2026_11.html").read_text("utf-8"), "html.parser")
    return thebroch.parse_match_rows(soup, date(2026, 11, 1), date(2026, 11, 30))


class MatchPage(unittest.TestCase):
    def test_final(self):
        p = page("match_20261127_formartine.html")
        self.assertEqual((p["home_team"], p["home_score"], p["away_score"], p["away_team"]),
                         ("Fraserburgh", 2, 1, "Formartine United"))
        self.assertEqual(p["competition"], "Aberdeenshire Cup (Final)")
        self.assertEqual((p["venue"], p["venue_note"], p["half_time"]), ("The Haughs", "Neutral venue", "1-0"))
        self.assertEqual(len(p["starters"]), 11)
        self.assertEqual(p["starters"][0], {"no": "1", "name": "Rodrigo Vitols", "goals": [], "off": "",
                                            "on": "", "replaced": "", "used": True})
        butcher = next(s for s in p["subs"] if s["name"] == "Sean Butcher")
        self.assertEqual((butcher["on"], butcher["replaced"], butcher["goals"]), ("80", "Scott Barbour", ["83"]))
        self.assertFalse(next(s for s in p["subs"] if s["name"] == "Liam Gordon")["used"])
        self.assertEqual(p["goals"], [{"minute": "15", "name": "Logan Watt"}, {"minute": "83", "name": "Sean Butcher"}])

    def test_away_game_order_comes_from_title(self):
        p = page("match_20261121_invergordon.html")
        self.assertEqual((p["home_team"], p["home_score"], p["away_score"], p["away_team"]),
                         ("Invergordon", 0, 7, "Fraserburgh"))
        self.assertEqual(len(p["goals"]), 7)


class ResultsList(unittest.TestCase):
    def test_first_team_rows(self):
        ft = schedule.first_team(nov_rows())
        self.assertEqual([r["date"] for r in ft], ["2026-11-07", "2026-11-14", "2026-11-21", "2026-11-27"])
        self.assertEqual((ft[2]["ffc"], ft[2]["opp"], ft[2]["side"]), (7, 0, "A"))


class Schedule(unittest.TestCase):
    def test_spec_examples(self):
        for match_day, build_day, pub in [(date(2026, 11, 27), date(2026, 11, 30), date(2026, 12, 3)),
                                          (date(2027, 1, 30), date(2027, 2, 1), date(2027, 2, 4)),
                                          (date(2027, 2, 27), date(2027, 3, 1), date(2027, 3, 4)),
                                          (date(2026, 12, 19), date(2026, 12, 21), date(2026, 12, 24))]:
            self.assertEqual(schedule.build_day_after(match_day), build_day)
            self.assertEqual(schedule.publish_day(build_day), pub)

    def test_monday_match_builds_next_monday(self):
        self.assertEqual(schedule.build_day_after(date(2027, 3, 29)), date(2027, 4, 5))

    def test_due(self):
        rows = nov_rows()
        self.assertEqual(schedule.due_month(rows, date(2026, 11, 30)), (2026, 11, date(2026, 11, 27)))
        self.assertIsNone(schedule.due_month(rows, date(2026, 11, 29)))
        self.assertEqual(schedule.due_month(rows, date(2026, 12, 2))[2], date(2026, 11, 27))  # catch-up
        self.assertIsNone(schedule.due_month(rows, date(2026, 12, 3)))  # publication day: too late

    def test_postponed_game_is_ignored(self):
        rows = nov_rows() + [{"date": "2026-11-28", "team": "First Team", "status": "P-P", "ffc": None}]
        self.assertEqual(schedule.last_match_of_month(rows, 2026, 11), date(2026, 11, 27))

    def test_labels(self):
        self.assertEqual(schedule.season_of(date(2027, 1, 9)), "2026-2027")
        self.assertEqual(schedule.magazine_season("2026-2027"), "2026/27")
        self.assertEqual(build.month_label(2026, 12), "JANUARY 2027")


class Style(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(style.score_block_date(date(2026, 11, 7)), "SATURDAY 7th NOVEMBER")
        self.assertEqual(style.long_date(date(2026, 11, 22)), "Sunday 22nd November")

    def test_competitions(self):
        names = CONFIG["competition_names"]
        self.assertEqual(style.competition_label("Highland League", names), "BREEDON HIGHLAND LEAGUE")
        self.assertEqual(style.competition_label("Aberdeenshire Cup (Final)", names), "ABERDEENSHIRE CUP FINAL")

    def test_standfirst(self):
        row = next(r for r in nov_rows() if r["date"] == "2026-11-27")
        m = build.match_record(row, page("match_20261127_formartine.html"), CONFIG)
        self.assertEqual(style.standfirst(m), "FRASERBURGH DEFEATED FORMARTINE UNITED 2-1 IN THE ABERDEENSHIRE "
                                              "CUP FINAL AT THE HAUGHS. GOALS FROM LOGAN WATT AND SEAN BUTCHER.")


class FactCheck(unittest.TestCase):
    def setUp(self):
        row = next(r for r in nov_rows() if r["date"] == "2026-11-27")
        self.m = build.match_record(row, page("match_20261127_formartine.html"), CONFIG)

    def test_clean_report(self):
        text = ("Fraserburgh won the Aberdeenshire Cup final on Friday night, beating Formartine United 2-1. "
                "Logan Watt scored in the 15th minute. Sean Butcher came off the bench to score the winner "
                "in the 83rd minute.")
        r = factcheck.check_report(text, self.m)
        self.assertEqual(r["mismatches"], 0, r["findings"])

    def test_mistakes(self):
        text = ("Fraserburgh beat Formartine United 3-1 on Saturday. Logan Watt scored in the 20th minute "
                "and Scott Barbor added another.")
        r = factcheck.check_report(text, self.m)
        msgs = " | ".join(f["text"] for f in r["findings"])
        self.assertIn("final score 2-1", msgs)
        self.assertIn("Saturday", msgs)
        self.assertIn("minute 15", msgs)
        self.assertIn("Sean Butcher isn't named", msgs)

    def test_wrong_first_name(self):
        r = factcheck.check_report("Formartine United lost 2-1. Lewis Watt scored.", self.m)
        self.assertTrue(any("Logan Watt" in f["text"] for f in r["findings"]))


class ReportIssue(unittest.TestCase):
    def test_dates(self):
        today = date(2026, 12, 21)
        for title, body, want in [("2026-12-05", "Text", "2026-12-05"), ("report", "5/12/26\nText", "2026-12-05"),
                                  ("Report", "Saturday 5th December\n\nText", "2026-12-05"),
                                  ("Rothes 5th December 2026", "Text", "2026-12-05")]:
            d, text = report_issue.split_issue(title, body, today)
            self.assertEqual(d.isoformat(), want)
            self.assertEqual(text, "Text")

    def test_prose_first_line_is_kept(self):
        d, text = report_issue.split_issue("2026-12-05", "On Saturday 5th December the Broch won.", date(2026, 12, 21))
        self.assertTrue(text.startswith("On Saturday"))


class History(unittest.TestCase):
    def setUp(self):
        self.cands = history.parse_honours((FIX / "archive_honours.html").read_text("utf-8"))

    def test_candidates_are_cup_wins_only(self):
        ids = [c["match_id"] for c in self.cands]
        self.assertEqual(ids, ["1321", "3223", "10", "4072", "2648", "2988"])  # no league titles, no runners-up

    def test_choose_skips_used_and_recent(self):
        used = {"10", "2648", "2988"}
        picks = {history.choose(self.cands, used, date(2026, 12, 21), 10, str(i))["match_id"] for i in range(30)}
        self.assertEqual(picks, {"1321", "3223"})
        self.assertEqual(history.choose(self.cands, used, date(2026, 12, 21), 10, "36-0"),
                         history.choose(self.cands, used, date(2026, 12, 21), 10, "36-0"))
        self.assertIsNone(history.choose(self.cands, used | {"1321", "3223"}, date(2026, 12, 21), 10, "x"))

    def test_match_page(self):
        m = history.parse_match((FIX / "archive_match_2648.html").read_text("utf-8"))
        self.assertEqual((m["date"], m["venue"], m["neutral"], m["penalties"], m["stage"]),
                         ("1991-11-27", "Christie Park, Huntly", True, "4-3", "Final"))
        self.assertEqual(m["scorers"], ["Andy Lavelle", "Davie Robertson"])
        self.assertEqual(m["starting"][0], {"no": "1", "name": "Billy Gordon"})
        self.assertEqual(m["subs"], ["Stephen Sutherland", "Scott Murray"])

    def test_venue_with_hidden_weekday(self):
        m = history.parse_match((FIX / "archive_match_3223.html").read_text("utf-8"))
        self.assertEqual((m["date"], m["venue"], m["neutral"], m["stage"]), ("2006-05-06", "Kynoch Park, Keith", True, "Final"))

    def test_lineup_with_wrapped_headings(self):
        m = history.parse_match((FIX / "archive_match_3223_wrapped.html").read_text("utf-8"))
        self.assertEqual((m["starting"], m["subs"], m["manager"], m["report"]),
                         ([{"no": "4", "name": "Marc Dickson"}], ["Dean Elrick"], "Charlie Duncan",
                          "Played at Kynoch Park."))

    def test_live_markup(self):
        m = history.parse_match((FIX / "archive_match_3223_live.html").read_text("utf-8"))
        self.assertEqual(len(m["starting"]), 11)
        self.assertEqual(m["starting"][9], {"no": "10", "name": "Graham Johnston"})
        self.assertEqual((m["venue"], m["neutral"], m["date"]), ("Kynoch Park, Keith", True, "2006-05-06"))

    def test_seed_list(self):
        used = history.load_used(HERE.parent / "static" / "history_used.csv")
        self.assertEqual(len(used), 9)

    def test_bna_link(self):
        self.assertEqual(history.bna_url("1999-11-24", "Keith"),
                         "https://www.britishnewspaperarchive.co.uk/search/results/1999-11-24/1999-11-27"
                         "?basicsearch=fraserburgh%20keith&exactsearch=false&retrievecountrycounts=false")


class Icon(unittest.TestCase):
    def setUp(self):
        self.p = icon.parse_player((FIX / "archive_player_682.html").read_text("utf-8"))

    def test_profile(self):
        p = self.p
        self.assertEqual((p["name"], p["apps"], p["starts_subs"], p["goals"]), ("Kieran Simpson", 227, "208 (19)", 26))
        self.assertEqual((p["born"], p["signed"], p["left"]), ("23 Dec 2000", "22 Aug 2015", ""))
        self.assertTrue(p["photo_licensed"])

    def test_honours_use_the_finals_season(self):
        groups, _ = icon.honours_and_milestones(self.p, {"3781": "2019-2020", "3872": "2022-2023"}, {})
        self.assertEqual(groups[0], {"competition": "Aberdeenshire Cup",
                                     "seasons": ["2019-2020", "2022-2023", "2026-2027"]})
        self.assertIn({"competition": "Highland League", "seasons": ["2021-2022"]}, groups)

    def test_milestones(self):
        _, ms = icon.honours_and_milestones(self.p, {}, {"3872": ["Kieran Simpson"]})
        self.assertEqual(ms[0], ("2018", "Debut vs Fort William"))
        self.assertIn(("2022", "100th appearance vs Banks O Dee"), ms)
        self.assertIn(("2022", "Aberdeenshire Cup winner, scored in the final vs Formartine United"), ms)
        self.assertIn(("2021-22", "Highland League winner"), ms)
        rec = icon.icon_record("682", self.p, *icon.honours_and_milestones(self.p, {}, {}), "")
        self.assertTrue(rec["milestones_text"].startswith("2018 | Debut vs Fort William | 2018 | First goal"))


class Lineups(unittest.TestCase):
    def setUp(self):
        row = next(r for r in nov_rows() if r["date"] == "2026-11-27")
        self.m = build.match_record(row, page("match_20261127_formartine.html"), CONFIG)

    def test_merge_keeps_club_site_events(self):
        posted = {"source": "BBC Sport", "starters": [{"number": 1, "name": "Rodrigo Vitols"},
                                                      {"number": 4, "name": "Jamie MacLellan"},
                                                      {"number": 14, "name": "Logan Watt"}],
                  "subs": [{"number": 16, "name": "Sean Butcher"}, {"number": 99, "name": "New Lad"}]}
        merged, notes = lineups.merge(self.m, posted)
        watt = merged["starters"][2]
        self.assertEqual((watt["no"], watt["goals"], watt["off"]), ("14", ["15"], "68"))
        self.assertEqual(merged["subs"][0]["no"], "16")  # was 17 on the club site
        self.assertEqual(merged["starters"][1]["name"], "Jamie Maclellan")  # club site spelling, bot's number
        self.assertTrue(any("New Lad" in n for n in notes))
        self.assertTrue(any("not the matchday graphic" in n for n in notes))
        self.assertTrue(any("corrected" in n for n in notes))

    def test_two_sims_need_first_names(self):
        m = {**self.m, "starters": [{"no": "2", "name": "Will Sim", "goals": []},
                                    {"no": "3", "name": "Greg Sim", "goals": ["10"]}], "subs": []}
        merged, _ = lineups.merge(m, {"starters": [{"number": 6, "name": "G. Sim"}, {"number": 2, "name": "W Sim"}],
                                      "subs": []})
        self.assertEqual([(p["name"], p["no"]) for p in merged["starters"]], [("Greg Sim", "6"), ("Will Sim", "2")])
        self.assertEqual(merged["starters"][0]["goals"], ["10"])

    def test_duplicates(self):
        self.assertEqual(lineups.duplicate_numbers([{"no": "16"}, {"no": "20"}, {"no": "16"}, {"no": "20"}, {"no": "1"}]),
                         ["16", "20"])

    def test_no_token(self):
        old = os.environ.pop("MATCHDAY_LINEUPS_TOKEN", None)
        try:
            with self.assertRaises(lineups.NoToken):
                lineups.fetch_posted("2026-12-05", "FFC1910/broch-matchday-bot", token="")
        finally:
            if old is not None:
                os.environ["MATCHDAY_LINEUPS_TOKEN"] = old


class Roundup(unittest.TestCase):
    def setUp(self):
        self.games = roundup.parse_fixtures((FIX / "hfl_fixtures_2026_12.html").read_text("utf-8"))
        self.table = [{"pos": i + 1, "club": c, "p": p, "w": w, "d": d, "l": l, "gf": gf, "ga": ga, "gd": gf - ga, "pts": pts}
                      for i, (c, p, w, d, l, gf, ga, pts) in enumerate([
                          ("Brora Rangers FC", 20, 14, 6, 0, 69, 22, 48), ("Inverurie Loco Works FC", 21, 14, 5, 2, 49, 29, 47),
                          ("Fraserburgh FC", 22, 13, 7, 2, 57, 22, 46), ("Rothes FC", 20, 1, 1, 18, 12, 76, 4)])]

    def test_parse(self):
        self.assertEqual(len(self.games), 29)
        first = self.games[0]
        self.assertEqual((first["date"], first["home"], first["hg"], first["ag"], first["away"]),
                         ("2026-12-04", "Banks o' Dee", 0, 1, "Buckie Thistle"))
        self.assertIn("R Davidson Highland League Cup", {g["competition"] for g in self.games})

    def test_store_and_league_only(self):
        store = {}
        self.assertEqual(roundup.merge_results(store, self.games), 22)  # unplayed ones skipped
        self.assertEqual(roundup.merge_results(store, self.games), 0)
        league = roundup.league_games(store, "2026-11-30", "2026-12-31")
        self.assertEqual(len(league), 19)

    def test_table_before(self):
        league = [g for g in self.games if g["competition"] == roundup.LEAGUE and g["hg"] is not None]
        before = {r["club"]: r for r in roundup.table_before(self.table, league)}
        self.assertEqual((before["Fraserburgh"]["p"], before["Fraserburgh"]["pts"]), (19, 37))

    def test_draft(self):
        store = {}
        roundup.merge_results(store, self.games)
        text = roundup.draft_roundup(self.table, roundup.league_games(store, "2026-11-30", "2026-12-31"), "December")
        self.assertIn("Fraserburgh won all 3 of their league games in December, scoring 9 and conceding 2", text)
        self.assertIn("Forres Mechanics 6-7 Inverurie Loco Works", text)

    def test_openers(self):
        row = next(r for r in nov_rows() if r["date"] == "2026-11-27")
        final = build.match_record(row, page("match_20261127_formartine.html"), CONFIG)
        row = next(r for r in nov_rows() if r["date"] == "2026-11-21")
        away = build.match_record(row, page("match_20261121_invergordon.html"), CONFIG)
        self.assertEqual(roundup.describe(away), "a comprehensive 7-0 win over Invergordon away from home")
        self.assertEqual(roundup.describe(final),
                         "lifting the Aberdeenshire Cup with a 2-1 win over Formartine United in the final at The Haughs")
        lines = roundup.opener_lines([away, final], "November")
        self.assertTrue(lines[0].startswith("November began with a comprehensive 7-0 win over Invergordon"))

    def test_period(self):
        self.assertEqual(build.period_name("2026-12-04", "2026-12-19"), "December")
        self.assertEqual(build.period_name("2026-12-04", "2027-01-30"), "December and January")


class BBC(unittest.TestCase):
    def setUp(self):
        self.games = bbc.parse_month((FIX / "bbc_hfl_2026_11.html").read_text("utf-8"))

    def test_parse(self):
        played = [g for g in self.games if g["status"] == "PostEvent"]
        self.assertEqual((len(self.games), len(played)), (22, 17))
        inv = bbc.broch_game(self.games, "2026-11-21")
        self.assertEqual((inv["home"], inv["hg"], inv["ag"], inv["away"]), ("Invergordon", 0, 7, "Fraserburgh"))
        self.assertEqual(inv["away_goals"][-1]["minute"], 90)  # "90'+1"

    def test_hat_tricks(self):
        names = {h["name"] for h in bbc.hat_tricks([g for g in self.games if g["status"] == "PostEvent"])}
        self.assertIn("C. Bunce", names)

    def test_late_equaliser_conceded(self):
        m = {"ffc": 1, "opp": 1, "opponent": "Turriff United", "competition": "Highland League", "side": "A",
             "goals": [{"minute": "40", "name": "Logan Watt"}], "ht_us": 1, "ht_them": 0,
             "opp_goals": [{"name": "X", "minute": 90, "own_goal": False}]}
        self.assertEqual(roundup.describe(m), "conceding a late equaliser in a 1-1 draw with Turriff United away from home")

    def test_comeback(self):
        m = {"ffc": 3, "opp": 2, "opponent": "Huntly", "competition": "Highland League", "side": "H",
             "goals": [{"minute": "60"}, {"minute": "70"}, {"minute": "75"}], "ht_us": 0, "ht_them": 1, "opp_goals": []}
        self.assertEqual(roundup.describe(m), "coming from behind to beat Huntly 3-2 at Bellslea")


class Covers(unittest.TestCase):
    def test_back_issues(self):
        folder = HERE.parent / "static" / "covers"
        self.assertEqual(covers.back_issues(35, folder, ""), ([34, 33, 32], []))
        wanted, notes = covers.back_issues(36, folder, "")
        self.assertEqual(wanted, [35, 34, 33])
        self.assertTrue(notes and "issue 35" in notes[0])
        self.assertEqual(covers.back_issues(36, folder, "", skip=[35]), ([34, 33, 32], []))
        self.assertEqual(covers.back_issues(37, folder, "", skip=[35])[0], [36, 34, 33])


class CoverLines(unittest.TestCase):
    def test_history_lines(self):
        self.assertEqual(cover.history_lines({"competition": "Qualifying Cup final", "match_date": "1995-11-11"}),
                         ("QUALIFYING CUP TRIUMPH", "A LOOK BACK TO THE 1995 QUALIFYING CUP FINAL"))
        self.assertEqual(cover.history_lines({"competition": "Aberdeenshire Charity Cup final",
                                              "match_date": "1912-05-01"})[0], "CHARITY CUP TRIUMPH")
        self.assertEqual(cover.history_lines(None), ("", ""))

    def test_issue_row(self):
        row = cover.issue_row(36, "FEBRUARY 2027", "x", None, "Marc Dickson")
        self.assertEqual((row["cover_line3"], row["cover_sub3"]), ("BROCH ICONS", "MARC DICKSON"))


class External(unittest.TestCase):
    def test_highlights_match(self):
        vids = [{"title": "Fraserburgh v Formartine United | Aberdeenshire Cup Final 2026/27", "url": "u1",
                 "published": "2026-12-07"},
                {"title": "4 Goals in Broch Buckie Battle | Fraesrburgh v Buckie Thistle Match Day 21", "url": "u2",
                 "published": "2026-12-13"},
                {"title": "1st League win since August!! | Banks O' Dee v Buckie Thistle | Match Day 18", "url": "u3",
                 "published": "2026-12-08"},
                {"title": "Huntly v Fraserburgh", "url": "u4", "published": "2026-11-01", "match_date": "2026-10-31"}]
        self.assertEqual(external.find_highlights(vids, date(2026, 11, 27), "Formartine United")["url"], "u1")
        self.assertEqual(external.find_highlights(vids, date(2026, 12, 12), "Buckie Thistle")["url"], "u2")
        # the Banks O' Dee v Buckie video is never taken for a Fraserburgh game
        self.assertNotEqual(external.find_highlights(vids, date(2026, 12, 7), "Buckie Thistle")["url"], "u3")
        self.assertIsNone(external.find_highlights(vids, date(2026, 12, 12), "Buckie Thistle", skip={"u2"}))
        self.assertEqual(external.find_highlights(vids, date(2026, 10, 31), "Turriff United")["url"], "u4")
        self.assertIsNone(external.find_highlights(vids, date(2026, 11, 14), "Huntly"))

    def test_is_broch(self):
        self.assertTrue(external.is_broch("Fraesrburgh v Buckie Thistle"))
        self.assertFalse(external.is_broch("Colony Park v Longside | Match Day 14/15"))

    def test_feed(self):
        xml = ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
               'xmlns:media="http://search.yahoo.com/mrss/"><entry><yt:videoId>abc</yt:videoId>'
               '<title>Keith v Fraserburgh</title><published>2026-12-20T10:00:00+00:00</published>'
               '<media:group><media:thumbnail url="https://i.ytimg.com/vi/abc/hqdefault.jpg"/></media:group></entry></feed>')
        v = external.parse_youtube_feed(xml)[0]
        self.assertEqual((v["url"], v["published"], v["video_id"]), ("https://youtu.be/abc", "2026-12-20", "abc"))

    def test_seeded_store_covers_december(self):
        import json
        vids = json.loads((HERE.parent / "data" / "highlights.json").read_text("utf-8"))["videos"]
        for d, opp in [("2026-12-05", "Rothes"), ("2026-12-12", "Buckie Thistle"), ("2026-12-16", "Banks O Dee"),
                       ("2026-12-19", "Keith")]:
            self.assertIsNotNone(external.find_highlights(vids, date.fromisoformat(d), opp), d)


class Pack(unittest.TestCase):
    def test_offline_build(self):
        rows = nov_rows()
        offline = {
            "https://www.thebroch.online/results/1011/20261127-formartine-united":
                (FIX / "match_20261127_formartine.html").read_text("utf-8"),
            "https://www.thebroch.online/results/1011/20261121-invergordon":
                (FIX / "match_20261121_invergordon.html").read_text("utf-8"),
            "videos": [], "articles": None,
            "players": thebroch.merge_season_stats([["Barbour", "Scott", "24", "6", "30"]],
                                                   [["Barbour", "Scott", "14"], ["Sopel", "Aidan", "1"]]),
            "u21": [], "u18": [], "Under 21s": [], "Under 18s": [], "bbc_games": [],
            "lineup:2026-11-27": {"source": "BBC Sport", "starters": [{"number": 1, "name": "Rodrigo Vitols"}],
                                  "subs": []},
            "honours": (FIX / "archive_honours.html").read_text("utf-8"),
            history.MATCH_URL.format("2648"): (FIX / "archive_match_2648.html").read_text("utf-8"),
            icon.PLAYER_URL.format("682"): (FIX / "archive_player_682.html").read_text("utf-8"),
            "table": [{"pos": 1, "club": "Fraserburgh FC", "p": 1, "w": 1, "d": 0, "l": 0, "gf": 2, "ga": 0,
                       "gd": 2, "pts": 3}],
        }
        plan = {"issue": 99, "month_label": "DECEMBER 2026", "after": "2026-11-20", "through": "2026-11-27",
                "built": "2026-11-30", "build_day": "2026-11-30", "publish": "2026-12-03",
                "history": {"match_id": "2648", "rerolls": 0, "rejected": []}, "icon": "682"}
        with tempfile.TemporaryDirectory() as tmp:
            res = build.build(plan, rows, CONFIG, Path(tmp), offline=offline)
            pack = Path(res["pack"])
            with (pack / "match.csv").open(encoding="utf-8") as fh:
                matches = list(csv.DictReader(fh))
            self.assertEqual([m["n"] for m in matches], ["1", "2"])
            self.assertEqual((matches[0]["home_team"], matches[0]["away_team"], matches[0]["away_score"]),
                             ("INVERGORDON", "FRASERBURGH", "7"))
            self.assertEqual(matches[1]["goal2_min"], "83'")
            self.assertTrue(matches[1]["photo1_img"].endswith(r"datapack\photos\match_2_1.jpg"))
            with (pack / "record.csv").open(encoding="utf-8") as fh:
                rec = next(csv.DictReader(fh))
            self.assertEqual((rec["season"], rec["lt1_team"], rec["lt1_is_broch"]), ("2026/27", "Fraserburgh", "1"))
            self.assertEqual((rec["pl2_name"], rec["pl2_apps"], rec["pl2_goals"]), ("Aidan Sopel", "0", "1"))
            self.assertIn("Report missing", res["checklist"])
            self.assertTrue(Path(res["zip"]).exists())
            self.assertTrue((pack / "2026-7_Fixtures.ods").exists())
            games = build.match_action_games(pack)
            self.assertEqual(games[1]["heading"], "2. Fraserburgh 2-1 Formartine United")
            self.assertEqual(games[1]["goals"], [("15", "Logan Watt"), ("83", "Sean Butcher")])
            self.assertEqual(games[1]["starters"][0], ("1", "Rodrigo Vitols"))
            import workbook
            rows_, heads = workbook.match_action_rows(games)
            self.assertEqual(rows_[1], ["Score block", "INVERGORDON", 0, 7, "FRASERBURGH"])
            i = rows_.index(["", "Goals"], rows_.index(["2. Fraserburgh 2-1 Formartine United"]))
            self.assertEqual(rows_[i + 1], ["", "15’ Logan Watt"])
            with (pack / "history_match.csv").open(encoding="utf-8") as fh:
                hist = next(csv.DictReader(fh))
            self.assertEqual((hist["competition"], hist["score"], hist["side"]),
                             ("Aberdeenshire Shield final", "2-2 (4-3 on penalties)", "N"))
            self.assertIn("reroll", res["checklist"])
            with (pack / "icon.csv").open(encoding="utf-8") as fh:
                ic = next(csv.DictReader(fh))
            self.assertEqual((ic["player_name"], ic["apps"], ic["goals"]), ("KIERAN SIMPSON", "227", "26"))
            self.assertIn("Kieran Simpson", res["checklist"])
            self.assertIn("Line-up and numbers from the matchday graphic (BBC Sport)", res["checklist"])
            self.assertIn("Line-up and numbers from the club site", res["checklist"])

    def test_workbook_competitions(self):
        import workbook
        self.assertEqual(workbook.short_competition("Aberdeenshire Cup (1st Round)", {}), "Aberdeenshire Cup R1")
        self.assertEqual(workbook.short_competition("Aberdeenshire Cup (Semi-Final)", {}), "Aberdeenshire Cup SF")
        self.assertEqual(workbook.short_competition("Highland League Cup (Preliminary)", {}), "Highland League Cup Prelim")
        self.assertEqual(workbook.short_competition("KDM Evolution Trophy (League Stage)", {}), "KDM Evolution Trophy")
        self.assertEqual(workbook.short_competition("Aberdeenshire Cup (2nd)", {"Aberdeenshire Cup (2nd)": "Aberdeenshire Cup QF"}),
                         "Aberdeenshire Cup QF")


if __name__ == "__main__":
    unittest.main()


class StatsPageTests(unittest.TestCase):
    def test_due_on_the_monday_before_a_first_team_home_game(self):
        from bulletin_pack import stats_page
        rows = [{"team": "First Team", "date": "2026-12-19", "side": "A", "ffc": 2, "opp": 1, "status": ""},
                {"team": "First Team", "date": "2027-01-09", "side": "H", "ffc": None, "opp": None, "status": ""},
                {"team": "First Team", "date": "2027-01-23", "side": "A", "ffc": None, "opp": None, "status": ""},
                {"team": "Under 21s", "date": "2027-01-18", "side": "H", "ffc": None, "opp": None, "status": ""},
                {"team": "First Team", "date": "2027-02-01", "side": "H", "ffc": None, "opp": None, "status": ""}]
        self.assertEqual([r["date"] for r in stats_page.due(rows, date(2027, 1, 4))], ["2027-01-09"])
        self.assertEqual(stats_page.due(rows, date(2027, 1, 5)), [])     # Tuesday
        self.assertEqual(stats_page.due(rows, date(2027, 1, 18)), [])    # away week; U21 home doesn't count
        self.assertEqual(stats_page.due(rows, date(2027, 1, 11)), [])    # no game that week
        # a Monday home game is covered the Monday before
        self.assertEqual([r["date"] for r in stats_page.due(rows, date(2027, 1, 25))], ["2027-02-01"])
        self.assertEqual(stats_page.due(rows, date(2027, 2, 1)), [])


class SponsorSpreadTests(unittest.TestCase):
    def test_caps_keeps_mc(self):
        from bulletin_pack import sponsor_spread
        self.assertEqual(sponsor_spread.caps("Mike McLean"), "MIKE McLEAN")
        self.assertEqual(sponsor_spread.caps("L&H Car Transporters"), "L&H CAR TRANSPORTERS")

    def test_squad_differences_are_listed(self):
        import tempfile
        from bulletin_pack import sponsor_spread
        data = {"players": [{"name": p, "home": None, "away": None} for p, _, _ in sponsor_spread.PLAYER_CARDS
                            if p != "Will Sim"] + [{"name": "New Signing", "home": None, "away": None}],
                "staff": [{"name": s[0], "sponsor": None} for s in sponsor_spread.STAFF_CARDS]}
        with tempfile.TemporaryDirectory() as tmp:
            _, notes = sponsor_spread.render(data, Path(tmp))
        self.assertTrue(any("Will Sim" in n and "isn't in the sponsors list" in n for n in notes))
        self.assertTrue(any("New Signing" in n and "no card" in n for n in notes))
