# Running and deploying

## Local, in three commands

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
# open http://127.0.0.1:8000
```

No keys, no GPU, no model downloads. Demo footage seeds itself on first run.

---

# Deploying to Railway

## Why the Railway deploy kept failing

The `Dockerfile` had two stages, `base` and then `test`. A build with no `--target`, which is what Railway runs, builds the **last** stage, and that was `test`. Two failures followed from it:

1. **The build itself failed.** The `test` stage ran `pip install -r requirements-dev.txt`, but that file was never `COPY`'d into the image, so pip stopped with "Could not open requirements file".
2. **Even with that file copied, the deploy would fail.** The `test` stage's `CMD` runs pytest and exits. The web server never starts, so `/api/health` never answers and Railway marks the deploy failed.

**Fix:** the runtime stage is now the last stage in the file, and the `test` stage copies `requirements-dev.txt` before installing it. Keep `runtime` last. `railway.json` also no longer sets `"startCommand": null`; the Dockerfile `CMD` is the only start command. `pytest` and `httpx` moved out of `requirements.txt` into `requirements-dev.txt`, so they are no longer installed in production.

`CMD` stays in shell form so Railway's `$PORT` expands:

```
$ PORT=9099 sh -c 'echo "uvicorn ... --port ${PORT:-8000}"'
uvicorn ... --port 9099
```

## Deploy in six steps

1. **Push this repo.** Already public — good, that removes a whole class of failure.
2. In Railway: **New Project → Deploy from GitHub repo → `siudro/lost-and-found`**.
3. Railway detects `railway.json` and builds with the `Dockerfile`. Nothing else to configure.
4. **Add a volume.** Right-click the service → **Volumes → New Volume** → mount path `/data`.
5. **Set the variables** (Service → Variables):

   | Variable | Value |
   |---|---|
   | `DATABASE_PATH` | `/data/foundit.db` |
   | `VENUE_TIMEZONE` | `Asia/Riyadh` |

   That is all that is required. Everything else in `.env.example` is optional.
6. **Generate a domain.** Service → **Settings → Networking → Generate Domain**.

First build takes 3–5 minutes (it compiles nothing, but apt-installs ffmpeg). Redeploys after that are fast because Docker layer caching keeps the ffmpeg layer.

## Why a volume matters

Without `/data` mounted, every redeploy gives you a fresh container with an empty filesystem. The app still starts and re-seeds demo fixtures, so it *looks* fine — but anything you ingested is gone. That is a silent failure, which is why it is step 4 and not a footnote.

## Verifying the deploy worked

Hit `/api/health` on your domain. You should see:

```json
{"ok": true, "checks": [{"name": "python", "ok": true, ...}, ...], "warnings": 1}
```

Then open `/` — the readiness panel should show `storage — sqlite writable (mounted volume)`. If it says `local ./data/foundit.db`, the volume is not mounted and you are writing inside the container.

### If it still fails

| Symptom | Cause | Fix |
|---|---|---|
| Build fails on `apt-get update` | Railway builder is not using the Dockerfile | Check `railway.json` says `"builder": "DOCKERFILE"` |
| Container starts then exits | Wrong stage built, or `$PORT` not expanding | `runtime` must be the last stage in the `Dockerfile`; `CMD` must be shell form |
| Build fails: `Could not open requirements file` | Old `Dockerfile` with `test` as the last stage | Pull the fixed `Dockerfile` |
| Healthcheck times out | App slower than 120s to boot | Already raised from 100s; check build logs |
| 502 on the domain | Domain generated before deploy finished | Wait, or check deploy logs |
| `/api/ingest` returns 422 | ffmpeg missing | The Dockerfile installs it; check the build log for the `apt-get` step |

Read the **Deploy Logs** tab, not just the build log. The app prints its readiness report to stdout on every boot, so the container log is the fastest place to see what is actually wrong.

## What runs where

Everything runs in one container: web server, chat, SQLite, video decoding. No separate worker, no external database, no GPU. A 60-second 1080p clip takes a few seconds to process at 1 fps sampling on a single CPU.

---

# Local Docker (optional)

```bash
docker build -t foundit .
docker run -p 8000:8000 -v foundit-data:/data foundit
```

The image is `python:3.12-slim` plus ffmpeg. Run the tests inside it too:

```bash
docker build --target test -t foundit:test .
docker run --rm foundit:test
```

---

# AI providers and how to get keys

**You do not need any of these to deploy or demo.** The app starts with every key unset and says so. Each row below is a quality improvement, not a dependency.

Check what is live at any time: `GET /api/providers` or the readiness panel in the UI.

| # | Provider | Key | Where to get it | Cost | What improves | Without it |
|---|---|---|---|---|---|---|
| 1 | `open_vocab_detector` | `DETECTOR_MODEL` | No key. Set to a model name, e.g. `yolov8x-worldv2`. Weights auto-download on first use. | Free | Finds items **by name** ("jacket") instead of by blob. Big recall gain in clutter. | Motion-based detection only |
| 2 | `sam_segmenter` | `SAM_CHECKPOINT` + `HF_TOKEN` | [huggingface.co/facebook/sam-vit-base](https://huggingface.co/facebook/sam-vit-base) — sign in, accept the licence, then **Settings → Access Tokens → New token (read)**. Set `SAM_CHECKPOINT` to `facebook/sam-vit-base`. | Free (gated) | Clean item masks → better appearance crops | Bounding boxes from the detector |
| 3 | `captioner` | `LLM_API_KEY` (same key) | [OpenAI](https://platform.openai.com/api-keys). Limit per video with `CAPTIONS_PER_VIDEO` (default 12). | Two low-detail images per item, roughly a fraction of a cent each with gpt-4o-mini | Real descriptions: "gray hoodie with a hood, a zipper"; photo search by item type and features | Colour and position only; photo search by colour only |
| 4 | `llm_answerer` | `LLM_API_KEY` + `LLM_MODEL` | Same providers as above. Model name, e.g. `gpt-4o-mini` or `gemini-2.0-flash`. | < $0.01 per conversation | Friendlier phrasing | Template text, identical facts |
| 5 | `text_embedder` | `EMBED_MODEL` | No key for local models (e.g. `all-MiniLM-L6-v2`, auto-downloads). Key only if using a hosted one. | Free locally | Catches paraphrases ("overcoat" → "jacket") | Keyword retrieval only |

### Getting a Hugging Face token for SAM (the only fiddly one)

1. Create a free account at [huggingface.co](https://huggingface.co/join).
2. Open the model page and click **Agree and access repository** — SAM is licence-gated, so this step is required even though it is free.
3. **Settings → Access Tokens → New token**, type **Read**.
4. Copy it into `HF_TOKEN`. The `hf_...` value is real; `public` is not a token and will fail.

Do **not** commit this token. `.env` is gitignored, and on Railway set it under Variables, never in code.

### Important: the LLM cannot change what is true

The answer is composed from evidence in `app/core/answer.py` **first**, then optionally rephrased. The model never sees a version of the answer that contains a handover claim, because one is never constructed. Adding `LLM_API_KEY` changes the wording, not the facts — and there is a test that proves it.

---

# Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -q                   # 77 tests
python tests/validate_fixtures.py            # 140 schema + rule checks
python tests/test_rules_catch_violations.py  # 15/15 forbidden states rejected
```

