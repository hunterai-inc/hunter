import sqlite3
from datetime import datetime, timedelta

import pytest
from conftest import NOW, domain_checked, drafted, item, save_settings, sendable

from hunter import checks
from hunter_outreach import keychain, sb, sendcheck, settings


async def ctx_for(con, now=NOW):
    return await sendcheck.context(con, await sb.state(), settings.current(con), now)


async def test_an_approved_due_email_passes_all_six(con):
    _, ids = await sendable(con)
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("send", "")


async def test_check_1_holds_an_email_that_was_never_approved(con):
    save_settings(con)
    _, ids = await drafted(con)
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("hold", "It is not approved in the outreach records")


async def test_check_1_holds_an_email_changed_after_approval(con):
    _, ids = await sendable(con)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE outbox SET body=body || ' P.S.' WHERE id=?", (ids[0],))
    raw.commit()
    raw.close()
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and "changed after it was approved" in reason


async def test_check_1_holds_an_email_whose_time_has_not_come_and_a_follow_up_before_its_email(con):
    _, ids = await sendable(con)
    assert (await sendcheck.check_all(await ctx_for(con, datetime(2026, 11, 30, 17)), item(ids[0])))[1] == "Its time has not come"
    assert (await sendcheck.check_all(await ctx_for(con), item(ids[1])))[1] == "The email before it has not been sent"


async def test_check_1_holds_a_follow_up_until_its_gap_after_the_email_before_has_passed(con):
    _, ids = await sendable(con)
    st = await sb.state()
    await st.update_outbox_item(ids[0], status="sent", sent_at=(NOW - timedelta(days=1)).isoformat(timespec="seconds"))
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[1]))
    assert verdict == "hold" and "waits 3 days" in reason
    assert await sendcheck.check_all(await ctx_for(con, NOW + timedelta(days=2)), item(ids[1])) == ("send", "")


@pytest.mark.parametrize("status", ["replied", "opted_out", "bounced"])
async def test_check_2_cancels_an_email_to_someone_who_replied_bounced_or_opted_out(con, status):
    _, ids = await sendable(con)
    st = await sb.state()
    await st.update_prospect_status(item(ids[0])["prospect_id"], status)
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "cancel" and status.replace("_", " ") in reason


async def test_check_2_cancels_an_address_on_do_not_contact(con):
    _, ids = await sendable(con)
    st = await sb.state()
    await st.add_suppression("address", "ana@lakeview.example", "opted_out", "reply")
    assert (await sendcheck.check_all(await ctx_for(con), item(ids[0])))[0] == "cancel"


async def test_check_2_cancels_a_domain_the_owner_put_on_do_not_contact(con):
    _, ids = await sendable(con)
    save_settings(con, do_not_contact=["lakeview.example"])
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "cancel" and "do-not-contact" in reason


@pytest.mark.parametrize("now, where", [
    (datetime(2026, 12, 15, 9, 0), "America/Denver"),   # 02:00 in Denver, overnight
    (datetime(2026, 12, 19, 17, 0), "America/Denver"),  # Saturday
])
async def test_check_3_holds_outside_the_recipient_s_working_hours_and_at_weekends(con, now, where):
    _, ids = await sendable(con)
    verdict, reason = await sendcheck.check_all(await ctx_for(con, now), item(ids[0]))
    assert verdict == "hold" and where in reason


async def test_check_3_uses_the_recipient_s_time_zone_not_the_owner_s(con):
    _, ids = await sendable(con)
    st = await sb.state()
    company = sb.rows("SELECT company_id FROM prospects")[0]["company_id"]
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE companies SET location='London, UK' WHERE id=?", (company,))
    raw.commit()
    raw.close()
    late = datetime(2026, 12, 14, 22, 0)  # 16:00 in Chicago, 22:00 in London
    verdict, reason = await sendcheck.check_all(await ctx_for(con, late), item(ids[0]))
    assert verdict == "hold" and "Europe/London" in reason


