import json
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from app.core.config import Settings
from app.job_collector import constants, job_portals
from app.job_collector.model import ApplyModeType

Handler = Callable[[httpx.Request], httpx.Response]


def client_for(handler: Handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def use_settings(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    monkeypatch.setattr(job_portals, "get_settings", lambda: Settings(_env_file=None, **values))


def test_parse_datetime_handles_every_portal_format() -> None:
    expected = datetime(2026, 12, 18, 17, 17, 18, tzinfo=UTC)
    assert job_portals.parse_datetime("2026-12-18T17:17:18") == expected  # no timezone
    assert job_portals.parse_datetime("2026-12-18T17:17:18Z") == expected
    assert job_portals.parse_datetime("2026-12-18T19:17:18+02:00") == expected
    assert job_portals.parse_datetime(int(expected.timestamp())) == expected  # unix seconds
    assert job_portals.parse_datetime(None) is None
    assert job_portals.parse_datetime("not a date") is None


def test_remotive_maps_jobs() -> None:
    remotive_job = {
        "title": "Java Developer",
        "url": "https://remotive.com/jobs/1",
        "description": "<p>Spring</p>",
        "company_name": "Acme",
        "candidate_required_location": "Worldwide",
        "publication_date": "2026-12-18T17:17:18",
        "salary": "$100k",  # a field we don't map: still kept in raw_response
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["search"] == "Java Developer"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    remotive_job,
                    {"title": "", "url": "https://remotive.com/jobs/2"},  # no title: dropped
                    {  # keyword not in the title: dropped
                        "title": "Payments Operations Specialist",
                        "url": "https://remotive.com/jobs/3",
                        "publication_date": "2026-12-18T17:17:18",
                    },
                ]
            },
        )

    jobs = job_portals.search_remotive(client_for(handler), "Java Developer")

    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_portal == constants.REMOTIVE
    assert job.job_title == "Java Developer"
    assert job.company == "Acme"
    assert job.location == "Worldwide"
    assert job.search_keyword == "Java Developer"
    assert job.posted_at == datetime(2026, 12, 18, 17, 17, 18, tzinfo=UTC)
    assert job.apply_modes[0].mode == ApplyModeType.URL
    assert job.apply_modes[0].apply_url == "https://remotive.com/jobs/1"
    assert job.raw_response == remotive_job  # the portal's job, unparsed
    assert job.application_deadline is None  # Remotive gives no deadline


def test_jobicy_maps_jobs() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["tag"] == "Java Developer"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "jobTitle": "Senior Java Developer",
                        "url": "https://jobicy.com/jobs/1",
                        "jobDescription": "<p>JVM</p>",
                        "companyName": "Beta",
                        "jobGeo": "USA, Canada",
                        "pubDate": "2026-12-22T11:33:34+00:00",
                        "expiryDate": "2027-01-21T11:33:34+02:00",
                    },
                    {  # Jobicy's loose tag match: dropped
                        "jobTitle": "Android Engineer",
                        "url": "https://jobicy.com/jobs/2",
                        "jobDescription": "Java developer experience",
                        "pubDate": "2026-12-22T11:33:34+00:00",
                    },
                ]
            },
        )

    [job] = job_portals.search_jobicy(client_for(handler), "Java Developer")

    assert job.source_portal == constants.JOBICY
    assert job.job_title == "Senior Java Developer"
    assert job.location == "USA, Canada"
    assert job.posted_at == datetime(2026, 12, 22, 11, 33, 34, tzinfo=UTC)
    assert job.application_deadline == datetime(2027, 1, 21, 9, 33, 34, tzinfo=UTC)
    assert job.raw_response["jobDescription"] == "<p>JVM</p>"


def test_arbeitnow_matches_keyword_in_title_and_tags_and_follows_pages() -> None:
    pages = {
        "1": {
            "data": [
                {
                    "title": "Java Developer",
                    "url": "https://arbeitnow.com/1",
                    "company_name": "Gamma",
                    "location": "Berlin",
                    "created_at": 1797958842,
                    "tags": [],
                },
                {  # "JavaScript" must not match "Java"
                    "title": "JavaScript Developer",
                    "url": "https://arbeitnow.com/2",
                    "created_at": 1797958842,
                },
            ],
            "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
        },
        "2": {
            "data": [
                {  # keyword only in the description: not a match
                    "title": "Backend Engineer",
                    "description": "Java developer wanted",
                    "url": "https://arbeitnow.com/4",
                    "created_at": 1797958842,
                },
                {  # "Java" in the title, "Developer" in the tags: a match
                    "title": "Senior Java Engineer",
                    "tags": ["Software Developer"],
                    "url": "https://arbeitnow.com/3",
                    "remote": True,
                    "location": "",
                    "created_at": 1797958842,
                },
            ],
            "links": {"next": None},
        },
    }
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        page = request.url.params["page"]
        requested.append(page)
        return httpx.Response(200, json=pages[page])

    jobs = job_portals.search_arbeitnow(client_for(handler), "Java Developer")

    assert requested == ["1", "2"]  # stops when there is no next page
    assert [job.job_url for job in jobs] == ["https://arbeitnow.com/1", "https://arbeitnow.com/3"]
    assert jobs[1].location == "Remote"


def test_jooble_without_key_is_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch)
    with pytest.raises(job_portals.PortalNotConfiguredError):
        job_portals.search_jooble(client_for(lambda _: httpx.Response(500)), "Java Developer")


def test_jooble_posts_keywords_and_maps_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch, jooble_api_key="secret", job_search_location="Remote")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/secret"
        body = json.loads(request.read())
        assert body["keywords"] == "Java Developer"
        assert body["location"] == "Remote"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "title": "Java Dev",
                        "link": "https://jooble.org/desc/1",
                        "snippet": "Spring Boot",
                        "company": "Delta",
                        "location": "Austin, TX",
                        "updated": "2026-12-21T08:00:00.0000000",
                    }
                ]
            },
        )

    [job] = job_portals.search_jooble(client_for(handler), "Java Developer")

    assert job.source_portal == constants.JOOBLE
    assert job.job_url == "https://jooble.org/desc/1"
    assert job.posted_at == datetime(2026, 12, 21, 8, 0, tzinfo=UTC)


def test_adzuna_without_keys_is_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch, adzuna_app_id="id")  # key missing
    with pytest.raises(job_portals.PortalNotConfiguredError):
        job_portals.search_adzuna(client_for(lambda _: httpx.Response(500)), "Java Developer")


def test_adzuna_maps_nested_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch, adzuna_app_id="id", adzuna_app_key="key", adzuna_country="gb")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/api/jobs/gb/search/1"
        assert request.url.params["what"] == "Java Developer"
        assert request.url.params["app_key"] == "key"
        assert "where" not in request.url.params  # no location set
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Java Developer",
                        "redirect_url": "https://adzuna.co.uk/1",
                        "description": "snippet",
                        "company": {"display_name": "Epsilon"},
                        "location": {"display_name": "London"},
                        "created": "2026-12-20T10:00:00Z",
                    }
                ]
            },
        )

    [job] = job_portals.search_adzuna(client_for(handler), "Java Developer")

    assert job.company == "Epsilon"
    assert job.location == "London"
    assert job.job_url == "https://adzuna.co.uk/1"


def test_error_status_raises() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        job_portals.search_remotive(client_for(lambda _: httpx.Response(429)), "Java Developer")