`pytest -q -k honesty` runs only the rules that decide whether the project is worth submitting.

# Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Chat interface |
| POST | `/api/chat` | `{"message": "..."}` |
| POST | `/api/ingest` | upload clip + `recorded_at` |
| GET | `/api/health` | readiness (also the Docker healthcheck) |
| GET | `/api/providers` | which AI is configured, and what happens without it |
| GET | `/api/stats` | row counts and sources |

# The interface

The home page is a chat. Footage (upload, samples, recordings on file) and How it works (limits, system status) are separate tabs. Greetings, thanks and "what can you do" get a short conversational reply (`app/core/conversation.py`); everything else goes to the footage search. A link such as `/?q=Did%20anyone%20leave%20a%20bag%20today%3F` opens the chat and asks that question, which is handy for demos.

# The LLM

Set `LLM_API_KEY` (an OpenAI key) in Railway > Variables. With it, the chat (`app/ai/llm.py`):

- rewrites each search answer into a short reply. The composed `body` stays the record; only `lead` changes, and the page labels the reply "Written with AI";
- answers chat that is not a search ("my name is Sara") and steers back to describing the item.

Guards: every clock time, number, colour, kind of item and place in a reply must appear in the search result (`app/ai/reply_check.py`, English and Arabic), and replies claiming a handover are discarded. In all those cases the composed text is used. Greetings never call the API, identical questions are cached, there is a daily call cap (`LLM_DAILY_CALL_LIMIT`, default 150) and a reply cap (`LLM_MAX_OUTPUT_TOKENS`, default 160). `GET /api/llm/status` shows today's usage and never shows the key. Without a key, everything still works with composed text.

