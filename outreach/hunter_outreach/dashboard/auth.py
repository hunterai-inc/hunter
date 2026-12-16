"""Who may use Hunter's dashboard.

Adapted from Sellbird's sellbird/dashboard_auth.py (AGPL-3.0-only; Copyright (C) 2026 Voyage Studios LLC, doing
business as Sellbird, and the Sellbird contributors), at commit b9787e43dd06f75fb000b42aab8cd611fd93abb4. Changed for
Hunter: one owner token and no agent token, no cross-origin card route, no Windows branches, a stricter
Content-Security-Policy (no inline script or style), and Hunter's own words.

The dashboard binds to 127.0.0.1, but loopback is not an identity: any local process, any page open in the owner's
browser, and any DNS name pointed at 127.0.0.1 can reach the port. So every request passes, in order:

1. Host: one Host header naming a loopback address, with an optional port. Anything else, including a rebinding
   name that resolves to 127.0.0.1, is refused before any token is looked at.
2. Browser provenance: a request carrying Origin must come from exactly this origin, and Sec-Fetch-Site must be
   same-origin or none. A top-level navigation to / is the one exception: the shell carries no data. No CORS
   header is ever sent, so another site's preflight always fails.
3. Public: only GET or HEAD of /, /favicon.ico, /static/* and /api/instance skip the token. /api/instance answers a caller's
   nonce with an HMAC-SHA256 under the owner token of the dashboard's own port, its instance id and the nonce
   (instance_proof), so Hunter's own process can tell this dashboard from another program that took the port, or
   that relays to a dashboard on another port, before it sends the owner token anywhere.
4. A sign-in code is swapped for a pane session at POST /api/pane/redeem, with a JSON body and no token.
5. Bearer token: everything else needs Authorization: Bearer <token>, compared in constant time. Either the owner
   token (principal "owner"; read from its 0600 file by Hunter's own outreach process, which uses it only to mint
   sign-in codes) or a pane session (principal "pane"). Cookies and query strings are never read.
6. A change with a body must be application/json.

This does not protect against code already running as the same user, which can read the token file or the database.
"""

from __future__ import annotations

import errno
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import stat
import threading
import time
from pathlib import Path

TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43,128}")
NONCE_RE = re.compile(r"[0-9a-f]{32,128}")
_PORT_RE = re.compile(r":[0-9]{1,5}")
CODE_SECONDS = 120
SESSION_SECONDS = 12 * 3600
MAX_OPEN_CODES = 10
MAX_SESSIONS = 5
MAX_FAILED_REDEEMS = 30  # a minute; a code is 256 random bits, this only changes the answer to noise
REDEEM_PATH = "/api/pane/redeem"
CODE_PATH = "/api/pane/code"
INSTANCE_PATH = "/api/instance"
FAVICON_PATH = "/favicon.ico"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
SECURITY_HEADERS = [
    (b"cache-control", b"no-store"),
    # same-origin, not no-referrer: under no-referrer some browsers send Origin: null on POST, which step 2 refuses.
    (b"referrer-policy", b"same-origin"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"content-security-policy", CSP.encode("ascii")),
]
_UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class TokenError(Exception):
    """The owner token cannot be used, so the API stays locked."""


class _ExtraLinkError(TokenError):
    """The token file has another hard link: briefly true while another process publishes it."""


# ── The owner token file ──


def _check_open_file(fd: int, path: Path) -> None:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        raise TokenError(f"{path} is not a regular file. Remove it and open the dashboard again.")
    if st.st_uid != os.geteuid():
        raise TokenError(f"{path} belongs to another user. Remove it and open the dashboard again.")
    if st.st_mode & 0o077:
        raise TokenError(f"{path} can be read or written by other users (mode {stat.S_IMODE(st.st_mode):o}), so the "
                         "token may be known. Remove it and open the dashboard again.")
    if st.st_nlink != 1:
        raise _ExtraLinkError(f"{path} has other hard links. Remove it and open the dashboard again.")


