"""Hunter's dashboard app: Starlette, served by uvicorn on 127.0.0.1 (run.serve).

Every request passes auth.Guard first. The page routes read through dashboard.api, which calls the same functions the
outreach tools call. The app exits by itself after two hours with no signed-in request.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from hunter import store
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from .. import mailbox, registry, setup
from . import api, auth, bundle

WEB = Path(__file__).resolve().parent / "web"
IDLE_SECONDS = 2 * 3600
MAX_BODY = 1_000_000
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
         ".txt": "text/plain; charset=utf-8"}
ORDINARY = (sqlite3.Error, OSError, TypeError, KeyError, IndexError)


class Json(JSONResponse):
    """JSON that never fails on a date or a path: they become text."""

    def render(self, content) -> bytes:
        return json.dumps(content, ensure_ascii=False, default=str, separators=(",", ":")).encode("utf-8")


class Idle:
    """When the last request came."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.last = clock()

    def touch(self) -> None:
        self.last = self.clock()

    def idle_for(self) -> float:
        return self.clock() - self.last


async def watch(idle: Idle, stop, *, limit: float = IDLE_SECONDS, every: float = 60.0, sleep=asyncio.sleep,
                token_gone=lambda: False) -> None:
    """Call stop() once nothing has asked for anything for `limit` seconds, or once the owner token file was removed
    or replaced (looked at every minute, so a dashboard nobody uses still stops)."""
    while True:
        await sleep(every)
        if idle.idle_for() >= limit or token_gone():
            stop()
            return


class Touch:
    """ASGI wrapper inside the Guard: only a signed-in request (the owner token or a pane session) counts as
    activity. A refused one, the public shell and files, and a sign-in attempt do not, so another page or program
    cannot keep the dashboard awake."""

    def __init__(self, app, idle: Idle):
        self.app, self.idle = app, idle

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("state", {}).get("principal") in ("owner", "pane"):
            self.idle.touch()
        await self.app(scope, receive, send)


class TooLarge(ValueError):
    """A request body over MAX_BODY: refused with 413 before the rest of it is read."""


def answer(fn):
    """A route's errors as sentences: a ValueError (raised on purpose, for the owner) is 400, a body too large 413, an
    ordinary failure 500. A dict becomes JSON."""

    @functools.wraps(fn)
    async def endpoint(request: Request) -> Response:
        try:
            out = await fn(request)
        except TooLarge as error:
            return Json({"error": "too_large", "message": str(error)}, 413)
        except ValueError as error:
            return Json({"error": "refused", "message": str(error)}, 400)
        except ORDINARY as error:
            return Json({"error": "failed", "message": f"Hunter could not finish that ({type(error).__name__}: {error})."},
                        500)
        except Exception as error:  # noqa: BLE001  (never a traceback page; the type goes to the owner, as above)
            return Json({"error": "failed", "message": f"Hunter could not finish that ({type(error).__name__})."}, 500)
        return out if isinstance(out, Response) else Json(out)

    return endpoint


