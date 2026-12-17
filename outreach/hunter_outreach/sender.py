"""The background sender's work, one cycle at a time. It has no model and makes no new decision.

A cycle reads the inbox first, so a reply, bounce or opt-out cancels follow-ups before any send,
then sends the approved emails whose time has come, each only after its six send checks pass.
A follow-up also waits until its thread is read and holds no message from anyone but the
owner, so a reply that never came through the inbox still stops it. If the inbox went unread for
over six days, sending pauses itself until the owner has looked.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import random
import re
from contextlib import closing
from datetime import datetime, timedelta, timezone

from hunter import actions, checks, store
from hunter.store import log

from . import batch, find, mailbox, plan, sb, sendcheck, settings

PAUSED = "sending_paused"   # Sellbird's own kill-switch setting
ERRORS = "gmail_errors"
PROVIDER_NAMES = {"gmail": "gmail", "microsoft": "microsoft", "smtp": "smtp"}
NOT_CONNECTED = "The mailbox is not connected, or its sign-in was lost. Connect it again in the dashboard's Setup."
GUARD_ERRORS = "gtm_guard_errors"
MAX_PER_CYCLE = 8
GAP_SECONDS = (4.0, 15.0)
ERRORS_TO_PAUSE = 3
BOUNCE_RATE = 0.05
BOUNCES_AFTER = 10
INBOX_READ_AT = "hunter_inbox_read_at"   # when the inbox was last read in full, naive UTC
INBOX_GAP = timedelta(days=6)
INBOX_GAP_REASON = ("Hunter could not read your inbox for over 6 days, so it may have missed replies. "
                    "Check your inbox, then resume.")
ADDRESS = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+")
UNSUBSCRIBE_TOKEN = re.compile(r"\bunsubscribe\s+([0-9a-f]{20})\b", re.I)
UNSUBSCRIBE_KEY = "outreach_unsubscribe_key"   # a random secret in the workspace's database; it never leaves it


def unsubscribe_token(con, item_id) -> str:
    """An opaque token for one email's unsubscribe link: an HMAC of its outbox id under the workspace's secret. It
    names no one, and only this workspace can tell which email it belongs to."""
    key = store.secret(con, UNSUBSCRIBE_KEY)
    return hmac.new(key.encode(), f"outbox:{item_id}".encode(), hashlib.sha256).hexdigest()[:20]


def unsubscribe_header(con, s: dict, item_id) -> tuple[str, str]:
    return ("List-Unsubscribe", f"<mailto:{s['address']}?subject=unsubscribe%20{unsubscribe_token(con, item_id)}>")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ours(item: dict | None) -> bool:
    return bool(item) and str(item.get("campaign_id") or "").startswith("hunter:")


async def pause(con, st, reason: str, actor: str = "hunter") -> None:
    await st.set_setting(PAUSED, reason)
    log(con, "outreach_paused", actor, reason=reason)
    con.commit()


async def _error(con, st, what: str) -> bool:
    count = int(await st.increment_setting(ERRORS))
    log(con, "gmail_error", "hunter", what=what, count=count)
    con.commit()
    if count >= ERRORS_TO_PAUSE and not await st.get_setting(PAUSED):  # never overwrite the reason it is already paused
        await pause(con, st, f"The mailbox failed {count} times in a row ({what}). Sending paused itself.")
        return True
    return False


async def _inbox_gap(con, st, now: datetime) -> None:
    """Pause sending when the last full inbox read is over six days old: replies may have been missed."""
    last = await st.get_setting(INBOX_READ_AT)
    if not last:
        return  # never read yet: nothing has been sent that a reply could answer
    try:
        gap = now - datetime.fromisoformat(str(last)).replace(tzinfo=None)
    except ValueError:
        gap = INBOX_GAP + timedelta(seconds=1)  # an unreadable time is treated as a gap
    if gap <= INBOX_GAP:
        return
    paused = await st.get_setting(PAUSED)
    if not paused:
        await pause(con, st, INBOX_GAP_REASON)
    elif INBOX_GAP_REASON not in paused:  # keep the owner's reason, and add the one that matters more now
        await pause(con, st, f"{INBOX_GAP_REASON} It was already paused: {paused}")


async def cycle(*, gmail=None, now: datetime | None = None, clock=None, sleep=asyncio.sleep, rng=None) -> dict:
    """One cycle. `now` fixes the cycle's time; `clock` gives the time at each send (the real clock by default)."""
    clock = clock or ((lambda: now) if now else _utcnow)
    now, rng = now or clock(), rng or random.Random()
    with closing(store.connect()) as con:
        try:  # old page text is cleared every cycle, set up or not, paused or not, and never stops one
            checks.expire_pages(con)
            con.commit()
        except Exception as error:
            log(con, "outreach_cycle_error", "hunter", error=f"expire_pages: {type(error).__name__}: {error}")
            con.commit()
        s = settings.current(con)
        if not s:
            return {"skipped": "Outreach is not set up"}
        st = await sb.state()
        await _inbox_gap(con, st, now)
        paused = await st.get_setting(PAUSED)
        gmail = gmail or mailbox.provider(con, s)
        if gmail is None or not gmail.is_configured():
            if not paused:
                await pause(con, st, NOT_CONNECTED)
            return {"paused": paused or "The mailbox is not connected"}
        try:
            # The inbox is read even while paused: an opt-out must not be missed, and Gmail only looks back 7 days.
            inbox = await read_inbox(con, st, gmail, s, clock())
            await imported_stops(con, st)
            if not await _guarded(con, st, now):  # the plan's guardrails could not run: nothing is sent
                return {"inbox": inbox, "sent": 0, "guard": "error"}
            paused = await st.get_setting(PAUSED)
            if paused:
                return {"inbox": inbox, "paused": paused}
            if "error" in inbox:  # replies and opt-outs are unread: nothing is sent until they are
                return {"inbox": inbox, "sent": 0}
            sent = await send_due(con, st, gmail, s, now, sleep, rng, clock)
            find.sync(con)
        except Exception as error:  # fail closed: whatever broke, nothing more is sent this cycle
            log(con, "outreach_cycle_error", "hunter", error=f"{type(error).__name__}: {error}")
            con.commit()
            return {"error": type(error).__name__}
        return {"inbox": inbox, **sent}


