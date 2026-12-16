"""Starting, finding and stopping the dashboard, and the app shell's own routes."""

import asyncio
import contextlib
import hashlib
import hmac
import http.server
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import time

import httpx
import pytest

from hunter_outreach.dashboard import app as dashboard_app
from hunter_outreach.dashboard import auth, run


def client(served):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=served), base_url="http://127.0.0.1:5577")


def test_the_address_file_is_the_owner_s_alone_and_reads_back(con):
    written = run.write_address(5577, "abc", pid=4242)
    assert stat.S_IMODE(os.stat(run.address_file()).st_mode) == 0o600
    assert run.read_address() == written == {"port": 5577, "pid": 4242, "instance": "abc", "url": "http://127.0.0.1:5577"}
    assert run.address_file() == run.token_file().with_name("dashboard.json")


def test_a_broken_address_file_reads_as_none(con):
    run.address_file().parent.mkdir(parents=True, exist_ok=True)
    run.address_file().write_text("{not json")
    assert run.read_address() is None
    run.address_file().write_text('{"port": 0, "pid": 1, "instance": "x"}')
    assert run.read_address() is None


def test_a_dashboard_that_answers_as_ours_is_reused(con):
    run.write_address(5577, "live", pid=1)
    started = []
    assert run.ensure(start=started.append, probe=lambda url, instance: instance == "live")["instance"] == "live"
    assert started == []


def test_a_stale_address_file_is_replaced_by_a_new_dashboard(con, monkeypatch):
    run.write_address(5577, "old", pid=999999)
    answers = {"http://127.0.0.1:5577": "another program took the port"}
    monkeypatch.setattr(run, "_can_bind", lambda port: port != 5577)

    def start(port):  # the child writes its own address when it starts
        run.write_address(port, "new", pid=31337)
        answers[run.url_for(port)] = "new"
        return 31337

    found = run.ensure(start=start, probe=lambda url, instance: answers.get(url) == instance, sleep=lambda s: None)
    assert found == {"port": 5578, "pid": 31337, "instance": "new", "url": "http://127.0.0.1:5578"}


def test_a_dashboard_that_never_answers_is_reported_with_its_log(con, monkeypatch):
    monkeypatch.setattr(run, "_can_bind", lambda port: True)
    ticks = iter(range(100))
    with pytest.raises(ValueError, match="did not start within 10 seconds") as refused:
        run.ensure(start=lambda port: 7, probe=lambda url, instance: False, sleep=lambda s: None,
                   clock=lambda: next(ticks))
    assert str(run.log_file()) in str(refused.value)


def test_the_first_free_port_is_chosen_and_none_free_is_said_plainly():
    assert run.free_port(run.PORTS, can_bind=lambda p: p >= 5579) == 5579
    with pytest.raises(ValueError, match="No port is free between 5577 and 5578"):
        run.free_port(range(5577, 5579), can_bind=lambda p: False)


def test_stop_ends_only_a_dashboard_that_proves_it_is_ours(con):
    run.write_address(5577, "ours", pid=4242)
    killed = []
    assert run.stop(probe=lambda url, instance: False, kill=lambda pid, sig: killed.append(pid),
                    alive=lambda pid: True) is False
    assert killed == [] and run.read_address() is not None
    assert run.stop(probe=lambda url, instance: instance == "ours", kill=lambda pid, sig: killed.append(pid)) is True
    assert killed == [4242] and run.read_address() is None


def test_a_link_carries_the_code_after_the_hash_and_only_a_known_page():
    address = {"url": "http://127.0.0.1:5577"}
    code = "c" * 43
    assert run.link(address, code, "home") == f"http://127.0.0.1:5577/#code={code}"
    assert run.link(address, code, "Accounts/12") == f"http://127.0.0.1:5577/#code={code}&page=accounts/12"
    assert run.link(address, code, "sequences/outgoing").endswith("&page=sequences/outgoing")
    for bad in ("https://evil.example", "accounts/x", "../setup", "sequences/drafts"):
        with pytest.raises(ValueError, match="not a dashboard page"):
            run.link(address, code, bad)


