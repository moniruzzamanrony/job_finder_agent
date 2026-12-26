import asyncio
import json
from collections.abc import Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.tools.browser_pilot.exceptions import UrlNotAllowedError
from app.tools.browser_pilot.schemas import Component
from app.tools.screaper.website_screaper import ScrapedPage, scrape_website

URL = "/api/v1/browser_pilot/sessions/plan"
BODY = {"url": "https://example.com/login", "goal": "login by username: sxd and pass: s3cret"}
PAGE = ScrapedPage(
    url="https://example.com/login",
    title="Login",
    content="Please log in",
    components=[
        Component(component_id="input_1", role="input", tag="input", label="Password"),
        Component(component_id="button_1", role="button", tag="button", label="Login"),
    ],
)
FILL = {"step": 1, "action": "fill", "component_id": "input_1", "value": "s3cret"}
CLICK = {"step": 2, "action": "click", "component_id": "button_1"}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def fake_answer(monkeypatch: pytest.MonkeyPatch, actions: list[dict[str, Any]]) -> list[str]:
    """Fakes the scraper and Claude. Returns the list that collects the user prompts."""
    prompts: list[str] = []

    async def scrape(url: str, allow_private: bool) -> ScrapedPage:
        return PAGE

    def call(user_prompt: str, *_: Any) -> dict[str, Any]:
        prompts.append(user_prompt)
        return {"actions": actions}

    monkeypatch.setattr("app.browser_pilot.service.scrape_website", scrape)
    monkeypatch.setattr("app.browser_pilot.service.call", call)
    return prompts


def test_plan_is_printed_and_returned(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = fake_answer(monkeypatch, [FILL, CLICK])

    response = client.post(URL, json=BODY)

    assert response.status_code == HTTPStatus.OK
    plan = response.json()
    assert [action["component_id"] for action in plan["actions"]] == ["input_1", "button_1"]
    assert json.loads(capsys.readouterr().out) == plan
    prompt = json.loads(prompts[0])
    assert prompt["goal"] == BODY["goal"]
    assert [c["component_id"] for c in prompt["page"]["components"]] == ["input_1", "button_1"]


@pytest.mark.parametrize(
    ("action", "problem"),
    [
        ({**FILL, "component_id": "input_9"}, "input_9"),
        ({**FILL, "component_id": None}, "needs a component_id"),
    ],
)
def test_unusable_plan_is_502_without_the_password(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, action: dict[str, Any], problem: str
) -> None:
    fake_answer(monkeypatch, [action])
    response = client.post(URL, json=BODY)
    assert response.status_code == HTTPStatus.BAD_GATEWAY
    assert problem in response.json()["detail"]
    assert "s3cret" not in response.text


def test_empty_goal_is_rejected(client: TestClient) -> None:
    response = client.post(URL, json={**BODY, "goal": ""})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


def test_scraper_refuses_private_addresses() -> None:
    with pytest.raises(UrlNotAllowedError):
        asyncio.run(scrape_website("http://127.0.0.1:8000"))
