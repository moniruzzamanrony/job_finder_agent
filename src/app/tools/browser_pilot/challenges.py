"""Recognizes bot checks, so a run stops with a clear answer instead of failing oddly.

Many normal pages load an invisible CAPTCHA script, so a script alone is not a challenge.
"""

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Frame, Page

from app.tools.browser_pilot.schemas import Challenge, ChallengeKind

# Only on Cloudflare's full-page "Just a moment..." check.
CLOUDFLARE_PAGE = "#challenge-form, #challenge-stage, #challenge-running, #challenge-error-text"
CLOUDFLARE_TITLE = "just a moment"

STATUS_KINDS = {403: ChallengeKind.FORBIDDEN, 429: ChallengeKind.RATE_LIMITED}


async def detect_challenge(page: Page, http_status: int | None) -> Challenge | None:
    """The bot check on `page`, a blocking one first. `http_status` is the page's own."""
    if await _is_cloudflare_page(page):
        return Challenge(kind=ChallengeKind.CLOUDFLARE, blocking=True)
    if http_status in STATUS_KINDS:
        return Challenge(kind=STATUS_KINDS[http_status], blocking=True)

    box: Challenge | None = None
    for frame in page.frames:
        challenge = _captcha_in(frame.url)
        if challenge is None or not await _is_visible(frame):
            continue
        if challenge.blocking:
            return challenge
        box = box or challenge
    return box


async def _is_cloudflare_page(page: Page) -> bool:
    if (await page.title()).lower().startswith(CLOUDFLARE_TITLE):
        return True
    return await page.locator(CLOUDFLARE_PAGE).count() > 0


def _captcha_in(frame_url: str) -> Challenge | None:
    if "/recaptcha/" in frame_url:
        if "/bframe" in frame_url:  # the "select all images" puzzle
            return Challenge(kind=ChallengeKind.RECAPTCHA, blocking=True)
        if "/anchor" in frame_url and "size=invisible" not in frame_url:
            return Challenge(kind=ChallengeKind.RECAPTCHA, blocking=False)
    if "hcaptcha.com" in frame_url:
        if "frame=challenge" in frame_url:
            return Challenge(kind=ChallengeKind.HCAPTCHA, blocking=True)
        if "frame=checkbox" in frame_url and "size=invisible" not in frame_url:
            return Challenge(kind=ChallengeKind.HCAPTCHA, blocking=False)
    if "challenges.cloudflare.com" in frame_url:
        return Challenge(kind=ChallengeKind.TURNSTILE, blocking=False)
    return None


async def _is_visible(frame: Frame) -> bool:
    """Puzzle frames are loaded early and stay hidden, or off the screen, until needed."""
    try:
        element = await frame.frame_element()
        box = await element.bounding_box()
        shown = await element.is_visible()
    except PlaywrightError:  # the frame was removed meanwhile
        return False
    if box is None or not shown:
        return False
    return box["width"] > 10 and box["height"] > 10 and box["y"] + box["height"] > 0
