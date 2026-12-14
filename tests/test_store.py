import sqlite3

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
