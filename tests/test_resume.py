from io import BytesIO
import unittest

import pymupdf
from docx import Document
from fastapi.testclient import TestClient

from main import app
from services.duplicate_detector import generate_content_hash
from services.profile_extractor import extract_education, extract_experience
from services.resume_analyzer import detect_sections, find_missing_resume_info
from services.resume_parser import extract_resume_text


SAMPLE_RESUME_LINES = [
    "Jane Doe",
    "jane.doe@example.com | +91 9876543210",
    "PROFESSIONAL SUMMARY",
    "MCA graduate with Python, FastAPI, and MySQL experience.",
    "TECHNICAL SKILLS",
    "Python, FastAPI, SQL, MySQL, ChromaDB, Docker",
    "INTERNSHIP EXPERIENCE",
    "Backend Python Intern | Acme Tech | Jan 2024 - Jun 2024",
    "Built REST APIs using FastAPI and MySQL.",
    "EDUCATION",
    "Master of Computer Applications (MCA) | ABC University | Aug 2022 - May 2024",
    "PROJECTS",
    "AI Career Assistant | Python, FastAPI, ChromaDB",
    "CERTIFICATIONS",
    "Python Backend Bootcamp | 2024",
]


def build_sample_docx(lines: list[str], table_row: list[str] | None = None) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    if table_row:
        table = doc.add_table(rows=1, cols=len(table_row))
        for idx, value in enumerate(table_row):
            table.cell(0, idx).text = value
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def build_sample_pdf(lines: list[str]) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((50, 50), "\n".join(lines))
    pdf_bytes = pdf.tobytes()
    pdf.close()
    return pdf_bytes


class TestResumeServices(unittest.TestCase):
    def test_extract_pdf_and_docx_including_tables(self):
        pdf_bytes = build_sample_pdf(["Jane Doe", "Python Developer"])
        pdf_text = extract_resume_text(pdf_bytes, ".pdf")
        self.assertIn("Jane Doe", pdf_text)
        self.assertIn("Python Developer", pdf_text)

        docx_bytes = build_sample_docx(
            ["Jane Doe"],
            table_row=["Skills", "Python, FastAPI"],
        )
        docx_text = extract_resume_text(docx_bytes, ".docx")
        self.assertIn("Jane Doe", docx_text)
        self.assertIn("Skills | Python, FastAPI", docx_text)

    def test_section_and_profile_extraction_avoids_cross_section_pollution(self):
        text = "\n".join(SAMPLE_RESUME_LINES)
        sections = detect_sections(text)

        self.assertIn("MCA graduate", sections["summary"])
        self.assertIn("Backend Python Intern", sections["experience"])
        self.assertIn("ABC University", sections["education"])
        self.assertIn("AI Career Assistant", sections["projects"])

        education = extract_education(text, sections)
        self.assertEqual(len(education), 1)
        self.assertEqual(education[0]["degree"], "MCA")
        self.assertEqual(education[0]["year"], "2024")

        experience = extract_experience(text, sections)
        self.assertEqual(len(experience), 1)
        self.assertIn("Backend Python Intern", experience[0]["details"])

        missing = find_missing_resume_info(
            text, sections, ["python"], education, experience
        )
        self.assertEqual(missing, [])

    def test_duplicate_hash_normalization(self):
        hash_a = generate_content_hash("Python   Developer\nFastAPI")
        hash_b = generate_content_hash("  python developer   fastapi  ")
        hash_c = generate_content_hash("Java Developer Spring Boot")

        self.assertEqual(hash_a, hash_b)
        self.assertNotEqual(hash_a, hash_c)


class TestResumeUploadWorkflow(unittest.TestCase):
    def test_upload_duplicate_detection_and_cleanup(self):
        unique_lines = SAMPLE_RESUME_LINES + ["Unique Test Token: test-workflow-9991"]
        docx_bytes = build_sample_docx(unique_lines)

        created_resume_id = None

        with TestClient(app) as client:
            try:
                # 1. First upload should create a new resume record
                resp1 = client.post(
                    "/resume/upload",
                    files={
                        "file": (
                            "test_candidate_v1.docx",
                            docx_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                self.assertEqual(resp1.status_code, 200, resp1.text)
                data1 = resp1.json()
                self.assertIsInstance(data1["resume_id"], int)
                self.assertFalse(data1["is_duplicate"])
                self.assertIn("python", data1["skills"])
                self.assertIn("fastapi", data1["skills"])
                self.assertEqual(len(data1["education"]), 1)
                self.assertEqual(len(data1["experience"]), 1)
                created_resume_id = data1["resume_id"]

                # 2. Second upload with identical content and a different filename must detect duplicate
                resp2 = client.post(
                    "/resume/upload",
                    files={
                        "file": (
                            "renamed_candidate_copy.docx",
                            docx_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                self.assertEqual(resp2.status_code, 200, resp2.text)
                data2 = resp2.json()
                self.assertTrue(data2["is_duplicate"])
                self.assertEqual(data2["resume_id"], created_resume_id)
                self.assertEqual(data2["existing_filename"], "test_candidate_v1.docx")

                # 3. Verify GET /resumes/{resume_id} returns stored deserialized data
                get_resp = client.get(f"/resumes/{created_resume_id}")
                self.assertEqual(get_resp.status_code, 200)
                fetched = get_resp.json()
                self.assertEqual(fetched["id"], created_resume_id)
                self.assertIsInstance(fetched["skills"], list)
                self.assertIn("python", fetched["skills"])

                # 4. Reject invalid extension and empty files
                bad_ext = client.post(
                    "/resume/upload",
                    files={"file": ("notes.txt", b"hello", "text/plain")},
                )
                self.assertEqual(bad_ext.status_code, 400)

                empty_file = client.post(
                    "/resume/upload",
                    files={"file": ("empty.pdf", b"", "application/pdf")},
                )
                self.assertEqual(empty_file.status_code, 400)
            finally:
                if created_resume_id is not None:
                    del_resp = client.delete(f"/resumes/{created_resume_id}")
                    self.assertEqual(del_resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
