import json
import sqlite3
from datetime import datetime, timedelta

import pytest
from conftest import NOW, StandInGmail, inbound, item, no_sleep, second_sendable, sendable

from hunter import actions, checks
from hunter_outreach import keychain, sb, sender


def statuses():
    return {r["step"]: r["status"] for r in sb.rows("SELECT step, status FROM outbox ORDER BY step")}


def events(con, type_):
    return con.execute("SELECT COUNT(*) FROM event WHERE type=?", (type_,)).fetchone()[0]


async def test_a_due_approved_email_is_sent_exactly_as_approved_with_a_way_to_opt_out(con):
    _, ids = await sendable(con)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert out["sent"] == 1 and statuses() == {1: "sent", 2: "approved", 3: "approved"}
    approved = sb.rows("SELECT body FROM outbox WHERE id=?", (ids[0],))[0]["body"]
    assert gmail.sent[0]["body"] == approved and gmail.sent[0]["to"] == "ana@lakeview.example"
    token = sender.unsubscribe_token(con, ids[0])
    assert ("List-Unsubscribe", f"<mailto:sam@owner.example?subject=unsubscribe%20{token}>") in gmail.sent[0]["headers"]
    assert sb.rows("SELECT status FROM prospects")[0]["status"] == "contacted"
    assert events(con, "outreach_sent") == 1 and gmail.confirmed == 1


async def test_a_follow_up_goes_only_after_its_gap_in_the_same_thread(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert len(gmail.sent) == 1
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)  # Thursday, 10:00 in Denver
    assert len(gmail.sent) == 2
    assert gmail.sent[1]["in_reply_to"] == "<m1@mail.example>" and gmail.sent[1]["thread_ref"] == "t1"


async def test_nothing_is_sent_overnight_to_catch_up_and_it_goes_in_the_next_window(con):
    await sendable(con)
    gmail = StandInGmail()
    night = NOW.replace(hour=9)  # 02:00 in Denver
    assert (await sender.cycle(gmail=gmail, now=night, sleep=no_sleep))["sent"] == 0
    assert (await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep))["sent"] == 1


async def test_a_reply_cancels_the_remaining_follow_ups_and_reaches_the_brain(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Thanks Sam, tell me more about the evening cover.\n\n> Hi Ana,")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    assert sb.rows("SELECT status FROM prospects")[0]["status"] == "replied"
    assert events(con, "outreach_reply") == 1
    thread = con.execute("SELECT COUNT(*) FROM object WHERE type='interaction'").fetchone()[0]
    assert thread == 1  # the reply is a conversation in the brain, for Claude to read


async def test_an_opt_out_cancels_follow_ups_and_keeps_the_address_off_for_good(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Please remove me from your list.")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert statuses()[2] == "cancelled" and await st.is_suppressed("ana@lakeview.example")
    assert sb.rows("SELECT status FROM prospects")[0]["status"] == "opted_out" and events(con, "outreach_opt_out") == 1


async def test_a_bounce_cancels_follow_ups_and_marks_the_address_invalid(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("mailer-daemon@googlemail.com", "Address not found: ana@lakeview.example",
                           subject="Delivery Status Notification (Failure)", in_reply_to="<m1@mail.example>", bounce=True)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert statuses()[2] == "cancelled" and events(con, "outreach_bounce") == 1
    assert sb.rows("SELECT email_status FROM prospects")[0]["email_status"] == "invalid"


async def test_the_inbox_read_again_handles_each_reply_once_and_ignores_strangers(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Interesting, send me prices."),
                   inbound("stranger@else.example", "Please remove me.", provider_id="r2")]
    for hours in (1, 2, 3):
        await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=hours), sleep=no_sleep)
    assert events(con, "outreach_reply") == 1 and events(con, "outreach_opt_out") == 0
    assert len(sb.rows("SELECT id FROM conversations")) == 1


async def test_repeated_gmail_errors_pause_sending_with_the_reason(con):
    await sendable(con)
    gmail = StandInGmail(fail="read")
    for minute in range(3):
        await sender.cycle(gmail=gmail, now=NOW + timedelta(minutes=minute), sleep=no_sleep)
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(minutes=4), sleep=no_sleep)
    assert out["paused"].startswith("The mailbox failed 3 times in a row (") and gmail.sent == []
    assert "Gmail" not in out["paused"]


