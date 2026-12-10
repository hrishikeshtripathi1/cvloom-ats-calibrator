import difflib                                   # Compares text similarity to locate bullets in place
import re                                        # Finds URLs and email addresses inside text lines
from io import BytesIO                           # Stores the generated Word file in RAM for downloading
from docx import Document                        # Creates Microsoft Word (.docx) files
from docx.shared import Pt, Inches               # Controls font sizes and page margins
from docx.enum.text import WD_TAB_ALIGNMENT      # Aligns dates and locations cleanly to the right margin
from docx.oxml import OxmlElement                # Creates low-level Word XML tags (borders and hyperlinks)
from docx.oxml.ns import qn                      # Formats XML namespaces required by Microsoft Word
from parser import split_left_right, is_section_heading

# Regex pattern that detects web URLs (https://, www., linkedin.com, github.com) and email addresses
URL_OR_EMAIL_RE = re.compile(
    r"(\[[^\]]+\]\([^)]+\)|(?:https?://|www\.)\S+|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
)



# ==========================================
# 1. SUMMARY REPLACEMENT ENGINE
# ==========================================
def replace_summary_in_resume(resume_text: str, new_summary: str) -> str:
    """
    Finds the summary section regardless of capitalization (PROFESSIONAL SUMMARY, Summary, etc.)
    and swaps its text with the AI-tailored summary.
    """
    lines = resume_text.splitlines()
    summary_headers = {
        "PROFESSIONAL SUMMARY",
        "SUMMARY",
        "PROFILE",
        "EXECUTIVE SUMMARY",
        "OBJECTIVE",
    }

    # Step 1: Scan top-to-bottom to locate the summary heading
    start_idx = None
    for i, line in enumerate(lines):
        if line.strip().rstrip(":").upper() in summary_headers:
            start_idx = i
            break

    # Step 2: If found, locate where the NEXT section starts so we only replace the summary body
    if start_idx is not None:
        end_idx = len(lines)
        for j in range(start_idx + 1, len(lines)):
            if is_section_heading(lines[j]):
                end_idx = j
                break
        # Replace everything between the summary heading and the next section heading
        lines[start_idx + 1 : end_idx] = [new_summary.strip(), ""]
        return "\n".join(lines)

    # Step 3: Fallback — if the original resume had no summary, insert one below the contact header
    insert_pos = min(2, len(lines))
    lines[insert_pos:insert_pos] = ["", "PROFESSIONAL SUMMARY", new_summary.strip(), ""]
    return "\n".join(lines)


# ==========================================
# 2. IN-PLACE BULLET REPLACEMENT ENGINE
# ==========================================
def smart_replace_in_resume(resume_text: str, target_bullet: str, replacement_bullet: str) -> str:
    """
    Finds the closest matching bullet inside Experience or Projects using fuzzy matching
    and replaces it in its exact original position.
    """
    # Strip leading bullet symbols and extra spaces for clean comparison
    clean_target = " ".join(target_bullet.lstrip("•-* ").split())
    clean_replacement = " ".join(replacement_bullet.lstrip("•-* ").split())

    lines = resume_text.splitlines()
    best_ratio = 0.0
    best_idx = None

    # Compare target_bullet against every non-heading line in the resume
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or is_section_heading(stripped):
            continue
        clean_line = " ".join(stripped.lstrip("•-* ").split())
        ratio = difflib.SequenceMatcher(
            None, clean_target.lower(), clean_line.lower()
        ).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_idx = i

    # Swap the line in place if similarity is at least 65%
    if best_idx is not None and best_ratio >= 0.65:
        lines[best_idx] = f"• {clean_replacement}"
        return "\n".join(lines)

    return resume_text


