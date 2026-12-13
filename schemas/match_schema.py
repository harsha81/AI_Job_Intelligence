from pydantic import BaseModel, Field


class MatchWeights(BaseModel):
    skill: float = Field(default=0.5, ge=0.0, le=1.0)
    semantic: float = Field(default=0.3, ge=0.0, le=1.0)
    experience: float = Field(default=0.2, ge=0.0, le=1.0)


class MatchRequest(BaseModel):
    resume_id: int
    job_id: int
    weights: MatchWeights | None = None


class MatchResponse(BaseModel):
    match_id: int | None = None
    resume_id: int
    job_id: int
    job_title: str
    company: str | None = None
    location: str | None = None
    apply_url: str | None = None
    experience_required: str | None = None
    min_experience_years: int | None = None
    max_experience_years: int | None = None
    final_score: float
    skill_score: float
    semantic_score: float
    tfidf_score: float
    embedding_score: float
    semantic_method: str
    experience_score: float
    education_score: float
    matched_required_skills: list[str]
    missing_required_skills: list[str]
    matched_preferred_skills: list[str]
    missing_preferred_skills: list[str]
    education_matched: list[str]
    weights_used: dict[str, float]
    score_disclaimer: str
