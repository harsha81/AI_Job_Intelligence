from datetime import datetime
import re

from ml.semantic_matching import compute_embedding_similarity, compute_tfidf_similarity

DEFAULT_WEIGHTS = {
    "skill": 0.5,
    "semantic": 0.3,
    "experience": 0.2,
}

SCORE_DISCLAIMER = (
    "Estimated compatibility score calculated from weighted skill, semantic, "
    "and experience signals — not an actual employer ATS score."
)

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4,
    "may": 5, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

BACHELOR_DEGREES = {"b.tech", "btech", "b.sc", "bca", "b.com", "b.e", "bachelor", "bachelor's"}
MASTER_DEGREES = {"mca", "m.tech", "mtech", "m.sc", "mba", "m.com", "master", "master's"}


def _normalize_weights(custom_weights: dict[str, float] | None) -> dict[str, float]:
    """Validate and normalize matching weights so they sum to 1.0."""
    weights = dict(DEFAULT_WEIGHTS)
    if custom_weights:
        for key in ("skill", "semantic", "experience"):
            if key in custom_weights and custom_weights[key] is not None:
                weights[key] = float(custom_weights[key])

    total = sum(weights.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)

    return {key: round(value / total, 4) for key, value in weights.items()}


def calculate_skill_match(
    resume_skills: list[str],
    required_skills: list[str],
    preferred_skills: list[str],
) -> dict:
    """Compare resume skills against job required and preferred skills."""
    candidate_set = {s.lower() for s in resume_skills}
    req_list = [s.lower() for s in required_skills]
    pref_list = [s.lower() for s in preferred_skills]

    matched_req = [s for s in req_list if s in candidate_set]
    missing_req = [s for s in req_list if s not in candidate_set]
    matched_pref = [s for s in pref_list if s in candidate_set]
    missing_pref = [s for s in pref_list if s not in candidate_set]

    if req_list and pref_list:
        req_ratio = len(matched_req) / len(req_list)
        pref_ratio = len(matched_pref) / len(pref_list)
        skill_score = ((0.8 * req_ratio) + (0.2 * pref_ratio)) * 100.0
    elif req_list:
        skill_score = (len(matched_req) / len(req_list)) * 100.0
    elif pref_list:
        skill_score = (len(matched_pref) / len(pref_list)) * 100.0
    else:
        skill_score = 100.0

    return {
        "skill_score": round(skill_score, 2),
        "matched_required_skills": matched_req,
        "missing_required_skills": missing_req,
        "matched_preferred_skills": matched_pref,
        "missing_preferred_skills": missing_pref,
    }


def estimate_experience_years(experience_entries: list[dict]) -> float:
    """Estimate total years of experience from extracted date-range entries."""
    total_months = 0
    now = datetime.now()

    pattern = re.compile(
        r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{4})"
        r"\s*(?:[-–—]|to)\s*"
        r"(Present|Current|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{4}))\b",
        re.IGNORECASE,
    )

    for entry in experience_entries:
        details = entry.get("details", "") if isinstance(entry, dict) else str(entry)
        match = pattern.search(details)
        if not match:
            continue

        start_month = MONTH_MAP[match.group(1)[:3].lower()]
        start_year = int(match.group(2))

        end_token = match.group(3)
        if end_token.lower() in ("present", "current"):
            end_month, end_year = now.month, now.year
        else:
            end_month = MONTH_MAP[end_token[:3].lower()]
            end_year = int(match.group(4))

        months = (end_year - start_year) * 12 + (end_month - start_month) + 1
        if months > 0:
            total_months += months

    return round(total_months / 12.0, 2)


def calculate_experience_match(
    resume_experience: list[dict],
    min_required_years: int | None,
) -> float:
    """Score how well candidate experience meets the job's minimum experience requirement."""
    if min_required_years is None or min_required_years <= 0:
        return 100.0

    candidate_years = estimate_experience_years(resume_experience)
    if candidate_years <= 0:
        return 0.0

    ratio = min(1.0, candidate_years / float(min_required_years))
    return round(ratio * 100.0, 2)


def calculate_education_match(
    resume_education: list[dict],
    education_required: list[str],
) -> tuple[list[str], float]:
    """Check whether the candidate's degrees align with the job's education requirements."""
    if not education_required:
        return [], 100.0

    candidate_degrees = {
        entry.get("degree", "").lower()
        for entry in resume_education
        if isinstance(entry, dict) and entry.get("degree")
    }
    if not candidate_degrees:
        return [], 0.0

    matched: list[str] = []
    for req in education_required:
        req_lower = req.lower()
        if req_lower in candidate_degrees:
            matched.append(req)
        elif req_lower in ("bachelor", "bachelor's") and (candidate_degrees & BACHELOR_DEGREES):
            matched.append(req)
        elif req_lower in ("master", "master's") and (candidate_degrees & MASTER_DEGREES):
            matched.append(req)

    score = 100.0 if matched else 0.0
    return matched, score


def match_resume_to_job(
    resume: dict,
    job: dict,
    weights: dict[str, float] | None = None,
    allow_model_load: bool = True,
) -> dict:
    """Calculate overall compatibility between a parsed resume and a parsed job."""
    resolved_weights = _normalize_weights(weights)

    skill_result = calculate_skill_match(
        resume_skills=resume.get("skills", []),
        required_skills=job.get("required_skills", []),
        preferred_skills=job.get("preferred_skills", []),
    )

    resume_text = resume.get("extracted_text", "")
    job_text = job.get("raw_text", "")

    tfidf_raw = compute_tfidf_similarity(resume_text, job_text)
    embedding_raw, semantic_method = compute_embedding_similarity(
        resume_text, job_text, allow_model_load=allow_model_load
    )

    tfidf_score = round(tfidf_raw * 100.0, 2)
    embedding_score = round(embedding_raw * 100.0, 2)

    if semantic_method == "sentence_transformer":
        semantic_score = round((tfidf_score + embedding_score) / 2.0, 2)
    else:
        semantic_score = tfidf_score

    experience_score = calculate_experience_match(
        resume_experience=resume.get("experience", []),
        min_required_years=job.get("min_experience_years"),
    )
    education_matched, education_score = calculate_education_match(
        resume_education=resume.get("education", []),
        education_required=job.get("education_required", []),
    )

    final_score = round(
        (resolved_weights["skill"] * skill_result["skill_score"])
        + (resolved_weights["semantic"] * semantic_score)
        + (resolved_weights["experience"] * experience_score),
        2,
    )

    return {
        "resume_id": resume["id"],
        "job_id": job["id"],
        "job_title": job["title"],
        "company": job.get("company"),
        "location": job.get("location"),
        "apply_url": job.get("apply_url"),
        "experience_required": job.get("experience_required"),
        "min_experience_years": job.get("min_experience_years"),
        "max_experience_years": job.get("max_experience_years"),
        "final_score": final_score,
        "skill_score": skill_result["skill_score"],
        "semantic_score": semantic_score,
        "tfidf_score": tfidf_score,
        "embedding_score": embedding_score,
        "semantic_method": semantic_method,
        "experience_score": experience_score,
        "education_score": education_score,
        "matched_required_skills": skill_result["matched_required_skills"],
        "missing_required_skills": skill_result["missing_required_skills"],
        "matched_preferred_skills": skill_result["matched_preferred_skills"],
        "missing_preferred_skills": skill_result["missing_preferred_skills"],
        "education_matched": education_matched,
        "weights_used": resolved_weights,
        "score_disclaimer": SCORE_DISCLAIMER,
    }
