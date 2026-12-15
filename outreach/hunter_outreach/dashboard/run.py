"""Starting, finding and stopping Hunter's dashboard: one per workspace, on 127.0.0.1 only.

The address file <workspace>/outreach/dashboard.json (0600) names the port, the process and a random instance id.
The instance id is no secret: any local program can read it from a running dashboard and answer with it later from
the same port. So a caller trusts an address only when the dashboard there answers a fresh random nonce with the id
the file names and an HMAC-SHA256 under the owner token of that port, that id and the nonce (is_ours). A program
that relays the nonce to a live dashboard on another port gets a proof for the wrong port and fails. Only then is the
owner token sent there, or the process signalled.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from hunter import store

from .. import sb
from . import auth

HOST = "127.0.0.1"
PORTS = range(5577, 5600)
WAIT_SECONDS = 10.0
PAGE = re.compile(r"^(home|outbound|sequences(/(outgoing|replies|reports))?|accounts(/[0-9]{1,12})?|people|"
                  r"opportunities|setup)$")
OPEN_ADVICE = ("Open this link in your browser pane: it opens Hunter's dashboard there, already signed in. It works "
               "once, within two minutes, on this computer only. Never paste it anywhere else. Confirm, Approve and "
               "Resume in the dashboard are the owner's clicks, never yours.")


def address_file() -> Path:
    return sb.folder() / "dashboard.json"


def token_file() -> Path:
    return sb.folder() / "dashboard-token"


def log_file() -> Path:
    return sb.folder() / "dashboard.log"


def url_for(port: int) -> str:
    return f"http://{HOST}:{int(port)}"


def page(name: str) -> str:
    """A page name the dashboard knows, lower-cased, or ValueError."""
    clean = str(name or "").strip().strip("/").lower() or "home"
    if not PAGE.match(clean):
        raise ValueError(f"'{name}' is not a dashboard page. Use home, outbound, sequences, sequences/outgoing, "
                         "sequences/replies, sequences/reports, accounts, accounts/<id>, people, opportunities or "
                         "setup.")
    return clean


def write_address(port: int, instance: str, pid: int | None = None) -> dict:
    """Publish this dashboard's address, readable by the owner only."""
    found = {"url": url_for(port), "port": int(port), "pid": int(pid or os.getpid()), "instance": str(instance)}
    file = address_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(f".{file.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        os.write(fd, json.dumps(found).encode())
    finally:
        os.close(fd)
    os.replace(tmp, file)
    return found


def read_address() -> dict | None:
    try:
        data = json.loads(address_file().read_text())
        port, pid, instance = int(data["port"]), int(data["pid"]), str(data["instance"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not 0 < port < 65536 or not instance:
        return None
    return {"port": port, "pid": pid, "instance": instance, "url": url_for(port)}


def _client(timeout: float, transport=None) -> httpx.Client:
    # trust_env=False: a proxy set in the environment must never see the owner token or the loopback address
    return httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False, transport=transport)


def is_ours(url: str, instance: str, *, timeout: float = 1.0, transport=None) -> bool:
    """True only when the dashboard at `url` answers with `instance` and proves it holds this workspace's owner token.
    Nothing answering, another program, a wrong id or a wrong proof all mean no. The token itself is never sent."""
    try:
        token = auth.load_or_create_token(token_file())
    except auth.TokenError:
        return False
    nonce = secrets.token_hex(16)
    try:
        port = httpx.URL(url).port
        if not port:
            return False
        with _client(timeout, transport) as client:
            answer = client.get(url + auth.INSTANCE_PATH, params={"nonce": nonce})
        got = answer.json() if answer.status_code == 200 else None
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return False
    if not isinstance(got, dict) or str(got.get("instance") or "") != str(instance):
        return False
    proof = got.get("proof")
    expected = auth.instance_proof(token, port, str(instance), nonce)
    return isinstance(proof, str) and hmac.compare_digest(proof.encode("utf-8", "replace"), expected.encode("ascii"))


def forget_address(instance: str) -> None:
    """Remove the address file, only while it still names this dashboard: a newer one may have replaced it."""
    mine = read_address()
    if mine and mine["instance"] == instance:
        address_file().unlink(missing_ok=True)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # it runs, as another user
    return True


def _can_bind(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
        return True


def free_port(ports=PORTS, can_bind=None) -> int:
    can_bind = can_bind or _can_bind
    for port in ports:
        if can_bind(port):
            return port
    raise ValueError(f"No port is free between {ports[0]} and {ports[-1]}, so the dashboard cannot start. Close a "
                     "program using them and ask again.")


def spawn(port: int) -> int:
    """Start `hunter-outreach dashboard --port N` detached, on this workspace, its output in the log. Its process id."""
    log = log_file()
    log.parent.mkdir(parents=True, exist_ok=True)
    log.touch(mode=0o600, exist_ok=True)
    log.chmod(0o600)
    env = {**os.environ, "HUNTER_HOME": str(store.home()), "HUNTER_WORKSPACE": store.active_workspace()}
    with log.open("ab") as out:
        child = subprocess.Popen([sys.executable, "-m", "hunter_outreach", "dashboard", "--port", str(port)],
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=env, start_new_session=True,
                                 close_fds=True)
    return child.pid


def ensure(*, start=spawn, probe=is_ours, sleep=time.sleep, clock=time.monotonic, ports=PORTS) -> dict:
    """This workspace's running dashboard: the one the address file names when it proves it is ours, else a new one,
    on the first free port (a port another program holds is skipped)."""
    found = read_address()
    if found and probe(found["url"], found["instance"]):
        return found
    pid = start(free_port(ports))
    deadline = clock() + WAIT_SECONDS
    while clock() < deadline:
        found = read_address()
        if found and found["pid"] == pid and probe(found["url"], found["instance"]):
            return found
        sleep(0.2)
    raise ValueError(f"Hunter's dashboard did not start within {WAIT_SECONDS:.0f} seconds. What it printed is in "
                     f"{log_file()}.")


def mint(address: dict, *, transport=None) -> str:
    """A one-use sign-in code from the dashboard at `address`, asked for with the owner token, which is sent only
    after the dashboard there proved it holds the token already."""
    if not is_ours(address["url"], address["instance"], transport=transport):
        raise ValueError(f"The program at {address['url']} is not Hunter's dashboard, so Hunter did not ask it for a "
                         "sign-in link. Ask again: Hunter will start its own dashboard on another port.")
    token = auth.load_or_create_token(token_file())
    try:
        with _client(5.0, transport) as client:
            answer = client.post(address["url"] + auth.CODE_PATH, json={},
                                 headers={"Authorization": f"Bearer {token}"})
        got = answer.json()
    except (httpx.HTTPError, ValueError) as error:
        raise ValueError(f"Hunter's dashboard did not answer ({type(error).__name__}). Ask again in a moment.") from error
    if answer.status_code != 200 or not isinstance(got, dict) or not got.get("code"):
        message = got.get("message") if isinstance(got, dict) else None
        raise ValueError(message or "Hunter's dashboard did not make a sign-in link.")
    return str(got["code"])


def link(address: dict, code: str, name: str = "home") -> str:
    """http://127.0.0.1:<port>/#code=<code>&page=<page>. Both ride after '#', which a browser never sends."""
    where = page(name)
    out = f"{address['url']}/#code={quote(code, safe='')}"
    return out + (f"&page={quote(where, safe='/')}" if where != "home" else "")


def stop(*, probe=is_ours, kill=os.kill, alive=_alive) -> bool:
    """Stop this workspace's dashboard. Only a process whose dashboard proved it is ours is signalled. An address file
    whose process is gone is removed."""
    found = read_address()
    if not found:
        return False
    if not probe(found["url"], found["instance"]):
        if not alive(found["pid"]):
            forget_address(found["instance"])
        return False
    try:
        kill(found["pid"], signal.SIGTERM)
    except ProcessLookupError:  # it exited between its answer and the signal
        forget_address(found["instance"])
        return False
    forget_address(found["instance"])
    return True


def serve(port: int) -> None:
    """Run the dashboard in this process, on 127.0.0.1:<port>, until it is stopped or idle for two hours."""
    import uvicorn

    from .app import create_app

    if not 1024 <= int(port) <= 65535:
        raise ValueError("The port is a whole number from 1024 to 65535.")
    auth.load_or_create_token(token_file())  # made before the address is published, so a caller can mint at once
    instance = secrets.token_hex(16)
    server: list = []  # the uvicorn server, once made

    def stop_serving() -> None:
        # Not a SIGTERM to ourselves: uvicorn re-raises a signal it caught once it has shut down, which would end the
        # process before anything after server.run() ran.
        server[0].should_exit = True

    served = create_app(token_path=token_file(), instance=instance, stop=stop_serving,
                        on_exit=lambda: forget_address(instance))
    config = uvicorn.Config(served, host=HOST, port=int(port), log_level="warning", access_log=False,
                            proxy_headers=False, server_header=False, lifespan="on")
    server.append(uvicorn.Server(config))
    write_address(port, instance)
    try:
        server[0].run()
    finally:
        forget_address(instance)  # the app's shutdown removed it already, unless it never started
