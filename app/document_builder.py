"""
Turns the plan + generated section text into a polished .docx file using
python-docx. Kept separate from executor.py so the "content generation"
concern and "document formatting" concern don't get tangled together --
if we swapped in PDF or Markdown output later, only this module changes.
"""
import os
import uuid
from datetime import date
from typing import Dict, Tuple

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from .config import settings
from .schemas import Plan


def _set_footer(document: Document) -> None:
    section = document.sections[0]
    footer = section.footer
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.text = ""
    run = p.add_run(f"Generated autonomously by Doc Agent  |  {date.today().isoformat()}")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _add_line(document: Document, line: str) -> None:
    line = line.strip()
    if not line:
        return
    if line.startswith(("-", "*", "\u2022")):
        p = document.add_paragraph(line.lstrip("-*\u2022 ").strip(), style="List Bullet")
    else:
        p = document.add_paragraph(line)
    p.paragraph_format.space_after = Pt(6)


def build_document(plan: Plan, sections: Dict[int, str]) -> Tuple[str, str]:
    """Returns (filepath, filename)."""
    document = Document()

    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    # --- Title page -----------------------------------------------------
    title_p = document.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_before = Pt(120)
    run = title_p.add_run(plan.title)
    run.font.size = Pt(28)
    run.bold = True

    subtitle_p = document.add_paragraph()
    subtitle_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_run = subtitle_p.add_run(plan.document_type.replace("_", " ").title())
    sub_run.font.size = Pt(14)
    sub_run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)

    date_p = document.add_paragraph()
    date_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    date_run = date_p.add_run(date.today().strftime("%B %d, %Y"))
    date_run.font.size = Pt(11)
    date_run.font.color.rgb = RGBColor(0x80, 0x80, 0x80)

    document.add_page_break()

    # --- Assumptions (only shown if the agent had to make any) ----------
    if plan.assumptions:
        document.add_heading("Assumptions & Clarifications", level=1)
        document.add_paragraph(
            "This document was produced autonomously. Where the original request was "
            "ambiguous or missing information, the agent made the following assumptions "
            "on the reader's behalf:"
        )
        for a in plan.assumptions:
            _add_line(document, f"- {a}")
        document.add_paragraph()

    # --- Body sections, one per planned task -----------------------------
    for task in plan.tasks:
        document.add_heading(task.section_heading, level=1)
        content = sections.get(task.id, "")
        for line in content.split("\n"):
            _add_line(document, line)

    _set_footer(document)

    os.makedirs(settings.OUTPUT_DIR, exist_ok=True)
    filename = f"{plan.document_type}_{uuid.uuid4().hex[:8]}.docx"
    filepath = os.path.join(settings.OUTPUT_DIR, filename)
    document.save(filepath)
    return filepath, filename
