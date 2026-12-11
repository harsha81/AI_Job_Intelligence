import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

os.environ.setdefault("DISABLE_SENTENCE_TRANSFORMERS", "1")

from main import app
from services.job_collector import build_apify_input, build_naukri_apify_input


class TestApifyJobCollector(unittest.TestCase):
    def test_build_apify_input_filters_vs_urls(self):
        filter_payload = build_apify_input(
            keywords="Python FastAPI Fresher",
            location="Hyderabad, India",
            geo_id="105556991",
            distance=25,
            date_posted="pastWeek",
            count=15,
        )
        self.assertEqual(filter_payload["keywords"], "Python FastAPI Fresher")
        self.assertEqual(filter_payload["location"], "Hyderabad, India")
        self.assertEqual(filter_payload["geoId"], "105556991")
        self.assertEqual(filter_payload["distance"], 25)
        self.assertEqual(filter_payload["datePosted"], "pastWeek")
        self.assertEqual(filter_payload["limitPerSource"], 15)
        self.assertNotIn("urls", filter_payload)

        url_payload = build_apify_input(
            keywords="Ignored",
            urls=["https://www.linkedin.com/jobs/search/?keywords=python"],
            count=10,
        )
        self.assertIn("urls", url_payload)
        self.assertNotIn("keywords", url_payload)

        # Swagger placeholder "string" in urls should be ignored so filters still work
        swagger_payload = build_apify_input(
            keywords="Python",
            location="India",
            urls=["string"],
            count=10,
        )
        self.assertNotIn("urls", swagger_payload)
        self.assertEqual(swagger_payload["keywords"], "Python")

        with self.assertRaises(ValueError):
            build_apify_input(urls=["not-a-valid-url"])

    def test_apify_missing_token_and_mocked_fetch_workflow(self):
        created_job_ids: list[int] = []
        sample_dataset = [
            {
                "title": "Junior Python Backend Developer",
                "companyName": "ApifyTest Labs",
                "location": "Hyderabad, India",
                "salary": "6-8 LPA",
                "descriptionText": (
                    "Experience: 0-2 years. Education: B.Tech or MCA. "
                    "Required Skills: Python, FastAPI, MySQL, REST APIs. "
                    "Unique apify test token: apify-9011."
                ),
                "link": "https://www.linkedin.com/jobs/view/9011",
            }
        ]

        with TestClient(app) as client:
            try:
                # 1. Missing token returns 400 clearly
                with patch.dict(os.environ, {"APIFY_API_TOKEN": ""}, clear=False):
                    missing_resp = client.post(
                        "/apify/fetch-jobs",
                        json={"keywords": "Python Developer", "location": "India"},
                    )
                    self.assertEqual(missing_resp.status_code, 400)

                # 2. Mocked Apify call saves jobs cleanly and skips duplicates
                mock_response = MagicMock()
                mock_response.json.return_value = sample_dataset
                mock_response.raise_for_status.return_value = None

                with patch.dict(os.environ, {"APIFY_API_TOKEN": "test_token_123"}, clear=False):
                    with patch("services.job_collector.requests.post", return_value=mock_response) as post_mock:
                        resp1 = client.post(
                            "/apify/fetch-jobs",
                            json={
                                "keywords": "Python FastAPI",
                                "location": "Hyderabad",
                                "geo_id": "105556991",
                                "distance": 25,
                                "date_posted": "pastWeek",
                                "count": 10,
                            },
                        )
                        self.assertEqual(resp1.status_code, 200, resp1.text)
                        data1 = resp1.json()
                        self.assertEqual(data1["actor_id"], "hKByXkMQaC5Qt9UMN")
                        self.assertEqual(data1["fetched_count"], 1)
                        self.assertEqual(data1["inserted"], 1)
                        self.assertEqual(data1["duplicates"], 0)
                        self.assertIn("python", data1["jobs"][0]["required_skills"])
                        self.assertIn("fastapi", data1["jobs"][0]["required_skills"])
                        created_job_ids.append(data1["jobs"][0]["job_id"])

                        sent_json = post_mock.call_args.kwargs["json"]
                        self.assertEqual(sent_json["geoId"], "105556991")
                        self.assertEqual(sent_json["distance"], 25)
                        self.assertEqual(sent_json["datePosted"], "pastWeek")

                        # Second call with same item detects duplicate
                        resp2 = client.post(
                            "/apify/fetch-jobs",
                            json={"keywords": "Python FastAPI", "location": "Hyderabad"},
                        )
                        self.assertEqual(resp2.status_code, 200)
                        self.assertEqual(resp2.json()["inserted"], 0)
                        self.assertEqual(resp2.json()["duplicates"], 1)
            finally:
                for jid in created_job_ids:
                    client.delete(f"/jobs/{jid}")

    def test_naukri_input_and_mocked_fetch_workflow(self):
        created_job_ids: list[int] = []
        naukri_payload = build_naukri_apify_input(
            keywords="Python FastAPI Developer",
            location="Bengaluru",
            sort="f",
            wfh_type=["2", "3"],
            job_age="7",
            experience=1,
            limit=15,
        )
        self.assertEqual(naukri_payload["keywords"], "Python FastAPI Developer")
        self.assertEqual(naukri_payload["location"], "Bengaluru")
        self.assertEqual(naukri_payload["sort"], "f")
        self.assertEqual(naukri_payload["wfhType"], ["2", "3"])
        self.assertEqual(naukri_payload["jobAge"], "7")
        self.assertEqual(naukri_payload["experience"], 1)
        self.assertEqual(naukri_payload["limit"], 15)

        with self.assertRaises(ValueError):
            build_naukri_apify_input()

        naukri_dataset = [
            {
                "id": "120526099999",
                "title": "Python Backend Developer (Naukri)",
                "url": "https://www.naukri.com/job-listings-python-99999",
                "company": {"name": "NaukriTest Tech"},
                "salary": {"label": "6-10 Lacs", "currency": "INR"},
                "experience": {"text": "0-2 Yrs", "minimum": "0", "maximum": "2"},
                "description": {
                    "full": "<p>Build backend services with Python, FastAPI, and MySQL. Token: naukri-9022.</p>"
                },
                "education": {"ug": ["B.Tech"], "pg": ["MCA"]},
                "skills": {"preferred": ["Python", "FastAPI", "MySQL"], "other": ["Docker"]},
                "locations": [{"label": "Bengaluru"}],
                "wfhType": "3",
            }
        ]

        with TestClient(app) as client:
            try:
                status_resp = client.get("/apify/status")
                self.assertEqual(status_resp.status_code, 200)
                self.assertEqual(status_resp.json()["naukri_actor_id"], "U5tcRMY1heBYd1FYF")

                mock_response = MagicMock()
                mock_response.ok = True
                mock_response.json.return_value = naukri_dataset

                with patch.dict(os.environ, {"APIFY_API_TOKEN": "test_token_123"}, clear=False):
                    with patch("services.job_collector.requests.post", return_value=mock_response) as post_mock:
                        resp1 = client.post(
                            "/apify/fetch-naukri-jobs",
                            json={
                                "keywords": "Python FastAPI Developer",
                                "location": "Bengaluru",
                                "experience": 1,
                                "wfh_type": ["3"],
                                "job_age": "7",
                                "limit": 10,
                            },
                        )
                        self.assertEqual(resp1.status_code, 200, resp1.text)
                        data1 = resp1.json()
                        self.assertEqual(data1["actor_id"], "U5tcRMY1heBYd1FYF")
                        self.assertEqual(data1["source"], "apify_naukri")
                        self.assertEqual(data1["inserted"], 1)
                        self.assertEqual(data1["duplicates"], 0)
                        self.assertIn("python", data1["jobs"][0]["required_skills"])
                        self.assertIn("fastapi", data1["jobs"][0]["required_skills"])
                        self.assertIn("Hybrid", data1["jobs"][0]["location"])
                        created_job_ids.append(data1["jobs"][0]["job_id"])

                        called_url = post_mock.call_args.args[0]
                        self.assertIn("U5tcRMY1heBYd1FYF", called_url)

                        # Re-fetching the same Naukri job should be detected as duplicate
                        resp2 = client.post(
                            "/apify/fetch-naukri-jobs",
                            json={"keywords": "Python FastAPI Developer", "location": "Bengaluru"},
                        )
                        self.assertEqual(resp2.status_code, 200)
                        self.assertEqual(resp2.json()["inserted"], 0)
                        self.assertEqual(resp2.json()["duplicates"], 1)
            finally:
                for jid in created_job_ids:
                    client.delete(f"/jobs/{jid}")


if __name__ == "__main__":
    unittest.main()
