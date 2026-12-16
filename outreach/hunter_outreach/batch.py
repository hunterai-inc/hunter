"""Approving a batch. One preview covers every recipient, text and time in it, and only what it showed.

Each email's fingerprint is taken from the outreach records when the preview is made, and is
part of the preview's id. If any email changes before the yes, the run fails and nothing is approved.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from hunter import actions, platforms

from . import sb, settings

FIELDS = ("id", "to_email", "subject", "body", "send_at")
# Who approved an email, in the outreach records. Chat's yes is the owner's ('you', Sellbird's own mark). A
# dashboard pane may be driven by the owner or by Claude, so its approvals are marked as the pane's, never as 'you'.
PANE_ACTOR = "dashboard (pane)"
# The dashboard view inside Claude: a click there reaches Hunter as an app-only tool call, which a host that follows
# MCP Apps never lets the model make. Hunter still cannot prove who clicked, so it is not 'you' either.
APP_ACTOR = "dashboard (in Claude)"
DASHBOARD_ACTORS = (PANE_ACTOR, APP_ACTOR)
APPROVERS = ("you", *DASHBOARD_ACTORS)


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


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
            out[item] = {"fingerprint": mark, "from": p["inputs"]["from"], "preview_id": p["preview_id"],
                         "include": p["inputs"].get("include") or []}
    return out


def _check(inputs: dict) -> list[dict]:
    ids = [i["id"] for i in inputs["items"]]
    found = {r["id"]: r for r in sb.rows(f"SELECT * FROM outbox WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
    for shown in inputs["items"]:
        row = found.get(shown["id"])
        if not row or row["status"] != "pending_review" or fingerprint(row) != shown["fingerprint"]:
            raise ValueError("An email changed after it was shown, or was already decided. Preview the batch again.")
    return [found[i] for i in ids]


def _check_split(con, inputs: dict) -> dict | None:
    """Under a plan: the allocation and every email's arm are still what the preview showed. Returns the version."""
    from . import plan

    v = plan.current(con)
    if not v and "allocation" not in inputs:
        return None
    if not v or "allocation" not in inputs:
        raise ValueError("The plan changed after this batch was shown. Preview it again.")
    still = plan.open_allocation(con, create=False)
    if not still or still["allocation"] != inputs["allocation"]:
        raise ValueError("The batch's split changed after it was shown. Preview it again.")
    drafted, live = plan.drafted_arms(con), {a["id"] for a in plan.live(con, v)}
    for shown in inputs["items"]:
        arm = (drafted.get(f"outbox:{shown['id']}") or {}).get("arm")
        if arm != shown.get("arm") or arm not in live:
            raise ValueError("An email's arm changed after it was shown, or is no longer live. Preview the batch again.")
    return v


def _split(con, v: dict, inputs: dict, rows: list[dict]) -> list[dict]:
    from . import plan

    allocation = plan.open_allocation(con, create=False)
    arm_of = {i["id"]: i["arm"] for i in inputs["items"]}
    got = plan.counts(con, v)
    return [{**a, "first_emails": sum(r["step"] == 1 and arm_of[r["id"]] == a["arm"] for r in rows),
             "counts": {k: got[a["arm"]][k] for k in ("sent", "counted", "interested", "replied", "opted_out", "bounced")}}
            for a in plan.split_view(con, v, allocation)]


