<div align="center">

# AI-Powered Career Intelligence Platform

<a href="#explore-with-antigravity">
  <img src="docs/img/made-with-antigravity.svg" alt="Made with Antigravity" width="360" />
</a>

<p>
  <a href="#architecture-overview"><strong>Architecture</strong></a> •
  <a href="#screenshots--ui-walkthrough"><strong>Screenshots</strong></a> •
  <a href="#tech-stack"><strong>Tech Stack</strong></a> •
  <a href="#rest-api-endpoints-37-routes"><strong>37 API Routes</strong></a> •
  <a href="#running-tests"><strong>25 Tests</strong></a>
</p>

<details id="explore-with-antigravity">
<summary><strong>Click to Explore Interactive Build Summary (FastAPI • MySQL • ML • Groq)</strong></summary>

| Layer | Highlights |
| :--- | :--- |
| **API & UI** | `7` FastAPI routers, `37` endpoints, `5`-pane Bootstrap 5 + Chart.js SaaS dashboard |
| **Parsing & Dedup** | PDF/DOCX + DOCX table extraction, lookaround regex (`36` skills), SHA-256 deduplication |
| **Hybrid ML Engine** | `50%` Skill + `30%` Semantic (`TF-IDF` + `all-MiniLM-L6-v2`) + `20%` Experience |
| **AI & Job Import** | Anti-fabrication Resume Optimizer, Mock Interview Evaluator, LinkedIn/Naukri + 5-day cooldown |
| **Database & Tests** | `8` MySQL InnoDB tables, `ON DUPLICATE KEY UPDATE` upserts, `25` passing `unittest` tests |

</details>

</div>

A full-stack **FastAPI + MySQL + Machine Learning + Bootstrap 5** platform that helps freshers and experienced job seekers parse resumes, prevent and clean duplicate records, ingest job descriptions (manual, PDF/DOCX, sample seeds, LinkedIn, and Naukri via Apify), compute weighted job compatibility scores, analyze evidence-based skill gaps, optimize resumes honestly, practice interviews, and track job applications.

---

## Architecture Overview

```mermaid
flowchart TD
    UI["SaaS Dashboard (/dashboard)<br/>Jinja2 • Bootstrap 5 • Chart.js • app.js"] --> API
    Docs["Swagger / OpenAPI (/docs)"] --> API

    subgraph API["FastAPI Gateway (main.py & api/*.py)"]
        R1["/resume(s)"]
        R2["/jobs"]
        R3["/apify"]
        R4["/matching"]
        R5["/recommendations"]
        R6["/interview"]
        R7["/applications"]
    end

    API --> SVC["Domain Services & ML Engines<br/>(services/*.py, ml/*.py)"]
    SVC --> GROQ["Groq Chat API<br/>(Llama / Qwen / GPT-OSS)"]
    SVC --> APIFY["Apify Scrapers<br/>LinkedIn & Naukri"]
    SVC --> DB[("MySQL Database<br/>8 InnoDB Tables")]
```

---

## Screenshots & UI Walkthrough

### 1. Dashboard Overview (`/dashboard`)
Displays live KPI cards (`Resumes`, `Total Jobs`, `Matching Jobs`, `Avg Match`, `Applications`, `Interviews`), top job compatibility recommendations with direct **Apply** links and one-click **Gap** inspection, an interactive **Application Pipeline** doughnut chart (Chart.js), and a **Skill Gap Snapshot** for the highest-matching role.

![Dashboard Overview](docs/screenshots/01-dashboard-overview.png)

### 2. Resumes & Honest AI Optimizer
Supports `.pdf` and `.docx` uploads (including DOCX tables) with SHA-256 deduplication, shows the extracted **Active Resume Profile** (skills, degrees, experience count), and runs the **AI Resume Optimizer** to compare original vs. improved summaries side-by-side without fabricating skills or experience.

![Resumes and AI Resume Optimizer](docs/screenshots/02-resumes-optimizer.png)

### 3. Jobs, Scraping & Compatibility Matching
Provides buttons to **Paste JD**, **Fetch LinkedIn**, **Fetch Naukri**, load **Sample Jobs**, run **Clean Duplicates** / **Clean >30d**, filter by location/role/experience, rank all stored jobs with weighted compatibility bars, open direct **Apply** links to the original job posting, and expand the full job list with **Load 20 More** / **More (Show All)**.

![Jobs and Compatibility Matching](docs/screenshots/03-jobs-matching.png)