def _read_token(path: Path) -> str | None:
    """The stored token, None when there is no file, TokenError when it cannot be trusted."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.EMLINK):
            raise TokenError(f"{path} is a symbolic link. Remove it and open the dashboard again.") from error
        raise TokenError(f"Hunter cannot read {path}: {error.strerror}.") from error
    try:
        _check_open_file(fd, path)
        data = os.read(fd, 4097)
    finally:
        os.close(fd)
    try:
        token = data.decode("ascii").strip()
    except UnicodeDecodeError:
        token = ""
    if len(data) > 4096 or not TOKEN_RE.fullmatch(token):
        raise TokenError(f"{path} does not hold a valid token. Remove it and open the dashboard again.")
    return token


def _read_settled(path: Path) -> str | None:
    """Read, waiting a moment while another process is between publishing its file and removing its draft."""
    for _ in range(50):
        try:
            return _read_token(path)
        except _ExtraLinkError:
            time.sleep(0.01)
    return _read_token(path)


def read_token(path: Path) -> str | None:
    """The stored owner token without making one: None when there is no file, TokenError when it cannot be trusted."""
    return _read_settled(Path(path))


def _publish_token(path: Path, token: str) -> None:
    """Write the token where nobody else can read it, then publish it under its name without replacing a file."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(tmp, flags, 0o600)
    try:
        os.fchmod(fd, 0o600)  # exact, whatever the umask
        os.write(fd, (token + "\n").encode("ascii"))
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        os.link(tmp, path)  # atomic, and refuses to replace anything
    except FileExistsError:
        pass  # another process won the race; its token is used
    finally:
        tmp.unlink(missing_ok=True)


def load_or_create_token(path: Path) -> str:
    path = Path(path)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as error:
        raise TokenError(f"Hunter cannot create {path.parent}: {error.strerror}.") from error
    token = _read_settled(path)
    if token is not None:
        return token
    try:
        _publish_token(path, secrets.token_urlsafe(32))
    except OSError as error:
        raise TokenError(f"Hunter cannot create {path}: {error.strerror}.") from error
    token = _read_settled(path)
    if token is None:
        raise TokenError(f"{path} disappeared while it was made. Open the dashboard again.")
    return token


REPLACED = ("This dashboard's owner token was removed or replaced, so the dashboard has stopped and every tab is "
            "signed out. Ask Claude to open the Hunter dashboard again.")


class TokenStore:
    """The owner token for this process: loaded or created once, then checked against its file on every use. When the
    file is removed or holds another token, the token is never used again, `on_change` is called (the dashboard stops
    itself) and every request is refused: removing the token file signs everyone out."""

    def __init__(self, path: Path, on_change=None):
        self.path = Path(path)
        self.on_change = on_change
        self._token: str | None = None
        self._replaced = False
        self._lock = threading.Lock()

    def replaced(self) -> bool:
        """True once the file no longer holds the token this process loaded."""
        with self._lock:
            if self._token is None or self._replaced:
                return self._replaced
            try:
                now = _read_settled(self.path)
            except TokenError:
                now = None
            self._replaced = now != self._token
            return self._replaced

    def get(self) -> str:
        with self._lock:
            if self._token is None:
                self._token = load_or_create_token(self.path)
                return self._token
        if self.replaced():
            if self.on_change:
                self.on_change()
            raise TokenError(REPLACED)
        return self._token


PROOF_DOMAIN = b"hunter-dashboard-instance-proof\x00"


def instance_proof(token: str, port: int, instance: str, nonce: str) -> str:
    """HMAC-SHA256 under the owner token of the port the dashboard listens on, its instance id and the caller's nonce,
    hex. Only a holder of the owner token can make it, and it reveals nothing of the token. Binding the port and the
    instance means a program on another port cannot relay the nonce to a live dashboard elsewhere and pass its answer
    off as its own, with or without rewriting the instance id."""
    message = PROOF_DOMAIN + f"{int(port)}\x00{instance}\x00{nonce}".encode("utf-8")
    return hmac.new(token.encode("ascii"), message, hashlib.sha256).hexdigest()


