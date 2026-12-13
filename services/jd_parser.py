import re

from services.profile_extractor import DEGREES
from services.skill_extractor import extract_skills

REQUIRED_HEADINGS = (
    "required skills",
    "requirements",
    "must have",
    "qualifications",
    "basic qualifications",
    "minimum qualifications",
    "technical requirements",
)

PREFERRED_HEADINGS = (
    "preferred skills",
    "preferred qualifications",
    "preferred",
    "nice to have",
    "good to have",
    "bonus",
    "desired skills",
)

EXTRA_EDU_TERMS = ["Bachelor's", "Master's", "Bachelor", "Master"]


def _split_required_and_preferred_text(text: str) -> tuple[str, str]:
    """Split JD lines into required-oriented text and preferred-oriented text."""
    required_lines: list[str] = []
    preferred_lines: list[str] = []
    mode = "required"

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        cleaned = " ".join(re.sub(r"[^a-z ]", " ", line.lower()).split())
        if cleaned in PREFERRED_HEADINGS:
            mode = "preferred"
            continue
        if cleaned in REQUIRED_HEADINGS:
            mode = "required"
            continue

        if mode == "preferred":
            preferred_lines.append(line)
        else:
            required_lines.append(line)

    return "\n".join(required_lines), "\n".join(preferred_lines)


def extract_jd_experience(text: str) -> tuple[str | None, int | None, int | None]:
    """Extract experience requirement text and min/max years from a job description."""
    unit = r"(?:year\(s\)|yr\(s\)|years?|yrs?)"

    range_match = re.search(
        rf"\b(\d{{1,2}})\s*(?:-|–|to)\s*(\d{{1,2}})\s*\+?\s*{unit}\b",
        text,
        re.IGNORECASE,
    )
    if range_match:
        min_yrs = int(range_match.group(1))
        max_yrs = int(range_match.group(2))
        return f"{min_yrs}-{max_yrs} years", min_yrs, max_yrs

    labeled_range_match = re.search(
        r"(?:experience(?:\s+required)?|exp)\s*[:\-]\s*(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\b",
        text,
        re.IGNORECASE,
    )
    if labeled_range_match:
        min_yrs = int(labeled_range_match.group(1))
        max_yrs = int(labeled_range_match.group(2))
        return f"{min_yrs}-{max_yrs} years", min_yrs, max_yrs

    plus_match = re.search(
        rf"\b(\d{{1,2}})\s*\+\s*{unit}\b",
        text,
        re.IGNORECASE,
    )
    if plus_match:
        min_yrs = int(plus_match.group(1))
        return f"{min_yrs}+ years", min_yrs, None

    single_match = re.search(
        rf"(?:minimum|min|at\s+least)?\s*(\d{{1,2}})\s*{unit}\s*(?:of\s+)?(?:[a-z-]+\s+){{0,2}}experience\b",
        text,
        re.IGNORECASE,
    )
    if single_match:
        min_yrs = int(single_match.group(1))
        return f"Minimum {min_yrs} Year(s)", min_yrs, None

    labeled_single_match = re.search(
        rf"(?:experience(?:\s+required)?|min(?:imum)?\s+experience)\s*[:\-]\s*(\d{{1,2}})\s*\+?\s*{unit}\b",
        text,
        re.IGNORECASE,
    )
    if labeled_single_match:
        min_yrs = int(labeled_single_match.group(1))
        return f"Minimum {min_yrs} Year(s)", min_yrs, None

    if re.search(r"\b(?:fresher|freshers|entry[- ]level)\b", text, re.IGNORECASE):
        return "Fresher / Entry-level", 0, 1

    return None, None, None


def extract_jd_education(text: str) -> list[str]:
    """Extract required or mentioned education qualifications from a job description."""
    found: list[str] = []
    for term in [*DEGREES, *EXTRA_EDU_TERMS]:
        pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
        if re.search(pattern, text, re.IGNORECASE) and term not in found:
            found.append(term)
    return found


def _extract_labeled_field(text: str, labels: tuple[str, ...]) -> str | None:
    """Find the value on a line starting with one of the given field labels."""
    label_group = "|".join(re.escape(label) for label in labels)
    pattern = rf"^\s*(?:{label_group})\s*[:\-]\s*(.+)$"
    for line in text.splitlines():
        match = re.match(pattern, line.strip(), re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            if value:
                return value
    return None


def extract_salary(text: str) -> str | None:
    """Extract salary/CTC string from labeled lines or common salary formats."""
    labeled = _extract_labeled_field(text, ("salary", "compensation", "ctc", "package", "pay"))
    if labeled:
        return labeled

    lpa_match = re.search(
        r"(?:₹|rs\.?|inr)?\s*\d+(?:\.\d+)?\s*(?:-|–|to)\s*\d+(?:\.\d+)?\s*LPA\b",
        text,
        re.IGNORECASE,
    )
    if lpa_match:
        return lpa_match.group(0).strip()

    usd_match = re.search(
        r"\$\s*\d{2,3}(?:,\d{3})?\s*(?:-|–|to)\s*\$?\s*\d{2,3}(?:,\d{3})?",
        text,
        re.IGNORECASE,
    )
    if usd_match:
        return usd_match.group(0).strip()

    return None


def parse_job_description(
    text: str,
    title: str | None = None,
    company: str | None = None,
    location: str | None = None,
    salary: str | None = None,
) -> dict:
    """Parse raw job description text into structured fields."""
    cleaned_text = text.strip()
    if not cleaned_text:
        raise ValueError("Job description text cannot be empty.")

    required_text, preferred_text = _split_required_and_preferred_text(cleaned_text)
    required_skills = extract_skills(required_text)
    raw_preferred = extract_skills(preferred_text) if preferred_text else []
    preferred_skills = [skill for skill in raw_preferred if skill not in required_skills]

    experience_required, min_exp, max_exp = extract_jd_experience(cleaned_text)
    education_required = extract_jd_education(cleaned_text)

    resolved_title = title or _extract_labeled_field(
        cleaned_text, ("job title", "title", "role", "position")
    )
    if not resolved_title:
        first_line = next(
            (line.strip() for line in cleaned_text.splitlines() if line.strip()),
            "Untitled Role",
        )
        resolved_title = first_line[:120]

    resolved_company = company or _extract_labeled_field(
        cleaned_text, ("company", "organization", "employer")
    )
    resolved_location = location or _extract_labeled_field(
        cleaned_text, ("location", "city", "work location")
    )
    if not resolved_location:
        if re.search(r"\bremote\b", cleaned_text, re.IGNORECASE):
            resolved_location = "Remote"
        elif re.search(r"\bhybrid\b", cleaned_text, re.IGNORECASE):
            resolved_location = "Hybrid"

    resolved_salary = salary or extract_salary(cleaned_text)

    return {
        "title": resolved_title,
        "company": resolved_company,
        "location": resolved_location,
        "salary": resolved_salary,
        "experience_required": experience_required,
        "min_experience_years": min_exp,
        "max_experience_years": max_exp,
        "education_required": education_required,
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "raw_text": cleaned_text,
    }
