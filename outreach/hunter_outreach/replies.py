"""Reading replies with the owner. Each reply is sorted, with a quote from the reply itself.

A sort is kept as a quoted record in the event log, not as a fact for the pattern finder: it
restates whether the person replied, which would leak the outcome into the patterns.
"""

from __future__ import annotations

import json

from hunter import facts
from hunter.store import log

from . import find, sb

SORTS = {"interested": "interested", "not now": None, "no": "not_interested", "out of office": None}


def _words(conversation_id: str) -> tuple[str, str] | None:
    found = sb.rows("SELECT prospect_id, thread_json FROM conversations WHERE id=?", (conversation_id,))
    if not found:
        return None
    thread = json.loads(found[0]["thread_json"] or "[]")
    return found[0]["prospect_id"], "\n\n".join(m["content"] for m in thread if m.get("sender") == "prospect")


def _sorted(con) -> set[str]:
    return {json.loads(r["payload"])["conversation"] for r in con.execute("SELECT payload FROM event WHERE type='reply_sorted'")}


def waiting(con) -> int:
    """How many replies wait to be sorted, counted as pending lists them, with no limit: the one number the bell, the
    Needs you card and the Replies tab show."""
    done, n = _sorted(con), 0
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_reply'"):
        conversation = json.loads(row["payload"])["conversation"]
        if conversation not in done and _words(conversation):
            n += 1
    return n


def pending(con, limit: int = 10) -> list[dict]:
    done, out = _sorted(con), []
    people = {p["id"]: p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, c.name AS company FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    for row in con.execute("SELECT ts, payload FROM event WHERE type='outreach_reply' ORDER BY id"):
        payload = json.loads(row["payload"])
        if payload["conversation"] in done:
            continue
        words = _words(payload["conversation"])
        if not words:
            continue
        who = people.get(words[0], {})
        out.append({"conversation_id": payload["conversation"], "received": row["ts"], "company": who.get("company"),
                    "person": " ".join(filter(None, [who.get("first_name"), who.get("last_name")])) or None,
                    "text": words[1]})
        if len(out) >= limit:
            break
    return out


async def sort(con, conversation_id: str, sort: str, quote: str) -> dict:
    if sort not in SORTS:
        raise ValueError("Sort a reply as interested, not now, no or out of office.")
    words = _words(conversation_id)
    if not words or not con.execute("SELECT 1 FROM event WHERE type='outreach_reply' AND json_extract(payload, "
                                    "'$.conversation')=?", (conversation_id,)).fetchone():
        raise ValueError(f"No reply has id {conversation_id}.")
    if conversation_id in _sorted(con):
        raise ValueError("That reply is already sorted.")
    problem = facts.quote_problem(quote, words[1], "reply")
    if problem:
        raise ValueError(problem)
    prospect = words[0]
    log(con, "reply_sorted", "agent", target=f"prospect:{prospect}", conversation=conversation_id, sort=sort,
        quote=quote.strip())
    con.commit()
    if SORTS[sort]:
        st = await sb.state()
        await st.update_prospect_status(prospect, SORTS[sort])
        find.sync(con)
    return {"conversation_id": conversation_id, "sort": sort, "remaining": len(pending(con))}
