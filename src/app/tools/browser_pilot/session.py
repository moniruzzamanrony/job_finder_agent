"""Entry point: opens browser sessions, finds them by id and closes them.

async with BrowserPilot(PilotConfig()) as pilot:
    session_id, page = await pilot.open("https://example.com")
    result = await pilot.run(session_id, [PilotAction(...)])
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self
from uuid import uuid4

from playwright.async_api import BrowserContext, Playwright, ProxySettings, async_playwright
from playwright.async_api import Error as PlaywrightError

from app.tools.browser_pilot.exceptions import (
    BrowserFailedError,
    ProfileInUseError,
    SessionNotFoundError,
    TooManySessionsError,
)
from app.tools.browser_pilot.schemas import PageSnapshot, PilotAction, RunResult
from app.tools.browser_pilot.pilot_runner import BrowserSession
from app.tools.browser_pilot.url_guard import check_url

logger = logging.getLogger(__name__)

ACTION_TIMEOUT_MS = 10_000
PAGE_LOAD_TIMEOUT_MS = 30_000
CLEANUP_INTERVAL_SECONDS = 30


@dataclass(frozen=True)
class PilotConfig:
    headless: bool = True
    channel: str | None = None  # "chrome" uses the installed Google Chrome
    default_profile: str | None = None  # for sessions opened without a profile
    profile_dir: Path = Path("local-data/browser-profiles")
    user_agent: str | None = None
    locale: str | None = None
    timezone: str | None = None
    proxy_server: str | None = None
    proxy_username: str | None = None
    proxy_password: str | None = field(default=None, repr=False)
    pace: float = 1.0
    max_sessions: int = 3
    idle_seconds: float = 900
    allow_private_urls: bool = False


@dataclass
class _Entry:
    session: BrowserSession
    profile: str | None


class BrowserPilot:
    """Sessions live in memory: they end with the server, but named profiles stay on disk."""

    def __init__(self, config: PilotConfig) -> None:
        self._config = config
        self._playwright: Playwright | None = None
        self._start_lock = asyncio.Lock()
        self._cleanup: asyncio.Task[None] | None = None
        self._sessions: dict[str, _Entry] = {}
        self._opening: list[str | None] = []  # the profile of each session being opened

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close_all()

    async def open(self, url: str, profile: str | None = None) -> tuple[str, PageSnapshot]:
        """Open `url` in a new browser. A named `profile` keeps cookies and logins on disk."""
        await check_url(url, self._config.allow_private_urls)
        profile = profile or self._config.default_profile
        if len(self._sessions) + len(self._opening) >= self._config.max_sessions:
            raise TooManySessionsError(self._config.max_sessions)
        used = [entry.profile for entry in self._sessions.values()] + self._opening
        # Ignore case: on macOS and Windows "Me" and "me" are the same folder.
        if profile and profile.casefold() in {name.casefold() for name in used if name}:
            raise ProfileInUseError(profile)

        self._opening.append(profile)
        try:
            async with _browser_errors():
                context = await self._launch(profile)
                session = BrowserSession(
                    context,
                    allow_private_urls=self._config.allow_private_urls,
                    pace=self._config.pace,
                )
                try:
                    snapshot = await session.open(url)
                except BaseException:
                    await session.close()
                    raise
            session_id = uuid4().hex
            self._sessions[session_id] = _Entry(session, profile)
            # Also when someone closes the window by hand.
            context.on("close", lambda _: self._forget(session_id))
            return session_id, snapshot
        finally:
            self._opening.remove(profile)

    async def snapshot(self, session_id: str) -> PageSnapshot:
        async with self._use(session_id) as session:
            return await session.snapshot()

    async def run(
        self, session_id: str, actions: Sequence[PilotAction], *, with_screenshot: bool = False
    ) -> RunResult:
        async with self._use(session_id) as session:
            return await session.run(actions, with_screenshot=with_screenshot)

    async def close(self, session_id: str) -> None:
        entry = self._sessions.pop(session_id, None)
        if entry is None:
            raise SessionNotFoundError(session_id)
        await entry.session.close()

    async def close_all(self) -> None:
        if self._cleanup is not None:
            self._cleanup.cancel()
            await asyncio.gather(self._cleanup, return_exceptions=True)
            self._cleanup = None
        entries = list(self._sessions.values())
        self._sessions.clear()
        await asyncio.gather(*(entry.session.close() for entry in entries))
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    async def close_idle(self) -> None:
        now = time.monotonic()
        for session_id, entry in list(self._sessions.items()):
            idle_for = now - entry.session.last_used
            if not entry.session.is_busy and idle_for >= self._config.idle_seconds:
                logger.info("Closing browser session %s: not used for %.0fs", session_id, idle_for)
                self._sessions.pop(session_id, None)
                await entry.session.close()

    def _forget(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    @asynccontextmanager
    async def _use(self, session_id: str) -> AsyncIterator[BrowserSession]:
        entry = self._sessions.get(session_id)
        if entry is None:
            raise SessionNotFoundError(session_id)
        entry.session.last_used = time.monotonic()
        try:
            async with _browser_errors():
                yield entry.session
        finally:
            entry.session.last_used = time.monotonic()

    async def _launch(self, profile: str | None) -> BrowserContext:
        config = self._config
        user_data_dir: str | Path = ""  # a temporary profile, deleted on close
        if profile is not None:
            user_data_dir = config.profile_dir.resolve() / profile
            # Logged-in cookies are as good as passwords: only this user may read them.
            config.profile_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            user_data_dir.mkdir(exist_ok=True, mode=0o700)

        proxy: ProxySettings | None = None
        if config.proxy_server:
            proxy = {"server": config.proxy_server}
            if config.proxy_username:
                proxy["username"] = config.proxy_username
            if config.proxy_password:
                proxy["password"] = config.proxy_password

        playwright = await self._start_playwright()
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir,
            headless=config.headless,
            channel=config.channel,
            user_agent=config.user_agent,
            locale=config.locale,
            timezone_id=config.timezone,
            proxy=proxy,
            viewport={"width": 1366, "height": 768},
            args=["--disable-blink-features=AutomationControlled"],
        )
        context.set_default_timeout(ACTION_TIMEOUT_MS)
        context.set_default_navigation_timeout(PAGE_LOAD_TIMEOUT_MS)
        return context

    async def _start_playwright(self) -> Playwright:
        async with self._start_lock:
            if self._playwright is None:
                self._playwright = await async_playwright().start()
                self._cleanup = asyncio.create_task(self._close_idle_forever())
            return self._playwright

    async def _close_idle_forever(self) -> None:
        while True:
            await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
            try:
                await self.close_idle()
            except Exception:
                logger.exception("Closing idle browser sessions failed")


@asynccontextmanager
async def _browser_errors() -> AsyncIterator[None]:
    try:
        yield
    except PlaywrightError as error:
        logger.warning("Browser error: %s", error.message.splitlines()[0])
        raise BrowserFailedError(error.message.splitlines()[0]) from error