### 4. 5-Day Fetch Cooldown Protection
Tracks recent LinkedIn and Naukri job imports across MySQL and the browser and displays a cooldown popup whenever a source is clicked again within 5 days, showing remaining days and the exact unlock time.

![5-Day Fetch Cooldown Popup](docs/screenshots/07-fetch-cooldown-popup.png)

### 5. Interview Preparation & Answer Evaluation
Generates tailored **Technical** and **HR** interview questions (from Groq LLM or local fallback templates) for a role or target job, includes expandable sample answers, and lets candidates submit practice responses for `0–100` scoring and feedback.

![Interview Preparation](docs/screenshots/04-interview-prep.png)

### 6. Applications & Saved Jobs Tracker
Lets candidates log and update job applications across `applied`, `shortlisted`, `interview`, `offer`, and `rejected` stages while keeping bookmarked jobs and direct **Apply** links accessible alongside the tracker.

![Applications and Saved Jobs](docs/screenshots/05-applications-saved.png)

### 7. Interactive Swagger / OpenAPI Docs (`/docs`)
Auto-generated OpenAPI 3.1 documentation covering all 37 REST endpoints across `Resumes`, `Jobs`, `Apify`, `Matching`, `Recommendations`, `Interview Preparation`, and `Applications`.

![Swagger API Docs](docs/screenshots/06-swagger-api-docs.png)

---

## Tech Stack

- **Backend & API:** Python, FastAPI, Uvicorn, Pydantic v2, `python-multipart`
- **Database:** MySQL (`mysql-connector-python`, parameterized SQL, `LONGTEXT` JSON serialization, `ON DUPLICATE KEY UPDATE` upserts)
- **Document Processing:** PyMuPDF (`pymupdf`), `python-docx` (paragraphs + DOCX tables), Regex
- **ML & NLP:**
  - `scikit-learn` (`TfidfVectorizer` + Cosine Similarity)
  - `sentence-transformers` (`all-MiniLM-L6-v2` with `@lru_cache(maxsize=256)` and background thread preloading)
  - Automatic `tfidf_fallback` when offline or when `DISABLE_SENTENCE_TRANSFORMERS=1`
