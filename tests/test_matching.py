from io import BytesIO
import os
import unittest

from docx import Document
from fastapi.testclient import TestClient

# Keep unit tests fast and deterministic without requiring HuggingFace model download
os.environ.setdefault("DISABLE_SENTENCE_TRANSFORMERS", "1")

from main import app
from ml.semantic_matching import compute_tfidf_similarity
from services.job_matcher import (
    calculate_education_match,
    calculate_experience_match,
    calculate_skill_match,
    estimate_experience_years,
    match_resume_to_job,
)


def build_docx(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


class TestJobMatcherUnit(unittest.TestCase):
    def test_skill_match_and_weights(self):
        skills_res = calculate_skill_match(
            resume_skills=["python", "fastapi", "mysql"],
            required_skills=["python", "fastapi", "docker", "mysql"],
            preferred_skills=["aws", "chromadb"],
        )
        # 3/4 required (0.75 * 0.8 = 0.60) + 0/2 preferred (0) => 60.0
        self.assertEqual(skills_res["skill_score"], 60.0)
        self.assertEqual(skills_res["matched_required_skills"], ["python", "fastapi", "mysql"])
        self.assertEqual(skills_res["missing_required_skills"], ["docker"])
        self.assertEqual(skills_res["missing_preferred_skills"], ["aws", "chromadb"])

    def test_experience_and_education_matching(self):
        exp = [{"details": "Backend Intern | Acme | Feb 2024 – Apr 2024"}]
        years = estimate_experience_years(exp)
        self.assertAlmostEqual(years, 0.25, places=2)
        self.assertEqual(calculate_experience_match(exp, 0), 100.0)
        self.assertEqual(calculate_experience_match(exp, 1), 25.0)

        matched_edu, edu_score = calculate_education_match(
            [{"degree": "MCA", "details": "MCA 2026", "year": "2026"}],
            ["B.Tech", "Master's"],
        )
        self.assertEqual(matched_edu, ["Master's"])
        self.assertEqual(edu_score, 100.0)

    def test_tfidf_and_final_weighted_score(self):
        resume = {
            "id": 1,
            "skills": ["python", "fastapi", "mysql", "rag"],
            "education": [{"degree": "MCA"}],
            "experience": [{"details": "Python Intern | Jan 2024 - Dec 2024"}],
            "extracted_text": "Python FastAPI REST API developer with MySQL and RAG LLM experience.",
        }
        good_job = {
            "id": 10,
            "title": "Python FastAPI Developer",
            "company": "GoodCo",
            "required_skills": ["python", "fastapi", "mysql"],
            "preferred_skills": [],
            "min_experience_years": 1,
            "education_required": ["MCA"],
            "raw_text": "Hiring Python FastAPI REST API developer with MySQL experience.",
        }
        unrelated_job = {
            "id": 11,
            "title": "Excel Power BI Analyst",
            "company": "OtherCo",
            "required_skills": ["excel", "power bi"],
            "preferred_skills": [],
            "min_experience_years": 3,
            "education_required": ["B.Com"],
            "raw_text": "Looking for Excel and Power BI reporting specialist.",
        }

        sim_good = compute_tfidf_similarity(resume["extracted_text"], good_job["raw_text"])
        sim_bad = compute_tfidf_similarity(resume["extracted_text"], unrelated_job["raw_text"])
        self.assertGreater(sim_good, sim_bad)

        result = match_resume_to_job(resume, good_job)
        expected = round(
            0.5 * result["skill_score"]
            + 0.3 * result["semantic_score"]
            + 0.2 * result["experience_score"],
            2,
        )
        self.assertAlmostEqual(result["final_score"], expected, places=2)
        self.assertIn("not an actual employer ATS score", result["score_disclaimer"])


class TestMatchingAPI(unittest.TestCase):
    def test_match_rank_and_history_workflow(self):
        resume_id = None
        job_ids: list[int] = []

        resume_bytes = build_docx([
            "Alex Kumar",
            "alex@example.com | +91 9999988888",
            "TECHNICAL SKILLS",
            "Python, FastAPI, REST APIs, MySQL, ChromaDB, Git",
            "INTERNSHIP EXPERIENCE",
            "Python Backend Intern | DevCo | Jan 2024 - Dec 2024",
            "EDUCATION",
            "MCA | State University | 2024",
            "Unique matching token: match-test-8811",
        ])

        with TestClient(app) as client:
            try:
                r_resp = client.post(
                    "/resume/upload",
                    files={
                        "file": (
                            "match_test_resume.docx",
                            resume_bytes,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                self.assertEqual(r_resp.status_code, 200, r_resp.text)
                resume_id = r_resp.json()["resume_id"]

                j1_resp = client.post(
                    "/jobs",
                    json={
                        "description": (
                            "Job Title: Python FastAPI Engineer\nCompany: StackCo\n"
                            "Experience: 1-2 years\nEducation: MCA\n"
                            "Required Skills: Python, FastAPI, REST APIs, MySQL\n"
                            "Token: match-job-1-8811"
                        )
                    },
                )
                self.assertEqual(j1_resp.status_code, 200, j1_resp.text)
                job1_id = j1_resp.json()["job_id"]
                job_ids.append(job1_id)

                j2_resp = client.post(
                    "/jobs",
                    json={
                        "description": (
                            "Job Title: Java Frontend Developer\nCompany: WebCo\n"
                            "Experience: 3+ years\nEducation: B.Com\n"
                            "Required Skills: Java, React, Excel, Power BI\n"
                            "Token: match-job-2-8811"
                        )
                    },
                )
                self.assertEqual(j2_resp.status_code, 200, j2_resp.text)
                job2_id = j2_resp.json()["job_id"]
                job_ids.append(job2_id)

                # Single match endpoint
                m_resp = client.post(
                    "/matching/match",
                    json={"resume_id": resume_id, "job_id": job1_id},
                )
                self.assertEqual(m_resp.status_code, 200, m_resp.text)
                m_data = m_resp.json()
                self.assertIsNotNone(m_data["match_id"])
                self.assertEqual(m_data["skill_score"], 100.0)

                # Rank all jobs for the resume
                rank_resp = client.post(f"/matching/rank/{resume_id}")
                self.assertEqual(rank_resp.status_code, 200, rank_resp.text)
                ranked = rank_resp.json()["matches"]
                ranked_ids = [item["job_id"] for item in ranked]
                self.assertIn(job1_id, ranked_ids)
                self.assertIn(job2_id, ranked_ids)
                self.assertLess(ranked_ids.index(job1_id), ranked_ids.index(job2_id))

                # Saved match history endpoint
                hist_resp = client.get(f"/matching/resume/{resume_id}")
                self.assertEqual(hist_resp.status_code, 200, hist_resp.text)
                self.assertGreaterEqual(hist_resp.json()["count"], 2)
            finally:
                for jid in job_ids:
                    client.delete(f"/jobs/{jid}")
                if resume_id is not None:
                    client.delete(f"/resumes/{resume_id}")


if __name__ == "__main__":
    unittest.main()
