"""FastAPI application.

One process, no external services required. Demo mode reads precomputed
fixtures; ingest mode genuinely decodes uploaded video. Both are mounted
so a judge can use one and an engineer can prove the other.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import urllib.error
from contextlib import contextmanager
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from .ai.object_check import ObjectChecker, apply_check, check_views
from .ai.providers import PROVIDERS
from .core.chat import ChatService
from .ai.captioner import apply as apply_description
from .ai.captioner import describe_items
from .ai.llm import LLMClient
from .ai.photo import MAX_PHOTO_BYTES, PhotoError, describe_photo, search_text
from .ai.photo import decode as decode_photo
from .core.conversation import small_talk
from .core.detector import DetectorConfig
from .core.diagnostics import provider_summary, run_checks
from .core.query import arabic_to_english
from .core.pipeline import (
    IngestError,
    SourceSpec,
    make_playback_copy,
    probe_creation_time,
    probe_duration,
    probe_width,
    run_pipeline,
)
from .core.store import Store
from .core.timeutil import iso_utc, parse_timestamp
from . import demos as demo_registry

ROOT = Path(__file__).resolve().parent.parent
DEMO_DB = ROOT / "data" / "foundit.db"

STARTUP_REPORT = run_checks()
print(STARTUP_REPORT.render())

app = FastAPI(title="FoundIt", version="0.1.0")

templates_dir = ROOT / "app" / "web" / "templates"
static_dir = ROOT / "app" / "web" / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
templates = Jinja2Templates(directory=str(templates_dir)) if templates_dir.exists() else None


_LOCAL = threading.local()


def database_path() -> str:
    """The database this request or job works on: the main one, or a demo's."""
    return getattr(_LOCAL, "db", None) or os.environ.get("DATABASE_PATH", str(DEMO_DB))


@contextmanager
def using_database(path: Path):
    """Point get_store(), media_dir() and crops_dir() at another database for
    the current thread. Used for the ready-made demos, which keep their own
    small database so user footage and demo footage never mix."""
    previous = getattr(_LOCAL, "db", None)
    _LOCAL.db = str(path)
    try:
        yield
    finally:
        _LOCAL.db = previous


def get_store() -> Store:
    """Open the store, seeding demo fixtures when it is empty.

    Seeding is keyed on emptiness rather than on the path, so a fresh
    database anywhere — a temp file in tests, a Railway volume, a local
    run — behaves the same way. A ready-made demo's database is never seeded.
    """
    store = Store(database_path())
    if getattr(_LOCAL, "db", None) is None:
        ensure_demo_data(store)
    return store


def ensure_demo_data(store: Store) -> None:
    """Load the precomputed fixtures the first time the database is empty."""
    if store.counts()["events"] > 0:
        return
    source_file = ROOT / "fixtures" / "video_sources.json"
    if not source_file.exists():
        return
    payload = json.loads(source_file.read_text())
    sources = payload if isinstance(payload, list) else [payload]
    for source in sources:
        store.upsert_source(source)

    for name, writer in (
        ("report_windows.json", store.upsert_window),
        ("observations.json", store.upsert_observation),
        ("item_events.json", store.upsert_event),
        ("evidence.json", store.upsert_evidence),
    ):
        path = ROOT / "fixtures" / name
        if not path.exists():
            continue
        records = json.loads(path.read_text())
        for record in records if isinstance(records, list) else [records]:
            if name == "observations.json":
                pass
            writer(record)

    handover_file = ROOT / "fixtures" / "handover_records.json"
    if handover_file.exists():
        for record in json.loads(handover_file.read_text()):
            store.add_handover(record)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    if templates is None:
        raise HTTPException(status_code=503, detail="templates unavailable")
    return templates.TemplateResponse(
        request, "index.html", {"title": "FoundIt", "timezone": "Asia/Riyadh"}
    )


@app.get("/api/health")
def health():
    report = run_checks()
    return JSONResponse(report.to_dict())


@app.get("/api/readiness")
def readiness():
    return {
        "checks": [
            {"name": c.name, "ok": c.ok, "fatal": c.fatal, "detail": c.detail}
            for c in STARTUP_REPORT.checks
        ],
        "ok": not STARTUP_REPORT.fatal_failures,
    }


@app.get("/api/providers")
def providers():
    return {"providers": provider_summary()}


@app.get("/api/stats")
def stats():
    store = get_store()
    try:
        return {
            "counts": store.counts(),
            "sources": [
                {
                    "source_id": s["source_id"],
                    "camera_id": s["camera_id"],
                    "location_label": s.get("location_label"),
                    "visibility": s.get("access", {}).get("visibility"),
                }
                for s in store.sources()
            ],
        }
    finally:
        store.close()


NO_ROOM = (
    "There isn't enough free disk space on the server for this video. Free some "
    "space (delete old footage on this page), or try a shorter clip."
)


def incoming_dir() -> Path:
    """Where a raw upload waits while it is converted.

    On the volume (a real disk) by default: the container's temp folder can
    be held in memory, and a 300 MB phone video there leaves no memory for
    converting it. The raw file is deleted as soon as the small copy exists.
    """
    override = os.environ.get("UPLOAD_TMP_DIR")
    return (Path(override) if override else media_dir()) / "incoming"


def media_dir() -> Path:
    """Playback copies live next to the database, on the persistent volume."""
    return Path(database_path()).parent / "media"


def clear_leftover_uploads() -> int:
    """Raw uploads are deleted after processing, but a restart mid-job can
    leave one behind. Older versions also kept them on the volume."""
    removed = 0
    for folder in {incoming_dir(), media_dir() / "incoming"}:
        if folder.is_dir():
            for leftover in folder.iterdir():
                if leftover.is_file():
                    leftover.unlink(missing_ok=True)
                    removed += 1
    return removed