# ==========================================
# 3. WORD XML HELPERS (BORDERS & HYPERLINKS)
# ==========================================
def add_bottom_border(paragraph):
    """Draws a thin horizontal divider line underneath section headings."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")   # Solid single line
    bottom.set(qn("w:sz"), "6")          # Line thickness
    bottom.set(qn("w:space"), "1")       # Space between heading text and line
    bottom.set(qn("w:color"), "1E293B")  # Dark slate color
    pBdr.append(bottom)
    pPr.append(pBdr)


def add_hyperlink(paragraph, url: str, display_text: str, bold: bool = False):
    """
    Injects a native <w:hyperlink> XML element into a Word paragraph so links
    are genuinely clickable in Microsoft Word, Google Docs, and ATS parsers.
    """
    # Register the external URL inside the Word document's relationship table
    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://openxmlformats.org",
        is_external=True,
    )

    # Create the <w:hyperlink r:id="..."> wrapper tag
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    # Create the styled text run inside the hyperlink (blue color + underline)
    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    if bold:
        b = OxmlElement("w:b")
        rPr.append(b)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1D4ED8")     # Executive blue link color
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")         # Single underline
    rPr.append(color)
    rPr.append(u)
    new_run.append(rPr)

    # Set the visible text of the link and attach it to the paragraph
    text_elem = OxmlElement("w:t")
    text_elem.text = display_text
    new_run.append(text_elem)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)

def add_text_with_links(paragraph, text: str, bold: bool = False, italic: bool = False):
    parts = URL_OR_EMAIL_RE.split(text)
    for part in parts:
        if not part:
            continue

        # If it is a [Label](URL) link, show ONLY 'Label' and link it to 'URL'
        md_match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
        if md_match:
            label, raw_url = md_match.group(1).strip(), md_match.group(2).strip()
            href = raw_url if raw_url.startswith(("http://", "https://", "mailto:")) else f"https://{raw_url}"
            add_hyperlink(paragraph, href, label, bold=bold)

        # Fallback for plain email addresses or raw URLs
        elif URL_OR_EMAIL_RE.fullmatch(part):
            clean_part = part.rstrip(".,;)")
            href = f"mailto:{clean_part}" if "@" in clean_part and not clean_part.startswith("http") else (
                clean_part if clean_part.startswith("http") else f"https://{clean_part}"
            )
            add_hyperlink(paragraph, href, clean_part, bold=bold)

        else:
            run = paragraph.add_run(part)
            run.bold = bold
            run.italic = italic


# ==========================================
# 4. MAIN .DOCX RESUME GENERATOR
# ==========================================
def build_ats_docx(resume_text: str) -> bytes:
    """
    Converts the structured plain-text resume into a polished, ATS-friendly .docx file.
    """
    doc = Document()

    # Configure compact executive page margins (0.45 in top/bottom, 0.5 in left/right)
    for section in doc.sections:
        section.top_margin = Inches(0.45)
        section.bottom_margin = Inches(0.45)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)

    # Set default font to Calibri 10pt
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    # Clean whitespace on every non-empty line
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
        # Right-aligned tab stop at 7.5 inches pushes dates & locations flush-right
        p.paragraph_format.tab_stops.add_tab_stop(Inches(7.5), WD_TAB_ALIGNMENT.RIGHT)

        if idx == 0:
            # Line 0: Candidate Full Name (15pt Bold)
            run = p.add_run(line)
            run.bold = True
            run.font.size = Pt(15)
            prev_was_company_row = False

        elif is_section_heading(line):
            # Section Headings (e.g., PROFESSIONAL EXPERIENCE, PROJECTS, CERTIFICATIONS)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True  # Prevents orphan headings at page bottom
            run = p.add_run(line.upper())
            run.bold = True
            run.font.size = Pt(10.5)
            add_bottom_border(p)
            prev_was_company_row = False

        elif line.startswith(("•", "-", "*")):
            # Bullet Points: hanging indent so wrapped lines align neatly under the text
            p.paragraph_format.left_indent = Inches(0.18)
            p.paragraph_format.first_line_indent = Inches(-0.12)
            add_text_with_links(p, f"• {line.lstrip('•-* ').strip()}")
            prev_was_company_row = False

        else:
            # Non-bullet lines: check if they split into Left + Right columns
            left_txt, right_txt = split_left_right(line)

            if " || " in line or line.endswith(" ||"):
                # Sub-header Row 2 (Italic Role/Degree/Tech Stack on left + Location/GPA on right)
                add_text_with_links(p, left_txt, italic=True)
                if right_txt:
                    p.add_run("\t")
                    add_text_with_links(p, right_txt, italic=True)
                prev_was_company_row = False

            elif right_txt and left_txt.endswith(":"):
                # Technical Skills Row (Bold category on left + aligned skills list at 2.1 inches)
                p.paragraph_format.tab_stops.clear_all()
                p.paragraph_format.tab_stops.add_tab_stop(Inches(2.1), WD_TAB_ALIGNMENT.LEFT)
                r1 = p.add_run(left_txt)
                r1.bold = True
                p.add_run("\t")
                add_text_with_links(p, right_txt)
                prev_was_company_row = False

            elif right_txt:
                # Header Row 1 (Bold Company/Project/University on left + Date Range flush-right)
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.keep_with_next = True
                add_text_with_links(p, left_txt, bold=True)
                p.add_run(f"\t{right_txt}")
                prev_was_company_row = True

            elif prev_was_company_row:
                # Unsplit Row 2 (e.g., Role title when no location was provided)
                add_text_with_links(p, line, italic=True)
                prev_was_company_row = False

            else:
                # Contact line, Summary paragraph, or undated Project title (e.g., "CashFlow Copilot | GitHub")
                is_project_title = "|" in line and idx > 1
                add_text_with_links(p, line, bold=is_project_title)
                prev_was_company_row = False

    # Save the Word file to an in-memory byte stream and return it for Streamlit download
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
