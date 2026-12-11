import re


SKILLS = [
    "python",
    "java",
    "c++",
    "sql",
    "mysql",
    "postgresql",
    "mongodb",
    "fastapi",
    "django",
    "flask",
    "rest api",
    "machine learning",
    "deep learning",
    "artificial intelligence",
    "generative ai",
    "rag",
    "langchain",
    "llm",
    "chromadb",
    "sentence transformers",
    "pandas",
    "numpy",
    "scikit-learn",
    "tensorflow",
    "pytorch",
    "html",
    "css",
    "javascript",
    "react",
    "git",
    "github",
    "docker",
    "azure",
    "aws",
    "power bi",
    "excel",
]


def extract_skills(text: str) -> list[str]:
    """Extract known technical skills from resume text using word-boundary matching."""
    lowered_text = text.lower()
    found_skills: list[str] = []

    for skill in SKILLS:
        if skill == "rest api":
            pattern = r"(?<!\w)rest apis?(?!\w)"
        else:
            pattern = r"(?<!\w)" + re.escape(skill) + r"(?!\w)"

        if re.search(pattern, lowered_text):
            found_skills.append(skill)

    return found_skills
