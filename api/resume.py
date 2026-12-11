from fastapi import APIRouter, File, HTTPException, UploadFile

from database.crud import (
    delete_resume,
    get_all_resumes,
    get_job_by_id,
    get_resume_by_id,
    save_resume,
)
from schemas.resume_schema import ResumeOptimizeRequest
from services.profile_extractor import (
    extract_education,
    extract_experience,
    extract_section_items,
)
from services.resume_analyzer import detect_sections, find_missing_resume_info
from services.resume_optimizer import optimize_resume_content
from services.resume_parser import validate_and_extract_document
from services.skill_extractor import extract_skills

router = APIRouter(tags=["Resumes"])


@router.post("/resume/upload")
async def upload_resume(file: UploadFile = File(...)):
    """Upload a PDF/DOCX resume, extract structured profile data, and save without duplicates."""
    filename = file.filename or ""
    content = await file.read()

    try:
        text = validate_and_extract_document(filename, content)

        sections = detect_sections(text)
        skills = extract_skills(text)
        education = extract_education(text, sections)
        experience = extract_experience(text, sections)
        projects = extract_section_items(sections, "projects")
        certifications = extract_section_items(sections, "certifications")
        missing_info = find_missing_resume_info(
            text, sections, skills, education, experience
        )

        save_result = save_resume(filename, text, skills, education, experience)
        is_duplicate = save_result["is_duplicate"]

        return {
            "resume_id": save_result["resume_id"],
            "is_duplicate": is_duplicate,
            "message": (
                "Duplicate resume detected. Returning existing resume ID."
                if is_duplicate
                else "Resume uploaded and analyzed successfully."
            ),
            "filename": filename,
            "existing_filename": save_result["existing_filename"],
            "content_hash": save_result["content_hash"],
            "sections": sections,
            "skills": skills,
            "education": education,
            "experience": experience,
            "projects": projects,
            "certifications": certifications,
            "missing_info": missing_info,
            "extracted_text": text,
        }
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/resumes")
def list_resumes():
    """List all uploaded resumes stored in MySQL."""
    resumes = get_all_resumes()
    return {"count": len(resumes), "resumes": resumes}


@router.get("/resumes/{resume_id}")
def read_resume(resume_id: int):
    """Fetch full details of a single resume by its ID."""
    resume = get_resume_by_id(resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return resume


@router.delete("/resumes/{resume_id}")
def remove_resume(resume_id: int):
    """Delete a resume record by its ID."""
    deleted = delete_resume(resume_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Resume not found")
    return {"message": f"Resume {resume_id} deleted successfully"}


@router.post("/resume/optimize")
def optimize_resume(payload: ResumeOptimizeRequest):
    """Generate honest resume optimization suggestions using Groq Llama (or local fallback)."""
    resume = get_resume_by_id(payload.resume_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    job = None
    if payload.job_id is not None:
        job = get_job_by_id(payload.job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

    return optimize_resume_content(
        resume=resume,
        target_role=payload.target_role,
        job=job,
    )