clear_leftover_uploads()

LLM = LLMClient.from_env()
_NO_LLM = type("NoLLM", (), {"enabled": False})()  # stands in when AI descriptions are switched off
CHECKER = ObjectChecker()

SOURCE_ID = re.compile(r"^src_[a-z0-9_]+$")


def crops_dir() -> Path:
    return media_dir() / "crops"


OBS_ID = re.compile(r"^obs_[a-z0-9_]+$")


def crop_url_for(observation_id: str) -> str | None:
    if OBS_ID.match(observation_id) and (crops_dir() / f"{observation_id}.jpg").exists():
        return f"/media/crops/{observation_id}.jpg"
    return None


def item_box_for(observation_id: str) -> dict | None:
    """The item's place in the frame (fractions), for the player's circle."""
    path = crops_dir() / f"{observation_id}.json"
    if not OBS_ID.match(observation_id) or not path.exists():
        return None
    try:
        box = json.loads(path.read_text())
        return {k: float(box[k]) for k in ("x", "y", "w", "h")}
    except (ValueError, KeyError, TypeError, OSError):
        return None


@app.get("/media/crops/{name}")
def crop_image(name: str):
    observation_id = name.removesuffix(".jpg")
    path = crops_dir() / f"{observation_id}.jpg"
    if not name.endswith(".jpg") or not OBS_ID.match(observation_id) or not path.exists():
        raise HTTPException(status_code=404, detail="no picture for that item")
    return FileResponse(path, media_type="image/jpeg")


def media_url_for(source_id: str) -> str | None:
    if SOURCE_ID.match(source_id) and (media_dir() / f"{source_id}.mp4").exists():
        return f"/media/{source_id}.mp4"
    return None


def newest_footage_day(store: Store) -> str | None:
    """Local day of the most recent recording that has a playable video."""
    sources = sorted(
        (s for s in store.sources() if media_url_for(s["source_id"]) and s.get("recording_started_at")),
        key=lambda s: s["recording_started_at"],
        reverse=True,
    )
    if not sources:
        return None
    local = parse_timestamp(sources[0]["recording_started_at"]).astimezone(ZoneInfo("Asia/Riyadh"))
    return local.strftime("%d %B %Y").lstrip("0")


AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
             "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def arabic_day(day: str | None) -> str | None:
    """'9 December 2026' -> '9 ديسمبر 2026' (the parser maps it back)."""
    if not day:
        return day
    try:
        d = datetime.strptime(day, "%d %B %Y")
    except ValueError:
        return day
    return f"{d.day} {AR_MONTHS[d.month - 1]} {d.year}"


def suggested_questions_ar(day: str | None) -> list[str]:
    today = datetime.now(ZoneInfo("Asia/Riyadh")).strftime("%d %B %Y").lstrip("0")
    when = "اليوم" if day in (None, today) else f"في {arabic_day(day)}"
    return [
        f"هل تُرك أي شيء {when}؟",
        f"هل ترك أحد شنطة سوداء {when}؟",
        f"هل رأيت شيئًا رماديًا {when}؟",
        f"ماذا حدث {when}؟",
    ]


def suggested_questions(day: str | None) -> list[str]:
    today = datetime.now(ZoneInfo("Asia/Riyadh")).strftime("%d %B %Y").lstrip("0")
    when = "today" if day in (None, today) else f"on {day}"
    return [
        f"Was anything left behind {when}?",
        f"Did anyone leave a black bag {when}?",
        f"Have you seen a gray item {when}?",
        f"What happened {when}?",
    ]


@app.get("/api/overview")
def overview():
    """What the chat needs to greet someone: what footage exists and what to ask."""
    store = get_store()
    try:
        sources = store.sources()
        playable = [s for s in sources if media_url_for(s["source_id"])]
        day = newest_footage_day(store)
        return {
            "recordings": len(playable),
            "demo_records": len(sources) - len(playable),
            "newest_day": day,
            "suggestions": suggested_questions(day),
            "newest_day_ar": arabic_day(day),
            "suggestions_ar": suggested_questions_ar(day),
        }
    finally:
        store.close()


def _message(payload: dict) -> str:
    text = (payload or {}).get("message", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="message is required")
    if len(text) > 1000:
        raise HTTPException(status_code=400, detail="message is too long (1000 characters at most)")
    return text


@app.post("/api/chat")
def chat(payload: dict):
    text = _message(payload)
    store = get_store()
    try:
        suggestions = suggested_questions(newest_footage_day(store))
        return answer_message(store, text, suggestions)
    finally:
        store.close()


def answer_message(store: Store, text: str, suggestions: list[str], *, now_provider=None,
                   media_for=None, crop_for=None) -> dict:
    """Small talk, or a footage search with the answer reworded by the AI."""
    reply = small_talk(text, suggestions)
    if reply is not None:
        return {"conversation": reply.to_dict()}
    service = ChatService(store, media_url_for=media_for or media_url_for, crop_url_for=crop_for or crop_url_for,
                          box_for=item_box_for, now_provider=now_provider)
    search = arabic_to_english(text)
    result = service.ask(search)
    payload = result.to_dict()
    if not looks_like_search(search, payload.get("query") or {}):
        written = LLM.chat_reply(text)
        return {"conversation": {
            "kind": "llm" if written else "steer",
            "text": written or (
                "I can help you find something you lost. Tell me what it is, its colour, "
                "and roughly when and where you last had it."
            ),
            "suggestions": suggestions,
            "phrased_by": "llm" if written else "template",
        }}
    answer = payload["answer"]
    phrased = LLM.phrase_answer(text, answer)
    answer["phrased_by"] = "llm" if phrased else "template"
    if phrased:
        answer["lead"] = phrased  # body stays the composed, fact-checked record
    return payload