async def body(request: Request) -> dict:
    """The request's JSON object, or {} when it has no body. A body over MAX_BODY is refused on its Content-Length
    before any of it is read, and, without one, as soon as the bytes read pass the cap."""
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.strip().isdigit():
            raise ValueError("The request's Content-Length is not a number.")
        if int(declared) > MAX_BODY:
            raise TooLarge("That request is too large.")
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_BODY:
            raise TooLarge("That request is too large.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("The request body is not JSON.") from None
    if not isinstance(data, dict):
        raise ValueError("The request body must be a JSON object.")
    return data


def principal(request: Request) -> str:
    return request.scope.get("state", {}).get("principal", "nobody")


async def _read(fn, *args):
    """A page read in a worker thread, on its own connection, with the workspace it describes."""

    def job():
        with closing(store.connect()) as con:
            return {**fn(con, *args), **api.framing(con)}

    return await run_in_threadpool(job)


async def _read_async(fn, *args):
    with closing(store.connect()) as con:
        return {**(await fn(con, *args)), **api.framing(con)}


@answer
async def home_page(request: Request):
    return await _read_async(api.home)


@answer
async def outbound_page(request: Request):
    return await _read(api.outbound)


@answer
async def outgoing_page(request: Request):
    return await _read(api.outgoing)


@answer
async def held_page(request: Request):
    return await _read(api.held)


@answer
async def replies_page(request: Request):
    return await _read(api.replies_tab)


@answer
async def reports_page(request: Request):
    return await _read(api.reports)


@answer
async def accounts_page(request: Request):
    q = request.query_params
    return await _read(api.accounts, q.get("fit", ""), q.get("tier", ""), q.get("q", ""), api.whole(q.get("offset")),
                       api.whole(q.get("limit"), api.PAGE_SIZE))


@answer
async def account_page(request: Request):
    return await _read(api.account, request.path_params["account_id"])


@answer
async def email_page(request: Request):
    return await _read(api.email, request.query_params.get("id"))


@answer
async def people_page(request: Request):
    q = request.query_params
    return await _read(api.people_list, q.get("q", ""), q.get("filter", ""), api.whole(q.get("offset")),
                       api.whole(q.get("limit"), api.PAGE_SIZE))


@answer
async def opportunities_page(request: Request):
    return await _read(api.opportunities)


@answer
async def setup_page(request: Request):
    return await _read_async(api.setup_page)


OWNER_TOKEN_ONLY_LINKS = ("The owner token only makes sign-in links. Preview and Confirm from a signed-in dashboard "
                          "page.")


def _pane_only(request: Request):
    """A change is made from a signed-in pane only: the owner token, which Hunter's outreach process holds, makes
    sign-in links and nothing else."""
    if principal(request) != "pane":
        return Json({"error": "forbidden", "message": OWNER_TOKEN_ONLY_LINKS}, 403)
    return None


@answer
async def preview_action(request: Request):
    if refused := _pane_only(request):
        return refused
    given = await body(request)
    with closing(store.connect()) as con:
        return await api.preview(con, str(given.get("action") or ""), given.get("inputs"), origin="pane")


@answer
async def run_action(request: Request):
    if refused := _pane_only(request):
        return refused
    given = await body(request)
    action = given.get("action")
    with closing(store.connect()) as con:
        return await api.run(con, str(given.get("preview_id") or ""), str(action) if action else None, origin="pane")


@answer
async def mailbox_sign_in(request: Request):
    if refused := _pane_only(request):
        return refused
    if request.method == "GET":
        return mailbox.SIGN_IN.state()
    return mailbox.SIGN_IN.start(str((await body(request)).get("kind") or ""))


@answer
async def mailbox_servers(request: Request):
    if refused := _pane_only(request):
        return refused
    address = str((await body(request)).get("address") or "")
    return await asyncio.to_thread(mailbox.find_servers, address)


@answer
async def mailbox_password(request: Request):
    if refused := _pane_only(request):
        return refused
    given = await body(request)
    servers = {k: given.get(k) for k in ("smtp_host", "smtp_port", "imap_host", "imap_port")}

    def job():
        with closing(store.connect()) as con:
            return mailbox.connect_password(con, str(given.get("address") or ""), str(given.get("password") or ""),
                                            servers)

    return await asyncio.to_thread(job)


@answer
async def mailbox_own_app(request: Request):
    if refused := _pane_only(request):
        return refused
    given = await body(request)
    with closing(store.connect()) as con:
        return mailbox.save_own_app(str(given.get("kind") or ""), str(given.get("client_id") or ""),
                                    str(given.get("client_secret") or ""), str(given.get("tenant_id") or ""), con=con)


@answer
async def mailbox_disconnect(request: Request):
    if refused := _pane_only(request):
        return refused
    with closing(store.connect()) as con:
        return mailbox.disconnect(con)


@answer
async def domain_check(request: Request):
    if refused := _pane_only(request):
        return refused
    with closing(store.connect()) as con:
        return await setup.check_domain(con)


@answer
async def pause_sending(request: Request):
    return await api.pause(str((await body(request)).get("reason") or ""))


API_ROUTES: list[Route] = [
    Route("/api/home", home_page, methods=["GET"]),
    Route("/api/outbound", outbound_page, methods=["GET"]),
    Route("/api/sequences/outgoing", outgoing_page, methods=["GET"]),
    Route("/api/sequences/held", held_page, methods=["GET"]),
    Route("/api/sequences/replies", replies_page, methods=["GET"]),
    Route("/api/sequences/reports", reports_page, methods=["GET"]),
    Route("/api/accounts", accounts_page, methods=["GET"]),
    Route("/api/accounts/{account_id:int}", account_page, methods=["GET"]),
    Route("/api/email", email_page, methods=["GET"]),
    Route("/api/people", people_page, methods=["GET"]),
    Route("/api/opportunities", opportunities_page, methods=["GET"]),
    Route("/api/setup", setup_page, methods=["GET"]),
    Route("/api/preview", preview_action, methods=["POST"]),
    Route("/api/run", run_action, methods=["POST"]),
    Route("/api/pause", pause_sending, methods=["POST"]),
    Route("/api/mailbox/sign-in", mailbox_sign_in, methods=["GET", "POST"]),
    Route("/api/mailbox/servers", mailbox_servers, methods=["POST"]),
    Route("/api/mailbox/password", mailbox_password, methods=["POST"]),
    Route("/api/mailbox/own-app", mailbox_own_app, methods=["POST"]),
    Route("/api/mailbox/disconnect", mailbox_disconnect, methods=["POST"]),
    Route("/api/domain/check", domain_check, methods=["POST"]),
]


def create_app(*, token_path: Path, instance: str, panes: auth.PaneSessions | None = None, idle: Idle | None = None,
               stop=None, on_exit=None):
    """The whole dashboard as one ASGI app: Guard(Touch(Starlette)). `stop` is called after two idle hours;
    `on_exit` when the app shuts down, however it was stopped (run.serve removes the address file there)."""
    # This process never imports the MCP server, which registers outreach's actions and hooks for chat. Without this,
    # approve_emails, save_outreach_settings and resume_outreach would be unknown here. register() only updates two
    # dicts, so a second call changes nothing.
    registry.register()
    panes = panes or auth.PaneSessions()
    idle = idle or Idle()
    tokens = auth.TokenStore(token_path, on_change=stop)

    async def index(request: Request) -> Response:
        return HTMLResponse(bundle.shell_html(), media_type=TYPES[".html"])

    async def favicon(request: Request) -> Response:
        return FileResponse(WEB / "favicon.svg", media_type=TYPES[".svg"])

    async def static(request: Request) -> Response:
        try:
            file = (WEB / request.path_params["path"]).resolve()
            found = WEB in file.parents and file.suffix in TYPES and file.is_file()
        except (OSError, ValueError):  # a NUL byte, a name too long
            found = False
        if not found:
            return Json({"error": "not_found", "message": "No such file."}, 404)
        return FileResponse(file, media_type=TYPES[file.suffix])

    async def which(request: Request) -> Response:
        """The instance id; with ?nonce=<hex>, also the proof that this dashboard holds the owner token."""
        nonce = request.query_params.get("nonce")
        if nonce is None:
            return Json({"instance": instance})
        if not auth.NONCE_RE.fullmatch(nonce):
            return Json({"error": "bad_nonce", "message": "The nonce is 32 to 128 lower-case hex digits."}, 400)
        try:
            token = tokens.get()
        except auth.TokenError as error:
            return Json({"error": "token_unavailable", "message": str(error)}, 503)
        # The port of the socket this request arrived on, never the Host header, which a relaying program controls.
        server = request.scope.get("server")
        if not server or not server[1]:
            return Json({"error": "no_port", "message": "This dashboard cannot tell which port it listens on."}, 503)
        return Json({"instance": instance, "proof": auth.instance_proof(token, server[1], instance, nonce)})

    @answer
    async def redeem(request: Request):
        token = panes.redeem((await body(request)).get("code"))
        if not token and panes.refusing():  # a real code is never refused: only the noise is slowed
            return Json({"error": "too_many_tries",
                         "message": "Too many tries. Wait a minute and ask Claude for a new link."}, 429)
        if not token:
            return Json({"error": "bad_code", "message": "This sign-in link was used already or has expired. Ask "
                                                         "Claude to open the Hunter dashboard again."}, 401)
        return {"token": token}

    @answer
    async def code(request: Request):
        if principal(request) != "owner":
            return Json({"error": "forbidden",
                         "message": "Only Hunter's own outreach process can make a sign-in link."}, 403)
        made = panes.mint()
        if not made:
            return Json({"error": "busy", "message": "Too many sign-in links are open. Wait two minutes and ask "
                                                     "again."}, 429)
        return {"code": made, "expires_in": auth.CODE_SECONDS}

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(watch(idle, stop, token_gone=tokens.replaced)) if stop else None
        try:
            yield
        finally:
            if task:
                task.cancel()
            if on_exit:
                on_exit()

    routes = [Route("/", index, methods=["GET"]), Route(auth.FAVICON_PATH, favicon, methods=["GET"]),
              Route("/static/{path:path}", static, methods=["GET"]),
              Route(auth.INSTANCE_PATH, which, methods=["GET"]), Route(auth.REDEEM_PATH, redeem, methods=["POST"]),
              Route(auth.CODE_PATH, code, methods=["POST"]), *API_ROUTES]
    inner = Starlette(routes=routes, lifespan=lifespan)
    return auth.Guard(Touch(inner, idle), tokens, panes)
