from typing import Annotated

from fastapi import APIRouter, Query

job_collector_router = APIRouter(prefix="/job_collector", tags=["Job Collector"])


@job_collector_router.get("/collect", summary="Collect jobs from external sources")
def collect_jobs(
    last_days: Annotated[
        int, Query(ge=1, le=30, description="Only collect jobs posted in the last N days")
    ] = 1,
):
    """
    Collect jobs from external sources.

    This endpoint triggers the job collection process, which fetches job postings from various external sources.
    The `last_days` query parameter allows you to specify how many days back to look for new job postings.
    """
    # Here you would implement the logic to collect jobs from external sources.
    # For now, we'll just return a placeholder response.
    return {"message": f"Collecting jobs posted in the last {last_days} days."}
