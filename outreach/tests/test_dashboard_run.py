"""Starting, finding and stopping the dashboard, and the app shell's own routes."""

import os
import stat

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
    assert run.ensure(start=started.append, probe=lambda url: "live")["instance"] == "live"
    assert started == []


def test_a_stale_address_file_is_replaced_by_a_new_dashboard(con, monkeypatch):
    run.write_address(5577, "old", pid=999999)
    answers = {"http://127.0.0.1:5577": "another program took the port"}
    monkeypatch.setattr(run, "_can_bind", lambda port: port != 5577)

    def start(port):  # the child writes its own address when it starts
        run.write_address(port, "new", pid=31337)
        answers[run.url_for(port)] = "new"
        return 31337

    found = run.ensure(start=start, probe=lambda url: answers.get(url), sleep=lambda s: None)
    assert found == {"port": 5578, "pid": 31337, "instance": "new", "url": "http://127.0.0.1:5578"}


def test_a_dashboard_that_never_answers_is_reported_with_its_log(con, monkeypatch):
    monkeypatch.setattr(run, "_can_bind", lambda port: True)
    ticks = iter(range(100))
    with pytest.raises(ValueError, match="did not start within 10 seconds") as refused:
        run.ensure(start=lambda port: 7, probe=lambda url: None, sleep=lambda s: None, clock=lambda: next(ticks))
    assert str(run.log_file()) in str(refused.value)


def test_the_first_free_port_is_chosen_and_none_free_is_said_plainly():
    assert run.free_port(run.PORTS, can_bind=lambda p: p >= 5579) == 5579
    with pytest.raises(ValueError, match="No port is free between 5577 and 5578"):
        run.free_port(range(5577, 5579), can_bind=lambda p: False)


def test_stop_ends_only_a_dashboard_that_answers_as_ours(con):
    run.write_address(5577, "ours", pid=4242)
    killed = []
    assert run.stop(probe=lambda url: "someone else", kill=lambda pid, sig: killed.append(pid)) is False
    assert killed == [] and run.read_address() is not None
    assert run.stop(probe=lambda url: "ours", kill=lambda pid, sig: killed.append(pid)) is True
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


def test_minting_sends_the_owner_token_as_json_and_returns_the_code(con):
    seen = {}

    def handler(request):
        seen.update(auth=request.headers["authorization"], type=request.headers["content-type"], path=request.url.path)
        return httpx.Response(200, json={"code": "k" * 43, "expires_in": 120})

    code = run.mint({"url": "http://127.0.0.1:5577"}, transport=httpx.MockTransport(handler))
    owner = auth.load_or_create_token(run.token_file())
    assert code == "k" * 43 and seen == {"auth": f"Bearer {owner}", "type": "application/json", "path": "/api/pane/code"}


def test_a_refused_mint_says_why(con):
    refuse = httpx.MockTransport(lambda r: httpx.Response(429, json={"error": "busy", "message": "Too many links."}))
    with pytest.raises(ValueError, match="Too many links."):
        run.mint({"url": "http://127.0.0.1:5577"}, transport=refuse)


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
    served = dashboard_app.create_app(token_path=tmp_path / "token", instance="i-1", idle=idle)
    now[0] = 500.0
    async with client(served) as c:
        assert (await c.get("/api/instance")).json() == {"instance": "i-1"}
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
