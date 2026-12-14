"""Facts: claims an agent reads out of a conversation, each with a checked quote.

Hunter never reads a conversation itself. The user's agent does, and hands back what it
found. A fact is stored only if its quote appears word for word in the source text.
"""

from __future__ import annotations

import json
import re

from .store import log, now, ontology

MIN_QUOTE = 12
QUOTE_MARKS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def _flat(text: str) -> str:
    """Lower-case, straight quote marks, single spaces: what the quote check compares."""
    return " ".join(text.lower().translate(QUOTE_MARKS).split())


def normalise_value(value) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(value).lower()))


def vocabulary(con) -> dict[str, list[str]]:
    """Values already in use for each fact type, most used first, so labels stay consistent."""
    out: dict[str, list[str]] = {}
    rows = con.execute(
        "SELECT predicate, value, COUNT(*) n FROM fact WHERE status != 'rejected'"
        " GROUP BY predicate, value ORDER BY n DESC, value"
    )
    for row in rows:
        out.setdefault(row["predicate"], []).append(row["value"])
    return out


def read_ids(con) -> set[int]:
    """Conversations that have been read, and have not changed since."""
    done: set[int] = set()
    rows = con.execute("SELECT type, payload FROM event WHERE type IN ('interaction_read', 'interaction_changed') ORDER BY id")
    for row in rows:
        interaction = json.loads(row["payload"])["interaction_id"]
        done.add(interaction) if row["type"] == "interaction_read" else done.discard(interaction)
    return done


def unread(con) -> list:
    done = read_ids(con)
    rows = con.execute("SELECT * FROM object WHERE type='interaction' ORDER BY id").fetchall()
    return [row for row in rows if row["id"] not in done]


def _about(con, interaction_id: int) -> int:
    """The object a conversation's facts belong to: its deal, else its account, else itself."""
    for link_type in ("interaction_deal", "interaction_account"):
        row = con.execute("SELECT to_id FROM link WHERE type=? AND from_id=?", (link_type, interaction_id)).fetchone()
        if row:
            return row["to_id"]
    return interaction_id


def _source(con, row) -> tuple[int, str]:
    src_id = json.loads(row["prop_source"])["file"]
    text = con.execute("SELECT text FROM source_record WHERE id=?", (src_id,)).fetchone()["text"]
    return src_id, text or ""


def next_conversation(con) -> dict:
    """The next unread conversation, with everything the agent needs to extract facts from it."""
    waiting = unread(con)
    if not waiting:
        return {"remaining": 0}
    row = waiting[0]
    target = con.execute("SELECT type, name FROM object WHERE id=?", (_about(con, row["id"]),)).fetchone()
    return {
        "interaction_id": row["id"],
        "name": row["name"],
        "about": None if target["type"] == "interaction" else {"type": target["type"], "name": target["name"]},
        "text": _source(con, row)[1],
        "fact_types": ontology()["facts"],
        "vocabulary": vocabulary(con),
        "remaining": len(waiting),
    }


def record(con, interaction_id: int, items: list[dict], actor: str = "agent") -> dict:
    """Store the facts an agent extracted. Each needs a type, a value and a word-for-word quote."""
    row = con.execute("SELECT * FROM object WHERE id=? AND type='interaction'", (interaction_id,)).fetchone()
    if not row:
        raise ValueError(f"No conversation has id {interaction_id}.")
    src_id, text = _source(con, row)
    text, target, types = _flat(text), _about(con, interaction_id), ontology()["facts"]
    saved, refused = [], []
    for item in items:
        kind, value, quote = str(item.get("type", "")), normalise_value(item.get("value", "")), str(item.get("quote", "")).strip()
        reason = None
        if kind not in types:
            reason = f"'{kind}' is not a fact type. Use one of: {', '.join(types)}."
        elif not value:
            reason = "The value is empty."
        elif len(quote) < MIN_QUOTE:
            reason = f"The quote must be at least {MIN_QUOTE} characters, copied from the conversation."
        elif _flat(quote) not in text:
            reason = "The quote does not appear word for word in the conversation."
        if reason:
            refused.append({**item, "reason": reason})
            continue
        con.execute(
            "INSERT OR IGNORE INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (target, kind, value, "extracted", src_id, quote, now(), actor),
        )
        saved.append({"type": kind, "value": value})
    if saved or not items:  # a conversation whose facts were all refused comes back for another try
        log(con, "interaction_read", actor, interaction_id=interaction_id, saved=len(saved), refused=len(refused))
    con.commit()
    return {"saved": saved, "refused": refused, "vocabulary": vocabulary(con), "remaining": len(unread(con))}


def review(con, fact_id: int, verdict: str, actor: str = "human") -> None:
    """A person confirms or rejects a fact. Rejected facts are kept and never counted."""
    if verdict not in ("confirmed", "rejected"):
        raise ValueError("The verdict must be confirmed or rejected.")
    if not con.execute("SELECT 1 FROM fact WHERE id=?", (fact_id,)).fetchone():
        raise ValueError(f"No fact has id {fact_id}.")
    con.execute("UPDATE fact SET status=? WHERE id=?", (verdict, fact_id))
    log(con, "fact_reviewed", actor, fact_id=fact_id, verdict=verdict)
    con.commit()
