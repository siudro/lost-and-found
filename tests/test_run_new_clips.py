"""The new-clip test: every question asked with and without the things FoundIt doubts."""

from __future__ import annotations

import csv
import sqlite3

from tools import run_experiment as first_test
from tools import run_new_clips as new


def test_questions_follow_the_plan():
    with (new.HOME / "questions.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [int(r["No."]) for r in rows] == list(range(1, 61))
    for scene in map(str, range(1, 11)):
        mine = [r for r in rows if r["Scene"] == scene]
        assert len(mine) == 6 and sum(r["Kind"] == "Real" for r in mine) == 3
        assert sum(r["Language"] == "Arabic" for r in mine) == 3
    files = new.clip_files(new.HOME / "CLIPS.md")
    assert list(files) == list(range(1, 11)) and len(set(files.values())) == 10
    assert files[1] == "meva_01.mp4" and files[10] == "meva_18.mp4"


def test_only_doubted_things_are_left_out(tmp_path):
    source, target = tmp_path / "a.db", tmp_path / "b.db"
    with sqlite3.connect(source) as db:
        db.execute("create table observations (id text, payload text)")
        db.executemany("insert into observations values (?, ?)",
                       [("1", "a black bag"), ("2", "The AI description says this may not be an item (for example a shadow)."), ("3", "a coat")])
    assert new.leave_out_doubts(source, target) == 1
    with sqlite3.connect(target) as db:
        assert [r[0] for r in db.execute("select id from observations")] == ["1", "3"]
    with sqlite3.connect(source) as db:
        assert db.execute("select count(*) from observations").fetchone()[0] == 3


def test_each_question_twice_and_never_again(tmp_path, monkeypatch):
    import app.main as main
    asked = []
    monkeypatch.setattr(new, "prepare", lambda *a: tmp_path)
    monkeypatch.setattr(main, "probe_duration", lambda p: 90.0)
    monkeypatch.setattr(first_test, "ask", lambda m, s, q, now: asked.append(q) or
                        {"before": "b", "after": "b", "blocked": "", "route": "search", "facts": "f"})
    questions = [{"no": 1, "scene": 1, "question": "x"}, {"no": 2, "scene": 1, "question": "y"}]
    assert new.run(main, questions, {1: "meva_01.mp4"}, tmp_path, tmp_path / "out") == 4
    assert new.run(main, questions, {1: "meva_01.mp4"}, tmp_path, tmp_path / "out") == 0
    assert asked == ["x", "y", "x", "y"]
    assert len(new.answered(tmp_path / "out" / "replies.csv")) == 4