async def _guarded(con, st, now: datetime) -> bool:
    """Run the plan's guardrails. False when they failed; three failures in a row pause sending."""
    try:
        await plan.guard(con, st, now)
    except Exception as error:
        con.rollback()
        count = int(await st.increment_setting(GUARD_ERRORS))
        log(con, "gtm_guard_error", "hunter", error=f"{type(error).__name__}: {error}", count=count)
        con.commit()
        if count >= ERRORS_TO_PAUSE and not await st.get_setting(PAUSED):
            await pause(con, st, f"The plan's guardrails failed {count} times in a row ({type(error).__name__}). "
                                 "Sending paused itself.")
        return False
    await st.set_setting(GUARD_ERRORS, "0")
    return True


HUNTER_ROWS = "campaign_id LIKE 'hunter:%' AND status IN ('sent', 'sending', 'failed')"  # a failed one may have gone out


def _thread_rows(message) -> list[dict]:
    """Hunter's emails this message belongs to, by thread or by the message it answers."""
    found = []
    if message.thread_ref:
        found += sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS} AND thread_ref=?", (message.thread_ref,))
    if message.in_reply_to:
        found += sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS} AND message_id=?", (message.in_reply_to,))
    return found


async def read_inbox(con, st, gmail, s: dict, now: datetime | None = None) -> dict:
    try:
        messages = await gmail.get_replies()
    except Exception as error:  # a failed read sends nothing new and is tried again next cycle
        await _error(con, st, f"reading the inbox, {type(error).__name__}")
        return {"error": type(error).__name__}
    await st.set_setting(ERRORS, "0")
    counts = {"replies": 0, "opt_outs": 0, "bounces": 0}
    for message in messages:
        if await st.is_reply_processed(message.provider_id):
            continue
        if message.is_bounce:
            item = await _bounced_item(st, message)
            if item:
                await bounce(con, st, item)
                counts["bounces"] += 1
                await st.mark_reply_processed(message.provider_id)
            continue
        token = UNSUBSCRIBE_TOKEN.search(str(message.subject or ""))
        if token:  # the unsubscribe link: matched by its token, whoever sends it (a shared inbox, a forward)
            opted = await _unsubscribe_link(con, st, s, message, token.group(1).lower())
            counts["opt_outs"] += opted
            await st.mark_reply_processed(message.provider_id)
            continue
        p = await st.get_prospect_by_email(message.from_email)
        sent = sb.rows(f"SELECT * FROM outbox WHERE prospect_id=? AND {HUNTER_ROWS} ORDER BY step", (p.id,)) if p else []
        if not sent:  # not from the person: perhaps a colleague answering in the thread Hunter started
            thread = _thread_rows(message)
            p = await st.get_prospect(thread[0]["prospect_id"]) if thread else None
            sent = sb.rows(f"SELECT * FROM outbox WHERE prospect_id=? AND {HUNTER_ROWS} ORDER BY step", (p.id,)) if p else []
        if not sent:
            if _plain_unsubscribe(message.subject):  # an older link, without a token, from another address
                counts["opt_outs"] += await _unsubscribe_by_domain(con, st, s, message)
                await st.mark_reply_processed(message.provider_id)
            continue  # not a thread Hunter started
        opted = await reply(con, st, p, sent, message, s)
        counts["replies"] += 1
        counts["opt_outs"] += int(opted)
        await st.mark_reply_processed(message.provider_id)
    gmail.confirm_read()
    await st.set_setting(INBOX_READ_AT, (now or _utcnow()).isoformat(timespec="seconds"))
    return counts


