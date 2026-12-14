
# CVLoom — Context-Aware ATS Resume & Cover Letter Calibrator

An end-to-end NLP & GenAI web application that normalizes multi-layout candidate resumes, extracts critical Applicant Tracking System (ATS) keywords from target job descriptions, rewrites experience and project bullets in place using Google's XYZ formula, and generates a natural, cliché-free tailored cover letter—with live manual editing and selectable **`.pdf`** or **`.docx`** downloads named automatically by candidate, position, and company.

## Production Architecture

- `app.py`: Streamlit SaaS UI, live ATS keyword radar, interactive upgrade queue, white-paper resume & cover letter previews, live manual text editors & selectable `.pdf` / `.docx` downloads
- `parser.py`: PyMuPDF block-sorted text and embedded hyperlink extractor with LLM structural normalization across diverse resume layouts
- `ai_engine.py`: Gemini structured-output calibration, Pydantic schemas, XYZ-formatted bullet rewrites, anti-cliché human-tone summary & cover letter generation, role/company extraction & deterministic ATS scoring
- `doc_builder.py`: Fuzzy `difflib` in-place replacement, clickable hyperlink injection, pure-Python `fpdf2` PDF & `python-docx` Word builders for resumes and cover letters & dynamic filename generator
- `requirements.txt`: Python dependencies (`streamlit`, `google-genai`, `pydantic`, `pymupdf`, `python-docx`, `python-dotenv`, `fpdf2`)
- `.gitignore`: Protects `.env` API keys and local virtual environments

## Run Locally

1. Install dependencies: `pip install -r requirements.txt`
2. Add `GEMINI_API_KEY=your_api_key` inside a `.env` file
3. Launch the app: `streamlit run app.py`

## © Copyright & Usage

**Copyright © 2026 Hrishikesh Tripathi. All Rights Reserved.**

This repository is published publicly for portfolio and evaluation purposes only. Unauthorized copying, reproduction, modification, distribution, or commercial use of this source code, architecture, or UI design without explicit written permission from the author is strictly prohibited.
