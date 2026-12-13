from datetime import datetime, timedelta
import json
import math
import re
import mysql.connector

from database.db import db_cursor
from services.duplicate_detector import generate_content_hash


def _parse_json_field(raw_value: str | None, default):
    """Safely deserialize a LONGTEXT JSON field."""
    if not raw_value:
        return default
    try:
        return json.loads(raw_value)
    except json.JSONDecodeError:
        return default


def _clip(value: str | None, limit: int = 255) -> str | None:
    """Safely clip optional string fields to fit VARCHAR column limits."""
    return None if value is None else value[:limit]


def _serialize_dates(row: dict, fields: tuple[str, ...]) -> dict:
    """Convert MySQL date/datetime objects in a row dict to ISO strings."""
    for field in fields:
        if row.get(field) is not None:
            row[field] = row[field].isoformat()
    return row


# --- Resumes ---

def save_resume(
    filename: str,
    text: str,
    skills: list[str],
    education: list[dict],
    experience: list[dict],
) -> dict:
    """Save a resume to MySQL or return the existing ID if a duplicate hash exists."""
    content_hash = generate_content_hash(text)

    with db_cursor() as (conn, cursor):
        cursor.execute(
            "SELECT id, filename FROM resumes WHERE content_hash = %s LIMIT 1",
            (content_hash,),
        )
        existing = cursor.fetchone()
        if existing:
            return {
                "resume_id": existing[0],
                "is_duplicate": True,
                "existing_filename": existing[1],
                "content_hash": content_hash,
            }

        try:
            cursor.execute(
                """
                INSERT INTO resumes
                (filename, extracted_text, skills, education, experience, content_hash)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    filename,
                    text,
                    json.dumps(skills),
                    json.dumps(education),
                    json.dumps(experience),
                    content_hash,
                ),
            )
            conn.commit()
        except mysql.connector.IntegrityError:
            conn.rollback()
            cursor.execute(
                "SELECT id, filename FROM resumes WHERE content_hash = %s LIMIT 1",
                (content_hash,),
            )
            existing_row = cursor.fetchone()
            if existing_row:
                return {
                    "resume_id": existing_row[0],
                    "is_duplicate": True,
                    "existing_filename": existing_row[1],
                    "content_hash": content_hash,
                }
            raise

        return {
            "resume_id": cursor.lastrowid,
            "is_duplicate": False,
            "existing_filename": None,
            "content_hash": content_hash,
        }


def _deserialize_resume_row(row: dict) -> dict:
    row["skills"] = _parse_json_field(row.get("skills"), [])
    row["education"] = _parse_json_field(row.get("education"), [])
    row["experience"] = _parse_json_field(row.get("experience"), [])
    return _serialize_dates(row, ("created_at",))


def get_resume_by_id(resume_id: int) -> dict | None:
    """Fetch a single resume record by ID with JSON fields deserialized."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute(
            """
            SELECT id, filename, extracted_text, skills, education,
                   experience, content_hash, applicable_categories, created_at
            FROM resumes WHERE id = %s
            """,
            (resume_id,),
        )
        row = cursor.fetchone()
        return _deserialize_resume_row(row) if row else None


def get_all_resumes() -> list[dict]:
    """Return summary records for all stored resumes, newest first."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute(
            """
            SELECT id, filename, skills, education, experience, content_hash, created_at
            FROM resumes ORDER BY id DESC
            """
        )
        return [_deserialize_resume_row(row) for row in cursor.fetchall()]


def delete_resume(resume_id: int) -> bool:
    """Delete a resume by ID."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute("DELETE FROM resumes WHERE id = %s", (resume_id,))
        return cursor.rowcount > 0


# --- Jobs ---

def extract_source_url(raw_text: str | None) -> str | None:
    """Extract a valid http(s) job application URL from a stored job's raw text."""
    if not raw_text:
        return None
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("source url:"):
            url = stripped.split(":", 1)[1].strip()
            if url.startswith(("http://", "https://")):
                return url
    match = re.search(r"https?://[^\s<>)\"']+", raw_text)
    return match.group(0).rstrip(".,;:") if match else None