async def test_a_send_with_an_unknown_outcome_is_never_sent_again_and_pauses_sending(con):
    await sendable(con)
    out = await sender.cycle(gmail=StandInGmail(fail="raise"), now=NOW, sleep=no_sleep)
    assert statuses()[1] == "failed" and events(con, "outreach_send_unknown") == 1
    st = await sb.state()
    assert await st.get_setting(sender.PAUSED) == ("The mailbox did not say whether an email went out. Sending paused "
                                                   "itself; check the Sent folder, then resume.")
    await st.delete_setting(sender.PAUSED)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW + timedelta(minutes=1), sleep=no_sleep)
    assert gmail.sent == []


async def test_too_many_bounces_pause_sending(con, monkeypatch):
    _, ids = await sendable(con)
    st = await sb.state()

    async def ten():
        return 10

    monkeypatch.setattr(st, "count_outbox_sent", ten)
    await sender.bounce(con, st, sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0])
    assert "bounced" in await st.get_setting(sender.PAUSED)


async def test_a_paused_sender_sends_nothing_until_resumed_through_a_preview(con):
    await sendable(con)
    st = await sb.state()
    await sender.pause(con, st, "Paused by you", actor="chat")
    gmail = StandInGmail()
    assert (await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep))["paused"] == "Paused by you"
    shown = actions.preview(con, "resume_outreach", 0, {})
    assert "3 approved emails are waiting" in shown["will_happen"]
    done = actions.run(con, shown["preview_id"], "test")
    await sender.after_resume(con, done)
    assert (await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep))["sent"] == 1


async def test_a_lost_gmail_sign_in_pauses_sending_and_holds_everything(con):
    await sendable(con)
    keychain.forget("gmail-token:sam@owner.example")
    out = await sender.cycle(now=NOW, sleep=no_sleep)
    assert out["paused"] == "The mailbox is not connected" and statuses()[1] == "approved"


async def test_every_hold_is_logged_once_with_its_reason(con):
    await sendable(con)
    gmail = StandInGmail()
    night = NOW.replace(hour=9)
    for minute in range(3):
        await sender.cycle(gmail=gmail, now=night + timedelta(minutes=minute), sleep=no_sleep)
    holds = con.execute("SELECT COUNT(*) FROM event WHERE type='action' AND json_extract(payload, '$.action')='hold_email'"
                        " AND json_extract(payload, '$.target') LIKE 'outbox:%'").fetchone()[0]
    assert holds == 3  # one per email, not one per cycle


async def test_a_failing_send_check_context_sends_nothing_and_is_logged(con, monkeypatch):
    from hunter_outreach import sendcheck

    await sendable(con)

    async def broken(*args, **kwargs):
        raise RuntimeError("context failed")

    monkeypatch.setattr(sendcheck, "context", broken)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and "error" in out and statuses() == {1: "approved", 2: "approved", 3: "approved"}
    assert events(con, "outreach_cycle_error") == 1


async def test_a_failing_send_check_sends_nothing_and_is_logged(con, monkeypatch):
    from hunter_outreach import sendcheck

    await sendable(con)

    async def broken(ctx, item):
        raise RuntimeError("check failed")

    monkeypatch.setattr(sendcheck, "check_all", broken)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and "error" in out and statuses()[1] == "approved"


