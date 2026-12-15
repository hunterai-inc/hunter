"""Reading the ontology: status and gaps, search, one object's full trail, and read-only SQL."""

from __future__ import annotations

import json
import sqlite3
import time
from urllib.parse import parse_qsl

from . import checks, facts, ingest, store

READ_ONLY = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def status(con) -> dict:
    """What is loaded, where it came from, and what is missing."""
    objects = {r["type"]: r["n"] for r in con.execute("SELECT type, COUNT(*) n FROM object GROUP BY type ORDER BY type")}
    outcomes = {"won": 0, "lost": 0, "open": 0}
    for r in con.execute("SELECT json_extract(props, '$.outcome') o, COUNT(*) n FROM object WHERE type='deal' GROUP BY o"):
        if (r["o"] or "open") in outcomes:  # a contact that never replied has the outcome "none": not a sales deal
            outcomes[r["o"] or "open"] += r["n"]
    sources = [dict(r) for r in con.execute(
        "SELECT source, kind, COUNT(*) records, MAX(imported_at) last_import FROM source_record GROUP BY source, kind ORDER BY source, kind"
    )]
    kinds: dict[str, int] = {}
    unlinked, not_linked = [], {"slack_thread": 0, "feedback": 0}
    linked = {r["from_id"] for r in con.execute(
        "SELECT from_id FROM link WHERE type IN ('interaction_deal', 'interaction_account', 'interaction_contact')")}
    to_deal_or_account = {r["from_id"] for r in con.execute(
        "SELECT from_id FROM link WHERE type IN ('interaction_deal', 'interaction_account')")}
    for r in con.execute("SELECT * FROM object WHERE type='interaction' ORDER BY id"):
        kind = facts.kind_of(r)
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "conversation" and r["id"] not in to_deal_or_account:
            unlinked.append(r["name"])
        elif kind == "slack_thread" and r["id"] not in to_deal_or_account:
            not_linked["slack_thread"] += 1
        elif kind == "feedback" and r["id"] not in linked:
            not_linked["feedback"] += 1
    docs = {r["name"]: r["n"] for r in con.execute(
        "SELECT p.name, COUNT(*) n FROM link l JOIN object p ON p.id=l.to_id JOIN object d ON d.id=l.from_id"
        " WHERE l.type='interaction_product' AND d.key LIKE 'product_doc:%' GROUP BY p.name ORDER BY p.name")}
    approved = ingest.approved_slack(con)
    no_account = con.execute(
        "SELECT COUNT(*) n FROM object WHERE type='deal' AND id NOT IN (SELECT from_id FROM link WHERE type='deal_account')"
    ).fetchone()["n"]
    events = [(r["type"], json.loads(r["payload"])) for r in con.execute(
        "SELECT type, payload FROM event WHERE type IN ('possible_duplicate', 'import', 'platform_import') ORDER BY id"
    )]
    skipped = {}  # the latest import of each source counts, so importing a file again adds nothing
    for kind, payload in events:
        if kind == "import":
            skipped[(payload.get("source"), payload.get("kind"))] = payload.get("skipped_no_identity", 0)
        elif kind == "platform_import":  # outbound rows with no email, inbound rows with no date or name
            skipped[("platform", payload.get("kind"), payload.get("layout"))] = (
                payload.get("skipped_no_email", 0) + payload.get("skipped", 0))
    gaps = {
        "conversations_not_read": len(facts.unread(con)),
        "conversations_not_linked": unlinked,
        "slack_threads_not_linked": not_linked["slack_thread"],
        "feedback_not_linked": not_linked["feedback"],
        "deals_without_account": no_account,
        "possible_duplicate_accounts": [payload for kind, payload in events if kind == "possible_duplicate"],
        "rows_skipped_on_import": sum(skipped.values()),
    }
    demo = ingest.is_demo(con)  # marked by the demo's loader, never by a source name
    return {
        "workspace": str(store.workspace_dir()),
        "demo": demo,
        "objects": objects,
        "deals": outcomes,
        "facts": {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM fact GROUP BY status")},
        "interactions": kinds,
        "product_docs": docs,
        "slack_channels": [c["name"] for c in approved["channels"]] if approved else None,
        "sources": sources,
        "gaps": gaps,
        "next": _next(objects, gaps, demo),
    }


def _next(objects: dict, gaps: dict, demo: bool = False) -> str:
    """One plain sentence on what to do next, for an agent that has no skill loaded."""
    if demo:
        return (
            "The demo is on: this company is invented. Explore it with hunter_find_patterns and hunter_report. "
            "Before loading real data, turn it off with hunter_demo (action stop)."
        )
    if not objects.get("deal"):
        return (
            "No deals are loaded. Import exports with hunter_import, pass records from a connector with "
            "hunter_add_records, read Sellbird with hunter_connect_sellbird, or show the demo with hunter_demo."
        )
    if gaps["conversations_not_read"]:
        return (
            f"{gaps['conversations_not_read']} conversations are unread. Read them with hunter_next_conversation "
            "and hunter_record_facts so what buyers said can be counted."
        )
    return "Ready. Answer questions with hunter_find_patterns and hunter_win_loss, or write the report with hunter_report."


def search(con, text: str = "", type_: str = "", limit: int = 20) -> list[dict]:
    like = f"%{text}%"
    rows = con.execute(
        "SELECT id, type, name, key FROM object WHERE (?='' OR type=?) AND (?='' OR name LIKE ? OR key LIKE ? OR props LIKE ?)"
        " ORDER BY id LIMIT ?",
        (type_, type_, text, like, like, like, limit),
    )
    return [dict(r) for r in rows]


def get(con, object_id: int) -> dict:
    """One object with every property's source, its links, and its facts with quotes."""
    row = con.execute("SELECT * FROM object WHERE id=?", (object_id,)).fetchone()
    if not row:
        raise ValueError(f"No object has id {object_id}.")
    props, prop_source = json.loads(row["props"]), json.loads(row["prop_source"])
    records = {r["id"]: r for r in con.execute(
        f"SELECT id, source, kind, source_id, text FROM source_record WHERE id IN ({','.join('?' * len(set(prop_source.values())))})",
        tuple(set(prop_source.values())),
    )}
    properties = [{
        "name": name, "value": value,
        "source": {k: records[prop_source[name]][k] for k in ("source", "kind", "source_id")} if prop_source.get(name) in records else None,
    } for name, value in props.items()]
    links = [dict(r) for r in con.execute(
        "SELECT l.type relation, 'to' direction, o.id, o.type, o.name FROM link l JOIN object o ON o.id=l.to_id WHERE l.from_id=?"
        " UNION ALL"
        " SELECT l.type, 'from', o.id, o.type, o.name FROM link l JOIN object o ON o.id=l.from_id WHERE l.to_id=?",
        (object_id, object_id),
    )]
    fact_rows = [dict(r) for r in con.execute(
        "SELECT f.id, f.predicate type, f.value, f.status, f.quote, s.source_id file FROM fact f"
        " JOIN source_record s ON s.id=f.source_record_id WHERE f.object_id=? ORDER BY f.id",
        (object_id,),
    )]
    out = {"id": row["id"], "type": row["type"], "name": row["name"], "key": row["key"],
           "properties": properties, "links": links, "facts": fact_rows}
    if row["type"] == "interaction" and prop_source.get("file") in records:
        out["text"] = records[prop_source["file"]]["text"]
    return out


PRIVATE_TABLES = {"setting", "sqlite_dbpage"}  # the workspace's secrets, and the raw pages that hold them too: never readable through the SQL tool


def _select_only(action, table=None, *_):
    if action == sqlite3.SQLITE_READ and str(table).lower() in PRIVATE_TABLES:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in READ_ONLY else sqlite3.SQLITE_DENY


def sql(statement: str, limit: int = 200, workspace: str | None = None, seconds: float = 5.0) -> dict:
    """Run one SELECT on a connection that cannot write. At most 1,000 rows, and stopped after a few seconds."""
    limit = max(1, min(int(limit), 1000))
    con = store.connect_readonly(workspace)
    con.set_authorizer(_select_only)
    deadline = time.monotonic() + seconds
    con.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        cursor = con.execute(statement)
        rows = cursor.fetchmany(limit + 1)
        columns = [c[0] for c in cursor.description or []]
    except (sqlite3.Error, sqlite3.Warning) as error:
        if time.monotonic() > deadline:
            raise ValueError(f"The query took too long (over {seconds:g} seconds) and was stopped. Narrow it down.") from error
        denied = "not authorized" in str(error) or "prohibited" in str(error)  # SQLite words a denial both ways
        if denied and any(t in statement.lower() for t in PRIVATE_TABLES):
            raise ValueError("Query refused: that table holds the workspace's private settings and is not readable. "
                             "Only a single SELECT on Hunter's data tables is allowed.") from error
        raise ValueError(f"Query refused: {error}. Only a single SELECT is allowed.") from error
    finally:
        con.close()
    plain = lambda value: value.hex() if isinstance(value, bytes) else value
    return {"columns": columns, "rows": [[plain(v) for v in r] for r in rows[:limit]], "truncated": len(rows) > limit}


# --- numbers that open their rows ----------------------------------------------------

ROW_FILTERS = {"fit", "released", "check", "answer"}


def _lead_rows(con, filters: dict) -> list[dict]:
    found = checks.rank(con, limit=10**9)["leads"]
    if "fit" in filters:
        found = [r for r in found if r["fit"] == filters["fit"]]
    if "released" in filters:
        found = [r for r in found if (r["state"] == "released") == (filters["released"] == "yes")]
    if "check" in filters:
        current = checks.active_set(con)
        if filters["check"] not in {c["slug"] for c in (current or {}).get("checks", [])}:
            raise ValueError(f"'{filters['check']}' is not one of the current checks.")
        found = [r for r in found if current and (
            ((checks.answers(con, r["account_id"], current) or {}).get(filters["check"]) or {}).get("answer") == filters.get("answer"))]
    return found


def _people_rows(con, filters: dict, replied_only: bool) -> list[dict]:
    accounts = {r["account_id"]: r for r in _lead_rows(con, filters)}
    out = []
    rows = con.execute(
        "SELECT o.id, o.name, o.props, l.to_id account FROM object o JOIN link l ON l.from_id=o.id AND l.type='deal_account'"
        " WHERE o.type='deal' ORDER BY o.id"
    )
    for r in rows:
        replied = json.loads(r["props"]).get("replied")
        if r["account"] in accounts and replied in ("yes", "no") and (replied == "yes" or not replied_only):
            out.append({"deal_id": r["id"], "name": r["name"], "account_id": r["account"],
                        "company": accounts[r["account"]]["name"], "replied": replied})
    return out


def _company_rows(con, filters: dict, replied_only: bool) -> list[dict]:
    """The companies behind _people_rows, one row each: replied when anyone emailed there replied."""
    out: dict[int, dict] = {}
    for person in _people_rows(con, filters, False):
        row = out.setdefault(person["account_id"], {"account_id": person["account_id"], "company": person["company"],
                                                    "people": 0, "replied": "no"})
        row["people"] += 1
        if person["replied"] == "yes":
            row["replied"] = "yes"
    return [r for r in out.values() if r["replied"] == "yes" or not replied_only]


METRICS = {
    "leads": ("companies", lambda con, f: _lead_rows(con, f)),
    "emailed": ("people emailed", lambda con, f: _people_rows(con, f, False)),
    "replied": ("people who replied", lambda con, f: _people_rows(con, f, True)),
    "emailed_companies": ("companies emailed", lambda con, f: _company_rows(con, f, False)),
    "replied_companies": ("companies where someone replied", lambda con, f: _company_rows(con, f, True)),
}


def _parse(reference: str) -> tuple[str, dict]:
    name, _, filters = reference.partition("?")
    if name not in METRICS:
        raise ValueError(f"'{name}' is not a metric. Use one of: {', '.join(METRICS)}.")
    parsed = dict(parse_qsl(filters))
    for key in parsed:
        if key not in ROW_FILTERS:
            raise ValueError(f"'{key}' is not a filter. Use one of: {', '.join(sorted(ROW_FILTERS))}.")
    if "fit" in parsed and parsed["fit"] not in checks.FITS:
        raise ValueError(f"'{parsed['fit']}' is not a fit. Use one of: {', '.join(checks.FITS)}.")
    if "released" in parsed and parsed["released"] not in ("yes", "no"):
        raise ValueError("released is yes or no.")
    if ("check" in parsed) != ("answer" in parsed):
        raise ValueError("Give check and answer together.")
    if "answer" in parsed and parsed["answer"] not in checks.ANSWERS:
        raise ValueError(f"'{parsed['answer']}' is not an answer. Use one of: {', '.join(checks.ANSWERS)}.")
    return name, parsed


def counted(name: str, value: int, **filters) -> dict:
    """A metric whose count is already known, with the reference that opens its rows."""
    return {"value": value, "shown": str(value), "label": METRICS[name][0], "rows": checks.ref(name, **filters)}


def metric(con, name: str, **filters) -> dict:
    _, parsed = _parse(checks.ref(name, **filters))
    return counted(name, len(METRICS[name][1](con, parsed)), **filters)


def rate(con, numerator: str, denominator: str, **filters) -> dict:
    top, bottom = metric(con, numerator, **filters), metric(con, denominator, **filters)
    value = round(top["value"] / bottom["value"], 3) if bottom["value"] else None
    return {"value": value, "shown": f"{value:.1%}" if value is not None else "no data yet",
            "numerator": top["value"], "denominator": bottom["value"],
            "label": f"{top['label']} out of {bottom['label']}", "rows": top["rows"], "of_rows": bottom["rows"]}


def rows(con, reference: str, page: int = 1, per_page: int = 50) -> dict:
    """The rows a number was counted from, a page at a time."""
    name, parsed = _parse(reference)
    found = METRICS[name][1](con, parsed)
    start = (max(page, 1) - 1) * per_page
    return {"metric": reference, "label": METRICS[name][0], "total": len(found), "page": max(page, 1),
            "rows": found[start:start + per_page]}
