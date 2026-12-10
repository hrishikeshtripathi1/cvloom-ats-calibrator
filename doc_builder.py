import difflib                                   # Measures text similarity to locate bullets in place
from io import BytesIO                           # Holds the generated .docx file in RAM before download
from docx import Document                        # Creates Microsoft Word (.docx) documents
from docx.shared import Pt, Inches               # Controls font sizes and page margins
from docx.enum.text import WD_TAB_ALIGNMENT      # Aligns dates and locations cleanly to the right margin
from docx.oxml import OxmlElement                # Low-level XML helper to draw bottom borders on headers
from docx.oxml.ns import qn                      # XML namespace helper for Word borders
from parser import split_left_right              # Imports our left/right column splitter from parser.py
#1. Finds the PROFESSIONAL SUMMARY (or SUMMARY) section in the resume and replaces
def replace_summary_in_resume(resume_text: str, new_summary: str) -> str:
 
    # 1. Split the entire resume text into a list of individual lines
    lines = resume_text.splitlines()

    # 2. Define common headings people use for their summary section
    summary_headers = {
        "PROFESSIONAL SUMMARY",
        "SUMMARY",
        "PROFILE",
        "EXECUTIVE SUMMARY",
        "OBJECTIVE",
    }

    # 3. Search top-to-bottom to find the line number where the summary heading starts
    start_idx = None
    for i, line in enumerate(lines):
        if line.strip().upper() in summary_headers:
            start_idx = i  # Save the line index of the heading
            break

    # 4. If a summary heading was found, find where the NEXT section starts
    if start_idx is not None:
        end_idx = len(lines)  # Default to the end of the file if no section follows it
        for j in range(start_idx + 1, len(lines)):
            clean = lines[j].strip()
            # All-caps short lines (like "PROFESSIONAL EXPERIENCE") mark the next section
            if clean.isupper() and len(clean) < 45:
                end_idx = j  # Stop right before the next section heading
                break

        # 5. Swap everything between the summary heading and the next heading with new_summary
        lines[start_idx + 1 : end_idx] = [new_summary.strip()]
        return "\n".join(lines)

    # 6. Fallback: If the original resume had no summary section at all,
    #    insert a new PROFESSIONAL SUMMARY right below the name & contact header (line 2)
    insert_pos = min(2, len(lines))
    lines[insert_pos:insert_pos] = ["PROFESSIONAL SUMMARY", new_summary.strip()]
    return "\n".join(lines)

# 2. IN-PLACE FUZZY BULLET REPLACEMENT

def smart_replace_in_resume(resume_text: str, target_bullet: str, replacement_bullet: str) -> str:
    """
    Locates the original bullet inside the resume (even if minor spacing differs)
    and swaps it with the calibrated bullet right in its original position.
    """
    # Fast path: exact string match
    if target_bullet in resume_text:
        return resume_text.replace(target_bullet, replacement_bullet, 1)

    # Fuzzy path: compare sliding windows of 1 to 4 lines to find the closest match
    clean_target = " ".join(target_bullet.split())
    lines = resume_text.splitlines()
    best_ratio = 0.0
    best_span = None

    for i in range(len(lines)):
        for span_len in range(1, min(5, len(lines) - i + 1)):
            chunk = " ".join(lines[i : i + span_len])
            clean_chunk = " ".join(chunk.lstrip("•-* ").split())
            ratio = difflib.SequenceMatcher(
                None, clean_target.lower(), clean_chunk.lower()
            ).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_span = (i, i + span_len)

    # If similarity is >= 65%, replace those exact lines while preserving bullet symbol
    if best_span and best_ratio >= 0.65:
        start, end = best_span
        prefix = "• " if lines[start].lstrip().startswith(("•", "-", "*")) else ""
        lines[start:end] = [f"{prefix}{replacement_bullet}"]
        return "\n".join(lines)

    # Fallback: append at the bottom if no close match was found
    return f"{resume_text}\n• {replacement_bullet}"


# 3. WORD DOCUMENT SECTION BORDER HELPER

def add_bottom_border(paragraph):
    """Draws a crisp horizontal underline beneath uppercase resume section headings."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")   # Solid single line
    bottom.set(qn("w:sz"), "6")          # Line thickness
    bottom.set(qn("w:space"), "1")       # Padding between text and line
    bottom.set(qn("w:color"), "1E293B")  # Dark slate color
    pBdr.append(bottom)
    pPr.append(pBdr)


# 4. COMPACT EXECUTIVE .DOCX GENERATOR

def build_ats_docx(resume_text: str) -> bytes:
    """
    Converts the calibrated resume text into a formatted, 1-2 page ATS-friendly Word file.
    """
    doc = Document()

    # Set compact 0.45–0.5 inch margins so the resume stays concise (1–2 pages)
    for section in doc.sections:
        section.top_margin = Inches(0.45)
        section.bottom_margin = Inches(0.45)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)

    # Set clean, ATS-readable default font
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # Clean each line and strip any stray tab characters
    lines = [
        " ".join(l.replace("\t", " ").split())
        for l in resume_text.splitlines()
        if l.strip()
    ]
    prev_was_company_row = False

    for idx, line in enumerate(lines):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1.5)
        p.paragraph_format.line_spacing = 1.05
        # Add a right-aligned tab stop at 7.5 inches (full printable width)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(7.5), WD_TAB_ALIGNMENT.RIGHT)

        if idx == 0:
            # First line: Candidate Name (Large & Bold)
            run = p.add_run(line)
            run.bold = True
            run.font.size = Pt(15)
            prev_was_company_row = False

        elif line.isupper() and len(line) < 45:
            # Uppercase Section Headings (e.g., PROFESSIONAL EXPERIENCE, EDUCATION)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run(line)
            run.bold = True
            run.font.size = Pt(10.5)
            add_bottom_border(p)
            prev_was_company_row = False

        else:
            # Check if this line splits into left and right columns
            left_txt, right_txt = split_left_right(line)

            if right_txt and left_txt.endswith(":"):
                # Technical Skills row (e.g., "Languages: \t Python, SQL...")
                p.paragraph_format.tab_stops.clear_all()
                p.paragraph_format.tab_stops.add_tab_stop(Inches(1.8), WD_TAB_ALIGNMENT.LEFT)
                r1 = p.add_run(left_txt)
                r1.bold = True
                p.add_run(f"\t{right_txt}")
                prev_was_company_row = False

            elif right_txt and not prev_was_company_row:
                # Row 1: Bold Company/University on left + Regular Date on right
                p.paragraph_format.space_before = Pt(4)
                r1 = p.add_run(left_txt)
                r1.bold = True
                p.add_run(f"\t{right_txt}")
                prev_was_company_row = True

            elif right_txt and prev_was_company_row:
                # Row 2: Italic Role/Degree on left + Italic Location/CGPA on right
                r1 = p.add_run(left_txt)
                r1.italic = True
                r2 = p.add_run(f"\t{right_txt}")
                r2.italic = True
                prev_was_company_row = False

            else:
                # Standard paragraph or bullet point
                p.add_run(line)
                prev_was_company_row = False

    # Save the Word document into a memory buffer and return raw bytes
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
