import pytest
from conftest import CHECKS, COMPLEX

from hunter import checks, facts, query


def test_status_counts_objects_and_names_the_gaps(world):
    status = query.status(world)
    assert status["objects"] == {"account": 3, "deal": 3, "interaction": 2}
    assert status["deals"] == {"won": 1, "lost": 1, "open": 1}
    assert status["gaps"]["conversations_not_read"] == 2
    assert status["gaps"]["conversations_not_linked"] == ["b"]
    assert status["gaps"]["deals_without_account"] == 0
    assert {s["kind"] for s in status["sources"]} == {"deal", "interaction"}
    assert status["demo"] is False and "2 conversations are unread" in status["next"]


def test_search_filters_by_text_and_type(world):
    assert [r["name"] for r in query.search(world, "acme", "deal")] == ["Acme expansion"]
    assert len(query.search(world, type_="account")) == 3
    assert query.search(world, "nothing matches this") == []


def test_get_shows_properties_with_sources_links_and_facts(world):
    interaction = world.execute("SELECT id FROM object WHERE key='files:calls/a.md'").fetchone()["id"]
    facts.record(world, interaction, [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    deal_id = query.search(world, "acme", "deal")[0]["id"]
    deal = query.get(world, deal_id)
    outcome = next(p for p in deal["properties"] if p["name"] == "outcome")
    assert outcome["value"] == "won" and outcome["source"]["source"] == "csv"
    assert {(l["relation"], l["type"]) for l in deal["links"]} == {("deal_account", "account"), ("interaction_deal", "interaction")}
    assert deal["facts"][0]["quote"] == COMPLEX and deal["facts"][0]["file"] == "calls/a.md"
    assert COMPLEX in query.get(world, interaction)["text"]


def test_get_refuses_an_unknown_id(world):
    with pytest.raises(ValueError, match="No object has id 999"):
        query.get(world, 999)


def test_sql_reads_and_truncates(world):
    result = query.sql("SELECT name FROM object WHERE type='deal' ORDER BY id", limit=2)
    assert result == {"columns": ["name"], "rows": [["Acme expansion"], ["Bolt pilot"]], "truncated": True}


@pytest.mark.parametrize("statement", [
    "DELETE FROM object",
    "UPDATE object SET name='x'",
    "ATTACH DATABASE 'other.db' AS other",
    "PRAGMA journal_mode=DELETE",
    "SELECT 1; SELECT 2",
])
def test_sql_refuses_anything_but_one_select(world, statement):
    with pytest.raises(ValueError, match="Query refused"):
        query.sql(statement)


@pytest.mark.parametrize("reference, words", [
    ("leads?fit=maybe", "not a fit"),
    ("leads?released=perhaps", "released"),
    ("leads?check=phone_only_booking", "together"),
    ("leads?answer=yes", "together"),
    ("leads?check=phone_only_booking&answer=perhaps", "answer"),
    ("leads?check=nope&answer=yes", "current checks"),
])
def test_a_malformed_row_reference_says_what_is_wrong(con, lead, reference, words):
    checks.save_set(con, CHECKS, "offer", "t")
    con.commit()
    with pytest.raises(ValueError, match=words):
        query.rows(con, reference)


def test_rows_skipped_counts_only_the_latest_import_of_each_kind(con, tmp_path):
    from conftest import DEALS, write_csv
    from hunter import ingest

    path = write_csv(tmp_path / "deals.csv", [*DEALS, {k: "" for k in DEALS[0]}])
    ingest.import_csv(con, path)
    ingest.import_csv(con, path)
    assert query.status(con)["gaps"]["rows_skipped_on_import"] == 1


def test_status_counts_interactions_by_kind_and_the_new_gaps(crm, tmp_path):
    from pathlib import Path

    from hunter import actions, ingest

    fixtures = Path(__file__).parent / "fixtures"
    shown = actions.preview(crm, "set_slack_channels", inputs={"channels": ["ext-northwind", "deals"],
                                                                "team_domains": ["lanternfly.example"]})
    actions.run(crm, shown["preview_id"], "chat")
    ingest.import_path(crm, fixtures / "slack_export")
    ingest.import_path(crm, fixtures / "product_docs", kind="product_doc", product="Route Planner")
    ingest.import_path(crm, fixtures / "feedback" / "tickets.csv")
    status = query.status(crm)
    assert status["interactions"] == {"slack_thread": 3, "product_doc": 3, "feedback": 4}
    assert status["product_docs"] == {"Fleet Tracker": 1, "Route Planner": 2}
    assert status["slack_channels"] == ["ext-northwind", "deals"]
    assert (status["gaps"]["slack_threads_not_linked"], status["gaps"]["feedback_not_linked"]) == (1, 2)
    assert status["gaps"]["conversations_not_linked"] == []
    assert status["gaps"]["conversations_not_read"] == 3 + 4


@pytest.mark.parametrize("statement", [
    "SELECT value FROM setting",
    "SELECT * FROM setting",
    "SELECT data FROM sqlite_dbpage",
    "SELECT o.id FROM object o JOIN setting s ON 1=1",
    "SELECT (SELECT value FROM setting LIMIT 1)",
    "SELECT name FROM object WHERE name IN (SELECT value FROM setting)"])
def test_sql_cannot_read_the_workspace_secret(world, statement):
    from hunter import store

    secret = store.secret(world, "slack_speaker")
    world.commit()
    with pytest.raises(ValueError, match="Query refused") as refused:
        query.sql(statement)
    assert secret not in str(refused.value)
    if "setting" in statement:  # a single SELECT that reads the settings is told so, not that it was not one SELECT
        assert "private settings" in str(refused.value) and "Only a single SELECT is allowed" not in str(refused.value)