def proving(owner_path, instance, then):
    """A stand-in dashboard that proves it holds the owner token, then answers everything else with `then`. The token
    is made first, as serve() makes it before it publishes its address."""
    auth.load_or_create_token(owner_path)

    def handler(request):
        if request.url.path == auth.INSTANCE_PATH:
            owner = auth.load_or_create_token(owner_path)
            return httpx.Response(200, json={"instance": instance,
                                             "proof": auth.instance_proof(owner, request.url.port, instance,
                                                                          request.url.params["nonce"])})
        return then(request)

    return httpx.MockTransport(handler)


def test_minting_sends_the_owner_token_as_json_and_returns_the_code(con):
    seen = {}

    def handler(request):
        seen.update(auth=request.headers["authorization"], type=request.headers["content-type"], path=request.url.path)
        return httpx.Response(200, json={"code": "k" * 43, "expires_in": 120})

    code = run.mint({"url": "http://127.0.0.1:5577", "instance": "i-1"},
                    transport=proving(run.token_file(), "i-1", handler))
    owner = auth.load_or_create_token(run.token_file())
    assert code == "k" * 43 and seen == {"auth": f"Bearer {owner}", "type": "application/json", "path": "/api/pane/code"}


def test_a_refused_mint_says_why(con):
    refuse = proving(run.token_file(), "i-1",
                     lambda r: httpx.Response(429, json={"error": "busy", "message": "Too many links."}))
    with pytest.raises(ValueError, match="Too many links."):
        run.mint({"url": "http://127.0.0.1:5577", "instance": "i-1"}, transport=refuse)


async def test_the_idle_watch_stops_the_app_after_two_hours_without_a_request():
    now = [0.0]
    idle = dashboard_app.Idle(clock=lambda: now[0])
    stopped = []

    async def sleep(seconds):
        now[0] += seconds

    await dashboard_app.watch(idle, lambda: stopped.append(True), sleep=sleep)
    assert stopped == [True] and dashboard_app.IDLE_SECONDS <= now[0] < dashboard_app.IDLE_SECONDS + 61


async def test_a_request_keeps_the_dashboard_awake(con, tmp_path):
    now = [0.0]
    idle = dashboard_app.Idle(clock=lambda: now[0])
    panes = auth.PaneSessions()
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", idle=idle, panes=panes)
    now[0] = 500.0
    async with client(served) as c:
        pane = {"Authorization": f"Bearer {panes.redeem(panes.mint())}"}
        assert (await c.get("/api/people", headers=pane)).status_code == 200
    assert idle.idle_for() == 0.0


async def test_the_owner_mints_a_code_that_becomes_a_pane_session_once(con, tmp_path):
    panes = auth.PaneSessions()
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", panes=panes)
    owner = auth.load_or_create_token(tmp_path / "token")
    async with client(served) as c:
        made = await c.post("/api/pane/code", json={}, headers={"Authorization": f"Bearer {owner}"})
        assert made.status_code == 200 and made.json()["expires_in"] == 120
        first = await c.post("/api/pane/redeem", json={"code": made.json()["code"]})
        again = await c.post("/api/pane/redeem", json={"code": made.json()["code"]})
        assert first.status_code == 200 and again.status_code == 401 and "used already" in again.json()["message"]
        pane = {"Authorization": f"Bearer {first.json()['token']}"}
        refused = await c.post("/api/pane/code", json={}, headers=pane)
        assert refused.status_code == 403  # a pane session cannot mint codes for other panes


async def test_a_file_outside_the_web_folder_is_never_served(con, tmp_path):
    panes = auth.PaneSessions()
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i", panes=panes)
    pane = {"Authorization": f"Bearer {panes.redeem(panes.mint())}"}
    async with client(served) as c:
        assert (await c.get("/static/no-such-file.js")).status_code == 404
        assert (await c.get("/static/%2e%2e/app.py", headers=pane)).status_code == 404


