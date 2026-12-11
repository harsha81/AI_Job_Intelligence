import re

from services.llm_client import call_groq_json

TECHNICAL_TEMPLATES = {
    "python": (
        "Explain the difference between a list and a tuple in Python, and when you would use each in backend code.",
        "Lists are mutable sequences suitable for dynamic collections, while tuples are immutable and slightly faster/safer for fixed data such as coordinates or dict keys.",
    ),
    "fastapi": (
        "How does FastAPI validate incoming request bodies, and why do we use Pydantic schemas?",
        "FastAPI uses Pydantic models to validate data types, constraints, and required fields automatically, returning clear HTTP 422 errors for invalid payloads and generating OpenAPI docs.",
    ),
    "sql": (
        "What is the difference between INNER JOIN and LEFT JOIN in SQL, and how do indexes speed up queries?",
        "INNER JOIN returns only matching rows from both tables, whereas LEFT JOIN returns all rows from the left table plus matches from the right. Indexes build quick lookup structures so queries avoid full table scans.",
    ),
    "mysql": (
        "Why should you use parameterized queries instead of string formatting when querying MySQL in Python?",
        "Parameterized queries separate SQL structure from user input, preventing SQL injection attacks and allowing the database to handle escaping safely.",
    ),
    "rest api": (
        "What HTTP status codes would you return for creating a resource, missing input validation, and a missing record?",
        "Return 201 Created (or 200 OK) on creation, 400 Bad Request or 422 Unprocessable Entity for validation errors, and 404 Not Found when a record does not exist.",
    ),
    "rag": (
        "Walk through the steps of a Retrieval-Augmented Generation (RAG) pipeline and how you prevent hallucinations.",
        "Chunk documents, create embeddings, store vectors in ChromaDB, retrieve top-k relevant chunks for a user query, and instruct the LLM to answer strictly from the retrieved context.",
    ),
    "machine learning": (
        "How do you prevent overfitting when training a machine learning model?",
        "Use train/validation splits or cross-validation, keep models simple, apply regularization, remove noisy features, and evaluate on unseen test data.",
    ),
    "scikit-learn": (
        "Explain how TF-IDF and Cosine Similarity work together when matching a resume to a job description.",
        "TF-IDF converts text into weighted term vectors emphasizing distinctive keywords, and Cosine Similarity measures the angle between those two vectors on a 0 to 1 scale.",
    ),
}

HR_QUESTIONS = [
    (
        "Tell me about a challenging technical bug you fixed in one of your projects and what you learned.",
        "Describe the context briefly, the steps you used to reproduce and isolate the bug, the exact fix you applied, and how you verified it with tests.",
    ),
    (
        "Why are you interested in this role, and how do your skills fit our requirements?",
        "Connect 2-3 core skills from your projects or internship directly to the job description's responsibilities and share what you want to learn on the team.",
    ),
    (
        "How do you prioritize tasks when working on multiple deadlines or learning a new technology quickly?",
        "Break work into small milestones, deliver core functionality first, test early, and ask clear questions when blocked.",
    ),
]


def _fallback_questions(
    role: str,
    skills: list[str],
    num_technical: int,
    num_hr: int,
) -> list[dict]:
    """Build relevant technical and HR questions locally when Groq API is unavailable."""
    questions: list[dict] = []

    for skill in skills:
        if len(questions) >= num_technical:
            break
        key = skill.lower()
        if key in TECHNICAL_TEMPLATES:
            q_text, ans = TECHNICAL_TEMPLATES[key]
            questions.append(
                {
                    "question_type": "technical",
                    "question": q_text,
                    "sample_answer": ans,
                }
            )

    # Fill any remaining technical slots with general role-focused questions
    for skill in skills:
        if len(questions) >= num_technical:
            break
        if skill.lower() not in TECHNICAL_TEMPLATES:
            questions.append(
                {
                    "question_type": "technical",
                    "question": f"How have you applied {skill} in a project or coursework relevant to a {role} role?",
                    "sample_answer": f"Explain a concrete feature you built using {skill}, the design trade-offs you made, and how you tested it.",
                }
            )

    if len(questions) < num_technical:
        questions.append(
            {
                "question_type": "technical",
                "question": f"Walk through the architecture of your main project and why it suits a {role} position.",
                "sample_answer": "Cover the API/data flow, database schema choices, error handling, and one improvement you would make next.",
            }
        )

    for q_text, ans in HR_QUESTIONS[:num_hr]:
        questions.append(
            {
                "question_type": "hr",
                "question": q_text,
                "sample_answer": ans,
            }
        )

    return questions


