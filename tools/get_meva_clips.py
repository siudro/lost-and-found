"""Pick and download short clips of bags put down or abandoned from the public MEVA dataset.

    python tools/get_meva_clips.py

Follows the rules in experiment/PLAN_4.md and PLAN_5.md. It needs git, FFmpeg and an internet
connection, and no account or key. It reads the official labels, picks up to 25
moments, and saves 90-second clips in experiment/meva with a list of what was
picked and why. Running it again carries on where it stopped.

MEVA is by Kitware and IARPA, licensed CC BY 4.0: https://mevadata.org
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = "https://gitlab.kitware.com/meva/meva-data-repo.git"
VIDEOS = "https://mevadata-public-01.s3.amazonaws.com"
FOLDERS = ("drops-123-r13/", "drop-4-hadcv22/")
ACTIVITY, PUT_DOWN, PICK_UP = "person_abandons_package", "person_puts_down_object", "person_picks_up_object"
FPS, CLIP_SECONDS = 30.0, 300.0
BEFORE, AFTER, NEED_AFTER = 25.0, 65.0, 60.0
WANTED, PER_CAMERA, SEED = 16, 3, 2026
MORE, SMALLEST, SAME_PLACE = 24, 48, 0.2  # PLAN_5.md
NAME = re.compile(r"(\d{4}-\d{2}-\d{2})\.(\d{2}-\d{2}-\d{2})\.(\d{2}-\d{2}-\d{2})\.(\w+)\.(G\d+)")


def say(text: str) -> None:
    print(text, flush=True)


def git(*args: str, cwd: Path | None = None) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    done = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"\nStopped: git {args[0]} failed.\n{done.stderr.strip()[-600:]}\n"
                         "Check your internet connection and run the same command again.")
    return done.stdout


def get_labels(folder: Path, url: str) -> Path:
    """Only the small activity files are downloaded, not the whole label set."""
    repo = folder / "labels"
    if not (repo / ".ready").exists():
        if repo.exists():
            shutil.rmtree(repo)
        say("1/3  Getting the official labels (a few minutes)...")
        git("clone", "--quiet", "--depth", "1", "--filter=blob:none", "--no-checkout", url, str(repo))
        git("sparse-checkout", "set", "--no-cone", "*.activities.yml", cwd=repo)
        git("checkout", "--quiet", cwd=repo)
        (repo / ".ready").write_text("ok")
    if not (repo / ".types").exists():
        say("     Getting the object types (a few minutes)...")
        git("sparse-checkout", "set", "--no-cone", "*.activities.yml", "*.types.yml", "!contrib/", cwd=repo)
        (repo / ".types").write_text("ok")
    return repo


def moments(repo: Path, activity: str = ACTIVITY) -> list[dict]:
    """One entry per label of this activity: clip name, frames and track numbers."""
    out = []
    for path in sorted(p for p in repo.rglob("*.activities.yml") if "contrib" not in p.parts):
        name = NAME.search(path.name)
        if not name:
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if activity not in line:
                continue
            frames = re.search(r"tsr0\W+(\d+)\s*,\s*(\d+)", line)
            if frames:
                out.append({"clip": name.group(0), "date": name.group(1), "time": name.group(2), "site": name.group(4),
                            "camera": name.group(5), "start_frame": int(frames.group(1)), "end_frame": int(frames.group(2)),
                            "tracks": [int(n) for n in dict.fromkeys(re.findall(r"id1\W+(\d+)", line))],
                            "labels": str(path.relative_to(repo))})
    return out


def video_list(base: str) -> dict[str, str]:
    """Clip name -> file, for every public ground-camera video."""
    found = {}
    for folder in FOLDERS:
        token = ""
        while True:
            query = {"list-type": "2", "prefix": folder} | ({"continuation-token": token} if token else {})
            with urllib.request.urlopen(f"{base}/?{urllib.parse.urlencode(query)}", timeout=60) as reply:
                tree = ET.fromstring(reply.read())
            space = tree.tag.partition("}")[0] + "}" if tree.tag.startswith("{") else ""
            for item in tree.iter(f"{space}Key"):
                name = NAME.search(item.text or "")
                if name and item.text.endswith(".avi"):
                    found.setdefault(name.group(0), item.text)
            token = tree.findtext(f"{space}NextContinuationToken") or ""
            if not token:
                break
    return found


def choose(all_moments: list[dict], videos: dict[str, str]) -> tuple[list[dict], dict]:
    counts = {"labels": len(all_moments)}
    left = [m for m in all_moments if m["clip"] in videos]
    counts["with a public video"] = len(left)
    left = [m for m in left if m["start_frame"] / FPS >= BEFORE and CLIP_SECONDS - m["end_frame"] / FPS >= NEED_AFTER]
    counts["with enough video around it"] = len(left)
    left.sort(key=lambda m: (m["clip"], m["start_frame"]))
    random.Random(SEED).shuffle(left)
    picked, periods, cameras = [], set(), {}
    for m in left:
        period = (m["date"], m["time"])
        if period in periods or cameras.get(m["camera"], 0) >= PER_CAMERA:
            continue
        periods.add(period)
        cameras[m["camera"]] = cameras.get(m["camera"], 0) + 1
        picked.append(m)
    counts["after the one-per-period and three-per-camera rules"] = len(picked)
    return picked[:WANTED], counts


def boxes(repo: Path, moment: dict) -> dict:
    """What each labelled track is, and where, for writing the right answers."""
    base = moment["labels"].removesuffix(".activities.yml")
    kinds, places = {}, {}
    for line in git("show", f"HEAD:{base}.types.yml", cwd=repo).splitlines():
        track = re.search(r"id1\W+(\d+)", line)
        kind = re.search(r"cset3\W+(\w+)", line)
        if track and kind and int(track.group(1)) in moment["tracks"]:
            kinds[track.group(1)] = kind.group(1)
    for line in git("show", f"HEAD:{base}.geom.yml", cwd=repo).splitlines():
        track = re.search(r"id1\W+(\d+)", line)
        if not track or int(track.group(1)) not in moment["tracks"]:
            continue
        frame, box = re.search(r"ts0\W+(\d+)", line), re.search(r"g0\W+(\d+)[ ,]+(\d+)[ ,]+(\d+)[ ,]+(\d+)", line)
        if frame and box:
            places.setdefault(track.group(1), []).append([int(frame.group(1)), *map(int, box.groups())])
    return {"kinds": kinds, "boxes": {k: sorted(v)[:: max(1, len(v) // 40)] for k, v in places.items()}}


def bag_tracks(repo: Path, moment: dict) -> list[int]:
    path = repo / (moment["labels"].removesuffix(".activities.yml") + ".types.yml")
    found = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []:
        track, kind = re.search(r"id1\W+(\d+)", line), re.search(r"cset3\W+(\w+)", line)
        if track and kind and kind.group(1).lower() == "bag" and int(track.group(1)) in moment["tracks"]:
            found.append(int(track.group(1)))
    return found


def overlap(a: list[int], b: list[int]) -> float:
    wide = min(a[2], b[2]) - max(a[0], b[0])
    high = min(a[3], b[3]) - max(a[1], b[1])
    if wide <= 0 or high <= 0:
        return 0.0
    area = lambda box: (box[2] - box[0]) * (box[3] - box[1])  # noqa: E731
    return wide * high / (area(a) + area(b) - wide * high)


def stays(moment: dict, bag: int, pickups: list[dict], found: dict[int, list]) -> bool:
    """The bag is big enough to see, and nobody picks something up there for 60 seconds."""
    if not found.get(bag):
        return False
    last = found[bag][-1][1:]
    if min(last[2] - last[0], last[3] - last[1]) < SMALLEST:
        return False
    for up in pickups:
        if moment["end_frame"] - FPS <= up["start_frame"] <= moment["end_frame"] + NEED_AFTER * FPS:
            if any(overlap(last, found[t][0][1:]) > SAME_PLACE for t in up["tracks"] if found.get(t)):
                return False
    return True


def choose_more(repo: Path, videos: dict[str, str], first: list[dict]) -> tuple[list[dict], dict]:
    """Bags that were put down and stayed, by the rules in PLAN_5.md."""
    left = moments(repo, PUT_DOWN)
    counts = {"put-down labels": len(left)}
    left = [m | {"bag": bags[0]} for m in left if m["clip"] in videos and (bags := bag_tracks(repo, m))]
    counts["of a bag, with a public video"] = len(left)
    left = [m for m in left if m["start_frame"] / FPS >= BEFORE and CLIP_SECONDS - m["end_frame"] / FPS >= NEED_AFTER]
    counts["with enough video around them"] = len(left)
    left.sort(key=lambda m: (m["clip"], m["start_frame"], m["labels"]))
    random.Random(SEED).shuffle(left)
    pickups: dict[str, list[dict]] = {}
    for up in moments(repo, PICK_UP):
        pickups.setdefault(up["labels"], []).append(up)
    periods = {(m["date"], m["time"]) for m in first}
    cameras: dict[str, int] = {}
    for m in first:
        cameras[m["camera"]] = cameras.get(m["camera"], 0) + 1
    picked, too_small_or_taken = [], 0
    for m in left:
        if len(picked) == MORE:
            break
        if (m["date"], m["time"]) in periods or cameras.get(m["camera"], 0) >= PER_CAMERA:
            continue
        near = pickups.get(m["labels"], [])
        if not stays(m, m["bag"], near, all_boxes(repo, m["labels"], {m["bag"], *(t for up in near for t in up["tracks"])})):
            too_small_or_taken += 1
            continue
        periods.add((m["date"], m["time"]))
        cameras[m["camera"]] = cameras.get(m["camera"], 0) + 1
        picked.append(m)
        say(f"     found {len(picked)} of {MORE}")
    counts["looked at but too small or soon picked up"] = too_small_or_taken
    counts["picked"] = len(picked)
    return picked, counts


def all_boxes(repo: Path, labels: str, tracks: set[int]) -> dict[int, list]:
    found: dict[int, list] = {}
    for line in git("show", f"HEAD:{labels.removesuffix('.activities.yml')}.geom.yml", cwd=repo).splitlines():
        track = re.search(r"id1\W+(\d+)", line)
        if not track or int(track.group(1)) not in tracks:
            continue
        frame, box = re.search(r"ts0\W+(\d+)", line), re.search(r"g0\W+(\d+)[ ,]+(\d+)[ ,]+(\d+)[ ,]+(\d+)", line)
        if frame and box:
            found.setdefault(int(track.group(1)), []).append([int(frame.group(1)), *map(int, box.groups())])
    return {track: sorted(rows) for track, rows in found.items()}


def cut(source: str, start: float, out: Path) -> bool:
    part = out.with_suffix(".part.mp4")
    done = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{start:.3f}", "-i", source,
                           "-t", f"{BEFORE + AFTER:.3f}", "-an", "-vf", "scale='min(1280,iw)':-2", "-c:v", "libx264", "-crf", "20",
                           "-pix_fmt", "yuv420p", str(part)], capture_output=True, text=True)
    if done.returncode == 0 and part.exists() and length(part) > BEFORE + NEED_AFTER - 5:
        part.replace(out)
        return True
    part.unlink(missing_ok=True)
    return False


def length(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def fetch(url: str, out: Path, start: float) -> bool:
    """Read only the needed part of the video; if that fails, download it whole."""
    if cut(url, start, out):
        return True
    whole = out.with_suffix(".whole.avi")
    try:
        with urllib.request.urlopen(url, timeout=60) as reply, whole.open("wb") as handle:
            shutil.copyfileobj(reply, handle, 1 << 20)
        return cut(str(whole), start, out)
    except OSError:
        return False
    finally:
        whole.unlink(missing_ok=True)


def run(folder: Path, labels_url: str = LABELS, videos_url: str = VIDEOS) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    repo = get_labels(folder, labels_url)
    listing = folder / "picked.json"
    if listing.exists():
        saved = json.loads(listing.read_text(encoding="utf-8"))
    else:
        say("2/3  Picking the clips...")
        picked, counts = choose(moments(repo), videos := video_list(videos_url))
        for number, m in enumerate(picked, 1):
            m |= {"number": number, "file": f"meva_{number:02d}.mp4", "video": videos[m["clip"]],
                  "clip_starts_at_s": round(m["start_frame"] / FPS - BEFORE, 3), **boxes(repo, m)}
        saved = {"source": "MEVA, Kitware and IARPA, CC BY 4.0, https://mevadata.org", "counts": counts, "picked": picked}
        listing.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    if "more" not in saved:
        say("2/3  Picking more clips (a few minutes)...")
        more, counts = choose_more(repo, videos := video_list(videos_url), saved["picked"])
        for number, m in enumerate(more, len(saved["picked"]) + 1):
            m |= {"number": number, "file": f"meva_{number:02d}.mp4", "video": videos[m["clip"]],
                  "clip_starts_at_s": round(m["start_frame"] / FPS - BEFORE, 3), **boxes(repo, m)}
        saved["picked"] += more
        saved["more"] = counts
        listing.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    for step, count in (saved["counts"] | saved["more"]).items():
        say(f"     {count:5d} {step}")
    if not saved["picked"]:
        raise SystemExit("No clips fit the rules. Tell Claude what is printed above.")
    failed = []
    say(f"3/3  Downloading {len(saved['picked'])} clips...")
    for m in saved["picked"]:
        out = folder / m["file"]
        if out.exists():
            continue
        good = fetch(f"{videos_url}/{urllib.parse.quote(m['video'])}", out, m["clip_starts_at_s"])
        say(f"     {m['file']}  {'done' if good else 'FAILED'}")
        if not good:
            failed.append(m["file"])
    have = sum((folder / m["file"]).exists() for m in saved["picked"])
    if failed:
        say(f"\n{have} of {len(saved['picked'])} clips are ready. Run the same command again to retry the rest.")
    else:
        say(f"\nAll {have} clips are ready in {folder}. Go back to the chat and say \"done\".")
    return have


def main() -> None:
    parser = argparse.ArgumentParser(description="Get abandoned-package clips from MEVA.")
    parser.add_argument("--out", type=Path, default=ROOT / "experiment" / "meva")
    args = parser.parse_args()
    for tool, fix in (("git", "xcode-select --install"), ("ffmpeg", "brew install ffmpeg"), ("ffprobe", "brew install ffmpeg")):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is missing. Run: {fix}   then run this again.")
    if not os.environ.get("SSL_CERT_FILE"):  # python.org's Python for Mac comes without certificates
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass
    try:
        run(args.out)
    except urllib.error.URLError as problem:
        raise SystemExit(f"\nStopped: could not reach the video server ({problem.reason}). Run the same command again.")


if __name__ == "__main__":
    sys.exit(main())
