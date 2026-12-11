import re


SECTION_KEYWORDS = {
    "personal_info": ["contact", "personal details", "personal information"],
    "summary": ["summary", "professional summary", "career summary", "profile", "objective"],
    "skills": ["skills", "technical skills", "core skills", "technical skills tools"],
    "education": ["education", "academic qualifications", "academic background"],
    "experience": [
        "experience",
        "work experience",
        "professional experience",
        "internship",
        "internship experience",
        "internships",
    ],
    "projects": ["projects", "academic projects", "key projects"],
    "certifications": ["certifications", "certificates", "courses certifications"],
}


def detect_sections(text: str) -> dict[str, str]:
    """Split resume text into common resume sections based on heading lines."""
    sections = {name: [] for name in SECTION_KEYWORDS}
    current_section = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Normalize heading text: keep letters/spaces and collapse extra whitespace
        heading = " ".join(re.sub(r"[^a-z ]", " ", line.lower()).split())

        found_section = None
        for section, keywords in SECTION_KEYWORDS.items():
            if heading in keywords:
                found_section = section
                break

        if found_section:
            current_section = found_section
            continue

        if current_section:
            sections[current_section].append(line)

    return {key: "\n".join(value) for key, value in sections.items()}


def find_missing_resume_info(
    text: str,
    sections: dict[str, str],
    skills: list[str],
    education: list[dict],
    experience: list[dict],
) -> list[str]:
    """Identify important resume details or sections that appear to be missing."""
    missing: list[str] = []

    if not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text):
        missing.append("email")

    if not re.search(r"(?:\+?\d[\d\s\-()]{8,}\d)", text):
        missing.append("phone_number")

    if not skills:
        missing.append("technical_skills")

    if not education and not sections.get("education"):
        missing.append("education")

    if not experience and not sections.get("experience"):
        missing.append("experience")

    if not sections.get("projects"):
        missing.append("projects")

    return missing