def test_the_dashboard_command_stops_a_running_one(con, monkeypatch, capsys):
    from hunter_outreach import cli

    monkeypatch.setattr(run, "stop", lambda: True)
    cli.main(["dashboard", "--stop"])
    assert capsys.readouterr().out.strip() == "Hunter's dashboard stopped."


# --- Fix round 1: stopping cleanly, proving the dashboard is ours, and what counts as activity ---------------------


def unused_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextlib.contextmanager
def serving(asgi):
    """A real uvicorn server on 127.0.0.1 in a thread (no signal handlers there), stopped on the way out."""
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(asgi, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            assert time.monotonic() < deadline and thread.is_alive(), "the test dashboard did not start"
            time.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}", port
    finally:
        server.should_exit = True
        thread.join(10)


@contextlib.contextmanager
def impostor(instance: str):
    """Another program on a loopback port: it echoes the instance id (and a made-up proof) and records every request."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def _answer(self):
            seen.append({"path": self.path, "method": self.command, "auth": self.headers.get("Authorization")})
            body = json.dumps({"instance": instance, "proof": "0" * 64, "code": "k" * 43}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _answer

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1], seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(10)


async def lifespan(served):
    """Start the app and shut it down, as uvicorn does. The messages it sent back."""
    queue: asyncio.Queue = asyncio.Queue()
    for message in ("lifespan.startup", "lifespan.shutdown"):
        queue.put_nowait({"type": message})
    sent = []

    async def send(message):
        sent.append(message["type"])

    await served({"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, queue.get, send)
    return sent


def test_the_idle_stop_ends_serve_normally_and_removes_the_address_file(con, tmp_path):
    """uvicorn re-raises a SIGTERM it caught, which would kill the process before serve's own cleanup."""
    script = (
        "import sys\n"
        "from hunter_outreach.dashboard import app, run\n"
        "real = app.watch\n"
        "app.watch = lambda idle, stop, **k: real(idle, stop, limit=0.3, every=0.1)\n"
        "run.serve(int(sys.argv[1]))\n"
        "print('serve returned', flush=True)\n"
    )
    env = {**os.environ, "HUNTER_HOME": os.environ["HUNTER_HOME"]}
    env.pop("HUNTER_WORKSPACE", None)
    child = subprocess.Popen([sys.executable, "-c", script, str(unused_port())], env=env, cwd=tmp_path,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = child.communicate(timeout=30)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
    assert child.returncode == 0 and "serve returned" in out, (child.returncode, err[-2000:])
    assert run.token_file().exists() and not run.address_file().exists()


async def test_shutting_down_removes_the_address_file_only_while_it_names_this_dashboard(con, tmp_path):
    run.write_address(5577, "mine", pid=4242)
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="mine",
                                      on_exit=lambda: run.forget_address("mine"))
    assert await lifespan(served) == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert run.read_address() is None

    run.write_address(5578, "a newer one", pid=4343)
    assert await lifespan(served) == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert run.read_address()["instance"] == "a newer one"


async def test_the_instance_answer_proves_the_dashboard_holds_the_owner_token(con, tmp_path):
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1")
    owner = auth.load_or_create_token(tmp_path / "token")
    nonce = "ab" * 16
    async with client(served) as c:
        answer = (await c.get("/api/instance", params={"nonce": nonce})).json()
        message = b"hunter-dashboard-instance-proof\x00" + f"5577\x00i-1\x00{nonce}".encode()
        assert answer == {"instance": "i-1",
                          "proof": hmac.new(owner.encode(), message, hashlib.sha256).hexdigest()}
        for bad in ("short", "zz" * 16, "ab" * 100):
            assert (await c.get("/api/instance", params={"nonce": bad})).status_code == 400, bad


def test_a_real_dashboard_proves_itself_and_only_then_is_stopped(con):
    auth.load_or_create_token(run.token_file())  # serve() makes it before it publishes its address
    served = dashboard_app.create_app(token_path=run.token_file(), instance="ours")
    with serving(served) as (url, port):
        assert run.is_ours(url, "ours") and not run.is_ours(url, "another")
        run.write_address(port, "ours", pid=4242)
        killed = []
        assert run.stop(kill=lambda pid, sig: killed.append(pid)) is True
        assert killed == [4242] and run.read_address() is None


