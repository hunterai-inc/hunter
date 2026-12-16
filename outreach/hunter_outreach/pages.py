"""Read a company's own website: the home page and the few pages most likely to answer the checks.

Polite by design: robots.txt is obeyed, one request a second per site, a 10 second timeout,
at most 2 MB a page, web pages only, and never off the company's own site. The user agent names the project, never the owner.

Never the owner's own network: only https on the default port, never an address typed as a site's name, and every
name is resolved before connecting and refused when any of its addresses is private, loopback, link-local, shared or
otherwise not public (a cloud metadata address among them). The connection goes to the address that was checked, so
the name cannot be pointed elsewhere between the check and the request. Every redirect is checked the same way.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpcore
import httpx
from bs4 import BeautifulSoup

USER_AGENT = "HunterBot/0.1 (+https://github.com/hunterai-inc/hunter/blob/main/docs/privacy-and-data.md)"
TIMEOUT = 10.0
MAX_PAGES = 6
MAX_BYTES = 2_000_000
MAX_TEXT = 200_000
MIN_TEXT = 200
PER_DOMAIN_GAP = 1.0
MAX_ROBOTS_BYTES = 500_000
MAX_REDIRECTS = 3
REDIRECTS = (301, 302, 303, 307, 308)


class Unreadable(Exception):
    """The site could not be read. The message says why, in words the owner can read."""


PRIVATE = "its name points to a private or local network address, which Hunter never reads"


def public_address(text: str) -> bool:
    """True only for an address on the public internet: never private, loopback, link-local (the cloud metadata
    address 169.254.169.254 is one), shared (100.64.0.0/10), multicast, reserved or unspecified, in IPv4 or IPv6."""
    try:
        ip = ipaddress.ip_address(str(text).split("%", 1)[0])
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return ip.is_global and not ip.is_multicast


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


class PublicOnly(httpcore.AsyncNetworkBackend):
    """httpcore's network backend, resolving each name first and connecting only to a public address it checked."""

    def __init__(self, network=None, resolve=None):
        self.network = network or httpcore.AnyIOBackend()
        self.resolve = resolve or _resolve

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            addresses = await self.resolve(host, port)
        except OSError as error:
            raise httpcore.ConnectError(f"the name could not be resolved ({type(error).__name__})") from None
        if not addresses or not all(public_address(a) for a in addresses):
            raise httpcore.ConnectError(PRIVATE)
        return await self.network.connect_tcp(addresses[0], port, timeout=timeout, local_address=local_address,
                                              socket_options=socket_options)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise httpcore.ConnectError("Hunter reads websites only")

    async def sleep(self, seconds):
        await self.network.sleep(seconds)


def client(resolve=None, network=None) -> httpx.AsyncClient:
    """The site reader's own client: no proxy from the environment, and every connection through PublicOnly."""
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    transport._pool = httpcore.AsyncConnectionPool(ssl_context=transport._pool._ssl_context,
                                                   network_backend=PublicOnly(network, resolve))
    return httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, follow_redirects=True,
                             trust_env=False, transport=transport)


def _named_host(netloc: str) -> bool:
    """True for a website's name on the default port: not an IP address, not a port, nothing but a name."""
    parsed = urlparse(f"https://{netloc}/")
    host = parsed.hostname or ""
    try:
        port = parsed.port
    except ValueError:
        return False
    if port is not None or not host or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return not re.fullmatch(r"[\d.]+", host)


HIDDEN_STYLE = re.compile(r"(display\s*:\s*none|visibility\s*:\s*hidden)", re.I)


