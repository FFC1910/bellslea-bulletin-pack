# Overrides

To change anything in a built pack, add files under `overrides/<issue>/` and re-run the
*Bulletin data pack* workflow with that issue number.

- **Whole files** are copied over the pack at the same path. For example
  `overrides/36/text/match_2_report.txt` replaces that report, and
  `overrides/36/photos/match_1_1.jpg` adds a photo to the zip.
- **Single CSV cells** go in `overrides/<issue>/fields.csv`:

```csv
file,n,field,value
match.csv,2,standfirst,FRASERBURGH CAME FROM BEHIND TO BEAT BUCKIE THISTLE 3-1 AT BELLSLEA PARK.
match.csv,2,photo1_caption,Logan Watt wheels away after the opener
match.csv,4,highlights_url,https://youtu.be/...
```

`n` is the row's `n` (the game's number in the issue). Leave it blank for one-row files
such as `record.csv` or `issue.csv`.
