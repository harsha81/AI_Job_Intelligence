from fastapi import APIRouter, HTTPException

from database.crud import (
    get_all_jobs,
    get_job_by_id,
    get_matches_for_resume,
    get_resume_by_id,
    save_match_result,
    save_match_results,
)
from schemas.match_schema import MatchRequest, MatchResponse, MatchWeights
from services.job_matcher import SCORE_DISCLAIMER, match_resume_to_job
from services.skill_gap import analyze_skill_gap

router = APIRouter(prefix="/matching", tags=["Matching"])


@router.post("/match", response_model=MatchResponse)
def match_single_job(payload: MatchRequest):
    """Calculate compatibility between a stored resume and a stored job, and save the score."""
    resume = get_resume_by_id(payload.resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    job = get_job_by_id(payload.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    weights_dict = payload.weights.model_dump() if payload.weights else None
    result = match_resume_to_job(resume, job, weights=weights_dict)
    result["match_id"] = save_match_result(result)
    return result


@router.post("/rank/{resume_id}")
def rank_jobs_for_resume(resume_id: int, weights: MatchWeights | None = None):
    """Match a resume against all stored jobs and return them ranked by compatibility score."""
    resume = get_resume_by_id(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    jobs = get_all_jobs()
    if not jobs:
        return {
            "resume_id": resume_id,
            "count": 0,
            "score_disclaimer": SCORE_DISCLAIMER,
            "matches": [],
        }

    weights_dict = weights.model_dump() if weights else None
    matches: list[dict] = []

    for job in jobs:
        matches.append(match_resume_to_job(resume, job, weights=weights_dict))

    save_match_results(matches)
    matches.sort(key=lambda item: item["final_score"], reverse=True)

    return {
        "resume_id": resume_id,
        "count": len(matches),
        "score_disclaimer": SCORE_DISCLAIMER,
        "matches": matches,
    }


@router.get("/resume/{resume_id}")
def list_resume_matches(resume_id: int):
    """Fetch previously saved job compatibility matches for a resume."""
    resume = get_resume_by_id(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    matches = get_matches_for_resume(resume_id)
    return {
        "resume_id": resume_id,
        "count": len(matches),
        "score_disclaimer": SCORE_DISCLAIMER,
        "matches": matches,
    }


@router.get("/skill-gap/{resume_id}/{job_id}")
def get_skill_gap(resume_id: int, job_id: int):
    """Analyze skill gaps, evidence-based skill levels, and a learning roadmap."""
    resume = get_resume_by_id(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    job = get_job_by_id(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    return analyze_skill_gap(resume, job)