# Simulated classroom clip

`tools/make_classroom_clip.py` draws a 10-minute fixed-camera classroom scene: a class arrives, one student hangs a gray hooded jacket on a chair, the lesson runs, everyone leaves at the bell, and the jacket stays while a cleaner works on the far side. It is computer-drawn and labelled SIMULATED on screen and in the site, so it is a demo aid, not evidence of accuracy on real jackets. The Footage tab offers it as a one-click sample; the server draws it on first use (about a minute). `tests/test_detector.py` checks a 4-minute version: exactly one item, the gray jacket, likely unattended.

# Testing with footage

On the home page:

1. **Add footage.** Upload a video, or click one of the real CAVIAR sample clips (the server downloads it). Processing runs in the background and the page shows progress. Uploads have no fixed size limit: the page sends the video in 8 MB pieces, and the real limit is free disk space, checked before the upload starts. `MAX_UPLOAD_MB` sets a cap if you want one. HDR phone video is tone-mapped to normal colours. Video conversion uses all cores on a normal computer and one thread on a small server (`FFMPEG_THREADS` overrides). A playback copy (H.264, no audio) is kept on the volume under `media/`.
2. **Ask.** Example questions update to the day of the newest footage. Each match has a video player that jumps to the moment.

Good test footage: a phone on a shelf, not moving, filming a room. Someone puts a bag or jacket down, stays a few seconds, walks out of view, and the camera keeps recording for at least 30 more seconds.

Unattended thresholds for ingested footage (environment variables): `UNATTENDED_STATIONARY_S` (default 10), `UNATTENDED_DESERTED_S` (default 15; alone this long = possibly unattended, twice this long = likely unattended).

# How the detector works

`app/core/detector.py` keeps two background models of the scene. The long one remembers the empty room; the short one catches up within about a second. Pixels that differ from the long model but already match the short one belong to something that arrived and stopped moving. Those are grouped into items and tracked, and for every moment the distance to the nearest moving person is recorded. `pipeline.py` then judges each track with the rules in `unattended.py`, keeping first-seen, onset and confirmation times separate.

# Known limits

- The detector does not know what an item is. The item type is reported as unknown, and answers say so and point to the clip.
- Anything already in view when the recording starts becomes part of the background and is not detected.
- Seated people barely move, so the still parts of their bodies look like objects. Two rules handle this: shapes that keep moving like a person are ignored, and something that had a person right beside it the whole time and then left with them is not reported (`KEPT_WITH_OWNER_S` in `pipeline.py`). The cost: a bag kept at its owner's feet for over a minute and then taken away is not reported either, which is right for lost property.
- Ghost healing only erases pixels that have gone back to the original empty room, or bare floor that matches its surroundings, and never while someone is moving next to the region. Earlier versions erased a gray jacket hung on a chair because the chair behind it had more edges.
- A person who stands completely still can look like an item; shapes whose pixels keep moving like a person's are ignored, but not every case is caught.
- Areas that look onto somewhere else (a glass railing over another floor, a window onto a street) need an ignore zone: `DetectorConfig(ignore_polygons=...)`. The CAVIAR samples use one for the glass railing in the lower left. Uploads have no ignore zone yet; there is no UI for drawing one.
- Something cut off by the edge of the picture and less than 12 pixels thick there is not reported: too little of it is in view to judge.
- The camera must not move. A large sudden change (camera bumped, lights switched) rebuilds the background, and any items being tracked at that moment are dropped.
- No SAM or captioner enabled by default, so descriptions come from colour and position in the frame.
- Demo fixtures are hand-written to exercise the contract, not captured from real footage.
- No live camera ingest — recorded upload and replay only.


