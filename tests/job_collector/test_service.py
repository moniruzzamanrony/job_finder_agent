from datetime import UTC, datetime, timedelta

import httpx

from app.job_collector.constants import SEARCH_KEYWORD
from app.job_collector.job_portals import PortalNotConfiguredError
from app.job_collector.schemas import CollectedJob
from app.job_collector.service import JobCollectorService

NOW = datetime.now(UTC)


def make_job(portal: str, url: str, days_ago: float | None) -> CollectedJob:
    return CollectedJob(
        source_portal=portal,
        job_title="Java Developer",
        job_url=url,
        search_keyword=SEARCH_KEYWORD,
        raw_response={},
        posted_at=None if days_ago is None else NOW - timedelta(days=days_ago),
    )


def collect(searches: dict, last_days: int = 7):  # type: ignore[no-untyped-def, type-arg]
    client = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))
    return JobCollectorService(portal_searches=searches, client=client).collect(last_days)


def test_searches_every_portal_and_keeps_jobs_from_last_days_newest_first() -> None:
    calls: list[str] = []

    def portal_a(_client: httpx.Client, keyword: str) -> list[CollectedJob]:
        calls.append(f"a:{keyword}")
        return [
            make_job("a", "https://a/old", days_ago=10),  # older than last_days
            make_job("a", "https://a/new", days_ago=1),
            make_job("a", "https://a/undated", days_ago=None),
        ]

    def portal_b(_client: httpx.Client, keyword: str) -> list[CollectedJob]:
        calls.append(f"b:{keyword}")
        return [
            make_job("b", "https://b/1", days_ago=0.5),
            make_job("b", "https://b/1", days_ago=0.5),  # duplicate
        ]

    result = collect({"a": portal_a, "b": portal_b}, last_days=7)

    assert calls == [f"a:{SEARCH_KEYWORD}", f"b:{SEARCH_KEYWORD}"]  # one by one, in order
    assert [job.job_url for job in result.jobs] == ["https://b/1", "https://a/new"]
    assert result.total == 2
    assert result.search_keyword == SEARCH_KEYWORD
    assert [(p.portal, p.found, p.error) for p in result.portals] == [
        ("a", 1, None),
        ("b", 1, None),
    ]


def test_a_failing_or_unconfigured_portal_does_not_stop_the_others() -> None:
    def broken(_client: httpx.Client, _keyword: str) -> list[CollectedJob]:
        raise httpx.ConnectError("connection refused")

    def no_key(_client: httpx.Client, _keyword: str) -> list[CollectedJob]:
        raise PortalNotConfiguredError("API key not set (JOOBLE_API_KEY)")

    def working(_client: httpx.Client, _keyword: str) -> list[CollectedJob]:
        return [make_job("working", "https://w/1", days_ago=1)]

    result = collect({"broken": broken, "no_key": no_key, "working": working})

    assert result.total == 1
    by_portal = {p.portal: p for p in result.portals}
    assert by_portal["broken"].error == "connection refused"
    assert by_portal["no_key"].error == "skipped: API key not set (JOOBLE_API_KEY)"
    assert by_portal["working"].error is None
