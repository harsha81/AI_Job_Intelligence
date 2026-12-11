from io import BytesIO
import os
import unittest

from docx import Document
from fastapi.testclient import TestClient

os.environ.setdefault("DISABLE_SENTENCE_TRANSFORMERS", "1")

from main import app
from ml.recommendation import recommend_jobs_for_resume


def build_docx(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


class TestRecommendationsUnit(unittest.TestCase):
    def test_recommend_filters_and_ranking(self):
        resume = {
            "id": 1,
            "skills": ["python", "fastapi", "mysql"],
            "education": [{"degree": "MCA"}],
            "experience": [{"details": "Python Intern | Jan 2024 - Dec 2024"}],
            "extracted_text": "Python FastAPI developer with MySQL REST API skills.",
        }
        jobs = [
            {
                "id": 101,
                "title": "Python Backend Developer",
                "company": "Alpha",
                "location": "Hyderabad",
                "salary": "6-8 LPA",
                "experience_required": "0-2 years",
                "min_experience_years": 0,
                "required_skills": ["python", "fastapi", "mysql"],
                "preferred_skills": ["docker"],
                "education_required": ["MCA"],
                "raw_text": "Python FastAPI developer with MySQL and Docker.",
            },
            {
                "id": 102,
                "title": "Senior Python Architect",
                "company": "Beta",
                "location": "Hyderabad",
                "salary": "20 LPA",
                "experience_required": "5+ years",
                "min_experience_years": 5,
                "required_skills": ["python", "aws"],
                "preferred_skills": [],
                "education_required": ["B.Tech"],
                "raw_text": "Senior Python Architect with 5+ years AWS.",
            },
            {
                "id": 103,
                "title": "Excel Analyst",
                "company": "Gamma",
                "location": "Pune",
                "salary": "4 LPA",
                "experience_required": "0-1 years",
                "min_experience_years": 0,
                "required_skills": ["excel", "power bi"],
                "preferred_skills": [],
                "education_required": ["B.Com"],
                "raw_text": "Excel and Power BI reporting.",
            },
        ]

        # Filter by location=Hyderabad and max_experience=1 (excludes Senior 5+ yrs and Pune job)
        recs = recommend_jobs_for_resume(
            resume=resume,
            jobs=jobs,
            saved_job_ids={101},
            location="Hyderabad",
            max_experience=1,
        )
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["job_id"], 101)
        self.assertTrue(recs[0]["is_saved"])
        self.assertIn("python", recs[0]["matched_skills"])
        self.assertIn("docker", recs[0]["missing_skills"])

        # Role filter check
        role_recs = recommend_jobs_for_resume(resume=resume, jobs=jobs, role="Analyst")
        self.assertEqual([r["job_id"] for r in role_recs], [103])


class TestRecommendationsAPI(unittest.TestCase):
    def test_recommendations_and_saved_jobs_workflow(self):
        resume_id = None
        job_ids: list[int] = []

        resume_bytes = build_docx([
            "Priya Sharma",
            "priya@example.com | +91 9123456789",
            "TECHNICAL SKILLS",
            "Python, FastAPI, Django, MySQL, SQL, Git",
            "INTERNSHIP EXPERIENCE",
            "Python Intern | CodeWorks | Jan 2024 - Jun 2024",
            "EDUCATION",
            "MCA | City University | 2024",
            "Unique rec test token: rec-workflow-4455",
        ])

        with TestClient(app) as client:
            try:
                r_resp = client.post(
                    "/resume/upload",
                    files={
                        "file": (
                            "rec_test_resume.docx",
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
                            "Job Title: Python Backend Fresher\nCompany: CloudOne\n"
                            "Location: Bengaluru\nExperience: 0-1 years\n"
                            "Required Skills: Python, FastAPI, MySQL\n"
                            "Preferred Skills: Docker\nToken: rec-job1-4455"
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
                            "Job Title: Senior Java Lead\nCompany: BigCorp\n"
                            "Location: Mumbai\nExperience: 6+ years\n"
                            "Required Skills: Java, React\nToken: rec-job2-4455"
                        )
                    },
                )
                self.assertEqual(j2_resp.status_code, 200, j2_resp.text)
                job2_id = j2_resp.json()["job_id"]
                job_ids.append(job2_id)

                # 1. Save job1
                save1 = client.post(
                    "/recommendations/save",
                    json={"resume_id": resume_id, "job_id": job1_id, "notes": "Good fresher fit"},
                )
                self.assertEqual(save1.status_code, 200, save1.text)
                self.assertFalse(save1.json()["already_saved"])

                # 2. Saving again must report already_saved=True
                save2 = client.post(
                    "/recommendations/save",
                    json={"resume_id": resume_id, "job_id": job1_id},
                )
                self.assertEqual(save2.status_code, 200)
                self.assertTrue(save2.json()["already_saved"])

                # 3. Get filtered recommendations
                recs_resp = client.get(
                    f"/recommendations/{resume_id}",
                    params={"location": "Bengaluru", "max_experience": 1, "role": "Python"},
                )
                self.assertEqual(recs_resp.status_code, 200, recs_resp.text)
                recs = recs_resp.json()["recommendations"]
                self.assertTrue(any(r["job_id"] == job1_id and r["is_saved"] for r in recs))
                self.assertFalse(any(r["job_id"] == job2_id for r in recs))

                # 4. List and delete saved job
                saved_list = client.get(f"/recommendations/saved/{resume_id}")
                self.assertEqual(saved_list.status_code, 200)
                self.assertEqual(saved_list.json()["count"], 1)

                del_saved = client.delete(f"/recommendations/saved/{resume_id}/{job1_id}")
                self.assertEqual(del_saved.status_code, 200)
            finally:
                for jid in job_ids:
                    client.delete(f"/jobs/{jid}")
                if resume_id is not None:
                    client.delete(f"/resumes/{resume_id}")


if __name__ == "__main__":
    unittest.main()
