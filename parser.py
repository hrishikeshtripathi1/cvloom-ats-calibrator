import re                                  # Used for splitting lines into left/right columns
import pymupdf                             # PyMuPDF: extracts sorted text blocks and hidden hyperlinks from PDFs
from pydantic import BaseModel, Field      # Enforces strict structured JSON output from Gemini
from google import genai                   # Official Google Gemini SDK
from google.genai import types             # Configuration types for Gemini API calls

# Recognized section headings (case-insensitive) for UI preview and Word formatting
KNOWN_SECTION_HEADERS = {
    "PROFESSIONAL SUMMARY", "SUMMARY", "PROFILE", "EXECUTIVE SUMMARY", "OBJECTIVE",
    "PROFESSIONAL EXPERIENCE", "WORK EXPERIENCE", "EXPERIENCE", "EMPLOYMENT HISTORY",
    "PROJECTS", "ACADEMIC PROJECTS", "KEY PROJECTS", "PERSONAL PROJECTS",
    "TECHNICAL SKILLS", "SKILLS", "TECHNICAL AND DOMAIN SKILLS", "CORE COMPETENCIES",
    "EDUCATION", "ACADEMIC BACKGROUND",
    "CERTIFICATIONS", "CERTIFICATIONS & LICENSES", "LICENSES & CERTIFICATIONS",
    "VOLUNTEER EXPERIENCE", "VOLUNTEERING", "PUBLICATIONS", "AWARDS", "HONORS",
    "EXTRACURRICULAR ACTIVITIES", "LEADERSHIP"
}


# ==========================================
# 1. PYDANTIC RESUME SCHEMA
# ==========================================
class ExperienceEntry(BaseModel):
    company_or_org: str = Field(description="Company or organization name.")
    role_title: str = Field(description="Job title or role.")
    date_range: str = Field(description="Employment dates, e.g. 'Jan 2024 – Aug 2026'.")
    location: str = Field(description="City, State/Country, or Remote (empty string if none).")
    bullets: list[str] = Field(description="Clean achievement bullets without leading bullet symbols.")


class ProjectEntry(BaseModel):
    project_name: str = Field(
        description="Project title with a clean Markdown link if a URL exists (e.g., 'Project Title | [GitHub](https://...)' or 'Project Title | [Live Demo](https://...)')."
    )
    tech_stack_or_subtitle: str = Field(
        description="Tech stack or short subtitle if present (empty string if none)."
    )
    date_range: str = Field(description="Project dates if present (empty string if none).")
    bullets: list[str] = Field(description="Project description bullets without leading bullet symbols.")


class SkillCategory(BaseModel):
    category: str = Field(description="Skill category label without trailing colon, e.g. 'Languages'.")
    skills: str = Field(description="Comma-separated skills in that category.")


class EducationEntry(BaseModel):
    institution: str = Field(description="University or institution name.")
    degree: str = Field(description="Degree or program name.")
    date_range: str = Field(description="Graduation or study dates.")
    location_and_gpa: str = Field(description="Location and/or GPA/CGPA, e.g. 'Toronto, ON | CGPA: 3.02/4.0'.")


class ExtraSection(BaseModel):
    section_title: str = Field(description="Section title in UPPERCASE, e.g. 'VOLUNTEER EXPERIENCE' or 'PUBLICATIONS'.")
    items: list[str] = Field(description="Lines or bullets in this section preserved accurately.")


class ParsedResume(BaseModel):
    full_name: str
    contact_line: str = Field(description="Single pipe-separated contact line using clean Markdown links for web URLs: Location | Phone | Email | [Platform or Site Name](https://...)")
    professional_summary: str = Field(description="Existing summary paragraph (empty string if none).")
    experience: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[ExperienceEntry] = Field(default_factory=list)
    skills: list[SkillCategory] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list, description="Exact certifications & licenses preserved verbatim.")
    extra_sections: list[ExtraSection] = Field(default_factory=list, description="Any remaining sections like Volunteer Experience, Awards, Publications.")


# Fix type annotation for projects list on ParsedResume
ParsedResume.model_fields["projects"].annotation = list[ProjectEntry]
ParsedResume.model_rebuild(force=True)


# ==========================================
# 2. PDF TEXT & HYPERLINK EXTRACTOR
# ==========================================
def extract_raw_pdf_text(uploaded_file) -> str:
    """
    Reads an uploaded PDF in memory, extracts sorted text blocks across every page,
    and collects ALL embedded clickable hyperlinks (LinkedIn, GitHub, portfolios, project demos, etc.).
    """
    pdf_bytes = uploaded_file.getvalue()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages_text = []
    embedded_links = []

    for page in doc:
        # sort=True ensures top-to-bottom, left-to-right block order
        pages_text.append(page.get_text("text", sort=True))
        # Extract every hidden hyperlink annotation on the page regardless of domain
        for link in page.get_links():
            uri = link.get("uri")
            if uri:
                embedded_links.append(uri.strip())

    full_text = "\n".join(pages_text)
    if embedded_links:
        # Deduplicate links while preserving order and append them for Gemini to map
        unique_links = list(dict.fromkeys(embedded_links))
        full_text += "\n\nEMBEDDED PDF HYPERLINKS:\n" + "\n".join(unique_links)
    return full_text


