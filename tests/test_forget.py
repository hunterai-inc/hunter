import json
from pathlib import Path

import pytest

from hunter import actions, facts, ingest, store

EXPORT = Path(__file__).parent / "fixtures" / "slack_export"
FEEDBACK = Path(__file__).parent / "fixtures" / "feedback"


def run(con, inputs):
    shown = actions.preview(con, "forget_source", inputs=inputs)
    return shown, actions.run(con, shown["preview_id"], "chat")


def db_bytes() -> bytes:
    path = store.db_path()
    return b"".join(p.read_bytes() for p in (path, path.with_name("hunter.db-wal"), path.with_name("hunter.db-shm")) if p.exists())


@pytest.fixture
def loaded(crm):
    shown = actions.preview(crm, "set_slack_channels", inputs={"channels": ["ext-northwind", "ext-blueharbor", "deals"],
                                                                "team_domains": ["lanternfly.example"]})
    actions.run(crm, shown["preview_id"], "chat")
    ingest.import_path(crm, EXPORT)
    deals = crm.execute("SELECT o.id FROM object o JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                        " WHERE s.source_id='C03/day/2026-01-05'").fetchone()["id"]
    facts.record(crm, deals, [{"type": "strategy", "value": "offered a pilot", "quote": "Northwind wants a pilot."}])
    return crm


def test_forgetting_a_channel_deletes_its_threads_and_facts_from_the_file(loaded):
    assert b"DEALS-SENTINEL-4c4c" in db_bytes()
    shown, done = run(loaded, {"channel": "deals"})
    assert shown["will_happen"] == (
        "Hunter will delete 1 thread from #deals and the 1 fact quoted from them, and take #deals off the channel list. "
        "This cannot be undone. The log keeps one line saying it happened, with these counts.")
    assert (done["records"], done["interactions"], done["facts"], done["file_rewritten"]) == (1, 1, 1, True)
    assert b"DEALS-SENTINEL-4c4c" not in db_bytes() and b"offered a pilot" not in db_bytes()
    assert [c["name"] for c in ingest.approved_slack(loaded)["channels"]] == ["ext-northwind", "ext-blueharbor"]
    [event] = loaded.execute("SELECT payload FROM event WHERE type='forget'").fetchall()
    assert json.loads(event["payload"]) == {"channel": "deals", "channels": ["deals"], "records": 1, "interactions": 1, "roles_cleared": 0, "facts": 1}
    assert b"Budget is approved for the pilot." in db_bytes()


def test_forgetting_clears_a_role_the_forgotten_text_set(loaded):
    thread = loaded.execute("SELECT o.id FROM object o JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                            " WHERE s.source_id LIKE 'C01/1%'").fetchone()["id"]
    out = facts.record(loaded, thread, [{"type": "buyer_role", "value": "budget holder", "quote": "Budget is approved for the pilot.",
                                         "contact": "dana@northwind.example"}])
    assert out["role_set"] == ["dana@northwind.example"]
    assert run(loaded, {"channel": "ext-northwind"})[1]["roles_cleared"] == 1
    props = json.loads(loaded.execute("SELECT props FROM object WHERE key='dana@northwind.example'").fetchone()["props"])
    assert "role" not in props


def test_forgetting_feedback_by_source_and_kind(crm):
    ingest.import_path(crm, FEEDBACK / "tickets.csv")
    shown, done = run(crm, {"source": "feedback", "kind": "feedback"})
    assert shown["will_happen"].startswith("Hunter will delete 4 feedback records from feedback and the 0 facts quoted from them.")
    assert done["records"] == 4 and b"billed twice in January" not in db_bytes()
    assert crm.execute("SELECT COUNT(*) FROM object WHERE type='interaction'").fetchone()[0] == 0


@pytest.mark.parametrize("inputs, words", [
    ({"channel": "random"}, "Hunter holds nothing from #random"),
    ({"source": "zendesk", "kind": "feedback"}, "Hunter holds no feedback records from zendesk"),
    ({"source": "hubspot", "kind": "deal"}, "Give a Slack channel, or a source with kind")])
def test_forgetting_what_hunter_does_not_hold_is_refused(loaded, inputs, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(loaded, "forget_source", inputs=inputs)


def test_an_object_that_reuses_a_forgotten_id_starts_unread(loaded):
    threads = [r["id"] for r in loaded.execute("SELECT id FROM object WHERE type='interaction'")]
    for thread in threads:
        facts.record(loaded, thread, [])
    run(loaded, {"source": "slack", "kind": "slack_thread"})
    ingest.import_path(loaded, FEEDBACK / "reviews.csv")
    reviews = [r["id"] for r in loaded.execute("SELECT id FROM object WHERE type='interaction'")]
    assert set(reviews) & set(threads)  # SQLite gave the new rows ids the forgotten threads had
    assert {r["id"] for r in facts.unread(loaded)} == set(reviews)


def test_a_preview_is_refused_when_what_it_would_delete_has_changed(loaded):
    shown = actions.preview(loaded, "forget_source", inputs={"channel": "deals"})
    new = {"channel": "deals", "channel_id": "C03", "ts": "1769000000.000100", "text": "A brand new thread.", "author_email": "x@gmail.com"}
    ingest.import_records(loaded, "slack_message", [new], "slack")
    with pytest.raises(ValueError, match="changed since it was shown. Preview it again."):
        actions.run(loaded, shown["preview_id"], "chat")
    assert b"DEALS-SENTINEL-4c4c" in db_bytes()


def test_a_failed_rewrite_still_forgets_the_channel_and_is_retried_on_the_next_connect(loaded, monkeypatch):
    import sqlite3

    def locked(con):
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as m:
        m.setattr(store, "rewrite_file", locked)
        shown, done = run(loaded, {"channel": "deals"})
    assert done["file_rewritten"] is False
    assert "The data is deleted. Hunter could not finish clearing it from the file yet; it will try again next time it opens." in done["note"]
    assert [c["name"] for c in ingest.approved_slack(loaded)["channels"]] == ["ext-northwind", "ext-blueharbor"]
    assert loaded.execute("SELECT COUNT(*) FROM source_record WHERE json_extract(payload, '$.channel')='deals'").fetchone()[0] == 0
    store.connect().close()
    assert loaded.execute("SELECT COUNT(*) FROM event WHERE type='forget_cleared'").fetchone()[0] == 1
    store.connect().close()
    assert loaded.execute("SELECT COUNT(*) FROM event WHERE type='forget_cleared'").fetchone()[0] == 1
    assert b"DEALS-SENTINEL-4c4c" not in db_bytes()


def test_forgetting_all_threads_of_a_source_takes_their_channels_off_the_list(loaded):
    shown = actions.preview(loaded, "forget_source", inputs={"source": "slack", "kind": "slack_thread"})
    assert "take #deals, #ext-blueharbor and #ext-northwind off the channel list" in shown["will_happen"]
    done = actions.run(loaded, shown["preview_id"], "chat")
    assert ingest.approved_slack(loaded)["channels"] == []
    assert done["records"] == 4


def test_forgetting_leaves_secure_delete_as_it_was_and_no_dangling_links(loaded):
    before = loaded.execute("PRAGMA secure_delete").fetchone()[0]
    run(loaded, {"channel": "ext-northwind"})
    assert loaded.execute("PRAGMA secure_delete").fetchone()[0] == before
    assert loaded.execute("SELECT COUNT(*) FROM link WHERE from_id NOT IN (SELECT id FROM object) OR to_id NOT IN"
                          " (SELECT id FROM object) OR (source_record_id IS NOT NULL AND source_record_id NOT IN"
                          " (SELECT id FROM source_record))").fetchone()[0] == 0
    assert loaded.execute("SELECT COUNT(*) FROM fact WHERE source_record_id NOT IN (SELECT id FROM source_record)").fetchone()[0] == 0


def test_an_action_whose_result_has_an_approved_key_keeps_its_original_inputs_in_the_log(crm, monkeypatch):
    monkeypatch.setitem(actions.ACTIONS, "approve_things", (lambda con, t, i: ("things", "Approve the things."),
                                                           lambda con, t, i, a: {"approved": [1, 2]}))
    shown = actions.preview(crm, "approve_things", inputs={"emails": [{"from": "a@b.example"}]})
    actions.run(crm, shown["preview_id"], "chat")
    payload = json.loads(crm.execute("SELECT payload FROM event WHERE type='action' AND json_extract(payload, '$.action')='approve_things'").fetchone()["payload"])
    assert payload["inputs"] == {"emails": [{"from": "a@b.example"}]}
    shown = actions.preview(crm, "set_slack_channels", inputs={"channels": ["ext-northwind"], "team_domains": ["lanternfly.example"]})
    actions.run(crm, shown["preview_id"], "chat")
    assert [c["name"] for c in ingest.approved_slack(crm)["channels"]] == ["ext-northwind"]


def test_a_retry_after_a_failed_rewrite_is_rate_limited_and_never_holds_a_connect(loaded, monkeypatch):
    import sqlite3
    import time

    calls = []

    def locked(con):
        calls.append(1)
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as m:
        m.setattr(store, "rewrite_file", locked)
        run(loaded, {"channel": "deals"})
        assert calls == [1]
        reader = store.connect()
        reader.execute("BEGIN")
        reader.execute("SELECT COUNT(*) FROM event").fetchone()  # an open reader in the middle of a read
        start = time.monotonic()
        store.connect().close()  # the first retry is allowed (and fails: calls == 2)
        store.connect().close()  # the second is within ten minutes: skipped
        assert time.monotonic() - start < 1.0
        assert len(calls) <= 2
    reader.rollback()
    reader.close()
    count = len(calls)
    with monkeypatch.context() as m:
        m.setattr(store, "rewrite_file", locked)
        store.connect().close()
    assert len(calls) == count  # still inside the ten minutes


def test_a_channel_put_back_on_the_list_after_the_preview_refuses_the_run(loaded):
    shown = actions.preview(loaded, "set_slack_channels", inputs={"channels": ["ext-northwind", "ext-blueharbor"],
                                                                  "team_domains": ["lanternfly.example"]})
    actions.run(loaded, shown["preview_id"], "chat")
    forget = actions.preview(loaded, "forget_source", inputs={"channel": "deals"})
    assert "off the channel list" not in forget["will_happen"]
    shown = actions.preview(loaded, "set_slack_channels", inputs={"channels": ["ext-northwind", "ext-blueharbor", "deals"],
                                                                  "team_domains": ["lanternfly.example"]})
    actions.run(loaded, shown["preview_id"], "chat")
    with pytest.raises(ValueError, match="changed since it was shown. Preview it again."):
        actions.run(loaded, forget["preview_id"], "chat")
    assert b"DEALS-SENTINEL-4c4c" in db_bytes()


# --- fix-brain: imported outbound and inbound rows can be forgotten (audit I3), and other copies are named (I4) ----

PLATFORMS = Path(__file__).parent / "fixtures" / "platforms"


def objects(con, type_):
    return {r["key"] for r in con.execute("SELECT key FROM object WHERE type=?", (type_,))}


def test_forgetting_another_tool_s_outbound_rows_deletes_its_deals_and_people_and_keeps_its_stops(crm):
    from hunter import platforms

    platforms.import_outbound(crm, PLATFORMS / "instantly.csv")
    stops = platforms.blocked(crm)
    assert stops and b"ana@brightledger.example" in db_bytes()
    shown, done = run(crm, {"source": "instantly", "kind": "outbound"})
    assert shown["will_happen"].startswith("Hunter will delete ")
    assert "opt-outs and bounces it showed stay on the do-not-contact list" in shown["will_happen"]
    assert not crm.execute("SELECT 1 FROM source_record WHERE kind='outbound'").fetchone()
    assert not any(k.startswith("instantly:") for k in objects(crm, "deal")) and done["deals"] > 0
    assert "ana@brightledger.example" not in objects(crm, "contact") and b"ana@brightledger.example" not in db_bytes()
    assert {"northwind.example", "Northwind rollout"} <= objects(crm, "account") | {
        r["name"] for r in crm.execute("SELECT name FROM object WHERE type='deal'")}
    assert "dana@northwind.example" in objects(crm, "contact")  # the CRM's own contact stays
    assert platforms.blocked(crm) == stops and platforms.history(crm) == []
    assert not crm.execute("SELECT 1 FROM link l LEFT JOIN object o ON o.id=l.to_id WHERE o.id IS NULL").fetchone()


def test_forgetting_inbound_leads(crm):
    from hunter import platforms

    platforms.import_inbound(crm, PLATFORMS / "inbound.csv")
    shown, done = run(crm, {"source": "inbound", "kind": "inbound"})
    assert "inbound leads from inbound" in shown["will_happen"]
    assert not crm.execute("SELECT 1 FROM source_record WHERE kind='inbound'").fetchone()
    assert not any(k.startswith("inbound:") for k in objects(crm, "deal"))
    assert b"ana@brightledger.example" not in db_bytes() and b"Brightledger" not in db_bytes()
    assert "northwind.example" in objects(crm, "account") and "Northwind rollout" in {
        r["name"] for r in crm.execute("SELECT name FROM object WHERE type='deal'")}


def test_forgetting_names_the_report_and_sellbird_files_it_does_not_change(loaded, tmp_path):
    from hunter import report

    paths = report.write(loaded)
    sellbird_file = tmp_path / "sb" / "skills" / "product_knowledge.md"
    from hunter.store import log
    log(loaded, "sellbird_brief_written", "person-approved", file=str(sellbird_file), preview_id="x", backup="b")
    shown, done = run(loaded, {"channel": "deals"})
    words = shown["will_happen"]
    assert "not changed" in words and str(Path(paths["html"]).parent) in words and str(sellbird_file) in words
    assert done["not_changed"] == {"reports": str(Path(paths["html"]).parent), "sellbird_knowledge": [str(sellbird_file)]}
    assert "not changed" in done["note_on_copies"]


def test_a_preview_is_refused_when_a_thread_it_would_delete_has_grown(loaded):
    """Audit minor 2: a message merged into a thread after the preview was deleted without a new preview."""
    before = loaded.execute("SELECT content_hash FROM source_record WHERE source_id='C03/day/2026-01-05'").fetchone()[0]
    shown = actions.preview(loaded, "forget_source", inputs={"channel": "deals"})
    late = {"channel": "deals", "channel_id": "C03", "ts": "1767610000.000300", "text": "LATE-MESSAGE-9f9f", "author_email": "x@gmail.com"}
    ingest.import_records(loaded, "slack_message", [late], "slack")
    after = loaded.execute("SELECT content_hash FROM source_record WHERE source_id='C03/day/2026-01-05'").fetchone()[0]
    assert before != after and loaded.execute("SELECT COUNT(*) FROM source_record WHERE source_id LIKE 'C03/%'").fetchone()[0] == 1
    with pytest.raises(ValueError, match="changed since it was shown. Preview it again."):
        actions.run(loaded, shown["preview_id"], "chat")
