from io import BytesIO
import unittest

from docx import Document
from fastapi.testclient import TestClient

from database.crud import save_job
from database.db import get_connection
from main import app
from services.jd_parser import parse_job_description


SAMPLE_JD_TEXT = """
Job Title: Python Backend Developer
Company: Apex Cloud
Location: Hyderabad
Salary: 8-12 LPA
Experience: 1-3 years of experience in backend systems.
Education: B.Tech or MCA in Computer Science.

Required Skills:
Python, FastAPI, REST APIs, MySQL, Git

Preferred Skills:
Docker, AWS, ChromaDB
"""


def build_jd_docx(text: str) -> bytes:
    doc = Document()
    for line in text.strip().splitlines():
        doc.add_paragraph(line)
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


class TestJDParser(unittest.TestCase):
    def test_parse_job_description_fields_and_skills_split(self):
        parsed = parse_job_description(SAMPLE_JD_TEXT)

        self.assertEqual(parsed["title"], "Python Backend Developer")
        self.assertEqual(parsed["company"], "Apex Cloud")
        self.assertEqual(parsed["location"], "Hyderabad")
        self.assertEqual(parsed["salary"], "8-12 LPA")
        self.assertEqual(parsed["experience_required"], "1-3 years")
        self.assertEqual(parsed["min_experience_years"], 1)
        self.assertEqual(parsed["max_experience_years"], 3)
        self.assertIn("B.Tech", parsed["education_required"])
        self.assertIn("MCA", parsed["education_required"])

        self.assertIn("python", parsed["required_skills"])
        self.assertIn("fastapi", parsed["required_skills"])
        self.assertIn("mysql", parsed["required_skills"])
        self.assertNotIn("docker", parsed["required_skills"])

        self.assertIn("docker", parsed["preferred_skills"])
        self.assertIn("aws", parsed["preferred_skills"])
        self.assertIn("chromadb", parsed["preferred_skills"])

    def test_fresher_and_plus_years_experience(self):
        fresher = parse_job_description("Backend Intern\nFreshers with Python and SQL skills.")
        self.assertEqual(fresher["experience_required"], "Fresher / Entry-level")
        self.assertEqual(fresher["min_experience_years"], 0)
        self.assertEqual(fresher["max_experience_years"], 1)

        senior = parse_job_description("Senior Engineer\n3+ years building Python APIs.")
        self.assertEqual(senior["experience_required"], "3+ years")
        self.assertEqual(senior["min_experience_years"], 3)
        self.assertIsNone(senior["max_experience_years"])

        min_paren = parse_job_description("Backend Role\nMinimum 3 Year(s) Of Experience Is Required.")
        self.assertEqual(min_paren["min_experience_years"], 3)
        self.assertIsNone(min_paren["max_experience_years"])

        labeled_range = parse_job_description("Junior Role\nExperience: 0-1\nRequired Skills: Python")
        self.assertEqual(labeled_range["experience_required"], "0-1 years")
        self.assertEqual(labeled_range["min_experience_years"], 0)
        self.assertEqual(labeled_range["max_experience_years"], 1)

        labeled_single = parse_job_description("Senior Data Scientist\nExperience: 10 Years")
        self.assertEqual(labeled_single["min_experience_years"], 10)


