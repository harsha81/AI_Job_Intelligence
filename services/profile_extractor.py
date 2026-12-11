import re


DEGREES = [
    "MCA",
    "B.Tech",
    "BTech",
    "M.Tech",
    "MTech",
    "BCA",
    "B.Sc",
    "M.Sc",
    "MBA",
    "B.Com",
    "M.Com",
    "B.E",
    "PhD",
]


def _has_degree(line: str) -> str | None:
    """Return the matched degree keyword if the line contains a degree, else None."""
    for degree in DEGREES:
        pattern = r"(?<!\w)" + re.escape(degree) + r"(?!\w)"
        if re.search(pattern, line, re.IGNORECASE):
            return degree
    return None


def extract_education(text: str, sections: dict[str, str] | None = None) -> list[dict]:
    """Extract education entries, preferring the detected education section when available."""
    source_text = sections.get("education") if sections and sections.get("education") else text
    education: list[dict] = []

    for line in source_text.splitlines():
        cleaned_line = line.strip()
        if not cleaned_line:
            continue

        degree = _has_degree(cleaned_line)
        if degree:
            years = re.findall(r"\b(?:19|20)\d{2}\b", cleaned_line)
            education.append({
                "degree": degree,
                "details": cleaned_line,
                "year": years[-1] if years else None,
            })

    return education


def extract_experience(text: str, sections: dict[str, str] | None = None) -> list[dict]:
    """Extract work/internship experience lines using date-range matching."""
    has_exp_section = bool(sections and sections.get("experience"))
    source_text = sections["experience"] if has_exp_section else text
    education_lines = (
        {line.strip() for line in sections["education"].splitlines() if line.strip()}
        if sections and sections.get("education")
        else set()
    )

    date_pattern = (
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
        r"[a-z]*\.?\s+\d{4}\s*(?:[-–—]|to)\s*"
        r"(?:Present|Current|"
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
        r"[a-z]*\.?\s+\d{4})\b"
    )

    experience: list[dict] = []

    for raw_line in source_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # When falling back to full text, skip lines belonging to education
        if not has_exp_section and (line in education_lines or _has_degree(line)):
            continue

        if re.search(date_pattern, line, re.IGNORECASE):
            experience.append({"details": line})

    return experience


def extract_section_items(sections: dict[str, str], section_name: str) -> list[str]:
    """Return non-empty lines from a detected resume section such as projects or certifications."""
    content = sections.get(section_name, "")
    if not content:
        return []
    return [line.strip() for line in content.splitlines() if line.strip()]