def text_of(html: str) -> str:
    """The text a visitor sees. Text hidden with the hidden attribute, aria-hidden or an inline display:none or
    visibility:hidden is left out: it is the cheapest place to hide instructions for a model."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()
    for tag in soup.find_all(lambda t: t.has_attr("hidden") or str(t.get("aria-hidden", "")).lower() == "true"
                             or bool(HIDDEN_STYLE.search(str(t.get("style", ""))))):
        if not tag.decomposed:
            tag.decompose()
    lines = (" ".join(line.split()) for line in soup.get_text("\n").splitlines())
    return "\n".join(line for line in lines if line)[:MAX_TEXT]


# Pages most likely to answer the checks, best first. A link matches the first group its words or path fit.
PRIORITY = [re.compile(p, re.I) for p in (
    r"\b(book|appointment|schedul|reserv)", r"\b(contact)", r"\b(team|staff|about|doctor|dentist|people)",
    r"\b(hours|location|visit)", r"\b(service|pricing|price|fees|menu)")]
NOT_USEFUL = re.compile(r"\b(privacy|terms|cookies?|login|log-?in|sign-?in|sign-?up|my-?account|cart|checkout|careers|jobs)\b", re.I)


def on_site(host: str, domain: str) -> bool:
    """True when a host is the company's domain or one of its subdomains (www counts as one). Never a parent."""
    host, domain = host.lower(), domain.lower()
    return bool(host) and bool(domain) and (host == domain or host.endswith("." + domain))


def likely_links(html: str, base: str, domain: str) -> list[str]:
    """Links on the company's site whose words or path suggest booking, contact, team, hours, services or prices, best
    first. /contact and /contact/ are one page."""
    seen, scored = set(), []
    for anchor in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        url = urljoin(base, anchor["href"]).split("#")[0]
        parsed = urlparse(url)
        key = parsed._replace(path=parsed.path.rstrip("/")).geturl()
        if parsed.scheme not in ("http", "https") or not on_site(parsed.hostname or "", domain) \
                or parsed.path in ("", "/") or key in seen:
            continue
        seen.add(key)
        words = f"{anchor.get_text(' ')} {parsed.path}"
        if NOT_USEFUL.search(words):
            continue
        rank = next((i for i, pattern in enumerate(PRIORITY) if pattern.search(words)), None)
        if rank is not None:
            scored.append((rank, len(scored), url))
    return [url for _, _, url in sorted(scored)][: MAX_PAGES - 1]


PLAIN_HTTP = "the website sends visitors to an unencrypted http address, which Hunter never reads"


class _Skip(Exception):
    """This page is not read: robots.txt forbids it, or it sends visitors to another site."""

    def __init__(self, why: str):
        self.why = why


class _Reply:
    def __init__(self, url, status, location, body):
        self.url, self.status, self.location, self.body = url, status, location, body


