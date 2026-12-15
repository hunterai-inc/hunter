import json
import re

import pytest
from conftest import COMPLEX

from hunter import facts, ingest, query, report, sample


@pytest.fixture
def sampled(con, tmp_path):
    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    return con


def embedded(html):
    return json.loads(re.search(r'<script type="application/json" id="hunter-data">(.*?)</script>', html, re.S).group(1))


def test_the_page_carries_the_same_numbers_as_the_analysis(sampled):
    data = report.build(sampled)
    html = report.render_html(data)
    assert html.startswith("<!doctype html>")
    analysis = embedded(html)["analysis"]
    assert analysis["closed"] == data["analysis"]["closed"] and analysis["patterns"] == data["analysis"]["patterns"]
    assert f'data-testid="closed">{data["analysis"]["closed"]}<' in html
    assert html.count('data-testid="pattern"') == len(data["analysis"]["patterns"])


def test_synthetic_data_is_labelled(sampled):
    data = report.build(sampled)
    assert data["synthetic"] is True
    assert "Synthetic sample data" in report.render_html(data)
    assert "Synthetic sample data" in report.render_text(data)


def test_every_pattern_shows_counts_with_denominators(sampled):
    data = report.build(sampled)
    text = report.render_text(data)
    for pattern in data["analysis"]["patterns"]:
        assert f"{pattern['won']} of {pattern['n']} won" in text


def test_names_from_the_data_are_escaped(con, tmp_path):
    ingest.import_rows(con, "deal", [{"_id": "1", "name": "<b>Bold</b> deal", "stage": "Closed Won"}], "t")
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "a.md").write_text(f"deal: 1\n\nBuyer: {COMPLEX}\n")
    ingest.import_conversations(con, calls)
    interaction = con.execute("SELECT id FROM object WHERE type='interaction'").fetchone()["id"]
    facts.record(con, interaction, [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    html = report.render_html(report.build(con))
    assert "&lt;b&gt;Bold&lt;/b&gt; deal" in html and "<b>Bold</b>" not in html


def test_an_empty_workspace_still_renders(con):
    data = report.build(con)
    assert data["synthetic"] is False and data["date_range"] is None
    assert "No closed deals yet" in report.render_html(data)
    assert "No closed deals yet" in report.render_text(data)


def test_write_puts_both_files_in_the_workspace(sampled):
    paths = report.write(sampled)
    assert paths["html"].endswith(".html") and "reports" in paths["html"]
    assert open(paths["text"]).read() == paths["summary"]


def test_the_text_report_counts_quotes_from_conversations_with_no_deal(world):
    unlinked = next(r for r in facts.unread(world) if "briefly about timing" in (query.get(world, r["id"]).get("text") or ""))
    facts.record(world, unlinked["id"], [{"type": "objection", "value": "timing", "quote": "we only spoke briefly about timing"}])
    assert "1 with no deal" in report.render_text(report.build(world))


def test_the_counts_columns_are_short_so_quotes_have_room_on_a_phone(world):
    facts.record(world, facts.unread(world)[0]["id"], [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    html = report.render_html(report.build(world))
    assert '<th class="n">Lost</th>' in html and "@media (max-width:600px){main{padding:24px 16px 64px}" in html


def test_the_headline_says_how_many_closed_deals_came_from_each_source(con):
    """Audit I10: 30 CRM deals and 40 inbound leads were one headline with no line saying so."""
    from hunter import platforms

    ingest.import_rows(con, "deal", [{"_id": f"d{i}", "name": f"D{i}", "stage": "Closed Won" if i < 3 else "Closed Lost"}
                                     for i in range(30)], "hubspot")
    for i in range(40):
        platforms._inbound_deal(con, f"lead{i}@x{i}.example:2026-09-01", 1,
                                {"domain": f"x{i}.example", "email": "", "company": "", "name": "", "title": "",
                                 "channel": "form", "date": "2026-09-01", "meeting": None, "outcome": "lost", "account": {}})
    data = report.build(con)
    line = "Counted by source: inbound 40, hubspot 30."
    assert line in report.render_text(data) and line in report.render_html(data)


def test_one_source_adds_no_by_source_line(world):
    assert "Counted by source" not in report.render_text(report.build(world))