def _describe(con, target_id, inputs):
    if not inputs.get("items"):
        raise ValueError("There are no drafts to approve.")
    if inputs.get("from") != (settings.current(con) or {}).get("address"):
        raise ValueError("The sending address changed after this batch was shown. Preview it again.")
    v = _check_split(con, inputs)
    rows = _check(inputs)
    people, firsts = len({r["prospect_id"] for r in rows}), sum(r["step"] == 1 for r in rows)
    split = ""
    if v:
        split = " It also approves this split: " + "; ".join(
            f"{a['name']}: paused, no first emails" if a["status"] != "live" else
            f"{a['name']}: {plural(a['first_emails'], 'first email', 'first emails')} ({a['slots']} planned, "
            f"{a['share']:.0%})"
            for a in _split(con, v, inputs, rows)) + "."
    kinds = [plural(n, one, many) for n, one, many in ((firsts, "first email", "first emails"),
                                                        (len(rows) - firsts, "follow-up", "follow-ups")) if n]
    return "outreach:batch", (
        f"This approves {plural(len(rows), 'email', 'emails')} to {plural(people, 'person', 'people')}: "
        f"{' and '.join(kinds)}, exactly as shown.{split} Hunter's sender sends each one from {inputs['from']}, no "
        "earlier than its time and only in the recipient's working hours on weekdays, after its six send checks pass. "
        "A reply, bounce or opt-out cancels that person's remaining follow-ups. Nothing else is sent."
    )


def _apply(con, target_id, inputs, actor):
    return {"approved": {r["id"]: fingerprint(r) for r in _check(inputs)}}


def _local(send_at: str, zone: ZoneInfo, step: int = 1, now: datetime | None = None) -> str:
    """An email's earliest send in the owner's zone. A time already passed reads as the dashboard's table says it: the
    email goes once approved (a follow-up after the email before it), with the time it had."""
    at = datetime.fromisoformat(send_at).replace(tzinfo=timezone.utc)
    stamp = at.astimezone(zone).strftime("%a %d %b %Y, %H:%M %Z")
    if at <= (now or datetime.now(timezone.utc)):
        after = " and after the email before it" if int(step or 1) > 1 else ""
        return f"As soon as approved{after}, in the recipient's working hours (its earliest time, {stamp}, has passed)"
    return stamp + ", or the recipient's next working hours after it"


def _plan_inputs(con, v: dict, rows: list[dict], inputs: dict) -> None:
    """Bind the open allocation and each email's arm into the preview. Drafts on arms no longer live are refused."""
    from . import plan

    allocation = plan.open_allocation(con, create=False)
    if not allocation:
        raise ValueError("No batch is open under the plan. Draft from outreach_draft_context, which opens it.")
    drafted, live = plan.drafted_arms(con), {a["id"] for a in plan.live(con, v)}
    stale = [r for r in rows if (drafted.get(f"outbox:{r['id']}") or {}).get("arm") not in live]
    if stale:
        raise ValueError(f"{len({r['prospect_id'] for r in stale})} people's drafts are on arms that are no longer "
                         "live, or were drafted without the plan. Draft them again (outreach_draft_context, then "
                         "outreach_save_drafts).")
    inputs["allocation"] = allocation["allocation"]
    for item in inputs["items"]:
        item["arm"] = drafted[f"outbox:{item['id']}"]["arm"]


def _no_arms(con, rows: list[dict]) -> None:
    """With no plan approved, a draft made on an arm is refused: the plan it was drafted under is gone."""
    from . import plan

    drafted = plan.drafted_arms(con)
    stale = [r for r in rows if f"outbox:{r['id']}" in drafted]
    if stale:
        raise ValueError("These drafts cannot be approved:\n- " + "\n- ".join(
            f"Email {r['id']} to {r['to_email']}: it was drafted under a plan that is no longer approved; draft it "
            "again." for r in stale))


def left_out(con, rows: list[dict], include=()) -> tuple[list[dict], list[dict]]:
    """(drafts kept, people left out with the reason). Left out: an address any stop covers (sendcheck.stop_reason,
    the one matcher), which no one can override; and someone who replied in another tool's results, unless the
    owner named their address in include."""
    from . import sendcheck

    read = sendcheck.stops(con)
    keep, left = [], {}
    for r in rows:
        email = str(r["to_email"]).strip().lower()
        why = sendcheck.stop_reason(con, email, read)
        h = None if why else sendcheck.replied_elsewhere(read, email, include)
        if h:
            why = sendcheck.replied_reason(h) + ". Name them in include to approve these emails anyway"
        if why:
            left.setdefault(email, why)
        else:
            keep.append(r)
    return keep, [{"to": email, "reason": why} for email, why in left.items()]


