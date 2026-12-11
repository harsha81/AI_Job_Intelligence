from pydantic import BaseModel, Field


class JobCreateRequest(BaseModel):
    description: str = Field(..., min_length=10, description="Full job description text")
    title: str | None = Field(default=None, description="Optional job title override")
    company: str | None = Field(default=None, description="Optional company name override")
    location: str | None = Field(default=None, description="Optional job location override")
    salary: str | None = Field(default=None, description="Optional salary/CTC override")


class JobResponse(BaseModel):
    job_id: int
    is_duplicate: bool = False
    message: str
    title: str
    company: str | None = None
    location: str | None = None
    salary: str | None = None
    experience_required: str | None = None
    min_experience_years: int | None = None
    max_experience_years: int | None = None
    education_required: list[str]
    required_skills: list[str]
    preferred_skills: list[str]
    source: str
    raw_text: str


class SaveJobRequest(BaseModel):
    resume_id: int
    job_id: int
    notes: str | None = Field(default=None, max_length=255)
