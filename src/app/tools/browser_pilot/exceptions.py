"""Errors raised by the browser pilot. Each sets the HTTP status the global handler uses."""

from http import HTTPStatus

from app.core.exceptions import AppError, BadRequestError, ConflictError, NotFoundError


class UrlNotAllowedError(BadRequestError):
    code = "url_not_allowed"


class SessionNotFoundError(NotFoundError):
    code = "browser_session_not_found"

    def __init__(self, session_id: str) -> None:
        super().__init__(f"Browser session {session_id} not found: it was closed or has expired")


class ProfileInUseError(ConflictError):
    code = "browser_profile_in_use"

    def __init__(self, profile: str) -> None:
        super().__init__(f"Profile {profile!r} is already open in another session")


class TooManySessionsError(AppError):
    status_code = HTTPStatus.SERVICE_UNAVAILABLE
    code = "too_many_browser_sessions"

    def __init__(self, limit: int) -> None:
        super().__init__(f"All {limit} browser sessions are in use: close one and try again")


class BrowserFailedError(AppError):
    """The browser could not start, load the page or answer."""

    status_code = HTTPStatus.BAD_GATEWAY
    code = "browser_failed"


class ComponentNotFoundError(Exception):
    """Reported as a failed step, not as an HTTP error."""

    def __init__(self, component_id: str) -> None:
        super().__init__(f"Component {component_id!r} is not on the page: take a new snapshot")
