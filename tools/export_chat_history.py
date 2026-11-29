"""Export the project's conversation history to Markdown.

The submission needs a record of how the project was developed. This
builds it from the issue comments themselves rather than from anyone's
summary, so it matches what was actually said.

Run: python tools/export_chat_history.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "submission" / "DEV_CHAT_HISTORY.md"
ISSUE_ID = "30bb493d-2efa-4bc3-a545-1319f20f010c"

# The agent writes very long replies. Cutting them to a readable excerpt
# keeps the document usable; the full text stays on the issue.
AGENT_EXCERPT_CHARS = 900
MEMBER_FULL_CHARS = 3000


def run_cli(*args: str) -> str:
    result = subprocess.run(
        ["okal", *args], capture_output=True, text=True, timeout=180
    )
    if result.returncode != 0:
        raise RuntimeError(f"okal {' '.join(args)} failed: {result.stderr[:300]}")
    return result.stdout


def flatten(items: list) -> list[dict]:
    out: list[dict] = []
    for comment in items:
        out.append(comment)
        out.extend(flatten(comment.get("replies") or []))
    return out


def collect() -> list[dict]:
    roots = json.loads(
        run_cli("issue", "comment", "list", ISSUE_ID, "--roots-only", "--output", "json")
    )
    everything: list[dict] = []
    for root in roots:
        thread = json.loads(
            run_cli(
                "issue", "comment", "list", ISSUE_ID,
                "--thread", root["id"], "--tail", "200", "--output", "json",
            )
        )
        everything.extend(flatten(thread if isinstance(thread, list) else [thread]))
    everything.sort(key=lambda c: c["created_at"])
    return everything


def excerpt(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Prefer ending on a paragraph or sentence boundary.
    for marker in ("\n\n", ". "):
        index = cut.rfind(marker)
        if index > limit * 0.55:
            cut = cut[: index + len(marker)]
            break
    kept = len(cut) / len(text)
    return f"{cut.rstrip()}\n\n*(…{len(text) - len(cut)} more characters, {kept:.0%} shown)*"


def who(comment: dict) -> str:
    return "Student" if comment["author_type"] == "member" else "AI assistant"


def render(comments: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# Development conversation — FoundIt\n")
    lines.append(
        "Recorded from the project issue, unedited except where an assistant "
        "reply is truncated to keep this document readable.\n"
    )
    student_count = sum(1 for c in comments if c["author_type"] == "member")
    assistant_count = len(comments) - student_count
    lines.append(
        f"**{len(comments)} messages** — {student_count} from the student, "
        f"{assistant_count} from the assistant — "
        f"{comments[0]['created_at'][:10]} to {comments[-1]['created_at'][:10]}.\n"
    )
    lines.append("---\n")

    day = None
    for index, comment in enumerate(comments, start=1):
        stamp = datetime.fromisoformat(comment["created_at"].replace("Z", "+00:00"))
        day_label = stamp.strftime("%d %B %Y")
        if day_label != day:
            lines.append(f"\n## {day_label}\n")
            day = day_label

        limit = MEMBER_FULL_CHARS if comment["author_type"] == "member" else AGENT_EXCERPT_CHARS
        body = excerpt(comment["content"], limit)
        lines.append(f"**{index}. {who(comment)}** — {stamp.strftime('%H:%M')} UTC\n")
        lines.append(body + "\n")
        if comment.get("attachments"):
            names = ", ".join(a["filename"] for a in comment["attachments"])
            lines.append(f"*Attachment: {names}*\n")
        lines.append("---\n")

    return "\n".join(lines)


def main() -> int:
    comments = collect()
    if not comments:
        print("No comments found; nothing to export.")
        return 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(comments), encoding="utf-8")
    size = OUTPUT.stat().st_size
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({len(comments)} messages, {size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
