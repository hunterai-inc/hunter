import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TOOLS = {
    "hunter_status", "hunter_ontology", "hunter_import", "hunter_add_records", "hunter_connect_sellbird",
    "hunter_search", "hunter_get", "hunter_win_loss", "hunter_find_patterns", "hunter_next_conversation",
    "hunter_record_facts", "hunter_report", "hunter_sellbird_brief", "hunter_demo", "hunter_review_fact", "hunter_sql",
    "hunter_leads", "hunter_lead", "hunter_record_checks", "hunter_preview_action", "hunter_run_action",
    "hunter_predict", "hunter_backtest",
}
RECORD = {"Record ID": "9001", "Deal Name": "Connector deal", "Deal Stage": "Closed Won", "Amount": 5000}


def test_the_server_speaks_mcp_over_stdio(tmp_path):
    from hunter import sample

    sample.generate(tmp_path / "s", deals=40, accounts=10)
    env = {k: v for k, v in os.environ.items() if k != "HUNTER_WORKSPACE"}

    async def scenario():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "hunter.mcp_server"], env={**env, "HUNTER_HOME": str(tmp_path / "home")}
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                call = session.call_tool
                out = {"instructions": init.instructions, "names": {tool.name for tool in (await session.list_tools()).tools}}
                out["imported"] = await call("hunter_import", {"path": str(tmp_path / "s")})
                out["status"] = await call("hunter_status", {})
                out["next"] = await call("hunter_next_conversation", {})
                out["counted"] = await call("hunter_sql", {"query": "SELECT COUNT(*) AS n FROM object WHERE type='deal'"})
                out["missing"] = await call("hunter_get", {"object_id": 999999})
                out["refused"] = await call("hunter_sql", {"query": "DELETE FROM object"})
                out["added"] = await call("hunter_add_records", {"kind": "deal", "source": "hubspot", "records": [RECORD]})
                out["replies"] = await call("hunter_find_patterns", {"goal": "replied"})
                out["no_sellbird"] = await call("hunter_connect_sellbird", {"path": str(tmp_path / "nowhere")})
                out["review"] = await call("hunter_review_fact", {"fact_id": 999999, "verdict": "rejected"})
                out["predict"] = await call("hunter_predict", {"kind": "deal", "as_of": ""})
                out["backtest"] = await call("hunter_backtest", {"kind": "deal", "as_of": ""})
                out["bad_kind"] = await call("hunter_predict", {"kind": "lead"})
                out["demo"] = await call("hunter_demo", {"action": "start"})
                out["demo_status"] = await call("hunter_status", {})
                return out

    out = asyncio.run(scenario())
    body = lambda result: json.loads(result.content[0].text)
    assert out["names"] == TOOLS
    assert "never say a deal will close or a person will reply" in out["instructions"]
    assert "never say a company will buy" in out["instructions"]
    assert "holds email only below the level the owner chose" in out["instructions"]
    assert "only orders" not in out["instructions"]
    assert not out["imported"].is_error and body(out["status"])["objects"]["deal"] == 40
    assert "text" in body(out["next"]) and body(out["next"])["remaining"] > 0
    assert body(out["counted"])["rows"] == [[40]]
    assert out["missing"].is_error and "No object has id 999999" in out["missing"].content[0].text
    assert out["refused"].is_error and "Query refused" in out["refused"].content[0].text
    assert body(out["added"])["total_from_this_source"] == 1
    assert "Nothing is recorded yet" in body(out["replies"])["note"]
    assert out["no_sellbird"].is_error and "Could not find Sellbird" in out["no_sellbird"].content[0].text
    assert out["review"].is_error and "No fact has id 999999" in out["review"].content[0].text
    assert body(out["predict"])["question"] == "estimated chance of being won" and body(out["predict"])["decided"]["total"] > 0
    assert "origins" in body(out["backtest"]) and body(out["backtest"])["stored_as_event"]
    assert out["bad_kind"].is_error and "kind must be deal or prospect." in out["bad_kind"].content[0].text
    assert body(out["demo"])["workspace"] == "demo"
    assert body(out["demo_status"])["demo"] is True and body(out["demo_status"])["objects"]["deal"] == 300


def test_the_preview_tool_description_names_a_check_s_fields():
    from hunter import mcp_server

    doc = " ".join(mcp_server.hunter_preview_action.__doc__.split())
    for field in ("slug", "question", "role", "source", "pattern", "10 to 150", "2 to 40", "must", "nice", "offer"):
        assert field in doc, field


def test_the_pattern_tools_name_another_tool_s_sequences_as_the_source_filter_reads_them():
    from hunter import mcp_server

    for tool in (mcp_server.hunter_find_patterns, mcp_server.hunter_win_loss):
        doc = " ".join(tool.__doc__.split())
        assert "instantly (sequences)" in doc and "inbound (CRM)" in doc, tool.__name__
