from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from database.crud import delete_expired_fetched_jobs, save_job
from services.job_collector import (
    APIFY_ACTOR_ID,
    NAUKRI_APIFY_ACTOR_ID,
    build_apify_input,
    build_naukri_apify_input,
    fetch_apify_linkedin_jobs,
    fetch_apify_naukri_jobs,
    is_apify_configured,
    normalize_apify_job,
    normalize_naukri_job,
)

router = APIRouter(prefix="/apify", tags=["Apify Jobs (LinkedIn & Naukri)"])

DatePostedOption = Literal["anyTime", "past24Hours", "pastWeek", "pastMonth"]
NaukriSortOption = Literal["r", "f"]
NaukriJobAgeOption = Literal["1", "3", "7", "15", "30"]


class ApifyJobSearchRequest(BaseModel):
    keywords: str | None = Field(
        default=None,
        description="Search keywords (put experience, job type, workplace, salary here if needed)",
    )
    location: str | None = Field(default=None, description="Location text (e.g. Hyderabad, India)")
    geo_id: str | None = Field(default=None, description="LinkedIn Geo ID (overrides location if set)")
    distance: int | None = Field(default=None, ge=0, le=200, description="Distance in miles")
    date_posted: DatePostedOption | None = Field(default="pastWeek")
    urls: list[str] | None = Field(
        default=None,
        description="Optional LinkedIn search URLs. Search filters above are used only when urls is empty.",
    )
    count: int = Field(default=10, ge=1, le=200, description="Max jobs to fetch from Apify")
    scrape_company: bool = Field(default=False)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "keywords": "Python Backend Developer",
                    "location": "India",
                    "geo_id": None,
                    "distance": None,
                    "date_posted": "pastWeek",
                    "urls": [],
                    "count":100,
                    "scrape_company": False,
                }
            ]
        }
    }


class NaukriUrlParam(BaseModel):
    key: str = Field(..., min_length=1)
    value: str = Field(...)


class NaukriJobSearchRequest(BaseModel):
    keywords: str | None = Field(
        default=None,
        description="Skills, designations, or companies (e.g. Python Backend Developer)",
    )
    location: str | None = Field(default=None, description="Preferred location (e.g. Mumbai, Bengaluru)")
    sort: NaukriSortOption = Field(default="r", description="'r' for Relevance, 'f' for Date")
    wfh_type: list[Literal["0", "2", "3"]] | None = Field(
        default=None,
        description="Work mode: '0' Office, '2' Remote, '3' Hybrid",
    )
    job_age: NaukriJobAgeOption | None = Field(
        default="7",
        description="Posting freshness in days: '1', '3', '7', '15', or '30'",
    )
    experience: int | None = Field(default=None, ge=0, le=30, description="Years of experience (0-30)")
    job_post_type: list[Literal["1", "2"]] | None = Field(
        default=None,
        description="Poster type: '1' Company Jobs, '2' Consultant Jobs",
    )
    limit: int = Field(default=20, ge=1, le=200, description="Max Naukri jobs to fetch")
    url_param: list[NaukriUrlParam] | None = Field(default=None, description="Optional advanced Naukri URL params")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "keywords": "Python FastAPI Developer",
                    "location": "Bengaluru",
                    "sort": "r",
                    "wfh_type": ["2", "3"],
                    "job_age": "7",
                    "experience": 1,
                    "limit": 20,
                }
            ]
        }
    }


def _persist_scraped_jobs(raw_items: list[dict], normalizer, source: str, actor_id: str, expired_removed: int) -> dict:
    """Normalize scraped Apify job records, deduplicate/save into MySQL, and build response."""
    inserted = 0
    duplicates = 0
    saved_jobs: list[dict] = []

    for item in raw_items:
        parsed = normalizer(item)
        if not parsed:
            continue

        result = save_job(parsed, source=source)
        if result["is_duplicate"]:
            duplicates += 1
        else:
            inserted += 1

        saved_jobs.append(
            {
                "job_id": result["job_id"],
                "is_duplicate": result["is_duplicate"],
                "title": parsed["title"],
                "company": parsed.get("company"),
                "location": parsed.get("location"),
                "required_skills": parsed.get("required_skills", []),
            }
        )

    return {
        "actor_id": actor_id,
        "source": source,
        "expired_removed": expired_removed,
        "fetched_count": len(raw_items),
        "inserted": inserted,
        "duplicates": duplicates,
        "jobs": saved_jobs,
    }


@router.get("/status")
def apify_status():
    """Check whether APIFY_API_TOKEN is configured in .env and return supported actor IDs."""
    return {
        "configured": is_apify_configured(),
        "actor_id": APIFY_ACTOR_ID,
        "naukri_actor_id": NAUKRI_APIFY_ACTOR_ID,
        "actors": {
            "linkedin": APIFY_ACTOR_ID,
            "naukri": NAUKRI_APIFY_ACTOR_ID,
        },
    }


@router.post("/fetch-jobs")
def fetch_linkedin_jobs(payload: ApifyJobSearchRequest):
    """Fetch LinkedIn jobs via Apify actor hKByXkMQaC5Qt9UMN and save them into MySQL."""
    expired_removed = delete_expired_fetched_jobs(days=30)

    try:
        actor_input = build_apify_input(
            keywords=payload.keywords,
            location=payload.location,
            geo_id=payload.geo_id,
            distance=payload.distance,
            date_posted=payload.date_posted,
            urls=payload.urls,
            count=payload.count,
            scrape_company=payload.scrape_company,
        )
        raw_items = fetch_apify_linkedin_jobs(actor_input)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apify request failed: {e}")

    return _persist_scraped_jobs(
        raw_items=raw_items,
        normalizer=normalize_apify_job,
        source="apify_linkedin",
        actor_id=APIFY_ACTOR_ID,
        expired_removed=expired_removed,
    )


@router.post("/fetch-naukri-jobs")
def fetch_naukri_jobs(payload: NaukriJobSearchRequest):
    """Fetch Naukri jobs via Apify actor U5tcRMY1heBYd1FYF and save them into MySQL."""
    expired_removed = delete_expired_fetched_jobs(days=30)

    try:
        actor_input = build_naukri_apify_input(
            keywords=payload.keywords,
            location=payload.location,
            sort=payload.sort,
            wfh_type=payload.wfh_type,
            job_age=payload.job_age,
            experience=payload.experience,
            job_post_type=payload.job_post_type,
            limit=payload.limit,
            url_param=[p.model_dump() for p in payload.url_param] if payload.url_param else None,
        )
        raw_items = fetch_apify_naukri_jobs(actor_input)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apify Naukri request failed: {e}")

    return _persist_scraped_jobs(
        raw_items=raw_items,
        normalizer=normalize_naukri_job,
        source="apify_naukri",
        actor_id=NAUKRI_APIFY_ACTOR_ID,
        expired_removed=expired_removed,
    )