def generate_interview_questions(
    role: str,
    skills: list[str],
    job_description: str = "",
    num_technical: int = 3,
    num_hr: int = 2,
) -> tuple[list[dict], str]:
    """Generate technical and HR interview questions with sample answers."""
    system_prompt = (
        "You are a technical interviewer. Generate practical, beginner-to-intermediate "
        "interview questions and concise sample answers. Return ONLY a JSON array of objects "
        'with keys: "question_type" ("technical" or "hr"), "question", "sample_answer".'
    )
    user_prompt = (
        f"Role: {role}\n"
        f"Focus Skills: {', '.join(skills[:10])}\n"
        f"Job Context: {job_description[:1200]}\n"
        f"Generate {num_technical} technical questions and {num_hr} HR questions."
    )

    items = call_groq_json(system_prompt, user_prompt, temperature=0.4, max_tokens=1200)
    if isinstance(items, dict) and "questions" in items:
        items = items["questions"]
    if isinstance(items, list):
        valid = [
            {
                "question_type": (
                    "hr" if str(item.get("question_type", "")).lower() == "hr" else "technical"
                ),
                "question": str(item["question"]).strip(),
                "sample_answer": str(item.get("sample_answer", "")).strip(),
            }
            for item in items
            if isinstance(item, dict) and item.get("question")
        ]
        if valid:
            return valid, "groq"

    return _fallback_questions(role, skills, num_technical, num_hr), "local_fallback"


def evaluate_candidate_answer(
    question: str,
    sample_answer: str,
    candidate_answer: str,
) -> dict:
    """Evaluate a candidate's interview answer with a score (0-100) and constructive feedback."""
    cleaned_answer = candidate_answer.strip()
    if not cleaned_answer:
        raise ValueError("Candidate answer cannot be empty.")

    system_prompt = (
        "You are an encouraging technical interviewer evaluating a fresher's answer. "
        'Return ONLY valid JSON with keys: "score" (integer 0-100) and "feedback" (concise 2-3 sentences).'
    )
    user_prompt = (
        f"Question: {question}\n"
        f"Reference Sample Answer: {sample_answer}\n"
        f"Candidate Answer: {cleaned_answer}"
    )

    parsed = call_groq_json(system_prompt, user_prompt, temperature=0.2, max_tokens=300)
    if isinstance(parsed, dict) and "score" in parsed and "feedback" in parsed:
        score = max(0, min(100, int(parsed["score"])))
        return {
            "score": score,
            "feedback": str(parsed["feedback"]).strip(),
            "provider": "groq",
        }

    # Transparent local rubric fallback: keyword coverage + explanation depth
    ref_words = {
        w for w in re.findall(r"[a-z]{4,}", sample_answer.lower())
        if w not in {"that", "this", "with", "from", "your", "when", "they", "have", "what"}
    }
    ans_words = set(re.findall(r"[a-z]{4,}", cleaned_answer.lower()))
    overlap_ratio = (len(ref_words & ans_words) / len(ref_words)) if ref_words else 0.5
    word_count = len(cleaned_answer.split())
    length_bonus = min(1.0, word_count / 25.0)

    score = int(round((0.65 * overlap_ratio + 0.35 * length_bonus) * 100))
    score = max(15, min(95, score))

    missing_concepts = sorted(list(ref_words - ans_words))[:4]
    if score >= 75:
        feedback = "Strong, clear answer covering the key concepts well. Adding a short real project example will make it even better."
    elif score >= 45:
        hint = f" Consider also mentioning: {', '.join(missing_concepts)}." if missing_concepts else ""
        feedback = f"Good start with relevant points.{hint}"
    else:
        hint = f" Try including concepts like: {', '.join(missing_concepts)}." if missing_concepts else ""
        feedback = f"Your answer is a bit brief.{hint} Aim for 2-3 structured sentences with an example."

    return {
        "score": score,
        "feedback": feedback,
        "provider": "local_fallback",
    }
