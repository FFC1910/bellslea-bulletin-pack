"""Back issues: the covers of the three issues before this one (newest first).

Covers are kept in static/covers/<issue>.jpg. A missing one is made from page 1 of that issue's
finished PDF in the Bulletin folder on Google Drive ("Bellslea Bulletin <n>.pdf"), using rclone
and pdftoppm, and saved for next time.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

WIDTH = 1600  # pixels: plenty for a third of an A4 page at 300 dpi


def cover_path(covers: Path, n: int) -> Path:
    return covers / f"{n}.jpg"


def fetch_from_drive(n: int, covers: Path, drive_dir: str) -> str:
    """Make covers/<n>.jpg from the issue's PDF on Drive. Returns '' or what went wrong."""
    if not drive_dir or not shutil.which("rclone"):
        return "Google Drive isn't connected for this run"
    if not shutil.which("pdftoppm"):
        return "pdftoppm isn't installed"
    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "issue.pdf"
        src = f"{drive_dir.rstrip('/')}/Bellslea Bulletin {n}.pdf"
        r = subprocess.run(["rclone", "copyto", src, str(pdf)], capture_output=True, text=True)
        if r.returncode or not pdf.exists():
            return f"couldn't find 'Bellslea Bulletin {n}.pdf' in the Bulletin folder"
        out = Path(tmp) / "cover"
        r = subprocess.run(["pdftoppm", "-jpeg", "-jpegopt", "quality=92", "-singlefile", "-f", "1", "-l", "1",
                            "-scale-to-x", str(WIDTH), "-scale-to-y", "-1", str(pdf), str(out)],
                           capture_output=True, text=True)
        made = out.with_suffix(".jpg")
        if r.returncode or not made.exists():
            return f"couldn't read page 1 of 'Bellslea Bulletin {n}.pdf'"
        covers.mkdir(parents=True, exist_ok=True)
        shutil.copy2(made, cover_path(covers, n))
    return ""


def back_issues(issue: int, covers: Path, drive_dir: str | None = None,
                skip: list[int] | None = None) -> tuple[list[int], list[str]]:
    """The three previous issue numbers (newest first, leaving out any in `skip`) and notes on
    any cover still missing."""
    drive_dir = drive_dir if drive_dir is not None else os.environ.get("DRIVE_DIR", "")
    skip = set(skip or [])
    wanted: list[int] = []
    n = issue - 1
    while len(wanted) < 3 and n > 0:
        if n not in skip:
            wanted.append(n)
        n -= 1
    notes = []
    for n in wanted:
        if n > 0 and not cover_path(covers, n).exists():
            problem = fetch_from_drive(n, covers, drive_dir)
            if problem:
                notes.append(f"No cover for issue {n}: {problem}. Add it as static/covers/{n}.jpg.")
    return wanted, notes
