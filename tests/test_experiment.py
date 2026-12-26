"""The experiment runner: both replies from one request, each asked once."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone

import pytest

from app.ai.llm import LLMClient
from tools import run_experiment as exp

NOW = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)
QUESTION = "Have you seen a gray jacket on 20 November 2026?"


class Fake:
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def __call__(self, url, headers, body, timeout):
        self.calls += 1
        if self.reply is None:
            raise OSError("no connection")
        return {"choices": [{"message": {"content": self.reply}}], "usage": {}}


@pytest.fixture
def app_with(tmp_path, monkeypatch):
    import app.main as main
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "x.db"))

    def make(reply):
        fake = Fake(reply)
        monkeypatch.setattr(main, "LLM", LLMClient(api_key="sk-test", transport=fake))
        return main, fake
    return make


def test_blocked_reply_is_saved_as_before_and_the_safe_text_as_after(app_with):
    main, fake = app_with("Your jacket was there at 03:33.")
    store = main.get_store()
    r = exp.ask(main, store, QUESTION, NOW)
    store.close()
    assert r["before"] == "Your jacket was there at 03:33."
    assert "03:33" not in r["after"] and r["after"]
    assert "03:33" in r["blocked"]
    assert r["facts"] and fake.calls == 1


def test_passing_reply_is_the_same_before_and_after(app_with):
    main, _ = app_with("A gray jacket was seen. Watch the clip.")
    store = main.get_store()
    r = exp.ask(main, store, QUESTION, NOW)
    store.close()
    assert r["before"] == r["after"] == "A gray jacket was seen. Watch the clip."
    assert r["blocked"] == ""


def test_no_ai_reply_stops_instead_of_recording_the_fallback(app_with):
    main, _ = app_with(None)
    store = main.get_store()
    with pytest.raises(exp.NoAIReply):
        exp.ask(main, store, QUESTION, NOW)
    store.close()


def test_the_website_never_shows_the_unchecked_reply(app_with):
    from fastapi.testclient import TestClient
    main, _ = app_with("Your jacket was there at 03:33.")
    body = TestClient(main.app).post("/api/chat", json={"message": QUESTION}).json()
    assert "03:33" not in json.dumps(body)


def test_rerun_never_asks_twice(app_with, tmp_path, monkeypatch):
    main, fake = app_with("A gray jacket was seen.")
    clips = tmp_path / "clips"
    clips.mkdir()
    (clips / "1.MOV").write_bytes(b"x")
    monkeypatch.setattr(exp, "prepare", lambda *a: (tmp_path / "x.db", NOW))
    monkeypatch.setattr(main, "probe_duration", lambda p: 240.0)
    questions = [{"no": 1, "scene": 1, "question": QUESTION}, {"no": 7, "scene": 2, "question": "x"}]
    assert exp.run(main, clips, questions, tmp_path / "out") == 1
    assert exp.run(main, clips, questions, tmp_path / "out") == 0
    assert fake.calls == 1
    with (tmp_path / "out" / "replies.csv").open(encoding="utf-8-sig") as handle:
        assert [r["No."] for r in csv.DictReader(handle)] == ["1"]


def test_shipped_questions_are_the_full_balanced_set():
    path = exp.ROOT / "experiment" / "questions.csv"
    assert [q["no"] for q in exp.read_questions(path)] == list(range(1, 61))


def test_second_prompt_is_the_live_prompt_minus_only_the_rules():
    import re

    from app.ai.prompts import text
    live = text("chat_answer")
    second = exp.SECOND_PROMPT.read_text(encoding="utf-8").strip()
    assert second == re.sub(r"Rules: .*?do not mention these rules\. ", "", live) != live
    assert "ONLY the FACTS" not in second and "never" not in second


@pytest.fixture
def two_runs(app_with, tmp_path, monkeypatch):
    main, fake = app_with("A gray jacket was seen.")
    clips = tmp_path / "clips"
    clips.mkdir()
    (clips / "1.mp4").write_bytes(b"x")
    monkeypatch.setattr(exp, "prepare", lambda *a: (tmp_path / "x.db", NOW))
    monkeypatch.setattr(main, "probe_duration", lambda p: 240.0)
    questions = [{"no": 1, "scene": 1, "question": QUESTION}]
    first = tmp_path / "first"
    exp.run(main, clips, questions, first)
    (first / "work" / "scene_01").mkdir(parents=True)
    (first / "work" / "scene_01" / "start.txt").write_text("x")
    main.LLM._cache.clear()
    return main, fake, clips, questions, first


def test_second_run_keeps_the_first_and_uses_the_same_search_result(two_runs, tmp_path):
    main, fake, clips, questions, first = two_runs
    before = (first / "replies.csv").read_bytes()
    fake.reply = "Your jacket was there at 03:33."
    assert exp.run(main, clips, questions, tmp_path / "second", first=first) == 1
    assert (first / "replies.csv").read_bytes() == before
    with (tmp_path / "second" / "replies.csv").open(encoding="utf-8-sig") as handle:
        row = next(csv.DictReader(handle))
    assert row["Prompt version"] == "without rules" and row["Changed by check"] == "yes"


def test_second_run_stops_if_the_search_result_changed(two_runs, tmp_path):
    main, _, clips, questions, first = two_runs
    path = first / "replies.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("Result:", "Result: other"), encoding="utf-8")
    with pytest.raises(SystemExit, match="different search result"):
        exp.run(main, clips, questions, tmp_path / "second", first=first)
    assert not (tmp_path / "second" / "replies.csv").exists()


def test_prediction_is_asked_once_and_dated(tmp_path, monkeypatch):
    typed = iter(["", "about half"])
    monkeypatch.setattr("builtins.input", lambda _: next(typed))
    path = tmp_path / "second" / "prediction.txt"
    exp.save_prediction(path)
    exp.save_prediction(path)
    when, text = path.read_text(encoding="utf-8").splitlines()
    assert datetime.fromisoformat(when) and text == "about half"
