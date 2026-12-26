"""One search function per job portal. Each calls the portal's public API and maps the
answer to CollectedJob. None of the APIs filter by date, so the service does that."""

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from app.core.config import get_settings
from app.job_collector import constants
from app.job_collector.model import ApplyModeType
from app.job_collector.schemas import CollectedApplyMode, CollectedJob

PortalSearch = Callable[[httpx.Client, str], list[CollectedJob]]


class PortalNotConfiguredError(Exception):
    """The portal needs an API key that isn't set, so it is skipped."""


def parse_datetime(value: str | int | float | None) -> datetime | None:
    """ISO text (with or without a timezone) or unix seconds -> aware UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, tz=UTC)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:  # Remotive and Jooble send no timezone; treat it as UTC
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _job(
    portal: str,
    keyword: str,
    title: Any,
    url: Any,
    raw: dict[str, Any],
    company: Any,
    location: Any,
    posted: Any,
    deadline: Any = None,
) -> CollectedJob | None:
    """Build a CollectedJob, or None when the portal left out the title or URL.
    raw is the portal's job object, kept as is."""
    if not title or not url:
        return None
    return CollectedJob(
        source_portal=portal,
        job_title=str(title).strip(),
        job_url=str(url),
        raw_response=raw,
        application_deadline=parse_datetime(deadline),
        search_keyword=keyword,
        company=company or None,
        location=location or None,
        posted_at=parse_datetime(posted),
        # None of these APIs give an apply email or instructions: you apply on the job page.
        apply_modes=[CollectedApplyMode(mode=ApplyModeType.URL, apply_url=str(url))],
    )


def _get_json(response: httpx.Response) -> Any:
    response.raise_for_status()
    return response.json()


def search_remotive(client: httpx.Client, keyword: str) -> list[CollectedJob]:
    data = _get_json(
        client.get(
            constants.REMOTIVE_URL,
            params={"search": keyword, "limit": constants.RESULTS_PER_PORTAL},
        )
    )
    jobs = (
        _job(
            constants.REMOTIVE,
            keyword,
            item.get("title"),
            item.get("url"),
            item,
            item.get("company_name"),
            item.get("candidate_required_location"),
            item.get("publication_date"),
        )
        for item in data.get("jobs", [])
        # Remotive's search also matches descriptions, so check the title here too.
        if _matches_keyword(keyword, item.get("title") or "")
    )
    return [job for job in jobs if job]


def search_jobicy(client: httpx.Client, keyword: str) -> list[CollectedJob]:
    data = _get_json(
        client.get(
            constants.JOBICY_URL,
            params={"tag": keyword, "count": constants.RESULTS_PER_PORTAL},
        )
    )
    jobs = (
        _job(
            constants.JOBICY,
            keyword,
            item.get("jobTitle"),
            item.get("url"),
            item,
            item.get("companyName"),
            item.get("jobGeo"),
            item.get("pubDate"),
            deadline=item.get("expiryDate"),  # the only portal that gives a deadline
        )
        for item in data.get("jobs", [])
        # Jobicy's tag filter is loose (it returns e.g. "Android Engineer" for "java"),
        # so check the keyword against the title here too.
        if _matches_keyword(keyword, item.get("jobTitle") or "")
    )
    return [job for job in jobs if job]


def _matches_keyword(keyword: str, *texts: str) -> bool:
    """True when every word of the keyword appears as a whole word in the texts.
    Whole words, so "java" doesn't match "JavaScript". Pass the title and tags, not the
    description: descriptions mention "Java" and "developer" in passing far too often."""
    haystack = " ".join(texts)
    return all(
        re.search(rf"\b{re.escape(word)}\b", haystack, re.IGNORECASE) for word in keyword.split()
    )


def search_arbeitnow(client: httpx.Client, keyword: str) -> list[CollectedJob]:
    # Arbeitnow has no keyword parameter: read the newest pages and match the keyword here.
    jobs: list[CollectedJob] = []
    for page in range(1, constants.ARBEITNOW_MAX_PAGES + 1):
        data = _get_json(client.get(constants.ARBEITNOW_URL, params={"page": page}))
        for item in data.get("data", []):
            tags = " ".join(item.get("tags") or [])
            if not _matches_keyword(keyword, item.get("title") or "", tags):
                continue
            location = "Remote" if item.get("remote") and not item.get("location") else None
            job = _job(
                constants.ARBEITNOW,
                keyword,
                item.get("title"),
                item.get("url"),
                item,
                item.get("company_name"),
                item.get("location") or location,
                item.get("created_at"),
            )
            if job:
                jobs.append(job)
        if not (data.get("links") or {}).get("next"):
            break
    return jobs


def search_jooble(client: httpx.Client, keyword: str) -> list[CollectedJob]:
    settings = get_settings()
    if not settings.jooble_api_key:
        raise PortalNotConfiguredError("API key not set (JOOBLE_API_KEY)")
    data = _get_json(
        client.post(
            constants.JOOBLE_URL.format(api_key=settings.jooble_api_key),
            json={
                "keywords": keyword,
                "location": settings.job_search_location,
                "page": 1,
                "ResultOnPage": constants.RESULTS_PER_PORTAL,
            },
        )
    )
    jobs = (
        _job(
            constants.JOOBLE,
            keyword,
            item.get("title"),
            item.get("link"),
            item,
            item.get("company"),
            item.get("location"),
            item.get("updated"),
        )
        for item in data.get("jobs", [])
    )
    return [job for job in jobs if job]


def search_adzuna(client: httpx.Client, keyword: str) -> list[CollectedJob]:
    settings = get_settings()
    if not settings.adzuna_app_id or not settings.adzuna_app_key:
        raise PortalNotConfiguredError("API key not set (ADZUNA_APP_ID, ADZUNA_APP_KEY)")
    params: dict[str, str | int] = {
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key,
        "what": keyword,
        "results_per_page": constants.RESULTS_PER_PORTAL,
        "sort_by": "date",
    }
    if settings.job_search_location:
        params["where"] = settings.job_search_location
    data = _get_json(
        client.get(
            constants.ADZUNA_URL.format(country=settings.adzuna_country),
            params=params,
            headers={"Accept": "application/json"},
        )
    )
    jobs = (
        _job(
            constants.ADZUNA,
            keyword,
            item.get("title"),
            item.get("redirect_url"),
            item,
            (item.get("company") or {}).get("display_name"),
            (item.get("location") or {}).get("display_name"),
            item.get("created"),
        )
        for item in data.get("results", [])
    )
    return [job for job in jobs if job]


# Searched one by one, in this order.
PORTAL_SEARCHES: dict[str, PortalSearch] = {
    constants.REMOTIVE: search_remotive,
    constants.JOBICY: search_jobicy,
    constants.ARBEITNOW: search_arbeitnow,
    constants.JOOBLE: search_jooble,
    constants.ADZUNA: search_adzuna,
}
