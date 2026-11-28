"""The optional object detector: confirms real items, flags fabric that moved."""

from __future__ import annotations

import numpy as np

from app.ai import object_check
from app.ai.object_check import Detection, apply_check, confirm, iou, non_max_suppression


class FakeChecker:
    """Stands in for the ONNX model, with the detections seen on the real
    couch clip: a "backpack" over the jacket, a "sofa" over the couch patch."""

    enabled = True
    items = {"jacket", "backpack", "bag"}

    def __init__(self, dets):
        self.dets = dets

    def detect(self, frame):
        return self.dets


FRAME = np.zeros((1706, 960, 3), np.uint8)
REAL = [Detection("pillow", 0.53, (7, 860, 192, 118)), Detection("backpack", 0.48, (0, 911, 177, 123)),
        Detection("sofa", 0.41, (2, 845, 458, 481))]


def test_jacket_is_confirmed_and_couch_patch_is_not():
    checker = FakeChecker(REAL)
    jacket = (0, 905, 186, 134)
    couch_patch = (0, 1085, 142, 144)
    found = confirm(checker, FRAME, jacket, (960, 1706))
    assert found is not None and found.name == "backpack"
    assert confirm(checker, FRAME, couch_patch, (960, 1706)) is None  # "sofa" never confirms


def test_flag_stays_inside_the_contract_and_name_is_not_used():
    obs = {"uncertainty": [], "caption_text": "An item (gray).", "attributes": {"item_type": None}}
    apply_check(obs, None)
    assert obs["uncertainty"] == ["detector_below_threshold"]
    assert "furniture or fabric" in obs["caption_text"]
    confirmed = {"uncertainty": [], "caption_text": "", "attributes": {"item_type": None}}
    apply_check(confirmed, Detection("backpack", 0.5, (0, 0, 1, 1)))
    assert confirmed["attributes"]["item_type"] is None  # a jacket must not become a backpack
    assert confirmed["uncertainty"] == []


def test_without_a_model_nothing_changes(tmp_path):
    checker = object_check.ObjectChecker(tmp_path / "missing.onnx")
    assert not checker.enabled
    assert object_check.check_views(checker, tmp_path / "x.mp4", []) == {}


def test_box_helpers():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    kept = non_max_suppression([Detection("bag", 0.9, (0, 0, 10, 10)), Detection("bag", 0.5, (1, 1, 10, 10))])
    assert len(kept) == 1 and kept[0].score == 0.9


def test_flagged_items_are_left_out_when_real_ones_exist():
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.core.chat import ChatService
    from app.core.query import parse

    observations = {
        "obs_a": {"attributes": {"primary_color": "gray"}, "uncertainty": ["detector_below_threshold"]},
        "obs_b": {"attributes": {"primary_color": "gray"}, "uncertainty": []},
    }

    class Store:
        def observation(self, oid):
            return observations[oid]

        def evidence_for(self, eid):
            return None

    when = datetime(2026, 11, 28, 11, 22, tzinfo=timezone.utc)
    rows = [SimpleNamespace(observation_id=o, source_id=f"src_{o}", state_at_event="likely_unattended",
                            onset_certainty="inferred", is_worn=False, event_time=when.replace(minute=m), event_offset_s=10.0,
                            evidence_id=None, event_id=f"evt_{o}") for o, m in (("obs_a", 20), ("obs_b", 22))]
    service = ChatService(Store())
    ranked = service._rank(rows, parse("gray item", now=when))
    # The couch patch is left out while there is a real item to show...
    assert [m.observation_id for m in ranked] == ["obs_b"]
    # ...and still found when it is all there is.
    alone = service._rank(rows[:1], parse("gray item", now=when))
    assert [m.observation_id for m in alone] == ["obs_a"]
