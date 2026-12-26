from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.job_collector.model import ApplyModeType


class CollectedApplyMode(BaseModel):
    """How to apply for a collected job. Fields match the ApplyMode table."""

    mode: ApplyModeType
    apply_url: str | None = Field(default=None, description="Set when mode is url.")
    apply_email: str | None = Field(default=None, description="Set when mode is email.")
    apply_instruction: str | None = None


class CollectedJob(BaseModel):
    """A job found on a portal. Field names match the job_collector table."""

    source_portal: str = Field(description="The portal the job came from, e.g. remotive.")
    job_title: str
    job_url: str
    raw_response: dict[str, Any] = Field(description="The job as the portal sent it, unparsed.")
    application_deadline: datetime | None = Field(
        default=None, description="Last day to apply, UTC, when the portal gives one."
    )
    search_keyword: str
    company: str | None = None
    location: str | None = None
    posted_at: datetime | None = Field(default=None, description="When the job was posted, UTC.")
    apply_modes: list[CollectedApplyMode] = Field(default_factory=list)


class PortalResult(BaseModel):
    """What happened when one portal was searched."""

    portal: str
    found: int = Field(description="Jobs kept from this portal after the date filter.")
    error: str | None = Field(default=None, description="Why the portal failed or was skipped.")


class CollectJobsResponse(BaseModel):
    search_keyword: str
    last_days: int
    total: int
    jobs: list[CollectedJob]
    portals: list[PortalResult]