def _plain_unsubscribe(subject) -> bool:
    return " ".join(str(subject or "").split()).lower() == "unsubscribe"


def _unmatched(con, message) -> None:
    log(con, "outreach_unsubscribe_unmatched", "hunter", **{"from": (message.from_email or "").strip().lower(),
                                                            "subject": " ".join(str(message.subject or "").split())[:200]})
    con.commit()


async def _opt_out_rows(con, st, s: dict, rows: list[dict], message, rule: str) -> int:
    """Opt out each person these emails went to, by the address each link was for. The number of people."""
    people = 0
    for pid in dict.fromkeys(r["prospect_id"] for r in rows):
        p = await st.get_prospect(pid)
        if not p:
            continue
        sent = sb.rows(f"SELECT * FROM outbox WHERE prospect_id=? AND {HUNTER_ROWS} ORDER BY step", (pid,))
        if sent:
            people += int(await reply(con, st, p, sent, message, s, unsubscribe=rule))
    return people


async def _unsubscribe_link(con, st, s: dict, message, token: str) -> int:
    """The unsubscribe link's message: the email whose token it carries, found by its token, not its sender."""
    for row in sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS}"):
        if hmac.compare_digest(unsubscribe_token(con, row["id"]), token):
            return await _opt_out_rows(con, st, s, [row], message, "unsubscribe_link")
    _unmatched(con, message)
    return 0


async def _unsubscribe_by_domain(con, st, s: dict, message) -> int:
    """A plain "unsubscribe" from an address Hunter never emailed, as an older link without a token sends. Not sure
    whom it is for, so every person Hunter emailed at the sender's domain is opted out. None: it is shown in status."""
    from . import sendcheck

    domain = sendcheck.canonical(message.from_email).rpartition("@")[2]
    rows = [r for r in sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS}")
            if domain and sendcheck.canonical(r["to_email"]).rpartition("@")[2] == domain]
    if not rows:
        _unmatched(con, message)
        return 0
    return await _opt_out_rows(con, st, s, rows, message, "unsubscribe_domain")


async def _bounced_item(st, message) -> dict | None:
    """The email a bounce is about: by the message it answers, then its thread, then a whole address it names."""
    if message.in_reply_to:
        item = await st.find_outbox_by_message_id(message.in_reply_to)
        if _ours(item) and item["status"] in ("sent", "sending", "failed"):
            return item
    if message.thread_ref:
        found = sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS} AND thread_ref=? ORDER BY step DESC",
                        (message.thread_ref,))
        if found:
            return found[0]
    named = {a.lower() for a in ADDRESS.findall(message.body or "")}  # whole addresses only: never part of one
    for item in sb.rows(f"SELECT * FROM outbox WHERE {HUNTER_ROWS} ORDER BY created_at DESC LIMIT 500"):
        if item["to_email"].lower() in named:
            return item
    return None


