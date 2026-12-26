import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import Depends

from app.job_collector.constants import REQUEST_TIMEOUT_SECONDS, SEARCH_KEYWORD
from app.job_collector.job_portals import (
    PORTAL_SEARCHES,
    PortalNotConfiguredError,
    PortalSearch,
)
from app.job_collector.schemas import CollectedJob, CollectJobsResponse, PortalResult

logger = logging.getLogger(__name__)


class JobCollectorService:
    """Searches the job portals. Knows nothing about HTTP routes and saves nothing yet."""

    def __init__(
        self,
        portal_searches: dict[str, PortalSearch] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        # Both can be swapped in tests; by default every portal and a real HTTP client.
        self._portal_searches = portal_searches or PORTAL_SEARCHES
        self._client = client

    def collect(self, last_days: int) -> CollectJobsResponse:
        """Search every portal one by one and return the jobs posted in the last N days."""
        since = datetime.now(UTC) - timedelta(days=last_days)
        jobs: list[CollectedJob] = []
        seen: set[tuple[str, str]] = set()
        portals: list[PortalResult] = []

        client = self._client or httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS)
        try:
            for portal, search in self._portal_searches.items():
                try:
                    found = search(client, SEARCH_KEYWORD)
                except PortalNotConfiguredError as error:
                    portals.append(PortalResult(portal=portal, found=0, error=f"skipped: {error}"))
                    continue
                # Network error, error status, bad JSON or a changed response shape: one
                # broken portal must not fail the whole collection.
                except Exception as error:
                    logger.exception("Searching %s failed", portal)
                    portals.append(PortalResult(portal=portal, found=0, error=str(error)))
                    continue

                kept = 0
                for job in found:
                    key = (job.source_portal, job.job_url)
                    # A job without a posting date can't be checked against last_days.
                    if job.posted_at is None or job.posted_at < since or key in seen:
                        continue
                    seen.add(key)
                    jobs.append(job)
                    kept += 1
                portals.append(PortalResult(portal=portal, found=kept))
        finally:
            if self._client is None:  # close only the client this call opened
                client.close()

        jobs.sort(key=lambda job: job.posted_at or since, reverse=True)
        logger.info(
            "Collected %d jobs for %r from the last %d days", len(jobs), SEARCH_KEYWORD, last_days
        )
        return CollectJobsResponse(
            search_keyword=SEARCH_KEYWORD,
            last_days=last_days,
            total=len(jobs),
            jobs=jobs,
            portals=portals,
        )


def get_job_collector_service() -> JobCollectorService:
    return JobCollectorService()


JobCollectorServiceDep = Annotated[JobCollectorService, Depends(get_job_collector_service)]