@app.post("/api/chat/photo")
def chat_photo(photo: UploadFile = File(...), message: str = Form("")):
    """Search with a photo of the lost item. The photo is never stored."""
    data = photo.file.read(MAX_PHOTO_BYTES + 1)
    try:
        image = decode_photo(data)
    except PhotoError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        del data
    seen = describe_photo(LLM, image)
    del image
    text = search_text(message[:500], seen["description"])
    store = get_store()
    try:
        service = ChatService(store, media_url_for=media_url_for, crop_url_for=crop_url_for, box_for=item_box_for)
        payload = service.ask(text).to_dict()
    finally:
        store.close()
    answer = payload["answer"]
    if seen["source"] == "ai":
        intro = f"From your photo I can see a {seen['phrase']}."
    else:
        intro = (f"Without the AI connection I can only use your photo's main colour ({seen['phrase']}), "
                 "so matches are by colour alone.")
    answer["lead"] = f"{intro} {answer.get('lead') or answer['body']} Any match is a possible match only: compare the clip with your photo."
    answer["photo"] = {"described_by": seen["source"], "description": seen["phrase"]}
    phrased = LLM.phrase_answer(f"[photo of: {seen['phrase']}] {message[:300]}", answer)
    answer["phrased_by"] = "llm" if phrased else "template"
    if phrased:
        answer["lead"] = phrased
    return payload


SEARCH_WORDS = re.compile(
    r"\b(lost|lose|losing|left|leave|forgot|forget|missing|misplaced|find|found|seen|see|saw|"
    r"anything|something|item|items|thing|things|happened|happen|where|camera|footage|video|"
    r"pick(ed)? up|dropped|drop)\b",
    re.IGNORECASE,
)


def looks_like_search(text: str, query: dict) -> bool:
    """False for chat like "how are you" or "my name is Sara": no item, colour,
    feature or place was recognised, and no lost-property words."""
    if query.get("item_terms") or query.get("colors") or query.get("features") or query.get("location_terms"):
        return True
    # A day on its own ("how are you today") is not a search; a day with a
    # lost-property word ("what happened today") is.
    return bool(SEARCH_WORDS.search(text))


@app.get("/api/llm/status")
def llm_status():
    """Whether the LLM is connected and how much it has been used today. Never shows the key."""
    return LLM.status()


@app.get("/media/{name}")
def media(name: str):
    source_id = name.removesuffix(".mp4")
    path = media_dir() / f"{source_id}.mp4"
    if not name.endswith(".mp4") or not SOURCE_ID.match(source_id) or not path.exists():
        raise HTTPException(status_code=404, detail="no playback copy for that footage")
    return FileResponse(path, media_type="video/mp4")


JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()
WORKER = threading.Semaphore(1)  # one video at a time: 1 GB RAM, 2 vCPU


def start_job(title: str, work) -> dict:
    """Run ``work(log)`` in the background; the page polls /api/jobs/{id}."""
    job_id = secrets.token_hex(6)
    job = {"job_id": job_id, "title": title, "status": "queued", "log": [], "result": None, "error": None}
    with JOBS_LOCK:
        JOBS[job_id] = job
        for old in list(JOBS)[:-50]:
            JOBS.pop(old, None)

    def log(line: str) -> None:
        job["log"].append(line)
        del job["log"][:-12]

    def run() -> None:
        with WORKER:
            job["status"] = "running"
            try:
                job["result"] = work(log)
                job["status"] = "done"
            except HTTPException as error:
                job["status"], job["error"] = "failed", str(error.detail)
            except IngestError as error:
                job["status"], job["error"] = "failed", str(error)
            except Exception as error:  # surfaced to the user, never swallowed
                job["status"], job["error"] = "failed", f"{type(error).__name__}: {error}"

    threading.Thread(target=run, daemon=True).start()
    return {"job_id": job_id, "status": job["status"]}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job (the server may have restarted)")
    return job


# No fixed size limit by default: hours of footage are the point. What
# really limits an upload is free disk space, checked when it starts.
# MAX_UPLOAD_MB caps it on purpose where needed.
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_MB", "200000")) * 1024 * 1024


INGEST_KINDS = {"recorded_upload": "upload", "live_feed": "live", "replay": "replay"}