def test_an_impostor_that_echoes_the_instance_gets_no_token_and_is_not_signalled(con):
    with impostor("ours") as (port, seen):
        url = run.url_for(port)
        run.write_address(port, "ours", pid=4242)
        assert not run.is_ours(url, "ours")

        killed = []
        assert run.stop(kill=lambda pid, sig: killed.append(pid), alive=lambda pid: True) is False
        assert killed == []

        with pytest.raises(ValueError, match="not Hunter's dashboard"):
            run.mint(run.read_address())

        started = []

        def start(chosen):  # the new dashboard writes its own address when it starts
            started.append(chosen)
            run.write_address(chosen, "fresh", pid=31337)
            return 31337

        found = run.ensure(start=start, probe=lambda u, i: i == "fresh" or run.is_ours(u, i), sleep=lambda s: None,
                           ports=range(port, port + 30))
        assert found["instance"] == "fresh" and started and started[0] != port  # the impostor's port is taken
    assert seen and all(r["auth"] is None for r in seen), seen
    assert all(r["path"].startswith(auth.INSTANCE_PATH + "?nonce=") for r in seen), seen


def test_a_stale_address_file_is_cleaned_up_without_error(con):
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()  # a process id that no longer runs
    run.write_address(unused_port(), "ours", pid=gone.pid)
    killed = []
    assert run.stop(kill=lambda pid, sig: killed.append(pid)) is False
    assert killed == [] and run.read_address() is None

    def vanished(pid, sig):
        raise ProcessLookupError(pid)

    run.write_address(5577, "ours", pid=gone.pid)  # it proved itself, then exited before the signal
    assert run.stop(probe=lambda url, instance: True, kill=vanished) is False
    assert run.read_address() is None


async def test_only_requests_the_guard_lets_in_keep_the_dashboard_awake(con, tmp_path):
    now = [0.0]
    idle = dashboard_app.Idle(clock=lambda: now[0])
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", idle=idle)
    now[0] = 500.0
    async with client(served) as c:
        assert (await c.get("/api/home", headers={"Host": "evil.example"})).status_code == 400
        assert (await c.get("/api/instance", headers={"Sec-Fetch-Site": "cross-site"})).status_code == 403
        assert (await c.get("/api/home")).status_code == 401
        assert (await c.get("/api/instance")).status_code == 200  # public: answered, but not activity
    assert idle.idle_for() == 500.0


async def test_a_body_over_the_cap_is_refused_before_it_is_read(con, tmp_path):
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1")
    received = []

    async def counted(scope, receive, send):
        async def counting():
            message = await receive()
            received.append(len(message.get("body", b"")))
            return message

        await served(scope, counting if scope["type"] == "http" else receive, send)

    pulled = []

    async def stream():
        for _ in range(40):  # 2.6 MB in 64 KiB pieces, with no Content-Length
            pulled.append(65536)
            yield b" " * 65536

    async with client(counted) as c:
        declared = await c.post(auth.REDEEM_PATH, content=b" " * (dashboard_app.MAX_BODY + 1),
                                headers={"Content-Type": "application/json"})
        assert declared.status_code == 413 and "too large" in declared.json()["message"]
        assert sum(received) == 0  # refused on its Content-Length, before reading any of it
        streamed = await c.post(auth.REDEEM_PATH, content=stream(), headers={"Content-Type": "application/json"})
        assert streamed.status_code == 413
        assert sum(pulled) <= dashboard_app.MAX_BODY + 2 * 65536


async def test_once_too_many_redeems_failed_the_answer_says_wait_a_minute(con, tmp_path):
    panes = auth.PaneSessions(clock=lambda: 0.0)
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", panes=panes)
    async with client(served) as c:
        first = await c.post(auth.REDEEM_PATH, json={"code": "y" * 43})
        assert first.status_code == 401 and "used already" in first.json()["message"]
        for _ in range(auth.MAX_FAILED_REDEEMS - 1):
            await c.post(auth.REDEEM_PATH, json={"code": "y" * 43})
        capped = await c.post(auth.REDEEM_PATH, json={"code": "y" * 43})
    assert capped.status_code == 429
    assert capped.json()["message"] == "Too many tries. Wait a minute and ask Claude for a new link."


