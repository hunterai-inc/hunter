"""Read a company's own website: the home page and the few pages most likely to answer the checks.

Polite by design: robots.txt is obeyed, one request a second per site, a 10 second timeout,
at most 2 MB a page, web pages only. The user agent names the project, never the owner.
"""

from __future__ import annotations

import asyncio
import re
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

USER_AGENT = "HunterBot/0.1 (+https://github.com/hunterai-inc/hunter/blob/main/docs/privacy-and-data.md)"
TIMEOUT = 10.0
MAX_PAGES = 6
MAX_BYTES = 2_000_000
MAX_TEXT = 200_000
MIN_TEXT = 200
PER_DOMAIN_GAP = 1.0
LIKELY = re.compile(r"contact|book|appointment|schedul|about|team|hours|service|pricing|price", re.I)


class Unreadable(Exception):
    """The site could not be read. The message says why, in words the owner can read."""


def text_of(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()
    lines = (" ".join(line.split()) for line in soup.get_text("\n").splitlines())
    return "\n".join(line for line in lines if line)[:MAX_TEXT]


def likely_links(html: str, base: str) -> list[str]:
    """Links on the same host whose words or path suggest booking, contact, team, hours, services or prices."""
    host, home = urlparse(base).hostname, base.rstrip("/")
    seen, out = set(), []
    for anchor in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = urljoin(base, anchor["href"]).split("#")[0]
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or parsed.hostname != host or url in seen or url.rstrip("/") == home:
            continue
        seen.add(url)
        if LIKELY.search(anchor.get_text(" ")) or LIKELY.search(parsed.path):
            out.append(url)
    return out[: MAX_PAGES - 1]


async def _get(client: httpx.AsyncClient, url: str) -> tuple[str, str] | None:
    """(final url, html), or None when the answer is not a web page under the size cap."""
    try:
        async with client.stream("GET", url) as response:
            if response.status_code != 200 or "text/html" not in response.headers.get("content-type", ""):
                return None
            body = b""
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    return None
            return str(response.url), body.decode(response.encoding or "utf-8", errors="replace")
    except httpx.HTTPError:
        return None


async def read_site(domain: str, client: httpx.AsyncClient, sleep=asyncio.sleep) -> list[dict]:
    """Up to six pages of one site as [{url, text}]. Raises Unreadable when not even the home page can be read."""
    base = f"https://{domain}/"
    robots = RobotFileParser()
    try:
        answer = await client.get(urljoin(base, "/robots.txt"))
        robots.parse(answer.text.splitlines() if answer.status_code == 200 else [])
    except httpx.HTTPError:
        robots.parse([])
    if not robots.can_fetch(USER_AGENT, base):
        raise Unreadable("its robots.txt asks robots not to read it")
    await sleep(PER_DOMAIN_GAP)
    home = await _get(client, base)
    if home is None:
        raise Unreadable("the website did not answer with a web page")
    final, html = home
    found = [{"url": final, "text": text_of(html)}]
    for url in likely_links(html, final):
        if not robots.can_fetch(USER_AGENT, url):
            continue
        await sleep(PER_DOMAIN_GAP)
        page = await _get(client, url)
        if page:
            found.append({"url": page[0], "text": text_of(page[1])})
    if sum(len(p["text"]) for p in found) < MIN_TEXT:
        raise Unreadable("it shows almost no text without JavaScript")
    return found
