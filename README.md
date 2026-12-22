# Bellslea Bulletin data pack

Builds the data pack for each issue of the Bellslea Bulletin: CSVs for Affinity Publisher's
Data Merge, plus checked match report text, so the Match Action spreads, For the Record and
the Highland League round-up table no longer need typing in. Spec: the *Bellslea Bulletin
data pack spec* doc.

## When it runs

The magazine comes out on the Thursday of the week after the month's last first-team match.
A daily Action (06:23 UTC) reads the club's fixture list, and on the Monday of that week it
builds the pack (if a run is missed, the next morning catches up, up to the
day before publication). Postponements and newly arranged cup ties move the dates automatically.
Each pack covers every first-team game since the previous pack.

On build day you get:

- a GitHub issue, **Bulletin &lt;n&gt; data pack ready**, with the checklist
- the zip on a release called `bulletin-<n>` (linked from the issue). GitHub doesn't let an
  Action attach files to an issue, so the zip lives on the release instead
- optionally, the pack copied straight into `datapack` on Google Drive (see below)

## What's in a pack (so far)

| File | What |
| --- | --- |
| `match.csv` | one row per first-team game: score block, competition, date, standfirst, Broch line-up (11 + up to 9 subs), goals (up to 10), photo paths, highlights link (from Nicky Cordiner's YouTube channel; every daily run saves new Fraserburgh videos to `data/highlights.json`, because the channel's feed only shows its latest 15) |
| `record.csv` | For the Record: the season's fixtures and results (up to 60), league table (18), appearances and goals (up to 45) |
| `league_table.csv` | round-up table, titled "LEAGUE TABLE: BEGINNING OF &lt;MONTH&gt;" |
| `2026-7_Fixtures.ods` | the fixtures workbook you used to keep by hand, filled in: **Match Action** (one block per game: score block, competition, date line, standfirst, highlights link, your checked report, line-up, subs and goals), First Team (day, date, opponent, H/A/N, competition, score), First Team stats, Tables (Highland League, U21, U18), Dev Teams, U21 and U18 (fixtures and results in the First Team columns), U21 stats and U18 stats, History, Icon, ready to copy and paste. It's made from the pack after overrides, so a changed standfirst shows here too |
| `history_match.csv` | the history feature's final (see below) |
| `issue.csv` | issue number and month label (cover lines come later) |
| `text/match_<n>_report.txt` | your checked report for each game |
| `photos/` | empty: you save `match_<n>_1.jpg` … `_4.jpg` here by hand |
| `CHECKLIST.md` | what still needs a human |