class _Reader:
    """One read_site call: spaces every request, checks robots.txt per host, stays on the company's domain and its subdomains."""

    def __init__(self, domain, client, sleep):
        self.domain, self.client, self.sleep = domain.lower(), client, sleep
        self.rules: dict[str, RobotFileParser] = {}
        self.started = False

    def in_family(self, url: str) -> bool:
        """https only, on the default port, on the company's domain or its subdomains: never down to plain http."""
        parsed = urlparse(url)
        return parsed.scheme == "https" and _named_host(parsed.netloc) and on_site(parsed.hostname or "", self.domain)

    async def send(self, url: str, limit: int, html_only: bool) -> _Reply | None:
        """One request, spaced from the last, under an overall deadline. None when it fails, or is too big."""
        if self.started:
            await self.sleep(PER_DOMAIN_GAP)
        self.started = True
        try:
            async with asyncio.timeout(TIMEOUT):
                async with self.client.stream("GET", url, headers={"User-Agent": USER_AGENT}, follow_redirects=False) as response:
                    status, location = response.status_code, response.headers.get("location")
                    if status == 200 and html_only and "text/html" not in response.headers.get("content-type", ""):
                        return _Reply(url, status, location, None)
                    body = b""
                    if status not in REDIRECTS:
                        async for chunk in response.aiter_bytes():
                            body += chunk
                            if len(body) > limit:
                                return _Reply(url, status, location, None)
                    return _Reply(url, status, location, body.decode(response.encoding or "utf-8", errors="replace"))
        except httpx.ConnectError as error:
            if PRIVATE in str(error):
                raise _Skip(PRIVATE) from None
            return None
        except (httpx.HTTPError, TimeoutError):
            return None

    async def follow(self, url: str, limit: int, html_only: bool, check: bool) -> _Reply | None:
        """GET with redirects followed by hand: only on the company's domain or its subdomains, each target checked against robots.txt."""
        reply = None
        for _ in range(MAX_REDIRECTS + 1):
            if check and not (await self.robots(url)).can_fetch(USER_AGENT, url):
                raise _Skip("its robots.txt asks robots not to read it")
            reply = await self.send(url, limit, html_only)
            if reply is None or reply.status not in REDIRECTS or not reply.location:
                return reply
            url = urljoin(url, reply.location)
            if not self.in_family(url):
                parsed = urlparse(url)
                if parsed.scheme == "http" and on_site(parsed.hostname or "", self.domain):
                    raise _Skip(PLAIN_HTTP)
                raise _Skip("the website sends visitors to another site")
        return reply

    async def robots(self, url: str) -> RobotFileParser:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self.rules:
            try:
                reply = await self.follow(origin + "/robots.txt", MAX_ROBOTS_BYTES, False, check=False)
            except _Skip as skip:
                if skip.why == PRIVATE:
                    raise Unreadable(PRIVATE) from None
                raise Unreadable(f"its robots.txt could not be read: {skip.why}") from None
            if reply is None or reply.body is None or reply.status >= 500 or reply.status in REDIRECTS:
                raise Unreadable("its robots.txt could not be read")
            if reply.status == 429:  # "slow down": not a robots.txt that allows everything
                raise Unreadable("its robots.txt could not be read: the site asked robots to slow down")
            parser = RobotFileParser()
            parser.parse(reply.body.splitlines() if reply.status == 200 else [])
            if reply.status in (401, 403):  # as Python's own robots reader treats it: read nothing
                parser.disallow_all = True
            self.rules[origin] = parser
            final = urlparse(reply.url)  # a robots.txt reached by a redirect is that origin's own: not read again
            self.rules.setdefault(f"{final.scheme}://{final.netloc}", parser)
        return self.rules[origin]

    async def page(self, url: str) -> tuple[str, str]:
        """(final url, html). Raises _Skip with the reason when the answer is not a readable web page."""
        reply = await self.follow(url, MAX_BYTES, True, check=True)
        if reply is None:
            raise _Skip("the website could not be reached")
        if reply.status in REDIRECTS and reply.location:
            raise _Skip("the website redirects too many times")
        if reply.status != 200:
            raise _Skip(f"the website answered with status {reply.status}")
        if reply.body is None:
            raise _Skip("the page is not a web page, or is larger than 2 MB")
        return reply.url, reply.body


async def read_site(domain: str, client: httpx.AsyncClient, sleep=asyncio.sleep) -> list[dict]:
    """Up to six pages of one site as [{url, text, html}]. Raises Unreadable when not even the home page can be read."""
    if not _named_host(domain):
        raise Unreadable("it is not a website's name (an address or a port is never read)")
    reader = _Reader(domain, client, sleep)
    try:
        final, html = await reader.page(f"https://{domain}/")
    except _Skip as skip:
        raise Unreadable(skip.why) from None
    found = [{"url": final, "text": text_of(html), "html": html}]
    for url in likely_links(html, final, reader.domain):
        try:
            page_url, page_html = await reader.page(url)
        except (_Skip, Unreadable):  # one page we may not or cannot read does not spoil the rest
            continue
        if any(p["url"].rstrip("/") == page_url.rstrip("/") for p in found):  # two links that land on one page
            continue
        found.append({"url": page_url, "text": text_of(page_html), "html": page_html})
    if sum(len(p["text"]) for p in found) < MIN_TEXT:
        raise Unreadable("it shows almost no text without JavaScript")
    return found
