"""Keeps the browser away from this machine and its private network (SSRF).

URLs come from API callers, and what the browser sees is sent back to them. Every URL is
checked before it is opened, and the page's address again before its content is read, because
a redirect or a link can lead somewhere else. The browser looks the host up by itself, so a
DNS record that changes between the two lookups is not caught: on a server, block private
addresses in the firewall too.
"""

import asyncio
import socket
from ipaddress import ip_address
from urllib.parse import urlsplit

from app.tools.browser_pilot.exceptions import UrlNotAllowedError


async def check_url(url: str, allow_private: bool) -> None:
    """Raise UrlNotAllowedError unless `url` is an http(s) URL on the public internet."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        raise UrlNotAllowedError("The URL is not valid") from None
    if parts.scheme not in ("http", "https") or not host:
        raise UrlNotAllowedError("Only http and https URLs can be opened")
    if allow_private:
        return

    try:
        found = await asyncio.get_running_loop().getaddrinfo(
            host, port or 443, type=socket.SOCK_STREAM
        )
    except OSError, UnicodeError:
        raise UrlNotAllowedError(f"The host {host} was not found") from None
    # "fe80::1%en0": drop the network interface after the %.
    addresses = [ip_address(str(info[4][0]).split("%")[0]) for info in found]
    if not all(address.is_global for address in addresses):
        raise UrlNotAllowedError(f"The host {host} is on a private network")


async def check_opened_url(url: str, allow_private: bool) -> None:
    """Like check_url, but accepts the browser's own pages, such as about:blank."""
    if urlsplit(url).scheme in ("about", "blob", "data", "chrome-error"):
        return
    await check_url(url, allow_private)
