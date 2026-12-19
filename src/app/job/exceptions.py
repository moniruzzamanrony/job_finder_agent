"""Errors raised by the job service. Each sets the HTTP status the global handler uses."""

from app.core.exceptions import BadRequestError


class InvalidResumeFileError(BadRequestError):
    code = "invalid_resume_file"

    def __init__(self) -> None:
        super().__init__("The file is not a readable PDF")
