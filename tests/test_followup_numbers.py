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
