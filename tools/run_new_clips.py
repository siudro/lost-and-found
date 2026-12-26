"""The test on new clips: ask every question with and without the things FoundIt doubts.

    python tools/run_new_clips.py

Follows experiment/PLAN_4.md and PLAN_5.md. FoundIt processes each clip once. Each
question is then asked twice: with the search as it is now, and with everything left
out that FoundIt's own describer said "may not be an item". Nothing else differs.

It asks for the AI key if LLM_API_KEY is not set, and never saves it. Every answer is
saved straight away, and running the command again carries on where it stopped.
"""

from __future__ import annotations

import argparse
import csv
import getpass
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import run_experiment as first_test  # noqa: E402

HOME = ROOT / "experiment" / "new_clips"
CLIPS = ROOT / "experiment" / "meva"
OUT = ROOT / "experiment" / "results" / "new_clips"
START = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)  # 10:00 AM in Riyadh, as in the first test
DOUBT = "may not be an item"
NOW, DOUBTS_USED = "as it is now", "doubted things left out"
FIELDS = ["No.", "Version", *first_test.FIELDS[1:]]


def clip_files(table: Path) -> dict[int, str]:
    """Scene -> file name, from the table in CLIPS.md."""
    rows = re.findall(r"^\| (\d+) \| (meva_\d+) \|", table.read_text(encoding="utf-8"), re.M)
    return {int(scene): f"{name}.mp4" for scene, name in rows}


def leave_out_doubts(source: Path, target: Path) -> int:
    """Copy a clip's database without the things the describer doubted."""
    with sqlite3.connect(source) as original, sqlite3.connect(target) as copy:
        original.backup(copy)
        columns = [row[1] for row in copy.execute("pragma table_info(observations)")]
        doubted = [row[0] for row in copy.execute("select rowid, * from observations").fetchall()
                   if any(isinstance(value, str) and DOUBT in value for value in row[1:])]
        assert columns, "no observations table"
        copy.executemany("delete from observations where rowid = ?", [(row,) for row in doubted])
        copy.commit()
    return len(doubted)


def answered(path: Path) -> set[tuple[int, str]]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {(int(r["No."]), r["Version"]) for r in csv.DictReader(handle)}


def save(path: Path, row: dict) -> None:
    new = not path.exists()
    with path.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def prepare(main, clip: Path, scene: int, work: Path) -> Path:
    """Process a clip once into its own database."""
    home = work / f"scene_{scene:02d}"
    if (home / "done.txt").exists():
        return home
    if home.exists():
        shutil.rmtree(home)
    (home / "media").mkdir(parents=True)
    print(f"clip {scene}: processing {clip.name}...", flush=True)
    failures = main.LLM.usage.failures
    with main.using_database(home / "foundit.db"):
        summary = main.ingest_file(clip, source_id=f"src_new_{scene:02d}", camera_id=f"cam_new_{scene:02d}",
                                   location_label=None, recorded_at=START, kind="upload", clock="source_clock",
                                   visibility="internal_only")
    if main.LLM.usage.failures > failures or main.LLM.usage.calls >= main.LLM.daily_call_limit:
        raise first_test.NoAIReply  # something would be left undescribed
    doubted = leave_out_doubts(home / "foundit.db", home / "without_doubts.db")
    print(f"clip {scene}: found {len(summary['items'])} things, doubted {doubted}", flush=True)
    (home / "done.txt").write_text(f"{len(summary['items'])} found, {doubted} doubted\n")
    return home


def run(main, questions: list[dict], files: dict[int, str], clips: Path, out: Path) -> int:
    from app.ai.prompts import load as load_prompt
    out.mkdir(parents=True, exist_ok=True)
    replies = out / "replies.csv"
    done, version, asked = answered(replies), first_test.code_version(), 0
    for scene in sorted({q["scene"] for q in questions}):
        mine = [q for q in questions if q["scene"] == scene]
        if all((q["no"], v) in done for q in mine for v in (NOW, DOUBTS_USED)):
            continue
        clip = clips / files[scene]
        home = prepare(main, clip, scene, out / "work")
        now = START + timedelta(seconds=main.probe_duration(clip), minutes=45)
        for label, name in ((NOW, "foundit.db"), (DOUBTS_USED, "without_doubts.db")):
            with main.using_database(home / name):
                store = main.get_store()
                try:
                    for q in mine:
                        if (q["no"], label) in done:
                            continue
                        r = first_test.ask(main, store, q["question"], now)
                        save(replies, {
                            "No.": q["no"], "Version": label, "Scene": scene, "Question": q["question"],
                            "Reply before check": r["before"], "Reply after check": r["after"],
                            "Changed by check": "yes" if r["before"] != r["after"] else "no",
                            "Why it was blocked": r["blocked"], "Route": r["route"], "Facts given to the AI": r["facts"],
                            "Model": main.LLM.model,
                            "Prompt version": load_prompt("chat_answer" if r["route"] == "search" else "chat_smalltalk")[0],
                            "Code version": version, "Clip start": START.isoformat(),
                            "Asked at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        })
                        asked += 1
                finally:
                    store.close()
        print(f"clip {scene}: all questions answered", flush=True)
    total = len(answered(replies))
    print(f"\n{total} of {2 * len(questions)} answers saved. AI calls: {main.LLM.usage.calls}")
    if total == 2 * len(questions):
        print("All finished. Go back to the chat and say \"done\".")
    return asked


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Ask the new-clip questions with and without doubted things.")
    parser.add_argument("--max-calls", type=int, default=400, help="most AI calls in this run")
    args = parser.parse_args()
    files = clip_files(HOME / "CLIPS.md")
    questions = first_test.read_questions(HOME / "questions.csv")
    missing = [files[s] for s in sorted({q["scene"] for q in questions}) if not (CLIPS / files[s]).exists()]
    if missing:
        raise SystemExit(f"These clips are missing from {CLIPS}: {', '.join(missing)}. "
                         "Run python tools/get_meva_clips.py first.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg is missing. Run: brew install ffmpeg   then run this again.")
    if not os.environ.get("LLM_API_KEY", "").strip():
        # Hidden, kept in memory for this run only, never saved.
        os.environ["LLM_API_KEY"] = getpass.getpass(
            "Paste your OpenAI key and press Enter (nothing shows while you paste): ").strip()
    if not os.environ.get("SSL_CERT_FILE"):  # python.org's Python for Mac comes without certificates
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass
    os.environ["FOUNDIT_BUILD_DEMOS"] = "0"
    import app.main as main
    if not main.LLM.enabled:
        raise SystemExit("No AI key was given. Run this again and paste the key when it asks.")
    main.LLM.daily_call_limit = args.max_calls
    try:
        run(main, questions, files, CLIPS, OUT)
    except first_test.NoAIReply:
        raise SystemExit("\nStopped: the AI didn't reply (connection, key or call limit). Everything so far is saved. "
                         "Run the same command again to carry on.")


if __name__ == "__main__":
    main_cli()
