"""Local storage: one SQLite file per workspace, outside the repository.

Four layers, each traceable to the one below it:
  source_record  raw rows and files exactly as imported
  object / link  the ontology built from them (every property names its source record)
  fact           claims read from conversations, each with a checked quote
  event          an append-only log of what was imported, proposed and decided
"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
import tomllib
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_record(
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, kind TEXT NOT NULL, source_id TEXT NOT NULL,
  payload TEXT NOT NULL, text TEXT, source_ts TEXT, imported_at TEXT NOT NULL, content_hash TEXT NOT NULL,
  UNIQUE(source, kind, source_id));
CREATE TABLE IF NOT EXISTS object(
  id INTEGER PRIMARY KEY, type TEXT NOT NULL, key TEXT NOT NULL, name TEXT,
  props TEXT NOT NULL DEFAULT '{}', prop_source TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL,
  UNIQUE(type, key));
CREATE TABLE IF NOT EXISTS alias(
  type TEXT NOT NULL, alias TEXT NOT NULL, object_id INTEGER NOT NULL REFERENCES object(id),
  PRIMARY KEY(type, alias));
CREATE TABLE IF NOT EXISTS link(
  id INTEGER PRIMARY KEY, type TEXT NOT NULL, from_id INTEGER NOT NULL REFERENCES object(id),
  to_id INTEGER NOT NULL REFERENCES object(id), source_record_id INTEGER REFERENCES source_record(id),
  UNIQUE(type, from_id, to_id));
CREATE TABLE IF NOT EXISTS fact(
  id INTEGER PRIMARY KEY, object_id INTEGER NOT NULL REFERENCES object(id),
  predicate TEXT NOT NULL, value TEXT NOT NULL, status TEXT NOT NULL,
  source_record_id INTEGER NOT NULL REFERENCES source_record(id), quote TEXT NOT NULL,
  created_at TEXT NOT NULL, created_by TEXT NOT NULL,
  UNIQUE(object_id, predicate, value, source_record_id));
CREATE TABLE IF NOT EXISTS proposal(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, payload TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, created_by TEXT NOT NULL,
  decided_at TEXT, decided_by TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS event(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, type TEXT NOT NULL, actor TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON event
  BEGIN SELECT RAISE(ABORT, 'the event log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON event
  BEGIN SELECT RAISE(ABORT, 'the event log is append-only'); END;
CREATE TABLE IF NOT EXISTS setting(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS link_from ON link(from_id);
CREATE INDEX IF NOT EXISTS link_to ON link(to_id);
CREATE INDEX IF NOT EXISTS fact_object ON fact(object_id);
CREATE INDEX IF NOT EXISTS event_target ON event(type, json_extract(payload, '$.target'));
CREATE INDEX IF NOT EXISTS event_type ON event(type);
"""


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def home() -> Path:
    return Path(os.environ.get("HUNTER_HOME") or Path.home() / ".hunter")


def active_workspace() -> str:
    """The workspace in use: HUNTER_WORKSPACE, else the name saved by set_active, else default."""
    saved = home() / "active"
    return os.environ.get("HUNTER_WORKSPACE") or (saved.read_text().strip() if saved.exists() else "") or "default"


def set_active(name: str) -> None:
    """Remember which workspace to use."""
    home().mkdir(parents=True, exist_ok=True)
    (home() / "active").write_text(name)


def workspace_dir(workspace: str | None = None) -> Path:
    return home() / (workspace or active_workspace())


def db_path(workspace: str | None = None) -> Path:
    return workspace_dir(workspace) / "hunter.db"


def connect(workspace: str | None = None) -> sqlite3.Connection:
    path = db_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=5.0)  # the plugin and Sellbird's heartbeat share this file
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    finish_forget(con)
    strip_imported_rows(con)
    return con


STORED_WHOLE = ("SELECT 1 FROM source_record WHERE kind IN ('outbound', 'inbound') AND (json_type(payload, '$.row') "
                "IS NOT NULL OR json_type(payload, '$.read.unread') IS NOT NULL) LIMIT 1")