class TestJobsAPI(unittest.TestCase):
    def test_create_upload_filter_and_delete_job(self):
        created_job_ids: list[int] = []
        unique_text_jd = SAMPLE_JD_TEXT + "\nReference: test-jd-text-7701"
        unique_docx_jd = build_jd_docx(
            "Job Title: AI Engineer\nCompany: DataLabs\nLocation: Remote\n"
            "Required Skills: Python, LangChain, LLM, SQL\nReference: test-jd-doc-7702"
        )

        with TestClient(app) as client:
            try:
                # 1. Create from text
                resp1 = client.post("/jobs", json={"description": unique_text_jd})
                self.assertEqual(resp1.status_code, 200, resp1.text)
                job1 = resp1.json()
                self.assertFalse(job1["is_duplicate"])
                self.assertEqual(job1["title"], "Python Backend Developer")
                self.assertIn("python", job1["required_skills"])
                self.assertIn("docker", job1["preferred_skills"])
                created_job_ids.append(job1["job_id"])

                # 2. Verify job_skills rows were inserted in MySQL
                conn = get_connection()
                cur = conn.cursor()
                cur.execute(
                    "SELECT COUNT(*) FROM job_skills WHERE job_id = %s",
                    (job1["job_id"],),
                )
                skill_count = cur.fetchone()[0]
                cur.close()
                conn.close()
                self.assertGreaterEqual(skill_count, 5)

                # 3. Duplicate text JD should return existing ID
                dup_resp = client.post("/jobs", json={"description": unique_text_jd})
                self.assertEqual(dup_resp.status_code, 200)
                self.assertTrue(dup_resp.json()["is_duplicate"])
                self.assertEqual(dup_resp.json()["job_id"], job1["job_id"])

                # 4. Upload DOCX JD
                upload_resp = client.post(
                    "/jobs/upload",
                    files={
                        "file": (
                            "ai_engineer_jd.docx",
                            unique_docx_jd,
                            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        )
                    },
                )
                self.assertEqual(upload_resp.status_code, 200, upload_resp.text)
                job2 = upload_resp.json()
                self.assertEqual(job2["source"], "upload")
                self.assertEqual(job2["location"], "Remote")
                self.assertIn("langchain", job2["required_skills"])
                created_job_ids.append(job2["job_id"])

                # 5. Filter jobs by skill & location
                filter_resp = client.get("/jobs", params={"location": "Remote", "skill": "langchain"})
                self.assertEqual(filter_resp.status_code, 200)
                filtered_ids = [j["id"] for j in filter_resp.json()["jobs"]]
                self.assertIn(job2["job_id"], filtered_ids)
                self.assertNotIn(job1["job_id"], filtered_ids)

                # 6. Fetch single job
                get_resp = client.get(f"/jobs/{job1['job_id']}")
                self.assertEqual(get_resp.status_code, 200)
                self.assertEqual(get_resp.json()["company"], "Apex Cloud")
            finally:
                for jid in created_job_ids:
                    del_resp = client.delete(f"/jobs/{jid}")
                    self.assertEqual(del_resp.status_code, 200)

    def test_cleanup_expired_fetched_jobs(self):
        old_job_id = None
        with TestClient(app) as client:
            try:
                old_job = parse_job_description(
                    "Job Title: Old LinkedIn Job\nCompany: OldCo\n"
                    "Required Skills: Python\nToken: expired-job-31days"
                )
                old_job_id = save_job(old_job, source="apify_linkedin")["job_id"]

                conn = get_connection()
                cur = conn.cursor()
                cur.execute(
                    "UPDATE jobs SET created_at = DATE_SUB(NOW(), INTERVAL 31 DAY) WHERE id = %s",
                    (old_job_id,),
                )
                conn.commit()
                cur.close()
                conn.close()

                cleanup_resp = client.delete("/jobs/cleanup-expired", params={"days": 30})
                self.assertEqual(cleanup_resp.status_code, 200, cleanup_resp.text)
                self.assertGreaterEqual(cleanup_resp.json()["deleted_count"], 1)

                check_resp = client.get(f"/jobs/{old_job_id}")
                self.assertEqual(check_resp.status_code, 404)
                old_job_id = None
            finally:
                if old_job_id is not None:
                    client.delete(f"/jobs/{old_job_id}")

    def test_cleanup_duplicate_jobs_and_tracking_url_dedup(self):
        created_job_ids: list[int] = []
        with TestClient(app) as client:
            try:
                # Insert two near-duplicate jobs simulating different LinkedIn refId tracking URLs
                j1 = parse_job_description(
                    "Job Title: Cleanup Dup Test Engineer\n"
                    "Company: DupTest Labs\n"
                    "Location: Pune\n"
                    "Source URL: https://in.linkedin.com/jobs/view/123?refId=aaa111\n\n"
                    "Required Skills: Python, FastAPI, MySQL\nToken: dup-cleanup-7710"
                )
                j2 = parse_job_description(
                    "Job Title: Cleanup Dup Test Engineer\n"
                    "Company: DupTest Labs\n"
                    "Location: Pune\n"
                    "Source URL: https://in.linkedin.com/jobs/view/123?refId=bbb222\n\n"
                    "Required Skills: Python, FastAPI, MySQL\nToken: dup-cleanup-7710"
                )
                res1 = save_job(j1, source="apify_linkedin")
                res2 = save_job(j2, source="apify_linkedin")
                created_job_ids.append(res1["job_id"])
                # Because Source URL lines are ignored in content_hash, res2 is already prevented on save!
                self.assertTrue(res2["is_duplicate"])
                self.assertEqual(res1["job_id"], res2["job_id"])

                # Now simulate an existing near-duplicate row with slightly altered body text
                conn = get_connection()
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO jobs (title, company, location, raw_text, source, content_hash)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        "Cleanup Dup Test Engineer",
                        "DupTest Labs",
                        "Pune",
                        "Updated applicant count. Required Skills: Python, FastAPI",
                        "apify_linkedin",
                        "manual-legacy-dup-hash-7710",
                    ),
                )
                conn.commit()
                dup_id = cur.lastrowid
                created_job_ids.append(dup_id)
                cur.close()
                conn.close()

                cleanup_resp = client.delete("/jobs/cleanup-duplicates")
                self.assertEqual(cleanup_resp.status_code, 200, cleanup_resp.text)
                cleanup_data = cleanup_resp.json()
                self.assertGreaterEqual(cleanup_data["removed_count"], 1)
                self.assertIn(dup_id, cleanup_data["removed_job_ids"])

                # Kept job remains; duplicate is gone
                self.assertEqual(client.get(f"/jobs/{res1['job_id']}").status_code, 200)
                self.assertEqual(client.get(f"/jobs/{dup_id}").status_code, 404)
                created_job_ids = [res1["job_id"]]
            finally:
                for jid in created_job_ids:
                    client.delete(f"/jobs/{jid}")

    def test_apply_url_and_fetch_cooldown_endpoint(self):
        created_job_id = None
        with TestClient(app) as client:
            try:
                jd_with_url = (
                    "Job Title: Cooldown Test Engineer\n"
                    "Company: TestURL Labs\n"
                    "Location: Bengaluru\n"
                    "Source URL: https://www.naukri.com/job-listings-test-9991\n\n"
                    "Required Skills: Python, FastAPI\nToken: cooldown-url-9991"
                )
                parsed = parse_job_description(jd_with_url)
                created_job_id = save_job(parsed, source="apify_naukri")["job_id"]

                job_resp = client.get(f"/jobs/{created_job_id}")
                self.assertEqual(job_resp.status_code, 200)
                self.assertEqual(
                    job_resp.json().get("apply_url"),
                    "https://www.naukri.com/job-listings-test-9991",
                )

                cooldown_resp = client.get("/jobs/fetch-cooldown")
                self.assertEqual(cooldown_resp.status_code, 200, cooldown_resp.text)
                cd = cooldown_resp.json()
                self.assertEqual(cd["cooldown_days"], 5)
                self.assertTrue(cd["naukri"]["in_cooldown"])
                self.assertGreaterEqual(cd["naukri"]["remaining_days"], 1)
                self.assertLessEqual(cd["naukri"]["remaining_days"], 5)
            finally:
                if created_job_id is not None:
                    client.delete(f"/jobs/{created_job_id}")


if __name__ == "__main__":
    unittest.main()
