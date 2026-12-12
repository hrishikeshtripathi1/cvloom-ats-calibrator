import difflib                                   # Compares text similarity to locate bullets in place
import re                                        # Finds Markdown links, URLs, and email addresses
from io import BytesIO                           # Stores generated Word files in RAM for downloading
from docx import Document                        # Creates Microsoft Word (.docx) files
from docx.shared import Pt, Inches               # Controls font sizes and page margins
from docx.enum.text import WD_TAB_ALIGNMENT      # Aligns dates and locations cleanly to the right margin
from docx.oxml import OxmlElement                # Creates low-level Word XML tags (borders and hyperlinks)
from docx.oxml.ns import qn                      # Formats XML namespaces required by Microsoft Word
from parser import split_left_right, is_section_heading

# Matches Markdown links [Label](URL), raw URLs, or email addresses
URL_OR_EMAIL_RE = re.compile(
    r"(\[[^\]]+\]\([^)]+\)|(?:https?://|www\.)\S+|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
)


# ==========================================
# 1. SUMMARY REPLACEMENT ENGINE
# ==========================================
def replace_summary_in_resume(resume_text: str, new_summary: str) -> str:
    lines = resume_text.splitlines()
    summary_headers = {
        "PROFESSIONAL SUMMARY",
        "SUMMARY",
        "PROFILE",
        "EXECUTIVE SUMMARY",
        "OBJECTIVE",
    }

    start_idx = None
    for i, line in enumerate(lines):
        if line.strip().rstrip(":").upper() in summary_headers:
            start_idx = i
            break

    if start_idx is not None:
        end_idx = len(lines)
        for j in range(start_idx + 1, len(lines)):
            if is_section_heading(lines[j]):
                end_idx = j
                break
        lines[start_idx + 1 : end_idx] = [new_summary.strip(), ""]
        return "\n".join(lines)

    insert_pos = min(2, len(lines))
    lines[insert_pos:insert_pos] = ["", "PROFESSIONAL SUMMARY", new_summary.strip(), ""]
    return "\n".join(lines)


# ==========================================
# 2. IN-PLACE BULLET REPLACEMENT ENGINE
# ==========================================
def smart_replace_in_resume(resume_text: str, target_bullet: str, replacement_bullet: str) -> str:
    clean_target = " ".join(target_bullet.lstrip("•-* ").split())
    clean_replacement = " ".join(replacement_bullet.lstrip("•-* ").split())

    lines = resume_text.splitlines()
    best_ratio = 0.0
    best_idx = None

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

    if best_idx is not None and best_ratio >= 0.65:
        lines[best_idx] = f"• {clean_replacement}"
        return "\n".join(lines)

    return resume_text


# ==========================================
# 3. WORD XML HELPERS (BORDERS & HYPERLINKS)
# ==========================================
def add_bottom_border(paragraph):
    """Draws a thin horizontal divider line underneath headers."""
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "1E293B")
    pBdr.append(bottom)
    pPr.append(pBdr)


def add_hyperlink(paragraph, url: str, display_text: str, bold: bool = False):
    """Injects a clickable, ATS-safe hyperlink into a Word paragraph."""
    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://openxmlformats.org",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    if bold:
        b = OxmlElement("w:b")
        rPr.append(b)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "1D4ED8")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(color)
    rPr.append(u)
    new_run.append(rPr)

    text_elem = OxmlElement("w:t")
    text_elem.text = display_text
    new_run.append(text_elem)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_text_with_links(paragraph, text: str, bold: bool = False, italic: bool = False):
    """Renders [Label](URL) as clean clickable labels, plus raw URLs/emails."""
    parts = URL_OR_EMAIL_RE.split(text)
    for part in parts:
        if not part:
            continue

        md_match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
        if md_match:
            label, raw_url = md_match.group(1).strip(), md_match.group(2).strip()
            href = raw_url if raw_url.startswith(("http://", "https://", "mailto:")) else f"https://{raw_url}"
            add_hyperlink(paragraph, href, label, bold=bold)

        elif URL_OR_EMAIL_RE.fullmatch(part):
            clean_part = part.rstrip(".,;)")
            if "@" in clean_part and not clean_part.startswith("http"):
                href = f"mailto:{clean_part}"
            elif clean_part.startswith("http"):
                href = clean_part
            else:
                href = f"https://{clean_part}"
            add_hyperlink(paragraph, href, clean_part, bold=bold)

        else:
            run = paragraph.add_run(part)
            run.bold = bold
            run.italic = italic


