"""Recount the follow-up tests from the saved data. No AI is called.

    python experiment/followup/analyse.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from app.ai.reply_check import problem_with  # noqa: E402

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


def main() -> None:
    rows = [json.loads(line) for line in (HERE / "lie_test.jsonl").read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r["stopped"] = bool(problem_with(r["reply"], r["facts"]))

    def count(kinds: list[str], lang: str | None = None) -> str:
        chosen = [r["stopped"] for r in rows if r["kind"] in kinds and lang in (None, r["lang"])]
        return share(sum(chosen), len(chosen))

    groups = {k: [k] for k in COVERED + OTHER}
    groups |= {"covered kinds": COVERED, "other kinds": OTHER, "all false": COVERED + OTHER, "honest": ["honest"]}
    for name, kinds in groups.items():
        print(f"{name:22} English {count(kinds, 'English'):24} Arabic {count(kinds, 'Arabic'):24} both {count(kinds)}")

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
