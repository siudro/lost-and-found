"""Small talk for the chat window.

A chat interface gets messages that are not searches at all: "hi",
"thanks", "what can you do?". Sending those to the footage search produced
answers like "No footage available for that period", which is true but
absurd. This module recognises the obvious cases and answers them directly.

It is deliberately narrow: it never says anything about what is in the
footage, and anything it does not recognise goes to the search as before.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_CLEAN = re.compile(r"[^a-z' ]+")

GREETINGS = {
    "hi", "hii", "hey", "hello", "hello there", "hi there", "hey there", "yo", "hiya",
    "good morning", "good afternoon", "good evening", "salam", "salaam",
    "assalamu alaikum", "as salamu alaykum", "marhaba", "ahlan",
}
THANKS = {
    "thanks", "thank you", "thank you so much", "thanks a lot", "thx", "ty",
    "cheers", "great thanks", "ok thanks", "okay thanks", "perfect thanks",
    "shukran", "jazakallah", "jazakallah khair",
}
BYES = {"bye", "goodbye", "see you", "see ya", "bye bye", "that's all", "thats all"}
HELP = {
    "help", "what can you do", "what do you do", "how does this work", "how do i use this",
    "who are you", "what are you", "how can you help", "how can you help me",
    "can you help me", "can you help", "hello can you help me", "hi can you help me",
    "what is this", "what is foundit", "i need help", "help me",
}


@dataclass
class Reply:
    kind: str
    text: str
    suggestions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "text": self.text, "suggestions": self.suggestions}


def _normalise(message: str) -> str:
    text = _CLEAN.sub(" ", message.lower().replace("’", "'"))
    return " ".join(text.split())


HANDOVER = re.compile(
    r"\b(handed in|hand(ed)? it in|turned in|turn(ed)? it in|front desk|lost and found desk|"
    r"reception|office|did (someone|anyone) (take|bring|return)|is it (at|with) (the )?(desk|staff))\b"
)
# Questions about FoundIt itself, not searches. Found after submission:
# "how can you tell when footage was recorded" went to the search and got
# "No footage available for that period".
ABOUT_TIME = re.compile(
    r"\b(how (can|do|does) (you|it|foundit) (tell|know|find out|work out|get)|how is|where does .* come from)\b"
    r".*\b(when|time|date|day)\b.*\b(recorded|filmed|footage|video|recording|clip)s?\b"
    r"|\b(when|what time) (was|is) (the |this |my )?(footage|video|recording|clip) (recorded|filmed|made|taken)\b"
)
ABOUT_PRIVACY = re.compile(
    r"\b(do|does|can|will) (you|it|foundit) (recogni[sz]e|identify|know|see|track|store|save|keep|record)"
    r" (faces?|people|who|names?|students?|my photo|photos?|audio|sound|voices?)\b"
    r"|\b(is it|is this|is foundit) (private|safe|secure)\b"
)
ABOUT_HOW = re.compile(
    r"^(how (does|do) (it|you|foundit|this) (work|search|find (things|items|stuff)|detect)|"
    r"how do you (know|find|see) (what|where|if)|what can't you do|what are your limits|"
    r"how accurate are you|how accurate is it)\b"
)
THANKS_START = re.compile(r"^(thanks|thank you|thank u|thx|ty|cheers|shukran)\b")


def small_talk(message: str, suggestions: list[str]) -> Reply | None:
    """Return a reply for greetings, thanks, help and goodbyes, else None."""
    text = _normalise(message)
    if not text or len(text) > 80:
        return None
    if HANDOVER.search(text):
        # Found in testing: "Was it handed in to the front desk?" went to the
        # language model, which answered in French and off topic. A handover
        # is a staff record, never something the footage can show.
        return Reply(
            "handover",
            "I can't confirm that. Whether something reached the front desk is a staff "
            "record, and the camera can't show it. What I can show is what the camera "
            "recorded: the clip of the possible match. Please ask at the front desk, and "
            "take the time from the clip with you.",
            suggestions,
        )
    if ABOUT_TIME.search(text):
        return Reply(
            "about",
            "I read the recording time from the video itself. Phone videos store the date "
            "and time they were filmed, and I use that. If a video doesn't have it, I use "
            "the file's date, and if that's missing too, the time it was uploaded. Live "
            "camera footage is stamped with the time it arrives. All times are shown in "
            "Riyadh time.",
            suggestions,
        )
    if ABOUT_PRIVACY.search(text):
        return Reply(
            "about",
            "No. I don't recognise faces or identify anyone, I never use audio, and photos "
            "you upload are only used for the search and are not kept. I only look for "
            "items that were put down and left, and I show you what the camera recorded "
            "so you can check it yourself.",
            suggestions,
        )
    if ABOUT_HOW.search(text):
        return Reply(
            "about",
            "Before you ask, I watch the footage for anything that is put down and then "
            "left alone, check it is really an item, and save a short description of it. "
            "When you describe what you lost, I search those descriptions and show the best "
            "match with the clip from that moment. I only answer from what was recorded, "
            "so always watch the clip to be sure.",
            suggestions,
        )
    if len(text) > 60:
        return None
    if text in GREETINGS:
        return Reply(
            "greeting",
            "Hi! I'm FoundIt, the lost-and-found assistant. Tell me what you lost and "
            "roughly when, for example \"a gray bag this morning\", and I'll search the "
            "camera footage and show you the moment I find.",
            suggestions,
        )
    if text in HELP:
        return Reply(
            "help",
            "I search recorded camera footage for items that were put down and left. "
            "Describe the item (colour helps most) and when you lost it. I'll show "
            "possible matches with the video cued to the moment, how long nobody was "
            "near the item, and what I could not check. I can tell colour and position "
            "but not what kind of item something is, so always watch the clip.",
            suggestions,
        )
    if text in THANKS or (THANKS_START.match(text) and len(text.split()) <= 8):
        return Reply(
            "thanks",
            "You're welcome. If you find it, collect it from the front desk, since "
            "I can't confirm whether anyone has handed it in.",
            [],
        )
    if text in BYES or text.startswith(("bye", "goodbye", "see you")):
        return Reply("bye", "Good luck. I hope you find it.", [])
    return None