def strip_imported_rows(con: sqlite3.Connection) -> None:
    """Imported outbound and inbound rows stored whole by an earlier version keep only what Hunter read.

    Once per store: the cells of every column, and the values Hunter could not read, are removed, and the file is
    rewritten so they are not left in it. If the file is busy, the next connect tries again.
    """
    try:
        if con.in_transaction or not con.execute(STORED_WHOLE).fetchone():
            return
        secure = con.execute("PRAGMA secure_delete").fetchone()[0]
        con.execute("PRAGMA secure_delete=ON")
        try:
            con.execute("UPDATE source_record SET payload=json_remove(payload, '$.row', '$.read.unread') WHERE kind IN "
                        "('outbound', 'inbound')")
            con.commit()
            try_rewrite(con)
        finally:
            con.execute(f"PRAGMA secure_delete={int(secure)}")
    except sqlite3.Error:
        if con.in_transaction:
            con.rollback()


def rewrite_file(con: sqlite3.Connection) -> bool:
    """Rewrite the file so deleted text is not left in its free pages or its log. True when the log was emptied."""
    con.execute("VACUUM")
    return con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0


def try_rewrite(con: sqlite3.Connection) -> bool:
    try:
        return bool(rewrite_file(con))
    except sqlite3.Error:
        return False


RETRY_SECONDS = 600


def finish_forget(con: sqlite3.Connection) -> None:
    """If the newest forget never finished clearing the file, try again, and log that it did as a new event.

    At most once in ten minutes, and never for long: a passive checkpoint first, then the rewrite only when no
    reader was in the way, each waiting at most 100 ms. A passive checkpoint never reports busy, so "no reader in
    the way" is read from its counts: every frame in the log was copied back into the file.
    """
    last = con.execute("SELECT MAX(id) FROM event WHERE type='forget'").fetchone()[0]
    if not last or con.execute("SELECT 1 FROM event WHERE type='forget_cleared' AND json_extract(payload, '$.forget_id')=?",
                               (last,)).fetchone():
        return
    tried = con.execute("SELECT value FROM setting WHERE key='forget_retry_at'").fetchone()
    if con.in_transaction or (tried and time.time() - float(tried["value"]) < RETRY_SECONDS):
        return
    con.execute("PRAGMA busy_timeout=100")
    try:
        con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES ('forget_retry_at', ?)", (str(time.time()),))
        con.commit()
        busy, frames, copied = con.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
        if busy == 0 and frames == copied and try_rewrite(con):
            log(con, "forget_cleared", "hunter", forget_id=last)
            con.commit()
    except sqlite3.Error:
        con.rollback()
    finally:
        con.execute("PRAGMA busy_timeout=5000")


def connect_readonly(workspace: str | None = None) -> sqlite3.Connection:
    """A connection that cannot write, for the SQL tool."""
    connect(workspace).close()  # make sure the file and schema exist
    con = sqlite3.connect(f"{db_path(workspace).resolve().as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def secret(con: sqlite3.Connection, name: str) -> str:
    """A random secret kept in this workspace's database, made on first use. It never leaves the file."""
    con.execute("INSERT OR IGNORE INTO setting(key, value) VALUES (?, ?)", (name, secrets.token_hex(32)))
    return con.execute("SELECT value FROM setting WHERE key=?", (name,)).fetchone()["value"]


def log(con: sqlite3.Connection, type_: str, actor: str, **payload) -> None:
    con.execute(
        "INSERT INTO event(ts, type, actor, payload) VALUES (?,?,?,?)",
        (now(), type_, actor, json.dumps(payload, default=str)),
    )


def ontology() -> dict:
    """The system ontology, with the user's own file merged over it."""
    base = tomllib.loads(resources.files("hunter").joinpath("ontology.toml").read_text())
    user = home() / "ontology.toml"
    if user.exists():
        for section, entries in tomllib.loads(user.read_text()).items():
            base.setdefault(section, {}).update(entries)
    return base
