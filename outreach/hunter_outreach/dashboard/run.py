"""Starting, finding and stopping Hunter's dashboard: one per workspace, on 127.0.0.1 only.

The address file <workspace>/outreach/dashboard.json (0600) names the port, the process and a random instance id.
A caller trusts an address only when the dashboard there answers /api/instance with that id, so the owner token is
never sent to another program that took the port.
"""

from __future__ import annotations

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


def instance_at(url: str, timeout: float = 1.0) -> str | None:
    """The instance id the dashboard at `url` answers with, or None when nothing (or something else) answers."""
    try:
        with _client(timeout) as client:
            answer = client.get(url + auth.INSTANCE_PATH)
        got = answer.json() if answer.status_code == 200 else None
        return str(got["instance"]) if isinstance(got, dict) and got.get("instance") else None
    except (httpx.HTTPError, ValueError):
        return None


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


def ensure(*, start=spawn, probe=instance_at, sleep=time.sleep, clock=time.monotonic, ports=PORTS) -> dict:
    """This workspace's running dashboard: the one the address file names when it answers as itself, else a new one."""
    found = read_address()
    if found and probe(found["url"]) == found["instance"]:
        return found
    pid = start(free_port(ports))
    deadline = clock() + WAIT_SECONDS
    while clock() < deadline:
        found = read_address()
        if found and found["pid"] == pid and probe(found["url"]) == found["instance"]:
            return found
        sleep(0.2)
    raise ValueError(f"Hunter's dashboard did not start within {WAIT_SECONDS:.0f} seconds. What it printed is in "
                     f"{log_file()}.")


def mint(address: dict, *, transport=None) -> str:
    """A one-use sign-in code from the dashboard at `address`, asked for with the owner token."""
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


def stop(*, probe=instance_at, kill=os.kill) -> bool:
    """Stop this workspace's dashboard, only when the address file's dashboard answers as itself."""
    found = read_address()
    if not found or probe(found["url"]) != found["instance"]:
        return False
    kill(found["pid"], signal.SIGTERM)
    address_file().unlink(missing_ok=True)
    return True


def serve(port: int) -> None:
    """Run the dashboard in this process, on 127.0.0.1:<port>, until it is stopped or idle for two hours."""
    import uvicorn

    from .app import create_app

    if not 1024 <= int(port) <= 65535:
        raise ValueError("The port is a whole number from 1024 to 65535.")
    auth.load_or_create_token(token_file())  # made before the address is published, so a caller can mint at once
    instance = secrets.token_hex(16)
    write_address(port, instance)
    served = create_app(token_path=token_file(), instance=instance,
                        stop=lambda: os.kill(os.getpid(), signal.SIGTERM))
    try:
        uvicorn.run(served, host=HOST, port=int(port), log_level="warning", access_log=False, proxy_headers=False,
                    server_header=False, lifespan="on")
    finally:
        mine = read_address()
        if mine and mine["instance"] == instance:
            address_file().unlink(missing_ok=True)