- **External Integrations (Optional):**
  - **Groq API** (tries `GROQ_MODEL`, falling back across `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `llama-3.3-70b-versatile`, with deterministic local fallbacks when unconfigured)
  - **Apify Scrapers:** LinkedIn Jobs (`hKByXkMQaC5Qt9UMN`) & Naukri Jobs India (`U5tcRMY1heBYd1FYF`)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Bootstrap 5.3, Bootstrap Icons, Chart.js 4.4, Jinja2, custom SVG logo & favicon (`frontend/static/img/logo.svg`)

---

## Project Structure

```text
AI_Job_Intelligence/
├── main.py                      # FastAPI app, lifespan startup, static/Jinja2 mounts, dashboard routes
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment variable template
├── api/
│   ├── resume.py                # Upload, list/get/delete resumes, AI resume optimization
│   ├── jobs.py                  # Paste/upload/seed JDs, skill/location/title filters, duplicate & expiry cleanup
│   ├── apify.py                 # Apify LinkedIn & Naukri job fetching + status endpoints
│   ├── matching.py              # Single match, rank-all, match history, and skill-gap analysis
│   ├── recommendations.py       # Filtered job recommendations & saved-job bookmarks
│   ├── interview.py             # Technical/HR interview question generation & answer evaluation
│   └── applications.py          # Job application CRUD & pipeline status statistics
├── schemas/                     # Pydantic request & response validation models
├── database/
│   ├── db.py                    # MySQL connection helper, 8-table DDL, migration & 30-day cleanup event
│   └── crud.py                  # Parameterized SQL CRUD, hash deduplication, batch upserts, KPI queries
├── services/
│   ├── resume_parser.py         # PDF/DOCX extraction (<=10 MB, includes DOCX tables, rejects scanned PDFs)
│   ├── resume_analyzer.py       # Section heading detection & missing-info audit
│   ├── profile_extractor.py     # Degree/year & date-range experience extraction
│   ├── skill_extractor.py       # Word-boundary skill extraction across 36 curated technical skills
│   ├── duplicate_detector.py    # Whitespace/case normalization + SHA-256 content hashing
│   ├── jd_parser.py             # Required/preferred skill split, experience, education, salary & location parser
│   ├── job_collector.py         # Apify LinkedIn & Naukri input builders, HTTP client & normalizers
│   ├── job_matcher.py           # Weighted compatibility scoring engine
│   ├── skill_gap.py             # Evidence-based skill levels + learning roadmaps
│   ├── resume_optimizer.py      # Anti-fabrication resume optimizer + local fallback
│   ├── interview_generator.py   # Technical/HR question generator & 0–100 answer rubric evaluator
│   └── llm_client.py            # Groq chat/JSON client with multi-model fallback
├── ml/
│   ├── preprocessing.py         # URL/email stripping & token cleaning (preserves C++ / C#)
│   ├── semantic_matching.py     # Thread-safe Sentence Transformer + TF-IDF cosine similarity
│   └── recommendation.py        # Location, role, and max-experience job filter & ranker
├── data/
│   ├── sample_jobs.json         # 5 starter sample job descriptions
│   └── skills_dataset.json      # Step-by-step roadmaps, projects & resources for missing skills
├── frontend/
│   ├── templates/dashboard.html # 5-pane responsive SaaS dashboard + modals
│   └── static/                  # css/style.css, js/app.js, img/logo.svg
└── tests/                       # 8 unittest modules (25 automated unit & TestClient tests)
```

---

## Core Modules & How They Work

### 1. Resume Intelligence & Duplicate Detection
- **Supported Formats:** `.pdf` and `.docx` up to **10 MB**. Rejects empty files and image-only scanned PDFs with clear `400` errors.
- **DOCX Table Support:** Extracts both paragraph text and table cells (`" | "` separated) so multi-column/table resume templates aren't missed.
- **Structured Extraction:** Splits sections (`summary`, `skills`, `education`, `experience`, `projects`, `certifications`), extracts degrees & graduation years, parses month-year work/internship spans without cross-section education pollution, and flags missing contact/profile items (`email`, `phone_number`, `technical_skills`, `education`, `experience`, `projects`).
- **SHA-256 Deduplication:** Normalizes whitespace and casing to generate `content_hash`. Re-uploading an identical resume under a different filename returns the existing `resume_id` (`is_duplicate: true`).

### 2. Job Description Ingestion, Apify Scraping & Duplicate Removal
- **Five Ingestion Channels:** Paste JD text (`POST /jobs`), upload PDF/DOCX (`POST /jobs/upload`), seed 5 sample roles (`POST /jobs/seed-samples`), fetch LinkedIn jobs (`POST /apify/fetch-jobs`, actor `hKByXkMQaC5Qt9UMN`), or fetch Naukri India jobs (`POST /apify/fetch-naukri-jobs`, actor `U5tcRMY1heBYd1FYF`).
- **Required vs. Preferred Parsing:** Splits JD sections under `Required Skills` / `Must Have` vs. `Preferred` / `Nice to Have`, parses experience bounds (`1-3 years`, `3+ years`, `Fresher`), education degrees, salary (`LPA` / `$`), and `Remote` / `Hybrid` locations.
- **Tracking-URL Deduplication:** `save_job()` strips volatile `Source URL:` lines (e.g., LinkedIn `refId=` tracking tokens) before hashing `title|company|canonical_text`.
- **Bulk Duplicate Cleanup (`DELETE /jobs/cleanup-duplicates`):** Scans existing rows, groups duplicates by normalized `(title, company, location)` (when company is non-empty) or canonical hash, keeps the oldest record, migrates `saved_jobs`, `applications`, and `interview_questions` references, and deletes redundant rows.
- **30-Day Retention:** Automatically removes `apify_linkedin` and `apify_naukri` jobs older than 30 days on server startup, during Apify fetches, and via `DELETE /jobs/cleanup-expired`.

### 3. AI Job Matching & Recommendations
Calculates an estimated compatibility score (`0–100`):

```text
Final Score = (0.5 × Skill Match) + (0.3 × Semantic Similarity) + (0.2 × Experience Match)
```
*(Custom weights passed to `/matching/match` or `/matching/rank/{resume_id}` are automatically normalized to sum to `1.0`. Disclaimer: this is an estimated compatibility score, not an actual employer ATS score.)*

- **Skill Score:** `80%` weight on required skills + `20%` weight on preferred skills (or `100%` on whichever list is present).
- **Semantic Score:** Average of **TF-IDF cosine similarity** and **`all-MiniLM-L6-v2` embedding cosine similarity** (falling back to TF-IDF if the model is disabled or still warming up).
- **Experience & Education:** Compares summed internship/work months against `min_experience_years` and checks bachelor/master degree alignment.
- **Recommendations (`/recommendations/{resume_id}`):** Filters by `location`, `role`, `max_experience`, and `min_score`, marks bookmarked jobs (`saved_jobs`), and returns the top-K matches.

### 4. Evidence-Based Skill Gap & Honest Resume Optimizer
- **Evidence-Based Proficiency (`services/skill_gap.py`):** Rather than blindly trusting a skills list, each skill is classified using section mentions:
  - **`advanced`:** Mentioned in `experience` AND (`>= 2.0` yrs experience OR `>= 2` project mentions)
  - **`intermediate`:** Mentioned in `experience` OR `>= 2` project mentions
  - **`beginner`:** `1` project mention OR mentioned in `certifications`
  - **`unverified`:** Listed without experience, project, or certification proof
- **Learning Roadmaps:** Maps missing required/preferred skills to structured steps, recommended portfolio projects, and resources from `data/skills_dataset.json`.
- **Honest Resume Optimizer (`POST /resume/optimize`):** Uses Groq (or deterministic local verb cleanup fallback) to rewrite summaries, experience bullets, and projects **without fabricating** skills, titles, companies, degrees, or metrics.

### 5. Interview Preparation, Application Tracker & SaaS Dashboard
- **Interview Prep (`/interview`):** Generates Technical & HR Q&A pairs tailored to a resume and/or target job, stores them in `interview_questions`, and evaluates candidate answers on a `0–100` scale with feedback (via Groq or local keyword-overlap + depth rubric).
- **Application Tracker (`/applications`):** Tracks `applied`, `shortlisted`, `interview`, `offer`, and `rejected` statuses with interview dates and notes.
- **SaaS Dashboard (`/dashboard`):** 5-pane responsive UI (**Overview**, **Resumes & Optimizer**, **Jobs & Matching**, **Interview Prep**, **Applications & Saved**) with 6 live KPI cards, Chart.js doughnut pipeline chart, **More (Show All)** pagination, direct **Apply** links (`apply_url`), a **5-day cooldown popup** on LinkedIn/Naukri fetches, **Clean Duplicates**, and per-job actions.

---

## Database Schema (MySQL)

Initialized automatically on startup via `ensure_all_tables()` in `database/db.py`:

| Table | Purpose | Key Constraints |
| :--- | :--- | :--- |
| `users` | Candidate user metadata (schema-ready) | `UNIQUE (email)` |
| `resumes` | Parsed resume text, skills, education, experience | `UNIQUE/INDEX (content_hash)` |
| `jobs` | Parsed job descriptions & metadata | `UNIQUE (content_hash)` |
| `job_skills` | Normalized required/preferred skills per job | `FK job_id` (`ON DELETE CASCADE`) |
| `resume_job_matches` | Cached compatibility breakdown scores | `UNIQUE (resume_id, job_id)`, `CASCADE` |
| `saved_jobs` | Candidate job bookmarks with optional notes | `UNIQUE (resume_id, job_id)`, `CASCADE` |
| `applications` | Job application pipeline & interview dates | `FK resume_id, job_id` (`SET NULL`) |
| `interview_questions` | Generated Q&A, candidate answers, scores & feedback | `FK resume_id, job_id` (`SET NULL`) |

---

## REST API Endpoints (37 Routes)

<details>
<summary><strong>View all 37 HTTP endpoints across all routers</strong></summary>

| Group | Method | Endpoint | Description |
| :--- | :--- | :--- | :--- |
| **Core & UI** | `GET` | `/` | Health check with dashboard & docs links |
| | `GET` | `/dashboard` | Render SaaS Career Intelligence Dashboard |
| | `GET` | `/dashboard/summary` | Live KPI metrics & application status counts |
| **Resumes** | `POST` | `/resume/upload` | Upload PDF/DOCX, extract profile & detect duplicates |
| | `GET` | `/resumes` | List all stored resumes |
| | `GET` | `/resumes/{resume_id}` | Get single resume details |
| | `DELETE` | `/resumes/{resume_id}` | Delete resume (`CASCADE` matches & bookmarks) |
| | `POST` | `/resume/optimize` | Honest summary/bullet optimization (Groq or fallback) |
| **Jobs** | `POST` | `/jobs` | Parse & save pasted job description |
| | `POST` | `/jobs/upload` | Upload PDF/DOCX job description |
| | `POST` | `/jobs/seed-samples` | Seed 5 sample jobs from `data/sample_jobs.json` |
| | `GET` | `/jobs` | List jobs with `location`, `title`, and `skill` filters |
| | `DELETE` | `/jobs/cleanup-expired` | Delete fetched LinkedIn/Naukri jobs older than `days` |
| | `DELETE` | `/jobs/cleanup-duplicates` | Deduplicate stored jobs & migrate bookmarks/applications |
| | `GET` | `/jobs/fetch-cooldown` | Check 5-day fetch cooldown status for LinkedIn & Naukri |
| | `GET` | `/jobs/{job_id}` | Get single job record |
| | `DELETE` | `/jobs/{job_id}` | Delete single job record |
| **Apify** | `GET` | `/apify/status` | Check `APIFY_API_TOKEN` config & LinkedIn/Naukri actor IDs |
| | `POST` | `/apify/fetch-jobs` | Fetch LinkedIn jobs (`hKByXkMQaC5Qt9UMN`) & save |
| | `POST` | `/apify/fetch-naukri-jobs` | Fetch Naukri jobs (`U5tcRMY1heBYd1FYF`) & save |
| **Matching** | `POST` | `/matching/match` | Score & upsert one resume-job pair |
| | `POST` | `/matching/rank/{resume_id}` | Score & rank resume against all stored jobs |
| | `GET` | `/matching/resume/{resume_id}` | Get saved match history for a resume |
| | `GET` | `/matching/skill-gap/{resume_id}/{job_id}` | Evidence-based skill levels + learning roadmap |
| **Recommendations** | `GET` | `/recommendations/{resume_id}` | Top-K filtered job recommendations |
| | `POST` | `/recommendations/save` | Bookmark a job for a resume |
| | `GET` | `/recommendations/saved/{resume_id}` | List saved jobs for a resume |
| | `DELETE` | `/recommendations/saved/{resume_id}/{job_id}` | Remove a saved job bookmark |
| **Interview** | `POST` | `/interview/generate` | Generate technical & HR questions |
| | `POST` | `/interview/evaluate` | Score & give feedback on candidate answer (`0–100`) |
| | `GET` | `/interview/questions` | List saved questions (`resume_id` / `job_id` filters) |
| | `DELETE` | `/interview/questions/{question_id}` | Delete saved interview question |
| **Applications** | `POST` | `/applications` | Track a new job application |
| | `GET` | `/applications/stats` | Aggregate application counts by status |
| | `GET` | `/applications` | List applications (optional `status` filter) |
| | `PATCH` | `/applications/{app_id}` | Update status, interview date, or notes |
| | `DELETE` | `/applications/{app_id}` | Delete tracked application |

</details>

---

## Setup & Installation

### 1. Clone & Create Virtual Environment
```bash
git clone https://github.com/harsha81/AI_Job_Intelligence.git
cd AI_Job_Intelligence
python -m venv .venv
```

Activate the environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux:** `source .venv/bin/activate`

Install dependencies:
```bash
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and update your credentials:

| Variable | Required | Default / Example | Purpose |
| :--- | :--- | :--- | :--- |
| `DB_HOST` | Yes | `127.0.0.1` | MySQL host (`localhost` auto-maps to `127.0.0.1`) |
| `DB_PORT` | No | `3306` | MySQL port |
| `DB_USER` | Yes | `root` | MySQL username |
| `DB_PASSWORD` | Yes | `your_mysql_password` | MySQL password |
| `DB_NAME` | Yes | `ai_job_intelligence` | Target MySQL database (create empty schema first) |
| `GROQ_API_KEY` | No | `your_groq_api_key` | Enables Groq LLM optimization & interview Q&A |
| `GROQ_MODEL` | No | `openai/gpt-oss-20b` | Preferred Groq model before fallback list |
| `APIFY_API_TOKEN` | No | `your_apify_api_token` | Enables LinkedIn & Naukri Apify job scraping |
| `DISABLE_SENTENCE_TRANSFORMERS` | No | `0` | Set `1` to skip transformer load and use TF-IDF only |

### 3. Run the Application
```bash
uvicorn main:app --reload
```
Open in your browser:
- **Dashboard UI:** `http://127.0.0.1:8000/dashboard`
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`

---

## Running Tests

The repository includes **8 `unittest` test modules** (25 tests) covering parsing, SHA-256 deduplication, job cleanup, `apply_url` extraction & cooldown checks, mocked Apify LinkedIn & Naukri scraping, weighted matching, recommendations, skill gaps, resume optimization, interview evaluation, application tracking, and dashboard routes:

```bash
python -m unittest discover -s tests -v
```

---

<div align="center">
  <a href="#explore-with-antigravity">
    <img src="docs/img/made-with-antigravity.svg" alt="Made with Antigravity" width="320" />
  </a>
</div>