def _new_source_id(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"src_{prefix}_{stamp}_{secrets.token_hex(2)}"


def ingest_file(
    media_path: Path,
    *,
    source_id: str,
    camera_id: str,
    location_label: str | None,
    recorded_at: datetime | None,
    kind: str,
    clock: str,
    visibility: str,
    log=None,
    detector_config=None,
    delete_original: bool = False,
    check_objects: bool = True,
    describe: bool = True,
) -> dict:
    """Process one video file and store everything it produces."""
    log = log or (lambda line: None)
    log("reading the video")
    duration = probe_duration(media_path)
    if recorded_at is None:
        # Replayed sample footage: placed so that it ends now.
        recorded_at = datetime.now(timezone.utc) - timedelta(seconds=duration)
    # Make the small browser copy first. For a large phone video, analyse
    # that copy: decoding 1080p or 4K is slow, the detector works at 480 px
    # anyway, and the copy is upright (the phone's rotation is applied).
    # Small footage (CAVIAR, 384 px) is analysed from the original pixels.
    log("preparing the video")
    playback = make_playback_copy(media_path, media_dir() / f"{source_id}.mp4")
    if probe_width(media_path) > 960:
        if delete_original:
            media_path.unlink(missing_ok=True)  # free the space before analysing
        media_path = playback
    source = SourceSpec(
        source_id=source_id,
        camera_id=camera_id,
        venue_id="venue_upload",
        kind=kind,
        clock=clock,
        location_label=location_label,
        recording_started_at=recorded_at,
        media_path=str(media_path),
        duration_seconds=duration,
        visibility=visibility,
    )
    lines: list[str] = []

    def progress(line: str) -> None:
        lines.append(line)
        log(line)

    log(f"looking for items left behind in {duration:.0f} s of video")
    views: list = []
    results = run_pipeline(source, progress=progress, detector_config=detector_config, views=views)
    if views:
        llm = LLM if describe else None
        use_ai = bool(llm and llm.enabled)
        log("describing what was found" if use_ai else "saving a picture of each item found")
        descriptions = describe_items(llm if use_ai else _NO_LLM, media_path, views, crops_dir(), log=progress)
        for result in results:
            for obs in result.observations:
                desc = descriptions.get(obs["observation_id"])
                if desc and not obs.get("_described"):
                    apply_description(obs, desc, LLM.model)
                    obs["_described"] = True
        for result in results:
            for obs in result.observations:
                obs.pop("_described", None)
        if CHECKER.enabled and check_objects:
            log("checking each item with the object detector")
            checks = check_views(CHECKER, media_path, views, log=progress)
            done = set()
            for result in results:
                for obs in result.observations:
                    if obs["observation_id"] in checks and id(obs) not in done:
                        apply_check(obs, checks[obs["observation_id"]])
                        done.add(id(obs))
    source.playback_path = str(playback)

    store = get_store()
    try:
        store.upsert_source(source.to_record())
        for result in results:
            store.upsert_window(result.window)
            for obs in result.observations:
                store.upsert_observation(obs)
            for event in result.events:
                store.upsert_event(event)
            for evd in result.evidence:
                store.upsert_evidence(evd)
        return footage_summary(store, source.to_record()) | {"log": [l for l in lines if not l.startswith("analysed")]}
    finally:
        store.close()


def footage_summary(store: Store, source: dict) -> dict:
    zone = ZoneInfo(source.get("timezone") or "Asia/Riyadh")
    started = source.get("recording_started_at")
    items = []
    for obs in store.observations_for_source(source["source_id"]):
        events = [e for e in store.events_for_source(source["source_id"])
                  if e["observation_id"] == obs["observation_id"]]
        items.append({
            "observation_id": obs["observation_id"],
            "state": obs["state"],
            "colour": obs["attributes"].get("primary_color"),
            "item_type": obs["attributes"].get("item_type"),
            "location": obs["attributes"].get("location_label"),
            "caption": obs.get("caption_text"),
            "crop_url": crop_url_for(obs["observation_id"]),
            "events": [
                {
                    "type": e["event_type"],
                    "state": e["state_at_event"],
                    "offset_s": e["event_time_offset_s"],
                    "local_time": parse_timestamp(e["event_time"]).astimezone(zone).strftime("%H:%M:%S")
                    if e.get("event_time") else None,
                }
                for e in events
            ],
        })
    local_start = parse_timestamp(started).astimezone(zone) if started else None
    return {
        "source_id": source["source_id"],
        "location_label": source.get("location_label"),
        "kind": source.get("kind"),
        "recorded_at": started,
        "recorded_local": local_start.strftime("%d %B %Y, %H:%M") if local_start else None,
        "recorded_day": local_start.strftime("%d %B %Y").lstrip("0") if local_start else None,
        "duration_s": source.get("duration_seconds"),
        "media_url": media_url_for(source["source_id"]),
        "items": items,
    }


def _resolve_recording_time(path: Path, recorded_at: str | None, file_modified_ms: str | None):
    """When the recording started, and where that time came from.

    In order: what the person typed, what the video file says, the file's
    date from their phone minus the video's length, then now minus length.
    """
    if recorded_at:
        try:
            return parse_timestamp(recorded_at), "entered"
        except ValueError as error:
            raise HTTPException(status_code=400, detail=f"recorded_at: {error}") from error
    from_file = probe_creation_time(path)
    if from_file is not None:
        return from_file, "video file"
    try:
        duration = probe_duration(path)
    except IngestError:
        duration = 0.0
    if file_modified_ms:
        try:
            end = datetime.fromtimestamp(int(file_modified_ms) / 1000, tz=timezone.utc)
            return end - timedelta(seconds=duration), "file date"
        except (ValueError, OverflowError, OSError):
            pass
    return datetime.now(timezone.utc) - timedelta(seconds=duration), "upload time"


TIME_NOTE = {
    "entered": "recording time as entered",
    "video file": "recording time read from the video file",
    "file date": "recording time taken from the file's date",
    "upload time": "the video had no recording time, so the upload time was used",
}


def _start_ingest(target: Path, filename: str, *, camera_id: str, location_label: str,
                  recorded_at: str | None, file_modified_ms: str | None, visibility: str, kind: str) -> dict:
    if visibility not in {"public_demo", "approved_private", "internal_only"}:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="unknown visibility")
    if kind not in INGEST_KINDS:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="kind must be recorded_upload, live_feed or replay")
    try:
        started, time_source = _resolve_recording_time(target, recorded_at, file_modified_ms)
    except HTTPException:
        target.unlink(missing_ok=True)
        raise
    # A live segment is stamped when it was read, so its clock is the
    # ingestion clock (absolute but a little late), not the camera's.
    clock = "ingestion_clock" if kind == "live_feed" else "source_clock"
    source_id = target.stem

    def work(log):
        log(TIME_NOTE[time_source])
        replaced = replace_earlier_copy(target, source_id, kind)
        if replaced:
            log("this video was uploaded before; the earlier copy was replaced, so it is not listed twice")
        try:
            return ingest_file(
                target,
                source_id=source_id,
                camera_id=camera_id or "cam_upload_1",
                location_label=location_label.strip() or None,
                recorded_at=started,
                kind=kind,
                clock=clock,
                visibility=visibility,
                log=log,
                delete_original=True,
            )
        finally:
            target.unlink(missing_ok=True)

    return start_job(filename or "uploaded video", work)


