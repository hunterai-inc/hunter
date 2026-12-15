from datetime import datetime, timedelta

from conftest import approved_plan, first_sent, reply_event

from hunter.store import log
from hunter_outreach import plan

SENT = "2026-11-02T15:00:00"
CLOSED = datetime(2026, 11, 16, 15, 0)  # 14 days after SENT


async def arms_of(con):
    _, v = await approved_plan(con)
    return v, v["arms"][0]["id"], v["arms"][1]["id"]


async def test_an_email_inside_its_window_is_left_out_interested_or_not(con):
    v, a, _ = await arms_of(con)
    await first_sent(con, a, "p1", SENT)
    reply_event(con, "p1", sort="interested")
    early = plan.counts(con, v, now=CLOSED - timedelta(seconds=1))[a]
    assert (early["sent"], early["counted"], early["interested"], early["replied"]) == (1, 0, 0, 1)
    closed = plan.counts(con, v, now=CLOSED)[a]
    assert (closed["counted"], closed["interested"], closed["alpha"], closed["beta"]) == (1, 1, 2, 1)


async def test_the_window_is_measured_from_the_last_email_actually_sent_and_waits_for_any_still_approved(con):
    from hunter_outreach import sb

    v, a, _ = await arms_of(con)
    await first_sent(con, a, "p1", SENT, waiting=True)
    assert plan.counts(con, v, now=CLOSED + timedelta(days=30))[a]["counted"] == 0  # a follow-up still waits
    st = await sb.state()
    later = "2026-11-09T15:00:00"
    follow = sb.rows("SELECT id FROM outbox WHERE step=2")[0]["id"]
    await st.update_outbox_item(follow, status="sent", sent_at=later)
    assert plan.counts(con, v, now=CLOSED)[a]["counted"] == 0
    assert plan.counts(con, v, now=datetime(2026, 11, 23, 15, 0))[a]["counted"] == 1


async def test_an_unsorted_reply_keeps_the_person_out(con):
    v, a, _ = await arms_of(con)
    await first_sent(con, a, "p1", SENT)
    reply_event(con, "p1")
    assert plan.counts(con, v, now=CLOSED)[a]["counted"] == 0
    log(con, "reply_sorted", "agent", target="prospect:p1", conversation="conv-p1", sort="not now", quote="later")
    con.commit()
    got = plan.counts(con, v, now=CLOSED)[a]
    assert (got["counted"], got["interested"], got["failures"]) == (1, 0, 1)


async def test_bounces_are_left_out_of_alpha_and_beta_and_opt_outs_are_failures(con):
    v, a, b = await arms_of(con)
    await first_sent(con, a, "p1", SENT)
    await first_sent(con, a, "p2", SENT)
    await first_sent(con, b, "p3", SENT)
    reply_event(con, "p1", kind="outreach_bounce")
    reply_event(con, "p2", kind="outreach_opt_out")
    got = plan.counts(con, v, now=CLOSED)
    assert {k: got[a][k] for k in ("sent", "counted", "failures", "bounced", "opted_out", "replied", "alpha", "beta")} == {
        "sent": 2, "counted": 1, "failures": 1, "bounced": 1, "opted_out": 1, "replied": 0, "alpha": 1, "beta": 2}
    assert (got[b]["sent"], got[b]["counted"], got[b]["beta"]) == (1, 1, 2)


async def test_a_reply_seen_only_in_the_thread_cannot_be_sorted_and_counts_as_a_failure(con):
    v, a, _ = await arms_of(con)
    await first_sent(con, a, "p1", SENT)
    log(con, "outreach_reply", "hunter", target="prospect:p1", conversation="", found="thread")
    con.commit()
    got = plan.counts(con, v, now=CLOSED)[a]
    assert (got["counted"], got["failures"], got["replied"]) == (1, 1, 1)


async def test_emails_drafted_without_an_arm_or_on_another_plan_s_arm_are_not_counted(con):
    v, a, _ = await arms_of(con)
    await first_sent(con, "arm-of-another-plan", "p1", SENT)
    got = plan.counts(con, v, now=CLOSED)
    assert sum(c["sent"] for c in got.values()) == 0


async def test_a_kept_arm_s_counts_are_recorded_in_the_new_version_s_basis(con):
    from conftest import plan_inputs, run_plan

    sources, v = await approved_plan(con)
    a = v["arms"][0]["id"]
    await first_sent(con, a, "p1", "2020-01-06T15:00:00")
    second = run_plan(con, plan_inputs(sources, v["check_set"], batch_size=30))
    assert second["basis"]["arms"][a]["sent"] == 1 and second["basis"]["arms"][a]["counted"] == 1


async def test_a_timezone_offset_is_converted_to_utc_before_the_window_is_measured(con):
    from hunter_outreach import sb

    v, a, _ = await arms_of(con)
    await first_sent(con, a, "p1", SENT)
    st = await sb.state()
    item = sb.rows("SELECT id FROM outbox")[0]["id"]
    await st.update_outbox_item(item, sent_at="2026-11-02T17:00:00+02:00")  # 15:00 UTC
    assert plan.counts(con, v, now=CLOSED)[a]["counted"] == 1
    await st.update_outbox_item(item, sent_at="2026-11-02T10:00:00-05:00")  # 15:00 UTC, not 10:00
    assert plan.counts(con, v, now=CLOSED - timedelta(seconds=1))[a]["counted"] == 0
    assert plan.counts(con, v, now=CLOSED)[a]["counted"] == 1
    assert plan._when("2026-01-10T12:00:00+02:00") == datetime(2026, 1, 10, 10, 0)
    assert plan._when("2026-01-10T12:00:00Z") == datetime(2026, 1, 10, 12, 0)


async def test_a_sent_first_email_with_no_outbox_row_is_sent_but_never_counted(con):
    v, a, _ = await arms_of(con)
    log(con, "outreach_draft", "agent", target="outbox:999", account=0, prospect="p9", step=1, arm=a,
        plan_version="1.1", angle="", sources=[])
    log(con, "outreach_sent", "hunter", target="outbox:999", step=1, prospect="p9")
    con.commit()
    got = plan.counts(con, v, now=CLOSED + timedelta(days=365))[a]
    assert (got["sent"], got["counted"]) == (1, 0)


async def test_imported_history_never_changes_an_arm_s_counts_even_for_a_person_hunter_exported(con, tmp_path):
    from hunter import platforms
    from hunter_outreach import report

    _, v = await approved_plan(con)
    arm = v["arms"][0]["id"]
    await first_sent(con, arm, "p1", "2026-11-01T15:00:00")
    before = plan.counts(con, v)
    log(con, "campaign_exported", "chat", plan=v["plan"], version=v["version"], layout="generic", files=[],
        preview_id="1-x", leads=[{"email": "ana@haulier9.example", "arm": arm}])
    con.commit()
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana@haulier9.example,Plan 1,interested,2099-01-01\n"
                    "p1@people.example,Spring,unsubscribed,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    assert plan.counts(con, v) == before
    linked = report.other_tools(con)["exported_plans"]
    assert linked == [{"tool": "another tool", "plan_version": "1.1", "arm": arm, "sent": 1, "replied": 1,
                       "interested": 1, "meetings": 0, "bounced": 0, "opted_out": 0}]
