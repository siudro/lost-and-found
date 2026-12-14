"""The ready-made demos: one click, the same answer every time."""

from __future__ import annotations

import importlib
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import demos
from app.core.chat import latest_per_item


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "http.db"))
    monkeypatch.setenv("FOUNDIT_BUILD_DEMOS", "0")
    import app.main as main_module

    importlib.reload(main_module)
    return TestClient(main_module.app)


def test_three_demos_ship_with_their_videos():
    assert len(demos.DEMOS) == 3
    for demo in demos.DEMOS:
        assert demo.video.exists(), demo.file
        assert demo.title["en"] and demo.title["ar"]
        assert demo.questions["en"] and demo.questions["ar"]


def test_simulated_demos_are_labelled():
    labels = {d.id: d.simulated for d in demos.DEMOS}
    assert labels["couch"] is False
    assert labels["classroom_forgotten"] is True and labels["classroom_picked_up"] is True


def test_demo_list_endpoint(client):
    body = client.get("/api/demos").json()
    assert [d["id"] for d in body["demos"]] == [d.id for d in demos.DEMOS]
    assert all(d["status"] in ("ready", "waiting", "building", "failed") for d in body["demos"])


def test_unknown_demo_is_404(client):
    assert client.post("/api/demos/nope/chat", json={"message": "hi"}).status_code == 404


def test_demo_not_built_yet_says_so(client):
    response = client.post("/api/demos/couch/chat", json={"message": "Have you seen a black jacket today?"})
    assert response.status_code == 503
    assert "prepared" in response.json()["detail"]


def test_demo_now_is_after_the_clip_on_the_same_day():
    demo = demos.BY_ID["couch"]
    now = demo.now(271)
    start = datetime(2026, 11, 28, 11, 21, 30, tzinfo=timezone.utc)
    assert now > start and now.date() == start.date()


def _entry(obs, when, state):
    row = SimpleNamespace(observation_id=obs, event_time=when, state_at_event=state, source_id="src_a")
    return (0.5, row, "", "", True, {}, None, None, None, None, None, False)


def test_an_item_picked_up_later_is_shown_as_picked_up():
    t1 = datetime(2026, 12, 2, 4, 35, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 2, 4, 37, tzinfo=timezone.utc)
    kept = latest_per_item([_entry("obs_1", t1, "likely_unattended"), _entry("obs_1", t2, "moved"),
                            _entry("obs_2", t1, "likely_unattended")])
    assert [(e[1].observation_id, e[1].state_at_event) for e in kept] == [("obs_1", "moved"), ("obs_2", "likely_unattended")]


def test_simulator_picked_up_story():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "tools" / "make_classroom_clip.py"
    spec = importlib.util.spec_from_file_location("make_classroom_clip_test", path)
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _, _, owner, bell, end = module.build_story(10, "picked_up")
    assert owner.jacket_on_at and bell < owner.jacket_on_at < end
    assert owner.jacket_on_chair(bell + 30) and not owner.jacket_on_chair(owner.jacket_on_at + 1)
    _, _, owner2, _, _ = module.build_story(10, "forgotten")
    assert owner2.jacket_on_at is None and owner2.jacket_on_chair(end - 1)


def test_simulated_demos_skip_ai_descriptions():
    # The AI describer can call a drawn jacket "not an item", which hid the
    # picked-up demo's jacket when a key was set. Simulated clips keep the
    # plain description; real clips still get the AI one.
    import inspect
    from app import main
    src = inspect.getsource(main.build_demo)
    assert "describe=not demo.simulated" in src
    assert "describe: bool = True" in inspect.getsource(main.ingest_file)


def test_picked_up_headline_says_so():
    from app.core import answer
    src = inspect_source = __import__("inspect").getsource(answer)
    assert "Picked up or moved at" in src


def test_arabic_suggestions_parse_to_the_same_search():
    from app.core.query import arabic_to_english
    from app.main import suggested_questions_ar
    qs = suggested_questions_ar("9 December 2026")
    assert arabic_to_english(qs[0]) == "left behind anything on 9 December 2026"
    assert arabic_to_english(qs[1]) == "left behind bag black on 9 December 2026"
    assert arabic_to_english(qs[3]) == "what happened on 9 December 2026"


def test_arabic_demo_chips_are_searches_not_small_talk():
    # Found before the presentation: "هل تُرك أي شيء اليوم؟" shrank to
    # "today" and was answered with a help message instead of a search.
    from app.core.query import arabic_to_english
    assert arabic_to_english("هل تُرك أي شيء اليوم؟") == "left behind anything today"
    assert arabic_to_english("هل أخذ أحد جاكيتًا اليوم؟") == "picked up jacket today"
