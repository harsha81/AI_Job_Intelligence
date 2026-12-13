from fastapi import APIRouter, HTTPException, Query

from database.crud import (
    get_all_jobs,
    get_job_by_id,
    get_resume_by_id,
    get_saved_jobs_for_resume,
    remove_saved_job,
    save_job_for_resume,
)
from ml.recommendation import recommend_jobs_for_resume
from schemas.job_schema import SaveJobRequest
from services.job_matcher import SCORE_DISCLAIMER

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("/{resume_id}")
def get_job_recommendations(
    resume_id: int,
    location: str | None = Query(default=None),
    role: str | None = Query(default=None),
    max_experience: int | None = Query(default=None, ge=0),
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    top_k: int = Query(default=10, ge=1, le=500),
):
    """Recommend and rank suitable jobs for a resume with optional filters."""
    resume = get_resume_by_id(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    jobs = get_all_jobs()
    saved_rows = get_saved_jobs_for_resume(resume_id)
    saved_ids = {row["id"] for row in saved_rows}

    recommendations = recommend_jobs_for_resume(
        resume=resume,
        jobs=jobs,
        saved_job_ids=saved_ids,
        location=location,
        role=role,
        max_experience=max_experience,
        min_score=min_score,
        top_k=top_k,
    )

    return {
        "resume_id": resume_id,
        "count": len(recommendations),
        "score_disclaimer": SCORE_DISCLAIMER,
        "recommendations": recommendations,
    }


@router.post("/save")
def bookmark_job(payload: SaveJobRequest):
    """Save an interesting job for a candidate resume."""
    if not get_resume_by_id(payload.resume_id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if not get_job_by_id(payload.job_id):
        raise HTTPException(status_code=404, detail="Job not found")

    result = save_job_for_resume(
        resume_id=payload.resume_id,
        job_id=payload.job_id,
        notes=payload.notes,
    )
    return {
        "saved_id": result["saved_id"],
        "already_saved": result["already_saved"],
        "resume_id": payload.resume_id,
        "job_id": payload.job_id,
        "message": (
            "Job is already saved for this resume."
            if result["already_saved"]
            else "Job saved successfully."
        ),
    }


@router.get("/saved/{resume_id}")
def list_saved_jobs(resume_id: int):
    """List all jobs saved by a candidate resume."""
    if not get_resume_by_id(resume_id):
        raise HTTPException(status_code=404, detail="Resume not found")

    saved = get_saved_jobs_for_resume(resume_id)
    return {"resume_id": resume_id, "count": len(saved), "saved_jobs": saved}


@router.delete("/saved/{resume_id}/{job_id}")
def delete_saved_job(resume_id: int, job_id: int):
    """Remove a saved job bookmark."""
    removed = remove_saved_job(resume_id=resume_id, job_id=job_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Saved job not found")
    return {"message": f"Removed saved job {job_id} for resume {resume_id}"}