def _deserialize_job_row(row: dict) -> dict:
    row["education_required"] = _parse_json_field(row.get("education_required"), [])
    row["required_skills"] = _parse_json_field(row.get("required_skills"), [])
    row["preferred_skills"] = _parse_json_field(row.get("preferred_skills"), [])
    row["apply_url"] = extract_source_url(row.get("raw_text"))
    return _serialize_dates(row, ("created_at",))


def _normalize_job_text_for_hash(raw_text: str) -> str:
    """Strip volatile Source URL tracking lines before hashing a job description."""
    lines = [
        line for line in raw_text.splitlines()
        if not line.strip().lower().startswith("source url:")
    ]
    return "\n".join(lines).strip()


def save_job(parsed_job: dict, source: str = "text") -> dict:
    """Save a parsed job description and its skills to MySQL, avoiding exact duplicates."""
    canonical_text = _normalize_job_text_for_hash(parsed_job["raw_text"])
    hash_input = f"{parsed_job['title']}|{parsed_job.get('company') or ''}|{canonical_text}"
    content_hash = generate_content_hash(hash_input)

    with db_cursor(commit=True) as (_, cursor):
        cursor.execute("SELECT id FROM jobs WHERE content_hash = %s LIMIT 1", (content_hash,))
        existing = cursor.fetchone()
        if existing:
            return {"job_id": existing[0], "is_duplicate": True}

        cursor.execute(
            """
            INSERT INTO jobs (
                title, company, location, salary,
                experience_required, min_experience_years, max_experience_years,
                education_required, required_skills, preferred_skills,
                raw_text, source, content_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                _clip(parsed_job["title"], 255),
                _clip(parsed_job.get("company"), 255),
                _clip(parsed_job.get("location"), 255),
                _clip(parsed_job.get("salary"), 255),
                _clip(parsed_job.get("experience_required"), 255),
                parsed_job.get("min_experience_years"),
                parsed_job.get("max_experience_years"),
                json.dumps(parsed_job.get("education_required", [])),
                json.dumps(parsed_job.get("required_skills", [])),
                json.dumps(parsed_job.get("preferred_skills", [])),
                parsed_job["raw_text"],
                _clip(source, 50),
                content_hash,
            ),
        )
        job_id = cursor.lastrowid

        skill_rows = [
            (job_id, skill, "required") for skill in parsed_job.get("required_skills", [])
        ] + [
            (job_id, skill, "preferred") for skill in parsed_job.get("preferred_skills", [])
        ]
        if skill_rows:
            cursor.executemany(
                "INSERT INTO job_skills (job_id, skill_name, requirement_type) VALUES (%s, %s, %s)",
                skill_rows,
            )

        return {"job_id": job_id, "is_duplicate": False}


def get_job_by_id(job_id: int) -> dict | None:
    """Fetch a single job record by ID."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute("SELECT * FROM jobs WHERE id = %s", (job_id,))
        row = cursor.fetchone()
        return _deserialize_job_row(row) if row else None


def get_all_jobs(
    location: str | None = None,
    title: str | None = None,
    skill: str | None = None,
) -> list[dict]:
    """List saved jobs with optional location, title, and skill filters."""
    with db_cursor(dictionary=True) as (_, cursor):
        query = "SELECT DISTINCT j.* FROM jobs j"
        params: list = []
        conditions: list[str] = []

        if skill:
            query += " INNER JOIN job_skills js ON j.id = js.job_id"
            conditions.append("js.skill_name = %s")
            params.append(skill.strip().lower())
        if location:
            conditions.append("LOWER(j.location) LIKE %s")
            params.append(f"%{location.strip().lower()}%")
        if title:
            conditions.append("LOWER(j.title) LIKE %s")
            params.append(f"%{title.strip().lower()}%")

        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY j.id DESC"

        cursor.execute(query, tuple(params))
        return [_deserialize_job_row(row) for row in cursor.fetchall()]


def delete_job(job_id: int) -> bool:
    """Delete a job by ID (cascades to job_skills)."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute("DELETE FROM jobs WHERE id = %s", (job_id,))
        return cursor.rowcount > 0


def get_fetch_cooldown_status(cooldown_days: int = 5) -> dict:
    """Return 5-day fetch cooldown status for LinkedIn and Naukri job imports."""
    source_map = {
        "apify_linkedin": "linkedin",
        "apify_naukri": "naukri",
    }
    latest_by_provider: dict[str, datetime | None] = {"linkedin": None, "naukri": None}

    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute(
            """
            SELECT source, MAX(created_at) AS last_fetched_at
            FROM jobs
            WHERE source IN ('apify_linkedin', 'apify_naukri')
            GROUP BY source
            """
        )
        for row in cursor.fetchall():
            key = source_map.get(row.get("source"))
            if key and row.get("last_fetched_at"):
                latest_by_provider[key] = row["last_fetched_at"]

    now = datetime.now()
    result: dict = {"cooldown_days": cooldown_days}
    for provider, last_dt in latest_by_provider.items():
        if not last_dt:
            result[provider] = {
                "in_cooldown": False,
                "cooldown_days": cooldown_days,
                "last_fetched_at": None,
                "cooldown_ends_at": None,
                "remaining_seconds": 0,
                "remaining_days": 0,
            }
            continue

        ends_at = last_dt + timedelta(days=cooldown_days)
        remaining_seconds = max(0, int((ends_at - now).total_seconds()))
        in_cooldown = remaining_seconds > 0
        remaining_days = math.ceil(remaining_seconds / 86400) if in_cooldown else 0
        result[provider] = {
            "in_cooldown": in_cooldown,
            "cooldown_days": cooldown_days,
            "last_fetched_at": last_dt.isoformat(),
            "cooldown_ends_at": ends_at.isoformat(),
            "remaining_seconds": remaining_seconds,
            "remaining_days": remaining_days,
        }

    return result


def delete_expired_fetched_jobs(days: int = 30) -> int:
    """Delete fetched LinkedIn and Naukri jobs older than `days` days from MySQL."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(
            """
            DELETE FROM jobs
            WHERE source IN ('apify_linkedin', 'apify_naukri')
              AND created_at < DATE_SUB(NOW(), INTERVAL %s DAY)
            """,
            (days,),
        )
        return cursor.rowcount