async def test_check_3_holds_once_today_s_limit_is_reached(con):
    _, ids = await sendable(con, daily_limit=1)
    ctx = await ctx_for(con)
    ctx.sent_today = 1
    verdict, reason = await sendcheck.check_all(ctx, item(ids[0]))
    assert verdict == "hold" and "limit of 1" in reason


async def test_check_4_holds_a_company_that_no_longer_fits(con):
    account, ids = await sendable(con)
    url = "https://lakeview.example/booking"
    checks.record_answers(con, account, [{"slug": "phone_only_booking", "answer": "no",
                                          "quote": "We take appointments by phone only.", "url": url}], "agent")
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and reason.startswith("Doesn't fit")


async def test_check_4_holds_when_the_fit_reading_is_older_than_thirty_days(con):
    _, ids = await sendable(con)
    verdict, reason = await sendcheck.fit_ok(await ctx_for(con, datetime.now() + timedelta(days=40)), item(ids[0]))
    assert verdict == "hold" and "older than 30 days" in reason


async def test_check_4_runs_sellbird_s_own_pre_send_check(con):
    _, ids = await sendable(con)
    bad = {**item(ids[0]), "body": item(ids[0])["body"] + "\nClick here: https://a.example https://b.example"}
    verdict, reason = await sendcheck.fit_ok(await ctx_for(con), bad)
    assert verdict == "hold" and reason.startswith("Sellbird's pre-send check")


async def test_check_5_holds_an_email_without_its_opt_out_line_or_postal_address(con):
    _, ids = await sendable(con)
    row = item(ids[0])
    ctx = await ctx_for(con)
    assert (await sendcheck.footer(ctx, {**row, "body": row["body"].replace(sb.DEFAULT_OPT_OUT_LINE, "")}))[0] == "hold"
    assert (await sendcheck.footer(ctx, {**row, "body": row["body"].replace("12 Harbor Road", "")}))[0] == "hold"


async def test_check_6_holds_when_the_sending_address_changed_after_approval(con):
    _, ids = await sendable(con)
    from hunter.store import log
    log(con, "outreach_settings", "owner", **{**settings.current(con), "address": "other@owner.example"})  # as saved before the mailbox check existed
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and "another sending address" in reason


async def test_check_6_holds_every_send_when_the_gmail_token_is_missing(con):
    _, ids = await sendable(con)
    keychain.forget("gmail-token:sam@owner.example")
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and "The mailbox is not connected" in reason


async def test_check_6_holds_when_the_domain_needs_fixing(con):
    _, ids = await sendable(con)
    domain_checked(con, ready=False)
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and "needs its MX, SPF or DMARC record fixed" in reason


@pytest.mark.parametrize("broken", range(6))
async def test_an_error_inside_any_check_holds_the_email(con, monkeypatch, broken):
    _, ids = await sendable(con)

    async def explode(ctx, item):
        raise RuntimeError("boom")

    replaced = list(sendcheck.CHECKS)
    replaced[broken] = explode
    monkeypatch.setattr(sendcheck, "CHECKS", tuple(replaced))
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert verdict == "hold" and f"Send check {broken + 1} could not run" in reason


def _log_found(con, prospect, sendable, reason="", source="finder"):
    from hunter.store import log

    log(con, "person_found", "test", target="account:x", prospect=prospect, status="verified", source=source,
        sendable=sendable, reason=reason)
    con.commit()


async def test_check_2_holds_a_person_hunter_has_no_record_of_finding(con):
    _, ids = await sendable(con)
    row = {**item(ids[0])}
    st = await sb.state()
    pid = await st.add_prospect(sb.Prospect(company_id=(await st.get_prospect(row["prospect_id"])).company_id,
                                            first_name="Bo", last_name="Cole", email="bo@lakeview.example",
                                            email_status="verified", email_verified=True, source="finder"),
                                lead_source="hunter")
    row["prospect_id"], row["to_email"] = pid, "bo@lakeview.example"
    verdict, reason = await sendcheck.person(await ctx_for(con), row)
    assert (verdict, reason) == ("hold", "Hunter has no record of finding this person")


