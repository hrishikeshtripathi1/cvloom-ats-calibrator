import os                                          # Reads environment variables (like GEMINI_API_KEY)
import re                                          # Finds Markdown links, URLs, and emails for HTML preview
import streamlit as st                             # Builds the interactive web dashboard UI
from dotenv import load_dotenv                     # Loads API keys from a local .env file
from google import genai                           # Initializes the Google Gemini API client
from google.genai import types                     # Configures HTTP timeout settings for API calls

# Import our custom modular functions from our 3 helper files
from parser import parse_and_normalize_resume, split_left_right, is_section_heading
from ai_engine import run_calibration, compute_keyword_match_score
from doc_builder import (
    smart_replace_in_resume,
    replace_summary_in_resume,
    build_ats_docx,
    build_cover_letter_docx,
    build_ats_pdf,
    build_cover_letter_pdf,
    build_safe_filename,
)


# ==========================================
# 1. API INITIALIZATION & PAGE CONFIG
# ==========================================
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", None)
client = (
    genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60000))
    if api_key
    else None
)

st.set_page_config(
    page_title="CVLoom",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ==========================================
# 2. CUSTOM SAAS DASHBOARD STYLING (CSS)
# ==========================================
st.markdown(
    "<style>"
    "#MainMenu {visibility: hidden;} footer {visibility: hidden;} header {visibility: hidden;}"
    ".stApp {background-color: #0b1120; color: #f8fafc;}"
    ".top-bar {display: flex; justify-content: space-between; align-items: center; background: linear-gradient(135deg, #111827 0%, #0f172a 100%); border: 1px solid #1e293b; border-radius: 16px; padding: 1.5rem 2rem; margin-bottom: 1.5rem;}"
    ".main-headline {font-size: 1.85rem; font-weight: 800; color: #f8fafc; margin: 0 0 0.35rem 0; letter-spacing: -0.02em;}"
    ".sub-headline {color: #94a3b8; font-size: 0.98rem; margin: 0;}"
    ".score-card {display: flex; align-items: center; gap: 1rem; background-color: #0f172a; border: 1px solid #10b98155; border-radius: 14px; padding: 0.8rem 1.4rem;}"
    ".score-ring {width: 60px; height: 60px; border-radius: 50%; border: 4px solid #10b981; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 1.15rem; color: #34d399; background: rgba(16, 185, 129, 0.08);}"
    ".pill-matched {display: inline-block; background: rgba(16, 185, 129, 0.12); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.35); padding: 4px 11px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; margin: 4px 5px 4px 0;}"
    ".pill-missing {display: inline-block; background: rgba(245, 158, 11, 0.12); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.35); padding: 4px 11px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; margin: 4px 5px 4px 0;}"
    ".pill-added {display: inline-block; background: rgba(99, 102, 241, 0.16); color: #a5b4fc; border: 1px solid rgba(99, 102, 241, 0.35); padding: 2px 9px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; margin-right: 5px;}"
    ".orig-bullet {color: #64748b; text-decoration: line-through; font-size: 0.88rem; margin-bottom: 0.4rem;}"
    ".new-bullet {color: #f1f5f9; font-size: 0.95rem; font-weight: 500; margin-bottom: 0.6rem; line-height: 1.45;}"
    "</style>",
    unsafe_allow_html=True,
)


# ==========================================
# 3. SESSION STATE & LIVE ATS SCORE HEADER
# ==========================================
if "calibration_result" not in st.session_state:
    st.session_state.calibration_result = None
if "live_resume_text" not in st.session_state:
    st.session_state.live_resume_text = ""
if "live_cover_letter" not in st.session_state:
    st.session_state.live_cover_letter = ""
if "pending_bullets" not in st.session_state:
    st.session_state.pending_bullets = []
if "merged_count" not in st.session_state:
    st.session_state.merged_count = 0
if "summary_pending" not in st.session_state:
    st.session_state.summary_pending = False

current_score, matched_count, total_kw = 0, 0, 0
if st.session_state.calibration_result:
    res = st.session_state.calibration_result
    total_kw = len(res.all_jd_keywords)
    current_score, matched_count = compute_keyword_match_score(
        st.session_state.live_resume_text, res.all_jd_keywords
    )

fit_label = (
    "ATS Ready (Top 5% Match)" if current_score >= 90
    else ("Strong Interview Fit" if current_score >= 75
    else "Calibration Recommended")
)

st.markdown(
    f'<div class="top-bar">'
    f'<div><div class="main-headline">Stop sending generic resumes. Match the Job role in 60 seconds.</div>'
    f'<p class="sub-headline">Match your resume & cover letter to any job description automatically using XYZ impact bullets and ATS-safe formatting.</p></div>'
    f'<div class="score-card"><div class="score-ring">{current_score}%</div>'
    f'<div><div style="font-weight:700; font-size:1.05rem; color:#f8fafc;">JD Match Score</div>'
    f'<div style="font-size:0.83rem; color:#34d399;">● {fit_label} · {matched_count} of {total_kw} keywords matched</div></div></div></div>',
    unsafe_allow_html=True,
)


# ==========================================
# 4. TWO-COLUMN MAIN WORKSPACE
# ==========================================
left_col, right_col = st.columns([1, 1.5], gap="large")

# --- LEFT COLUMN: UPLOAD, JD INPUT & KEYWORD RADAR ---
with left_col:
    with st.container(border=True):
        st.markdown("#### 📄 Employee Resume & Target Job Description")
        uploaded_resume = st.file_uploader("Upload Resume (PDF) Only", type=["pdf"], label_visibility="collapsed")
        job_description = st.text_area(
            "Target Job Description",
            height=175,
            placeholder="Paste job description here (requirements, tools, responsibilities)...",
            label_visibility="collapsed",
        )
        st.markdown("**Calibration Tone**")
        tone = st.radio(
            "Choose how you want to tailor your resume",
            ["Impact", "Technical", "Executive"],
            horizontal=True,
            label_visibility="collapsed",
        )
        calibrate_btn = st.button("✨ Calibrate Resume & Cover Letter", type="primary", use_container_width=True)

    # Trigger PDF structural parsing + AI bullet/summary/cover-letter calibration
    if calibrate_btn:
        if not client:
            st.error("Missing GEMINI_API_KEY! Please check your .env file or Streamlit Secrets.")
        elif not uploaded_resume or not job_description.strip():
            st.warning("Upload a PDF resume and paste a job description first.")
        else:
            with st.spinner("Scanning JD keywords, generating XYZ bullets & drafting cover letter..."):
                try:
                    raw_text = parse_and_normalize_resume(client, uploaded_resume)
                    cal_result = run_calibration(client, raw_text, job_description, tone)
                    st.session_state.calibration_result = cal_result
                    st.session_state.live_resume_text = raw_text
                    st.session_state.live_cover_letter = cal_result.cover_letter
                    st.session_state.pending_bullets = list(cal_result.bullet_calibrations)
                    st.session_state.summary_pending = True
                    st.session_state.merged_count = 0
                    st.rerun()
                except Exception as err:
                    st.error(f"Gemini API Errors:\n\n{err}")

    # Render Live ATS Keyword Radar
    with st.container(border=True):
        st.markdown("#### 📡 Live ATS Keyword Radar")
        st.caption("Updates automatically as you merge bullet improvements")
        if st.session_state.calibration_result:
            res = st.session_state.calibration_result
            resume_lower = st.session_state.live_resume_text.lower()
            pills_html = "".join(
                f'<span class="pill-matched">✓ {kw}</span>' if kw.lower() in resume_lower
                else f'<span class="pill-missing">⚠ {kw} (Missing)</span>'
                for kw in res.all_jd_keywords
            )
            st.markdown(pills_html, unsafe_allow_html=True)
        else:
            st.info("Upload your resume and click **Calibrate Resume & Cover Letter** to scan keywords.")

# --- RIGHT COLUMN: UPGRADE QUEUE + DOCUMENT PREVIEWS ---
with right_col:
    has_pending = st.session_state.calibration_result and (
        len(st.session_state.pending_bullets) > 0 or st.session_state.summary_pending
    )

    if has_pending:
        res = st.session_state.calibration_result
        total_pending = len(st.session_state.pending_bullets) + (1 if st.session_state.summary_pending else 0)

        with st.container(border=True):
            st.markdown(f"#### ⚡ Pending Resume Upgrades ({total_pending} remaining)")
            q_col1, q_col2 = st.columns([2.2, 1])
            with q_col1:
                st.caption("Click **Accept & Merge** on individual items or apply all at once.")
            with q_col2:
                if st.button("⚡ Accept & Merge All", type="primary", use_container_width=True):
                    if st.session_state.summary_pending:
                        st.session_state.live_resume_text = replace_summary_in_resume(
                            st.session_state.live_resume_text, res.tailored_summary
                        )
                        st.session_state.summary_pending = False
                    for b in st.session_state.pending_bullets:
                        st.session_state.live_resume_text = smart_replace_in_resume(
                            st.session_state.live_resume_text,
                            b.original_bullet,
                            b.rewritten_bullet,
                        )
                    st.session_state.pending_bullets = []
                    st.session_state.merged_count += 1
                    st.rerun()

            # Summary Upgrade Card
            if st.session_state.summary_pending:
                with st.container(border=True):
                    st.caption("✍️ **Calibrated Professional Summary**")
                    st.markdown(f'<div class="new-bullet">{res.tailored_summary}</div>', unsafe_allow_html=True)
                    s_col1, s_col2, s_col3 = st.columns([2.2, 1.1, 0.8])
                    with s_col2:
                        if st.button("✅ Merge Summary", key=f"sum_ok_{st.session_state.merged_count}", use_container_width=True):
                            st.session_state.live_resume_text = replace_summary_in_resume(
                                st.session_state.live_resume_text, res.tailored_summary
                            )
                            st.session_state.summary_pending = False
                            st.session_state.merged_count += 1
                            st.rerun()
                    with s_col3:
                        if st.button("Dismiss", key=f"sum_no_{st.session_state.merged_count}", use_container_width=True):
                            st.session_state.summary_pending = False
                            st.session_state.merged_count += 1
                            st.rerun()

            # Individual XYZ Bullet Upgrade Cards
            for idx, item in enumerate(st.session_state.pending_bullets):
                with st.container(border=True):
                    st.markdown(f'<div class="orig-bullet">• {item.original_bullet}</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="new-bullet">• {item.rewritten_bullet}</div>', unsafe_allow_html=True)

                    b_col1, b_col2, b_col3 = st.columns([2.2, 1.1, 0.8])
                    with b_col1:
                        tags = "".join([f'<span class="pill-added">+{kw}</span>' for kw in item.added_keywords])
                        st.markdown(tags, unsafe_allow_html=True)
                    with b_col2:
                        if st.button("✅ Accept & Merge", key=f"accept_{idx}_{st.session_state.merged_count}", use_container_width=True):
                            st.session_state.live_resume_text = smart_replace_in_resume(
                                st.session_state.live_resume_text,
                                item.original_bullet,
                                item.rewritten_bullet,
                            )
                            st.session_state.pending_bullets.pop(idx)
                            st.session_state.merged_count += 1
                            st.rerun()
                    with b_col3:
                        if st.button("Dismiss", key=f"dismiss_{idx}_{st.session_state.merged_count}", use_container_width=True):
                            st.session_state.pending_bullets.pop(idx)
                            st.session_state.merged_count += 1
                            st.rerun()

    # 4B. White-Paper Document Previews (Resume + Cover Letter), Recruiter Pitch & Honesty Audit
    with st.container(border=True):
        if st.session_state.calibration_result:
            res = st.session_state.calibration_result
            if not has_pending:
                st.success("🎉 All summary and bullet upgrades reviewed! Your ATS-calibrated resume and cover letter are ready below.")

            # Helper to render [Label](URL) as clean clickable links in HTML preview
            def linkify_html(text: str) -> str:
                pattern = re.compile(
                    r"(\[[^\]]+\]\([^)]+\)|(?:https?://|www\.)[^\s<]+|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
                )
                def _repl(match):
                    val = match.group(0)
                    md_match = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", val)
                    if md_match:
                        label, raw_url = md_match.group(1).strip(), md_match.group(2).strip()
                        href = raw_url if raw_url.startswith(("http://", "https://", "mailto:")) else f"https://{raw_url}"
                        return f'<a href="{href}" target="_blank" style="color:#2563eb; text-decoration:underline;">{label}</a>'

                    clean_val = val.rstrip(".,;)")
                    if "@" in clean_val and not clean_val.startswith("http"):
                        href = f"mailto:{clean_val}"
                    elif clean_val.startswith("http"):
                        href = clean_val
                    else:
                        href = f"https://{clean_val}"
                    return f'<a href="{href}" target="_blank" style="color:#2563eb; text-decoration:underline;">{clean_val}</a>'

                return pattern.sub(_repl, text)

            tab1, tab2, tab3, tab4 = st.tabs([
                "📄 Complete Calibrated Resume",
                "📝 Tailored Cover Letter",
                "✉️ Recruiter Pitch",
                "🛡️ Honesty Audit",
            ])

            # --- TAB 1: RESUME PREVIEW & DOWNLOAD ---
            with tab1:
                formatted_lines = []
                prev_header = False

                for idx, line in enumerate(st.session_state.live_resume_text.splitlines()):
                    clean = line.strip()
                    if not clean:
                        continue

                    if idx == 0:
                        formatted_lines.append(f"<h2 style='margin:0 0 4px 0; color:#0f172a; font-size:1.35rem;'>{clean}</h2>")
                        prev_header = False

                    elif is_section_heading(clean):
                        formatted_lines.append(f"<div style='margin-top:10px; margin-bottom:4px; font-weight:700; color:#0f172a; border-bottom:1.5px solid #334155; font-size:0.88rem; letter-spacing:0.03em;'>{clean.upper()}</div>")
                        prev_header = False

                    elif clean.startswith(("•", "-", "*")):
                        formatted_lines.append(f"<div style='margin-left:14px; margin-bottom:2px; font-size:0.83rem; line-height:1.35;'>{linkify_html(clean)}</div>")
                        prev_header = False

                    else:
                        left_txt, right_txt = split_left_right(clean)

                        if " || " in clean or clean.endswith(" ||"):
                            formatted_lines.append(f"<div style='display:flex; justify-content:space-between; margin-bottom:2px; font-style:italic; font-size:0.84rem; color:#334155;'><span>{linkify_html(left_txt)}</span><span>{linkify_html(right_txt)}</span></div>")
                            prev_header = False

                        elif right_txt and left_txt.endswith(":"):
                            formatted_lines.append(f"<div style='display:flex; margin-bottom:2px; font-size:0.84rem;'><span style='min-width:195px; font-weight:700;'>{left_txt}</span><span>{linkify_html(right_txt)}</span></div>")
                            prev_header = False

                        elif right_txt:
                            formatted_lines.append(f"<div style='display:flex; justify-content:space-between; margin-top:5px; font-size:0.86rem;'><b>{linkify_html(left_txt)}</b><span>{right_txt}</span></div>")
                            prev_header = True

                        elif prev_header:
                            formatted_lines.append(f"<div style='margin-bottom:2px; font-style:italic; font-size:0.84rem; color:#334155;'>{linkify_html(clean)}</div>")
                            prev_header = False

                        else:
                            is_project_title = "|" in line and idx > 1
                            styled_text = f"<b>{linkify_html(clean)}</b>" if is_project_title else linkify_html(clean)
                            formatted_lines.append(f"<div style='margin-bottom:2px; font-size:0.84rem; line-height:1.35;'>{styled_text}</div>")
                            prev_header = False

                st.markdown(
                    "<div style='background:#ffffff; color:#1e293b; padding:24px 28px; border-radius:10px; "
                    "box-shadow:0 8px 24px rgba(0,0,0,0.35); max-height:480px; overflow-y:auto; font-family:Calibri, Arial, sans-serif;'>"
                    + "".join(formatted_lines) +
                    "</div>",
                    unsafe_allow_html=True,
                )

                st.write("")
                with st.expander("✏️ Edit Resume Text Manually"):
                    edited_resume = st.text_area(
                        "Edit Resume",
                        value=st.session_state.live_resume_text,
                        height=250,
                        label_visibility="collapsed",
                    )
                    if edited_resume != st.session_state.live_resume_text:
                        st.session_state.live_resume_text = edited_resume
                        st.rerun()

                 # Generate and download the formatted .docx Word document
                resume_format = st.radio(
                    "Choose Resume Download Format",
                    ["PDF (.pdf)", "Word (.docx)"],
                    horizontal=True,
                    key="resume_format_radio",
                )
                base_resume_filename = build_safe_filename(
                    st.session_state.live_resume_text,
                    getattr(res, "target_role", "Role"),
                    getattr(res, "target_company", "Company"),
                    "Resume",
                )

                if resume_format == "PDF (.pdf)":
                    resume_file_data = build_ats_pdf(st.session_state.live_resume_text)
                    final_resume_name = base_resume_filename.replace(".docx", ".pdf")
                    resume_mime = "application/pdf"
                else:
                    resume_file_data = build_ats_docx(st.session_state.live_resume_text)
                    final_resume_name = base_resume_filename
                    resume_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

                st.download_button(
                    f"⬇️ Download {final_resume_name}",
                    data=resume_file_data or b"",
                    file_name=final_resume_name,
                    mime=resume_mime,
                    type="primary",
                    use_container_width=True,
                    key="download_resume_btn",
                )




            # TAB 2: MATCHING WHITE-PAPER COVER LETTER PREVIEW & DOWNLOAD ---
            with tab2:
                recipient_input = st.text_input(
                    "Hiring Manager / Team Name (Optional)",
                    placeholder="Leave blank for 'Dear Hiring Manager,'",
                )
                salutation_display = f"Dear {recipient_input.strip()}," if recipient_input.strip() else "Dear Hiring Manager,"

                resume_lines = [l.strip() for l in st.session_state.live_resume_text.splitlines() if l.strip()]
                cand_name = resume_lines[0] if len(resume_lines) > 0 else ""
                cand_contact = resume_lines[1] if len(resume_lines) > 1 else ""

                cl_paragraphs = [
                    f"<p style='margin:0 0 11px 0; font-size:0.86rem; line-height:1.5;'>{linkify_html(' '.join(p.split()))}</p>"
                    for p in st.session_state.live_cover_letter.strip().split("\n\n")
                    if p.strip() and not p.strip().lower().startswith(("dear ", "sincerely"))
                ]

                cl_html = (
                    f"<div style='background:#ffffff; color:#1e293b; padding:26px 30px; border-radius:10px; "
                    f"box-shadow:0 8px 24px rgba(0,0,0,0.35); max-height:480px; overflow-y:auto; font-family:Calibri, Arial, sans-serif;'>"
                    f"<h2 style='margin:0 0 4px 0; color:#0f172a; font-size:1.35rem;'>{cand_name}</h2>"
                    f"<div style='font-size:0.84rem; padding-bottom:8px; margin-bottom:14px; border-bottom:1.5px solid #334155;'>{linkify_html(cand_contact)}</div>"
                    f"<p style='margin:0 0 12px 0; font-size:0.86rem;'>{salutation_display}</p>"
                    + "".join(cl_paragraphs) +
                    f"<p style='margin:14px 0 0 0; font-size:0.86rem;'>Sincerely,<br><b>{cand_name}</b></p>"
                    f"</div>"
                )
                st.markdown(cl_html, unsafe_allow_html=True)

                st.write("")
                with st.expander("✏️ Edit Cover Letter Text Manually"):
                    edited_cl = st.text_area(
                        "Edit Cover Letter",
                        value=st.session_state.live_cover_letter,
                        height=220,
                        label_visibility="collapsed",
                    )
                    if edited_cl != st.session_state.live_cover_letter:
                        st.session_state.live_cover_letter = edited_cl
                        st.rerun()

                cl_format = st.radio(
                    "Choose Cover Letter Download Format",
                    ["PDF (.pdf)", "Word (.docx)"],
                    horizontal=True,
                    key="cl_format_radio",
                )
                base_cl_filename = build_safe_filename(
                    st.session_state.live_resume_text,
                    getattr(res, "target_role", "Role"),
                    getattr(res, "target_company", "Company"),
                    "Cover_Letter",
                )

                if cl_format == "PDF (.pdf)":
                    cl_file_data = build_cover_letter_pdf(
                        st.session_state.live_resume_text,
                        st.session_state.live_cover_letter,
                        recipient_name=recipient_input,
                    )
                    final_cl_name = base_cl_filename.replace(".docx", ".pdf")
                    cl_mime = "application/pdf"
                else:
                    cl_file_data = build_cover_letter_docx(
                        st.session_state.live_resume_text,
                        st.session_state.live_cover_letter,
                        recipient_name=recipient_input,
                    )
                    final_cl_name = base_cl_filename
                    cl_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

                st.download_button(
                    f"⬇️ Download {final_cl_name}",
                    data=cl_file_data or b"",
                    file_name=final_cl_name,
                    mime=cl_mime,
                    type="primary",
                    use_container_width=True,
                    key="download_cl_btn",
                )

            with tab3:
                st.write(res.recruiter_pitch)




            with tab3:
                st.write(res.recruiter_pitch)


            with tab3:
                st.write(res.recruiter_pitch)
            with tab4:
                st.write(res.honesty_verification)
        else:
            st.markdown(
                '<div style="text-align:center; padding: 3rem 1rem; color:#94a3b8;">'
                '<div style="font-size:2.2rem; margin-bottom:0.5rem;">🎯</div>'
                '<div style="font-size:1.1rem; font-weight:700; color:#e2e8f0; margin-bottom:0.3rem;">Ready to Calibrate Your Resume & Cover Letter</div>'
                '<div style="font-size:0.92rem;">Upload your PDF resume on the left and paste a job description. You will get XYZ-formatted bullet upgrades, a matching cover letter, and one-click .docx downloads.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