def remove_duplicate_jobs() -> dict:
    """
    Find and remove duplicate jobs already stored in MySQL.
    Duplicates are detected by normalized (title, company, location) when company is present,
    or by canonical content hash (ignoring volatile Source URL tracking parameters).
    Keeps the oldest row (lowest id) and migrates saved_jobs, applications, and interview_questions.
    """
    with db_cursor(dictionary=True, commit=True) as (_, cursor):
        cursor.execute(
            """
            SELECT id, title, company, location, raw_text
            FROM jobs
            ORDER BY id ASC
            """
        )
        rows = cursor.fetchall()

        seen_by_meta: dict[tuple[str, str, str], int] = {}
        seen_by_hash: dict[str, int] = {}
        duplicates_to_remove: list[tuple[int, int]] = []  # (dup_id, keep_id)

        for row in rows:
            job_id = int(row["id"])
            norm_title = " ".join((row.get("title") or "").split()).casefold()
            norm_company = " ".join((row.get("company") or "").split()).casefold()
            norm_location = " ".join((row.get("location") or "").split()).casefold()
            canonical_text = _normalize_job_text_for_hash(row.get("raw_text") or "")
            canonical_hash = generate_content_hash(
                f"{row.get('title') or ''}|{row.get('company') or ''}|{canonical_text}"
            )

            keep_id: int | None = None
            meta_key = (norm_title, norm_company, norm_location) if norm_company else None
            if meta_key and meta_key in seen_by_meta:
                keep_id = seen_by_meta[meta_key]
            elif canonical_hash in seen_by_hash:
                keep_id = seen_by_hash[canonical_hash]

            if keep_id is not None and keep_id != job_id:
                duplicates_to_remove.append((job_id, keep_id))
            else:
                if meta_key:
                    seen_by_meta[meta_key] = job_id
                seen_by_hash[canonical_hash] = job_id
                # Backfill canonical hash on kept row if it still had a tracking-URL hash
                cursor.execute(
                    "SELECT id FROM jobs WHERE content_hash = %s AND id != %s LIMIT 1",
                    (canonical_hash, job_id),
                )
                if cursor.fetchone() is None:
                    cursor.execute(
                        "UPDATE jobs SET content_hash = %s WHERE id = %s",
                        (canonical_hash, job_id),
                    )

        removed_ids: list[int] = []
        for dup_id, keep_id in duplicates_to_remove:
            # Preserve saved_jobs bookmarks without violating uq_saved_resume_job
            cursor.execute(
                """
                UPDATE IGNORE saved_jobs
                SET job_id = %s
                WHERE job_id = %s
                """,
                (keep_id, dup_id),
            )
            cursor.execute("DELETE FROM saved_jobs WHERE job_id = %s", (dup_id,))

            # Migrate tracked applications and interview questions to the kept job_id
            cursor.execute(
                "UPDATE applications SET job_id = %s WHERE job_id = %s",
                (keep_id, dup_id),
            )
            cursor.execute(
                "UPDATE interview_questions SET job_id = %s WHERE job_id = %s",
                (keep_id, dup_id),
            )

            # Delete duplicate job row (cascades job_skills & duplicate resume_job_matches)
            cursor.execute("DELETE FROM jobs WHERE id = %s", (dup_id,))
            if cursor.rowcount > 0:
                removed_ids.append(dup_id)

        return {
            "scanned_jobs": len(rows),
            "removed_count": len(removed_ids),
            "remaining_jobs": len(rows) - len(removed_ids),
            "removed_job_ids": removed_ids,
        }


