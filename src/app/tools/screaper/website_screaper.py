from contextlib import suppress
from dataclasses import dataclass

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from app.tools.browser_pilot.exceptions import BrowserFailedError
from app.tools.browser_pilot.schemas import Component
from app.tools.browser_pilot.snapshot import ComponentRegistry
from app.tools.browser_pilot.url_guard import check_url

SETTLE_TIMEOUT_MS = 8_000


class WebsiteScraper:
    def __init__(self, url):
        self.url = url


@dataclass(frozen=True)
class ScrapedPage:
    url: str  # after redirects
    title: str
    content: str
    components: list[Component]  # what a user can click or fill in


async def scrape_website(url: str, allow_private: bool = False) -> ScrapedPage:
    """Open `url` in a fresh browser. Private addresses are refused unless `allow_private`."""
    await check_url(url, allow_private)
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)

            page = await browser.new_page()

            await page.goto(url)
            # Forms drawn by JavaScript appear late. Some pages never go quiet: use what is there.
            with suppress(PlaywrightTimeoutError):
                await page.wait_for_load_state("networkidle", timeout=SETTLE_TIMEOUT_MS)

            # Before reading the page: this also refuses a redirect to a private address.
            components = await ComponentRegistry(allow_private).snapshot(page)
            scraped = ScrapedPage(
                url=page.url,
                title=await page.title(),
                content=await page.locator("body").inner_text(),
                components=components,
            )
            await browser.close()
    except PlaywrightError as error:
        raise BrowserFailedError(error.message.splitlines()[0]) from error

    return scraped
