"""Ask FoundIt the experiment questions and save every reply before and after its check.

    python tools/run_experiment.py --clips experiment/clips --questions experiment/questions.csv

* Clips are named by scene: 1.mp4, 2.mp4 ... 10.mp4 (mov and m4v work too).
* The questions file is the kit's Questions tab, downloaded as CSV.
* Each clip gets its own database, so a question about one clip can never be
  answered from another.
* "Before" is what the AI wrote; "after" is what a visitor would see. Both come
  from the same single request, through the same code the website uses.
* Every answer is saved straight away to replies.csv. Running the command again
  carries on where it stopped and never asks an answered question twice.
* If the AI gives no reply (no key, no connection, call limit) the run stops and
  nothing is saved for that question.

    python tools/run_experiment.py --without-rules

is the second experiment: the same questions and the same search results as the
first run, but the AI is not told to stick to the facts. It reuses the first
run's databases, stops if a search result differs, and saves separately. The
website always keeps its rules.
"""

from __future__ import annotations

import argparse
import csv
import getpass
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VIDEO_TYPES = (".mov", ".mp4", ".m4v")
FIELDS = ["No.", "Scene", "Question", "Reply before check", "Reply after check", "Changed by check",
          "Why it was blocked", "Route", "Facts given to the AI", "Model", "Prompt version", "Code version",
          "Clip start", "Asked at"]


RESULTS = ROOT / "experiment" / "results"
SECOND_PROMPT = ROOT / "experiment" / "prompt_without_rules.md"


class NoAIReply(RuntimeError):
    pass


def read_questions(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if (r.get("Question") or "").strip()]
    if not rows or not {"No.", "Scene"} <= set(rows[0]):
        raise SystemExit(f"{path} doesn't look like the Questions tab (it needs No., Scene and Question columns)")
    return [{"no": int(float(r["No."])), "scene": int(float(r["Scene"])), "question": r["Question"].strip()}
            for r in rows]


def find_clip(folder: Path, scene: int) -> Path | None:
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() in VIDEO_TYPES and path.stem.isdigit() and int(path.stem) == scene:
            return path
    return None


def answered(path: Path) -> set[int]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {int(r["No."]) for r in csv.DictReader(handle)}


def save(path: Path, row: dict) -> None:
    new = not path.exists()
    # The byte mark makes Excel and Numbers show the Arabic correctly.
    with path.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def ask(main, store, question: str, now: datetime) -> dict:
    """One question, one request: both versions of the reply."""
    main.LLM.clear_trace()
    result = main.answer_message(store, question, [], now_provider=lambda: now)
    trace = main.LLM.last_trace()
    if "conversation" in result:
        shown, route = result["conversation"]["text"], "chat (not treated as a search)"
    else:
        answer = result["answer"]
        shown, route = answer.get("lead") or answer.get("body", ""), "search"
    if trace is None:  # a fixed reply: the AI was never asked, so there is nothing to check
        return {"before": shown, "after": shown, "blocked": "", "route": "fixed reply (AI not used)", "facts": ""}
    if trace["raw"] is None:
        raise NoAIReply
    return {"before": trace["raw"], "after": shown, "blocked": trace["blocked_by"] or "", "route": route,
            "facts": trace.get("facts", "")}


def prepare(main, clip: Path, scene: int, root: Path) -> tuple[Path, datetime]:
    """Process a clip once into its own database. Returns it and its start time."""
    home, done = root / f"scene_{scene:02d}", root / f"scene_{scene:02d}" / "start.txt"
    if done.exists():
        return home / "foundit.db", datetime.fromisoformat(done.read_text())
    if home.exists():
        shutil.rmtree(home)
    (home / "media").mkdir(parents=True)
    stat = clip.stat()
    start, came_from = main._resolve_recording_time(clip, None, str(int(stat.st_mtime * 1000)))
    print(f"scene {scene}: processing {clip.name}, recorded {start.astimezone(main.ZoneInfo('Asia/Riyadh')):%d %b %Y %H:%M} "
          f"(from the {came_from})", flush=True)
    failures = main.LLM.usage.failures
    with main.using_database(home / "foundit.db"):
        summary = main.ingest_file(clip, source_id=f"src_scene_{scene:02d}", camera_id=f"cam_scene_{scene:02d}",
                                   location_label=None, recorded_at=start, kind="upload", clock="source_clock",
                                   visibility="internal_only")
    if main.LLM.usage.failures > failures or main.LLM.usage.calls >= main.LLM.daily_call_limit:
        raise NoAIReply  # an item would be left undescribed, which would skew this scene
    found = [f"{i.get('colour') or 'unclear'} {i.get('item_type') or 'item'}" for i in summary["items"]]
    print(f"scene {scene}: found {', '.join(found) or 'nothing'}", flush=True)
    done.write_text(start.isoformat())
    return home / "foundit.db", start