# --- Matching ---

MATCH_UPSERT_SQL = """
    INSERT INTO resume_job_matches (
        resume_id, job_id, final_score, skill_score,
        semantic_score, tfidf_score, embedding_score,
        semantic_method, experience_score, education_score,
        matched_skills, missing_skills, weights_used
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        final_score = VALUES(final_score),
        skill_score = VALUES(skill_score),
        semantic_score = VALUES(semantic_score),
        tfidf_score = VALUES(tfidf_score),
        embedding_score = VALUES(embedding_score),
        semantic_method = VALUES(semantic_method),
        experience_score = VALUES(experience_score),
        education_score = VALUES(education_score),
        matched_skills = VALUES(matched_skills),
        missing_skills = VALUES(missing_skills),
        weights_used = VALUES(weights_used),
        created_at = CURRENT_TIMESTAMP
"""


def _match_params(match_result: dict) -> tuple:
    return (
        match_result["resume_id"],
        match_result["job_id"],
        match_result["final_score"],
        match_result["skill_score"],
        match_result["semantic_score"],
        match_result["tfidf_score"],
        match_result["embedding_score"],
        match_result["semantic_method"],
        match_result["experience_score"],
        match_result["education_score"],
        json.dumps({
            "required": match_result.get("matched_required_skills", []),
            "preferred": match_result.get("matched_preferred_skills", []),
        }),
        json.dumps({
            "required": match_result.get("missing_required_skills", []),
            "preferred": match_result.get("missing_preferred_skills", []),
        }),
        json.dumps(match_result["weights_used"]),
    )


def save_match_result(match_result: dict) -> int:
    """Insert or update a single resume-job match score in MySQL and return its row ID."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(MATCH_UPSERT_SQL, _match_params(match_result))
        cursor.execute(
            "SELECT id FROM resume_job_matches WHERE resume_id = %s AND job_id = %s",
            (match_result["resume_id"], match_result["job_id"]),
        )
        row = cursor.fetchone()
        return row[0] if row else cursor.lastrowid


def save_match_results(match_results: list[dict]) -> None:
    """Batch upsert resume-job match scores in a single MySQL transaction."""
    if not match_results:
        return
    with db_cursor(commit=True) as (_, cursor):
        cursor.executemany(MATCH_UPSERT_SQL, [_match_params(m) for m in match_results])


def get_matches_for_resume(resume_id: int) -> list[dict]:
    """Return saved job match results for a resume ordered by final_score descending."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute(
            """
            SELECT m.*, j.title AS job_title, j.company, j.location, j.raw_text,
                   j.experience_required, j.min_experience_years, j.max_experience_years
            FROM resume_job_matches m
            INNER JOIN jobs j ON m.job_id = j.id
            WHERE m.resume_id = %s
            ORDER BY m.final_score DESC, m.id DESC
            """,
            (resume_id,),
        )
        rows = cursor.fetchall()
        for row in rows:
            row["apply_url"] = extract_source_url(row.pop("raw_text", None))
            row["matched_skills"] = _parse_json_field(row.get("matched_skills"), {})
            row["missing_skills"] = _parse_json_field(row.get("missing_skills"), {})
            row["weights_used"] = _parse_json_field(row.get("weights_used"), {})
            _serialize_dates(row, ("created_at",))
        return rows


