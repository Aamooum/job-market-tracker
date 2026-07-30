"""
Builds a PDF report matching the structure and tables of the 
Google Sheets Analysis tab directly from `summary_rows`, excluding 
the raw Unified Data Extraction table and re-ordering tables for clarity.
"""

import re
from datetime import datetime
import pandas as pd

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
)

# Dark Navy Palette to match Google Sheets styling
SECTION_BG = colors.HexColor("#142E45")   # Dark Navy Section Bar
HEADER_BG = colors.HexColor("#385273")    # Table Header Slate Blue
ROW_ALT_BG = colors.HexColor("#F4F7FA")   # Soft Light Row Fill
BORDER_COLOR = colors.HexColor("#1A1A1A") # Solid Dark Borders


def _get_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        "ReportTitle", parent=styles["Title"], textColor=SECTION_BG, fontSize=18, leading=22, alignment=0
    ))
    styles.add(ParagraphStyle(
        "SectionBar", parent=styles["Normal"], textColor=colors.white, fontSize=10, fontName="Helvetica-Bold", alignment=1
    ))
    styles.add(ParagraphStyle(
        "TableHeader", parent=styles["Normal"], textColor=colors.white, fontSize=8, fontName="Helvetica-Bold", alignment=1
    ))
    styles.add(ParagraphStyle(
        "TableCell", parent=styles["Normal"], textColor=colors.black, fontSize=8, fontName="Helvetica", alignment=1
    ))
    return styles

def _parse_summary_rows(summary_rows: list[list[str]]) -> list[dict]:
    """
    Parses flat summary_rows into distinct sections and tables:
    - Skips the raw Unified Data Extraction table.
    - Moves SOFT SKILLS and FIELD SENIORITY & EDUCATION MATRIX before TECH STACK.
    - Renumbers sections sequentially starting from 1.
    """
    sections = []
    current_section = None

    for row in summary_rows:
        if not row or not any(str(c).strip() for c in row):
            continue

        first_col = str(row[0]).strip()

        # Detect Section Title
        if first_col.startswith("---"):
            title_clean = first_col.replace("---", "").strip()

            # Skip the verbose Unified Data Extraction Table
            if "UNIFIED DATA EXTRACTION" in title_clean.upper():
                current_section = None
                continue

            if current_section:
                sections.append(current_section)

            current_section = {
                "raw_title": title_clean,
                "headers": [],
                "data": []
            }
        elif current_section:
            # First non-title row is table headers
            if not current_section["headers"]:
                non_empty_indices = [i for i, val in enumerate(row) if str(val).strip() != ""]
                max_idx = max(non_empty_indices) + 1 if non_empty_indices else len(row)
                current_section["headers"] = [str(c).strip() for c in row[:max_idx]]
            else:
                num_cols = len(current_section["headers"])
                clean_row = [str(c).strip() for c in row[:num_cols]]
                while len(clean_row) < num_cols:
                    clean_row.append("")
                current_section["data"].append(clean_row)

    if current_section:
        sections.append(current_section)

    # --- Reorder Sections ---
    # Target order relative to Tech Stack: [Soft Skills] -> [Field Matrix] -> [Tech Stack]
    def _find_index(keyword):
        for idx, sec in enumerate(sections):
            if keyword.upper() in sec["raw_title"].upper():
                return idx
        return None

    soft_idx = _find_index("SOFT SKILLS")
    matrix_idx = _find_index("FIELD SENIORITY")
    tech_idx = _find_index("TECHNOLOGY STACK")

    # Extract sections to re-insert in exact desired sequence
    soft_sec = sections.pop(soft_idx) if soft_idx is not None else None
    matrix_sec = sections.pop(matrix_idx) if matrix_idx is not None else None

    # Re-evaluate tech index after pops
    tech_idx = _find_index("TECHNOLOGY STACK")

    if tech_idx is not None:
        # Insert Field Matrix and Soft Skills right before Tech Stack
        if matrix_sec:
            sections.insert(tech_idx, matrix_sec)
        if soft_sec:
            sections.insert(tech_idx, soft_sec)
    else:
        # Fallback if Tech Stack isn't present
        if soft_sec:
            sections.append(soft_sec)
        if matrix_sec:
            sections.append(matrix_sec)

    # --- Renumber sections starting from 1 ---
    for idx, sec in enumerate(sections, start=1):
        clean_name = re.sub(r"^\d+\.\s*", "", sec["raw_title"])
        sec["title"] = f"{idx}. {clean_name}"

    return sections
def build_pdf_report(country_label: str, summary_rows: list[list[str]], output_path: str):
    """
    Constructs a PDF report directly from summary_rows, starting numbering at 1 
    and placing Soft Skills before Tech Stack.
    """
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        leftMargin=1.2 * cm,
        rightMargin=1.2 * cm,
    )

    styles = _get_styles()
    story = []

    # Page Title Block
    today_str = datetime.utcnow().strftime('%Y-%m-%d')
    story.append(Paragraph(f"IT Job Market Analysis Report — {country_label}", styles["ReportTitle"]))
    story.append(Paragraph(f"Generated: {today_str} UTC", styles["Normal"]))
    story.append(Spacer(1, 12))

    parsed_sections = _parse_summary_rows(summary_rows)
    usable_width = A4[0] - (2.4 * cm)  # Printable width

    for section in parsed_sections:
        section_elements = []

        # 1. Section Banner Header
        title_para = Paragraph(section["title"], styles["SectionBar"])
        title_table = Table([[title_para]], colWidths=[usable_width])
        title_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), SECTION_BG),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
        ]))
        section_elements.append(title_table)

        # 2. Section Data Table
        if section["headers"]:
            num_cols = len(section["headers"])
            col_w = usable_width / num_cols

            table_matrix = []

            # Headers
            hdr_row = [Paragraph(f"<b>{h}</b>", styles["TableHeader"]) for h in section["headers"]]
            table_matrix.append(hdr_row)

            # Data Rows
            for r in section["data"]:
                data_row = [Paragraph(val, styles["TableCell"]) for val in r]
                table_matrix.append(data_row)

            data_table = Table(table_matrix, colWidths=[col_w] * num_cols)
            data_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ROW_ALT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ]))
            section_elements.append(data_table)

        section_elements.append(Spacer(1, 14))

        # Keeps each table section together on the same page when possible
        story.append(KeepTogether(section_elements))

    doc.build(story)