import json
from pathlib import Path
import re

from services.job_matcher import estimate_experience_years
from services.resume_analyzer import detect_sections

SKILLS_DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "skills_dataset.json"


def _load_skills_dataset() -> dict:
    """Load skill roadmaps, projects, and learning resources from JSON."""
    if not SKILLS_DATASET_PATH.exists():
        return {}
    return json.loads(SKILLS_DATASET_PATH.read_text(encoding="utf-8"))


def _count_skill_mentions(skill: str, text: str) -> int:
    """Count whole-word occurrences of a skill inside a resume section."""
    if not text:
        return 0
    pattern = r"(?<!\w)rest apis?(?!\w)" if skill == "rest api" else r"(?<!\w)" + re.escape(skill) + r"(?!\w)"
    return len(re.findall(pattern, text.lower()))


def classify_skill_with_evidence(
    skill: str,
    sections: dict[str, str],
    total_exp_years: float,
) -> dict:
    """
    Classify a candidate's skill level ONLY when resume evidence supports it.
    If a skill is only listed without project/experience proof, mark it as unverified.
    """
    exp_hits = _count_skill_mentions(skill, sections.get("experience", ""))
    proj_hits = _count_skill_mentions(skill, sections.get("projects", ""))
    cert_hits = _count_skill_mentions(skill, sections.get("certifications", ""))

    if exp_hits > 0 and (total_exp_years >= 2.0 or proj_hits >= 2):
        level = "advanced"
        evidence = "Supported by work/internship experience and multiple project mentions."
    elif exp_hits > 0 or proj_hits >= 2:
        level = "intermediate"
        evidence = "Supported by internship/work experience or repeated project usage."
    elif proj_hits == 1 or cert_hits > 0:
        level = "beginner"
        evidence = "Supported by a project or certification mention."
    else:
        level = "unverified"
        evidence = "Listed in resume without project, experience, or certification evidence."

    return {
        "skill": skill,
        "level": level,
        "evidence": evidence,
    }


def analyze_skill_gap(resume: dict, job: dict) -> dict:
    """Compare candidate skills against job requirements and build a learning roadmap."""
    dataset = _load_skills_dataset()
    resume_text = resume.get("extracted_text", "")
    sections = detect_sections(resume_text)
    total_exp_years = estimate_experience_years(resume.get("experience", []))

    candidate_skills = [s.lower() for s in resume.get("skills", [])]
    candidate_set = set(candidate_skills)

    required_skills = [s.lower() for s in job.get("required_skills", [])]
    preferred_skills = [s.lower() for s in job.get("preferred_skills", [])]

    missing_required = [s for s in required_skills if s not in candidate_set]
    missing_preferred = [s for s in preferred_skills if s not in candidate_set]
    matched_skills = [s for s in [*required_skills, *preferred_skills] if s in candidate_set]

    skill_assessments = [
        classify_skill_with_evidence(skill, sections, total_exp_years)
        for skill in candidate_skills
    ]

    learning_roadmap: list[dict] = []
    for priority, missing_list in (("required", missing_required), ("preferred", missing_preferred)):
        for skill in missing_list:
            info = dataset.get(skill, {})
            learning_roadmap.append(
                {
                    "skill": skill,
                    "priority": priority,
                    "category": info.get("category", "Technical Skill"),
                    "roadmap_steps": info.get(
                        "roadmap",
                        [
                            f"Learn core {skill} concepts and syntax",
                            f"Build a small hands-on mini-project with {skill}",
                            f"Integrate {skill} into a portfolio backend/data project",
                        ],
                    ),
                    "recommended_project": info.get(
                        "project",
                        f"Build a small portfolio feature demonstrating {skill}.",
                    ),
                    "learning_resource": info.get(
                        "resource",
                        f"Official {skill} documentation and beginner tutorials",
                    ),
                }
            )

    return {
        "resume_id": resume["id"],
        "job_id": job["id"],
        "job_title": job["title"],
        "matched_skills": list(dict.fromkeys(matched_skills)),
        "missing_required_skills": missing_required,
        "missing_preferred_skills": missing_preferred,
        "candidate_skill_levels": skill_assessments,
        "learning_roadmap": learning_roadmap,
    }
