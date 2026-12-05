"""Render the policy texts as simple PDFs for the policy_docs volume."""
from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def render_pdf(title: str, text: str, out_dir: Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slug(title)}.pdf"
    styles = getSampleStyleSheet()
    story = [Paragraph(f"Lakeside Outfitters: {title} Policy", styles["Title"]), Spacer(1, 12)]
    for line in (l.strip() for l in text.splitlines() if l.strip()):
        story += [Paragraph(line.replace("&", "&amp;"), styles["BodyText"]), Spacer(1, 6)]
    SimpleDocTemplate(str(path), pagesize=A4, title=title).build(story)
    return path
