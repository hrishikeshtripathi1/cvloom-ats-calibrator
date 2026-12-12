
# CVLoom — Context-Aware ATS Resume & Cover Letter Calibrator

An end-to-end NLP & GenAI web application that normalizes multi-layout candidate resumes, extracts critical Applicant Tracking System (ATS) keywords from target job descriptions, calibrates experience and project bullets in place using Google's XYZ formula, and generates a matching tailored cover letter—exporting executive-formatted `.docx` files named automatically by candidate, position, and company.

## Production Architecture

- `app.py`: Streamlit SaaS UI, live ATS keyword radar, interactive upgrade queue, white-paper resume & cover letter previews & dynamic `.docx` downloads
- `parser.py`: PyMuPDF block-sorted text and embedded hyperlink extractor with LLM structural normalization across diverse resume layouts
- `ai_engine.py`: Gemini structured-output calibration, Pydantic schemas, XYZ-formatted bullet rewrites, tailored cover letter generation, role/company extraction & deterministic ATS scoring
- `doc_builder.py`: Fuzzy `difflib` in-place replacement, clickable OpenXML hyperlink injection, matching resume & cover letter `.docx` builders & dynamic filename generator
- `requirements.txt`: Python dependencies
- `.gitignore`: Protects `.env` API keys and local virtual environments

## Run Locally

1. Install dependencies: `pip install -r requirements.txt`
2. Add `GEMINI_API_KEY=your_api_key` inside a `.env` file
3. Launch the app: `streamlit run app.py`
## © Copyright & Usage

**Copyright © 2026 Hrishikesh Tripathi. All Rights Reserved.**

This repository is published publicly for portfolio and evaluation purposes only. Unauthorized copying, reproduction, modification, distribution, or commercial use of this source code, architecture, or UI design without explicit written permission from the author is strictly prohibited.
