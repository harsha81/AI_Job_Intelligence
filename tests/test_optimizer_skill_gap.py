from io import BytesIO
import os
import unittest

from docx import Document
from fastapi.testclient import TestClient

os.environ.setdefault("DISABLE_SENTENCE_TRANSFORMERS", "1")

from main import app
from services.skill_gap import analyze_skill_gap


def build_docx(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


class TestSkillGapAndOptimizer(unittest.TestCase):
    def test_evidence_based_skill_classification_and_roadmap(self):
        resume = {
            "id": 1,
            "skills": ["python", "fastapi", "docker"],
            "experience": [{"details": "Python Intern | Acme | Jan 2024 - Jun 2024"}],
            "extracted_text": (
                "TECHNICAL SKILLS\nPython, FastAPI, Docker\n"
                "EXPERIENCE\nPython Intern | Acme | Jan 2024 - Jun 2024\n"
                "Built backend APIs with Python.\n"
                "PROJECTS\nTask API | FastAPI and Python\n"
            ),
        }
        job = {
            "id": 2,
            "title": "Backend Engineer",
            "required_skills": ["python", "fastapi", "mysql"],
            "preferred_skills": ["aws"],
        }

        gap = analyze_skill_gap(resume, job)
        levels = {item["skill"]: item["level"] for item in gap["candidate_skill_levels"]}

        # Python is in experience -> intermediate; FastAPI is in 1 project -> beginner; Docker is listed only -> unverified
        self.assertEqual(levels["python"], "intermediate")
        self.assertEqual(levels["fastapi"], "beginner")
        self.assertEqual(levels["docker"], "unverified")

        self.assertEqual(gap["missing_required_skills"], ["mysql"])
        self.assertEqual(gap["missing_preferred_skills"], ["aws"])
        roadmap_skills = [item["skill"] for item in gap["learning_roadmap"]]
        self.assertEqual(roadmap_skills, ["mysql", "aws"])

    def test_skill_gap_and_resume_optimize_endpoints(self):
        resume_id = None
        job_id = None

        resume_bytes = build_docx([
            "Rohan Verma",
            "rohan@example.com | +91 9811112222",
            "PROFESSIONAL SUMMARY",
            "Fresher Python developer interested in backend systems.",
            "TECHNICAL SKILLS",
            "Python, FastAPI, SQL",
            "PROJECTS",
            "Notes API | Built REST API using FastAPI and Python",
            "Unique opt token: opt-gap-3321",
        ])

        with TestClient(app) as client:
            try:
                r_resp = client.post(
                    "/resume/upload",
                    files={
                        "file": (
                            "opt_test.docx",
                            resume_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                self.assertEqual(r_resp.status_code, 200, r_resp.text)
                resume_id = r_resp.json()["resume_id"]

                j_resp = client.post(
                    "/jobs",
                    json={
                        "description": (
                            "Job Title: Python Backend Developer\n"
                            "Required Skills: Python, FastAPI, MySQL, Docker\n"
                            "Token: opt-job-3321"
                        )
                    },
                )
                self.assertEqual(j_resp.status_code, 200, j_resp.text)
                job_id = j_resp.json()["job_id"]

                gap_resp = client.get(f"/matching/skill-gap/{resume_id}/{job_id}")
                self.assertEqual(gap_resp.status_code, 200, gap_resp.text)
                gap_data = gap_resp.json()
                self.assertIn("mysql", gap_data["missing_required_skills"])
                self.assertIn("docker", gap_data["missing_required_skills"])

                opt_resp = client.post(
                    "/resume/optimize",
                    json={
                        "resume_id": resume_id,
                        "job_id": job_id,
                        "target_role": "Python Backend Developer",
                    },
                )
                self.assertEqual(opt_resp.status_code, 200, opt_resp.text)
                opt_data = opt_resp.json()
                self.assertIn("original", opt_data["summary_comparison"])
                self.assertIn("improved", opt_data["summary_comparison"])
                self.assertIn("mysql", opt_data["suggested_keywords_to_learn_or_verify"])
            finally:
                if job_id is not None:
                    client.delete(f"/jobs/{job_id}")
                if resume_id is not None:
                    client.delete(f"/resumes/{resume_id}")


if __name__ == "__main__":
    unittest.main()
