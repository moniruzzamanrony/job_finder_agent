"""Imports every table class, so Base.metadata knows them all.

Import this module (not the feature packages one by one) wherever the full schema is
needed: Alembic's env.py and the tests. Add each new feature's models here.
"""

from app.db.base import Base
from app.job.models import Job
from app.job_collector.model import ApplyMode, JobCollectorModel

__all__ = ["ApplyMode", "Base", "Job", "JobCollectorModel"]
