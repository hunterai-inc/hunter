"""The six send checks. All must hold before any email goes; a failure, an error or a missing value holds it.

A hold leaves the email approved, to be tried again next cycle. A cancel stops it for good: the
person replied, bounced, opted out or is on do-not-contact, or the owner cancelled the company.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from hunter import checks, platforms

from . import batch, people, sb, settings, setup

STOPPED = {"replied", "interested", "not_interested", "opted_out", "meeting", "lost", "closed", "bounced"}
# Statuses Sellbird uses before anyone has replied: models/prospect.py line 34 ("new/contacted/..."),
# register.py line 23 (LIVE = new, queued), offer.py line 113 (new, queued, contacted).
SENDABLE_STATUSES = {"new", "queued", "contacted"}
# Stages for someone not yet talking: sellbird/deals.py line 17 STAGES; "new" is the column default (state.py line 570).
SENDABLE_STAGES = {"new"}
TALKING_STAGES = {"talking", "meeting_booked", "proposal", "won", "lost"}
FOLLOW_UP_DAYS = {2: 3, 3: 4}
READING_DAYS = 30


@dataclass
class Context:
    con: object
    st: object
    settings: dict
    approvals: dict
    now: datetime  # naive UTC, as Sellbird stores times
    sent_today: int = 0
    cap: int = 0
    gmail_ok: bool = False
    stops: dict | None = None  # one stops() reading, made again only after a new stop is logged


def _when(text: str) -> datetime:
    """A stored time as naive UTC, the one parser for outreach. An offset is converted, not dropped; a bare time is
    taken as UTC, as Sellbird stores times."""
    parsed = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed


def _local_day(now: datetime, zone: str) -> tuple[date, str]:
    local = now.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone))
    midnight = datetime.combine(local.date(), time(0), tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    return local.date(), midnight.replace(tzinfo=None).isoformat(timespec="seconds")


UNKNOWN_TODAY = ("SELECT COUNT(*) AS n FROM outbox WHERE kind='sequence' AND updated_at >= ? AND (status='sending' OR "
                 "(status='failed' AND error LIKE 'may have gone out%'))")


async def context(con, st, s: dict, now: datetime) -> Context:
    today, since = _local_day(now, s["timezone"])
    unknown = sb.rows(UNKNOWN_TODAY, (since,))  # an email that may have gone out counts toward the day's limit
    return Context(con=con, st=st, settings=s, approvals=batch.approvals(con), now=now,
                   sent_today=await st.count_outbox_sent_today(kind="sequence", since=since)
                   + (unknown[0]["n"] if unknown else 0),
                   cap=settings.daily_cap(s, today), gmail_ok=setup.connected(con, s))


async def approved(ctx: Context, item: dict) -> tuple[str, str]:
    """1. The text, recipient and time match the approved preview, and the email before it has gone."""
    if item.get("status") != "approved" or item.get("approved_by") not in batch.APPROVERS:
        return "hold", "It is not approved in the outreach records"
    mark = ctx.approvals.get(item["id"])
    if not mark:
        return "hold", "It was not approved"
    if batch.fingerprint(item) != mark["fingerprint"]:
        return "hold", "Its text, recipient or time changed after it was approved"
    if _when(item["send_at"]) > ctx.now:
        return "hold", "Its time has not come"
    if item["step"] > 1:
        before = sb.rows("SELECT status, sent_at FROM outbox WHERE campaign_id=? AND prospect_id=? AND step=?",
                         (item["campaign_id"], item["prospect_id"], item["step"] - 1))
        if not before or before[0]["status"] != "sent":
            return "hold", "The email before it has not been sent"
        gap = FOLLOW_UP_DAYS[item["step"]]
        if _when(before[0]["sent_at"]) + timedelta(days=gap) > ctx.now:
            return "hold", f"A follow-up waits {gap} days after the email before it"
    return "send", ""


async def person(ctx: Context, item: dict) -> tuple[str, str]:
    """2. The person has not replied, bounced, opted out or been put on do-not-contact."""
    p = await ctx.st.get_prospect(item["prospect_id"])
    if p is None:
        return "hold", "Its person is missing from the outreach records"
    if p.status in STOPPED or p.status == "accepted_offer":
        return "cancel", f"The person's status is {p.status.replace('_', ' ')}"
    stage_rows = sb.rows("SELECT stage FROM prospects WHERE id=?", (item["prospect_id"],))
    stage = (stage_rows[0]["stage"] if stage_rows else None) or "new"
    if stage in TALKING_STAGES:
        return "cancel", f"The person's stage is {stage}"
    if p.status not in SENDABLE_STATUSES or stage not in SENDABLE_STAGES:
        return "hold", f"The person's status is {p.status}, which Hunter does not send to"
    if p.email_status == "invalid":
        return "cancel", "The address bounced"
    suppressed = await ctx.st.is_suppressed(item["to_email"])
    if suppressed:
        return "cancel", f"The address is on do-not-contact ({suppressed})"
    if sb.do_not_contact_match(item["to_email"], ctx.settings["do_not_contact"]):
        return "cancel", "The address is on your do-not-contact list"
    ctx.stops = stops(ctx.con, ctx.stops)
    stopped = stop_reason(ctx.con, item["to_email"], ctx.stops)
    if stopped:
        return "cancel", stopped
    # a reply in another tool's results, even one imported after the yes, unless the approved preview named it
    elsewhere = replied_elsewhere(ctx.stops, item["to_email"], (ctx.approvals.get(item["id"]) or {}).get("include"))
    if elsewhere:
        return "cancel", replied_reason(elsewhere)
    # every stop above reads the address the email goes to, so a stop is never missed because the address differs
    if (p.email or "").lower() != str(item["to_email"]).lower():
        return "hold", "The address no longer matches the person's"
    found = ctx.con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.prospect')=?"
                            " ORDER BY id DESC LIMIT 1", (item["prospect_id"],)).fetchone()
    if not found:
        return "hold", "Hunter has no record of finding this person"
    latest = json.loads(found["payload"])
    if not latest.get("sendable"):
        return "hold", latest.get("reason") or "The address is not safe to email"
    # the source comes from the latest find: the prospect's own source can be stale
    ok, why = people.address_ok(p.email, p.email_status, latest.get("source"))
    return ("send", "") if ok else ("hold", why)


def canonical(value) -> str:
    """An address, or a domain, in the one form both sides of a stop are matched in: trimmed and lowercase, the +tag
    of an address dropped, trailing dots and a leading www. taken off the domain, and the domain in its ASCII (IDNA)
    form, so a stop stored in one form stops a send in another. A domain IDNA cannot encode is kept as written."""
    text = str(value or "").strip().lower()
    local, at, host = text.rpartition("@")
    host = host.strip().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    return f"{local.split('+', 1)[0]}@{host}" if at else host


STOP_EVENTS = ("do_not_contact_added", "address_bounced", "campaign_exported", "campaign_export_failed")


def _table(entries) -> dict:
    """{"address": {canonical: reason}, "domain": [(value, reason)]}, the first reason kept for each address."""
    table: dict = {"address": {}, "domain": []}
    for value, reason in entries:
        if "@" in str(value):
            table["address"].setdefault(canonical(value), reason)
        elif str(value).strip():
            table["domain"].append((str(value), reason))
    return table


def _own(con) -> dict:
    """Hunter's own stops, read fresh every time, never cached: the outreach records' do-not-contact list (opt-outs
    and bounces read from Hunter's inbox, and imported ones), every person whose status or stage stops email (a reply
    to Hunter's own email included), and the owner's own list. All in canonical form, as imported stops are, so an
    opt-out from ana@ also stops ana+tag@ under another person row."""
    entries = [(r["value"], f"The address is on do-not-contact ({r['reason']})")
               for r in sb.rows("SELECT value, reason FROM suppressions")]
    for r in sb.rows("SELECT email, status, stage, email_status FROM prospects WHERE email IS NOT NULL AND email != ''"):
        status, stage = str(r["status"] or ""), str(r["stage"] or "")
        if status in STOPPED or status == "accepted_offer":
            entries.append((r["email"], f"The same address {status.replace('_', ' ')} as another person in the "
                                        "outreach records"))
        elif stage in TALKING_STAGES:
            entries.append((r["email"], f"The same address is at stage {stage} as another person"))
        elif r["email_status"] == "invalid":
            entries.append((r["email"], "The address bounced in the outreach records"))
    owner = (settings.current(con) or {}).get("do_not_contact") or []
    entries += [(value, "The address is on your do-not-contact list") for value in owner]
    return _table(entries)


def _replied(con) -> dict:
    """{canonical address: the imported history row} for everyone who replied in another tool's results."""
    out: dict = {}
    for h in platforms.history(con):
        if h["replied"]:
            for part in re.split(r"[,;]", str(h["email"])):  # a cell holding several addresses names each of them
                if "@" in part:
                    out.setdefault(canonical(part), h)
    return out


def _mark(con) -> tuple:
    events = con.execute(f"SELECT MAX(id) FROM event WHERE type IN ({','.join('?' * len(STOP_EVENTS))})",
                         STOP_EVENTS).fetchone()[0]
    imports = tuple(con.execute("SELECT COUNT(*), MAX(id), MAX(imported_at) FROM source_record WHERE kind='outbound'")
                    .fetchone())
    return (events, imports)


def stops(con, cached: dict | None = None) -> dict:
    """Every stop, read once: Hunter's own (read fresh every call), and those from imports and exports
    (platforms.blocked, platforms.exported and imported replies). A cached reading of the imports is used again only
    while no stop event and no import has been logged since it was made, so a stop logged mid-cycle is never missed."""
    mark = _mark(con)
    if cached is not None and cached["mark"] == mark:
        return {**cached, "own": _own(con)}
    blocked = sorted(platforms.blocked(con).items(), key=lambda kv: kv[1]["reason"] != "opted_out")  # opt-out first
    exported = platforms.exported(con)
    return {"mark": mark, "imported": dict(blocked), "own": _own(con), "replied": _replied(con),
            "blocked": _table((v, f"The address {platforms.why(e)}") for v, e in blocked),
            "exported": _table((v, f"The address was exported to {platforms.TOOL_NAMES.get(f[0]['tool'], f[0]['tool'])}"
                                   f" for plan {f[0]['plan']}") for v, f in exported.items())}


def stop_reason(con, email: str, read: dict | None = None) -> str:
    """Why Hunter must never email this address; "" when nothing stops it. The one matcher for every stop, used by
    check 2, the approval and export previews, and the sender's imported-stops pass.

    Hunter's own stops (the outreach records' do-not-contact list, a person who replied, opted out or bounced, and the
    owner's list), an opt-out or bounce found in an import (platforms.blocked), and an address Hunter exported to
    another tool, which then sends to it under its own rules. Both sides are compared in canonical form, so the same
    mailbox matches with any +tag, www., trailing dot or international domain; a domain entry covers its subdomains,
    as Sellbird's matcher decides. read is a stops() reading, to read the log once. Replies found in another tool's
    results are a separate stop the owner can override: see replied_elsewhere.
    """
    read = read if read is not None else stops(con)
    address = canonical(email)
    for kind in ("own", "blocked", "exported"):
        table = read[kind]
        if address in table["address"]:
            return table["address"][address]
        for value, reason in table["domain"]:
            if sb.do_not_contact_match(address, [value]):
                return reason
    return ""


def replied_elsewhere(read: dict, email: str, include=()) -> dict | None:
    """The imported row showing this address replied in another tool's results, unless the owner named the address
    in include on the preview they approved. Compared in canonical form on both sides."""
    address = canonical(email)
    if address in {canonical(e) for e in include or ()}:
        return None
    return read["replied"].get(address)


def replied_reason(h: dict) -> str:
    return f"They replied in {platforms.TOOL_NAMES.get(h['source'], h['source'])}'s results ({h['campaign']})"


async def timing(ctx: Context, item: dict) -> tuple[str, str]:
    """3. Inside the recipient's working hours on a weekday, and under the day's limit and ramp."""
    p = await ctx.st.get_prospect(item["prospect_id"])
    company = await ctx.st.get_company(p.company_id) if p and p.company_id else None
    zone = sb.zone_for(location=(company.location if company else "") or "") or ctx.settings["timezone"]
    window = sb.SendWindowConfig(start=ctx.settings["hours_start"], end=ctx.settings["hours_end"], weekdays_only=True)
    if not sb.in_window(ctx.now, zone, window):
        return "hold", f"It is outside working hours in {zone}"
    if ctx.sent_today >= ctx.cap:
        return "hold", f"Today's limit of {ctx.cap} emails is reached"
    return "send", ""


async def fit_ok(ctx: Context, item: dict) -> tuple[str, str]:
    """4. The company still passes the send rule, from a recent reading, and Sellbird's pre-send check passes."""
    p = await ctx.st.get_prospect(item["prospect_id"])
    verdict, reason = checks.gate(ctx.con, p.company_id if p else "")
    if verdict == "cancel":
        return "cancel", reason
    if verdict != "send":
        return "hold", reason
    account = checks.account_for_company(ctx.con, p.company_id)
    if checks.lead_state(ctx.con, account) != "released":
        row = ctx.con.execute("SELECT ts FROM event WHERE type='lead_checked' AND json_extract(payload, '$.target')=?"
                              " ORDER BY id DESC LIMIT 1", (f"account:{account}",)).fetchone()
        if not row or ctx.now - datetime.strptime(row["ts"], "%Y-%m-%dT%H:%M:%SZ") > timedelta(days=READING_DAYS):
            return "hold", f"Its fit reading is older than {READING_DAYS} days; check the company again"
    check = sb.pre_send_check(item["to_email"], item["subject"], item["body"], prospect=None, kind="sequence",
                              postal_address=ctx.settings["postal_address"],
                              do_not_contact=ctx.settings["do_not_contact"])
    return ("send", "") if check.ok else ("hold", "Sellbird's pre-send check: " + "; ".join(check.reasons))


async def footer(ctx: Context, item: dict) -> tuple[str, str]:
    """5. The email carries the opt-out line and the postal address."""
    body = str(item["body"])
    if ctx.settings["opt_out_line"] not in body:
        return "hold", "It lacks the opt-out line"
    if ctx.settings["postal_address"] not in body:
        return "hold", "It lacks the postal address"
    return "send", ""


async def mailbox(ctx: Context, item: dict) -> tuple[str, str]:
    """6. Gmail is connected, as the same address the owner approved, and the sending domain is ready."""
    if (ctx.approvals.get(item["id"]) or {}).get("from") != ctx.settings["address"]:
        return "hold", "It was approved for another sending address"
    if not ctx.gmail_ok:
        return "hold", "The mailbox is not connected as the approved address"
    ready, why = setup.domain_ready(ctx.con, ctx.settings, ctx.now)
    return ("send", "") if ready else ("hold", why)


CHECKS = (approved, person, timing, fit_ok, footer, mailbox)


async def check_all(ctx: Context, item: dict) -> tuple[str, str]:
    for number, check in enumerate(CHECKS, 1):
        try:
            verdict, reason = await check(ctx, item)
        except Exception as error:  # an error never sends
            return "hold", f"Send check {number} could not run ({type(error).__name__}), so the email waits"
        if verdict != "send":
            return verdict, reason
    return "send", ""
