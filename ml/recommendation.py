from services.job_matcher import match_resume_to_job


def _matches_filters(
    job: dict,
    location: str | None = None,
    role: str | None = None,
    max_experience: int | None = None,
) -> bool:
    """Check whether a job satisfies optional location, role, and experience filters."""
    if location:
        job_location = (job.get("location") or "").lower()
        if location.strip().lower() not in job_location:
            return False

    if role:
        job_title = (job.get("title") or "").lower()
        if role.strip().lower() not in job_title:
            return False

    if max_experience is not None:
        min_req = job.get("min_experience_years")
        if min_req is not None and min_req > max_experience:
            return False

    return True


def recommend_jobs_for_resume(
    resume: dict,
    jobs: list[dict],
    saved_job_ids: set[int] | None = None,
    location: str | None = None,
    role: str | None = None,
    max_experience: int | None = None,
    min_score: float = 0.0,
    top_k: int = 10,
) -> list[dict]:
    """Filter, score, and rank suitable jobs for a candidate resume."""
    saved_ids = saved_job_ids or set()
    recommendations: list[dict] = []

    for job in jobs:
        if not _matches_filters(job, location=location, role=role, max_experience=max_experience):
            continue

        match = match_resume_to_job(resume, job, allow_model_load=False)
        if match["final_score"] < min_score:
            continue

        matched_skills = match["matched_required_skills"] + match["matched_preferred_skills"]
        missing_skills = match["missing_required_skills"] + match["missing_preferred_skills"]

        recommendations.append(
            {
                "job_id": job["id"],
                "title": job["title"],
                "company": job.get("company"),
                "location": job.get("location"),
                "apply_url": job.get("apply_url"),
                "salary": job.get("salary"),
                "experience_required": job.get("experience_required"),
                "min_experience_years": job.get("min_experience_years"),
                "max_experience_years": job.get("max_experience_years"),
                "final_score": match["final_score"],
                "skill_score": match["skill_score"],
                "semantic_score": match["semantic_score"],
                "experience_score": match["experience_score"],
                "matched_skills": matched_skills,
                "missing_skills": missing_skills,
                "matched_required_skills": match["matched_required_skills"],
                "missing_required_skills": match["missing_required_skills"],
                "is_saved": job["id"] in saved_ids,
            }
        )

    recommendations.sort(
        key=lambda item: (item["final_score"], item["skill_score"]),
        reverse=True,
    )
    return recommendations[:top_k]
