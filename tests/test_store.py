import sqlite3
import threading
import time

import pytest

from hunter import store


def test_database_lives_under_hunter_home(con, tmp_path):
    assert store.db_path() == tmp_path / "home" / "default" / "hunter.db"
    assert store.db_path().exists()


def test_event_log_is_append_only(con):
    store.log(con, "import", "hunter", rows=1)
    con.commit()
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE event SET actor='someone else'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM event")
    assert con.execute("SELECT COUNT(*) FROM event").fetchone()[0] == 1


def test_readonly_connection_cannot_write(con):
    readonly = store.connect_readonly()
    with pytest.raises(sqlite3.OperationalError):
        readonly.execute("INSERT INTO event(ts, type, actor, payload) VALUES ('t', 'x', 'y', '{}')")
    readonly.close()


def test_user_ontology_is_merged_over_the_system_one(con, tmp_path):
    (tmp_path / "home" / "ontology.toml").write_text('[facts]\nbudget_owner = "Who holds the budget."\n')
    facts = store.ontology()["facts"]
    assert "budget_owner" in facts and "objection" in facts


def test_the_active_workspace_is_remembered(con, tmp_path, monkeypatch):
    store.set_active("demo")
    assert store.workspace_dir() == tmp_path / "home" / "demo"
    monkeypatch.setenv("HUNTER_WORKSPACE", "other")
    assert store.workspace_dir() == tmp_path / "home" / "other"


def test_readonly_works_when_the_path_has_a_space_or_a_hash(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "my #1 home"))
    readonly = store.connect_readonly()
    assert readonly.execute("SELECT COUNT(*) FROM event").fetchone()[0] == 0
    readonly.close()


def test_the_store_uses_a_write_ahead_log_so_two_processes_can_share_it(con):
    assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_events_can_be_found_by_their_target(con):
    plan = con.execute(
        "EXPLAIN QUERY PLAN SELECT id FROM event WHERE type='action' AND json_extract(payload, '$.target')='account:1'"
    ).fetchall()
    assert any("event_target" in str(tuple(row)) for row in plan)


def test_a_second_writer_waits_for_the_first_instead_of_failing(con):
    # Python's sqlite3 already waits 5 s by default, so this passes before the change too.
    # It pins the behaviour that the plugin and Sellbird's heartbeat rely on.
    holding = threading.Event()

    def hold_the_lock():
        first = store.connect()
        first.execute("BEGIN IMMEDIATE")
        store.log(first, "test", "hunter", n=1)
        holding.set()
        time.sleep(0.5)
        first.commit()
        first.close()

    thread = threading.Thread(target=hold_the_lock)
    thread.start()
    holding.wait()
    store.log(con, "test", "hunter", n=2)
    con.commit()
    thread.join()
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='test'").fetchone()[0] == 2


def test_a_reader_in_the_way_stops_the_forget_retry_before_the_rewrite(con, monkeypatch):
    store.log(con, "forget", "hunter", channel="x")
    con.commit()
    calls = []
    monkeypatch.setattr(store, "try_rewrite", lambda c: calls.append(1) or True)
    reader = sqlite3.connect(store.db_path())
    reader.execute("BEGIN")
    reader.execute("SELECT COUNT(*) FROM event").fetchone()  # holds a snapshot the checkpoint cannot pass
    store.finish_forget(con)
    assert calls == []
    reader.rollback()
    reader.close()
    con.execute("DELETE FROM setting WHERE key='forget_retry_at'")
    con.commit()
    store.finish_forget(con)
    assert calls == [1]


def test_events_by_type_are_found_through_an_index_and_the_log_stays_append_only(con):
    store.connect().close()  # a second connect on the same file creates nothing twice
    plans = {q: " ".join(r[3] for r in con.execute("EXPLAIN QUERY PLAN " + q)) for q in (
        "SELECT MAX(id) FROM event WHERE type='forget'",
        "SELECT payload FROM event WHERE type='sellbird_sync' ORDER BY id DESC LIMIT 1")}
    for q, plan in plans.items():
        assert "event_type" in plan and "TEMP B-TREE" not in plan, (q, plan)
    store.log(con, "forget", "hunter")
    con.commit()
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("UPDATE event SET type='x'")
    with pytest.raises(sqlite3.DatabaseError):
        con.execute("DELETE FROM event")


def test_an_imported_row_stored_whole_by_an_earlier_version_keeps_only_what_hunter_read(con):
    """Audit I3: rows stored before the fix kept every cell; the next connect strips them."""
    import json

    old = {"layout": "generic", "row": {"email": "a@b.example", "Reply": "SECRET"},
           "read": {"email": "a@b.example", "unread": [["status", "SECRET status"]]}}
    con.execute("INSERT INTO source_record(source, kind, source_id, payload, imported_at, content_hash) VALUES "
                "('generic', 'outbound', 'c:a@b.example:', ?, 'now', 'x')", (json.dumps(old),))
    con.commit()
    again = store.connect()
    payload = json.loads(again.execute("SELECT payload FROM source_record").fetchone()[0])
    again.close()
    assert payload == {"layout": "generic", "read": {"email": "a@b.example"}}
    path = store.db_path()
    assert b"SECRET" not in b"".join(p.read_bytes() for p in (path, path.with_name("hunter.db-wal")) if p.exists())


def test_no_test_can_reach_the_real_hunter_home(monkeypatch):
    """conftest's guard: a test that loses HUNTER_HOME fails instead of writing to the owner's ~/.hunter."""
    monkeypatch.delenv("HUNTER_HOME", raising=False)
    with pytest.raises(pytest.fail.Exception, match="real ~/.hunter"):
        store.home()


def test_every_test_starts_with_a_private_hunter_home():
    import os
    from pathlib import Path

    assert os.environ.get("HUNTER_HOME") and Path.home() / ".hunter" not in store.home().parents
    assert store.home() != Path.home() / ".hunter"