Image columns hold absolute Windows paths inside
`G:\My Drive\2026-27 Broch\Bellslea Bulletin 2026-27\datapack\` (set in `config.json`).

### Where the data comes from

- **Line-ups, subs, goals, venue, half-time:** each game's result page on thebroch.online.
- **Fixtures and results:** the club's results list, read the same way as Brochfax.
- **Appearances and goals:** the club site's own first-team Appearances and Goals pages for
  the season. These count competitive games only, as the magazine does.
- **League table:** highlandfootballleague.com, as Brochfax.
- **Highlights:** Nicky Cordiner's YouTube channel (`youtube_channel` in `config.json`), matched by "Fraserburgh" or "Broch" plus the opponent in the title, up to 21 days after the game.

Short competition names in the workbook (R1, QF, SF, Final) come from the club site; where
the site's wording differs from yours, add it to `workbook_competitions` in `config.json`
(for example `"Aberdeenshire Cup (2nd)": "Aberdeenshire Cup QF"`). The U21 and U18 tables
are the ones Brochfax reads from your COMET Live screenshots.

## Cover lines

A **Cover** sheet (and `text/cover.txt`) with the issue number and month, a draft history
headline and sub-line ("HIGHLAND LEAGUE CUP TRIUMPH" / "A LOOK BACK TO THE 2006 HIGHLAND LEAGUE
CUP FINAL"), BROCH ICONS with the player's name, and the regular Match Action / Previews / Season
Spotlight and columnists blocks (`cover_fixed` and `cover_columnists` in `config.json`). Your
own feature headlines are added by hand. The same lines are in `issue.csv`.

## Back issues

The covers of the three issues before this one go in the pack as `photos/back_issue_<n>.jpg`,
newest first in `back_issues.csv`. They're kept in `static/covers/<n>.jpg` (1600 pixels wide).
Issues 32 to 34 were added by hand; from then on a missing cover is made from page 1 of
`Bellslea Bulletin <n>.pdf` in the Bulletin folder on Google Drive, and saved for next time.
So once an issue's PDF is in that folder, nothing else is needed.

Issues listed in `back_issues_skip` in `config.json` are left out (35 is, so issue 36 shows
34, 33 and 32).

## Drafts: openers and the Highland League round-up

Plain-rule drafts (no AI) for you to rewrite:

- **Openers:** one sentence for the whole run ("December began with a comprehensive 4-0 win
  over Rothes at Bellslea, followed by…") and one per game, at the top of the Match Action sheet
  and in `text/openers.txt`. Comebacks, late winners and equalisers (85th minute on, for or
  against), cup rounds and finals are called out.
- **Round-up:** a paragraph on the top of the table, Fraserburgh's record and position change,
  the form side, big climbers and fallers, the biggest win, the highest-scoring game, hat-tricks
  and the bottom club. It's on the **Round-up** sheet with the table (and each club's position at the
  start of the period) and the period's league results, and in `text/roundup.txt`.

League results come from BBC Sport's Highland League month pages, which also give every
team's scorers, half-time scores, own goals and red cards. That lets the drafts mention
hat-tricks, comebacks and late equalisers conceded. If BBC can't be read, the Highland League
site's results are used (every daily run saves them to `data/hfl_results.json`, because that
site only shows the current month). The start-of-period table is worked out by taking the
period's results off the current table. Fraserburgh's own scorers and minutes always come from
the club site.

## Shirt numbers

The club site's line-ups often have numbering mistakes, so the pack takes line-ups and shirt
numbers from the matchday bot (FFC1910/broch-matchday-bot) when it can. That bot saves each
line-up it posts to Facebook, with numbers from BBC Sport, the Comet sheet or the app, to
`data/lineups/<date>.json` (from 21 December 2026 on). The pack matches its players to the club
site's by name, so goals and substitution minutes still come from the club site.

For games the bot didn't post (or before that date), the club site's line-up is used and the
checklist flags any number that appears twice.

The matchday bot's repo is private, so the pack needs a read-only token, set up once:

1. On GitHub, open your profile picture → **Settings** → **Developer settings** →
   **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Name it `Bulletin pack reads line-ups`. Choose an expiry (the checklist warns if it stops
   working). **Resource owner:** FFC1910. **Repository access:** *Only select repositories* →
   `broch-matchday-bot`. **Permissions** → Repository permissions → **Contents: Read-only**.
   Nothing else.
3. Generate it and copy it.
4. In this repo: **Settings** → **Secrets and variables** → **Actions** → **New repository
   secret**. Name `MATCHDAY_LINEUPS_TOKEN`, paste the token, save.

## History feature

Each pack picks a random cup final Fraserburgh won, from the deciding matches linked on the
archive's [Club Honours page](https://thebrocharchive.co.uk/honours.php) (cups, shields and
trophies; not league titles). It skips:

- finals already featured, listed in `static/history_used.csv` (seeded with the nine from
  issues 7 to 35; each new pick is added when the pack is built)
- finals from the last 10 seasons (`history_min_years` in `config.json`)

The pick goes in `history_match.csv` and on the workbook's **History** sheet: season,
competition, date, result (with penalties), venue, scorers, line-up, subs, manager, the
archive's note, the archive link and a British Newspaper Archive search covering match day to
three days after. If the archive has a match photo it's saved as `photos/history.jpg`.
Copying the newspaper report stays manual, under your own subscription.

**Not happy with the pick?** Comment `reroll` on the pack's issue (only you and collaborators
can). Another final is picked
(never the rejected one again) and the pack is rebuilt. Rebuilding for any other reason keeps
the same pick.

Issues 1 to 6 and 18 aren't on FlipHTML5, so finals used there aren't in the list: reroll
any pick that looks familiar, or add it to `static/history_used.csv`.

## Broch Icons

Comment `icon 729` (the player's archive number, or paste his archive link after `icon`) on
the pack's issue. The pack is rebuilt with his panel, from his archive profile:

- apps (starts plus subs, so "426 (30)" is 456) and goals
- born, signed and left
- honours from his "winners medal" entries, grouped by competition, each season taken from
  the final itself (a final can fall in the next season)
- milestones: debut, first goal, every 50 appearances from 100, each medal (noting if he scored
  in the final), last goal and last appearance

It goes in `icon.csv` and on the workbook's **Icon** sheet, with his archive photo as
`photos/icon.jpg`. The archive marks some photos as licensed, so check before printing.
Testimonials and notable goals aren't on the profile, so they're still added by hand.
The player stays chosen for that issue when the pack is rebuilt.

## Match reports

1. The checklist links the P&J Highland League page and a search for each game. The P&J
   site blocks automated requests (Cloudflare), so it can't list the articles itself.
2. Rewrite the report in Copilot as now.
3. Open an issue labelled **report**. Put the match date in the title or on the first line
   (`2026-12-05`, `5/12/26` or `Saturday 5th December` all work) and paste the text below.
4. The *Match report fact-check* Action comments with the word count and anything that
   doesn't match the club site: score, day and date, opponent, competition, player names
   against the line-up and squad, and scorers and minutes. It saves the text to
   `reports/<date>.txt`. Edit the issue to fix something and it's checked again.
5. If that month's pack is already built, it's rebuilt with the report in.

No AI service is called; the checks are plain comparisons with the match data.

## Changing a pack

Put files in `overrides/<issue>/` (see `overrides/README.md`), then comment `rebuild` on the
pack's issue. `rebuild` is also the way to retry if a site (the archive, say) couldn't be read
the first time.

**Preview:** run the workflow by hand with *preview* ticked. It builds the latest month as
it stands and puts the pack on the run page under Artifacts. It opens no issue, makes no
release, copies nothing to Drive and doesn't record the build.

Other manual runs: **date** runs it as if it were that day; **force** builds the latest
month now.

## Google Drive delivery (set up 21 December 2026)

Each pack is also copied into `datapack` in `My Drive/2026-27 Broch/Bellslea Bulletin 2026-27`,
beside `Magazine_MASTER.afpub`:

- when the issue number changes, last issue's `datapack` is moved to
  `datapack-archive/bulletin-<n>/` first
- the copy never deletes anything, so photos you've saved into `datapack/photos` stay

It uses rclone with your own Google Cloud client (project `bulletin-pack`, published, Drive
scope), and the `RCLONE_CONFIG` secret holds the rclone settings. To check the connection, run
the workflow by hand with **check_drive** ticked: it lists the Bulletin folder and copies nothing.
For another folder (a new season), set a repository variable `DRIVE_DATAPACK_DIR`, for example
`gdrive:2027-28 Broch/Bellslea Bulletin 2027-28`, and change `pack_dir_windows` in `config.json`.

If Google ever stops the sign-in (for example you change your Google password), run
`rclone config reconnect gdrive:` on your PC and paste the new `rclone.conf` into the secret.

## Skipping a month

Add the month to `skip_months` in `data/state.json` (for example `"2026-12"`). No pack is
built for it, and its games go into the next pack instead.

## State

`data/state.json` records each pack built (issue number, the games it covers, build and
publication days). Issue 35 is seeded by hand so issue 36 knows where to start.

## Local runs

```bash
pip install -r requirements.txt
python bulletin_pack/build.py --date 2026-12-21 --dry-run   # build as if it were that day
python -m unittest discover -s bulletin_pack -p 'test_*.py'
```

## For the Record pages (emailed for the programme)

On the Monday before each first-team home game (any day from Tuesday to the following Monday),
the daily run fills in two pages and emails them as PDFs and PNGs:

- **First team**, on the template `static/for_the_record.png`: the season's fixtures and results,
  the Highland League table (Fraserburgh in red) and goals and appearances.
- **U21 & U18 Record**, on `static/for_the_record_youth.png`: U21 down the left, U18 down the
  right, each with fixtures and results, the league table and player stats. Every section keeps
  its own box whatever its length, stretched or squashed vertically to fill it (the lettering keeps its width).

The same email carries the **Player & Staff Sponsors** spread (pages 40-41): the last Affinity
export (`static/sponsors_spread.png`) with every sponsor panel re-lettered from the sponsors list
in FFC1910/broch-squad-sponsors (`output/sponsors.json`), Montserrat ExtraBold capitals. Photos
and names come from the export, so when a player joins or leaves the email lists the cards to sort
out; send a new export of the spread and replace `static/sponsors_spread.png` (the card positions
are in `bulletin_pack/sponsor_spread.py`).

The email's subject is `email_subject` in `config.json`. It can use `{opponent}`, `{date}`
(Saturday 9th January) and `{short_date}` (09/01/27).

To make and send them now, run the workflow with **stats_page** ticked.

Email uses three repository secrets: `MAIL_USERNAME` (the Gmail address it sends from),
`MAIL_PASSWORD` (a Gmail *app password* for that address, not its normal password) and `MAIL_TO`
(who gets it; commas for more than one). For another mail provider, set the `MAIL_SERVER` and
`MAIL_PORT` repository variables (SSL, port 465 by default).

Stem is a paid font, so it isn't in this public repo: put the Stem .otf/.ttf files in a `fonts`
folder inside the Bulletin's Google Drive folder and the run copies them in. Without them the page
is drawn in Inter.