async def test_check_2_holds_when_the_latest_find_is_not_sendable_even_if_an_earlier_one_was(con):
    _, ids = await sendable(con)
    pid = item(ids[0])["prospect_id"]
    _log_found(con, pid, False, "A guessed address", source="guess")
    verdict, reason = await sendcheck.person(await ctx_for(con), item(ids[0]))
    assert (verdict, reason) == ("hold", "A guessed address")


@pytest.mark.parametrize("status", ["cancelled", "pending_review"])
async def test_check_1_holds_an_email_that_is_not_approved_in_the_outreach_records(con, status):
    _, ids = await sendable(con)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE outbox SET status=? WHERE id=?", (status, ids[0]))
    raw.commit()
    raw.close()
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("hold", "It is not approved in the outreach records")


async def test_check_2_cancels_accepted_offer_and_a_talking_stage(con):
    _, ids = await sendable(con)
    pid = item(ids[0])["prospect_id"]
    st = await sb.state()
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE prospects SET stage='talking' WHERE id=?", (pid,))
    raw.commit()
    raw.close()
    verdict, reason = await sendcheck.check_all(await ctx_for(con), item(ids[0]))
    assert (verdict, reason) == ("cancel", "The person's stage is talking")
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE prospects SET stage='new', status='accepted_offer' WHERE id=?", (pid,))
    raw.commit()
    raw.close()
    assert (await sendcheck.check_all(await ctx_for(con), item(ids[0])))[0] == "cancel"


async def test_check_2_holds_an_unknown_status_and_allows_contacted_in_stage_new(con):
    _, ids = await sendable(con)
    pid = item(ids[0])["prospect_id"]
    for status, expect in (("mystery", "hold"), ("contacted", "send")):
        raw = sqlite3.connect(sb.db_path())
        raw.execute("UPDATE prospects SET status=?, stage='new' WHERE id=?", (status, pid))
        raw.commit()
        raw.close()
        verdict, reason = await sendcheck.person(await ctx_for(con), item(ids[0]))
        assert verdict == expect, (status, reason)
        if expect == "hold":
            assert reason == "The person's status is mystery, which Hunter does not send to"


def import_results(con, tmp_path, status, **flags):
    """Another tool's export naming Ana, imported into the brain as hunter_import would."""
    from hunter import platforms

    path = tmp_path / "results.csv"
    names = ["unsubscribed", "bounced"]
    path.write_text("email,campaign,status," + ",".join(names) + "\n"
                    f"ana@lakeview.example,Spring,{status}," + ",".join(flags.get(n, "no") for n in names) + "\n")
    return platforms.import_outbound(con, path, "generic")


async def test_check_2_cancels_an_email_to_an_address_that_opted_out_in_another_tool_s_results(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address opted out in another tool's results")


async def test_check_2_cancels_an_email_to_an_address_that_bounced_in_another_tool_s_results(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "bounced", bounced="yes")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address bounced in another tool's results")


async def test_another_tool_s_send_alone_does_not_cancel_hunter_s_email(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "sent")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("send", "")


async def test_a_reply_in_another_tool_imported_after_approval_cancels_hunter_s_email(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "interested")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "They replied in another tool's results (Spring)")


def address_as(item_id, address):
    """The email and its person both carrying this address, written as given. Check 2 alone is run on it: check 1
    would hold an email changed after approval."""
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE prospects SET email=? WHERE id=?", (address, item(item_id)["prospect_id"]))
    raw.commit()
    raw.close()
    return {**item(item_id), "to_email": address}


async def test_check_2_cancels_an_email_to_an_address_hunter_exported_to_another_tool(con):
    from hunter.store import log

    _, ids = await sendable(con)
    log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
        leads=[{"email": "ana@lakeview.example", "arm": "arm-1"}])
    con.commit()
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address was exported to Instantly for plan 1")


