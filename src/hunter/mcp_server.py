"""The MCP server: question-shaped tools over the local revenue ontology.

Every tool reads or writes only the local workspace. None calls a model, the network or a CRM.
"""

from __future__ import annotations

import csv
import functools
import sqlite3
from contextlib import closing

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import analyze, ingest, query, report, sample, sellbird, store
from . import facts as fact_store

server = MCPServer(
    "hunter",
    instructions=(
        "Hunter is a local model of a business's revenue: accounts, deals, conversations, and what buyers said, "
        "each fact with a quote. The person you are helping is probably not technical: never ask them to open a "
        "terminal, run a command or edit a file. Start with hunter_status and follow its 'next' line. "
        "Take every count from these tools, never from your own arithmetic, and give counts with their "
        "denominators. Repeat a result's label when you report it: strong, preliminary, no clear difference or "
        "insufficient data. A pattern is a difference in counts, not a cause. Before hunter_sellbird_brief with "
        "action apply, show the person the previewed text and get a clear yes."
    ),
)


ORDINARY = (sqlite3.Error, OSError, TypeError, KeyError, IndexError, csv.Error)


def plain_errors(fn):
    """Turn a failure into a sentence the person can read. The client is shown only a ToolError's message."""

    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as error:  # raised on purpose, with a message written for the person
            raise ToolError(str(error)) from error
        except ORDINARY as error:
            raise ToolError(f"Hunter could not finish that ({type(error).__name__}: {error}).") from error

    return run


def tool(fn):
    return server.tool()(plain_errors(fn))


@tool
def hunter_status() -> dict:
    """What is loaded: object counts, deals by outcome, where the data came from, and gaps to fix. Start here."""
    with closing(store.connect()) as con:
        return query.status(con)


@tool
def hunter_ontology() -> dict:
    """The object, link and fact types Hunter knows, with what each one means."""
    return store.ontology()


@tool
def hunter_import(path: str, kind: str = "") -> dict:
    """Import a CSV export, or a folder of CSV exports and conversation files (.md, .txt).

    Safe to repeat: unchanged rows are skipped. Set kind to deal, account or contact only when a
    single CSV cannot be recognised on its own.
    """
    with closing(store.connect()) as con:
        return ingest.import_path(con, path, kind or None)


@tool
def hunter_search(text: str = "", type: str = "", limit: int = 20) -> list[dict]:
    """Find accounts, contacts, deals or interactions by name or any property value."""
    with closing(store.connect()) as con:
        return query.search(con, text, type, limit)


@tool
def hunter_get(object_id: int) -> dict:
    """One object in full: each property with the record it came from, its links, and its facts with quotes."""
    with closing(store.connect()) as con:
        return query.get(con, object_id)


@tool
def hunter_win_loss(dimension: str = "", goal: str = "won") -> dict:
    """Counts for a goal, overall or grouped by one dimension such as industry or objection.

    goal is won (default), meeting or replied. In the result, 'won' counts the deals where the goal happened
    and 'lost' those where it did not; 'positive' and 'negative' give the words to use. Call it with no
    dimension first to see which dimensions exist.
    """
    with closing(store.connect()) as con:
        return analyze.win_loss(con, dimension or None, goal=goal)


@tool
def hunter_find_patterns(min_deals: int = 5, goal: str = "won") -> dict:
    """Everything that separates deals where a goal happened from deals where it did not.

    goal is won (default: who buys), meeting (who books a meeting) or replied (who writes back; needs
    outreach results such as Sellbird's). Each pattern has counts, denominators and a label.
    """
    with closing(store.connect()) as con:
        return analyze.patterns(con, min_deals, goal)


@tool
def hunter_next_conversation() -> dict:
    """The next unread conversation: its text, what it is about, the fact types, and the vocabulary already in use."""
    with closing(store.connect()) as con:
        return fact_store.next_conversation(con)


@tool
def hunter_record_facts(interaction_id: int, facts: list[dict]) -> dict:
    """Record what a conversation said. Each fact is {"type", "value", "quote"}.

    The quote must be copied word for word from the conversation, or the fact is refused. Reuse a value
    from the vocabulary when one fits. Send an empty list when the conversation holds nothing to record.
    """
    with closing(store.connect()) as con:
        return fact_store.record(con, interaction_id, facts)


@tool
def hunter_report() -> dict:
    """Write the win/loss report (HTML and text) into the workspace and return both paths and the text."""
    with closing(store.connect()) as con:
        return report.write(con)


@tool
def hunter_sql(query: str, limit: int = 200) -> dict:
    """Run one read-only SELECT for questions the other tools do not cover.

    Tables: object(id, type, key, name, props JSON), link(type, from_id, to_id),
    fact(object_id, predicate, value, status, quote), source_record, event.
    """
    from . import query as queries

    return queries.sql(query, limit)


@tool
def hunter_add_records(kind: str, records: list[dict], source: str) -> dict:
    """Add records you pulled from a connector the person has plugged in, such as a CRM.

    kind is deal, account or contact. source names where they came from, such as hubspot. Send at most 200
    records per call, with the source's own field names and each record's own id. The result gives the running
    total Hunter holds for that source: compare it with the source's own count before going on.
    """
    with closing(store.connect()) as con:
        return ingest.import_records(con, kind, records, source)


@tool
def hunter_connect_sellbird(path: str = "") -> dict:
    """Read Sellbird's data on this computer into Hunter: companies, people, replies and signals.

    Read-only: nothing in Sellbird changes. Safe to repeat; call it again to pick up new replies. Leave path
    empty to look in the usual place, or give the folder that holds data/sellbird.db.
    """
    with closing(store.connect()) as con:
        return sellbird.sync(con, path or None)


@tool
def hunter_sellbird_brief(action: str = "preview", preview_id: str = "", path: str = "") -> dict:
    """Hand what Hunter learned to Sellbird, as one section in the knowledge file its agents read.

    preview returns the exact text and a preview_id, and changes nothing: show the text to the person.
    apply writes it, and only with the preview_id of the text they approved. remove takes the section out.
    """
    with closing(store.connect()) as con:
        return sellbird.brief(con, action, preview_id, path or None)


@tool
def hunter_demo(action: str = "start") -> dict:
    """Show Hunter on an invented company. start switches to the demo; stop returns to the person's own data.

    While the demo is on, Hunter refuses real imports, Sellbird and the brief, so the two never mix.
    """
    if action not in ("start", "stop"):
        raise ValueError("action must be start or stop.")
    return sample.start_demo() if action == "start" else sample.stop_demo()


@tool
def hunter_review_fact(fact_id: int, verdict: str) -> dict:
    """Confirm or reject one fact when the person says it is right or wrong. verdict is confirmed or rejected.

    A rejected fact stays in the record and is never counted. Fact ids are listed by hunter_get.
    """
    with closing(store.connect()) as con:
        fact_store.review(con, fact_id, verdict)
    return {"fact_id": fact_id, "status": verdict}


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
