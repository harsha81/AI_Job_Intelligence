import json
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from database.crud import (
    delete_expired_fetched_jobs,
    delete_job,
    get_all_jobs,
    get_fetch_cooldown_status,
    get_job_by_id,
    remove_duplicate_jobs,
    save_job,
)
from schemas.job_schema import JobCreateRequest, JobResponse
from services.jd_parser import parse_job_description
from services.resume_parser import validate_and_extract_document

router = APIRouter(prefix="/jobs", tags=["Jobs"])

SAMPLE_JOBS_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_jobs.json"


def _parse_and_save_job(
    text: str,
    source: str,
    title: str | None = None,
    company: str | None = None,
    location: str | None = None,
    salary: str | None = None,
) -> JobResponse:
    """Parse raw JD text, persist it in MySQL, and build a consistent API response."""
    parsed = parse_job_description(
        text,
        title=title,
        company=company,
        location=location,
        salary=salary,
    )
    save_result = save_job(parsed, source=source)
    is_duplicate = save_result["is_duplicate"]

    return JobResponse(
        job_id=save_result["job_id"],
        is_duplicate=is_duplicate,
        message=(
            "Duplicate job description detected. Returning existing job ID."
            if is_duplicate
            else "Job description parsed and saved successfully."
        ),
        title=parsed["title"],
        company=parsed["company"],
        location=parsed["location"],
        salary=parsed["salary"],
        experience_required=parsed["experience_required"],
        min_experience_years=parsed["min_experience_years"],
        max_experience_years=parsed["max_experience_years"],
        education_required=parsed["education_required"],
        required_skills=parsed["required_skills"],
        preferred_skills=parsed["preferred_skills"],
        source=source,
        raw_text=parsed["raw_text"],
    )


@router.post("", response_model=JobResponse)
def create_job_from_text(payload: JobCreateRequest):
    """Parse a pasted job description and store it in MySQL."""
    try:
        return _parse_and_save_job(
            text=payload.description,
            source="text",
            title=payload.title,
            company=payload.company,
            location=payload.location,
            salary=payload.salary,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/upload", response_model=JobResponse)
async def upload_job_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    company: str | None = Form(default=None),
    location: str | None = Form(default=None),
    salary: str | None = Form(default=None),
):
    """Upload a PDF or DOCX job description, extract structured details, and store in MySQL."""
    content = await file.read()

    try:
        text = validate_and_extract_document(file.filename or "", content)
        return _parse_and_save_job(
            text=text,
            source="upload",
            title=title,
            company=company,
            location=location,
            salary=salary,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/seed-samples")
def seed_sample_jobs():
    """Load sample job descriptions from data/sample_jobs.json into MySQL."""
    if not SAMPLE_JOBS_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample jobs dataset not found")

    sample_jobs = json.loads(SAMPLE_JOBS_PATH.read_text(encoding="utf-8"))
    inserted = 0
    duplicates = 0
    job_ids: list[int] = []

    for item in sample_jobs:
        result = _parse_and_save_job(
            text=item["description"],
            source="sample",
            title=item.get("title"),
            company=item.get("company"),
            location=item.get("location"),
            salary=item.get("salary"),
        )
        job_ids.append(result.job_id)
        if result.is_duplicate:
            duplicates += 1
        else:
            inserted += 1

    return {
        "message": "Sample jobs processed.",
        "inserted": inserted,
        "duplicates": duplicates,
        "job_ids": job_ids,
    }


@router.get("")
def list_jobs(
    location: str | None = Query(default=None),
    title: str | None = Query(default=None),
    skill: str | None = Query(default=None),
):
    """List saved jobs with optional location, title, or skill filters."""
    jobs = get_all_jobs(location=location, title=title, skill=skill)
    return {"count": len(jobs), "jobs": jobs}


@router.delete("/cleanup-expired")
def cleanup_expired_jobs(days: int = Query(default=30, ge=1, le=365)):
    """Remove fetched LinkedIn/Naukri jobs older than `days` days (default 30) from MySQL."""
    deleted_count = delete_expired_fetched_jobs(days=days)
    return {
        "deleted_count": deleted_count,
        "retention_days": days,
        "message": f"Removed {deleted_count} fetched job(s) older than {days} days.",
    }


@router.delete("/cleanup-duplicates")
def cleanup_duplicate_jobs():
    """Detect and remove duplicate jobs already stored in MySQL while preserving bookmarks and applications."""
    result = remove_duplicate_jobs()
    return {
        **result,
        "message": f"Removed {result['removed_count']} duplicate job(s). {result['remaining_jobs']} unique job(s) remaining.",
    }


@router.get("/fetch-cooldown")
def job_fetch_cooldown():
    """Return 5-day fetch cooldown status for LinkedIn and Naukri job imports."""
    return get_fetch_cooldown_status(cooldown_days=5)


@router.get("/{job_id}")
def read_job(job_id: int):
    """Fetch a single structured job description by ID."""
    job = get_job_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/{job_id}")
def remove_job(job_id: int):
    """Delete a job description record by ID."""
    deleted = delete_job(job_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"message": f"Job {job_id} deleted successfully"}
