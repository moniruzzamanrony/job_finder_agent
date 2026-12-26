from http import HTTPStatus

from fastapi import APIRouter

from app.browser_pilot.dependencies import BrowserPilotDep
from app.browser_pilot.schemas import (
    OpenSessionRequest,
    PlanActionsRequest,
    RunActionsRequest,
    SessionResponse,
)
from app.browser_pilot.service import plan_actions
from app.core.config import get_settings
from app.tools.browser_pilot.schemas import PageSnapshot, RunResult

browser_pilot_router = APIRouter(prefix="/browser_pilot/sessions", tags=["Browser Pilot"])


@browser_pilot_router.post("", status_code=HTTPStatus.CREATED, summary="Open a page in a browser")
async def open_session(body: OpenSessionRequest, pilot: BrowserPilotDep) -> SessionResponse:
    """Returns the page's components. Use their `component_id` in the actions to run."""
    session_id, snapshot = await pilot.open(body.url, body.profile)
    return SessionResponse(session_id=session_id, **dict(snapshot))


@browser_pilot_router.post("/plan", summary="Plan the actions that reach a goal")
async def plan_page_actions(body: PlanActionsRequest) -> RunActionsRequest:
    """Scrapes the page and asks Claude for the actions. Opens no session and runs nothing."""
    plan = await plan_actions(body.url, body.goal, get_settings().browser_allow_private_urls)
    print(plan.model_dump_json(indent=2), flush=True)  # for trying it out: shows passwords too
    return plan


@browser_pilot_router.get("/{session_id}/snapshot", summary="List the page's components again")
async def get_snapshot(session_id: str, pilot: BrowserPilotDep) -> PageSnapshot:
    """Needed after an action led to another page: the old component ids stop working there."""
    return await pilot.snapshot(session_id)


@browser_pilot_router.post("/{session_id}/run", summary="Run actions on the page")
async def run_actions(
    session_id: str, body: RunActionsRequest, pilot: BrowserPilotDep
) -> RunResult:
    """
    Runs the actions in `step` order and stops at the first one that fails.

    A CAPTCHA or block page also stops the run, with status `challenge_detected`.
    It is reported, never solved.
    """
    return await pilot.run(session_id, body.actions, with_screenshot=body.screenshot)


@browser_pilot_router.delete(
    "/{session_id}", status_code=HTTPStatus.NO_CONTENT, summary="Close the browser"
)
async def close_session(session_id: str, pilot: BrowserPilotDep) -> None:
    await pilot.close(session_id)
