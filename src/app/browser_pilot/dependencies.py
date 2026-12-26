from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings
from app.tools.browser_pilot.session import BrowserPilot, PilotConfig


def create_browser_pilot(settings: Settings) -> BrowserPilot:
    return BrowserPilot(
        PilotConfig(
            headless=settings.browser_headless,
            channel=settings.browser_channel or None,
            default_profile=settings.browser_profile or None,
            profile_dir=settings.browser_profile_dir,
            user_agent=settings.browser_user_agent or None,
            locale=settings.browser_locale or None,
            timezone=settings.browser_timezone or None,
            proxy_server=settings.browser_proxy_server or None,
            proxy_username=settings.browser_proxy_username or None,
            proxy_password=settings.browser_proxy_password or None,
            pace=settings.browser_pace,
            max_sessions=settings.browser_max_sessions,
            idle_seconds=settings.browser_idle_minutes * 60,
            allow_private_urls=settings.browser_allow_private_urls,
        )
    )


def get_browser_pilot(request: Request) -> BrowserPilot:
    """The one pilot of this server, created in main.py's lifespan."""
    pilot: BrowserPilot = request.app.state.browser_pilot
    return pilot


BrowserPilotDep = Annotated[BrowserPilot, Depends(get_browser_pilot)]
