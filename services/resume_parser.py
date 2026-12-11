from io import BytesIO
import os

import pymupdf
from docx import Document

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".docx"}


def extract_resume_text(file_bytes: bytes, extension: str) -> str:
    """Extract plain text from a PDF or DOCX resume file."""
    text_parts: list[str] = []

    if extension == ".pdf":
        pdf = pymupdf.open(stream=file_bytes, filetype="pdf")
        try:
            for page in pdf:
                page_text = page.get_text()
                if page_text:
                    text_parts.append(page_text)
        finally:
            pdf.close()

    elif extension == ".docx":
        document = Document(BytesIO(file_bytes))

        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                text_parts.append(paragraph.text)

        # Many DOCX resumes place skills or contact info inside tables
        for table in document.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    text_parts.append(" | ".join(row_cells))

    else:
        raise ValueError("Only PDF and DOCX files are supported")

    return "\n".join(text_parts).strip()


def validate_and_extract_document(filename: str, content: bytes) -> str:
    """Validate uploaded PDF/DOCX file bytes and extract non-empty text."""
    extension = os.path.splitext(filename or "")[1].lower()
    if extension not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValueError("Only PDF and DOCX files are supported")

    if not content:
        raise ValueError("Uploaded file is empty")

    if len(content) > MAX_FILE_SIZE_BYTES:
        raise ValueError("Maximum file size is 10 MB")

    text = extract_resume_text(content, extension)
    if not text:
        raise ValueError("No text found. This may be a scanned PDF.")

    return text
