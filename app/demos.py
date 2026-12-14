"""Ready-made demos: one click, an instant answer, the same every time.

Each demo is a short video that ships with the app. The first time the
server starts, it processes each video once, with the same pipeline as an
upload, into its own small database next to the main one. User footage and
demo footage never mix, so a demo always gives the same answer.

In a demo, "today" means the day the demo video was recorded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .core.timeutil import parse_timestamp

ROOT = Path(__file__).resolve().parent.parent
DEMO_VIDEOS = ROOT / "demos"
BUILD_VERSION = "1"  # bump to rebuild every demo database on the next start


@dataclass(frozen=True)
class Demo:
    id: str
    file: str
    recorded_at: str          # UTC, when the recording started
    location: str
    simulated: bool
    title: dict
    story: dict
    outcome: dict
    questions: dict = field(default_factory=dict)

    @property
    def video(self) -> Path:
        return DEMO_VIDEOS / self.file

    def now(self, duration_s: float) -> datetime:
        """The moment a demo question is asked: a little after the clip ends."""
        return parse_timestamp(self.recorded_at) + timedelta(seconds=duration_s + 45 * 60)

    def public(self) -> dict:
        return {
            "id": self.id, "simulated": self.simulated, "title": self.title, "story": self.story,
            "outcome": self.outcome, "questions": self.questions, "poster": f"/demos/{self.id}/poster.jpg",
        }


DEMOS: list[Demo] = [
    Demo(
        id="couch",
        file="couch_jacket.mp4",
        recorded_at="2026-11-28T11:21:30Z",
        location="living room",
        simulated=False,
        title={"en": "A jacket left on a couch", "ar": "جاكيت منسي على الكنبة"},
        story={
            "en": "Real phone footage. Someone sits down, takes off a black jacket, and walks away without it.",
            "ar": "تصوير حقيقي بالجوال. شخص يجلس، يخلع جاكيتًا أسود، ثم يمشي ويتركه.",
        },
        outcome={"en": "Left behind", "ar": "تُرك خلفه"},
        questions={
            "en": ["Have you seen a black jacket? I lost it today.", "Was anything left behind today?"],
            "ar": ["هل رأيت جاكيتًا أسود؟ أضعته اليوم.", "هل تُرك أي شيء اليوم؟"],
        },
    ),
    Demo(
        id="classroom_forgotten",
        file="classroom_forgotten.mp4",
        recorded_at="2026-12-01T04:30:00Z",
        location="classroom",
        simulated=True,
        title={"en": "Forgotten in class", "ar": "منسي في الفصل"},
        story={
            "en": "Simulated classroom. A student hangs a gray jacket on a chair, the bell rings, and everyone leaves.",
            "ar": "فصل محاكى. طالب يعلّق جاكيتًا رماديًا على الكرسي، يرن الجرس، ويخرج الجميع.",
        },
        outcome={"en": "Left behind", "ar": "تُرك خلفه"},
        questions={
            "en": ["I forgot my gray jacket in class this morning.", "Was anything left behind today?"],
            "ar": ["نسيت جاكيتي الرمادي في الفصل هذا الصباح.", "هل تُرك أي شيء اليوم؟"],
        },
    ),
    Demo(
        id="classroom_picked_up",
        file="classroom_picked_up.mp4",
        recorded_at="2026-12-02T04:30:00Z",
        location="classroom",
        simulated=True,
        title={"en": "Left, then picked up", "ar": "تُرك ثم أُخذ"},
        story={
            "en": "Simulated classroom. The jacket is forgotten at the bell, then the owner comes back for it.",
            "ar": "فصل محاكى. يُنسى الجاكيت عند الجرس، ثم يعود صاحبه ويأخذه.",
        },
        outcome={"en": "Picked up", "ar": "أُخذ"},
        questions={
            "en": ["Was a gray jacket left in the classroom today?", "Did anyone pick up a jacket today?"],
            "ar": ["هل تُرك جاكيت رمادي في الفصل اليوم؟", "هل أخذ أحد جاكيتًا اليوم؟"],
        },
    ),
]

BY_ID = {d.id: d for d in DEMOS}


def demo_root(data_dir: Path, demo_id: str) -> Path:
    return data_dir / "demos" / demo_id


def is_built(root: Path) -> bool:
    stamp = root / "built.json"
    if not stamp.exists():
        return False
    try:
        return json.loads(stamp.read_text()).get("version") == BUILD_VERSION
    except (ValueError, OSError):
        return False


def mark_built(root: Path, duration_s: float, highlight: dict | None = None) -> None:
    (root / "built.json").write_text(json.dumps(
        {"version": BUILD_VERSION, "duration_s": duration_s, "highlight": highlight}))


def built_info(root: Path) -> dict:
    try:
        return json.loads((root / "built.json").read_text())
    except (ValueError, OSError):
        return {}


def built_duration(root: Path) -> float:
    try:
        return float(json.loads((root / "built.json").read_text())["duration_s"])
    except (ValueError, OSError, KeyError):
        return 0.0
