from typing import Annotated

from fastapi import APIRouter, Query

from app.job_collector.schemas import CollectJobsResponse
from app.job_collector.service import JobCollectorServiceDep

job_collector_router = APIRouter(prefix="/job_collector", tags=["Job Collector"])


@job_collector_router.get("/collect", summary="Collect jobs from external sources")
def collect_jobs(
    service: JobCollectorServiceDep,
    last_days: Annotated[
        int, Query(ge=1, le=30, description="Only collect jobs posted in the last N days")
    ] = 1,
) -> CollectJobsResponse:
    """
    Collect jobs from external sources.

    Searches each job portal that has a public API (Remotive, Jobicy, Arbeitnow, Jooble,
    Adzuna) one by one and returns the jobs posted in the last `last_days` days.
    A portal that fails, or that needs an API key that isn't set, is listed in `portals`
    with its error and the others still return.
    """
    return service.collect(last_days)