async def bounce(con, st, item: dict) -> None:
    pid, email = item["prospect_id"], item["to_email"]
    await st.update_prospect_email(pid, email, "invalid")
    await st.update_prospect_status(pid, "bounced")
    await st.add_suppression("address", email, "bounced", "bounce")
    cancelled = await st.cancel_pending_outbox_for_prospect(pid, reason="bounced")
    bounces, total = int(await st.increment_setting("bounce_count")), await st.count_outbox_sent()
    log(con, "outreach_bounce", "hunter", target=f"prospect:{pid}", cancelled=cancelled)
    con.commit()
    if total >= BOUNCES_AFTER and bounces / total > BOUNCE_RATE:
        await pause(con, st, f"{bounces} of {total} emails bounced, more than {BOUNCE_RATE:.0%}. Sending paused itself; "
                             "check the addresses before resuming.")


async def imported_stops(con, st) -> dict:
    """Stops found in other tools' exports. Each opt-out or bounce goes on the outreach records' do-not-contact list
    (Sellbird's suppression list, which check 2 reads), and Hunter's approved emails to an address any stop covers,
    or that replied in another tool's results without the owner naming it on the approval, are cancelled, each only
    while it is still approved."""
    added = cancelled = 0
    read = sendcheck.stops(con)  # the log is read once in the cycle, for every address and every approved email
    for address, entry in read["imported"].items():
        if "@" in address:
            added += await st.add_suppression("address", address, entry["reason"], f"import:{entry['source']}")
    approvals = batch.approvals(con)
    for row in sb.rows("SELECT id, to_email FROM outbox WHERE status='approved' AND campaign_id LIKE 'hunter:%'"):
        reason = sendcheck.stop_reason(con, row["to_email"], read)
        if not reason:  # a reply in another tool's results, imported after the yes, unless the approval named it
            h = sendcheck.replied_elsewhere(read, row["to_email"], (approvals.get(row["id"]) or {}).get("include"))
            reason = sendcheck.replied_reason(h) if h else ""
        if reason and await sb.cancel_approved(st, row["id"], reason):
            actions.record_decision(con, "cancel_email", f"outbox:{row['id']}", reason=reason)
            cancelled += 1
    con.commit()
    return {"suppressed": added, "cancelled": cancelled}


async def reply(con, st, p, sent: list[dict], message, s: dict, unsubscribe: str = "") -> bool:
    """Cancel the person's follow-ups at once, record the reply, and keep an opt-out off for good. True for an opt-out.

    Their words are read as Sellbird's handler reads them: the whole message minus every line we sent them.
    unsubscribe names the rule when the message is the unsubscribe link's, which is an opt-out whatever it says.
    """
    body = message.body or ""
    ours = sb.OurText([*[i["body"] or "" for i in sb.rows("SELECT body FROM outbox WHERE prospect_id=?", (p.id,))],
                       *await st.get_footer_history(), s["postal_address"], s["opt_out_line"],
                       sb.DEFAULT_OPT_OUT_LINE])
    their_text = ours.remove(body)
    stripped = sb.strip_quoted_reply(body) or body
    text = ours.remove(stripped).strip() or stripped.strip()
    opted = ({"rule": unsubscribe, "matched": "unsubscribe"} if unsubscribe else
             sb.opt_out_reason(their_text, text) or _subject_opt_out(message.subject, sent))
    sender_address = (message.from_email or "").strip().lower()
    other = bool(sender_address) and sender_address != (p.email or "").lower()
    cancelled = await st.cancel_pending_outbox_for_prospect(p.id, reason="opted_out" if opted else "replied")
    if opted:
        await st.update_prospect_status(p.id, "opted_out")
        await st.add_suppression("address", p.email, "opted_out", "reply")
        if other and "@" in sender_address:
            await st.add_suppression("address", sender_address, "opted_out", "reply")
    elif p.status != "opted_out":
        await st.update_prospect_status(p.id, "replied")
    thread = [sb.Message(sender="hunter", content=f"{i['subject']}\n\n{i['body']}") for i in sent]
    thread.append(sb.Message(sender="prospect", content=text or body[:5000]))
    conversation = await st.add_conversation(sb.Conversation(
        id="", prospect_id=p.id, campaign_id=sent[0]["campaign_id"], channel="email", thread=thread,
        status="replied", intent="not_interested" if opted else ""))
    extra = {"rule": opted["rule"], "matched": opted["matched"]} if opted else {}
    if other:
        extra["from"] = sender_address
    log(con, "outreach_opt_out" if opted else "outreach_reply", "hunter", target=f"prospect:{p.id}",
        conversation=conversation, cancelled=cancelled, **extra)
    con.commit()
    return bool(opted)


