import json

from conftest import (NOW, StandInGmail, approved_on, approved_plan, first_sent, item, no_sleep, plan_inputs,
                      reply_event, sendable)

from hunter import actions
from hunter_outreach import plan, sb, sendcheck, sender

SENT = "2026-11-02T15:00:00"


def paused_events(con):
    return [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type='gtm_arm_paused' ORDER BY id")]


async def test_an_arm_over_its_bounce_rule_pauses_cancels_its_unsent_emails_and_gets_no_slots(con):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    for n in range(10):
        await first_sent(con, a, f"p{n}", SENT, waiting=n == 9)
    reply_event(con, "p0", kind="outreach_bounce")
    first = await approved_on(con, a, "q1")
    other = await approved_on(con, b, "q2")
    out = await plan.guard(con)
    assert out["paused"][0]["arm"] == a and out["cancelled"] == 2
    (event,) = paused_events(con)
    assert (event["sent"], event["bounced"], event["cancelled"]) == (10, 1, 2) and "bounces: 1 of 10" in event["rule"]
    follow = sb.rows("SELECT id FROM outbox WHERE step=2")[0]["id"]
    assert item(first)["status"] == item(follow)["status"] == "cancelled" and item(other)["status"] == "approved"
    assert item(first)["error"] == "Its arm was paused by a guardrail"
    st = await sb.state()
    ctx = sendcheck.Context(con=con, st=st, settings={}, approvals={}, now=NOW)
    assert await sendcheck.approved(ctx, item(first)) == ("hold", "It is not approved in the outreach records")
    assert plan.open_allocation(con)["slots"] == {b: 20}
    await plan.guard(con)
    assert len(paused_events(con)) == 1  # paused once


async def test_opt_outs_pause_only_over_2_percent_of_50(con):
    _, v = await approved_plan(con)
    a = v["arms"][0]["id"]
    for n in range(50):
        await first_sent(con, a, f"p{n}", SENT)
    reply_event(con, "p0", kind="outreach_opt_out")
    assert (await plan.guard(con))["paused"] == []
    reply_event(con, "p1", kind="outreach_opt_out")
    assert (await plan.guard(con))["paused"][0]["rule"].startswith("opt-outs: 2 of 50")


async def test_approved_emails_on_an_arm_a_new_version_drops_are_cancelled_at_once(con):
    sources, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    kept, dropped = await approved_on(con, a, "q1"), await approved_on(con, b, "q2")
    inputs = plan_inputs(sources, v["check_set"])
    inputs["arms"][1]["status"] = "retired"
    inputs["angles"], inputs["arms"] = inputs["angles"][:1], inputs["arms"][:1]
    shown = plan.preview(con, inputs)
    assert "no longer live are cancelled" in shown["will_happen"]
    done = actions.run(con, shown["preview_id"], "test")
    assert (await plan.after_change(con, done))["cancelled"] == 1
    assert item(kept)["status"] == "approved" and item(dropped)["status"] == "cancelled"
    assert item(dropped)["error"] == "Its arm is no longer live in the plan"


async def test_retiring_the_plan_cancels_emails_on_its_arms_but_not_emails_drafted_without_a_plan(con):
    _, ids = await sendable(con)
    _, v = await approved_plan(con)
    on_arm = await approved_on(con, v["arms"][0]["id"], "q1")
    done = actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    await plan.after_change(con, done)
    assert item(on_arm)["status"] == "cancelled" and item(ids[0])["status"] == "approved"


async def test_a_failing_guardrail_sends_nothing_that_cycle_and_three_in_a_row_pause_sending(con, monkeypatch):
    await sendable(con)

    async def broken(*args, **kwargs):
        raise RuntimeError("counts unreadable")

    monkeypatch.setattr(plan, "guard", broken)
    gmail = StandInGmail()
    for _ in range(3):
        out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
        assert out.get("sent") == 0 or "paused" in out
    assert gmail.sent == []
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='gtm_guard_error'").fetchone()[0] == 3
    st = await sb.state()
    assert "guardrails failed 3 times" in (await st.get_setting(sender.PAUSED))


async def test_a_working_guardrail_lets_the_cycle_send(con):
    await sendable(con)
    out = await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    assert out["sent"] == 1


async def test_a_cancel_never_overwrites_an_email_the_sender_has_just_claimed(con, monkeypatch):
    import sqlite3

    _, v = await approved_plan(con)
    a = v["arms"][0]["id"]
    for n in range(10):
        await first_sent(con, a, f"p{n}", SENT)
    reply_event(con, "p0", kind="outreach_bounce")
    claimed = await approved_on(con, a, "q1")
    real = sb.rows

    def rows_then_claim(sql, *args, **kwargs):
        out = real(sql, *args, **kwargs)
        if "status='approved'" in sql:  # the sender claims it after the guard's read, before its cancel
            db = sqlite3.connect(sb.db_path())
            db.execute("UPDATE outbox SET status='sending' WHERE id=?", (claimed,))
            db.commit()
            db.close()
        return out

    monkeypatch.setattr(sb, "rows", rows_then_claim)
    out = await plan.guard(con)
    monkeypatch.setattr(sb, "rows", real)
    assert out["cancelled"] == 0 and item(claimed)["status"] == "sending"
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='action' AND "
                       "json_extract(payload, '$.action')='cancel_email'").fetchone()[0] == 0


async def test_an_email_whose_arm_stopped_being_live_after_the_guard_ran_is_not_sent(con, monkeypatch):
    _, ids = await sendable(con)
    _, v = await approved_plan(con)
    first = item(ids[0])
    from hunter.store import log
    log(con, "outreach_draft", "agent", target=f"outbox:{ids[0]}", account=0, prospect=first["prospect_id"], step=1,
        arm=v["arms"][0]["id"], plan_version="1.1", angle="", sources=[])
    con.commit()

    async def retire_after(*args, **kwargs):  # the plan is retired between the guard and the send
        actions.run(con, plan.retire_preview(con)["preview_id"], "test")
        return {"paused": [], "cancelled": 0}

    monkeypatch.setattr(plan, "guard", retire_after)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0
    assert item(ids[0])["status"] == "cancelled" and item(ids[0])["error"] == "Its arm is no longer live in the plan"


async def test_an_error_checking_the_arm_holds_the_email_and_sends_nothing_more(con, monkeypatch):
    await sendable(con)

    def broken(*args, **kwargs):
        raise RuntimeError("plan unreadable")

    monkeypatch.setattr(plan, "arm_is_live", broken)
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0
