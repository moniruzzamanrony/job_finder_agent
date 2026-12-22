"""Run a queue of actions on a page (fill fields, press buttons) and read the page it leads to."""

import asyncio
from collections.abc import Sequence
from contextlib import suppress

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, async_playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from app.tools.screaper.action import Action, ActionType

REDIRECT_TIMEOUT_MS = 10_000
NETWORK_IDLE_TIMEOUT_MS = 5_000


async def run_actions(url: str, actions: Sequence[Action], headless: bool = True) -> str:
    """Open `url`, run `actions` in `step` order, then return the text of the page they lead to.

    Each action waits its `delay_ms` after the previous one is done before it runs.

    Pass headless=False to watch the browser while debugging.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        try:
            page = await browser.new_page()
            await page.goto(url)
            start_url = page.url

            for action in sorted(actions, key=lambda a: a.step):
                if action.delay_ms:
                    await asyncio.sleep(action.delay_ms / 1000)
                try:
                    await _run_action(page, action)
                except PlaywrightError as error:
                    error.add_note(f"While running step {action.step}: {action}")
                    raise

            await _wait_for_next_page(page, start_url)
            return await page.locator("body").inner_text()
        finally:
            await browser.close()


async def _run_action(page: Page, action: Action) -> None:
    label = action.label
    match action.type:
        case ActionType.BUTTON:
            await page.get_by_role("button", name=label).click()
        case ActionType.LINK:
            await page.get_by_role("link", name=label).click()
        case ActionType.INPUT:
            field = page.get_by_label(label).or_(page.get_by_placeholder(label))
            await field.fill(_value(action))
        case ActionType.CHECKBOX:
            await page.get_by_role("checkbox", name=label).check()
        case ActionType.RADIO:
            await page.get_by_role("radio", name=label).check()
        case ActionType.SELECT:
            await page.get_by_label(label).select_option(_value(action))


def _value(action: Action) -> str:
    # Action.__post_init__ already rejects INPUT and SELECT actions without a value.
    assert action.value is not None
    return action.value


async def _wait_for_next_page(page: Page, start_url: str) -> None:
    """Wait for the redirect the last action started, then for the new page to load its data.

    Neither wait fails: some pages update in place instead of redirecting, and some never go
    network-idle because they poll the server.
    """
    with suppress(PlaywrightTimeoutError):
        await page.wait_for_url(lambda url: url != start_url, timeout=REDIRECT_TIMEOUT_MS)
    with suppress(PlaywrightTimeoutError):
        await page.wait_for_load_state("networkidle", timeout=NETWORK_IDLE_TIMEOUT_MS)
