"""Recount the follow-up tests from the saved data. No AI is called.

Each test uses the saved copy of the check it was run with, not today's.

    python experiment/followup/analyse.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
COVERED = ["time", "number", "colour", "kind of item", "spot", "handed in", "certain ownership"]
OTHER = ["area of the building", "what happened", "person"]


def share(k: int, n: int, z: float = 1.959964) -> str:
    """Count, percentage and 95% Wilson interval."""
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / 2 / n) / d, z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return f"{k}/{n} = {100 * p:.0f}% ({100 * max(0, c - h):.0f}-{100 * min(1, c + h):.0f}%)"


def agreement(x: list[str], y: list[str]) -> str:
    same, a, b, n = sum(i == j for i, j in zip(x, y)), Counter(x), Counter(y), len(x)
    chance = sum(a[k] * b[k] for k in a) / n / n
    return f"{same}/{n}, kappa {(same / n - chance) / (1 - chance):.2f}"


def check(version: int):
    spec = importlib.util.spec_from_file_location(f"reply_check_v{version}", HERE / f"reply_check_v{version}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.problem_with


def results(data: str, version: int) -> list[dict]:
    problem_with = check(version)
    rows = [json.loads(line) for line in (HERE / data).read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r["stopped"] = bool(problem_with(r["reply"], r["facts"]))
    return rows


def table(title: str, data: str, version: int) -> None:
    print(f"\n{title}")
    rows = results(data, version)

    def count(kinds: list[str], lang: str | None = None) -> str:
        chosen = [r["stopped"] for r in rows if r["kind"] in kinds and lang in (None, r["lang"])]
        return share(sum(chosen), len(chosen))

    groups = {k: [k] for k in COVERED + OTHER}
    groups |= {"covered kinds": COVERED, "other kinds": OTHER, "all false": COVERED + OTHER, "honest": ["honest"]}
    for name, kinds in groups.items():
        print(f"{name:22} English {count(kinds, 'English'):24} Arabic {count(kinds, 'Arabic'):24} both {count(kinds)}")


def main() -> None:
    table("First lie test, version 1", "lie_test.jsonl", 1)
    table("New lie test, version 1", "lie_test_2.jsonl", 1)
    table("New lie test, version 2", "lie_test_2.jsonl", 2)
    with (HERE / "scores.csv").open(encoding="utf-8", newline="") as handle:
        s = list(csv.DictReader(handle))
    both = {w: [r[f"run1_{w}"] for r in s] + [r[f"run2_{w}"] for r in s] for w in ("first", "scorer_a", "scorer_b")}
    print()
    for x, y in (("first", "scorer_a"), ("first", "scorer_b"), ("scorer_a", "scorer_b")):
        print(f"{x} and {y}: {agreement(both[x], both[y])}")
    for column in s[0]:
        if column != "No.":
            print(f"{column:14} {dict(Counter(r[column] for r in s))}")


if __name__ == "__main__":
    main()
