import json
from datetime import timedelta

from conftest import NOW, StandInGmail, inbound, no_sleep, save_settings, sendable

from hunter_outreach import replies, report, sb, sender


async def test_with_nothing_set_up_the_next_step_is_the_settings_and_the_checklist_is_shown(con):
    out = await report.status(con)
    assert "save_outreach_settings" in out["next"] and out["checklist"] and out["emails"]["sent"] == 0


async def test_the_check_in_counts_sent_waiting_and_held_with_reasons(con):
    await sendable(con)
    await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    out = await report.status(con)
    assert out["emails"]["sent"] == 1 and out["emails"]["approved_waiting"] == 2
    # step 2 waits for its gap after step 1, sent this cycle; step 3 waits for step 2
    assert {h["reason"] for h in out["held"]} == {"A follow-up waits 3 days after the email before it",
                                                  "The email before it has not been sent"}
    assert out["setup"]["gmail"] and out["setup"]["domain"]


async def test_an_email_claimed_but_never_confirmed_shows_as_outcome_unknown(con):
    _, ids = await sendable(con)
    st = await sb.state()
    await st.update_outbox_item(ids[0], status="sending")
    out = await report.status(con)
    assert out["emails"]["outcome_unknown"] == 1
    await sender.cycle(gmail=(gmail := StandInGmail()), now=NOW, sleep=no_sleep)
    assert gmail.sent == []  # never sent again


async def test_the_trial_measures_are_counts_and_timings_with_no_name_address_or_quote(con):
    account, _ = await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Thanks Sam, tell me more about the evening cover.")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    await replies.sort(con, replies.pending(con)[0]["conversation_id"], "interested", "tell me more about the evening cover")
    report.mark_fit(con, account, True)
    out = report.trial(con)
    assert out["people_emailed"] == 1 and out["replied"] == 1 and out["interested"] == 1
    assert out["marked_real_fit"] == 1 and out["fit_share"] is None  # one company: no share
    assert out["reply_rate"] is None  # fewer than five people: no rate
    assert len(out["minutes_per_reply"]) == 1
    text = json.dumps(out)
    for private in ("Lakeview", "Ana", "lakeview.example", "evening cover", "Harbor Road"):
        assert private not in text
    assert not [v for v in out.values() if isinstance(v, str)]  # no text at all, so no name, address, domain or quote
    assert "@" not in text and ".example" not in text


async def test_reply_rates_by_angle_and_source_carry_hunter_s_labels(con):
    await sendable(con)
    await sender.cycle(gmail=StandInGmail(), now=NOW, sleep=no_sleep)
    out = report.measures(con)
    assert out["contacted"] == 1 and out["by_angle"] == [] and out["by_source"] == []  # one group: nothing to compare
    assert "by_check" in out


async def test_the_fit_share_is_shown_only_for_five_or_more_marked_companies(con):
    from hunter.store import log

    for n in range(1, 6):
        log(con, "outreach_draft", "agent", target=f"outbox:{n}", account=n, prospect=f"p{n}", step=1, angle="a")
        log(con, "outreach_sent", "hunter", target=f"outbox:{n}", step=1, prospect=f"p{n}")
    for n in range(1, 5):
        log(con, "outreach_fit_marked", "chat", target=f"account:{n}", real_fit=n <= 3)
    con.commit()
    assert report.trial(con)["fit_share"] is None  # four marked
    log(con, "outreach_fit_marked", "chat", target="account:5", real_fit=True)
    con.commit()
    out = report.trial(con)
    assert out["marked_real_fit"] == 4 and out["fit_share"] == 0.8


async def test_an_opt_out_is_not_counted_as_a_reply(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", "Please remove me from your list.", provider_id="r9")]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)
    measured, trial = report.measures(con), report.trial(con)
    assert (measured["contacted"], measured["replied"], measured["opted_out"], measured["interested"]) == (1, 0, 1, 0)
    assert (trial["replied"], trial["opted_out"], trial["interested"]) == (0, 1, 0)
    assert trial["reply_rate"] is None and trial["opt_out_rate"] is None  # one person: no rate


async def test_an_opt_out_sorted_interested_is_not_counted_as_interested(con):
    from conftest import first_sent, reply_event

    await first_sent(con, "arm-x", "p1", "2026-11-02T15:00:00")
    reply_event(con, "p1", kind="outreach_opt_out")
    reply_event(con, "p1", sort="interested")
    measured, trial = report.measures(con), report.trial(con)
    assert (measured["opted_out"], measured["interested"]) == (1, 0)
    assert (trial["opted_out"], trial["interested"]) == (1, 0)


async def test_sends_by_another_tool_are_a_separate_line_and_never_added_to_hunter_s_own(con, tmp_path):
    from hunter import platforms

    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nzed@zinc.example,Spring,interested,2026-10-01\n"
                    "yan@yew.example,Spring,sent,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    out = report.measures(con)
    assert out["contacted"] == 1 and out["replied"] == 0
    assert out["sent_by_another_tool"]["by_tool"] == {"another tool": {"sent": 2, "replied": 1, "interested": 1,
                                                                       "meetings": 0, "bounced": 0, "opted_out": 0}}
    assert "never added" in out["sent_by_another_tool"]["note"]


async def test_with_no_target_or_plan_the_next_step_makes_checks_then_a_plan_from_the_owner_s_site(con):
    from conftest import connect, domain_checked

    save_settings(con)
    connect()
    domain_checked(con)
    out = await report.status(con)
    assert "save_checks" in out["next"] and "save_target" not in out["next"]  # save_plan needs a check set first


async def test_with_checks_but_no_plan_the_next_step_is_a_plan_from_the_owner_s_site_not_a_target_from_wins(con):
    from conftest import CHECKS, connect, domain_checked

    from hunter import checks

    save_settings(con)
    connect()
    domain_checked(con)
    checks.save_set(con, CHECKS, "A phone answering service for busy dental practices.", "test")
    con.commit()
    out = await report.status(con)
    assert out["next"].startswith("Make a plan") and "outreach_read_own_site" in out["next"]
    assert "save_plan" in out["next"] and "from the wins" not in out["next"]


async def test_the_checklist_is_returned_until_gmail_is_connected_so_it_can_be_shown_after_saving(con):
    from conftest import connect

    save_settings(con)
    out = await report.status(con)
    assert out["checklist"]["items"] and "not legal advice" in out["checklist"]["note"]
    connect()
    assert (await report.status(con))["checklist"] is None


async def test_a_login_item_that_points_at_another_python_reads_as_not_started_and_says_start_again(con, monkeypatch):
    from hunter_outreach import login

    from conftest import save_target

    monkeypatch.setattr(login, "state", lambda home=None: "stale")
    await sendable(con)
    save_target(con)
    out = await report.status(con)
    assert out["setup"]["sender_started"] is False and out["setup"]["sender_stale"] is True
    assert "Start the sender again" in out["next"] and "start_sender" in out["next"]


async def test_the_gmail_step_names_the_consent_screen_choice_and_the_7_day_limit(con):
    save_settings(con)
    out = await report.status(con)
    assert out["next"].startswith("Connect Gmail") and "Internal" in out["next"] and "7 days" in out["next"]
    assert "docs/setup-outreach.md" in out["next"]
