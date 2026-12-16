
# CVLoom — ATS Resume & Cover Letter Tailor

A Streamlit web app that parses PDF resumes of different layouts, compares them against a job description, and suggests targeted bullet edits using Google's XYZ impact format. It also drafts a matching cover letter, lets you edit both documents directly in the browser, and exports clean `.pdf` or `.docx` files named after the candidate, role, and company.

## Project Structure

- `app.py`: Streamlit interface with the live keyword matcher, bullet approval queue, document previews, manual text editors, and `.pdf` / `.docx` download options.
- `parser.py`: Extracts text and embedded links from PDFs using PyMuPDF and standardizes different resume layouts into a consistent structure.
- `ai_engine.py`: Uses the Gemini API with Pydantic schemas to score keyword matches, rewrite experience and project bullets, extract the job title and company name, and draft the cover letter.
- `doc_builder.py`: Handles fuzzy in-place bullet replacement, clickable links, and `.pdf` (`fpdf2`) and `.docx` (`python-docx`) file generation.
- `requirements.txt`: Required Python packages (`streamlit`, `google-genai`, `pydantic`, `pymupdf`, `python-docx`, `python-dotenv`, `fpdf2`).
- `.gitignore`: Keeps `.env` API keys and local virtual environments out of version control.


## Run Locally

1. Install the dependencies: `pip install -r requirements.txt`
2. Create a `.env` file in the root folder and add `GEMINI_API_KEY=your_api_key`
3. Start the app: `streamlit run app.py`


## © Copyright & Usage

**Copyright © 2026 Hrishikesh Tripathi. All Rights Reserved.**

This repository is published publicly for portfolio and evaluation purposes only. Unauthorized copying, reproduction, modification, distribution, or commercial use of this source code, architecture, or UI design without explicit written permission from the author is strictly prohibited.
