"""The web page's upload: chunked, retry-safe, and the recording time read
from the video when the person leaves it alone."""

from __future__ import annotations

import importlib
import subprocess
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.pipeline import ffmpeg_available, probe_creation_time, probe_width

needs_ffmpeg = pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg not installed")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "u.db"))
    monkeypatch.setenv("UPLOAD_TMP_DIR", str(tmp_path / "scratch"))
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    import app.main as main_module

    importlib.reload(main_module)
    return TestClient(main_module.app)


def wait(client, job_id):
    for _ in range(400):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.25)
    raise AssertionError("job did not finish")


def make_clip(path, size="320x240", seconds=4, creation=None):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=10", "-t", str(seconds),
           "-pix_fmt", "yuv420p"]
    if creation:
        cmd += ["-metadata", f"creation_time={creation}"]
    subprocess.run(cmd + [str(path)], check=True, timeout=60)
    return path


@needs_ffmpeg
def test_recording_time_is_read_from_the_video(tmp_path):
    clip = make_clip(tmp_path / "a.mp4", creation="2026-11-28T13:05:00.000000Z")
    assert probe_creation_time(clip) == datetime(2026, 11, 28, 13, 5, tzinfo=timezone.utc)
    assert probe_creation_time(make_clip(tmp_path / "b.mp4")) is None


@needs_ffmpeg
def test_width_accounts_for_size(tmp_path):
    assert probe_width(make_clip(tmp_path / "w.mp4", size="1280x720", seconds=1)) == 1280


@needs_ffmpeg
def test_chunked_upload_end_to_end_with_retry(client, tmp_path):
    from tests.scenes import left_behind

    clip = left_behind(tmp_path / "phone.mp4")
    data = clip.read_bytes()
    start = client.post("/api/uploads", data={"filename": "phone.mp4", "size": str(len(data))}).json()
    upload_id, piece = start["upload_id"], 100_000
    for offset in range(0, len(data), piece):
        r = client.put(f"/api/uploads/{upload_id}?offset={offset}", content=data[offset:offset + piece])
        assert r.status_code == 200, r.text
        if offset == 0:  # the same piece again, as after a dropped reply
            again = client.put(f"/api/uploads/{upload_id}?offset=0", content=data[:piece])
            assert again.json()["received"] == min(piece, len(data))
    gap = client.put(f"/api/uploads/{upload_id}?offset={len(data) + 5}", content=b"x")
    assert gap.status_code == 409
    finish = client.post(f"/api/uploads/{upload_id}/finish",
                         data={"filename": "phone.mp4", "file_modified_ms": "1764334800000"})
    job = wait(client, finish.json()["job_id"])
    assert job["status"] == "done", job.get("error")
    assert len(job["result"]["items"]) == 1
    # No time typed and none in the file: the phone's file date was used.
    assert any("file's date" in line for line in job["log"])
    # The chat answer tells the player where to circle the item.
    # The phone's file date (ms) is 28 Nov 2025 13:00 UTC, so the clip is from that day.
    answer = client.post("/api/chat", json={"message": "Did anyone leave a gray bag on 28 November 2025?"}).json()["answer"]
    box = answer["matches"][0]["item_box"]
    assert set(box) == {"x", "y", "w", "h"} and 0 <= box["x"] < 1 and 0 < box["w"] < 0.5
    # Deleting the footage removes the box with the picture.
    source_id = job["result"]["source_id"]
    assert client.delete(f"/api/footage/{source_id}").status_code == 200
    import app.main as main_module
    assert not list(main_module.crops_dir().glob("*.json"))


def test_unknown_or_finished_upload_is_refused(client):
    r = client.put("/api/uploads/src_upload_20260101000000_abcd?offset=0", content=b"x")
    assert r.status_code == 404
    assert client.post("/api/uploads/../../etc/finish").status_code == 404


def test_long_videos_are_accepted_when_the_disk_has_room(client, monkeypatch):
    """Hours of footage are the point: no 500 MB cap by default."""
    import collections

    import app.main as main_module

    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(main_module.shutil, "disk_usage", lambda p: usage(10**12, 0, 10**12))
    r = client.post("/api/uploads", data={"filename": "three_hours.mov", "size": str(12 * 1024**3)})
    assert r.status_code == 200, r.text