def fingerprint_dir() -> Path:
    return media_dir() / "fingerprints"


def video_fingerprint(path: Path) -> str:
    """SHA-256 of the file: the same video uploaded twice has the same one."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def replace_earlier_copy(path: Path, source_id: str, kind: str) -> str | None:
    """If this exact video was uploaded before, remove the earlier recording
    so its items are not listed twice. Returns the replaced source id."""
    if kind != "recorded_upload":
        return None
    folder = fingerprint_dir()
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / f"{video_fingerprint(path)}.txt"
    earlier = marker.read_text().strip() if marker.exists() else ""
    marker.write_text(source_id)
    if earlier and earlier != source_id and SOURCE_ID.match(earlier) and remove_source(earlier):
        return earlier
    return None


def _save_stream(read, target: Path) -> int:
    """Write chunks from ``read`` to ``target``; clear errors, no half files."""
    size = 0
    try:
        with target.open("ab") as handle:
            while chunk := read(1024 * 1024):
                size += len(chunk)
                if target.stat().st_size + len(chunk) > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=TOO_BIG)
                handle.write(chunk)
    except OSError as error:
        target.unlink(missing_ok=True)
        if error.errno == errno.ENOSPC:
            raise HTTPException(status_code=507, detail=NO_ROOM) from error
        raise
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return size


@app.post("/api/ingest")
def ingest(
    file: UploadFile = File(...),
    camera_id: str = Form("cam_upload_1"),
    location_label: str = Form(""),
    recorded_at: str | None = Form(None),
    file_modified_ms: str | None = Form(None),
    visibility: str = Form("approved_private"),
    kind: str = Form("recorded_upload"),
):
    """Upload a clip in one request (small files, tools, live segments).

    Live cameras and replays use this same path: tools/live_ingest.py cuts
    the stream into segments and posts each one with kind=live_feed (or
    replay), so everything downstream behaves identically. The web page
    uses the chunked upload below, which survives slow phone connections.
    """
    if kind not in INGEST_KINDS:
        raise HTTPException(status_code=400, detail="kind must be recorded_upload, live_feed or replay")
    # The raw video can be hundreds of MB. It waits on the container's
    # scratch disk, not the small persistent volume; only the compressed
    # playback copy is kept.
    uploads = incoming_dir()
    uploads.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "clip.mp4").suffix.lower()[:8] or ".mp4"
    target = uploads / f"{_new_source_id(INGEST_KINDS[kind])}{suffix}"
    if _save_stream(file.file.read, target) == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="the uploaded file is empty")
    return _start_ingest(target, file.filename or "uploaded video", camera_id=camera_id,
                         location_label=location_label, recorded_at=recorded_at,
                         file_modified_ms=file_modified_ms, visibility=visibility, kind=kind)


# Chunked upload: a phone sends the video in small pieces, each its own
# short request, so a slow connection never hits a proxy timeout and the
# page can show real progress. A failed piece is simply sent again.
UPLOAD_ID = re.compile(r"^src_upload_\d{14}_[0-9a-f]{4}$")
CHUNK_LIMIT = 16 * 1024 * 1024
UPLOADS: dict[str, Path] = {}
TOO_BIG = "This video is larger than the upload limit set on this server (MAX_UPLOAD_MB)."


@app.post("/api/uploads")
def upload_start(filename: str = Form("clip.mp4"), size: int = Form(0)):
    if size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=TOO_BIG)
    uploads = incoming_dir()
    uploads.mkdir(parents=True, exist_ok=True)
    # The raw video plus its small copy must fit on the disk at once.
    if size and shutil.disk_usage(uploads).free < size + 60 * 1024 * 1024:
        raise HTTPException(status_code=507, detail=NO_ROOM)
    suffix = Path(filename).suffix.lower()[:8] or ".mp4"
    if not re.fullmatch(r"\.[a-z0-9]{1,7}", suffix):
        suffix = ".mp4"
    upload_id = _new_source_id("upload")
    target = uploads / f"{upload_id}{suffix}"
    target.write_bytes(b"")
    UPLOADS[upload_id] = target
    return {"upload_id": upload_id, "chunk_bytes": 8 * 1024 * 1024}


def _upload_target(upload_id: str) -> Path:
    target = UPLOADS.get(upload_id) if UPLOAD_ID.match(upload_id) else None
    if target is None or not target.exists():
        raise HTTPException(status_code=404, detail="This upload has expired. Choose the video and upload it again.")
    return target


@app.put("/api/uploads/{upload_id}")
async def upload_chunk(upload_id: str, request: Request, offset: int = 0):
    target = _upload_target(upload_id)
    have = target.stat().st_size
    body = await request.body()
    if len(body) > CHUNK_LIMIT:
        raise HTTPException(status_code=413, detail="piece too large")
    if offset + len(body) <= have:
        return {"received": have}  # a retry of a piece we already have
    if offset != have:
        raise HTTPException(status_code=409, detail=f"expected offset {have}")
    if have + len(body) > MAX_UPLOAD_BYTES:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=413, detail=TOO_BIG)
    try:
        with target.open("ab") as handle:
            handle.write(body)
    except OSError as error:
        target.unlink(missing_ok=True)
        if error.errno == errno.ENOSPC:
            raise HTTPException(status_code=507, detail=NO_ROOM) from error
        raise
    return {"received": have + len(body)}


@app.post("/api/uploads/{upload_id}/finish")
def upload_finish(
    upload_id: str,
    filename: str = Form("uploaded video"),
    location_label: str = Form(""),
    recorded_at: str | None = Form(None),
    file_modified_ms: str | None = Form(None),
):
    target = _upload_target(upload_id)
    UPLOADS.pop(upload_id, None)
    if target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="the uploaded file is empty")
    return _start_ingest(target, filename, camera_id="cam_upload_1", location_label=location_label,
                         recorded_at=recorded_at or None, file_modified_ms=file_modified_ms,
                         visibility="approved_private", kind="recorded_upload")


# Real footage that may be shown publicly: CAVIAR, Creative Commons BY-SA.
# Acknowledgement requested by the dataset: EC Funded CAVIAR project/IST 2001 37540,
# http://homepages.inf.ed.ac.uk/rbf/CAVIAR/
CAVIAR_BASE = "https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1"
# The CAVIAR INRIA camera looks down through a glass railing (lower left)
# onto another floor. People and plants down there are not in this room.
CAVIAR_IGNORE = (
    ((0.0, 0.514), (0.104, 0.590), (0.3125, 0.660), (0.495, 0.694), (0.521, 1.0), (0.0, 1.0)),
)

SAMPLES = {
    "left_bag_at_chair": ("LeftBag_AtChair/LeftBag_AtChair.mpg", "Person leaves a bag at the chairs"),
    "left_bag_picked_up": ("LeftBag_PickedUp/LeftBag_PickedUp.mpg", "Person leaves a bag, then picks it up"),
    "left_bag": ("LeftBag/LeftBag.mpg", "Person leaves a bag by the wall"),
    "left_box": ("LeftBox/LeftBox.mpg", "Person leaves a box"),
}


def sample_original(sample_id: str) -> Path:
    """Downloaded CAVIAR originals are kept (13–17 MB each) so re-runs and
    diagnostics use exactly the pixels the detector saw."""
    return media_dir() / "samples" / f"{sample_id}.mpg"


# Computer-drawn footage, made on the server by tools/make_classroom_clip.py.
# Labelled as simulated everywhere it appears.
SIMULATED = {
    "classroom_jacket": "Simulated: a jacket forgotten in a classroom",
}


def render_simulated(sample_id: str, target: Path) -> None:
    import importlib.util

    script = Path(__file__).resolve().parent.parent / "tools" / "make_classroom_clip.py"
    spec = importlib.util.spec_from_file_location("make_classroom_clip", script)
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    partial = target.with_suffix(".part.mp4")
    module.render(str(partial), minutes=10)
    partial.replace(target)


@app.get("/api/samples")
def samples():
    return {
        "credit": "CAVIAR dataset (EC Funded CAVIAR project/IST 2001 37540), CC BY-SA",
        "samples": [{"id": key, "title": title, "simulated": False} for key, (_, title) in SAMPLES.items()]
        + [{"id": key, "title": title, "simulated": True} for key, title in SIMULATED.items()],
    }


@app.post("/api/samples/{sample_id}")
def ingest_sample(sample_id: str):
    """Fetch a real CAVIAR clip on the server and process it like an upload.

    The clips were recorded in 2003. They are replayed with timestamps from
    the moment of ingest (clock = ingestion_clock) so they can be searched
    as today's footage, and the location label says so.
    """
    if sample_id in SIMULATED:
        return start_job(SIMULATED[sample_id], lambda log: ingest_simulated(sample_id, log))
    if sample_id not in SAMPLES:
        raise HTTPException(status_code=404, detail="unknown sample")
    path, title = SAMPLES[sample_id]

    def work(log):
        cached = sample_original(sample_id)
        if not cached.exists():
            cached.parent.mkdir(parents=True, exist_ok=True)
            partial = cached.with_suffix(".part")
            log("downloading the sample clip from the CAVIAR archive")
            request = urllib.request.Request(f"{CAVIAR_BASE}/{path}", headers={"User-Agent": "FoundIt/0.2"})
            try:
                with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as handle:
                    shutil.copyfileobj(response, handle)
                partial.replace(cached)
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                partial.unlink(missing_ok=True)
                raise HTTPException(status_code=502, detail=f"could not download the sample clip: {error}") from error
        incoming = media_dir() / "incoming"
        incoming.mkdir(parents=True, exist_ok=True)
        target = incoming / f"{sample_id}_{secrets.token_hex(3)}.mpg"
        shutil.copyfile(cached, target)
        try:
            return ingest_file(
                target,
                source_id=_new_source_id(f"caviar_{sample_id}"),
                camera_id="cam_caviar_inria",
                location_label=f"CAVIAR sample: {title} (INRIA lobby, 2003, replayed as today)",
                recorded_at=None,
                kind="replay",
                clock="ingestion_clock",
                visibility="public_demo",
                log=log,
                detector_config=DetectorConfig(ignore_polygons=CAVIAR_IGNORE),
            )
        finally:
            target.unlink(missing_ok=True)

    return start_job(title, work)


@app.get("/api/footage/{source_id}/tracks")
def footage_tracks(source_id: str):
    """What the detector sees in stored footage, track by track.

    Read-only diagnostics for tuning on real clips: re-runs detection on
    the playback copy and returns every track, including the ones the
    pipeline then sets aside as people, with the per-moment distance to the
    nearest moving person.
    """
    from statistics import median

    from .core.detector import detect_left_items
    from .core.pipeline import is_person_like

    path = media_dir() / f"{source_id}.mp4"
    if not SOURCE_ID.match(source_id) or not path.exists():
        raise HTTPException(status_code=404, detail="no playback copy for that footage")
    analysed = "playback copy"
    config = DetectorConfig()
    matches = [key for key in SAMPLES if source_id.startswith(f"src_caviar_{key}_")]
    if matches:
        sample_id = max(matches, key=len)  # "left_bag" is a prefix of "left_bag_at_chair"
        config = DetectorConfig(ignore_polygons=CAVIAR_IGNORE)
        if sample_original(sample_id).exists():
            path, analysed = sample_original(sample_id), f"original sample file ({sample_id})"
    with WORKER:
        result = detect_left_items(path, config)
    return {
        "analysed": analysed,
        "frames": result.frames_analysed,
        "frame_size": result.frame_size,
        "ghosts_healed": result.ghosts_healed,
        "scene_resets": result.scene_resets,
        "tracks": [
            {
                "id": t.track_id,
                "placed_s": round(t.placed_offset_s, 1),
                "detected_s": round(t.detected_offset_s, 1),
                "last_seen_s": round(t.last_seen_offset_s, 1),
                "end": t.end_reason,
                "colour": t.colour_name(),
                "bbox": t.bbox,
                "person_like": is_person_like(t),
                "motion_median": round(median(p.internal_motion for p in t.points), 3),
                "surround_activity": round(t.surround_activity, 3),
                "distance": [
                    [round(p.offset_s, 1), None if p.person_distance_ratio is None else round(p.person_distance_ratio, 3)]
                    for p in t.points[::5]
                ],
            }
            for t in result.tracks
        ],
    }


@app.delete("/api/footage/{source_id}")
def delete_footage(source_id: str):
    """Delete a recording, its playback copy and every record derived from it."""
    if not SOURCE_ID.match(source_id) or source_id.startswith("src_demo"):
        raise HTTPException(status_code=400, detail="that footage cannot be deleted here")
    removed = remove_source(source_id)
    if not removed:
        raise HTTPException(status_code=404, detail="no such footage")
    return {"deleted": source_id, "records_removed": removed}


def remove_source(source_id: str) -> int:
    store = get_store()
    try:
        observation_ids = [o["observation_id"] for o in store.observations_for_source(source_id)]
        removed = store.delete_source(source_id)
    finally:
        store.close()
    (media_dir() / f"{source_id}.mp4").unlink(missing_ok=True)
    for observation_id in observation_ids:
        if OBS_ID.match(observation_id):
            (crops_dir() / f"{observation_id}.jpg").unlink(missing_ok=True)
            (crops_dir() / f"{observation_id}.json").unlink(missing_ok=True)
    return removed


def ingest_simulated(sample_id: str, log) -> dict:
    cached = media_dir() / "samples" / f"{sample_id}.mp4"
    if not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        log("drawing the simulated classroom clip (about a minute)")
        render_simulated(sample_id, cached)
    incoming = media_dir() / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    target = incoming / f"{sample_id}_{secrets.token_hex(3)}.mp4"
    shutil.copyfile(cached, target)
    try:
        return ingest_file(
            target,
            source_id=_new_source_id(f"sim_{sample_id}"),
            camera_id="cam_simulated_classroom",
            location_label="Simulated classroom (computer-drawn, not real footage)",
            recorded_at=None,
            kind="replay",
            clock="ingestion_clock",
            visibility="public_demo",
            log=log,
        )
    finally:
        target.unlink(missing_ok=True)


@app.get("/api/footage")
def footage():
    """Everything that has been processed, newest first, with what was found."""
    store = get_store()
    try:
        sources = sorted(
            store.sources(), key=lambda s: s.get("recording_started_at") or "", reverse=True
        )
        return {"footage": [footage_summary(store, s) for s in sources]}
    finally:
        store.close()


# ---------------------------------------------------------------- demos

DEMO_STATUS: dict[str, str] = {}   # id -> "ready" | "building" | "waiting" | "failed: ..."
DEMO_LOCK = threading.Lock()


def demos_data_dir() -> Path:
    return Path(os.environ.get("DATABASE_PATH", str(DEMO_DB))).parent


def _demo_db(demo_id: str) -> Path:
    return demo_registry.demo_root(demos_data_dir(), demo_id) / "foundit.db"


def build_demo(demo: demo_registry.Demo, log=None) -> None:
    """Process a demo video once, into its own database."""
    root = demo_registry.demo_root(demos_data_dir(), demo.id)
    if demo_registry.is_built(root):
        return
    if root.exists():
        shutil.rmtree(root)
    (root / "media").mkdir(parents=True)
    work = root / "source.mp4"
    shutil.copyfile(demo.video, work)
    with using_database(root / "foundit.db"):
        summary = ingest_file(
            work, source_id=f"src_demo_{demo.id}", camera_id=f"cam_demo_{demo.id}",
            location_label=demo.location, recorded_at=parse_timestamp(demo.recorded_at),
            kind="replay", clock="source_clock", visibility="public", log=log,
            # The object detector was trained on photos; it doesn't recognise the
            # drawn jacket in the simulated clips, so it is only used on real video.
            check_objects=not demo.simulated, delete_original=True,
            # The AI describer doesn't recognise drawn objects either (it can call the
            # drawn jacket "not an item"), so simulated clips keep the plain description.
            describe=not demo.simulated,
        )
    work.unlink(missing_ok=True)
    duration = probe_duration(root / "media" / f"src_demo_{demo.id}.mp4")
    poster = root / "poster.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(min(20.0, duration / 3)), "-i",
                    str(root / "media" / f"src_demo_{demo.id}.mp4"), "-frames:v", "1", "-vf", "scale=640:-2",
                    str(poster)], check=False)
    highlight = None
    items = [it for it in summary.get("items", []) if it.get("events")]
    if items:
        first = items[0]
        box_file = root / "media" / "crops" / f"{first['observation_id']}.json"
        try:
            box = {k: float(v) for k, v in json.loads(box_file.read_text()).items() if k in ("x", "y", "w", "h")}
        except (OSError, ValueError):
            box = None
        highlight = {"seek_s": first["events"][0]["offset_s"], "box": box, "time": first["events"][0]["local_time"]}
    demo_registry.mark_built(root, duration, highlight)


def build_all_demos() -> None:
    for demo in demo_registry.DEMOS:
        with DEMO_LOCK:
            DEMO_STATUS[demo.id] = "building"
        try:
            build_demo(demo)
            DEMO_STATUS[demo.id] = "ready"
        except Exception as exc:  # keep the other demos going
            DEMO_STATUS[demo.id] = f"failed: {exc}"
            print(f"demo {demo.id} failed: {exc}")


def start_demo_builds() -> None:
    for demo in demo_registry.DEMOS:
        root = demo_registry.demo_root(demos_data_dir(), demo.id)
        DEMO_STATUS[demo.id] = "ready" if demo_registry.is_built(root) else "waiting"
    if any(state != "ready" for state in DEMO_STATUS.values()) and os.environ.get("FOUNDIT_BUILD_DEMOS", "1") == "1":
        threading.Thread(target=build_all_demos, name="demo-builds", daemon=True).start()


@app.on_event("startup")
def _build_demos_in_background() -> None:
    start_demo_builds()


@app.get("/api/demos")
def list_demos():
    out = []
    for d in demo_registry.DEMOS:
        root = demo_registry.demo_root(demos_data_dir(), d.id)
        info = demo_registry.built_info(root) if demo_registry.is_built(root) else {}
        out.append(d.public() | {
            "status": "ready" if info else DEMO_STATUS.get(d.id, "waiting").split(":")[0],
            "video": f"/demos/{d.id}/media/src_demo_{d.id}.mp4" if info else None,
            "highlight": info.get("highlight"),
        })
    return {"demos": out}


def _demo_or_404(demo_id: str) -> demo_registry.Demo:
    demo = demo_registry.BY_ID.get(demo_id)
    if demo is None:
        raise HTTPException(status_code=404, detail="unknown demo")
    return demo


@app.post("/api/demos/{demo_id}/chat")
def demo_chat(demo_id: str, payload: dict):
    demo = _demo_or_404(demo_id)
    text = _message(payload)
    root = demo_registry.demo_root(demos_data_dir(), demo.id)
    if not demo_registry.is_built(root):
        state = DEMO_STATUS.get(demo.id, "waiting")
        detail = ("This demo is still being prepared. Try again in a minute."
                  if not state.startswith("failed") else "This demo could not be prepared.")
        raise HTTPException(status_code=503, detail=detail)
    now = demo.now(demo_registry.built_duration(root))
    with using_database(root / "foundit.db"):
        store = get_store()
        try:
            result = answer_message(
                store, text, list(demo.questions.get("en", [])), now_provider=lambda: now,
                media_for=lambda sid: f"/demos/{demo.id}/media/{sid}.mp4" if SOURCE_ID.match(sid) else None,
                crop_for=lambda oid: (f"/demos/{demo.id}/crops/{oid}.jpg"
                                      if OBS_ID.match(oid) and (crops_dir() / f"{oid}.jpg").exists() else None),
            )
        finally:
            store.close()
    answer = result.get("answer")
    if answer and answer.get("scope_statement"):
        # "today" in a demo is the day the demo video was recorded
        answer["scope_statement"] = answer["scope_statement"].replace("(today)", "(the day of this demo video)")
    return result


@app.get("/demos/{demo_id}/poster.jpg")
def demo_poster(demo_id: str):
    demo = _demo_or_404(demo_id)
    built = demo_registry.demo_root(demos_data_dir(), demo.id) / "poster.jpg"
    if built.exists():
        return FileResponse(built, media_type="image/jpeg")
    shipped = demo_registry.DEMO_VIDEOS / f"{demo.id}.jpg"
    if shipped.exists():
        return FileResponse(shipped, media_type="image/jpeg")
    raise HTTPException(status_code=404, detail="no poster yet")


@app.get("/demos/{demo_id}/media/{name}")
def demo_media(demo_id: str, name: str):
    demo = _demo_or_404(demo_id)
    source_id = name.removesuffix(".mp4")
    path = demo_registry.demo_root(demos_data_dir(), demo.id) / "media" / name
    if not name.endswith(".mp4") or not SOURCE_ID.match(source_id) or not path.exists():
        raise HTTPException(status_code=404, detail="no video")
    return FileResponse(path, media_type="video/mp4")


@app.get("/demos/{demo_id}/crops/{name}")
def demo_crop(demo_id: str, name: str):
    demo = _demo_or_404(demo_id)
    observation_id = name.removesuffix(".jpg")
    path = demo_registry.demo_root(demos_data_dir(), demo.id) / "media" / "crops" / name
    if not name.endswith(".jpg") or not OBS_ID.match(observation_id) or not path.exists():
        raise HTTPException(status_code=404, detail="no picture")
    return FileResponse(path, media_type="image/jpeg")


@app.exception_handler(IngestError)
def ingest_error_handler(request: Request, exc: IngestError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})
