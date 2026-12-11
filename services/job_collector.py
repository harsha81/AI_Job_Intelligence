import os
import re

from dotenv import load_dotenv
import requests

from services.jd_parser import parse_job_description

load_dotenv()

APIFY_ACTOR_ID = "hKByXkMQaC5Qt9UMN"
NAUKRI_APIFY_ACTOR_ID = "U5tcRMY1heBYd1FYF"
APIFY_RUN_SYNC_URL = (
    f"https://api.apify.com/v2/acts/{APIFY_ACTOR_ID}/run-sync-get-dataset-items"
)


def _apify_run_sync_url(actor_id: str) -> str:
    """Build the Apify synchronous run-and-get-dataset endpoint URL for an actor."""
    return f"https://api.apify.com/v2/acts/{actor_id}/run-sync-get-dataset-items"


def is_apify_configured() -> bool:
    """Return True if a non-placeholder APIFY_API_TOKEN is set in .env."""
    token = os.getenv("APIFY_API_TOKEN", "").strip()
    return bool(token and token != "your_apify_api_token")


def build_apify_input(
    keywords: str | None = None,
    location: str | None = None,
    geo_id: str | None = None,
    distance: int | None = None,
    date_posted: str | None = None,
    urls: list[str] | None = None,
    count: int = 20,
    scrape_company: bool = False,
) -> dict:
    """
    Build the input payload for Apify actor hKByXkMQaC5Qt9UMN (LinkedIn Jobs Scraper).
    Search filters (keywords, location, geoId, distance, datePosted) are used when no urls are given.
    """
    payload: dict = {
        "limitPerSource": count,
        "scrapeCompany": scrape_company,
    }

    cleaned_urls = [u.strip() for u in (urls or []) if u and u.strip() and u.strip().lower() != "string"]
    if cleaned_urls:
        invalid_urls = [u for u in cleaned_urls if not u.startswith(("http://", "https://"))]
        if invalid_urls:
            raise ValueError(
                f"Invalid LinkedIn search URL(s): {', '.join(invalid_urls)}. URLs must start with http:// or https://."
            )
        payload["urls"] = cleaned_urls
        return payload

    if not keywords and not location and not geo_id:
        raise ValueError(
            "Provide either search URLs or at least one filter (keywords, location, or geo_id)."
        )

    if keywords and keywords.strip():
        payload["keywords"] = keywords.strip()
    if location and location.strip():
        payload["location"] = location.strip()
    if geo_id and geo_id.strip():
        payload["geoId"] = geo_id.strip()
    if distance is not None:
        payload["distance"] = distance
    if date_posted and date_posted.strip():
        payload["datePosted"] = date_posted.strip()

    return payload


def _run_apify_actor(
    actor_id: str,
    actor_input: dict,
    limit: int = 20,
    timeout_seconds: int = 120,
) -> list[dict]:
    """Run any Apify actor synchronously and return raw dataset items."""
    if not is_apify_configured():
        raise ValueError(
            "APIFY_API_TOKEN is missing in .env. Add your Apify API token to fetch jobs."
        )

    token = os.getenv("APIFY_API_TOKEN", "").strip()
    response = requests.post(
        _apify_run_sync_url(actor_id),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        params={"limit": limit},
        json=actor_input,
        timeout=timeout_seconds,
    )
    if not response.ok:
        try:
            err_msg = response.json().get("error", {}).get("message") or response.text
        except Exception:
            err_msg = response.text
        raise RuntimeError(f"Apify HTTP {response.status_code}: {err_msg}")
    data = response.json()
    return data if isinstance(data, list) else []


def fetch_apify_linkedin_jobs(actor_input: dict, timeout_seconds: int = 120) -> list[dict]:
    """Run Apify LinkedIn Jobs Scraper synchronously and return raw dataset items."""
    return _run_apify_actor(
        actor_id=APIFY_ACTOR_ID,
        actor_input=actor_input,
        limit=actor_input.get("limitPerSource", 20),
        timeout_seconds=timeout_seconds,
    )