async def test_an_opt_out_is_read_while_paused_and_holds_after_resume(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    st = await sb.state()
    await sender.pause(con, st, "Paused by you", actor="chat")
    gmail.inbox = [inbound("ana@lakeview.example", "Please remove me from your list.")]
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=9), sleep=no_sleep)
    # nine days without a read also adds the inbox-gap reason, keeping the owner's own
    assert out["paused"].endswith("It was already paused: Paused by you") and len(gmail.sent) == 1
    assert out["paused"].startswith(sender.INBOX_GAP_REASON)
    assert await st.is_suppressed("ana@lakeview.example") and statuses()[2] == "cancelled"
    await sender.after_resume(con, {})
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=10), sleep=no_sleep)
    assert len(gmail.sent) == 1


async def test_a_failed_read_while_paused_sends_nothing(con):
    await sendable(con)
    st = await sb.state()
    await sender.pause(con, st, "Paused by you", actor="chat")
    gmail = StandInGmail(fail="read")
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert out["paused"] == "Paused by you" and gmail.sent == []


async def test_an_opt_out_below_an_outlook_header_block_is_still_an_opt_out(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    body = ("Hi Sam,\n\nFrom: Sam Rivera <sam@owner.example>\nSent: Monday, December 14, 2026 10:00 AM\n"
            "To: Ana Avery\nSubject: Phone bookings at Lakeview\n\nplease remove me\n")
    gmail.inbox = [inbound("ana@lakeview.example", body)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") and events(con, "outreach_opt_out") == 1


async def test_a_colleagues_reply_in_the_thread_cancels_the_follow_ups(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("office@lakeview.example", "Ana is away, please call us instead.",
                           in_reply_to="<m1@mail.example>")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    payload = con.execute("SELECT payload FROM event WHERE type='outreach_reply'").fetchone()[0]
    assert "office@lakeview.example" in payload


async def test_a_colleagues_opt_out_suppresses_both_addresses(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("office@lakeview.example", "Please stop emailing us.", in_reply_to="<m1@mail.example>")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") and await st.is_suppressed("office@lakeview.example")
    assert statuses()[2] == "cancelled"


async def test_a_reply_to_an_email_left_failed_still_cancels_the_follow_ups(con):
    await sendable(con)
    await sender.cycle(gmail=StandInGmail(fail="raise"), now=NOW, sleep=no_sleep)
    assert statuses()[1] == "failed"
    gmail = StandInGmail(inbox=[inbound("ana@lakeview.example", "Yes, tell me more please.")])
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert statuses() == {1: "failed", 2: "cancelled", 3: "cancelled"} and events(con, "outreach_reply") == 1


async def test_a_cycle_clears_the_text_of_pages_read_more_than_90_days_ago(con):
    account, _ = await sendable(con)
    checks.save_page(con, account, "https://lakeview.example/old", "An old page.", fetched_at="2026-01-01T00:00:00Z")
    checks.save_page(con, account, "https://lakeview.example/new", "A fresh page.")
    con.commit()
    await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    texts = {p["url"]: p["text"] for p in checks.pages(con, account) if p["url"].endswith(("/old", "/new"))}
    assert texts == {"https://lakeview.example/old": "", "https://lakeview.example/new": "A fresh page."}


def holds(con, target):
    return [json.loads(r[0])["details"]["reason"] for r in con.execute(
        "SELECT payload FROM event WHERE type='action' AND json_extract(payload, '$.action')='hold_email'"
        " AND json_extract(payload, '$.target')=?", (target,))]


async def test_a_cycle_whose_old_page_clearing_fails_still_sends(con, monkeypatch):
    await sendable(con)

    def broken(con):
        raise RuntimeError("expire failed")

    monkeypatch.setattr(checks, "expire_pages", broken)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert out["sent"] == 1 and events(con, "outreach_cycle_error") == 1


async def test_a_paused_cycle_still_clears_an_old_page(con):
    account, _ = await sendable(con)
    checks.save_page(con, account, "https://lakeview.example/old", "An old page.", fetched_at="2026-01-01T00:00:00Z")
    con.commit()
    st = await sb.state()
    await sender.pause(con, st, "Paused by you", actor="chat")
    out = await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    assert out["paused"] == "Paused by you"
    assert {p["url"]: p["text"] for p in checks.pages(con, account)}["https://lakeview.example/old"] == ""


# C1: a follow-up reads its thread first, so a reply that never came through the inbox still stops it.

async def test_a_follow_up_whose_thread_holds_an_archived_reply_is_not_sent(con):
    _, ids = await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.threads["t1"].append("ana@lakeview.example")  # she replied, and the reply was archived before a cycle read it
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert len(gmail.sent) == 1 and out["sent"] == 0
    assert any("replied in the thread" in r for r in holds(con, f"outbox:{ids[1]}"))
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    assert sb.rows("SELECT status FROM prospects")[0]["status"] == "replied"
    payload = json.loads(con.execute("SELECT payload FROM event WHERE type='outreach_reply'").fetchone()[0])
    assert payload["from"] == "ana@lakeview.example" and payload["found"] == "thread"


@pytest.mark.parametrize("problem", ["thread", "thread_raise", "missing", "empty"])
async def test_a_follow_up_whose_thread_cannot_be_read_is_held(con, problem):
    _, ids = await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    if problem == "missing":
        gmail.threads.clear()
    elif problem == "empty":
        raw = sqlite3.connect(sb.db_path())
        raw.execute("UPDATE outbox SET thread_ref='' WHERE id=?", (ids[0],))
        raw.commit()
        raw.close()
    else:
        gmail.fail = problem
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert len(gmail.sent) == 1 and out["sent"] == 0 and out["held"] >= 1
    assert statuses() == {1: "sent", 2: "approved", 3: "approved"}
    assert holds(con, f"outbox:{ids[1]}")


async def test_a_follow_up_whose_thread_holds_only_the_owner_is_sent_after_a_metadata_read(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert out["sent"] == 1 and len(gmail.sent) == 2
    method, path, kwargs = gmail.requests[-1]
    assert (method, path) == ("GET", "/threads/t1")
    assert kwargs["params"] == {"format": "metadata", "metadataHeaders": "From"}


async def test_a_first_email_needs_no_thread_read(con):
    await sendable(con)
    gmail = StandInGmail()
    assert (await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep))["sent"] == 1
    assert gmail.requests == []


async def test_an_inbox_unread_for_seven_days_pauses_sending_and_sends_nothing(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=7), sleep=no_sleep)
    assert out["paused"] == sender.INBOX_GAP_REASON and len(gmail.sent) == 1
    st = await sb.state()
    assert await st.get_setting(sender.PAUSED) == sender.INBOX_GAP_REASON
    assert await st.get_setting(sender.INBOX_READ_AT) == (NOW + timedelta(days=7)).isoformat(timespec="seconds")


async def test_an_inbox_read_within_six_days_does_not_pause(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert out["sent"] == 1


# I1: the pause and the clock are read again before each send.

async def test_a_pause_between_two_sends_stops_the_second(con):
    await sendable(con)
    await second_sendable(con)
    st = await sb.state()

    async def paused_meanwhile(seconds):
        await sender.pause(con, st, "Paused by you", actor="chat")

    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=paused_meanwhile)
    assert len(gmail.sent) == 1 and out["sent"] == 1


async def test_each_send_uses_the_clock_at_that_moment(con):
    _, first = await sendable(con)
    _, second = await second_sendable(con)
    clock = [NOW + timedelta(minutes=2)]

    async def evening_comes(seconds):
        clock[0] = datetime(2026, 12, 15, 0, 30)  # 17:30 in Denver, after working hours

    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, clock=lambda: clock[0], sleep=evening_comes)
    assert len(gmail.sent) == 1 and out["sent"] == 1
    sent = [i for i in (first[0], second[0]) if sb.rows("SELECT status FROM outbox WHERE id=?", (i,))[0]["status"] == "sent"]
    assert sb.rows("SELECT sent_at FROM outbox WHERE id=?", (sent[0],))[0]["sent_at"] == "2026-12-14T17:02:00"
    waiting = first[0] if sent[0] == second[0] else second[0]
    assert any("outside working hours" in r for r in holds(con, f"outbox:{waiting}"))


# I3: the List-Unsubscribe mailto is an opt-out.

async def test_a_message_with_the_subject_unsubscribe_and_no_body_is_an_opt_out(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "", subject=" Unsubscribe ")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example")
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    assert events(con, "outreach_opt_out") == 1 and events(con, "outreach_reply") == 0


async def test_a_reply_under_our_own_subject_is_not_an_opt_out_by_its_subject(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Sounds good, call me Tuesday.",
                           subject="RE: Re: Phone bookings at Lakeview")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert events(con, "outreach_reply") == 1 and events(con, "outreach_opt_out") == 0


# M1: a bounce is matched by its thread or the message it answers, then by whole addresses only.

async def test_a_bounce_naming_a_longer_address_does_not_touch_a_shorter_one(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("mailer-daemon@googlemail.com", "Address not found: hana@lakeview.example",
                           subject="Delivery Status Notification (Failure)", bounce=True)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert events(con, "outreach_bounce") == 0 and statuses()[2] == "approved"
    assert sb.rows("SELECT email_status FROM prospects")[0]["email_status"] != "invalid"


async def test_a_bounce_in_hunters_thread_is_matched_by_the_thread(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("mailer-daemon@googlemail.com", "The address could not be found.",
                           subject="Delivery Status Notification (Failure)", bounce=True, thread_ref="t1")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert events(con, "outreach_bounce") == 1 and statuses()[2] == "cancelled"


async def test_a_bounce_naming_the_whole_address_is_still_matched(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("mailer-daemon@googlemail.com", "Address not found: <Ana@Lakeview.example>.",
                           subject="Delivery Status Notification (Failure)", bounce=True)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert events(con, "outreach_bounce") == 1


async def test_an_imported_opt_out_cancels_approved_emails_before_any_send_and_goes_on_do_not_contact(con, tmp_path):
    from hunter import platforms

    await sendable(con)
    path = tmp_path / "instantly-results.csv"
    path.write_text("email,campaign,status,unsubscribed\nana@lakeview.example,Spring,unsubscribed,yes\n")
    platforms.import_outbound(con, path, "generic")
    platforms.import_outbound(con, path, "generic")
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0 and statuses() == {1: "cancelled", 2: "cancelled", 3: "cancelled"}
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") == "opted_out"
    assert events(con, "do_not_contact_added") == 1
    reasons = {r["error"] for r in sb.rows("SELECT error FROM outbox")}
    assert reasons == {"The address opted out in another tool's results"}


async def test_an_imported_bounce_cancels_approved_emails_only_while_they_are_still_approved(con, tmp_path):
    from hunter import platforms

    _, ids = await sendable(con)
    st = await sb.state()
    await st.update_outbox_item(ids[0], status="sent", sent_at=NOW.isoformat(timespec="seconds"))
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,bounced\nana@lakeview.example,Spring,bounced,yes\n")
    platforms.import_outbound(con, path, "generic")
    done = await sender.imported_stops(con, st)
    assert done == {"suppressed": 1, "cancelled": 2} and statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    assert await st.is_suppressed("ana@lakeview.example") == "bounced"
    assert await sender.imported_stops(con, st) == {"suppressed": 0, "cancelled": 0}


async def test_imported_stops_run_before_any_send_in_every_cycle(con, monkeypatch):
    await sendable(con)
    calls = []
    real = sender.imported_stops

    async def stops(*args):
        calls.append("stops")
        return await real(*args)

    async def send_due(*args, **kwargs):
        assert calls == ["stops"], "send_due ran before imported_stops"
        calls.append("send")
        return {"sent": 0}

    monkeypatch.setattr(sender, "imported_stops", stops)
    monkeypatch.setattr(sender, "send_due", send_due)
    out = await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    assert calls == ["stops", "send"] and "error" not in out


# --- one matcher for every stop (audit I4), imported replies reach the sender (audit I2) ----------------


async def test_an_opt_out_read_from_hunters_inbox_stops_the_same_mailbox_under_a_plus_tag(con):
    await sendable(con)
    _, harbor = await second_sendable(con, email="ana+harbor@lakeview.example")
    st = await sb.state()
    await st.add_suppression("address", "ana@lakeview.example", "opted_out", "reply")  # as reply() leaves an opt-out
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == []
    assert {r["status"] for r in sb.rows(f"SELECT status FROM outbox WHERE id IN ({','.join('?' * 3)})",
                                         tuple(harbor))} == {"cancelled"}


async def test_a_reply_to_hunter_stops_the_same_mailbox_under_another_person_row(con):
    _, lakeview = await sendable(con)
    _, harbor = await second_sendable(con, email="Ana+Harbor@lakeview.example")
    st = await sb.state()
    await st.update_prospect_status(item(lakeview[0])["prospect_id"], "replied")
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == []
    assert "replied" in item(harbor[0])["error"]


async def test_a_reply_imported_after_approval_cancels_the_approved_emails_at_send_time(con, tmp_path):
    from hunter import platforms

    await sendable(con)
    path = tmp_path / "instantly-results.csv"
    path.write_text("email,campaign,status,sent_date\nana@lakeview.example,Spring,not interested,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0
    assert statuses() == {1: "cancelled", 2: "cancelled", 3: "cancelled"}
    assert {r["error"] for r in sb.rows("SELECT error FROM outbox")} == {
        "They replied in another tool's results (Spring)"}


async def test_check_2_cancels_on_an_imported_reply_even_when_the_import_pass_did_not_run(con, tmp_path, monkeypatch):
    from hunter import platforms

    await sendable(con)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana+x@lakeview.example,Spring,replied,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")

    async def skipped(con, st):
        return {"suppressed": 0, "cancelled": 0}

    monkeypatch.setattr(sender, "imported_stops", skipped)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and statuses()[1] == "cancelled"


async def test_an_imported_reply_the_owner_named_in_include_does_not_stop_the_approved_emails(con, tmp_path):
    from conftest import approve, drafted, save_settings, connect, domain_checked
    from hunter import platforms

    save_settings(con)
    connect()
    domain_checked(con)
    _, ids = await drafted(con)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana@lakeview.example,Spring,interested,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    from hunter import actions
    from hunter_outreach import batch

    shown = batch.preview(con, ids, include=["Ana@lakeview.example"])
    done = actions.run(con, shown["preview_id"], "test")
    await batch.after_run(con, done)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert out["sent"] == 1 and gmail.sent[0]["to"] == "ana@lakeview.example"


# --- the unsubscribe link carries a per-email token, matched whoever sends it (audit I1) ----------------


def _link(gmail, n=0) -> str:
    return dict(gmail.sent[n]["headers"])["List-Unsubscribe"]


def _subject_of(link: str) -> str:
    from urllib.parse import unquote

    return unquote(link.split("subject=", 1)[1].rstrip(">"))


async def test_each_email_s_unsubscribe_link_carries_its_own_opaque_token(con):
    await sendable(con)
    await second_sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    links = [_link(gmail, 0), _link(gmail, 1)]
    assert all(link.startswith("<mailto:sam@owner.example?subject=unsubscribe%20") for link in links)
    assert links[0] != links[1]
    assert "ana" not in links[0] and "lakeview" not in links[0]  # opaque: it names no one


@pytest.mark.parametrize("clicker", ["info@lakeview.example", "front.desk@forwarded.example"])
async def test_an_unsubscribe_from_the_link_sent_from_another_address_still_stops_the_follow_ups(con, clicker):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound(clicker, "", subject=_subject_of(_link(gmail)), provider_id="u1")]
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert out["inbox"]["opt_outs"] == 1
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") == "opted_out"
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert len(gmail.sent) == 1


async def test_an_unsubscribe_with_a_token_hunter_never_sent_stops_no_one(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("someone@stranger.example", "", subject="unsubscribe 0123456789abcdef0123", provider_id="u2")]
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    assert out["inbox"]["opt_outs"] == 0 and statuses()[2] == "approved"
    assert events(con, "outreach_unsubscribe_unmatched") == 1


async def test_a_plain_unsubscribe_from_a_colleague_at_the_same_domain_stops_hunter_s_people_there(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("info@lakeview.example", "", subject="unsubscribe", provider_id="u3")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") and await st.is_suppressed("info@lakeview.example")
    assert statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}


async def test_an_unmatched_unsubscribe_is_shown_in_the_status(con):
    from hunter_outreach import report

    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("someone@stranger.example", "", subject="unsubscribe", provider_id="u4")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    shown = await report.status(con)
    assert shown["unsubscribes_unmatched"] == [{"from": "someone@stranger.example", "subject": "unsubscribe"}]


# --- tests that kill the audit's surviving mutations (ruling 10) ---------------------------------------


async def test_an_email_cancelled_by_another_process_after_the_cycle_read_its_list_is_never_sent(con, monkeypatch):
    from hunter_outreach import plan

    _, ids = await sendable(con)
    real = plan.arm_is_live

    def cancelled_meanwhile(con, target):  # right before the claim, another process cancels the email
        raw = sqlite3.connect(sb.db_path())
        raw.execute("UPDATE outbox SET status='cancelled', error='cancelled elsewhere' WHERE id=?", (ids[0],))
        raw.commit()
        raw.close()
        return real(con, target)

    monkeypatch.setattr(plan, "arm_is_live", cancelled_meanwhile)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0 and statuses()[1] == "cancelled"


async def test_one_cycle_sends_no_more_than_its_limit(con, monkeypatch):
    await sendable(con)
    await second_sendable(con)
    monkeypatch.setattr(sender, "MAX_PER_CYCLE", 1)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert len(gmail.sent) == 1 and out["sent"] == 1


async def test_each_send_counts_toward_the_daily_limit_within_one_cycle(con):
    await sendable(con, daily_limit=1)
    await second_sendable(con)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert len(gmail.sent) == 1 and out["sent"] == 1 and out["held"] >= 1


async def test_a_bounce_puts_the_address_on_do_not_contact(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("mailer-daemon@googlemail.com", "Address not found: ana@lakeview.example",
                           subject="Delivery Status Notification (Failure)", in_reply_to="<m1@mail.example>", bounce=True)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") == "bounced"


async def test_a_reply_in_the_thread_from_someone_else_at_the_owner_s_own_domain_still_stops_the_follow_up(con):
    _, ids = await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.threads["t1"].append("pat@owner.example")  # a prospect who shares the owner's mail domain
    out = await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    assert len(gmail.sent) == 1 and out["sent"] == 0 and statuses()[2] == "cancelled"


async def test_a_send_the_mailbox_refuses_says_the_mailbox_refused_it(con):
    class Refuses(StandInGmail):
        async def send_email(self, to_email, subject, body, thread_ref="", in_reply_to="", headers=()):
            return type("Result", (), {"ok": False, "error": "", "message_id": "", "thread_ref": ""})()

    await sendable(con)
    await sender.cycle(gmail=Refuses(), now=NOW, sleep=no_sleep)
    assert [r["error"] for r in sb.rows("SELECT error FROM outbox WHERE status='failed'")] == ["The mailbox refused it"]
