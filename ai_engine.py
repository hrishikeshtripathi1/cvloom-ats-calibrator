import re                                  # Used for exact word-boundary keyword matching
import time                                # Used to pause 1 second between model retries
from pydantic import BaseModel, Field      # Enforces strict JSON structure from the LLM
from google import genai                   # Official Google Gemini SDK
from google.genai import types             # Configuration types for Gemini API calls


# ==========================================
# 1. PYDANTIC DATA SCHEMAS (STRUCTURED OUTPUT)
# ==========================================
class BulletCalibration(BaseModel):
    """Represents a single before-and-after resume bullet improvement."""
    original_bullet: str = Field(
        description="Exact original bullet text from the candidate's resume."
    )
    rewritten_bullet: str = Field(
        description="Upgraded bullet incorporating exact JD keywords."
    )
    added_keywords: list[str] = Field(
        description="Exact JD keywords added in this bullet."
    )


class FullResumeCalibration(BaseModel):
    all_jd_keywords: list[str] = Field(description="12 to 18 critical hard skills, tools, and domain keywords extracted from the JD.")
    initial_matched_keywords: list[str] = Field(description="Keywords from all_jd_keywords already in the original resume.")
    missing_keywords: list[str] = Field(description="Keywords from all_jd_keywords missing in the original resume.")
    tailored_summary: str = Field(
        description="A rewritten 3 to 4 line Professional Summary tailored to the Target JD and selected tone, weaving in top JD keywords without fabricating experience."
    )
    bullet_calibrations: list[BulletCalibration] = Field(
        description="5 to 6 high-impact bullet upgrades where original_bullet appears verbatim inside the candidate's resume."
    )
    recruiter_pitch: str = Field(description="Short 3-sentence outreach message to a hiring manager.")
    honesty_verification: str = Field(description="Audit confirming zero fabricated roles, companies, or unverified metrics.")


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
        # Check exact normalized phrase or singular stem (e.g., "kpis" -> "kpi")
        stem_kw = norm_kw[:-1] if norm_kw.endswith("s") and len(norm_kw) > 3 else norm_kw
        if norm_kw in norm_resume or stem_kw in norm_resume:
            matched += 1

    score = int(round((matched / len(all_keywords)) * 100))
    return min(100, score), matched


def run_calibration(
    client: genai.Client, resume_text: str, jd_text: str, tone: str
) -> FullResumeCalibration:
    prompt = (
        f"You are a precision ATS Resume Calibration Engine.\n"
        f"Analyze the Candidate Resume against the Target Job Description using a {tone} tone.\n\n"
        "TONE GUIDE:\n"
        "- Impact: Emphasize measurable outcomes, growth metrics, and business value.\n"
        "- Technical: Emphasize architecture, exact frameworks, algorithms, and system scale.\n"
        "- Executive: Emphasize leadership, cross-functional strategy, and ownership.\n\n"
        "CRITICAL INSTRUCTIONS:\n"
        "1. Extract 12 to 15 core skills, tools, and domain keywords from the Target Job Description into all_jd_keywords.\n"
        "2. Write a punchy 3-4 sentence tailored_summary aligned to the Target JD and tone.\n"
        "3. Provide 5 to 6 bullet improvements in bullet_calibrations. Copy the exact original bullet from the resume into original_bullet.\n"
        "4. 100% KEYWORD COVERAGE RULE: Ensure EVERY SINGLE keyword listed in all_jd_keywords is either already present in the resume OR naturally woven into tailored_summary and rewritten_bullet so accepting all edits achieves a 100% keyword match!\n"
        "5. STRICT HONESTY RULE: Never invent fake job titles, fake companies, or unverified metrics.\n\n"
        f"CANDIDATE RESUME:\n{resume_text}\n\n"
        f"TARGET JOB DESCRIPTION:\n{jd_text}"
    )
    errors = []
    for model_name in [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
        "gemini-2.5-flash-lite",
    ]:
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
            errors.append(f"[{model_name}] {e}")
            time.sleep(1)
            continue

    raise RuntimeError("\n\n".join(errors))