def _subject_opt_out(subject: str | None, sent: list[dict]) -> dict | None:
    """An opt-out in the subject alone, such as the List-Unsubscribe mailto's "unsubscribe". Our own subject is not read."""
    words = " ".join(str(subject or "").split())
    if words.lower() == "unsubscribe":
        return {"rule": "subject", "matched": "unsubscribe"}
    bare = re.sub(r"^((re|fwd?|aw|sv|antw)\s*:\s*)+", "", words, flags=re.I).strip().lower()
    if not bare or bare in {" ".join(str(i["subject"] or "").split()).lower() for i in sent}:
        return None
    found = sb.opt_out_reason(words, words)
    return {"rule": "subject", "matched": found["matched"]} if found else None


async def _thread_hold(con, st, gmail, s: dict, item: dict, first: dict) -> str:
    """Why a follow-up waits after reading its thread, or "" when only the owner has written in it.

    Replies are found by reading the inbox, which misses one archived before a cycle read it, or one
    over a week old. The thread holds it either way. A reply found here cancels the follow-ups.
    """
    if not (first.get("thread_ref") or first.get("message_id")):
        return "Hunter has no thread for the first email, so it cannot check for a reply"
    try:
        senders = await mailbox.thread_senders(gmail, first, item["to_email"])
    except Exception as error:  # an unread thread may hold a reply: the follow-up waits
        return f"The thread could not be read ({type(error).__name__}), so the follow-up waits"
    owner = str(s["address"]).strip().lower()
    others = sorted({a for a in senders if a != owner})
    if not others:
        return ""
    pid = item["prospect_id"]
    cancelled = await st.cancel_pending_outbox_for_prospect(pid, reason="replied")
    p = await st.get_prospect(pid)
    if p and p.status in sendcheck.SENDABLE_STATUSES:
        await st.update_prospect_status(pid, "replied")
    # Only the senders were read, not the text: there is no conversation to sort, and no opt-out is assumed.
    log(con, "outreach_reply", "hunter", target=f"prospect:{pid}", conversation="", cancelled=cancelled,
        found="thread", **{"from": ", ".join(others)})
    con.commit()
    return "Someone replied in the thread, so no follow-up goes"


