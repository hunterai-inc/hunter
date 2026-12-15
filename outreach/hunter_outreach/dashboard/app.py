"""Hunter's dashboard app: Starlette, served by uvicorn on 127.0.0.1 (run.serve).

Every request passes auth.Guard first. The page routes read through dashboard.api, which calls the same functions the
outreach tools call. The app exits by itself after two hours with no request.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import sqlite3
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from . import auth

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


async def watch(idle: Idle, stop, *, limit: float = IDLE_SECONDS, every: float = 60.0, sleep=asyncio.sleep) -> None:
    """Call stop() once nothing has asked for anything for `limit` seconds."""
    while True:
        await sleep(every)
        if idle.idle_for() >= limit:
            stop()
            return


class Touch:
    """ASGI wrapper: every HTTP request counts as activity."""

    def __init__(self, app, idle: Idle):
        self.app, self.idle = app, idle

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            self.idle.touch()
        await self.app(scope, receive, send)


def answer(fn):
    """A route's errors as sentences: a ValueError (raised on purpose, for the owner) is 400, an ordinary failure 500.
    A dict becomes JSON."""

    @functools.wraps(fn)
    async def endpoint(request: Request) -> Response:
        try:
            out = await fn(request)
        except ValueError as error:
            return Json({"error": "refused", "message": str(error)}, 400)
        except ORDINARY as error:
            return Json({"error": "failed", "message": f"Hunter could not finish that ({type(error).__name__}: {error})."},
                        500)
        return out if isinstance(out, Response) else Json(out)

    return endpoint


async def body(request: Request) -> dict:
    """The request's JSON object, or {} when it has no body."""
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise ValueError("That request is too large.")
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        raise ValueError("The request body is not JSON.") from None
    if not isinstance(data, dict):
        raise ValueError("The request body must be a JSON object.")
    return data


def principal(request: Request) -> str:
    return request.scope.get("state", {}).get("principal", "nobody")


API_ROUTES: list[Route] = []  # the page and action routes: filled in below as the dashboard grows


def create_app(*, token_path: Path, instance: str, panes: auth.PaneSessions | None = None, idle: Idle | None = None,
               stop=None):
    """The whole dashboard as one ASGI app: Touch(Guard(Starlette)). `stop` is called after two idle hours."""
    panes = panes or auth.PaneSessions()
    idle = idle or Idle()

    async def index(request: Request) -> Response:
        return FileResponse(WEB / "index.html", media_type=TYPES[".html"])

    async def static(request: Request) -> Response:
        file = (WEB / request.path_params["path"]).resolve()
        if WEB not in file.parents or file.suffix not in TYPES or not file.is_file():
            return Json({"error": "not_found", "message": "No such file."}, 404)
        return FileResponse(file, media_type=TYPES[file.suffix])

    async def which(request: Request) -> Response:
        return Json({"instance": instance})

    @answer
    async def redeem(request: Request):
        token = panes.redeem((await body(request)).get("code"))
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
        task = asyncio.create_task(watch(idle, stop)) if stop else None
        try:
            yield
        finally:
            if task:
                task.cancel()

    routes = [Route("/", index, methods=["GET"]), Route("/static/{path:path}", static, methods=["GET"]),
              Route(auth.INSTANCE_PATH, which, methods=["GET"]), Route(auth.REDEEM_PATH, redeem, methods=["POST"]),
              Route(auth.CODE_PATH, code, methods=["POST"]), *API_ROUTES]
    inner = Starlette(routes=routes, lifespan=lifespan)
    return Touch(auth.Guard(inner, auth.TokenStore(token_path), panes), idle)