async def test_an_export_written_with_capitals_and_spaces_still_stops_the_address(con):
    from hunter.store import log

    _, ids = await sendable(con)
    log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
        leads=[{"email": " Ana@LakeView.example ", "arm": "arm-1"}])
    con.commit()
    assert (await sendcheck.check_all(await ctx_for(con), item(ids[0])))[0] == "cancel"


async def test_check_2_cancels_a_send_to_an_address_written_with_capitals_and_spaces(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    row = address_as(ids[0], " Ana@LakeView.example ")
    assert await sendcheck.person(await ctx_for(con), row) == (
        "cancel", "The address opted out in another tool's results")


def log_stop(con, value, type_="do_not_contact_added"):
    from hunter.store import log

    log(con, type_, "hunter", value=value, kind="address", source="instantly", reason="opted_out")
    con.commit()


@pytest.mark.parametrize("stored, sent_to", [
    ("ana+news@lakeview.example", "ana@lakeview.example"),
    ("ana@lakeview.example", "ana+news@lakeview.example"),
    (" Ana+Promo@LakeView.example ", "ana@lakeview.example"),
    ("ana+a@lakeview.example", "ana+b@lakeview.example"),
])
async def test_a_stop_and_a_send_match_across_plus_tags_in_both_directions(con, stored, sent_to):
    _, ids = await sendable(con)
    log_stop(con, stored)
    row = address_as(ids[0], sent_to)
    assert await sendcheck.person(await ctx_for(con), row) == ("cancel", "The address opted out in Instantly's results")


async def test_a_stop_for_one_address_does_not_stop_another_person_at_the_same_company(con):
    _, ids = await sendable(con)
    log_stop(con, "bob@lakeview.example")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("send", "")


ODD = ["ana@www.lakeview.example", "ana@lakeview.example.", "ana@müller.example", "a&b@x.example"]


@pytest.mark.parametrize("stored", ODD)
@pytest.mark.parametrize("how", ["opt_out", "bounce", "export"])
@pytest.mark.parametrize("tagged", [False, True])
async def test_an_exact_repeat_of_a_stopped_address_is_stopped_however_sellbird_would_rewrite_it(con, stored, how, tagged):
    from hunter.store import log

    if how == "export":
        log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
            leads=[{"email": stored, "arm": "arm-1"}])
        con.commit()
    else:
        log(con, "do_not_contact_added" if how == "opt_out" else "address_bounced", "hunter", value=stored,
            kind="address", source="instantly", reason="opted_out" if how == "opt_out" else "bounced")
        con.commit()
    local, _, host = stored.partition("@")
    address = f"{local}+tag@{host}" if tagged else stored
    assert sendcheck.stop_reason(con, address), (stored, address)
    assert not sendcheck.stop_reason(con, "someone.else@lakeview.example")


async def test_an_opt_out_is_named_before_a_bounce_and_an_export_for_the_same_odd_address(con):
    from hunter.store import log

    log(con, "address_bounced", "hunter", value="a&b@x.example", kind="address", source="instantly", reason="bounced")
    log(con, "do_not_contact_added", "hunter", value="a&b@x.example", kind="address", source="smartlead",
        reason="opted_out")
    con.commit()
    assert sendcheck.stop_reason(con, "a&b@x.example") == "The address opted out in Smartlead's results"


async def test_the_address_no_longer_matches_hold_still_fires_when_nothing_stops_the_address(con):
    _, ids = await sendable(con)
    row = {**item(ids[0]), "to_email": "ana@elsewhere.example"}
    assert await sendcheck.person(await ctx_for(con), row) == ("hold", "The address no longer matches the person's")


@pytest.mark.parametrize("raw, plain", [
    (" Ben+X@WWW.Northwind.Example ", "ben@northwind.example"), ("ben+x@northwind.example.", "ben@northwind.example"),
    ("ben@bücher.example", "ben@xn--bcher-kva.example"), ("ben@xn--bcher-kva.example", "ben@xn--bcher-kva.example"),
    ("a&b@www.x.example", "a&b@x.example"), ("www.x.example.", "x.example"), ("ben@a..example", "ben@a..example"),
])
def test_one_canonical_form_for_an_address(raw, plain):
    assert sendcheck.canonical(raw) == plain