# --- Final wave: the proof is bound to the port and the instance --------------------------------------------------


@contextlib.contextmanager
def relay(target_port: int, rewrite_to: str):
    """Another program on a loopback port that forwards every request to a real dashboard on `target_port` and
    rewrites the instance id in the answer to `rewrite_to`."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            answer = httpx.get(f"http://127.0.0.1:{target_port}{self.path}", trust_env=False)
            got = answer.json()
            if isinstance(got, dict) and "instance" in got:
                got["instance"] = rewrite_to
            body = json.dumps(got).encode()
            self.send_response(answer.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1], seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(10)


def test_a_relay_to_another_live_dashboard_does_not_pass_as_ours(con):
    auth.load_or_create_token(run.token_file())
    served = dashboard_app.create_app(token_path=run.token_file(), instance="theirs")
    with serving(served) as (url, port):
        assert run.is_ours(url, "theirs")  # the real dashboard proves itself where it stands
        with relay(port, "ours") as (relay_port, seen):
            run.write_address(relay_port, "ours", pid=4242)
            assert not run.is_ours(run.url_for(relay_port), "ours")
            assert seen and all(p.startswith(auth.INSTANCE_PATH + "?nonce=") for p in seen)
            killed = []
            assert run.stop(kill=lambda pid, sig: killed.append(pid), alive=lambda pid: True) is False
            assert killed == []
            with pytest.raises(ValueError, match="not Hunter's dashboard"):
                run.mint(run.read_address())


def test_the_proof_names_the_port_and_the_instance():
    nonce = "cd" * 16
    base = auth.instance_proof("t" * 43, 5577, "i-1", nonce)
    assert base != auth.instance_proof("t" * 43, 5578, "i-1", nonce)
    assert base != auth.instance_proof("t" * 43, 5577, "i-2", nonce)
    assert base != auth.instance_proof("t" * 43, 5577, "i-1", "ef" * 16)


# --- Fable audit fixes: one dashboard per workspace (I2) -----------------------------------------------------------


@contextlib.contextmanager
def holding_the_lock(pid: int = 4242):
    """Hold this workspace's dashboard lock as a running dashboard does, with `pid` written in it."""
    import fcntl

    run.lock_file().parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(run.lock_file(), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.pwrite(fd, str(pid).encode(), 0)
        yield
    finally:
        os.close(fd)


def serve_child(port: int) -> subprocess.Popen:
    env = {**os.environ, "HUNTER_HOME": os.environ["HUNTER_HOME"]}
    env.pop("HUNTER_WORKSPACE", None)
    return subprocess.Popen([sys.executable, "-m", "hunter_outreach", "dashboard", "--port", str(port)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finished(child: subprocess.Popen, timeout: float = 20) -> tuple[str, str]:
    try:
        return child.communicate(timeout=timeout)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


def test_a_second_dashboard_for_the_workspace_exits_at_once_and_leaves_the_first_listed(con):
    run.write_address(5577, "the first", pid=4242)
    with holding_the_lock():
        started = time.monotonic()
        out, err = finished(serve_child(unused_port()))
        assert time.monotonic() - started < 10
    assert "already running for this workspace" in out + err
    assert run.read_address()["instance"] == "the first"  # never overwritten, never removed


def test_a_dashboard_whose_port_is_taken_never_publishes_an_address(con):
    run.write_address(5577, "another workspace's", pid=4242)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as squatter:
        squatter.bind(("127.0.0.1", 0))
        squatter.listen()
        child = serve_child(squatter.getsockname()[1])
        out, err = finished(child)
    assert child.returncode != 0 and "in use" in out + err
    assert run.read_address()["instance"] == "another workspace's"


def test_two_opens_at_once_start_one_dashboard(con, monkeypatch):
    monkeypatch.setattr(run, "_can_bind", lambda port: True)
    started, results, errors = [], [], []

    def start(port):
        started.append(port)
        time.sleep(0.3)  # the child takes a moment to bind and publish
        run.write_address(port, "only", pid=31337)
        return 31337

    def open_one():
        try:
            results.append(run.ensure(start=start, probe=lambda url, instance: instance == "only"))
        except Exception as error:  # noqa: BLE001  (reported below)
            errors.append(error)

    threads = [threading.Thread(target=open_one) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert errors == [] and len(started) == 1 and [r["instance"] for r in results] == ["only", "only"]


def test_ensure_waits_for_the_dashboard_holding_the_lock_and_never_starts_a_second(con):
    started, naps = [], []

    def sleep(seconds):  # the running dashboard publishes its address a moment later
        naps.append(seconds)
        if len(naps) == 3:
            run.write_address(5590, "running", pid=4242)

    with holding_the_lock():
        found = run.ensure(start=started.append, probe=lambda url, instance: instance == "running", sleep=sleep)
    assert found["instance"] == "running" and started == []


def test_stop_finds_the_dashboard_holding_the_lock_when_its_address_file_is_gone(con):
    killed = []
    with holding_the_lock(pid=4343):
        assert run.read_address() is None
        assert run.holder() == 4343
        assert run.stop(kill=lambda pid, sig: killed.append(pid)) is True
    assert killed == [4343]
    assert run.holder() is None


def test_checking_whether_a_dashboard_is_ours_never_makes_a_token(con):
    assert not run.token_file().exists()
    assert run.is_ours("http://127.0.0.1:5577", "anything") is False
    assert not run.token_file().exists()


async def test_removing_the_token_file_signs_everyone_out_and_stops_the_running_dashboard(con, tmp_path):
    panes, stopped = auth.PaneSessions(), []
    path = tmp_path / "token"
    served = dashboard_app.create_app(token_path=path, instance="i-1", panes=panes, stop=lambda: stopped.append(1))
    pane = {"Authorization": f"Bearer {panes.redeem(panes.mint())}"}
    async with client(served) as c:
        assert (await c.get("/api/instance", params={"nonce": "ab" * 16})).status_code == 200  # token loaded
        assert (await c.get("/static/app.css", headers=pane)).status_code == 200
        path.unlink()
        refused = await c.get("/api/people", headers=pane)
        assert refused.status_code == 503 and stopped
        auth.load_or_create_token(path)  # a new token: the old dashboard still refuses, and still stops
        assert (await c.get("/api/people", headers=pane)).status_code == 503


async def test_the_idle_watch_also_stops_the_dashboard_once_its_token_is_replaced():
    replaced, stopped = [False], []

    async def sleep(seconds):
        replaced[0] = True

    idle = dashboard_app.Idle(clock=lambda: 0.0)
    await dashboard_app.watch(idle, lambda: stopped.append(True), sleep=sleep, token_gone=lambda: replaced[0])
    assert stopped == [True]


# --- Fable audit fixes: denial of service (M1, M2) -----------------------------------------------------------------


async def test_failed_redeems_never_refuse_a_real_sign_in_link(con, tmp_path):
    panes = auth.PaneSessions(clock=lambda: 0.0)
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", panes=panes)
    good = panes.mint()
    async with client(served) as c:
        for _ in range(auth.MAX_FAILED_REDEEMS + 5):
            await c.post(auth.REDEEM_PATH, json={"code": "y" * 43})
        noise = await c.post(auth.REDEEM_PATH, json={"code": "z" * 43})
        real = await c.post(auth.REDEEM_PATH, json={"code": good})
    assert noise.status_code == 429
    assert real.status_code == 200 and real.json()["token"]


async def test_only_signed_in_requests_keep_the_dashboard_awake(con, tmp_path):
    now = [0.0]
    idle = dashboard_app.Idle(clock=lambda: now[0])
    panes = auth.PaneSessions()
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", idle=idle, panes=panes)
    now[0] = 500.0
    async with client(served) as c:
        assert (await c.get("/api/instance")).status_code == 200
        assert (await c.post(auth.REDEEM_PATH, json={"code": "y" * 43})).status_code == 401
        assert (await c.get("/", headers={"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document",
                                          "Sec-Fetch-Site": "cross-site"})).status_code == 200
        assert idle.idle_for() == 500.0
        pane = {"Authorization": f"Bearer {panes.redeem(panes.mint())}"}
        assert (await c.get("/api/people", headers=pane)).status_code == 200
    assert idle.idle_for() == 0.0


async def test_odd_requests_get_a_plain_answer_never_a_traceback(con, tmp_path):
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1")
    async with client(served) as c:
        assert (await c.get("/static/a%00.js")).status_code == 404
        assert (await c.get("/static/" + "a" * 5000 + ".js")).status_code == 404
        deep = await c.post(auth.REDEEM_PATH, content=b"[" * 100_000 + b"]" * 100_000,
                            headers={"Content-Type": "application/json"})
        assert deep.status_code == 400 and "JSON" in deep.json()["message"]


async def test_an_unexpected_failure_is_a_plain_sentence(con, dash, monkeypatch):
    from hunter_outreach.dashboard import api

    def broken(con_):
        raise RuntimeError("something odd")

    monkeypatch.setattr(api, "people_list", broken)
    r = await dash.get("/api/people")
    assert r.status_code == 500 and r.json()["error"] == "failed" and "Hunter could not finish that" in r.json()["message"]


def test_the_log_is_cut_back_when_it_grows_too_large(con):
    log = run.log_file()
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_bytes(b"x" * (run.LOG_LIMIT + 10))
    run.open_log().close()
    assert log.stat().st_size == 0 and stat.S_IMODE(log.stat().st_mode) == 0o600
    log.write_bytes(b"small")
    run.open_log().close()
    assert log.read_bytes() == b"small"


def test_a_link_can_open_the_held_view():
    assert run.link({"url": "http://127.0.0.1:5577"}, "c" * 43, "sequences/held").endswith("&page=sequences/held")


NO_FCNTL = r"""
import asyncio, builtins, json, sys

real = builtins.__import__


def blocked(name, globals=None, locals=None, fromlist=(), level=0):
    # As on Windows: no fcntl for Hunter's own modules. (Python's subprocess imports it on macOS, so only Hunter's
    # imports are blocked, not the module itself.)
    if name == "fcntl" and str((globals or {}).get("__name__", "")).startswith("hunter"):
        raise ModuleNotFoundError("No module named 'fcntl'", name="fcntl")
    return real(name, globals, locals, fromlist, level)


builtins.__import__ = blocked
from mcp.server.mcpserver.exceptions import ToolError

from hunter_outreach import cli, mcp_server  # cli is how the plugin starts the server

out = {"tools": sorted(t.name for t in asyncio.run(mcp_server.server.list_tools()))}
out["status"] = sorted(asyncio.run(mcp_server.outreach_status()))
try:
    asyncio.run(mcp_server.outreach_dashboard())
except ToolError as error:
    out["dashboard"] = str(error)
try:
    cli.main(["dashboard"])
except SystemExit as stop:
    out["command"] = str(stop.code)
print(json.dumps(out))
"""


def test_without_fcntl_every_tool_loads_and_the_dashboard_says_it_is_not_available_here(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "HUNTER_WORKSPACE"}
    env.update(HUNTER_HOME=str(tmp_path / "home"), SELLBIRD_HOME=str(tmp_path / "sellbird"))
    done = subprocess.run([sys.executable, "-c", NO_FCNTL], capture_output=True, text=True, env=env, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    got = json.loads(done.stdout.strip().splitlines()[-1])
    assert len(got["tools"]) == 21 and "outreach_dashboard" in got["tools"] and "next" in got["status"]
    assert got["dashboard"] == got["command"] == run.NOT_AVAILABLE
    assert run.NOT_AVAILABLE == ("Hunter's dashboard is not available on this computer yet: it has been checked on "
                                 "macOS only. Every other part of Hunter works here.")