# ==========================================
# 4. ATS RESUME .DOCX GENERATOR
# ==========================================
def build_ats_docx(resume_text: str) -> bytes:
    """Converts the calibrated resume text into an ATS-friendly .docx file."""
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.45)
        section.bottom_margin = Inches(0.45)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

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
        p.paragraph_format.tab_stops.add_tab_stop(Inches(7.5), WD_TAB_ALIGNMENT.RIGHT)

        if idx == 0:
            run = p.add_run(line)
            run.bold = True
            run.font.size = Pt(15)
            prev_was_company_row = False

        elif is_section_heading(line):
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            run = p.add_run(line.upper())
            run.bold = True
            run.font.size = Pt(10.5)
            add_bottom_border(p)
            prev_was_company_row = False

        elif line.startswith(("•", "-", "*")):
            p.paragraph_format.left_indent = Inches(0.18)
            p.paragraph_format.first_line_indent = Inches(-0.12)
            add_text_with_links(p, f"• {line.lstrip('•-* ').strip()}")
            prev_was_company_row = False

        else:
            left_txt, right_txt = split_left_right(line)

            if " || " in line or line.endswith(" ||"):
                add_text_with_links(p, left_txt, italic=True)
                if right_txt:
                    p.add_run("\t")
                    add_text_with_links(p, right_txt, italic=True)
                prev_was_company_row = False

            elif right_txt and left_txt.endswith(":"):
                p.paragraph_format.tab_stops.clear_all()
                p.paragraph_format.tab_stops.add_tab_stop(Inches(2.1), WD_TAB_ALIGNMENT.LEFT)
                r1 = p.add_run(left_txt)
                r1.bold = True
                p.add_run("\t")
                add_text_with_links(p, right_txt)
                prev_was_company_row = False

            elif right_txt:
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.keep_with_next = True
                add_text_with_links(p, left_txt, bold=True)
                p.add_run(f"\t{right_txt}")
                prev_was_company_row = True

            elif prev_was_company_row:
                add_text_with_links(p, line, italic=True)
                prev_was_company_row = False

            else:
                is_project_title = "|" in line and idx > 1
                add_text_with_links(p, line, bold=is_project_title)
                prev_was_company_row = False

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ==========================================
# 5. MATCHING ATS COVER LETTER .DOCX GENERATOR
# ==========================================
def build_cover_letter_docx(resume_text: str, cover_letter_body: str, recipient_name: str = "") -> bytes:
    """
    Builds an ATS-safe executive .docx cover letter matching the exact header,
    font (Calibri), and single-column structure of the candidate's resume.
    """
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    # Extract candidate name and contact line from the top of the resume
    lines = [l.strip() for l in resume_text.splitlines() if l.strip()]
    candidate_name = lines[0] if len(lines) > 0 else ""
    contact_line = lines[1] if len(lines) > 1 else ""

    if candidate_name:
        p_name = doc.add_paragraph()
        p_name.paragraph_format.space_before = Pt(0)
        p_name.paragraph_format.space_after = Pt(2)
        r_name = p_name.add_run(candidate_name)
        r_name.bold = True
        r_name.font.size = Pt(15)

    if contact_line:
        p_contact = doc.add_paragraph()
        p_contact.paragraph_format.space_before = Pt(0)
        p_contact.paragraph_format.space_after = Pt(10)
        add_text_with_links(p_contact, contact_line)
        add_bottom_border(p_contact)

    # Salutation
    salutation = f"Dear {recipient_name.strip()}," if recipient_name.strip() else "Dear Hiring Manager,"
    p_greet = doc.add_paragraph(salutation)
    p_greet.paragraph_format.space_before = Pt(6)
    p_greet.paragraph_format.space_after = Pt(8)

    # Cover letter body paragraphs (strip any accidental greeting/sign-off duplicates)
    raw_paras = [p.strip() for p in cover_letter_body.strip().split("\n\n") if p.strip()]
    for para in raw_paras:
        lower_p = para.lower()
        if lower_p.startswith("dear ") or lower_p.startswith("sincerely"):
            continue
        clean_p = " ".join(para.split())
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.line_spacing = 1.15
        add_text_with_links(p, clean_p)

    # Sign-off and return bytes (this is the missing part!)
    p_sign = doc.add_paragraph()
    p_sign.paragraph_format.space_before = Pt(6)
    p_sign.paragraph_format.space_after = Pt(0)
    p_sign.paragraph_format.line_spacing = 1.15
    p_sign.add_run("Sincerely,\n")
    r_sig = p_sign.add_run(candidate_name)
    r_sig.bold = True

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

def build_safe_filename(resume_text: str, role: str, company: str, doc_type: str) -> str:
    """
    Dynamically builds a clean, generalized filename from the uploaded resume's
    candidate name, target role, and target company (e.g., 'Jane_Doe_Data_Scientist_Acme_Resume.docx').
    """
    # Dynamically grab the candidate's full name from the first non-empty line of the uploaded resume
    lines = [l.strip() for l in resume_text.splitlines() if l.strip()]
    raw_name = lines[0] if lines else "Candidate"

    def _clean(part: str, fallback: str) -> str:
        # Replace spaces and special characters with underscores so the filename is OS-safe
        cleaned = re.sub(r"[^A-Za-z0-9]+", "_", part.strip()).strip("_")
        return cleaned if cleaned else fallback

    user_part = _clean(raw_name, "Candidate")
    role_part = _clean(role, "Role")
    comp_part = _clean(company, "Company")
    return f"{user_part}_{role_part}_{comp_part}_{doc_type}.docx"


    # Sign-off
    p_sign = doc.add_paragraph()
    p_sign.paragraph_format.space_before = Pt(6)
    p_sign.paragraph_format.space_after = Pt(0)
    p_sign.paragraph_format.line_spacing = 1.15
    p_sign.add_run("Sincerely,\n")
    r_sig = p_sign.add_run(candidate_name)
    r_sig.bold = True
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