@pytest.mark.parametrize("stored, sent", [
    ("ben+x@www.northwind.example", "ben@northwind.example"), ("ben+x@northwind.example.", "ben@northwind.example"),
    ("ben@xn--bcher-kva.example", "ben@bücher.example"), ("ben@bücher.example", "ben@xn--bcher-kva.example"),
    ("a&b@www.x.example", "a&b@x.example"),
])
@pytest.mark.parametrize("how", ["opt_out", "bounce", "export"])
async def test_a_stop_stored_in_any_form_stops_a_send_to_the_same_mailbox_in_any_form(con, stored, sent, how):
    from hunter.store import log

    if how == "export":
        log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
            leads=[{"email": stored, "arm": "arm-1"}])
    else:
        log(con, "do_not_contact_added" if how == "opt_out" else "address_bounced", "hunter", value=stored,
            kind="address", source="instantly", reason="opted_out" if how == "opt_out" else "bounced")
    con.commit()
    assert sendcheck.stop_reason(con, sent), (stored, sent)
    assert not sendcheck.stop_reason(con, "carl@northwind.example")


async def test_check_2_reads_the_stops_once_and_again_only_after_a_new_stop_is_logged(con, monkeypatch):
    from hunter import platforms
    from hunter.store import log

    _, ids = await sendable(con)
    ctx = await ctx_for(con)
    calls = []
    real = platforms.blocked
    monkeypatch.setattr(platforms, "blocked", lambda c: calls.append(1) or real(c))
    assert await sendcheck.person(ctx, item(ids[0])) == ("send", "")
    assert await sendcheck.person(ctx, item(ids[0])) == ("send", "")
    assert len(calls) == 1
    log(con, "do_not_contact_added", "hunter", value=item(ids[0])["to_email"], kind="address", source="lemlist",
        reason="opted_out")
    con.commit()
    assert (await sendcheck.person(ctx, item(ids[0])))[0] == "cancel" and len(calls) == 2


# --- tests that kill the audit's surviving mutations (ruling 10) ---------------------------------------


async def test_check_1_holds_an_email_marked_approved_by_anything_but_the_owner_s_approval(con):
    _, ids = await sendable(con)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE outbox SET approved_by='agent' WHERE id=?", (ids[0],))
    raw.commit()
    raw.close()
    assert await sendcheck.approved(await ctx_for(con), item(ids[0])) == ("hold", "It is not approved in the outreach records")


async def test_check_2_cancels_an_address_graded_invalid_by_itself(con):
    _, ids = await sendable(con)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE prospects SET email_status='invalid' WHERE id=?", (item(ids[0])["prospect_id"],))
    raw.commit()
    raw.close()
    assert await sendcheck.person(await ctx_for(con), item(ids[0])) == ("cancel", "The address bounced")


def test_a_time_with_an_offset_is_converted_to_utc_as_the_plan_reads_it():
    from hunter_outreach import plan

    assert sendcheck._when("2026-12-14T10:00:00+05:00") == datetime(2026, 12, 14, 5, 0)
    assert sendcheck._when("2026-12-14T10:00:00Z") == sendcheck._when("2026-12-14T10:00:00") == datetime(2026, 12, 14, 10)
    assert plan._when("2026-12-14T10:00:00+05:00") == datetime(2026, 12, 14, 5, 0)


async def test_an_email_whose_outcome_is_unknown_counts_toward_the_day_s_limit(con):
    _, ids = await sendable(con)
    st = await sb.state()
    before = (await ctx_for(con)).sent_today
    await st.update_outbox_item(ids[0], status="failed", error="may have gone out: RuntimeError")
    assert (await ctx_for(con)).sent_today == before + 1