# AI descriptions and photo search

With `LLM_API_KEY` set, each processed video gets an AI description for up to `CAPTIONS_PER_VIDEO` found items (`app/ai/captioner.py`). Each call sends two small images at detail "low" (a close crop and the wider view) and asks for a fixed JSON schema: item type, colours, features, location hint, worn or not, confidence. Values outside the allowed lists are dropped in code. If the model says the thing may not be an item, or is worn, the record stays marked uncertain. A crop picture of every item is saved either way and shown in the chat and the Footage tab.

The camera button in the chat searches with a photo (`POST /api/chat/photo`). The photo is decoded in memory, described, and thrown away; it is never written to disk. Without a key, only the photo's main colour is used and the answer says so. Every photo match is called a possible match.

Prompts live in `prompts/` as versioned files (see `prompts/CHANGELOG.md`). The readiness page lists each prompt's version and whether OpenAI accepted the key. That check lists models, which costs no tokens; set `SKIP_PROVIDER_CHECKS=1` to skip it.

CI (`.github/workflows/ci.yml`) runs the fixture validator, the forbidden-state test and the pytest suite on every push and pull request.


# Live cameras and replay

Live footage goes through the same path as an upload. On a computer at the venue that can reach the camera, run:

```
python tools/live_ingest.py rtsp://USER:PASS@CAMERA-IP/stream \
    --server https://YOUR-APP.up.railway.app --camera cam_classroom_3 --location "Classroom 3"
```

ffmpeg cuts the stream into 10-minute segments (no re-encoding) named by their UTC start time. Each finished segment is posted to `POST /api/ingest` with `kind=live_feed`, stored on the ingestion clock, and processed exactly like an upload. To demo the live path with a file, add `--replay`: the file is read at real speed and posted with `kind=replay`.

Limits: segments are processed independently, so an item still lying there when a new segment starts is part of that segment's background. It stays searchable from the segment where it was put down, but a pickup in a later segment is not seen. Carrying track state across segments is the next step.

# Optional object detector (YOLOE)

FoundIt can double-check each found item with an open-vocabulary object detector (YOLOE-11s, prompted with item names such as "jacket" and "backpack", plus "sofa", "pillow" and "blanket" so furniture gets its own label). It runs on CPU in about 0.2 s per item through onnxruntime.

- **On:** put `models/yoloe.onnx` and `models/yoloe.json` in place (`python tools/export_detector.py` makes them; it needs `ultralytics` once). The readiness page shows `object_detector: on`.
- **What it changes:** an item the detector does not confirm gets the uncertainty `detector_below_threshold` and the note "may be furniture or fabric that moved", and is left out of chat answers whenever a confirmed item matches (it still shows if it is the only match, and in the Footage tab). Nothing is deleted. The detector's class name is never used as the item type, because it names clothes badly (a jacket can come back as "backpack").
- **Tested on:** the real couch clip. The black jacket was confirmed (the detector called it "backpack"), and the couch patch revealed by the moving blanket was flagged (the detector only saw "sofa"). The computer-drawn classroom jacket is *not* recognised and gets flagged, because it is a drawing.
- **Off on the live website:** the model is not in Git or the Docker image (size and the AGPL-3.0 licence of Ultralytics weights).