# --- Saved Jobs ---

def save_job_for_resume(resume_id: int, job_id: int, notes: str | None = None) -> dict:
    """Bookmark a job for a resume without creating duplicate saved_jobs rows."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(
            "SELECT id FROM saved_jobs WHERE resume_id = %s AND job_id = %s LIMIT 1",
            (resume_id, job_id),
        )
        existing = cursor.fetchone()
        if existing:
            return {"saved_id": existing[0], "already_saved": True}

        cursor.execute(
            "INSERT INTO saved_jobs (resume_id, job_id, notes) VALUES (%s, %s, %s)",
            (resume_id, job_id, notes),
        )
        return {"saved_id": cursor.lastrowid, "already_saved": False}


def get_saved_jobs_for_resume(resume_id: int) -> list[dict]:
    """Return all saved jobs for a given resume, newest first."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute(
            """
            SELECT s.id AS saved_id, s.resume_id, s.notes, s.created_at AS saved_at, j.*
            FROM saved_jobs s
            INNER JOIN jobs j ON s.job_id = j.id
            WHERE s.resume_id = %s
            ORDER BY s.id DESC
            """,
            (resume_id,),
        )
        rows = cursor.fetchall()
        for row in rows:
            _deserialize_job_row(row)
            _serialize_dates(row, ("saved_at",))
        return rows


def remove_saved_job(resume_id: int, job_id: int) -> bool:
    """Remove a saved job bookmark for a resume."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(
            "DELETE FROM saved_jobs WHERE resume_id = %s AND job_id = %s",
            (resume_id, job_id),
        )
        return cursor.rowcount > 0


# --- Applications ---

def create_application(
    company: str,
    job_title: str,
    status: str,
    applied_date: str,
    resume_id: int | None = None,
    job_id: int | None = None,
    interview_date: str | None = None,
    notes: str | None = None,
) -> int:
    """Insert a new job application record in MySQL."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(
            """
            INSERT INTO applications
            (resume_id, job_id, company, job_title, status, applied_date, interview_date, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (resume_id, job_id, company, job_title, status, applied_date, interview_date, notes),
        )
        return cursor.lastrowid


def get_applications(status: str | None = None) -> list[dict]:
    """List job applications with optional status filter, newest first."""
    with db_cursor(dictionary=True) as (_, cursor):
        if status:
            cursor.execute(
                "SELECT * FROM applications WHERE status = %s ORDER BY id DESC",
                (status.strip().lower(),),
            )
        else:
            cursor.execute("SELECT * FROM applications ORDER BY id DESC")
        return [
            _serialize_dates(row, ("applied_date", "interview_date", "created_at"))
            for row in cursor.fetchall()
        ]


def update_application(
    app_id: int,
    status: str | None = None,
    interview_date: str | None = None,
    notes: str | None = None,
) -> dict | None:
    """Update application status, interview schedule, or notes."""
    with db_cursor(dictionary=True, commit=True) as (_, cursor):
        updates: list[str] = []
        params: list = []

        if status is not None:
            updates.append("status = %s")
            params.append(status.strip().lower())
        if interview_date is not None:
            updates.append("interview_date = %s")
            params.append(interview_date or None)
        if notes is not None:
            updates.append("notes = %s")
            params.append(notes)

        if updates:
            params.append(app_id)
            cursor.execute(f"UPDATE applications SET {', '.join(updates)} WHERE id = %s", tuple(params))

        cursor.execute("SELECT * FROM applications WHERE id = %s", (app_id,))
        row = cursor.fetchone()
        return _serialize_dates(row, ("applied_date", "interview_date", "created_at")) if row else None


def delete_application(app_id: int) -> bool:
    """Delete an application record by ID."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute("DELETE FROM applications WHERE id = %s", (app_id,))
        return cursor.rowcount > 0


