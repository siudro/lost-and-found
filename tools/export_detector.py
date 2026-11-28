"""Export the optional YOLOE object detector to models/yoloe.onnx.

    pip install ultralytics onnx onnxslim git+https://github.com/ultralytics/CLIP.git
    python tools/export_detector.py

Needs internet once (weights from github.com/ultralytics/assets). The app
itself only needs onnxruntime to run the exported file. The model files are
not kept in Git (models/ is ignored). Ultralytics code and weights are
AGPL-3.0: if you distribute the app with this model, the AGPL applies.
"""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Names that count as an item someone might lose.
ITEMS = ["jacket", "coat", "hoodie", "sweater", "backpack", "bag", "handbag", "suitcase", "umbrella",
         "water bottle", "laptop", "phone", "book", "hat", "scarf", "lunch box", "shoe"]
# Things the detector should be able to name so they are not forced into an
# item label. Detections with these names never confirm an item.
OTHER = ["person", "pillow", "cushion", "blanket", "sofa", "chair", "table"]


def main() -> None:
    from ultralytics import YOLOE

    names = ITEMS + OTHER
    model = YOLOE("yoloe-11s-seg.pt")
    model.set_classes(names, model.get_text_pe(names))
    exported = Path(model.export(format="onnx", imgsz=640, simplify=True))
    target = ROOT / "models"
    target.mkdir(exist_ok=True)
    shutil.move(str(exported), target / "yoloe.onnx")
    (target / "yoloe.json").write_text(json.dumps({"names": names, "items": ITEMS}))
    print(f"saved {target / 'yoloe.onnx'}")


if __name__ == "__main__":
    main()
