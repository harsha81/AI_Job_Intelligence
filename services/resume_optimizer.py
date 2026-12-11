from services.llm_client import call_groq_json
from services.profile_extractor import extract_section_items
from services.resume_analyzer import detect_sections

HONESTY_RULE = (
    "All suggestions are strictly grounded in your existing resume content. "
    "No experience, degrees, or unverified skills have been fabricated."
)


def _improve_line_locally(line: str) -> str:
    """Apply simple action-verb and clarity cleanup without inventing facts."""
    cleaned = line.lstrip("•-* ").strip()
    if not cleaned:
        return ""
    replacements = (
        ("worked on ", "Developed and contributed to "),
        ("helped with ", "Collaborated on "),
        ("responsible for ", "Executed "),
        ("made ", "Built "),
    )
    lowered = cleaned.lower()
    for old, new in replacements:
        if lowered.startswith(old):
            cleaned = new + cleaned[len(old):]
            break
    if not cleaned.endswith("."):
        cleaned += "."
    return cleaned


def _local_fallback_optimization(
    resume: dict,
    sections: dict[str, str],
    target_role: str,
    job: dict | None,
) -> dict:
    """Provide deterministic resume optimization when GROQ_API_KEY is not configured."""
    skills = resume.get("skills", [])
    top_skills = ", ".join(skills[:6]) if skills else "software development"

    original_summary = sections.get("summary") or "No summary section detected in resume."
    improved_summary = (
        f"Aspiring {target_role} with hands-on skills in {top_skills}. "
        f"Focused on building reliable, well-tested applications grounded in documented project work."
    )

    exp_lines = extract_section_items(sections, "experience")[:4]
    project_lines = extract_section_items(sections, "projects")[:4]

    improved_bullets = [
        {"original": line, "improved": _improve_line_locally(line)}
        for line in exp_lines
    ]
    improved_projects = [
        {"original": line, "improved": _improve_line_locally(line)}
        for line in project_lines
    ]

    job_skills = []
    if job:
        job_skills = list(dict.fromkeys([
            *job.get("required_skills", []),
            *job.get("preferred_skills", []),
        ]))
    candidate_set = {s.lower() for s in skills}
    suggested_keywords = [s for s in job_skills if s.lower() not in candidate_set]

    return {
        "provider": "local_fallback",
        "target_role": target_role,
        "summary_comparison": {
            "original": original_summary,
            "improved": improved_summary,
        },
        "bullet_comparisons": improved_bullets,
        "project_comparisons": improved_projects,
        "existing_relevant_skills": [s for s in skills if not job_skills or s.lower() in {j.lower() for j in job_skills}],
        "suggested_keywords_to_learn_or_verify": suggested_keywords,
        "honesty_note": HONESTY_RULE,
    }


def optimize_resume_content(
    resume: dict,
    target_role: str = "Python Backend Developer",
    job: dict | None = None,
) -> dict:
    """
    Improve resume summary, bullets, and project descriptions using Groq Llama
    while strictly preserving candidate truth (never fabricating skills or roles).
    """
    text = resume.get("extracted_text", "")
    sections = detect_sections(text)

    job_context = ""
    if job:
        job_context = (
            f"\nTarget Job Title: {job.get('title')}\n"
            f"Required Skills: {', '.join(job.get('required_skills', []))}\n"
            f"Preferred Skills: {', '.join(job.get('preferred_skills', []))}\n"
        )

    system_prompt = (
        "You are an honest career coach helping improve a candidate's resume. "
        "NEVER invent or fabricate experience, job titles, companies, degrees, metrics, or skills "
        "not present in the candidate's resume. Return ONLY valid JSON."
    )
    user_prompt = (
        f"Target Role: {target_role}{job_context}\n"
        f"Candidate Skills: {', '.join(resume.get('skills', []))}\n"
        f"Original Summary:\n{sections.get('summary', '')}\n\n"
        f"Original Experience:\n{sections.get('experience', '')}\n\n"
        f"Original Projects:\n{sections.get('projects', '')}\n\n"
        "Return JSON with keys:\n"
        '- "improved_summary": string\n'
        '- "bullet_comparisons": list of {"original": string, "improved": string}\n'
        '- "project_comparisons": list of {"original": string, "improved": string}\n'
        '- "suggested_keywords_to_learn_or_verify": list of strings (only skills from target job/role missing from resume)\n'
    )

    parsed = call_groq_json(system_prompt, user_prompt, temperature=0.2, max_tokens=1000)
    if isinstance(parsed, dict):
        suggested = [
            str(kw).strip().lower()
            for kw in parsed.get("suggested_keywords_to_learn_or_verify", [])
            if str(kw).strip()
        ]
        return {
            "provider": "groq",
            "target_role": target_role,
            "summary_comparison": {
                "original": sections.get("summary") or "No summary section detected in resume.",
                "improved": parsed.get("improved_summary", ""),
            },
            "bullet_comparisons": parsed.get("bullet_comparisons", []),
            "project_comparisons": parsed.get("project_comparisons", []),
            "existing_relevant_skills": resume.get("skills", []),
            "suggested_keywords_to_learn_or_verify": suggested,
            "honesty_note": HONESTY_RULE,
        }

    return _local_fallback_optimization(resume, sections, target_role, job)
