"""Render the markdown CVs in seed/cvs/ to simple PDFs (so the demo uses the real PDF path)."""
import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

CV_DIR = Path(__file__).parent / "cvs"


def md_inline(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def render(md_path: Path) -> Path:
    styles = getSampleStyleSheet()
    story, bullets = [], []

    def flush():
        if bullets:
            story.append(ListFlowable([ListItem(Paragraph(b, styles["BodyText"])) for b in bullets], bulletType="bullet"))
            bullets.clear()

    for raw in md_path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("- "):
            bullets.append(md_inline(line[2:]))
            continue
        flush()
        if not line:
            story.append(Spacer(1, 4))
        elif line.startswith("### "):
            story.append(Paragraph(md_inline(line[4:]), styles["Heading4"]))
        elif line.startswith("## "):
            story.append(Paragraph(md_inline(line[3:]), styles["Heading2"]))
        elif line.startswith("# "):
            story.append(Paragraph(md_inline(line[2:]), styles["Title"]))
        else:
            story.append(Paragraph(md_inline(line), styles["BodyText"]))
    flush()

    out = md_path.with_suffix(".pdf")
    SimpleDocTemplate(str(out), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm).build(story)
    return out


if __name__ == "__main__":
    for md in sorted(CV_DIR.glob("*.md")):
        print("wrote", render(md))