# ── Request checks ──


def parse_host(value: str) -> str | None:
    """The host name from a Host header value, lower-cased, or None when it is malformed."""
    if not value or len(value) > 262 or any(ord(c) <= 32 or ord(c) >= 127 for c in value):
        return None
    if value.startswith("["):
        end = value.find("]")
        if end < 0:
            return None
        host, rest = value[1:end], value[end + 1:]
        if not host or ":" not in host or "%" in host:
            return None  # brackets are for IPv6 literals only, without a zone id
    else:
        host, sep, port = value.partition(":")
        rest = sep + port
        if not host or ":" in port:
            return None
    if rest and (not _PORT_RE.fullmatch(rest) or not 0 < int(rest[1:]) <= 65535):
        return None
    return host.lower()


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    if "%" in host:
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_public(method: str, path: str) -> bool:
    if method not in ("GET", "HEAD"):
        return False
    if path in ("/", INSTANCE_PATH, FAVICON_PATH):
        return True
    if not path.startswith("/static/"):
        return False
    return all(segment not in ("", ".", "..") for segment in path[len("/static/"):].split("/"))


def bearer_ok(header_values: list[str], token: str) -> bool:
    if len(header_values) != 1:
        return False
    scheme, _, presented = header_values[0].partition(" ")
    if scheme.lower() != "bearer":
        return False
    return hmac.compare_digest(presented.strip().encode("utf-8", "replace"), token.encode("ascii"))


def _is_json(content_type: str) -> bool:
    return content_type.split(";", 1)[0].strip().lower() == "application/json"


# ── Sign-in codes for Claude's browser pane ──
#
# Claude never gets the owner token. Hunter's outreach process asks for a sign-in code with it, puts the code in the
# link's #fragment, and the page swaps the code, once, for a pane session of its own. Whoever drives that pane can
# click what the owner can click there; Hunter's instructions forbid Claude to click Confirm or Approve.


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()