def build_naukri_apify_input(
    keywords: str | None = None,
    location: str | None = None,
    sort: str = "r",
    wfh_type: list[str] | None = None,
    job_age: str | None = None,
    experience: int | None = None,
    job_post_type: list[str] | None = None,
    limit: int = 20,
    url_param: list[dict] | None = None,
) -> dict:
    """
    Build the input payload for Apify actor U5tcRMY1heBYd1FYF (Naukri Jobs Scraper).
    Supports keywords, location, sort ('r'/'f'), wfhType ('0','2','3'), jobAge, experience, jobPostType, and limit.
    """
    cleaned_params = [
        {"key": str(p["key"]).strip(), "value": str(p["value"]).strip()}
        for p in (url_param or [])
        if isinstance(p, dict) and str(p.get("key", "")).strip()
    ]
    if not (keywords and keywords.strip()) and not (location and location.strip()) and not cleaned_params:
        raise ValueError(
            "Provide at least one filter (keywords, location, or url_param) for Naukri search."
        )

    payload: dict = {
        "limit": limit,
        "sort": sort if sort in ("r", "f") else "r",
    }
    if keywords and keywords.strip():
        payload["keywords"] = keywords.strip()
    if location and location.strip():
        payload["location"] = location.strip()
    if wfh_type:
        valid_wfh = [str(w).strip() for w in wfh_type if str(w).strip() in ("0", "2", "3")]
        if valid_wfh:
            payload["wfhType"] = valid_wfh
    if job_age and str(job_age).strip() in ("1", "3", "7", "15", "30"):
        payload["jobAge"] = str(job_age).strip()
    if experience is not None:
        payload["experience"] = experience
    if job_post_type:
        valid_post_types = [str(p).strip() for p in job_post_type if str(p).strip() in ("1", "2")]
        if valid_post_types:
            payload["jobPostType"] = valid_post_types
    if cleaned_params:
        payload["urlParam"] = cleaned_params

    return payload


def fetch_apify_naukri_jobs(actor_input: dict, timeout_seconds: int = 120) -> list[dict]:
    """Run Apify Naukri Jobs Scraper (U5tcRMY1heBYd1FYF) synchronously and return raw dataset items."""
    return _run_apify_actor(
        actor_id=NAUKRI_APIFY_ACTOR_ID,
        actor_input=actor_input,
        limit=actor_input.get("limit", 20),
        timeout_seconds=timeout_seconds,
    )


def _strip_html(text: str) -> str:
    """Remove basic HTML tags from scraped LinkedIn descriptions."""
    no_tags = re.sub(r"<[^>]+>", " ", text)
    return " ".join(no_tags.split())


def normalize_apify_job(item: dict) -> dict | None:
    """Convert a raw Apify LinkedIn job item into our parsed job dictionary."""
    title = (item.get("title") or "").strip()
    company = (item.get("companyName") or item.get("company") or "").strip() or None
    location = (item.get("location") or "").strip() or None

    raw_salary = item.get("salary") or item.get("salaryInfo")
    if isinstance(raw_salary, list):
        salary = " - ".join(str(s) for s in raw_salary if s) or None
    else:
        salary = str(raw_salary).strip() if raw_salary else None

    raw_desc = (
        item.get("descriptionText")
        or item.get("description")
        or item.get("jobDescription")
        or ""
    )
    clean_desc = _strip_html(str(raw_desc))

    if not clean_desc and not title:
        return None

    job_url = item.get("link") or item.get("jobUrl") or item.get("url") or ""
    full_text = f"Job Title: {title}\n"
    if company:
        full_text += f"Company: {company}\n"
    if location:
        full_text += f"Location: {location}\n"
    if salary:
        full_text += f"Salary: {salary}\n"
    if job_url:
        full_text += f"Source URL: {job_url}\n"
    full_text += f"\n{clean_desc or title}"

    return parse_job_description(
        full_text,
        title=title or None,
        company=company,
        location=location,
        salary=salary,
    )


def _extract_naukri_location(item: dict) -> str | None:
    """Extract readable location string from Naukri's locations list or fallback location field."""
    raw_locs = item.get("locations")
    labels: list[str] = []
    if isinstance(raw_locs, list):
        for loc in raw_locs:
            if isinstance(loc, dict) and loc.get("label"):
                labels.append(str(loc["label"]).strip())
            elif isinstance(loc, str) and loc.strip():
                labels.append(loc.strip())
    if labels:
        location = ", ".join(dict.fromkeys(labels))
    else:
        raw_loc = item.get("location")
        location = str(raw_loc).strip() if raw_loc else None

    wfh_map = {"2": "Remote", "3": "Hybrid"}
    wfh_label = wfh_map.get(str(item.get("wfhType") or "").strip())
    if wfh_label and (not location or wfh_label.lower() not in location.lower()):
        location = f"{location} ({wfh_label})" if location else wfh_label
    return location