async def send_due(con, st, gmail, s: dict, now: datetime, sleep, rng, clock=None) -> dict:
    clock = clock or (lambda: now)
    due = [i for i in await st.get_outbox(status="approved", due_before=now.isoformat(timespec="seconds"), limit=500)
           if _ours(i)]
    due.sort(key=lambda i: (i["send_at"], i["step"]))
    ctx = await sendcheck.context(con, st, s, now)  # an error here propagates: cycle() sends nothing
    counts = {"sent": 0, "held": 0, "cancelled": 0}
    for item in due:
        target = f"outbox:{item['id']}"
        ctx.now = clock()  # the time of this send, for its window and its follow-up gap, not the cycle's start
        verdict, reason = await sendcheck.check_all(ctx, item)
        if verdict == "cancel":
            await st.update_outbox_item(item["id"], status="cancelled", error=reason)
            actions.record_decision(con, "cancel_email", target, reason=reason)
            counts["cancelled"] += 1
            continue
        if verdict != "send":
            actions.record_decision(con, "hold_email", target, reason=reason)
            counts["held"] += 1
            continue
        if counts["sent"] >= MAX_PER_CYCLE:
            break
        thread = {}
        if item["step"] > 1:
            first = sb.rows("SELECT message_id, thread_ref, sent_at FROM outbox WHERE campaign_id=? AND prospect_id=? AND step=1",
                            (item["campaign_id"], item["prospect_id"]))
            thread = first[0] if first else {}
            why = await _thread_hold(con, st, gmail, s, item, thread)
            if why:
                actions.record_decision(con, "hold_email", target, reason=why)
                counts["held"] += 1
                continue
        if await st.get_setting(PAUSED):  # paused from chat, or by Gmail, since the cycle began
            break
        try:  # the arm is checked again right before the claim: a pause or retire since the guard ran stops it
            live = plan.arm_is_live(con, target)
        except Exception as error:  # fail closed: this email is held and nothing more goes this cycle
            log(con, "gtm_guard_error", "hunter", error=f"arm check: {type(error).__name__}: {error}", count=0)
            con.commit()
            counts["held"] += 1
            break
        if not live:
            reason = "Its arm is no longer live in the plan"
            if await sb.cancel_approved(st, item["id"], reason):
                actions.record_decision(con, "cancel_email", target, reason=reason)
                counts["cancelled"] += 1
            continue
        if not await st.claim_outbox_item(item["id"]):
            continue
        try:
            result = await gmail.send_email(item["to_email"], item["subject"], item["body"],
                                            thread_ref=thread.get("thread_ref") or "",
                                            in_reply_to=thread.get("message_id") or "",
                                            headers=[unsubscribe_header(con, s, item["id"])])
        except Exception as error:  # it may have gone out: never sent again
            await st.update_outbox_item(item["id"], status="failed", error=f"may have gone out: {type(error).__name__}")
            log(con, "outreach_send_unknown", "hunter", target=target, error=f"{type(error).__name__}: {error}")
            con.commit()
            await pause(con, st, "The mailbox did not say whether an email went out. Sending paused itself; check the "
                                 "Sent folder, then resume.")
            break
        if not result.ok:
            await st.update_outbox_item(item["id"], status="failed", error=result.error or "The mailbox refused it")
            log(con, "outreach_send_failed", "hunter", target=target, error=result.error)
            con.commit()
            if await _error(con, st, "sending"):
                break
            continue
        await st.set_setting(ERRORS, "0")
        await st.update_outbox_item(item["id"], status="sent", sent_at=clock().isoformat(timespec="seconds"),
                                    message_id=result.message_id, thread_ref=result.thread_ref)
        p = await st.get_prospect(item["prospect_id"])
        if p and p.status in ("new", "queued"):
            await st.update_prospect_status(p.id, "contacted")
        await st.log_action("email_sent", "hunter", {"to": item["to_email"], "step": item["step"], "provider": PROVIDER_NAMES.get(getattr(gmail, "name", ""), "gmail")})
        log(con, "outreach_sent", "hunter", target=target, step=item["step"], prospect=item["prospect_id"],
            fingerprint=batch.fingerprint(item), preview=ctx.approvals[item["id"]]["preview_id"])
        con.commit()
        ctx.sent_today += 1
        counts["sent"] += 1
        await sleep(rng.uniform(*GAP_SECONDS))
    return counts


def _resume_describe(con, target_id, inputs):
    waiting = len(sb.rows("SELECT id FROM outbox WHERE status='approved' AND campaign_id LIKE 'hunter:%'"))
    if not waiting:
        return "outreach:sending", ("Sending resumes. No approved emails are waiting. Each email you approve later "
                                    "still passes the six send checks before it goes.")
    return "outreach:sending", (f"Sending resumes. {waiting} approved {'email is' if waiting == 1 else 'emails are'} "
                                f"waiting. {'It' if waiting == 1 else 'Each one'} still passes the six send checks "
                                "before it goes.")


def _resume_apply(con, target_id, inputs, actor):
    return {}


async def after_resume(con, done: dict) -> dict:
    st = await sb.state()
    await st.delete_setting(PAUSED)
    await st.set_setting(ERRORS, "0")
    log(con, "outreach_resumed", done.get("actor", "chat"))
    con.commit()
    return {"resumed": True}


ACTIONS = {"resume_outreach": (_resume_describe, _resume_apply)}
HOOKS = {"resume_outreach": after_resume}