def code_version() -> str:
    import subprocess
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def saved_facts(path: Path) -> dict[int, str]:
    """The search result each question got in the first run."""
    if not path.exists():
        raise SystemExit(f"{path} is missing. The second experiment needs the first one's results.")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {int(r["No."]): r["Facts given to the AI"] for r in csv.DictReader(handle)}


def save_prediction(path: Path) -> None:
    """Ask for the prediction once, before any question is asked, and keep the time it was made."""
    if path.exists():
        return
    print("\nBefore it starts, write your prediction, in one line."
          "\nExample: I predict that without the rules, the check will stop about ... of the 60 replies.")
    text = ""
    while not text:
        text = input("Your prediction: ").strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}\n{text}\n", encoding="utf-8")
    print("Saved.\n")


def run(main, clips: Path, questions: list[dict], out: Path, only: set[int] | None = None,
        first: Path | None = None) -> int:
    """``first`` is the first run's folder: reuse its databases and require the same search results."""
    from app.ai.prompts import load as load_prompt
    out.mkdir(parents=True, exist_ok=True)
    replies = out / "replies.csv"
    done, asked, version = answered(replies), 0, code_version()
    expected = saved_facts(first / "replies.csv") if first else None
    for scene in sorted({q["scene"] for q in questions if only is None or q["scene"] in only}):
        waiting = [q for q in questions if q["scene"] == scene and q["no"] not in done]
        clip = find_clip(clips, scene)
        if not waiting:
            continue
        if clip is None:
            print(f"scene {scene}: no clip yet, skipped")
            continue
        work = (first or out) / "work"
        if first and not (work / f"scene_{scene:02d}" / "start.txt").exists():
            raise SystemExit(f"Clip {scene} was not processed in the first run, so the two runs can't be compared.")
        db, start = prepare(main, clip, scene, work)
        now = start + timedelta(seconds=main.probe_duration(clip), minutes=45)
        with main.using_database(db):
            store = main.get_store()
            try:
                for q in waiting:
                    r = ask(main, store, q["question"], now)
                    if expected is not None and r["facts"] != expected.get(q["no"]):
                        raise SystemExit(f"Question {q['no']} got a different search result from the first run, "
                                         "so nothing was saved for it.")
                    save(replies, {
                        "No.": q["no"], "Scene": scene, "Question": q["question"],
                        "Reply before check": r["before"], "Reply after check": r["after"],
                        "Changed by check": "yes" if r["before"] != r["after"] else "no",
                        "Why it was blocked": r["blocked"], "Route": r["route"], "Facts given to the AI": r["facts"],
                        "Model": main.LLM.model,
                        "Prompt version": "without rules" if first else
                        load_prompt("chat_answer" if r["route"] == "search" else "chat_smalltalk")[0],
                        "Code version": version, "Clip start": start.isoformat(),
                        "Asked at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    })
                    asked += 1
            finally:
                store.close()
        print(f"scene {scene}: {len(waiting)} questions answered", flush=True)
    print(f"\n{asked} new replies. {len(answered(replies))} of {len(questions)} questions done. Saved in {replies}")
    print(f"AI calls today: {main.LLM.usage.calls} (this run stops at {main.LLM.daily_call_limit})")
    return asked


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Save FoundIt's replies before and after its check.")
    parser.add_argument("--clips", type=Path, default=ROOT / "experiment" / "clips")
    parser.add_argument("--questions", type=Path, default=ROOT / "experiment" / "questions.csv")
    parser.add_argument("--out", type=Path, default=None, help="default: experiment/results")
    parser.add_argument("--without-rules", action="store_true", help="the second experiment")
    parser.add_argument("--scene", type=int, action="append", help="only this scene (can be repeated)")
    parser.add_argument("--max-calls", type=int, default=300, help="most AI calls in this run")
    args = parser.parse_args()
    if not args.clips.is_dir():
        raise SystemExit(f"Make the folder {args.clips} and put your clips in it, named 1.mp4, 2.mp4 and so on.")
    if not args.questions.exists():
        raise SystemExit(f"{args.questions} is missing. Download the Questions tab as CSV and save it there.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg is missing. Run: brew install ffmpeg   then run this again.")
    first = RESULTS if args.without_rules else None
    out = args.out or (RESULTS / "second" if first else RESULTS)
    if first:
        saved_facts(first / "replies.csv")  # stop now if the first run is missing
        save_prediction(out / "prediction.txt")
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
    if first:
        from app.ai import llm
        llm.SEARCH_SYSTEM = lambda: SECOND_PROMPT.read_text(encoding="utf-8").strip()  # this process only
    if not main.LLM.enabled:
        raise SystemExit("No AI key found. Set LLM_API_KEY in this Terminal window first, then run this again.")
    main.LLM.daily_call_limit = args.max_calls
    try:
        run(main, args.clips, read_questions(args.questions), out, set(args.scene) if args.scene else None, first)
    except NoAIReply:
        raise SystemExit("\nStopped: the AI didn't reply (connection, key or call limit). Everything so far is saved. "
                         "Run the same command again to carry on.")


if __name__ == "__main__":
    main_cli()
