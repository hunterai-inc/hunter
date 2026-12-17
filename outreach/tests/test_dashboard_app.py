"""The dashboard view inside Claude, on the server: the resource, the four app-only tools, and outreach_dashboard in a
chat app that shows MCP Apps and in one that does not."""

import json
import re
import shutil
import subprocess

import pytest
from conftest import drafted
from mcp import Client
from mcp.client import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID
from mcp.server.mcpserver.exceptions import ToolError

from hunter_outreach import batch, mcp_server, sb
from hunter_outreach.dashboard import api, bundle
from hunter_outreach.dashboard import run as dashboard_run

APPS = [advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})]
VIEW_ONLY_WORDS = "did not say it can show that view"


def client(apps: bool) -> Client:
    return Client(mcp_server.server, extensions=APPS if apps else None)


def actor_of(con, action):
    return con.execute("SELECT actor FROM event WHERE type='action' AND json_extract(payload, '$.action')=? "
                       "ORDER BY id DESC LIMIT 1", (action,)).fetchone()[0]


async def test_the_view_is_one_mcp_app_resource_at_a_versioned_address():
    assert re.fullmatch(r"ui://hunter/dashboard\?v=[0-9a-f]{10}", bundle.DASHBOARD_URI)
    assert bundle.DASHBOARD_URI.endswith(bundle.version())
    async with client(True) as c:
        listed = {str(r.uri): r for r in (await c.list_resources()).resources}
        read = await c.read_resource(bundle.DASHBOARD_URI)
    assert listed[bundle.DASHBOARD_URI].mime_type == APP_MIME_TYPE
    (content,) = read.contents
    assert content.mime_type == APP_MIME_TYPE and content.text == bundle.app_html()
    assert content.meta == {"ui": {"prefersBorder": False}}


async def test_a_chat_app_that_shows_views_lists_the_four_app_only_tools_for_the_view_only():
    async with client(True) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == set(mcp_server.TOOLS) | set(mcp_server.APP_TOOLS)
    assert mcp_server.APP_TOOLS == ("hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause")
    for name in mcp_server.APP_TOOLS:
        assert tools[name].meta["ui"] == {"resourceUri": bundle.DASHBOARD_URI, "visibility": ["app"]}, name
        assert "ctx" not in json.dumps(tools[name].input_schema), name
    assert tools["outreach_dashboard"].meta["ui"] == {"resourceUri": bundle.DASHBOARD_URI}
    assert "ctx" not in json.dumps(tools["outreach_dashboard"].input_schema)
    assert "in_browser" in tools["outreach_dashboard"].input_schema["properties"]
    assert tools["hunter_app_run"].annotations.destructive_hint is True
    assert tools["hunter_app_page"].annotations.read_only_hint is True


async def test_a_chat_app_without_views_is_not_told_of_them_and_is_refused_them(con):
    async with client(False) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        refused = {}
        for name, args in (("hunter_app_page", {"name": "home"}), ("hunter_app_preview", {"action": "resume_outreach"}),
                           ("hunter_app_run", {"preview_id": "1-abc", "action": "resume_outreach"}), ("hunter_app_pause", {})):
            out = await c.call_tool(name, args)
            refused[name] = out.is_error and VIEW_ONLY_WORDS in out.content[0].text
    assert names == set(mcp_server.TOOLS)
    assert all(refused.values()), refused
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_paused'").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM proposal").fetchone()[0] == 0
    with pytest.raises(ToolError, match=VIEW_ONLY_WORDS):  # called with no request at all
        await mcp_server.hunter_app_pause()


async def test_each_app_tool_answers_what_its_route_answers(con, dash):
    account, _ = await drafted(con)
    pages = (("home", {}, "/api/home"), ("outbound", {}, "/api/outbound"), ("outgoing", {}, "/api/sequences/outgoing"),
             ("held", {}, "/api/sequences/held"), ("replies", {}, "/api/sequences/replies"),
             ("reports", {}, "/api/sequences/reports"), ("accounts", {"fit": "fits"}, "/api/accounts?fit=fits"),
             ("account", {"id": account}, f"/api/accounts/{account}"), ("people", {}, "/api/people"),
             ("opportunities", {}, "/api/opportunities"), ("setup", {}, "/api/setup"))
    async with client(True) as c:
        for name, params, path in pages:
            out = await c.call_tool("hunter_app_page", {"name": name, "params": params})
            assert not out.is_error, (name, out.content)
            assert out.content[0].text == "Data for Hunter's dashboard view."
            assert out.structured_content == (await dash.get(path)).json(), name


