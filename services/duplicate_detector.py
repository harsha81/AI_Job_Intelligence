import hashlib


def normalize_resume_text(text: str) -> str:
    """Normalize resume text by collapsing whitespace and lowercasing."""
    return " ".join(text.split()).casefold()


def generate_content_hash(text: str) -> str:
    """Generate a SHA-256 hex digest from normalized resume text."""
    normalized = normalize_resume_text(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
