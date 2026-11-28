"""Optional second opinion from an object detector (YOLOE, open vocabulary).

The left-object detector finds "something new that stayed still". That also
fires on moving fabric: a blanket pulled aside shows couch that was hidden,
and the new patch looks like an item. This module asks an object detector,
prompted with item names ("jacket", "backpack", ...), whether there is
actually an item where the left-object detector found one.

It runs only when a model file is present (DETECTOR_MODEL, default
models/yoloe.onnx, with the class names in the same place as .json). The
model is exported once by tools/export_detector.py; it is not kept in Git.
Without it, nothing changes and every candidate is kept, as before.

The decision is deliberately cautious: a candidate is set aside only when
the detector found no item overlapping it. Detector boxes are compared with
the candidate's box in the same frame.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODEL = ROOT / "models" / "yoloe.onnx"
INPUT_SIZE = 640


@dataclass
class Detection:
    name: str
    score: float
    box: tuple[float, float, float, float]  # x, y, w, h in frame pixels


def model_path() -> Path:
    return Path(os.environ.get("DETECTOR_MODEL") or DEFAULT_MODEL)


def min_score() -> float:
    return float(os.environ.get("DETECTOR_MIN_SCORE", "0.15"))


class ObjectChecker:
    """Loads the ONNX model once; detect() returns item detections."""

    def __init__(self, path: Path | None = None):
        self.path = path or model_path()
        self.names: list[str] = []
        self.items: set[str] = set()
        self.session = None
        if not self.path.exists():
            return
        names_file = self.path.with_suffix(".json")
        try:
            import onnxruntime as ort  # optional dependency

            spec = json.loads(names_file.read_text())
            self.names = spec["names"]
            # Only these names count as an item; the others ("sofa",
            # "pillow", "blanket", "person") are there so furniture and
            # fabric get their own label instead of being forced into one.
            self.items = set(spec.get("items") or spec["names"])
            options = ort.SessionOptions()
            options.intra_op_num_threads = int(os.environ.get("DETECTOR_THREADS", "2"))
            self.session = ort.InferenceSession(str(self.path), options, providers=["CPUExecutionProvider"])
            self.input_name = self.session.get_inputs()[0].name
        except Exception:  # noqa: BLE001 - a broken optional model must not stop the app
            self.session = None

    @property
    def enabled(self) -> bool:
        return self.session is not None and bool(self.names)

    def detect(self, frame: np.ndarray) -> list[Detection]:
        if not self.enabled:
            return []
        h, w = frame.shape[:2]
        scale = INPUT_SIZE / max(h, w)
        nh, nw = int(round(h * scale)), int(round(w * scale))
        canvas = np.full((INPUT_SIZE, INPUT_SIZE, 3), 114, np.uint8)
        top, left = (INPUT_SIZE - nh) // 2, (INPUT_SIZE - nw) // 2
        canvas[top:top + nh, left:left + nw] = cv2.resize(frame, (nw, nh))
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        out = self.session.run(None, {self.input_name: blob})[0][0]  # (4 + classes [+ mask coeffs], N)
        nc = len(self.names)
        boxes, scores = out[:4].T, out[4:4 + nc].T
        best = scores.argmax(axis=1)
        conf = scores[np.arange(len(best)), best]
        keep = conf >= min_score()
        found = []
        for (cx, cy, bw, bh), cls, score in zip(boxes[keep], best[keep], conf[keep]):
            x = (cx - bw / 2 - left) / scale
            y = (cy - bh / 2 - top) / scale
            found.append(Detection(self.names[int(cls)], float(score), (x, y, bw / scale, bh / scale)))
        return non_max_suppression(found)


def non_max_suppression(dets: list[Detection], iou_limit: float = 0.5) -> list[Detection]:
    kept: list[Detection] = []
    for det in sorted(dets, key=lambda d: -d.score):
        if all(iou(det.box, k.box) < iou_limit for k in kept):
            kept.append(det)
    return kept


def iou(a, b) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0.0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0.0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def overlap_of(candidate, det_box) -> float:
    """Share of the candidate's box covered by the detection."""
    cx, cy, cw, ch = candidate
    dx, dy, dw, dh = det_box
    ix = max(0.0, min(cx + cw, dx + dw) - max(cx, dx))
    iy = max(0.0, min(cy + ch, dy + dh) - max(cy, dy))
    return (ix * iy) / (cw * ch) if cw * ch > 0 else 0.0


def confirm(checker: ObjectChecker, frame: np.ndarray, bbox, work_size) -> Detection | None:
    """The detection that confirms this candidate is an item, or None."""
    fh, fw = frame.shape[:2]
    sx, sy = fw / work_size[0], fh / work_size[1]
    x, y, w, h = bbox
    candidate = (x * sx, y * sy, w * sx, h * sy)
    best = None
    for det in checker.detect(frame):
        if det.name not in checker.items:
            continue
        if overlap_of(candidate, det.box) >= 0.3 or iou(candidate, det.box) >= 0.2:
            if best is None or det.score > best.score:
                best = det
    return best


def check_views(checker: ObjectChecker, media, views, log=None) -> dict:
    """{observation_id: Detection or None} for every view, when enabled."""
    from app.ai.captioner import grab_frame

    log = log or (lambda line: None)
    results = {}
    if not checker.enabled:
        return results
    for view in views:
        frame = None
        for offset in (view.offset_s, view.offset_s - 0.5, view.offset_s - 2.0):
            frame = grab_frame(media, offset)
            if frame is not None:
                break
        if frame is None:
            continue
        found = confirm(checker, frame, view.bbox, view.work_size)
        results[view.observation_id] = found
        log("object detector: item confirmed" if found else
            "object detector: no item there (may be furniture or fabric that moved)")
    return results


def apply_check(observation: dict, found: Detection | None) -> dict:
    """Record the detector's answer on the observation, inside the contract.
    The detector's class name is not used as the item type: its names are
    often wrong for clothes (a jacket can come back as "backpack")."""
    if found is None:
        uncertainty = list(observation.get("uncertainty") or [])
        if "detector_below_threshold" not in uncertainty:
            uncertainty.append("detector_below_threshold")
        observation["uncertainty"] = uncertainty
        note = " The object detector found no item here, so this may be furniture or fabric that moved."
    else:
        note = " The object detector also found an item here."
    observation["caption_text"] = (observation.get("caption_text") or "") + note
    return observation
