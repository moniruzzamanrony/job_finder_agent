"""One open browser: its page, its components and the actions run on it."""

import asyncio
import time
from collections.abc import Sequence
from contextlib import suppress

from playwright.async_api import BrowserContext, Page, Request, Response
from playwright.async_api import Error as PlaywrightError

from app.tools.browser_pilot.actions import page_text, perform, screenshot
from app.tools.browser_pilot.challenges import detect_challenge
from app.tools.browser_pilot.exceptions import ComponentNotFoundError, UrlNotAllowedError
from app.tools.browser_pilot.humanize import Human
from app.tools.browser_pilot.schemas import (
    ActionType,
    Challenge,
    ChallengeKind,
    PageSnapshot,
    PilotAction,
    RunResult,
    RunStatus,
    StepResult,
    StepStatus,
)
from app.tools.browser_pilot.snapshot import ComponentRegistry
from app.tools.browser_pilot.url_guard import check_opened_url, check_url

# The page counts as ready once no request has been running for QUIET_SECONDS. Some pages
# never get there (they poll the server), so waiting ends after SETTLE_TIMEOUT_SECONDS.
QUIET_SECONDS = 0.4
SETTLE_TIMEOUT_SECONDS = 8.0
# Cloudflare often lets a browser through by itself after a few seconds.
CLOUDFLARE_WAIT_SECONDS = 8.0

# Actions that can load something new.
CHANGES_PAGE = frozenset(
    {ActionType.CLICK, ActionType.PRESS, ActionType.GOTO, ActionType.SELECT, ActionType.CHECK}
)


