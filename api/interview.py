from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from database.crud import (
    delete_interview_question,
    get_interview_question_by_id,
    get_interview_questions,
    get_job_by_id,
    get_resume_by_id,
    save_interview_questions,
    update_interview_evaluation,
)
from services.interview_generator import (
    evaluate_candidate_answer,
    generate_interview_questions,
)

router = APIRouter(prefix="/interview", tags=["Interview Preparation"])


class InterviewGenerateRequest(BaseModel):
    resume_id: int | None = None
    job_id: int | None = None
    role: str = Field(default="Python Backend Developer", min_length=2, max_length=120)
    num_technical: int = Field(default=3, ge=1, le=8)
    num_hr: int = Field(default=2, ge=1, le=5)


class InterviewEvaluateRequest(BaseModel):
    question_id: int
    candidate_answer: str = Field(..., min_length=3)


@router.post("/generate")
def create_interview_questions(payload: InterviewGenerateRequest):
    """Generate technical and HR interview questions and store them in MySQL."""
    skills: list[str] = []
    job_description = ""
    role = payload.role

    if payload.resume_id is not None:
        resume = get_resume_by_id(payload.resume_id)
        if not resume:
            raise HTTPException(status_code=404, detail="Resume not found")
        skills.extend(resume.get("skills", []))

    if payload.job_id is not None:
        job = get_job_by_id(payload.job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        role = job["title"]
        job_description = job.get("raw_text", "")
        skills = [*job.get("required_skills", []), *skills]

    if not skills:
        skills = ["python", "fastapi", "sql", "rest api"]

    # Preserve order while removing duplicates
    unique_skills = list(dict.fromkeys(skills))
    generated, provider = generate_interview_questions(
        role=role,
        skills=unique_skills,
        job_description=job_description,
        num_technical=payload.num_technical,
        num_hr=payload.num_hr,
    )

    saved = save_interview_questions(
        questions=generated,
        resume_id=payload.resume_id,
        job_id=payload.job_id,
    )

    return {
        "provider": provider,
        "role": role,
        "count": len(saved),
        "questions": saved,
    }


@router.post("/evaluate")
def evaluate_answer(payload: InterviewEvaluateRequest):
    """Evaluate a candidate's answer for a stored interview question and save feedback."""
    question_row = get_interview_question_by_id(payload.question_id)
    if not question_row:
        raise HTTPException(status_code=404, detail="Interview question not found")

    try:
        eval_result = evaluate_candidate_answer(
            question=question_row["question"],
            sample_answer=question_row.get("sample_answer") or "",
            candidate_answer=payload.candidate_answer,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    updated = update_interview_evaluation(
        question_id=payload.question_id,
        candidate_answer=payload.candidate_answer.strip(),
        feedback=eval_result["feedback"],
        score=eval_result["score"],
    )
    return {
        "provider": eval_result["provider"],
        "question": updated,
    }


@router.get("/questions")
def list_interview_questions(
    resume_id: int | None = Query(default=None),
    job_id: int | None = Query(default=None),
):
    """List saved interview questions filtered optionally by resume_id or job_id."""
    rows = get_interview_questions(resume_id=resume_id, job_id=job_id)
    return {"count": len(rows), "questions": rows}


@router.delete("/questions/{question_id}")
def remove_interview_question(question_id: int):
    """Delete a saved interview question."""
    if not delete_interview_question(question_id):
        raise HTTPException(status_code=404, detail="Interview question not found")
    return {"message": f"Interview question {question_id} deleted successfully"}
