import difflib                                   # Compares text similarity to locate bullets in place
import re                                        # Finds Markdown links, URLs, and email addresses
from io import BytesIO                           # Stores generated Word files in RAM for downloading
from docx import Document                        # Creates Microsoft Word (.docx) files
from docx.shared import Pt, Inches               # Controls font sizes and page margins
from docx.enum.text import WD_TAB_ALIGNMENT      # Aligns dates and locations cleanly to the right margin
from docx.oxml import OxmlElement                # Creates low-level Word XML tags (borders and hyperlinks)
from docx.oxml.ns import qn                      # Formats XML namespaces required by Microsoft Word
from fpdf import FPDF                            # Generates pure-Python ATS-safe PDF files
from parser import split_left_right, is_section_heading

URL_OR_EMAIL_RE = re.compile(
    r"(\[[^\]]+\]\([^)]+\)|(?:https?://|www\.)\S+|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
)

# ==========================================
# 1. SUMMARY REPLACEMENT ENGINE
# ==========================================
def replace_summary_in_resume(resume_text: str, new_summary: str) -> str:
    lines = resume_text.splitlines()
    summary_headers ={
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
        pdf.set_x(12.7)  # Always reset horizontal cursor to left margin before each line

        if idx == 0:
            pdf.set_font("Helvetica", "B", 15)
            pdf.cell(0, 7, _sanitize_pdf_text(line), new_x="LMARGIN", new_y="NEXT")
            prev_was_company_row = False

        elif is_section_heading(line):
            pdf.ln(2.5)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.cell(0, 5.5, _sanitize_pdf_text(line.upper()), new_x="LMARGIN", new_y="NEXT")
            y = pdf.get_y()
            pdf.set_draw_color(30, 41, 59)
            pdf.line(12.7, y, 215.9 - 12.7, y)
            pdf.ln(1.5)
            prev_was_company_row = False

        elif line.startswith(("•", "-", "*")):
            clean_b = f"- {line.lstrip('•-* ').strip()}"
            pdf.set_x(16)
            _write_line_with_links_pdf(pdf, clean_b, font_style="", font_size=9.5, line_h=4.6)
            prev_was_company_row = False

        else:
            left_txt, right_txt = split_left_right(line)

            if " || " in line or line.endswith(" ||"):
                pdf.set_font("Helvetica", "I", 9.5)
                pdf.cell(0, 4.8, _sanitize_pdf_text(left_txt), align="L")
                if right_txt:
                    pdf.set_x(12.7)
                    pdf.cell(0, 4.8, _sanitize_pdf_text(right_txt), align="R")
                pdf.ln(4.8)
                prev_was_company_row = False

            elif right_txt and left_txt.endswith(":"):
                # Safe inline write: prevents long skill headers from overlapping or running out of width
                pdf.set_x(12.7)
                pdf.set_font("Helvetica", "B", 9.5)
                pdf.write(4.8, _sanitize_pdf_text(left_txt) + " ")
                pdf.set_font("Helvetica", "", 9.5)
                pdf.write(4.8, _sanitize_pdf_text(right_txt))
                pdf.ln(4.8)
                prev_was_company_row = False

            elif right_txt:
                pdf.ln(1.5)
                pdf.set_font("Helvetica", "B", 10)
                pdf.cell(0, 5, _sanitize_pdf_text(left_txt), align="L")
                pdf.set_x(12.7)
                pdf.set_font("Helvetica", "", 9.5)
                pdf.cell(0, 5, _sanitize_pdf_text(right_txt), align="R")
                pdf.ln(5)
                prev_was_company_row = True

            elif prev_was_company_row:
                pdf.set_font("Helvetica", "I", 9.5)
                pdf.cell(0, 4.8, _sanitize_pdf_text(line), new_x="LMARGIN", new_y="NEXT")
                prev_was_company_row = False

            else:
                is_project_title = "|" in line and idx > 1
                _write_line_with_links_pdf(pdf, line, font_style="B" if is_project_title else "", font_size=9.5, line_h=4.6)
                prev_was_company_row = False


    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ==========================================
# 5. MATCHING ATS COVER LETTER .DOCX GENERATOR
# ==========================================
def build_cover_letter_docx(resume_text: str, cover_letter_body: str, recipient_name: str = "") -> bytes:
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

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

    salutation = f"Dear {recipient_name.strip()}," if recipient_name.strip() else "Dear Hiring Manager,"
    p_greet = doc.add_paragraph(salutation)
    p_greet.paragraph_format.space_before = Pt(6)
    p_greet.paragraph_format.space_after = Pt(8)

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

# ==========================================
# 6. PURE-PYTHON ATS PDF GENERATORS (RESUME & COVER LETTER)
# ==========================================
def _sanitize_pdf_text(text: str) -> str:
    replacements = {
        "•": "-",
        "–": "-",
        "—": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "…": "...",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")

def _write_line_with_links_pdf(pdf: FPDF, text: str, font_style: str = "", font_size: int = 10, line_h: float = 5.0):
    parts = URL_OR_EMAIL_RE.split(text)
    for part in parts:
        if not part:
            continue
        md_match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", part)
        if md_match:
            label, raw_url = md_match.group(1).strip(), md_match.group(2).strip()
            href = raw_url if raw_url.startswith(("http://", "https://", "mailto:")) else f"https://{raw_url}"
            pdf.set_text_color(29, 78, 216)
            pdf.set_font("Helvetica", font_style + "U", font_size)
            pdf.write(line_h, _sanitize_pdf_text(label), link=href)
            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", font_style, font_size)
        elif URL_OR_EMAIL_RE.fullmatch(part):
            clean_part = part.rstrip(".,;)")
            href = f"mailto:{clean_part}" if "@" in clean_part and not clean_part.startswith("http") else (
                clean_part if clean_part.startswith("http") else f"https://{clean_part}"
            )
            pdf.set_text_color(29, 78, 216)
            pdf.set_font("Helvetica", font_style + "U", font_size)
            pdf.write(line_h, _sanitize_pdf_text(clean_part), link=href)
            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", font_style, font_size)
        else:
            pdf.set_font("Helvetica", font_style, font_size)
            pdf.write(line_h, _sanitize_pdf_text(part))
    pdf.ln(line_h)

def build_ats_pdf(resume_text: str) -> bytes:
    pdf = FPDF(format="Letter")
    pdf.set_margins(12.7, 11.5, 12.7)
    pdf.set_auto_page_break(auto=True, margin=11.5)
    pdf.add_page()
    pdf.set_text_color(30, 41, 59)

    lines = [" ".join(l.replace("\t", " ").split()) for l in resume_text.splitlines() if l.strip()]
    prev_was_company_row = False

    for idx, line in enumerate(lines):
        if idx == 0:
            pdf.set_font("Helvetica", "B", 15)
            pdf.cell(0, 7, _sanitize_pdf_text(line), new_x="LMARGIN", new_y="NEXT")
            prev_was_company_row = False

        elif is_section_heading(line):
            pdf.ln(2.5)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.cell(0, 5.5, _sanitize_pdf_text(line.upper()), new_x="LMARGIN", new_y="NEXT")
            y = pdf.get_y()
            pdf.set_draw_color(30, 41, 59)
            pdf.line(12.7, y, 215.9 - 12.7, y)
            pdf.ln(1.5)
            prev_was_company_row = False

        elif line.startswith(("•", "-", "*")):
            clean_b = f"- {line.lstrip('•-* ').strip()}"
            pdf.set_x(16)
            _write_line_with_links_pdf(pdf, clean_b, font_style="", font_size=9.5, line_h=4.6)
            prev_was_company_row = False

        else:
            left_txt, right_txt = split_left_right(line)

            if " || " in line or line.endswith(" ||"):
                pdf.set_font("Helvetica", "I", 9.5)
                pdf.cell(0, 4.8, _sanitize_pdf_text(left_txt), align="L")
                if right_txt:
                    pdf.set_x(12.7)
                    pdf.cell(0, 4.8, _sanitize_pdf_text(right_txt), align="R")
                pdf.ln(4.8)
                prev_was_company_row = False

            elif right_txt and left_txt.endswith(":"):
                pdf.set_font("Helvetica", "B", 9.5)
                pdf.cell(48, 4.8, _sanitize_pdf_text(left_txt))
                pdf.set_font("Helvetica", "", 9.5)
                pdf.multi_cell(0, 4.8, _sanitize_pdf_text(right_txt))
                prev_was_company_row = False

            elif right_txt:
                pdf.ln(1.5)
                pdf.set_font("Helvetica", "B", 10)
                pdf.cell(0, 5, _sanitize_pdf_text(left_txt), align="L")
                pdf.set_x(12.7)
                pdf.set_font("Helvetica", "", 9.5)
                pdf.cell(0, 5, _sanitize_pdf_text(right_txt), align="R")
                pdf.ln(5)
                prev_was_company_row = True

            elif prev_was_company_row:
                pdf.set_font("Helvetica", "I", 9.5)
                pdf.cell(0, 4.8, _sanitize_pdf_text(line), new_x="LMARGIN", new_y="NEXT")
                prev_was_company_row = False

            else:
                is_project_title = "|" in line and idx > 1
                _write_line_with_links_pdf(pdf, line, font_style="B" if is_project_title else "", font_size=9.5, line_h=4.6)
                prev_was_company_row = False

    return bytes(pdf.output())

def build_cover_letter_pdf(resume_text: str, cover_letter_body: str, recipient_name: str = "") -> bytes:
    pdf = FPDF(format="Letter")
    pdf.set_margins(16.5, 15, 16.5)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_text_color(30, 41, 59)

    lines = [l.strip() for l in resume_text.splitlines() if l.strip()]
    candidate_name = lines[0] if len(lines) > 0 else ""
    contact_line = lines[1] if len(lines) > 1 else ""

    if candidate_name:
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 7, _sanitize_pdf_text(candidate_name), new_x="LMARGIN", new_y="NEXT")

    if contact_line:
        _write_line_with_links_pdf(pdf, contact_line, font_style="", font_size=9.5, line_h=5)
        y = pdf.get_y() + 1
        pdf.set_draw_color(30, 41, 59)
        pdf.line(16.5, y, 215.9 - 16.5, y)
        pdf.ln(6)

    salutation = f"Dear {recipient_name.strip()}," if recipient_name.strip() else "Dear Hiring Manager,"
    pdf.set_font("Helvetica", "", 10.5)
    pdf.cell(0, 6, _sanitize_pdf_text(salutation), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    for para in cover_letter_body.strip().split("\n\n"):
        clean_p = " ".join(para.split())
        if not clean_p or clean_p.lower().startswith(("dear ", "sincerely")):
            continue
        pdf.multi_cell(0, 5.5, _sanitize_pdf_text(clean_p))
        pdf.ln(3.5)

    pdf.ln(2)
    pdf.cell(0, 5.5, "Sincerely,", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(0, 5.5, _sanitize_pdf_text(candidate_name), new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())

# ==========================================
# 7. DYNAMIC SAFE FILENAME BUILDER
# ==========================================
def build_safe_filename(resume_text: str, role: str, company: str, doc_type: str) -> str:
    """
    Dynamically builds a clean filename from the candidate's name, target role,
    and target company (e.g., 'Jane Doe Data Scientist Acme Resume.docx').
    """
    lines = [l.strip() for l in resume_text.splitlines() if l.strip()]
    raw_name = lines[0] if lines else "Candidate"

    def _clean(part: str, fallback: str) -> str:
        cleaned = re.sub(r"[^A-Za-z0-9]+", "_", part.strip()).strip("_")
        return cleaned if cleaned else fallback

    user_part = _clean(raw_name, "Candidate")
    role_part = _clean(role, "Role")
    comp_part = _clean(company, "Company")
    return f"{user_part}_{role_part}_{comp_part}_{doc_type}.docx"