def normalize_naukri_job(item: dict) -> dict | None:
    """Convert a raw Apify Naukri job item (actor U5tcRMY1heBYd1FYF) into a parsed job dict."""
    title = (item.get("title") or item.get("jobTitle") or "").strip()

    raw_company = item.get("company")
    if isinstance(raw_company, dict):
        company = (raw_company.get("name") or "").strip() or None
    else:
        company = (item.get("companyName") or (str(raw_company) if raw_company else "")).strip() or None

    location = _extract_naukri_location(item)

    raw_salary = item.get("salary")
    if isinstance(raw_salary, dict):
        salary = (raw_salary.get("label") or "").strip() or None
        if not salary and (raw_salary.get("minimum") or raw_salary.get("maximum")):
            currency = raw_salary.get("currency") or "INR"
            salary = f"{raw_salary.get('minimum', '')}-{raw_salary.get('maximum', '')} {currency}".strip("-")
    elif isinstance(raw_salary, list):
        salary = " - ".join(str(s) for s in raw_salary if s) or None
    else:
        salary = str(raw_salary).strip() if raw_salary else None

    raw_exp = item.get("experience")
    exp_text = None
    exp_min = None
    exp_max = None
    if isinstance(raw_exp, dict):
        exp_text = (raw_exp.get("text") or "").strip() or None
        try:
            exp_min = int(raw_exp["minimum"]) if raw_exp.get("minimum") is not None else None
        except (TypeError, ValueError):
            exp_min = None
        try:
            exp_max = int(raw_exp["maximum"]) if raw_exp.get("maximum") is not None else None
        except (TypeError, ValueError):
            exp_max = None
    elif raw_exp:
        exp_text = str(raw_exp).strip()

    raw_desc = item.get("description")
    if isinstance(raw_desc, dict):
        desc_source = raw_desc.get("full") or raw_desc.get("short") or ""
    else:
        desc_source = item.get("jobDescription") or item.get("descriptionText") or raw_desc or ""
    clean_desc = _strip_html(str(desc_source))

    if not clean_desc and not title:
        return None

    # Include structured Naukri skills and education in text so JD parser extracts them uniformly
    req_skill_names: list[str] = []
    pref_skill_names: list[str] = []
    raw_skills = item.get("skills")
    if isinstance(raw_skills, dict):
        req_skill_names = [str(s).strip() for s in (raw_skills.get("preferred") or []) if str(s).strip()]
        pref_skill_names = [str(s).strip() for s in (raw_skills.get("other") or []) if str(s).strip()]
    elif isinstance(raw_skills, list):
        req_skill_names = [str(s).strip() for s in raw_skills if str(s).strip()]

    edu_terms: list[str] = []
    raw_edu = item.get("education")
    if isinstance(raw_edu, dict):
        for level in ("ug", "pg", "ppg"):
            edu_terms.extend(str(e).strip() for e in (raw_edu.get(level) or []) if str(e).strip())

    job_url = item.get("url") or item.get("jobUrl") or ""
    full_text = f"Job Title: {title}\n"
    if company:
        full_text += f"Company: {company}\n"
    if location:
        full_text += f"Location: {location}\n"
    if salary:
        full_text += f"Salary: {salary}\n"
    if exp_text:
        full_text += f"Experience: {exp_text}\n"
    if edu_terms:
        full_text += f"Education: {', '.join(edu_terms)}\n"
    if job_url:
        full_text += f"Source URL: {job_url}\n"
    if req_skill_names:
        full_text += f"\nRequired Skills:\n{', '.join(req_skill_names)}\n"
    if pref_skill_names:
        full_text += f"\nPreferred Skills:\n{', '.join(pref_skill_names)}\n"
    full_text += f"\n{clean_desc or title}"

    parsed = parse_job_description(
        full_text,
        title=title or None,
        company=company,
        location=location,
        salary=salary,
    )
    if parsed.get("min_experience_years") is None and exp_min is not None:
        parsed["min_experience_years"] = exp_min
        parsed["max_experience_years"] = exp_max
        if not parsed.get("experience_required"):
            parsed["experience_required"] = exp_text or (
                f"{exp_min}-{exp_max} years" if exp_max is not None else f"{exp_min}+ years"
            )
    return parsed
