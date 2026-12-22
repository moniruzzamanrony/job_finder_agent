from dataclasses import dataclass

from playwright.async_api import async_playwright


class WebsiteScraper:
    def __init__(self, url):
        self.url = url


@dataclass(frozen=True)
class ScrapedPage:
    title: str
    content: str


async def scrape_website(url: str) -> ScrapedPage:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        page = await browser.new_page()

        await page.goto(url)

        title = await page.title()
        content = await page.locator("body").inner_text()
        await browser.close()

    return ScrapedPage(title=title, content=content)
