import os                                          # Reads environment variables
import streamlit as st                             # Builds the interactive web dashboard
from dotenv import load_dotenv                     # Loads API keys from local .env file
from google import genai                           # Initializes the Gemini API client
from google.genai import types                     # Sets HTTP timeout options

# Import our custom modular functions from our 3 helper files
from parser import extract_text_from_pdf, split_left_right
from ai_engine import run_calibration, compute_keyword_match_score
from doc_builder import smart_replace_in_resume, replace_summary_in_resume, build_ats_docx


# ==========================================
# 1. API INITIALIZATION & PAGE CONFIG
# ==========================================
load_dotenv()
# Supports local .env file on your PC AND Streamlit Cloud Secrets when deployed online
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
    f'<div><div class="main-headline">Stop sending generic resumes. Match the role in 60 seconds.</div>'
    f'<p class="sub-headline">Match your resume to any job description automatically. Review AI-calibrated bullet points and merge them seamlessly into your full resume.</p></div>'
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
        uploaded_resume = st.file_uploader("Upload Resume (PDF)", type=["pdf"], label_visibility="collapsed")
        job_description = st.text_area(
            "Target Job Description",
            height=175,
            placeholder="Paste target job description here (requirements, tools, responsibilities)...",
            label_visibility="collapsed",
        )
        st.markdown("**Calibration Tone**")
        tone = st.radio(
            "Choose how you want to tailor your resume",
            ["Impact", "Technical", "Executive"],
            horizontal=True,
            label_visibility="collapsed",
        )
        calibrate_btn = st.button("✨ Calibrate Full Resume to JD", type="primary", use_container_width=True)

    # Trigger AI calibration when user clicks the button
    if calibrate_btn:
        if not client:
            st.error("Missing GEMINI_API_KEY! Please check your .env file or Streamlit Secrets.")
        elif not uploaded_resume or not job_description.strip():
            st.warning("Upload a PDF resume and paste a job description first.")
        else:
            with st.spinner("Scanning JD keywords & generating bullet upgrades..."):
                try:
                    raw_text = extract_text_from_pdf(uploaded_resume)
                    cal_result = run_calibration(client, raw_text, job_description, tone)
                    st.session_state.calibration_result = cal_result
                    st.session_state.live_resume_text = raw_text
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
            st.info("Upload your resume and click **Calibrate Full Resume to Job Description** to scan keywords.")

# --- RIGHT COLUMN: SUMMARY & BULLET REVIEW QUEUE + DOCUMENT PREVIEW ---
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

            # Bullet Upgrade Cards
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

    # 4B. White-Paper Document Preview, Recruiter Pitch & Honesty Audit
    with st.container(border=True):
        if st.session_state.calibration_result:
            res = st.session_state.calibration_result
            if not has_pending:
                st.success("🎉 All summary and bullet upgrades reviewed! Your full ATS-calibrated resume is ready below.")

            tab1, tab2, tab3 = st.tabs(["📄 Complete Calibrated Resume", "✉️ Recruiter Pitch", "🛡️ Honesty Audit"])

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
                    elif clean.isupper() and len(clean) < 45:
                        formatted_lines.append(f"<div style='margin-top:10px; margin-bottom:4px; font-weight:700; color:#0f172a; border-bottom:1.5px solid #334155; font-size:0.88rem; letter-spacing:0.03em;'>{clean}</div>")
                        prev_header = False
                    else:
                        left_txt, right_txt = split_left_right(clean)
                        if right_txt and left_txt.endswith(":"):
                            formatted_lines.append(f"<div style='display:flex; margin-bottom:2px; font-size:0.84rem;'><span style='min-width:175px; font-weight:700;'>{left_txt}</span><span>{right_txt}</span></div>")
                            prev_header = False
                        elif right_txt and not prev_header:
                            formatted_lines.append(f"<div style='display:flex; justify-content:space-between; margin-top:5px; font-size:0.86rem;'><b>{left_txt}</b><span>{right_txt}</span></div>")
                            prev_header = True
                        elif right_txt and prev_header:
                            formatted_lines.append(f"<div style='display:flex; justify-content:space-between; margin-bottom:2px; font-style:italic; font-size:0.84rem; color:#334155;'><span>{left_txt}</span><span>{right_txt}</span></div>")
                            prev_header = False
                        elif clean.startswith(("•", "-", "*")):
                            formatted_lines.append(f"<div style='margin-left:14px; margin-bottom:2px; font-size:0.83rem; line-height:1.35;'>{clean}</div>")
                            prev_header = False
                        else:
                            formatted_lines.append(f"<div style='margin-bottom:2px; font-size:0.84rem; line-height:1.35;'>{clean}</div>")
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

                docx_bytes = build_ats_docx(st.session_state.live_resume_text)
                st.download_button(
                    "⬇️ Download Compact ATS Resume (.docx)",
                    data=docx_bytes,
                    file_name="ATS_Calibrated_Resume.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                )

            with tab2:
                st.write(res.recruiter_pitch)
            with tab3:
                st.write(res.honesty_verification)
        else:
            st.markdown(
                '<div style="text-align:center; padding: 3rem 1rem; color:#94a3b8;">'
                '<div style="font-size:2.2rem; margin-bottom:0.5rem;">🎯</div>'
                '<div style="font-size:1.1rem; font-weight:700; color:#e2e8f0; margin-bottom:0.3rem;">Ready to Calibrate Your Full Resume</div>'
                '<div style="font-size:0.92rem;">Upload your PDF resume on the left and paste a job description. You will get your complete rewritten resume plus one-click bullet upgrades that merge automatically.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
