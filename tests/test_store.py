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
