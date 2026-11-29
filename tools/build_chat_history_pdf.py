"""Render the exported conversation history to PDF.

Kept separate from the submission PDF so the two documents can be
regenerated independently.

Run: python tools/build_chat_history_pdf.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import markdown
from weasyprint import HTML

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "submission" / "DEV_CHAT_HISTORY.md"
OUTPUT = ROOT / "docs" / "submission" / "DEV_CHAT_HISTORY.pdf"

CSS = """
@page {
  size: A4;
  margin: 18mm 16mm 20mm 16mm;
  @bottom-center {
    content: counter(page) " / " counter(pages);
    font-family: Georgia, serif; font-size: 9pt; color: #666;
  }
}
body {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 10pt; line-height: 1.5; color: #1a1a1a;
}
h1 { font-size: 20pt; margin: 0 0 4px; }
h2 {
  font-size: 13pt; margin: 20px 0 10px; padding-bottom: 3px;
  border-bottom: 1.5px solid #ccc; page-break-after: avoid;
}
/* Headings written *inside* a reply are subsections, not turns. */
h2 ~ h2 { font-size: 11pt; border-bottom: 0; margin: 14px 0 6px; }
h3 { font-size: 10.5pt; margin: 12px 0 5px; page-break-after: avoid; }
p { margin: 0 0 8px; }
strong { font-weight: 700; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 8.5pt; }
th, td { border: 1px solid #ccc; padding: 4px 6px; vertical-align: top; }
th { background: #f2f4f7; }
code {
  font-family: "DejaVu Sans Mono", monospace; font-size: 8.5pt;
  background: #f2f2f2; padding: 1px 3px; border-radius: 2px;
}
pre {
  background: #f6f8fa; padding: 8px; border-radius: 4px;
  white-space: pre-wrap; font-size: 8.5pt;
}
em { color: #555; }
hr { border: 0; border-top: 1px solid #e2e2e2; margin: 14px 0; }
/* Make each speaker turn start cleanly rather than split mid-message. */
p strong:first-child { color: #1f4e79; }
"""


def main() -> int:
    if not SOURCE.exists():
        print(f"missing {SOURCE}; run tools/export_chat_history.py first")
        return 1
    body = markdown.markdown(
        SOURCE.read_text(encoding="utf-8"),
        extensions=["tables", "fenced_code", "sane_lists"],
    )
    html = f"""<!doctype html><html><head><meta charset="utf-8">
    <title>Development conversation — FoundIt</title>
    <style>{CSS}</style></head><body>{body}</body></html>"""
    HTML(string=html, base_url=str(ROOT)).write_pdf(str(OUTPUT))
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
