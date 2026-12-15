"""The owner's own material for a first plan: their website and the few sentences they wrote in chat.

Each page and the description are saved in the brain as owner records (`checks.save_owner_text`),
so a plan's pain and proof can quote them word for word. Nothing here sends anything or changes a plan.
"""

from __future__ import annotations

import asyncio
import json

from hunter import checks, facts
from hunter.store import log

from . import fit, pages, sb

SHOWN = 15_000


def sources(con) -> list[dict]:
    """Every owner record, newest first, with its text for quoting."""
    rows = con.execute("SELECT id, kind, payload, text FROM source_record WHERE source='owner' ORDER BY id DESC")
    return [{"source_id": r["id"], "kind": r["kind"], "url": json.loads(r["payload"]).get("url"),
             "text": (r["text"] or "")[:SHOWN]} for r in rows]


def text(con, source_id, kind: str) -> str | None:
    """The whole text of one owner record of this kind, or None when there is none."""
    try:
        record = int(source_id)
    except (TypeError, ValueError):
        return None
    row = con.execute("SELECT text FROM source_record WHERE id=? AND source='owner' AND kind=?",
                      (record, kind)).fetchone()
    return (row["text"] or "") if row else None


async def read_own_site(con, domain: str = "", description: str = "", *, http=None, sleep=asyncio.sleep) -> dict:
    """Read the owner's site with the polite website reader, and save its pages and the description."""
    domain = sb.normalize_domain(str(domain or ""))
    description = str(description or "").strip()
    if not domain and not description:
        raise ValueError("Give the owner's website, their description of who they sell to, or both.")
    if description and len(" ".join(description.split())) < facts.MIN_QUOTE:
        raise ValueError("The description is too short to quote. Ask for two or three sentences on who the owner "
                         "sells to.")
    saved, found, unreadable = [], [], ""
    if domain and not checks.own_site(domain):
        if not description:
            raise ValueError(f"{domain} is not a website of the owner's own, so it cannot be read.")
        unreadable = f"{domain} is not a website of the owner's own, so it was not read."  # the description is kept
    elif domain:
        try:
            async with (http or fit.client()) as web:
                found = await pages.read_site(domain, web, sleep=sleep)
        except pages.Unreadable as why:
            unreadable = f"{domain} could not be read: {why}."
        for page in found:
            if page["text"].strip():
                saved.append(checks.save_owner_text(con, "owner_page", page["text"], url=page["url"]))
    if description:
        saved.append(checks.save_owner_text(con, "owner_description", description))
    log(con, "owner_sources_saved", "chat", domain=domain, sources=saved, pages=len(found), unreadable=unreadable)
    con.commit()
    mine = {s["source_id"]: s for s in sources(con)}
    return {"sources": [mine[s] for s in dict.fromkeys(saved)], "unreadable": unreadable or None,
            "next": "Quote these word for word as evidence ({kind: owner_page or owner_description, source_id, "
                    "quote}) when you propose the plan with outreach_preview save_plan."}
