# CVLoom — Context-Aware ATS Resume Calibrator

An end-to-end NLP & GenAI web application that parses candidate resumes, extracts critical Applicant Tracking System (ATS) keywords from target job descriptions, and calibrates experience bullets in place—exporting a compact, executive-formatted `.docx` resume.

## Production Architecture

- `app.py`: Streamlit SaaS UI, session state management & live white-paper preview
- `parser.py`: PyMuPDF text extraction, line-stitching & global location parser
- `ai_engine.py`: Gemini structured-output calibration, Pydantic schemas & ATS scoring
- `doc_builder.py`: Fuzzy `difflib` in-place replacement & right-tab-aligned `.docx` builder
- `requirements.txt`: Python dependencies
- `.gitignore`: Protects `.env` API keys and local virtual environments

## Run Locally

1. Install dependencies: `pip install -r requirements.txt`
2. Add `GEMINI_API_KEY=your_api_key` inside a `.env` file
3. Launch the app: `streamlit run app.py`
