# AI-Powered Career Intelligence Platform

A modular full-stack **FastAPI + MySQL + ML + Bootstrap** platform that helps freshers and experienced job seekers analyze resumes, detect duplicates, parse job descriptions, calculate weighted job compatibility scores, explore skill-gap roadmaps, optimize resume content, prepare for interviews, and track job applications.

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **Database:** MySQL (`mysql-connector-python`, parameterized SQL, `LONGTEXT` JSON serialization)
- **Document Processing:** PyMuPDF (`pymupdf`), `python-docx`, Regex
- **ML / AI:** Scikit-learn (TF-IDF + Cosine Similarity), Sentence Transformers (`all-MiniLM-L6-v2`), optional Groq API (Llama models) with deterministic local fallback
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Chart.js, Jinja2

## Implemented Modules

1. **Resume Intelligence (`/resume/upload`, `/resumes`)** — Extracts text from PDF & DOCX (including tables), detects sections, extracts skills, education, experience, projects, certifications, and flags missing information.
2. **Duplicate Resume Detection** — Normalizes resume text and generates SHA-256 fingerprints (`content_hash`) with a unique MySQL index so identical resumes return the existing `resume_id`.
3. **Job Description Intelligence (`/jobs`, `/apify`)** — Parses pasted text, uploaded PDF/DOCX job descriptions, sample seeds, or scraped LinkedIn (`hKByXkMQaC5Qt9UMN`) & Naukri (`U5tcRMY1heBYd1FYF`) jobs via Apify into required/preferred skills, experience ranges, education, title, company, location, and salary (`jobs` & `job_skills` tables), with tracking-URL deduplication, bulk duplicate cleanup (`DELETE /jobs/cleanup-duplicates`), and 30-day retention for fetched jobs.
4. **AI Job Matching (`/matching`)** — Combines keyword skill matching, TF-IDF cosine similarity, Sentence Transformer embeddings, and experience/education relevance into an estimated compatibility score:
   `Final Score = (0.5 × Skill Match) + (0.3 × Semantic Similarity) + (0.2 × Experience Match)`
   *(Estimated compatibility score — not an actual employer ATS score.)*
5. **Job Recommendations & Saved Jobs (`/recommendations`)** — Ranks jobs by compatibility with location, role, and experience filters plus bookmarking (`saved_jobs`).
6. **Resume Optimization (`/resume/optimize`)** — Compares original vs improved summaries, experience bullets, and project descriptions using Groq Llama (or local fallback) without fabricating skills or experience.
7. **Skill Gap Analyzer (`/matching/skill-gap/{resume_id}/{job_id}`)** — Identifies missing skills, assigns evidence-based proficiency levels, and suggests roadmaps, projects, and learning resources from `data/skills_dataset.json`.
8. **Interview Preparation (`/interview`)** — Generates technical and HR interview questions with sample answers and evaluates candidate answers (`interview_questions` table).
9. **Application Tracker (`/applications`)** — Tracks applied, shortlisted, interview, offer, and rejected applications with summary statistics (`applications` table).
10. **SaaS Dashboard (`/dashboard`)** — Responsive Bootstrap + Jinja2 + Chart.js interface showing KPIs, recommendations, skill gaps, resume optimizer, interview prep, and application tracking.

## Quick Setup

1. Create and activate your virtual environment, then install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure your MySQL credentials (and optional `GROQ_API_KEY`).
3. Start the FastAPI server:
   ```bash
   uvicorn main:app --reload
   ```
4. Open:
   - Dashboard UI: `http://127.0.0.1:8000/dashboard`
   - Swagger API Docs: `http://127.0.0.1:8000/docs`

## Running Tests

```bash
python -m unittest discover -s tests -v
```
