"""The whole loop, end to end, with stand-ins: an owner's site, Wikidata, Gmail and Claude's words. No network."""

import json
from collections import Counter
from datetime import date, timedelta

from conftest import (AUDIT, DRAFTED_AT, NOW, RERUNS, StandInGmail, WikidataStandIn, add_person, angle, arm_emails,
                      connect, domain_checked, fit_company, haulier, inbound, no_sleep, owner_material, plan_checks,
                      plan_inputs, run_plan, save_settings)

from hunter import actions, checks
from hunter_outreach import batch, drafts, find, plan, replies, report, sb, sender, sendcheck, settings, setup

OVERTIME = "Overtime: questions answered before anyone asks"


def payloads(con, type_):
    return [(r[0], json.loads(r[1])) for r in con.execute("SELECT id, payload FROM event WHERE type=? ORDER BY id",
                                                          (type_,))]


async def run_batch(con, gmail, first, n, when):
    """Find n Wikidata companies, check fit, find the person, draft on each one's arm, approve, and send."""
    wd = WikidataStandIn(items=[haulier(i) for i in range(first, first + n)])
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": n, "max_spend": 0}, now=when,
                                       http=wd.client())
    done = actions.run(con, shown["preview_id"], "test")
    assert (await find.after_run(con, done, http=wd.client()))["found"] == n
    for i in range(first, first + n):
        domain = f"haulier{i}.example"
        company = sb.rows("SELECT id FROM companies WHERE domain=?", (domain,))[0]["id"]
        account = checks.account_for_company(con, company)
        url = fit_company(con, account, domain=domain)
        await add_person(con, company, account, email=f"ana@{domain}")
        arm = drafts.context(con, account, now=when)["arm"]
        saved = await drafts.save(con, account, arm_emails(url, arm), now=DRAFTED_AT)
        assert saved["saved"], saved
    await plan.guard(con, now=when)
    shown = batch.preview(con)
    await batch.after_run(con, actions.run(con, shown["preview_id"], "test"))
    await sender.cycle(gmail=gmail, now=when, sleep=no_sleep)
    return shown


def people_on(con, arm, step=1):
    """The emails of one step drafted on an arm, oldest first."""
    drafted = plan.drafted_arms(con)
    return [r for r in sb.rows("SELECT * FROM outbox WHERE step=? ORDER BY created_at, id", (step,))
            if drafted.get(f"outbox:{r['id']}", {}).get("arm") == arm]