def test_an_explicit_cap_is_still_honoured(client, monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(main_module, "MAX_UPLOAD_BYTES", 500 * 1024 * 1024)
    r = client.post("/api/uploads", data={"filename": "big.mov", "size": str(600 * 1024 * 1024)})
    assert r.status_code == 413
    assert "MAX_UPLOAD_MB" in r.json()["detail"]


@needs_ffmpeg
def test_large_video_is_analysed_from_the_small_copy(client, tmp_path):
    clip = make_clip(tmp_path / "hd.mp4", size="1280x720", seconds=3, creation="2026-11-28T10:00:00Z")
    with clip.open("rb") as handle:
        r = client.post("/api/ingest", files={"file": ("hd.mp4", handle, "video/mp4")})
    job = wait(client, r.json()["job_id"])
    assert job["status"] == "done", job.get("error")
    assert any("read from the video file" in line for line in job["log"])
    assert job["result"]["recorded_local"]


@needs_ffmpeg
def test_playback_copy_caps_frame_rate_at_15(tmp_path):
    from app.core.pipeline import make_playback_copy, probe_fps

    fast = tmp_path / "fast.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", "-t", "2",
                    "-pix_fmt", "yuv420p", str(fast)], check=True, timeout=60)
    slow = make_clip(tmp_path / "slow.mp4", seconds=2)  # 10 fps stays 10
    assert round(probe_fps(make_playback_copy(fast, tmp_path / "f_out.mp4"))) == 15
    assert round(probe_fps(make_playback_copy(slow, tmp_path / "s_out.mp4"))) == 10


def test_upload_that_cannot_fit_is_refused_up_front(client, monkeypatch):
    import collections

    import app.main as main_module

    usage = collections.namedtuple("usage", "total used free")
    monkeypatch.setattr(main_module.shutil, "disk_usage", lambda p: usage(10**9, 9 * 10**8, 100 * 1024 * 1024))
    r = client.post("/api/uploads", data={"filename": "clip.mov", "size": str(200 * 1024 * 1024)})
    assert r.status_code == 507
    assert "free disk space" in r.json()["detail"]


def test_killed_conversion_says_out_of_memory(tmp_path, monkeypatch):
    import subprocess as sp

    from app.core import pipeline

    monkeypatch.setattr(pipeline, "probe_fps", lambda p: 30.0)
    monkeypatch.setattr(pipeline.subprocess, "run",
                        lambda *a, **k: sp.CompletedProcess(a, -9, "", ""))
    with pytest.raises(pipeline.IngestError, match="out of memory"):
        pipeline.make_playback_copy(tmp_path / "in.mp4", tmp_path / "out.mp4")


@needs_ffmpeg
def test_hdr_phone_video_is_tone_mapped_to_normal_colour(tmp_path):
    from app.core.pipeline import make_playback_copy, probe_color_transfer

    hdr = tmp_path / "hdr.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30", "-t", "2",
                    "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le",
                    "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc",
                    "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
                    str(hdr)], check=True, timeout=120)
    assert probe_color_transfer(hdr) == "arib-std-b67"
    out = make_playback_copy(hdr, tmp_path / "out.mp4")
    assert probe_color_transfer(out) == "bt709"
    assert probe_width(out) == 960


def test_threads_follow_the_machine(monkeypatch):
    from app.core.pipeline import ffmpeg_threads

    monkeypatch.setenv("FFMPEG_THREADS", "3")
    assert ffmpeg_threads() == "3"


@needs_ffmpeg
def test_the_same_video_uploaded_twice_is_listed_once(client, tmp_path):
    from tests.scenes import left_behind

    clip = left_behind(tmp_path / "again.mp4")
    sources = []
    for _ in range(2):
        with clip.open("rb") as handle:
            r = client.post("/api/ingest", files={"file": ("again.mp4", handle, "video/mp4")},
                            data={"recorded_at": "2026-11-28T11:00:00Z"})
        job = wait(client, r.json()["job_id"])
        assert job["status"] == "done", job.get("error")
        sources.append(job["result"]["source_id"])
    listed = [f["source_id"] for f in client.get("/api/footage").json()["footage"] if f["source_id"].startswith("src_upload")]
    assert listed == [sources[1]]
    assert any("uploaded before" in line for line in job["log"])


def test_copies_of_one_item_from_repeat_uploads_show_once():
    """Seen with real clips: one jacket, four uploads of the same video
    (two trimmed), four results. One result, the copy that can circle it."""
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.core.chat import collapse_repeats

    when = datetime(2026, 11, 28, 11, 22, 24, tzinfo=timezone.utc)
    box = {"x": 0.0, "y": 0.53, "w": 0.19, "h": 0.08}

    def entry(source, item_box, colour="black", at=when):
        row = SimpleNamespace(source_id=source, state_at_event="likely_unattended", event_time=at)
        return (1.0, row, "14:22", "", True, {"primary_color": colour}, "/m.mp4", 54, "", None, item_box)

    scored = [entry("src_upload_20261128153811_de04", None), entry("src_upload_20261128155311_6571", None),
              entry("src_upload_20261128165031_7034", box), entry("src_upload_20261128171843_3d2a", box),
              entry("src_upload_20261128171843_3d2a", dict(box, x=0.6)),  # another item, same video
              entry("src_upload_20261128180000_aaaa", None, colour="gray")]
    kept = collapse_repeats(scored)
    assert len(kept) == 3
    assert kept[0][1].source_id == "src_upload_20261128171843_3d2a" and kept[0][10] == box
