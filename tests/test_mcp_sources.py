"""The new sources reach their functions through the existing tools. The tool list does not grow."""

from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from hunter import mcp_server

FIXTURES = Path(__file__).parent / "fixtures"


def test_hunter_import_takes_product_docs_and_columns(crm):
    docs = mcp_server.hunter_import(str(FIXTURES / "product_docs"), kind="product_doc", product="Route Planner")
    assert docs["product_docs"]["files"] == 3
    nps = mcp_server.hunter_import(str(FIXTURES / "feedback" / "nps.csv"),
                                   columns={"score": "How likely are you to recommend Lanternfly?", "text": "Why?"})
    assert nps["imported"][0]["kind"] == "feedback"


def test_slack_goes_through_the_preview_and_the_records_tool(crm):
    shown = mcp_server.hunter_preview_action("set_slack_channels", inputs={"channels": [{"name": "ext-northwind"}],
                                                                           "team_domains": ["lanternfly.example"]})
    mcp_server.hunter_run_action(shown["preview_id"])
    record = {"channel": "ext-northwind", "channel_id": "C01", "ts": "1767600000.000100", "text": "Is the pilot still on?",
              "author_email": "dana@northwind.example"}
    out = mcp_server.hunter_add_records("slack_message", [record], "slack-connector")
    assert (out["source"], out["threads"], out["total_from_this_source"]) == ("slack", 1, 1)
    nxt = mcp_server.hunter_next_conversation(kind="slack_thread")
    assert nxt["kind"] == "slack_thread"
    saved = mcp_server.hunter_record_facts(nxt["interaction_id"], [
        {"type": "buyer_role", "value": "project owner", "quote": "Is the pilot still on?", "contact": "dana@northwind.example"}])
    assert saved["role_set"] == ["dana@northwind.example"]
    gone = mcp_server.hunter_preview_action("forget_source", inputs={"channel": "ext-northwind"})
    assert mcp_server.hunter_run_action(gone["preview_id"])["records"] == 1


def test_transcripts_as_records_are_refused_with_the_way_that_works(crm):
    with pytest.raises(ToolError, match="download them as .md or .txt files"):
        mcp_server.hunter_add_records("conversation", [{"id": "1", "text": "hello"}], "gong")


def test_the_tool_descriptions_name_the_new_kinds_and_actions():
    say = lambda fn: " ".join(fn.__doc__.split())
    for word in ("slack_message", "product_doc", "feedback"):
        assert word in say(mcp_server.hunter_add_records)
    for word in ("set_slack_channels", "forget_source", "team_domains"):
        assert word in say(mcp_server.hunter_preview_action)
    assert "columns" in say(mcp_server.hunter_import) and "slack_thread" in say(mcp_server.hunter_next_conversation)
