"""Rewrite the submission document so it never relies on the garment colour.

The user asked that the jacket not be described as gray. Some of the
changes are a simple word swap; others would leave a sentence nonsensical
if done mechanically, so they are rewritten in full.

Run: python tools/rewrite_submission_no_gray.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "docs" / "submission" / "LLM_FoundIt.md"

# Whole-line or whole-block replacements, applied first. Each keeps the
# sentence grammatical rather than deleting the word and leaving a hole.
BLOCK_REPLACEMENTS = [
    (
        '> *"Have you seen a gray jacket? I lost it yesterday."*',
        '> *"Have you seen a jacket? I lost it yesterday."*',
    ),
    (
        "> *Possible match at 09:19. The closest is a gray jacket draped over a chair by the window at 09:19 that was left unattended. Caveat: the camera was not recording for part of that period. No staff intake record exists for this item, so whether it reached the front desk cannot be verified from the footage.*",
        "> *Possible match at 09:19. The closest is a jacket draped over a chair by the window at 09:19 that was left unattended. Caveat: the camera was not recording for part of that period. No staff intake record exists for this item, so whether it reached the front desk cannot be verified from the footage.*",
    ),
    (
        'They find "a gray jacket on a chair"; none has a notion of unattended onset or staff handover.',
        'They find "a jacket on a chair"; none has a notion of unattended onset or staff handover.',
    ),
    (
        'Asked *"gray jacket, 20 November 2026"*, the parser did not recognise the format',
        'Asked *"jacket, 20 November 2026"*, the parser did not recognise the format',
    ),
    (
        'Top-1 is low because without an AI description the detector knows "a gray thing", not "a gray jacket". Three of five items are gray and tie. The system shows all of them with clips rather than guessing — which is the intended behaviour, not a defect.',
        "Top-1 is low because without an AI description the detector knows only a coarse colour and shape, not whether the item is a jacket or a bag. Several items look similar and tie. The system shows all of them with clips rather than guessing — which is the intended behaviour, not a defect.",
    ),
    (
        '- **The detector knows shape, not identity.** It reports "a gray thing", not "a gray jacket", unless a captioning key is set.',
        "- **The detector knows shape, not identity.** It reports a stationary region with a rough colour, not \"a jacket\", unless a captioning key is set.",
    ),
    (
        "film the staged benchmark (one consenting adult, gray hoodie on a chair, walked away from, 3–4 minutes; plus a similar attended jacket as a decoy, an item present at clip start, and a return-and-collect)",
        "film the staged benchmark (one consenting adult, a jacket on a chair, walked away from, 3–4 minutes; plus a similar jacket that stays attended as a decoy, an item present at clip start, and a return-and-collect)",
    ),
]

# Catch anything the block list missed, so the file cannot silently keep one.
LEFTOVER = re.compile(r"\bgr[ae]y\b", re.IGNORECASE)


def main() -> int:
    original = TARGET.read_text(encoding="utf-8")
    text = original

    for old, new in BLOCK_REPLACEMENTS:
        if old not in text:
            print(f"WARN  replacement target not found (file may have changed): {old[:60]}...")
            continue
        text = text.replace(old, new)

    leftovers = LEFTOVER.findall(text)
    if leftovers:
        print(f"FAIL  {len(leftovers)} occurrence(s) of grey still present:")
        for match in LEFTOVER.finditer(text):
            start = max(0, match.start() - 70)
            print(f"   ...{text[start:match.end() + 70]}...")
        return 1

    if text == original:
        print("No changes needed; document already avoids the colour.")
        return 0

    TARGET.write_text(text, encoding="utf-8")
    print(f"Rewrote {TARGET.relative_to(ROOT)}")
    print(f"  {len(BLOCK_REPLACEMENTS)} blocks checked, 0 grey remaining")
    return 0


if __name__ == "__main__":
    sys.exit(main())