class PaneSessions:
    """Sign-in codes and the sessions they become. In memory only, so a restarted dashboard signs every pane out.
    Only digests are kept."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._codes: dict[str, float] = {}
        self._sessions: dict[str, float] = {}
        self._failures: list[float] = []

    def _sweep(self, now: float) -> None:
        self._codes = {k: v for k, v in self._codes.items() if v > now}
        self._sessions = {k: v for k, v in self._sessions.items() if v > now}
        self._failures = [t for t in self._failures if t > now - 60]

    def mint(self) -> str | None:
        """A new code, or None while too many are open."""
        with self._lock:
            now = self._clock()
            self._sweep(now)
            if len(self._codes) >= MAX_OPEN_CODES:
                return None
            code = secrets.token_urlsafe(32)
            self._codes[_digest(code)] = now + CODE_SECONDS
            return code

    def refusing(self) -> bool:
        """True while too many redeems failed this minute: a failed one is then answered 'too many tries'."""
        with self._lock:
            self._sweep(self._clock())
            return len(self._failures) >= MAX_FAILED_REDEEMS

    def redeem(self, code) -> str | None:
        """A session token for a good code, once. None for a used, expired or unknown code. Failures are counted (see
        refusing) but never refuse a good code: a code is 256 random bits, and a cap that did would let any local
        program lock the owner out."""
        with self._lock:
            now = self._clock()
            self._sweep(now)
            if not isinstance(code, str) or not TOKEN_RE.fullmatch(code) or self._codes.pop(_digest(code), None) is None:
                self._failures.append(now)
                return None
            while len(self._sessions) >= MAX_SESSIONS:
                del self._sessions[min(self._sessions, key=self._sessions.get)]
            token = secrets.token_urlsafe(32)
            self._sessions[_digest(token)] = now + SESSION_SECONDS
            return token

    def check(self, header_values: list[str]) -> bool:
        if len(header_values) != 1:
            return False
        scheme, _, presented = header_values[0].partition(" ")
        if scheme.lower() != "bearer" or not presented.strip():
            return False
        with self._lock:
            self._sweep(self._clock())
            want = _digest(presented.strip())
            return any(hmac.compare_digest(want, k) for k in self._sessions)


class Guard:
    """ASGI middleware: the checks in the module docstring on every request, the security headers on every answer."""

    def __init__(self, app, store: TokenStore, panes: PaneSessions):
        self.app, self.store, self.panes = app, store, panes

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return

        headers: dict[str, list[str]] = {}
        for k, v in scope.get("headers") or []:
            headers.setdefault(k.decode("latin-1").lower(), []).append(v.decode("latin-1"))

        async def send_secured(message):
            if message["type"] == "http.response.start":
                mine = {name for name, _ in SECURITY_HEADERS}
                kept = [(k, v) for k, v in message.get("headers", []) if k.lower() not in mine]
                message = {**message, "headers": kept + SECURITY_HEADERS}
            await send(message)

        async def deny(status: int, code: str, message: str, extra=()):
            body = json.dumps({"error": code, "message": message}).encode()
            await send_secured({"type": "http.response.start", "status": status,
                                "headers": [(b"content-type", b"application/json"),
                                            (b"content-length", str(len(body)).encode()), *extra]})
            await send_secured({"type": "http.response.body", "body": body})

        method, path = scope.get("method", "GET").upper(), scope.get("path", "")
        first = lambda name: (headers.get(name) or [""])[0]

        # 1. Host, before anything else.
        hosts = headers.get("host", [])
        host = parse_host(hosts[0]) if len(hosts) == 1 else None
        if host is None or not is_loopback(host):
            return await deny(400, "bad_host", "Hunter's dashboard answers only to 127.0.0.1 or localhost.")

        # 2. Browser provenance.
        navigation = (method in ("GET", "HEAD") and path == "/" and first("sec-fetch-mode") == "navigate"
                      and first("sec-fetch-dest") == "document")
        origins = headers.get("origin", [])
        if origins and (len(origins) != 1 or origins[0].lower() != f"http://{hosts[0].lower()}") and not navigation:
            return await deny(403, "cross_origin", "Requests from another site are refused.")
        site = headers.get("sec-fetch-site", [])
        if site and site[0].lower() not in ("same-origin", "none") and not navigation:
            return await deny(403, "cross_origin", "Requests from another site are refused.")

        state = scope.setdefault("state", {})
        # 3. The shell, its files and the instance id.
        if is_public(method, path):
            state["principal"] = "nobody"
            return await self.app(scope, receive, send_secured)

        # 4. A sign-in code is swapped here, with no token yet.
        if method == "POST" and path == REDEEM_PATH:
            if not _is_json(first("content-type")):
                return await deny(415, "unsupported_media_type", "Request bodies must be application/json.")
            state["principal"] = "nobody"
            return await self.app(scope, receive, send_secured)

        # 5. A token. Fail closed when the owner token cannot be read.
        authorization = headers.get("authorization", [])
        try:
            token = self.store.get()
        except TokenError as error:
            return await deny(503, "token_unavailable", str(error))
        if bearer_ok(authorization, token):
            state["principal"] = "owner"
        elif self.panes.check(authorization):
            state["principal"] = "pane"
        else:
            return await deny(401, "unauthorized",
                              "This tab is not signed in. Ask Claude to open the Hunter dashboard again.",
                              extra=[(b"www-authenticate", b'Bearer realm="hunter"')])

        # 6. A change carries JSON or nothing.
        if method in _UNSAFE:
            length = first("content-length").strip()
            has_body = bool(headers.get("transfer-encoding")) or length not in ("", "0")
            if has_body and not _is_json(first("content-type")):
                return await deny(415, "unsupported_media_type", "Request bodies must be application/json.")
        return await self.app(scope, receive, send_secured)
