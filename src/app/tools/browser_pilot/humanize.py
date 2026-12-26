"""Mouse and keyboard input at a person's pace, sent as real browser input events."""

import asyncio
import math
import random

from playwright.async_api import ElementHandle, Page

# Longer text is pasted at once: typing a cover letter key by key would take minutes.
MAX_TYPED_CHARS = 200


class Human:
    """`pace` multiplies every pause: 1 is normal, 2 is twice as slow, 0 never waits."""

    def __init__(self, page: Page, pace: float) -> None:
        self._page = page
        self._pace = pace
        self._mouse = (0.0, 0.0)

    async def pause(self, low_ms: float, high_ms: float) -> None:
        if self._pace > 0:
            await asyncio.sleep(random.uniform(low_ms, high_ms) * self._pace / 1000)

    async def click(self, element: ElementHandle) -> None:
        await self.move_to(element)
        await self.pause(60, 200)
        # Playwright's own click: it waits until the element is enabled and not covered.
        await element.click(delay=random.uniform(40, 110) * self._pace)

    async def move_to(self, element: ElementHandle) -> None:
        """Move along a curve to the element, then hover it."""
        await element.scroll_into_view_if_needed()
        box = await element.bounding_box()
        if box is not None and self._pace > 0:
            await self._curve_to(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        await element.hover()

    async def type(self, text: str) -> None:
        """Type into the focused field."""
        if len(text) > MAX_TYPED_CHARS:
            await self._page.keyboard.insert_text(text)
            return
        for char in text:
            await self._page.keyboard.type(char)
            await self.pause(40, 140)

    async def scroll_by(self, pixels: int) -> None:
        steps = max(1, math.ceil(abs(pixels) / 120))  # 120: one notch of a mouse wheel
        for _ in range(steps):
            await self._page.mouse.wheel(0, pixels / steps)
            await self.pause(20, 60)

    async def _curve_to(self, x: float, y: float) -> None:
        start_x, start_y = self._mouse
        distance = math.hypot(x - start_x, y - start_y)
        # A quadratic Bezier curve: the control point pulls the path off the straight line.
        bend = distance * 0.2
        control_x = (start_x + x) / 2 + random.uniform(-bend, bend)
        control_y = (start_y + y) / 2 + random.uniform(-bend, bend)
        steps = min(30, max(5, int(distance / 25)))
        for i in range(1, steps + 1):
            t = i / steps
            t = t * t * (3 - 2 * t)  # start and stop slowly
            await self._page.mouse.move(
                (1 - t) ** 2 * start_x + 2 * (1 - t) * t * control_x + t**2 * x,
                (1 - t) ** 2 * start_y + 2 * (1 - t) * t * control_y + t**2 * y,
            )
            await self.pause(4, 14)
        self._mouse = (x, y)
