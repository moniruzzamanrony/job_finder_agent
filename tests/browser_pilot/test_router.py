from collections.abc import Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.tools.browser_pilot.exceptions import SessionNotFoundError
from app.tools.browser_pilot.schemas import PageSnapshot, RunResult, RunStatus

URL = "/api/v1/browser_pilot/sessions"
PAGE = PageSnapshot(url="https://example.com/", title="Example", challenge=None, components=[])


class FakePilot:
    async def open(self, url: str, profile: str | None) -> tuple[str, PageSnapshot]:
        return "abc", PAGE

    async def snapshot(self, session_id: str) -> PageSnapshot:
        raise SessionNotFoundError(session_id)

    async def run(self, session_id: str, actions: list[Any], *, with_screenshot: bool) -> RunResult:
        return RunResult(
            status=RunStatus.COMPLETED, steps=[], url="u", title="t", text="x", challenge=None
        )

    async def close(self, session_id: str) -> None:
        pass


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        app.state.browser_pilot = FakePilot()
        yield test_client


def test_session_endpoints(client: TestClient) -> None:
    opened = client.post(URL, json={"url": "https://example.com"})
    assert opened.status_code == HTTPStatus.CREATED
    assert opened.json() == {"session_id": "abc", **PAGE.model_dump()}

    actions = [{"step": 1, "component_id": "button_1", "action": "click"}]
    ran = client.post(f"{URL}/abc/run", json={"actions": actions})
    assert ran.json()["status"] == "completed"

    assert client.delete(f"{URL}/abc").status_code == HTTPStatus.NO_CONTENT


def test_unknown_session_is_404(client: TestClient) -> None:
    response = client.get(f"{URL}/nope/snapshot")
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["code"] == "browser_session_not_found"


@pytest.mark.parametrize(
    "actions",
    [
        [],
        [{"step": 1, "action": "click"}],  # no component_id
        [{"step": 1, "action": "fill", "component_id": "input_1"}],  # no value
        [{"step": 1, "action": "wait", "value": "soon"}],
        [{"step": 1, "action": "wait", "value": "99999999"}],
        [{"step": 1, "action": "extract"}, {"step": 1, "action": "extract"}],  # same step
        [{"step": 1, "action": "extract", "delay_ms": -1}],
    ],
)
def test_invalid_actions_are_rejected(client: TestClient, actions: list[dict[str, Any]]) -> None:
    response = client.post(f"{URL}/abc/run", json={"actions": actions})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.json()["code"] == "validation_error"


def test_profile_cannot_leave_its_folder(client: TestClient) -> None:
    response = client.post(URL, json={"url": "https://example.com", "profile": "../x"})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