async def test_a_page_name_or_an_account_id_that_is_not_one_is_refused(con):
    async with client(True) as c:
        bad_page = await c.call_tool("hunter_app_page", {"name": "../setup"})
        bad_id = await c.call_tool("hunter_app_page", {"name": "account", "params": {"id": "1; DROP"}})
        bad_action = await c.call_tool("hunter_app_preview", {"action": "find_companies", "inputs": {}})
    assert bad_page.is_error and "not a dashboard page" in bad_page.content[0].text
    assert bad_id.is_error and "whole number" in bad_id.content[0].text
    assert bad_action.is_error and "The dashboard previews only" in bad_action.content[0].text


async def test_a_view_approval_is_recorded_as_the_dashboard_in_claude_and_the_sender_holds_an_edited_one(con):
    from datetime import datetime

    from conftest import connect, domain_checked

    from hunter_outreach import sendcheck, settings

    connect()
    _, ids = await drafted(con)
    domain_checked(con)
    async with client(True) as c:
        shown = (await c.call_tool("hunter_app_preview", {"action": "approve_emails",
                                                          "inputs": {"item_ids": ids}})).structured_content
        assert len(shown["emails"]) == 3 and shown["data_note"]
        done = (await c.call_tool("hunter_app_run", {"preview_id": shown["preview_id"],
                                                     "action": "approve_emails"})).structured_content
        again = await c.call_tool("hunter_app_run", {"preview_id": shown["preview_id"], "action": "approve_emails"})
    assert done["then"]["approved"] == 3 and again.is_error
    assert {r["approved_by"] for r in sb.rows("SELECT approved_by FROM outbox")} == {"dashboard (in Claude)"}
    assert actor_of(con, "approve_emails") == "dashboard (in Claude)" == batch.APP_ACTOR
    st = await sb.state()
    ctx = await sendcheck.context(con, st, settings.current(con), datetime(2099, 1, 1))
    first = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert await sendcheck.approved(ctx, first) == ("send", "")
    async with st._connect() as db:  # the text changes after the yes: the sender holds it, whoever approved it
        await db.execute("UPDATE outbox SET body=? WHERE id=?", ("Changed after approval", ids[0]))
        await db.commit()
    changed = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert await sendcheck.approved(ctx, changed) == ("hold", "Its text, recipient or time changed after it was approved")


async def test_pausing_from_the_view_acts_at_once_as_the_dashboard_in_claude(con):
    async with client(True) as c:
        out = await c.call_tool("hunter_app_pause", {"reason": "Going on holiday"})
    assert out.structured_content["paused"] is True
    row = con.execute("SELECT actor FROM event WHERE type='outreach_paused'").fetchone()
    assert row[0] == "dashboard (in Claude)"


async def test_in_a_chat_app_that_shows_views_the_dashboard_opens_in_the_chat_with_text_and_its_first_page(
        con, monkeypatch):
    def no_server():
        raise AssertionError("the local dashboard was started")

    monkeypatch.setattr(dashboard_run, "ensure", no_server)
    account, _ = await drafted(con)
    async with client(True) as c:
        out = await c.call_tool("outreach_dashboard", {"page": "sequences/outgoing"})
        one = await c.call_tool("outreach_dashboard", {"page": f"accounts/{account}"})
    s = out.structured_content
    assert s["view"] == "dashboard" and s["page"] == "sequences/outgoing" and s["name"] == "outgoing"
    assert s["params"] == {} and s["data"]["total"] == 3 and s["version"] == bundle.version()
    text = out.content[0].text
    assert "Emails waiting for approval: 3" in text and "open in the chat" in text and "127.0.0.1" not in text
    assert one.structured_content["name"] == "account" and one.structured_content["params"] == {"id": account}
    assert one.structured_content["data"]["account_id"] == account


async def test_without_views_or_with_in_browser_the_dashboard_returns_its_one_use_link(con, monkeypatch):
    monkeypatch.setattr(dashboard_run, "ensure",
                        lambda: {"port": 5577, "pid": 1, "instance": "i", "url": "http://127.0.0.1:5577"})
    monkeypatch.setattr(dashboard_run, "mint", lambda address: "c" * 43)
    async with client(False) as c:
        plain = await c.call_tool("outreach_dashboard", {"page": "people"})
    async with client(True) as c:
        asked = await c.call_tool("outreach_dashboard", {"page": "people", "in_browser": True})
    for out in (plain, asked):
        got = json.loads(out.content[0].text)
        assert got["url"] == "http://127.0.0.1:5577/#code=" + "c" * 43 + "&page=people" and got["page"] == "people"
        assert out.structured_content is None
    direct = await mcp_server.outreach_dashboard("people")  # called with no request: the link, as before
    assert direct["url"].startswith("http://127.0.0.1:5577/#code=")


