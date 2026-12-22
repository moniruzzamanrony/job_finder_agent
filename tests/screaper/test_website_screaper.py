import asyncio
import os

import pytest

from app.tools.screaper.website_screaper import scrape_website

# Put the page you want to scrape here.
URL = "https://mybdjobs.bdjobs.com/jobseeker-panel/signin?tp=default&lang=en"


# Reaches the internet: run by hand with RUN_REAL_WEB_TESTS=1.
@pytest.mark.skipif(
    not os.environ.get("RUN_REAL_WEB_TESTS"), reason="set RUN_REAL_WEB_TESTS=1 to run"
)
def test_scrape_website_real_url() -> None:
    page = asyncio.run(scrape_website(URL))

    # Shown with `pytest -s` (already set for the VS Code test runner).
    print(f"Title: {page.title}")
    print(f"Content: {page.content}")

    assert page.title
    assert page.content
