from enum import StrEnum


class JobStatus(StrEnum):
    """Where a job is in its run. Members are real strings: JobStatus.PENDING == "pending"."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
