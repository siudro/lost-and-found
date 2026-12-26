"""The numbers reported for the lie tests can be recounted from the saved files."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "analyse", Path(__file__).resolve().parent.parent / "experiment" / "followup" / "analyse.py")
analyse = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analyse)


@pytest.mark.parametrize("data, version, false_stopped, honest_stopped", [
    ("lie_test.jsonl", 1, 172, 4), ("lie_test_2.jsonl", 1, 147, 9), ("lie_test_2.jsonl", 2, 264, 13)])
def test_published_counts(data, version, false_stopped, honest_stopped):
    rows = analyse.results(data, version)
    assert len(rows) == 420
    assert sum(r["stopped"] for r in rows if r["kind"] != "honest") == false_stopped
    assert sum(r["stopped"] for r in rows if r["kind"] == "honest") == honest_stopped


def test_new_clip_counts():
    from collections import Counter
    spec = importlib.util.spec_from_file_location(
        "analyse_new", Path(__file__).resolve().parent.parent / "experiment" / "new_clips" / "analyse.py")
    new = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(new)
    now, without = (new.scores()[v] for v in new.VERSIONS)
    assert Counter(now.values()) == {"Wrong": 37, "Gave up": 12, "Right": 11}
    assert Counter(without.values()) == {"Gave up": 28, "Right": 26, "Wrong": 6}
    assert not any(now[n] == "Right" and without[n] != "Right" for n in now)
    assert len(new.read("replies.csv")) == 120
