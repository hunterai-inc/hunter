"""The dashboard's guard: loopback names only, same-origin only, a token for everything but the shell, JSON bodies,
security headers, and one-use sign-in codes that become twelve-hour sessions."""

import json
import os
import stat

import httpx
import pytest

from hunter_outreach.dashboard import auth


async def echo(scope, receive, send):
    """Stands in for the app: answers 200 with the principal the guard recorded."""
    if scope["type"] != "http":
        return
    body = json.dumps({"principal": scope.get("state", {}).get("principal")}).encode()
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


def guarded(tmp_path, clock=None):
    panes = auth.PaneSessions(clock=clock) if clock else auth.PaneSessions()
    path = tmp_path / "token"
    return auth.Guard(echo, auth.TokenStore(path), panes), auth.load_or_create_token(path), panes


def client(app, host="127.0.0.1:5577"):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"http://{host}")


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def test_a_name_that_is_not_loopback_is_refused_before_any_token(tmp_path):
    app, owner, _ = guarded(tmp_path)
    for host in ("evil.example", "localhost.evil.example", "127.0.0.1.nip.io", "10.0.0.5:5577"):
        async with client(app, host) as c:
            r = await c.get("/api/home", headers=bearer(owner))
        assert r.status_code == 400 and r.json()["error"] == "bad_host", host
    for host in ("127.0.0.1:5577", "localhost:5577", "[::1]:5577"):
        async with client(app, host) as c:
            assert (await c.get("/api/home", headers=bearer(owner))).status_code == 200, host


async def test_another_site_s_request_is_refused_even_with_the_token(tmp_path):
    app, owner, _ = guarded(tmp_path)
    async with client(app) as c:
        assert (await c.get("/api/home", headers={**bearer(owner), "Origin": "https://evil.example"})).status_code == 403
        assert (await c.get("/api/home", headers={**bearer(owner), "Sec-Fetch-Site": "cross-site"})).status_code == 403
        same = {**bearer(owner), "Origin": "http://127.0.0.1:5577", "Sec-Fetch-Site": "same-origin"}
        assert (await c.get("/api/home", headers=same)).status_code == 200


async def test_without_a_token_only_the_shell_the_files_and_the_instance_answer(tmp_path):
    app, _, _ = guarded(tmp_path)
    async with client(app) as c:
        r = await c.get("/api/home")
        assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")
        assert (await c.get("/api/home", headers=bearer("x" * 43))).status_code == 401
        assert (await c.post("/api/run", json={})).status_code == 401
        for path in ("/", "/static/app.css", "/api/instance"):
            assert (await c.get(path)).json()["principal"] == "nobody", path


async def test_the_owner_token_and_a_pane_session_are_told_apart(tmp_path):
    app, owner, panes = guarded(tmp_path)
    session = panes.redeem(panes.mint())
    async with client(app) as c:
        assert (await c.get("/api/x", headers=bearer(owner))).json()["principal"] == "owner"
        assert (await c.get("/api/x", headers=bearer(session))).json()["principal"] == "pane"


async def test_a_change_must_carry_json(tmp_path):
    app, owner, _ = guarded(tmp_path)
    form = {"Content-Type": "application/x-www-form-urlencoded"}
    async with client(app) as c:
        assert (await c.post("/api/run", content=b"preview_id=1", headers={**bearer(owner), **form})).status_code == 415
        assert (await c.post("/api/run", json={"preview_id": "1"}, headers=bearer(owner))).status_code == 200
        assert (await c.post(auth.REDEEM_PATH, content=b"code=x", headers={"Content-Type": "text/plain"})).status_code == 415
        assert (await c.post(auth.REDEEM_PATH, json={"code": "x"})).json()["principal"] == "nobody"


async def test_every_answer_carries_the_security_headers_and_never_a_cors_one(tmp_path):
    app, _, _ = guarded(tmp_path)
    async with client(app) as c:
        for r in (await c.get("/"), await c.get("/api/home"), await c.get("/x", headers={"Host": "evil.example"})):
            assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
            assert r.headers["x-content-type-options"] == "nosniff"
            policy = r.headers["content-security-policy"]
            assert "frame-ancestors 'none'" in policy and "script-src 'self';" in policy and "unsafe-inline" not in policy
            assert "access-control-allow-origin" not in r.headers


def test_a_code_works_once_and_for_two_minutes():
    now = [0.0]
    panes = auth.PaneSessions(clock=lambda: now[0])
    code = panes.mint()
    assert auth.TOKEN_RE.fullmatch(code)
    assert panes.redeem(code) and panes.redeem(code) is None
    late = panes.mint()
    now[0] += auth.CODE_SECONDS + 1
    assert panes.redeem(late) is None


def test_a_session_lasts_twelve_hours():
    now = [0.0]
    panes = auth.PaneSessions(clock=lambda: now[0])
    session = panes.redeem(panes.mint())
    assert panes.check([f"Bearer {session}"]) and not panes.check([f"Bearer {session}", f"Bearer {session}"])
    now[0] += auth.SESSION_SECONDS + 1
    assert not panes.check([f"Bearer {session}"])


def test_open_codes_and_failed_redeems_are_capped():
    panes = auth.PaneSessions(clock=lambda: 0.0)
    codes = [panes.mint() for _ in range(auth.MAX_OPEN_CODES)]
    assert all(codes) and panes.mint() is None
    for _ in range(auth.MAX_FAILED_REDEEMS):
        assert panes.redeem("y" * 43) is None
    assert panes.refusing()  # the noise is now answered "too many tries"
    assert panes.redeem(codes[0])  # but a good code still signs in: failures never lock the owner out


def test_at_most_five_sessions_the_oldest_signed_out_first():
    panes = auth.PaneSessions(clock=lambda: 0.0)
    sessions = [panes.redeem(panes.mint()) for _ in range(auth.MAX_SESSIONS + 1)]
    assert not panes.check([f"Bearer {sessions[0]}"])
    assert all(panes.check([f"Bearer {s}"]) for s in sessions[1:])


def test_the_token_file_is_made_for_the_owner_alone_and_a_shared_one_is_refused(tmp_path):
    path = tmp_path / "dir" / "token"
    token = auth.load_or_create_token(path)
    assert auth.TOKEN_RE.fullmatch(token) and stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert auth.load_or_create_token(path) == token
    os.chmod(path, 0o644)
    with pytest.raises(auth.TokenError, match="other users"):
        auth.load_or_create_token(path)


def test_a_symlinked_token_file_is_refused(tmp_path):
    real, link = tmp_path / "real", tmp_path / "link"
    auth.load_or_create_token(real)
    link.symlink_to(real)
    with pytest.raises(auth.TokenError, match="symbolic link"):
        auth.load_or_create_token(link)


@pytest.mark.parametrize("value, host", [
    ("127.0.0.1:5577", "127.0.0.1"), ("LOCALHOST", "localhost"), ("[::1]:80", "::1"),
    ("evil.example:5577", "evil.example"), ("127.0.0.1:99999", None), ("[fe80::1%lo0]", None), ("a b", None), ("", None),
])
def test_host_headers_are_parsed_strictly(value, host):
    assert auth.parse_host(value) == host


def test_only_loopback_names_count_as_loopback():
    assert auth.is_loopback("localhost") and auth.is_loopback("127.0.0.9") and auth.is_loopback("::1")
    assert not auth.is_loopback("localhost.evil.example") and not auth.is_loopback("10.0.0.5")
