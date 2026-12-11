from pydantic import BaseModel, Field


class ResumeOptimizeRequest(BaseModel):
    resume_id: int
    job_id: int | None = None
    target_role: str = Field(default="Python Backend Developer", min_length=2, max_length=120)
