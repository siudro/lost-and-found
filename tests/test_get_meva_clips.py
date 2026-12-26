"""The clip picker follows the rules in experiment/PLAN_4.md."""

from __future__ import annotations

from tools import get_meva_clips as meva


def moment(clip_time="10-00-00", camera="G328", start=3000, end=3120, date="2018-03-05"):
    later = f"{clip_time[:3]}{int(clip_time[3:5]) + 5:02d}-00"
    return {"clip": f"{date}.{clip_time}.{later}.school.{camera}", "date": date, "time": clip_time, "camera": camera,
            "start_frame": start, "end_frame": end}


def pick(moments):
    return meva.choose(moments, {m["clip"]: m["clip"] for m in moments})[0]


def test_reads_both_label_styles(tmp_path):
    folder = tmp_path / "annotation" / "kitware"
    folder.mkdir(parents=True)
    name = "2018-03-05.10-00-00.10-05-00.school.G328.activities.yml"
    (folder / name).write_text(
        "- { act: { act2: { person_abandons_package: 1.0 }, id2: 1, timespan: [{ tsr0: [3000, 3120] }], actors: [{ id1: 7 }, { id1: 9 }]} }\n"
        "- {'act': {'act2': {'person_abandons_package': 1.0}, 'id2': 2, 'timespan': [{'tsr0': [4000, 4120]}], 'actors': [{'id1': 3}]}}\n"
        "- { act: { act2: { person_sits_down: 1.0 }, id2: 3, timespan: [{ tsr0: [1, 2] }], actors: [] } }\n")
    noisy = tmp_path / "annotation" / "contrib"
    noisy.mkdir()
    (noisy / name).write_text("- { act: { act2: { person_abandons_package: 1.0 }, timespan: [{ tsr0: [5, 9] }], actors: [] } }\n")
    found = meva.moments(tmp_path)
    assert [(m["start_frame"], m["end_frame"], m["tracks"]) for m in found] == [(3000, 3120, [7, 9]), (4000, 4120, [3])]


def test_needs_video_before_and_after():
    assert not pick([moment(start=700, end=800)])       # 23 s before
    assert not pick([moment(start=7000, end=7201)])     # under 60 s after
    assert pick([moment(start=750, end=870)])


def test_one_per_period_and_three_per_camera():
    same_time = [moment(camera=f"G{n}") for n in (328, 329, 330)]
    assert len(pick(same_time)) == 1
    one_camera = [moment(clip_time=f"10-{m:02d}-00") for m in range(0, 50, 5)]
    assert len(pick(one_camera)) == 3


def test_same_choice_every_time_and_at_most_sixteen():
    many = [moment(clip_time=f"{h:02d}-{m:02d}-00", camera=f"G{300 + h}") for h in range(9, 20) for m in range(0, 50, 5)]
    assert pick(many) == pick(list(reversed(many)))
    assert len(pick(many)) == 16