def contacted_canonical(con) -> dict[str, list[dict]]:
    """platforms.contacted, keyed by the canonical address, so another tool's contact shows under any form of it."""
    from . import sendcheck

    out: dict[str, list[dict]] = {}
    for email, touches in platforms.contacted(con).items():
        out.setdefault(sendcheck.canonical(email), []).extend(touches)
    return out


def preview(con, item_ids=None, include=(), origin: str | None = None) -> dict:
    """The batch preview. `origin` names the dashboard that made it (actions.preview binds it); chat gives none."""
    from . import plan

    s = settings.current(con)
    if not s:
        raise ValueError("Save the outreach settings first.")
    rows, left = left_out(con, drafts(item_ids), include)
    if left and not rows:
        raise ValueError("There are no drafts to approve. Left out:\n- " + "\n- ".join(f"{x['to']}: {x['reason']}" for x in left))
    inputs = {"items": [{"id": r["id"], "fingerprint": fingerprint(r)} for r in rows], "from": s["address"]}
    from . import sendcheck

    named = {sendcheck.canonical(e) for e in include or ()}
    overridden = sorted(named & {sendcheck.canonical(r["to_email"]) for r in rows})
    if overridden:  # bound to the preview: the sender lets an imported reply pass only for these addresses
        inputs["include"] = overridden
    v = plan.current(con)
    if v and rows:
        _plan_inputs(con, v, rows, inputs)
    elif rows:
        _no_arms(con, rows)
    shown = actions.preview(con, "approve_emails", 0, inputs, origin=origin)
    zone = ZoneInfo(s["timezone"])
    people = {p["id"]: p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, c.name AS company FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    reasons = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_draft'"):
        payload = json.loads(row["payload"])
        reasons[payload["target"]] = payload
    bound = {i["id"]: i.get("arm") for i in inputs["items"]}  # what is shown is what is bound
    elsewhere = contacted_canonical(con)
    emails = []
    for r in rows:
        who, why = people.get(r["prospect_id"], {}), reasons.get(f"outbox:{r['id']}", {})
        emails.append({"id": r["id"], "step": r["step"], "to": r["to_email"],
                       "person": " ".join(filter(None, [who.get("first_name"), who.get("last_name")])) or None,
                       "company": who.get("company"), "subject": r["subject"], "body": r["body"],
                       "not_before": _local(r["send_at"], zone, r["step"]), "angle": why.get("angle"),
                       "sources": why.get("sources", []), "arm": bound.get(r["id"]),
                       "also_contacted": elsewhere.get(sendcheck.canonical(r["to_email"]), [])})
    if v and rows:
        emails.sort(key=lambda e: (e["arm"] or "", e["id"]))
        return {**shown, "emails": emails, "left_out": left, "split": _split(con, v, inputs, rows), "caveat": plan.CAVEAT}
    return {**shown, "emails": emails, "left_out": left}


async def _approve(st, item_id: str, actor) -> int:
    """Mark one email approved, only while it still waits for review. Chat's approval is Sellbird's own
    (approved_by='you'); a dashboard's is marked with the dashboard's own actor, in the same single update."""
    if actor not in DASHBOARD_ACTORS:
        return await st.approve_outbox(item_id)
    async with st._connect() as db:
        cursor = await db.execute(
            "UPDATE outbox SET status='approved', approved_by=?, error='', updated_at=? WHERE id=? AND "
            "status='pending_review'",
            (actor, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), item_id))
        await db.commit()
        return cursor.rowcount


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
        changed = await _approve(st, item, done.get("actor")) if row else 0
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


def owner_skipped(n: int) -> str:
    """The owner's words for emails a yes did not approve: no tool or action names."""
    return (f"{n} of the emails you approved {'was' if n == 1 else 'were'} not approved: "
            f"{'it' if n == 1 else 'they'} changed or {'was' if n == 1 else 'were'} already decided. Select "
            f"{'it' if n == 1 else 'them'} on Sequences and approve again.")


ACTIONS = {"approve_emails": (_describe, _apply)}
HOOKS = {"approve_emails": after_run}
