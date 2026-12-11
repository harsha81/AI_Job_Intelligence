import os
import unittest

from fastapi.testclient import TestClient

os.environ.setdefault("DISABLE_SENTENCE_TRANSFORMERS", "1")

from main import app


class TestInterviewApplicationsAndDashboard(unittest.TestCase):
    def test_interview_generation_and_evaluation_workflow(self):
        created_question_ids: list[int] = []

        with TestClient(app) as client:
            try:
                gen_resp = client.post(
                    "/interview/generate",
                    json={
                        "role": "Python Backend Developer",
                        "num_technical": 2,
                        "num_hr": 1,
                    },
                )
                self.assertEqual(gen_resp.status_code, 200, gen_resp.text)
                gen_data = gen_resp.json()
                self.assertEqual(gen_data["count"], 3)
                created_question_ids = [q["id"] for q in gen_data["questions"]]

                first_q_id = created_question_ids[0]
                eval_resp = client.post(
                    "/interview/evaluate",
                    json={
                        "question_id": first_q_id,
                        "candidate_answer": (
                            "Lists are mutable sequences for dynamic items while tuples "
                            "are immutable and safe for fixed data or dictionary keys."
                        ),
                    },
                )
                self.assertEqual(eval_resp.status_code, 200, eval_resp.text)
                evaluated = eval_resp.json()["question"]
                self.assertIsNotNone(evaluated["score"])
                self.assertTrue(0 <= evaluated["score"] <= 100)
                self.assertTrue(len(evaluated["feedback"]) > 0)
            finally:
                for qid in created_question_ids:
                    client.delete(f"/interview/questions/{qid}")

    def test_application_tracker_and_dashboard_routes(self):
        app_id = None

        with TestClient(app) as client:
            try:
                create_resp = client.post(
                    "/applications",
                    json={
                        "company": "TestCorp AI",
                        "job_title": "Junior Python Developer",
                        "status": "applied",
                        "applied_date": "2026-12-10",
                        "notes": "Submitted portfolio link",
                    },
                )
                self.assertEqual(create_resp.status_code, 200, create_resp.text)
                app_id = create_resp.json()["application_id"]

                patch_resp = client.patch(
                    f"/applications/{app_id}",
                    json={"status": "interview", "interview_date": "2026-12-15T10:30:00"},
                )
                self.assertEqual(patch_resp.status_code, 200, patch_resp.text)
                self.assertEqual(patch_resp.json()["status"], "interview")

                stats_resp = client.get("/applications/stats")
                self.assertEqual(stats_resp.status_code, 200)
                self.assertGreaterEqual(stats_resp.json()["total_applications"], 1)
                self.assertGreaterEqual(stats_resp.json()["interview_opportunities"], 1)

                # Dashboard HTML, summary JSON, and static files
                dash_resp = client.get("/dashboard")
                self.assertEqual(dash_resp.status_code, 200)
                self.assertIn("AI Career Intelligence", dash_resp.text)

                sum_resp = client.get("/dashboard/summary")
                self.assertEqual(sum_resp.status_code, 200)
                self.assertIn("total_resumes", sum_resp.json())

                css_resp = client.get("/static/css/style.css")
                js_resp = client.get("/static/js/app.js")
                self.assertEqual(css_resp.status_code, 200)
                self.assertEqual(js_resp.status_code, 200)
            finally:
                if app_id is not None:
                    client.delete(f"/applications/{app_id}")


if __name__ == "__main__":
    unittest.main()
