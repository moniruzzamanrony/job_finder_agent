"""Performs one action on the page."""

import asyncio
import base64

from playwright.async_api import ElementHandle, Page

from app.tools.browser_pilot.humanize import Human
from app.tools.browser_pilot.schemas import ActionType, PilotAction

DEFAULT_SCROLL_PX = 600
MAX_TEXT_CHARS = 50_000

# These inputs take a whole value (a date picker, a slider), not typed characters.
IS_TYPED_FIELD = """
(el) => !(el instanceof HTMLInputElement)
  || ["text", "email", "password", "search", "tel", "url", "number"].includes(el.type)
"""


async def perform(
    page: Page, human: Human, action: PilotAction, element: ElementHandle | None
) -> str | None:
    """Do `action` and return its output, if it has one. `goto` is done by the session."""
    value = action.value or ""
    if element is None:
        match action.action:
            case ActionType.PRESS:
                await page.keyboard.press(value)
            case ActionType.SCROLL:
                await human.scroll_by(
                    DEFAULT_SCROLL_PX if action.value is None else action.number()
                )
            case ActionType.WAIT:
                await asyncio.sleep(action.number() / 1000)
            case ActionType.SCREENSHOT:
                return await screenshot(page)
            case ActionType.EXTRACT:
                return await page_text(page)
            case _:
                raise ValueError(f"{action.action} needs a component_id")
        return None

    match action.action:
        case ActionType.CLICK:
            await human.click(element)
        case ActionType.FILL:
            await _fill(human, element, value)
        case ActionType.TYPE:
            await human.click(element)
            await element.press("ControlOrMeta+ArrowDown")  # after the existing text
            await element.press("End")
            await human.type(value)
        case ActionType.SELECT:
            await human.move_to(element)
            await _select(element, value)
        case ActionType.CHECK:
            await _set_checked(human, element, checked=True)
        case ActionType.UNCHECK:
            await _set_checked(human, element, checked=False)
        case ActionType.HOVER:
            await human.move_to(element)
        case ActionType.PRESS:
            await element.press(value)
        case ActionType.SCROLL:
            await element.scroll_into_view_if_needed()
        case ActionType.SCREENSHOT:
            return base64.b64encode(await element.screenshot()).decode()
        case ActionType.EXTRACT:
            return (await element.inner_text())[:MAX_TEXT_CHARS]
        case _:
            raise ValueError(f"{action.action} does not take a component_id")
    return None


async def page_text(page: Page) -> str:
    return (await page.locator("body").inner_text())[:MAX_TEXT_CHARS]


async def screenshot(page: Page) -> str:
    return base64.b64encode(await page.screenshot()).decode()


async def _fill(human: Human, element: ElementHandle, value: str) -> None:
    if not await element.evaluate(IS_TYPED_FIELD):
        await human.move_to(element)
        await element.fill(value)
        return
    await human.click(element)
    await element.fill("")
    await human.type(value)


async def _select(element: ElementHandle, value: str) -> None:
    # Looked up first: select_option() would wait 30 seconds for an option that isn't there.
    index = await element.evaluate(
        """(el, wanted) => {
          const options = [...(el.options || [])];
          const byText = options.findIndex((o) => o.text.replace(/\\s+/g, " ").trim() === wanted);
          return byText >= 0 ? byText : options.findIndex((o) => o.value === wanted);
        }""",
        value.strip(),
    )
    if index < 0:
        raise ValueError("The dropdown has no such option")
    await element.select_option(index=index)


async def _set_checked(human: Human, element: ElementHandle, *, checked: bool) -> None:
    if await element.is_checked() == checked:
        return
    target = element
    if not await element.is_visible():  # a styled checkbox: click its label, as a user would
        label = await element.evaluate_handle("(el) => el.labels[0]")
        target = label.as_element() or element
    await human.click(target)
    if await element.is_checked() != checked:
        raise ValueError("The click did not change the checkbox")
