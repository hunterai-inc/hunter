"""Approving a batch. One preview covers every recipient, text and time in it, and only what it showed.

Each email's fingerprint is taken from the outreach records when the preview is made, and is
part of the preview's id. If any email changes before the yes, the run fails and nothing is approved.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from hunter import actions

from . import sb, settings

FIELDS = ("id", "to_email", "subject", "body", "send_at")


def fingerprint(item: dict) -> str:
    return hashlib.sha256(json.dumps({k: str(item.get(k) or "") for k in FIELDS}, sort_keys=True).encode()).hexdigest()[:16]


def drafts(item_ids=None) -> list[dict]:
    found = sb.rows("SELECT * FROM outbox WHERE status='pending_review' AND campaign_id LIKE 'hunter:%'"
                    " ORDER BY campaign_id, step")
    if not item_ids:
        return found
    by_id = {r["id"]: r for r in found}
    missing = [str(i) for i in item_ids if i not in by_id]
    if missing:
        raise ValueError(f"These are not drafts waiting for approval: {', '.join(missing)}.")
    return [by_id[i] for i in item_ids]


def approvals(con) -> dict[str, dict]:
    """Every approved email's fingerprint, sending address and preview, from the brain's event log."""
    out = {}
    for row in con.execute(
        "SELECT payload FROM event WHERE type='action' AND json_extract(payload, '$.action')='approve_emails'"
        " AND json_extract(payload, '$.error') IS NULL ORDER BY id"
    ):
        p = json.loads(row["payload"])
        for item, mark in (p.get("result") or {}).get("approved", {}).items():
            out[item] = {"fingerprint": mark, "from": p["inputs"]["from"], "preview_id": p["preview_id"]}
    return out


def _check(inputs: dict) -> list[dict]:
    ids = [i["id"] for i in inputs["items"]]
    found = {r["id"]: r for r in sb.rows(f"SELECT * FROM outbox WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
    for shown in inputs["items"]:
        row = found.get(shown["id"])
        if not row or row["status"] != "pending_review" or fingerprint(row) != shown["fingerprint"]:
            raise ValueError("An email changed after it was shown, or was already decided. Preview the batch again.")
    return [found[i] for i in ids]


def _describe(con, target_id, inputs):
    if not inputs.get("items"):
        raise ValueError("There are no drafts to approve.")
    if inputs.get("from") != (settings.current(con) or {}).get("address"):
        raise ValueError("The sending address changed after this batch was shown. Preview it again.")
    rows = _check(inputs)
    people, firsts = len({r["prospect_id"] for r in rows}), sum(r["step"] == 1 for r in rows)
    return "outreach:batch", (
        f"This approves {len(rows)} emails to {people} people: {firsts} first emails and {len(rows) - firsts} "
        f"follow-ups, exactly as shown. Hunter's sender sends each one from {inputs['from']}, no earlier than its "
        "time and only in the recipient's working hours on weekdays, after its six send checks pass. A reply, "
        "bounce or opt-out cancels that person's remaining follow-ups. Nothing else is sent."
    )


def _apply(con, target_id, inputs, actor):
    return {"approved": {r["id"]: fingerprint(r) for r in _check(inputs)}}


def _local(send_at: str, zone: ZoneInfo) -> str:
    when = datetime.fromisoformat(send_at).replace(tzinfo=timezone.utc).astimezone(zone)
    return when.strftime("%a %d %b %Y, %H:%M %Z") + ", or the recipient's next working hours after it"


def preview(con, item_ids=None) -> dict:
    s = settings.current(con)
    if not s:
        raise ValueError("Save the outreach settings first.")
    rows = drafts(item_ids)
    inputs = {"items": [{"id": r["id"], "fingerprint": fingerprint(r)} for r in rows], "from": s["address"]}
    shown = actions.preview(con, "approve_emails", 0, inputs)
    zone = ZoneInfo(s["timezone"])
    people = {p["id"]: p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, c.name AS company FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    reasons = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_draft'"):
        payload = json.loads(row["payload"])
        reasons[payload["target"]] = payload
    emails = []
    for r in rows:
        who, why = people.get(r["prospect_id"], {}), reasons.get(f"outbox:{r['id']}", {})
        emails.append({"id": r["id"], "step": r["step"], "to": r["to_email"],
                       "person": " ".join(filter(None, [who.get("first_name"), who.get("last_name")])) or None,
                       "company": who.get("company"), "subject": r["subject"], "body": r["body"],
                       "not_before": _local(r["send_at"], zone), "angle": why.get("angle"),
                       "sources": why.get("sources", [])})
    return {**shown, "emails": emails}


async def after_run(con, done: dict) -> dict:
    """Mark the approved emails approved in the outreach records. One decided or edited meanwhile is left as it is."""
    st = await sb.state()
    ids = list(done["approved"])
    now_rows = {r["id"]: r for r in sb.rows(f"SELECT * FROM outbox WHERE status='pending_review' AND id IN "
                                            f"({','.join('?' * len(ids))})", tuple(ids))}
    count, skipped = 0, []
    for item in ids:
        row = now_rows.get(item)
        if row and fingerprint(row) != done["approved"][item]:
            skipped.append({"id": item, "reason": "It changed after you approved it"})
            continue
        # Sellbird's own approval: it sets approved_by='you', which its sender requires, and only
        # acts on an email still waiting for review.
        changed = await st.approve_outbox(item) if row else 0
        if changed:
            count += changed
        else:
            now = sb.rows("SELECT status FROM outbox WHERE id=?", (item,))
            skipped.append({"id": item, "reason": f"It was already {now[0]['status'] if now else 'removed'}"})
    if skipped:
        nxt = (f"{len(skipped)} of the emails you approved were not marked approved; "
               "preview them again with outreach_preview approve_emails.")
    else:
        nxt = "The sender sends these at their times. If it is not started, preview start_sender."
    return {"approved": count, "skipped": skipped, "next": nxt}


ACTIONS = {"approve_emails": (_describe, _apply)}
HOOKS = {"approve_emails": after_run}
