import re                                  # Used for exact word-boundary keyword matching
import time                                # Pauses briefly between retries during 503/429 spikes
from pydantic import BaseModel, Field      # Enforces strict JSON structure from the LLM
from google import genai                   # Official Google Gemini SDK
from google.genai import types             # Configuration types for Gemini API calls

# ==========================================
# 1. PYDANTIC DATA SCHEMAS (STRUCTURED OUTPUT)
# ==========================================
class BulletCalibration(BaseModel):
    """Represents a single before-and-after resume bullet improvement."""
    section_source: str = Field(
        description="Either 'Experience' or 'Projects' indicating where this bullet came from."
    )
    original_bullet: str = Field(
        description="Exact original bullet text from Experience or Projects (without leading bullet symbol)."
    )
    rewritten_bullet: str = Field(
        description="Upgraded bullet using Google's XYZ formula (Accomplished X as measured by Y, by doing Z) incorporating exact JD keywords."
    )
    added_keywords: list[str] = Field(
        description="Exact JD keywords added in this bullet."
    )

class FullResumeCalibration(BaseModel):
    target_role: str = Field(
        default="Role",
        description="Target job title extracted from the JD (e.g. 'Data Scientist' or 'ML Engineer'). Use 'Role' if not mentioned."
    )
    target_company: str = Field(
        default="Company",
        description="Hiring company name extracted from the JD (e.g. 'Google' or 'Stripe'). Use 'Company' if not mentioned."
    )
    all_jd_keywords: list[str] = Field(
        description="12 to 18 critical hard skills, tools, and domain keywords extracted from the JD."
    )
    initial_matched_keywords: list[str] = Field(
        description="Keywords from all_jd_keywords already in the original resume."
    )
    missing_keywords: list[str] = Field(
        description="Keywords from all_jd_keywords missing in the original resume."
    )
    tailored_summary: str = Field(
        description="A crisp, natural 3-line Professional Summary starting directly with the candidate's target role/title and years of experience or degree—strictly banning AI clichés like 'Result-driven', 'Proven track record', 'Dynamic', 'Passionate', 'Seasoned', or 'Demonstrated success'."
    )
    bullet_calibrations: list[BulletCalibration] = Field(
        description="5 to 7 high-impact XYZ-formatted bullet upgrades drawn from PROFESSIONAL EXPERIENCE and PROJECTS (if present)."
    )
    cover_letter: str = Field(
        description="A tailored, natural-sounding 3-paragraph cover letter body (220-270 words) highlighting 2-3 XYZ achievements (Accomplished X as measured by Y, by doing Z) aligned to the Target JD, without greeting, sign-off, or AI clichés."
    )
    recruiter_pitch: str = Field(
        description="Short 3-sentence outreach message to a hiring manager."
    )
    honesty_verification: str = Field(
        description="Audit confirming zero fabricated roles, companies, certifications, or unverified metrics."
    )

# ==========================================
# 2. DETERMINISTIC ATS KEYWORD SCORER
# ==========================================
def normalize_text(text: str) -> str:
    """Normalizes hyphens, punctuation, and simple plurals for accurate ATS matching."""
    cleaned = re.sub(r"[-_/]", " ", text.lower())
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    return " ".join(cleaned.split())

def compute_keyword_match_score(resume_text: str, all_keywords: list[str]) -> tuple[int, int]:
    """
    Calculates what percentage of the extracted JD keywords appear in the resume.
    Handles hyphen/space variations and singular/plural forms cleanly.
    """
    if not resume_text or not all_keywords:
        return 0, 0

    norm_resume = normalize_text(resume_text)
    matched = 0

    for kw in all_keywords:
        norm_kw = normalize_text(kw)
        stem_kw = norm_kw[:-1] if norm_kw.endswith("s") and len(norm_kw) > 3 else norm_kw
        if norm_kw in norm_resume or stem_kw in norm_resume:
            matched += 1

    score = int(round((matched / len(all_keywords)) * 100))
    return min(100, score), matched