def get_application_stats() -> dict:
    """Aggregate application counts by status for dashboard cards."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute("SELECT status, COUNT(*) AS total FROM applications GROUP BY status")
        counts = {"applied": 0, "shortlisted": 0, "interview": 0, "rejected": 0, "offer": 0}
        total = 0
        for row in cursor.fetchall():
            key = (row["status"] or "").lower()
            count = int(row["total"])
            counts[key] = count
            total += count

        return {
            "total_applications": total,
            "interview_opportunities": counts.get("interview", 0) + counts.get("shortlisted", 0),
            "by_status": counts,
        }


# --- Interview Questions ---

def save_interview_questions(
    questions: list[dict],
    resume_id: int | None = None,
    job_id: int | None = None,
) -> list[dict]:
    """Save generated interview questions and sample answers to MySQL."""
    saved_items: list[dict] = []
    with db_cursor(commit=True) as (_, cursor):
        for item in questions:
            cursor.execute(
                """
                INSERT INTO interview_questions
                (resume_id, job_id, question_type, question, sample_answer)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (resume_id, job_id, item["question_type"], item["question"], item["sample_answer"]),
            )
            saved_items.append({
                "id": cursor.lastrowid,
                "resume_id": resume_id,
                "job_id": job_id,
                "question_type": item["question_type"],
                "question": item["question"],
                "sample_answer": item["sample_answer"],
                "candidate_answer": None,
                "feedback": None,
                "score": None,
            })
    return saved_items


def get_interview_questions(
    resume_id: int | None = None,
    job_id: int | None = None,
) -> list[dict]:
    """List saved interview questions with optional resume_id or job_id filters."""
    with db_cursor(dictionary=True) as (_, cursor):
        conditions: list[str] = []
        params: list = []
        if resume_id is not None:
            conditions.append("resume_id = %s")
            params.append(resume_id)
        if job_id is not None:
            conditions.append("job_id = %s")
            params.append(job_id)

        query = "SELECT * FROM interview_questions"
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY id DESC"

        cursor.execute(query, tuple(params))
        return [_serialize_dates(row, ("created_at",)) for row in cursor.fetchall()]


def get_interview_question_by_id(question_id: int) -> dict | None:
    """Fetch a single interview question by ID."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute("SELECT * FROM interview_questions WHERE id = %s", (question_id,))
        row = cursor.fetchone()
        return _serialize_dates(row, ("created_at",)) if row else None


def update_interview_evaluation(
    question_id: int,
    candidate_answer: str,
    feedback: str,
    score: int,
) -> dict | None:
    """Save candidate answer evaluation feedback and score for a question."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute(
            """
            UPDATE interview_questions
            SET candidate_answer = %s, feedback = %s, score = %s
            WHERE id = %s
            """,
            (candidate_answer, feedback, score, question_id),
        )
    return get_interview_question_by_id(question_id)


def delete_interview_question(question_id: int) -> bool:
    """Delete an interview question by ID."""
    with db_cursor(commit=True) as (_, cursor):
        cursor.execute("DELETE FROM interview_questions WHERE id = %s", (question_id,))
        return cursor.rowcount > 0


# --- Dashboard Summary ---

def get_dashboard_summary() -> dict:
    """Fetch aggregate metrics from MySQL for the frontend dashboard."""
    with db_cursor(dictionary=True) as (_, cursor):
        cursor.execute("SELECT COUNT(*) AS cnt FROM resumes")
        total_resumes = int(cursor.fetchone()["cnt"])

        cursor.execute("SELECT COUNT(*) AS cnt FROM jobs")
        total_jobs = int(cursor.fetchone()["cnt"])

        cursor.execute(
            """
            SELECT
                SUM(CASE WHEN final_score >= 50 THEN 1 ELSE 0 END) AS matching_jobs,
                AVG(final_score) AS avg_score
            FROM resume_job_matches
            """
        )
        match_row = cursor.fetchone()
        matching_jobs = int(match_row["matching_jobs"] or 0)
        avg_score = round(float(match_row["avg_score"] or 0.0), 1)

    app_stats = get_application_stats()
    return {
        "total_resumes": total_resumes,
        "total_jobs": total_jobs,
        "matching_jobs": matching_jobs,
        "avg_compatibility_score": avg_score,
        "applications_submitted": app_stats["total_applications"],
        "interview_opportunities": app_stats["interview_opportunities"],
        "application_status_counts": app_stats["by_status"],
    }
