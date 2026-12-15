"""The six send checks. All must hold before any email goes; a failure, an error or a missing value holds it.

A hold leaves the email approved, to be tried again next cycle. A cancel stops it for good: the
person replied, bounced, opted out or is on do-not-contact, or the owner cancelled the company.
"""

from __future__ import annotations

import json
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


def _when(text: str) -> datetime:
    return datetime.fromisoformat(str(text).replace("Z", "")).replace(tzinfo=None)


def _local_day(now: datetime, zone: str) -> tuple[date, str]:
    local = now.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone))
    midnight = datetime.combine(local.date(), time(0), tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)
    return local.date(), midnight.replace(tzinfo=None).isoformat(timespec="seconds")


async def context(con, st, s: dict, now: datetime) -> Context:
    today, since = _local_day(now, s["timezone"])
    return Context(con=con, st=st, settings=s, approvals=batch.approvals(con), now=now,
                   sent_today=await st.count_outbox_sent_today(kind="sequence", since=since),
                   cap=settings.daily_cap(s, today), gmail_ok=setup.connected(s))


async def approved(ctx: Context, item: dict) -> tuple[str, str]:
    """1. The text, recipient and time match the approved preview, and the email before it has gone."""
    if item.get("status") != "approved" or item.get("approved_by") != "you":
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
    stopped = stop_reason(ctx.con, item["to_email"])
    if stopped:
        return "cancel", stopped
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


def _plain(value) -> str:
    """A stored address or domain as the matcher reads it: trimmed, lowercase, the +tag of an address dropped."""
    text = str(value or "").strip().lower()
    local, at, host = text.rpartition("@")
    return f"{local.split('+', 1)[0]}@{host}" if at else text


def _same(address: str, value: str) -> bool:
    """Whether a stored stop covers this address. Sellbird's matcher decides, but it rewrites an address (www. and a
    trailing dot dropped, an international domain made ASCII) and gives "" for a local part with a character such as
    & or é, so an exact repeat of what was stopped is also matched by its plain form."""
    return bool(sb.do_not_contact_match(address, [str(value)])) or _plain(value) == _plain(address)


def stop_reason(con, email: str) -> str:
    """Why another tool's results, or an export, stop Hunter emailing this address; "" when nothing does.

    An opt-out or bounce found in an import (platforms.blocked), or an address Hunter exported to another tool,
    which then sends to it under its own rules: Hunter never sends to it too. An address, with or without a +tag,
    matches the same mailbox with any +tag, and a domain covers its subdomains: Sellbird's own matcher decides.
    """
    address = str(email or "").strip().lower()
    for value, entry in sorted(platforms.blocked(con).items(), key=lambda kv: kv[1]["reason"] != "opted_out"):
        if _same(address, value):  # an opt-out is tried before a bounce
            return f"The address {platforms.why(entry)}"
    for value, found in platforms.exported(con).items():
        if _same(address, value):
            return f"The address was exported to {platforms.TOOL_NAMES.get(found[0]['tool'], found[0]['tool'])} for plan {found[0]['plan']}"
    return ""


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
        return "hold", "Gmail is not connected as the approved address"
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