async def test_the_loop_steers_the_split_pauses_an_arm_and_sends_nothing_on_paused_or_retired_arms(con, monkeypatch):
    monkeypatch.setattr(sender, "MAX_PER_CYCLE", 50)
    monkeypatch.setattr(sender, "INBOX_GAP", timedelta(days=60))
    monkeypatch.setattr(sendcheck, "READING_DAYS", 365)
    monkeypatch.setattr(setup, "DOMAIN_DAYS", 365)
    s = save_settings(con, daily_limit=50)
    connect()
    domain_checked(con)
    gmail = StandInGmail()

    # Cold start: the owner's site and description, then plan 1 from their own words.
    sources = await owner_material(con)
    v1 = run_plan(con, plan_inputs(sources, plan_checks(con)))
    reruns, audit = (a["id"] for a in v1["arms"])

    # Batch 1: an even split, 20 first emails, two interested replies on re-runs, follow-ups to the rest.
    first = await run_batch(con, gmail, 1, 20, NOW)
    assert [a["slots"] for a in first["split"]] == [10, 10] and len(gmail.sent) == 20
    for n, row in enumerate(people_on(con, reruns)[:2]):
        gmail.inbox.append(inbound(row["to_email"], "Yes, tell me more about the payroll checks.", provider_id=f"r{n}",
                                   subject="Re: Phone bookings at Lakeview"))
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    for waiting in replies.pending(con):
        await replies.sort(con, waiting["conversation_id"], "interested", "tell me more about the payroll checks")
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=3), sleep=no_sleep)
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=7), sleep=no_sleep)
    assert len(gmail.sent) == 20 + 18 + 18

    # Batch 2, after every window closed: the split tilts towards re-runs, and the floor holds.
    second = await run_batch(con, gmail, 21, 20, NOW + timedelta(days=21))
    slots = {a["arm"]: a["slots"] for a in second["split"]}
    assert slots[reruns] > slots[audit] >= 4 and sum(slots.values()) == 20
    early = plan.counts(con, v1, now=NOW + timedelta(days=1))
    assert sum(c["counted"] for c in early.values()) == 0  # no window had closed yet
    counted = plan.counts(con, v1, now=NOW + timedelta(days=21))
    assert sum(c["counted"] for c in early.values()) < sum(c["counted"] for c in counted.values())
    assert (counted[reruns]["counted"], counted[reruns]["interested"], counted[audit]["counted"]) == (10, 2, 10)

    # A bounce on audit: 1 of its first emails is over 5% of 10 or more, so the arm pauses itself.
    bounced = people_on(con, audit)[-1]
    gmail.inbox.append(inbound("mailer-daemon@mail.example", f"Delivery failed to {bounced['to_email']}",
                               provider_id="b1", in_reply_to=bounced["message_id"], bounce=True))
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=21, hours=1), sleep=no_sleep)
    (paused_at, paused), = payloads(con, "gtm_arm_paused")
    assert paused["arm"] == audit and paused["bounced"] == 1 and paused["cancelled"] > 0
    follow_ups = Counter(r["status"] for r in people_on(con, audit, step=2))
    assert follow_ups == {"sent": 10, "cancelled": slots[audit]}  # batch 1's went; batch 2's never will

    # Test setup: put one of the paused arm's cancelled follow-ups back to approved, so a later cycle has something
    # to refuse. Sellbird's own outbox update, as the sender uses.
    revived = next(r for r in people_on(con, audit, step=2) if r["status"] == "cancelled")
    await (await sb.state()).update_outbox_item(revived["id"], status="approved", error="")

    # One change: a new angle replaces audit. The segment stays, so re-runs keeps its counts.
    said = lambda quote: {"kind": "owner_page", "source_id": sources["page"], "quote": quote}
    inputs = plan_inputs(sources, v1["check_set"])
    inputs["angles"][1] = angle(OVERTIME, ("Overtime questions", said("overtime questions are answered before anyone asks")),
                                ("Every payslip checked", said("Every payslip is checked against the timesheet")))
    inputs["arms"][1]["angle"] = OVERTIME
    v2 = run_plan(con, inputs)
    assert v2["parent"] == 1 and v2["segments"] == v1["segments"] and v2["check_set"] == v1["check_set"]
    assert v2["version"] == 2 and reruns in {a["id"] for a in v2["arms"]} and audit not in {a["id"] for a in v2["arms"]}

    # Batch 3 under version 2.
    third = await run_batch(con, gmail, 41, 20, NOW + timedelta(days=22))
    assert {a["arm"] for a in third["split"]} == {a["id"] for a in v2["arms"]}

    # A cycle after the plan change and the pause: the revived follow-up is on a paused, then retired, arm.
    sent_before = len(gmail.sent)
    await sender.cycle(gmail=gmail, now=NOW + timedelta(days=40), sleep=no_sleep)
    row = sb.rows("SELECT status FROM outbox WHERE id=?", (revived["id"],))[0]
    assert row["status"] in ("cancelled", "approved") and row["status"] != "sent"
    assert revived["to_email"] not in [m["to"] for m in gmail.sent[sent_before:]]
    drafted = plan.drafted_arms(con)

    # The log: no email went on audit after its pause, and every allocation re-runs to the same split.
    late = [p for event, p in payloads(con, "outreach_sent")
            if event > paused_at and drafted.get(p["target"], {}).get("arm") in (audit, None)]
    assert late == []
    per_day = Counter(r["sent_at"][:10] for r in sb.rows("SELECT sent_at FROM outbox WHERE status='sent'"))
    assert per_day and max(per_day.values()) <= settings.daily_cap(s, date(2026, 12, 14))
    trial = report.trial(con)
    assert trial["allocations"] == trial["allocations_matched_on_rerun"] == 3
    assert trial["plan_quotes"] == trial["plan_quotes_found_word_for_word"] == 8
    assert (trial["wikidata_companies_found"], trial["wikidata_companies_readable"],
            trial["wikidata_companies_fitting"]) == (60, 60, 60)
    assert settings.daily_cap(settings.current(con), date(2026, 12, 14)) == settings.daily_cap(s, date(2026, 12, 14)) == 50
