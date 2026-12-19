"""App-wide errors. Each one carries the HTTP status the global handler answers with.

HTTPStatus is from the standard library, so services raising these still don't import FastAPI.
"""

from http import HTTPStatus


class AppError(Exception):
    """Base for every expected error. Subclasses set status_code and code."""

    status_code: HTTPStatus = HTTPStatus.INTERNAL_SERVER_ERROR
    code: str = "internal_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BadRequestError(AppError):
    status_code = HTTPStatus.BAD_REQUEST
    code = "bad_request"


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT
    code = "conflict"