# ==========================================
# 3. LLM STRUCTURAL NORMALIZER
# ==========================================
def parse_and_normalize_resume(client: genai.Client, uploaded_file) -> str:
    """
    Converts ANY resume layout (1-column, 2-column, Title Case, lowercase, reordered PDF blocks)
    into our canonical ATS structure:
    Summary -> Experience -> Projects -> Skills -> Education -> Certifications -> Extras.
    """
    raw_text = extract_raw_pdf_text(uploaded_file)

    prompt = (
        "You are an expert ATS Resume Structural Parser.\n"
        "Extract and organize the following raw PDF resume text into the structured schema.\n"
        "RULES:\n"
        "1. Fix any out-of-order dates or wrapped lines caused by PDF column extraction (e.g., match each degree/role with its true date range).\n"
        "2. Do NOT rewrite, summarize, or invent any bullet points, metrics, or certifications—preserve the candidate's exact wording.\n"
        "3. Separate Projects into `projects`, Certifications/Licenses into `certifications`, and any other sections (Volunteer, Awards, Publications) into `extra_sections`.\n"
        "4. Format every web link as [Short Display Name](Full_URL) so the long https:// address is hidden behind a clean label (for example: [LinkedIn](https://...), [GitHub](https://...), or [Portfolio](https://...)). Keep the original label if the PDF already shows one, or infer a clean short name from the domain.\n\n"
        f"RAW RESUME TEXT:\n{raw_text}"
    )

errors = []
for model_name in [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
    "gemini-2.5-flash",
]:
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ParsedResume,
                    temperature=0.0,
                ),
            )
            parsed = ParsedResume.model_validate_json(response.text)
            return format_canonical_resume(parsed)
        except Exception as e:
            errors.append(f"[{model_name} - try {attempt + 1}] {e}")
            if "503" in str(e) or "429" in str(e):
                time.sleep(2 * (attempt + 1))
                continue
            break

raise RuntimeError("\n\n".join(errors))


# ==========================================
# 4. CANONICAL TEXT FORMATTER & HELPERS
# ==========================================
def format_canonical_resume(p: ParsedResume) -> str:
    """Renders ParsedResume into the clean standardized format used by the UI and .docx builder."""
    out = [p.full_name.strip(), p.contact_line.strip()]

    if p.professional_summary.strip():
        out.extend(["", "PROFESSIONAL SUMMARY", p.professional_summary.strip()])

    if p.experience:
        out.extend(["", "PROFESSIONAL EXPERIENCE"])
        for exp in p.experience:
            header_right = f" {exp.date_range.strip()}" if exp.date_range.strip() else ""
            out.append(f"{exp.company_or_org.strip()}{header_right}")
            sub_left = exp.role_title.strip()
            sub_right = exp.location.strip()
            if sub_left or sub_right:
                out.append(f"{sub_left} || {sub_right}" if sub_right else sub_left)
            for b in exp.bullets:
                clean_b = b.lstrip("•-* ").strip()
                if clean_b:
                    out.append(f"• {clean_b}")

    if p.projects:
        out.extend(["", "PROJECTS"])
        for proj in p.projects:
            header_right = f" {proj.date_range.strip()}" if proj.date_range.strip() else ""
            out.append(f"{proj.project_name.strip()}{header_right}")
            if proj.tech_stack_or_subtitle.strip():
                out.append(f"{proj.tech_stack_or_subtitle.strip()} || ")
            for b in proj.bullets:
                clean_b = b.lstrip("•-* ").strip()
                if clean_b:
                    out.append(f"• {clean_b}")

    if p.skills:
        out.extend(["", "TECHNICAL SKILLS"])
        for sk in p.skills:
            cat = sk.category.rstrip(":").strip()
            out.append(f"{cat}: {sk.skills.strip()}")

    if p.education:
        out.extend(["", "EDUCATION"])
        for edu in p.education:
            header_right = f" {edu.date_range.strip()}" if edu.date_range.strip() else ""
            out.append(f"{edu.institution.strip()}{header_right}")
            sub_left = edu.degree.strip()
            sub_right = edu.location_and_gpa.strip()
            if sub_left or sub_right:
                out.append(f"{sub_left} || {sub_right}" if sub_right else sub_left)

    if p.certifications:
        out.extend(["", "CERTIFICATIONS"])
        for cert in p.certifications:
            clean_c = cert.lstrip("•-* ").rstrip("| ").strip()
            if clean_c:
                out.append(f"• {clean_c}")

    for extra in p.extra_sections:
        title = extra.section_title.strip().upper()
        if title and extra.items:
            out.extend(["", title])
            for item in extra.items:
                clean_i = item.lstrip("•-* ").strip()
                if clean_i:
                    out.append(f"• {clean_i}")

    return "\n".join(out).strip()


def is_section_heading(line: str) -> bool:
    """Detects both ALL-CAPS headings and known Title-Case/lowercase headings."""
    clean = line.strip().rstrip(":")
    if not clean or len(clean) > 45:
        return False
    if clean.upper() in KNOWN_SECTION_HEADERS:
        return True
    return clean.isupper() and not clean.startswith(("•", "-", "*")) and "|" not in clean


def split_left_right(line: str) -> tuple[str, str]:
    """Splits a line into (left_text, right_text) using explicit delimiters or trailing dates."""
    clean = " ".join(line.replace("\t", " ").split())

    if clean.startswith(("•", "-", "*")):
        return clean, ""

    if " || " in clean or clean.endswith(" ||"):
        parts = clean.split("||", 1)
        return parts[0].strip(), parts[1].strip()

    date_match = re.search(
        r"\s+((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{4}\s*[–—-]\s*(?:Present|Current|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z.]*\s+\d{4})|\b20\d{2}\s*[–—-]\s*(?:Present|Current|20\d{2}))$",
        clean,
        re.I,
    )
    if date_match and date_match.start() > 0:
        return clean[: date_match.start()].strip(), date_match.group(1).strip()

    skill_match = re.match(r"^([A-Za-z][A-Za-z0-9\s&/()-]+:)\s+(.+)$", clean)
    if skill_match:
        return skill_match.group(1).strip(), skill_match.group(2).strip()

    return clean, ""
