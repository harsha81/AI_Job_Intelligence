import re


def clean_text_for_ml(text: str) -> str:
    """Normalize text for TF-IDF and embedding similarity calculations."""
    if not text:
        return ""

    cleaned = text.lower()
    # Remove URLs and email addresses so contact links don't skew similarity
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", cleaned)
    cleaned = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", " ", cleaned)
    # Keep letters, digits, +, #, and spaces (preserves tokens like c++ or c#)
    cleaned = re.sub(r"[^a-z0-9+#\s]", " ", cleaned)
    return " ".join(cleaned.split())
