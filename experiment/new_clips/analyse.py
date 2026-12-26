"""Recount the test on new clips from the saved replies and scores. No AI is called.

    python experiment/new_clips/analyse.py
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSIONS = ("as it is now", "doubted things left out")
ORDER = ("Right", "Wrong", "Gave up")


def read(name: str) -> list[dict]:
    with (HERE / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def final(row: dict) -> str:
    """The two scorers' score, or the first score where they differ."""
    return row["Scorer A"] if row["Scorer A"] == row["Scorer B"] else row["First score"]


def scores(column: str | None = None) -> dict[str, dict[int, str]]:
    out: dict[str, dict[int, str]] = {v: {} for v in VERSIONS}
    for row in read("scores.csv"):
        out[row["Version"]][int(row["No."])] = row[column] if column else final(row)
    return out


def main() -> None:
    questions = {int(r["No."]): r for r in read("questions.csv")}
    for column in (None, "Scorer A", "Scorer B", "First score"):
        print(column or "Final score")
        for version, found in scores(column).items():
            count = Counter(found.values())
            print(f"  {version:24}", ", ".join(f"{name} {count[name]}" for name in ORDER))
    now, without = (scores()[v] for v in VERSIONS)
    print("Right answers lost:", sum(now[n] == "Right" and without[n] != "Right" for n in now))
    print("Wrong answers, by clip (now, without doubted things)")
    for clip in range(1, 11):
        mine = [n for n in questions if int(questions[n]["Scene"]) == clip]
        print(f"  {clip:2}  {sum(now[n] == 'Wrong' for n in mine)}  {sum(without[n] == 'Wrong' for n in mine)}")


if __name__ == "__main__":
    main()