# ==========================================
# 3. GEMINI CALIBRATION & COVER LETTER ENGINE
# ==========================================
def run_calibration(
    client: genai.Client, resume_text: str, jd_text: str, tone: str
) -> FullResumeCalibration:
    prompt = (
        f"You are a precision ATS Resume & Cover Letter Calibration Engine.\n"
        f"Analyze the Candidate Resume against the Target Job Description using a {tone} tone.\n\n"
        "TONE GUIDE:\n"
        "- Impact: Emphasize measurable outcomes, growth metrics, and business value.\n"
        "- Technical: Emphasize architecture, exact frameworks, algorithms, and system scale.\n"
        "- Executive: Emphasize leadership, cross-functional strategy, and ownership.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "1. Extract 12 to 15 core skills, tools, and domain keywords from the Target Job Description into all_jd_keywords.\n"
        "2. HUMAN-SOUNDING SUMMARY RULE: Write a direct, authentic 3-line tailored_summary aligned to the Target JD and tone.\n"
        "   - Start directly with the candidate's concrete role identity (e.g., 'Data Scientist with a Postgraduate Degree in AI & ML and experience across data and business analysis...').\n"
        "   - STRICTLY FORBIDDEN WORDS: Never start with or use clichés like 'Result-driven', 'Results-oriented', 'Proven track record', 'Demonstrated success', 'Dynamic', 'Passionate', 'Seasoned', 'Spearheaded', 'Leveraged', or 'Synergy'. Use plain, concrete verbs instead (built, analyzed, automated, reduced, audited, modeled).\n"
        "3. Provide 5 to 7 bullet improvements in bullet_calibrations using Google's XYZ Formula (Accomplished [X] as measured by [Y], by doing [Z]):\n"
        "   - Draw primarily from PROFESSIONAL EXPERIENCE.\n"
        "   - If a PROJECTS section exists, include 1 to 2 minor keyword/XYZ refinements for project bullets as well.\n"
        "   - DO NOT touch, modify, or generate bullets for CERTIFICATIONS, EDUCATION, or TECHNICAL SKILLS.\n"
        "   - Copy the exact original bullet text (without leading '•') into original_bullet.\n"
        "4. 100% KEYWORD COVERAGE RULE: Ensure EVERY SINGLE keyword listed in all_jd_keywords is either already present in the resume OR naturally woven into tailored_summary and rewritten_bullet so accepting all edits achieves a 100% keyword match!\n"
        "5. COVER LETTER RULE (XYZ FORMAT): Write a crisp, natural, human-sounding 3-paragraph cover letter in `cover_letter` (separate paragraphs with a blank line; do NOT include 'Dear Hiring Manager', 'Sincerely', or any forbidden clichés above):\n"
        "   - Paragraph 1: State interest in the target role and connect the candidate's core background and education directly to the company's needs.\n"
        "   - Paragraph 2: Showcase 2 to 3 concrete achievements from the resume written in clear XYZ style (Accomplished X, measured by Y, by doing Z) incorporating top JD keywords.\n"
        "   - Paragraph 3: Close concisely with enthusiasm to discuss how these results translate to the team.\n"
        "6. FILENAME METADATA: Extract the target job title into `target_role` and hiring company name into `target_company` from the Target Job Description (if missing, default to 'Role' and 'Company').\n"
        "7. STRICT HONESTY RULE: Never invent fake job titles, fake companies, fake certifications, or unverified metrics.\n\n"
        f"CANDIDATE RESUME:\n{resume_text}\n\n"
        f"TARGET JOB DESCRIPTION:\n{jd_text}"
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
                        response_schema=FullResumeCalibration,
                        temperature=0.2,
                    ),
                )
                return FullResumeCalibration.model_validate_json(response.text)
            except Exception as e:
                errors.append(f"[{model_name} - try {attempt + 1}] {e}")
                if "503" in str(e) or "429" in str(e):
                    time.sleep(2 * (attempt + 1))
                    continue
                break

    raise RuntimeError("\n\n".join(errors))
