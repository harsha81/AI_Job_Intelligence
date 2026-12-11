from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal["applied", "shortlisted", "interview", "rejected", "offer"]


class ApplicationCreateRequest(BaseModel):
    company: str = Field(..., min_length=1, max_length=255)
    job_title: str = Field(..., min_length=1, max_length=255)
    status: ApplicationStatus = "applied"
    applied_date: date = Field(default_factory=date.today)
    resume_id: int | None = None
    job_id: int | None = None
    interview_date: datetime | None = None
    notes: str | None = None


class ApplicationUpdateRequest(BaseModel):
    status: ApplicationStatus | None = None
    interview_date: datetime | None = None
    notes: str | None = None