async def test_in_claude_code_the_dashboard_opens_in_the_browser_pane_even_where_views_are_shown(con, monkeypatch):
    # The desktop app's Code tab shows the view but never passed its calls to Hunter (checked with Claude Code
    # 2.1.347): Hunter's log had outreach_dashboard and no hunter_app_page. Claude Code starts Hunter with CLAUDECODE=1.
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(dashboard_run, "ensure",
                        lambda: {"port": 5577, "pid": 1, "instance": "i", "url": "http://127.0.0.1:5577"})
    monkeypatch.setattr(dashboard_run, "mint", lambda address: "c" * 43)
    async with client(True) as c:
        out = await c.call_tool("outreach_dashboard", {"page": "people"})
    got = json.loads(out.content[0].text)
    assert got["url"] == "http://127.0.0.1:5577/#code=" + "c" * 43 + "&page=people"
    assert out.structured_content is None


def test_view_first_page_names_the_page_and_its_params():
    from hunter_outreach.dashboard import view

    assert view.first_page("home") == ("home", {})
    assert view.first_page("sequences") == ("outgoing", {})
    assert view.first_page("sequences/held") == ("held", {})
    assert view.first_page("accounts") == ("accounts", {})
    assert view.first_page("accounts/12") == ("account", {"id": 12})
    assert view.first_page("setup") == ("setup", {})


def test_a_company_s_pages_are_cut_to_fit_inside_claude_and_anything_else_too_large_is_refused():
    data = {"name": "Lakeview Dental", "pages": [{"url": f"https://lakeview.example/{i}", "text": "x" * 15_000,
                                                 "text_cut_at": 15_000} for i in range(12)]}
    fitted = api.for_view(data)
    assert len(json.dumps(fitted, ensure_ascii=False)) <= api.APP_RESULT_CHARS
    cuts = {p["text_cut_at"] for p in fitted["pages"]}
    assert len(cuts) == 1 and 0 < next(iter(cuts)) < 15_000
    assert all(len(p["text"]) == next(iter(cuts)) for p in fitted["pages"])
    assert api.for_view({"small": 1}) == {"small": 1}
    with pytest.raises(ValueError, match="too large to show inside Claude"):
        api.for_view({"emails": [{"body": "x" * 5_000} for _ in range(40)]}, too_large=api.TOO_LARGE_BATCH)


def test_the_view_document_is_self_contained():
    html = bundle.app_html()
    assert "/static/" not in html and "<link" not in html and "@import" not in html
    assert not re.search(r'\s(?:src|href)="(?!#|data:)', html)  # only in-page and data: references
    assert not re.search(r"url\((?!data:)", html)
    assert "http-equiv=\"Content-Security-Policy\"" in html and "default-src 'none'" in html
    assert 'window.HUNTER_TRANSPORT="app";' in html
    assert "takeSignInCode" not in html  # the pane's sign-in is not part of the view
    index = (bundle.WEB / "index.html").read_text()
    for name in re.findall(r'src="/static/([^"]+\.js)"', index):
        if name not in bundle.PANE_ONLY:
            assert (bundle.WEB / name).read_text(encoding="utf-8").replace("</", "<\\/") in html, name
    first = re.search(r"<script>(.*?)</script>", html, flags=re.S)
    assert first.group(1) == 'window.HUNTER_TRANSPORT="app";'  # set before any script reads it


def test_each_inlined_script_still_parses(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    bodies = re.findall(r"<script>(.*?)</script>", bundle.app_html(), flags=re.S)
    assert len(bodies) >= 2
    for i, body in enumerate(bodies):
        path = tmp_path / f"s{i}.js"
        path.write_text(body, encoding="utf-8")
        done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


def test_the_version_changes_when_a_web_file_changes(tmp_path, monkeypatch):
    web = tmp_path / "web"
    shutil.copytree(bundle.WEB, web)
    monkeypatch.setattr(bundle, "WEB", web)
    before = bundle.version()
    (web / "app.css").write_text((web / "app.css").read_text() + "\n/* changed */\n")
    assert bundle.version() != before


async def test_the_browser_pane_gets_the_shell_document(dash):
    r = await dash.get("/", headers={"Authorization": ""})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.text == bundle.shell_html()


async def test_the_view_s_people_and_deals_carry_the_account_each_row_opens(con, tmp_path):
    from hunter import sample

    account, _ = await drafted(con)
    sample.generate(tmp_path / "s", deals=10, accounts=4)
    sample.load(con, tmp_path / "s")
    async with client(True) as c:
        people = (await c.call_tool("hunter_app_page", {"name": "people"})).structured_content
        deals = (await c.call_tool("hunter_app_page", {"name": "opportunities"})).structured_content
    assert [p["account_id"] for p in people["people"]] == [account]
    # the sample's deals are only imported from a CRM: the account page cannot show their companies (Fable N1)
    assert deals["deals"] and all(d["account_id"] is None for d in deals["deals"])