class BrowserSession:
    def __init__(self, context: BrowserContext, *, allow_private_urls: bool, pace: float) -> None:
        self._context = context
        self._allow_private = allow_private_urls
        self._pace = pace
        self._registry = ComponentRegistry(allow_private_urls)
        self._human: tuple[Page, Human] | None = None
        self._status: tuple[Page, int] | None = None
        self._running: set[Request] = set()
        self._last_request_at = time.monotonic()
        self._lock = asyncio.Lock()  # one run or snapshot at a time
        self.last_used = time.monotonic()

        context.on("request", self._on_request)
        context.on("requestfinished", self._on_request_done)
        context.on("requestfailed", self._on_request_done)
        context.on("response", self._on_response)

    @property
    def is_busy(self) -> bool:
        return self._lock.locked()

    async def open(self, url: str) -> PageSnapshot:
        async with self._lock:
            await self._goto(url)
            await self._settle()
            return await self._snapshot()

    async def snapshot(self) -> PageSnapshot:
        async with self._lock:
            await self._settle()
            return await self._snapshot()

    async def run(
        self, actions: Sequence[PilotAction], *, with_screenshot: bool = False
    ) -> RunResult:
        """Run the actions in `step` order. The first failure or bot check skips the rest."""
        async with self._lock:
            steps: list[StepResult] = []
            status = RunStatus.COMPLETED
            challenge = await self._challenge()
            if challenge and challenge.blocking:
                status = RunStatus.CHALLENGE_DETECTED

            for action in sorted(actions, key=lambda a: a.step):
                # goto may leave a blocked page, so it is worth trying.
                blocked = status is RunStatus.CHALLENGE_DETECTED
                if status is RunStatus.FAILED or (blocked and action.action is not ActionType.GOTO):
                    steps.append(_result(action, StepStatus.SKIPPED))
                    continue
                result = await self._run_step(action)
                steps.append(result)
                if result.status is StepStatus.FAILED:
                    status = RunStatus.FAILED
                if action.action in CHANGES_PAGE:
                    await self._settle()
                challenge = await self._challenge()
                if challenge and challenge.blocking:
                    status = RunStatus.CHALLENGE_DETECTED
                elif status is RunStatus.CHALLENGE_DETECTED:
                    status = RunStatus.COMPLETED

            page = self._page
            await check_opened_url(page.url, self._allow_private)
            return RunResult(
                status=status,
                steps=steps,
                url=page.url,
                title=await page.title(),
                text=await page_text(page),
                challenge=challenge,
                screenshot=await screenshot(page) if with_screenshot else None,
            )

    async def close(self) -> None:
        with suppress(PlaywrightError):  # already closed, e.g. by hand
            await self._context.close()

    @property
    def _page(self) -> Page:
        """The newest tab: a click can open one, and closing it returns to the one before."""
        if not self._context.pages:
            raise PlaywrightError("The browser window was closed")
        return self._context.pages[-1]

    async def _run_step(self, action: PilotAction) -> StepResult:
        await asyncio.sleep(action.delay_ms / 1000)
        started = time.monotonic()
        output: str | None = None
        error: str | None = None
        try:
            if action.action is ActionType.GOTO:
                await self._goto(action.value or "")
            else:
                page = self._page
                # A script may have moved the page since the last check.
                await check_opened_url(page.url, self._allow_private)
                element = None
                if action.component_id is not None:
                    element = await self._registry.resolve(page, action.component_id)
                output = await perform(page, self._human_for(page), action, element)
        except (ComponentNotFoundError, UrlNotAllowedError, ValueError) as problem:
            error = str(problem)
        except PlaywrightError as problem:
            # Only the first line: the call log below it can contain typed values.
            error = problem.message.splitlines()[0]
        return _result(
            action,
            StepStatus.OK if error is None else StepStatus.FAILED,
            error=error,
            output=output,
            duration_ms=round((time.monotonic() - started) * 1000),
        )

    async def _goto(self, url: str) -> None:
        await check_url(url, self._allow_private)
        await self._page.goto(url, wait_until="domcontentloaded")

    async def _snapshot(self) -> PageSnapshot:
        page = self._page
        challenge = await self._challenge()
        return PageSnapshot(
            url=page.url,
            title=await page.title(),
            challenge=challenge,
            components=await self._registry.snapshot(page),
        )

    async def _challenge(self) -> Challenge | None:
        deadline = time.monotonic() + CLOUDFLARE_WAIT_SECONDS
        while True:
            page = self._page
            http_status = self._status[1] if self._status and self._status[0] == page else None
            challenge = await detect_challenge(page, http_status)
            passing = challenge is not None and challenge.kind is ChallengeKind.CLOUDFLARE
            if not passing or time.monotonic() > deadline:
                return challenge
            await asyncio.sleep(0.5)
            await self._settle()

    async def _settle(self) -> None:
        """Wait until the page is ready, then refuse it if it is on a private network."""
        self._last_request_at = time.monotonic()  # give a click time to start a request
        deadline = time.monotonic() + SETTLE_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            quiet_for = time.monotonic() - self._last_request_at
            if not self._running and quiet_for >= QUIET_SECONDS:
                break
            await asyncio.sleep(0.05)
        with suppress(PlaywrightError):
            await self._page.wait_for_load_state("domcontentloaded", timeout=5_000)
        try:
            await check_opened_url(self._page.url, self._allow_private)
        except UrlNotAllowedError:
            await self._page.goto("about:blank")
            raise

    def _human_for(self, page: Page) -> Human:
        if self._human is None or self._human[0] != page:
            self._human = (page, Human(page, self._pace))
        return self._human[1]

    def _on_request(self, request: Request) -> None:
        self._running.add(request)
        self._last_request_at = time.monotonic()

    def _on_request_done(self, request: Request) -> None:
        self._running.discard(request)
        self._last_request_at = time.monotonic()

    def _on_response(self, response: Response) -> None:
        if not response.request.is_navigation_request():
            return
        with suppress(PlaywrightError):  # no frame: from a service worker or a closed tab
            frame = response.frame
            if frame == frame.page.main_frame:
                self._status = (frame.page, response.status)
                # Leaving a page cancels its requests, not always with an event.
                self._running = {
                    request for request in self._running if request == response.request
                }


def _result(
    action: PilotAction,
    status: StepStatus,
    *,
    error: str | None = None,
    output: str | None = None,
    duration_ms: int = 0,
) -> StepResult:
    return StepResult(
        step=action.step,
        action=action.action,
        component_id=action.component_id,
        status=status,
        error=error,
        output=output,
        duration_ms=duration_ms,
    )
