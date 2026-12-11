from fastapi import APIRouter, HTTPException, Query

from database.crud import (
    create_application,
    delete_application,
    get_application_stats,
    get_applications,
    get_job_by_id,
    get_resume_by_id,
    update_application,
)
from schemas.application_schema import (
    ApplicationCreateRequest,
    ApplicationStatus,
    ApplicationUpdateRequest,
)

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post("")
def add_application(payload: ApplicationCreateRequest):
    """Track a new job application in MySQL."""
    if payload.resume_id is not None and not get_resume_by_id(payload.resume_id):
        raise HTTPException(status_code=404, detail="Resume not found")
    if payload.job_id is not None and not get_job_by_id(payload.job_id):
        raise HTTPException(status_code=404, detail="Job not found")

    app_id = create_application(
        company=payload.company.strip(),
        job_title=payload.job_title.strip(),
        status=payload.status,
        applied_date=payload.applied_date.isoformat(),
        resume_id=payload.resume_id,
        job_id=payload.job_id,
        interview_date=payload.interview_date.strftime("%Y-%m-%d %H:%M:%S")
        if payload.interview_date
        else None,
        notes=payload.notes,
    )
    return {
        "application_id": app_id,
        "message": "Application tracked successfully.",
    }


@router.get("/stats")
def application_statistics():
    """Return application counts grouped by status."""
    return get_application_stats()


@router.get("")
def list_applications(status: ApplicationStatus | None = Query(default=None)):
    """List tracked job applications with an optional status filter."""
    apps = get_applications(status=status)
    return {"count": len(apps), "applications": apps}


@router.patch("/{app_id}")
def modify_application(app_id: int, payload: ApplicationUpdateRequest):
    """Update status, interview schedule, or notes for an application."""
    updated = update_application(
        app_id=app_id,
        status=payload.status,
        interview_date=payload.interview_date.strftime("%Y-%m-%d %H:%M:%S")
        if payload.interview_date
        else None,
        notes=payload.notes,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Application not found")
    return updated


@router.delete("/{app_id}")
def remove_application(app_id: int):
    """Delete a tracked job application."""
    if not delete_application(app_id):
        raise HTTPException(status_code=404, detail="Application not found")
    return {"message": f"Application {app_id} deleted successfully"}
