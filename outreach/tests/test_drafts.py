import json

import pytest
from conftest import (BOOKING, DRAFTED_AT, NEED_TEXT, NEEDS, add_company, add_person, buyer_fact, drafted, emails,
                      fit_company, save_settings)

from hunter import checks, needs
from hunter_outreach import drafts, sb


async def prepared(con):
    save_settings(con)
    company, account = await add_company(con)
    url = fit_company(con, account)
    await add_person(con, company, account)
    return account, url


async def test_the_context_has_the_site_the_person_the_rules_and_the_footer_hunter_adds(con):
    account, _ = await prepared(con)
    out = drafts.context(con, account)
    assert out["person"]["email"] == "ana@lakeview.example" and out["company"] == "Lakeview Dental"
    assert any(BOOKING in p["text"] for p in out["pages"]) and out["buyer_quotes"] == []
    assert "12 Harbor Road" in out["footer_added"] and len(out["rules"]) >= 4


async def test_a_good_draft_is_saved_as_three_emails_waiting_for_approval_with_the_footer_added(con):
    account, ids = await drafted(con)
    saved = {r["step"]: r for r in sb.rows("SELECT * FROM outbox ORDER BY step")}
    assert [saved[s]["status"] for s in (1, 2, 3)] == ["pending_review"] * 3
    assert saved[1]["to_email"] == "ana@lakeview.example" and saved[1]["campaign_id"] == f"hunter:{account}:1"
    assert saved[1]["body"].startswith("Hi Ana,") and saved[1]["body"].endswith(sb.DEFAULT_OPT_OUT_LINE)
    assert "Sam Rivera\n\n12 Harbor Road" in saved[1]["body"]
    assert [saved[s]["send_at"] for s in (1, 2, 3)] == ["2026-12-01T15:00:00", "2026-12-04T15:00:00", "2026-12-08T15:00:00"]
    reasons = con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_draft'").fetchone()[0]
    assert reasons == 3


async def test_a_quote_not_on_the_company_s_page_is_refused_with_the_reason(con):
    account, url = await prepared(con)
    bad = emails(url)
    bad[0]["sources"] = [{"kind": "site", "url": url, "quote": "We have a robot receptionist on duty."}]
    out = await drafts.save(con, account, bad, now=DRAFTED_AT)
    assert not out["saved"] and any("Step 1" in p for p in out["problems"])
    assert sb.rows("SELECT * FROM outbox") == []


async def test_a_draft_must_cite_the_site_and_a_buyer_when_the_brain_has_buyer_quotes(con, tmp_path):
    account, url = await prepared(con)
    fact = buyer_fact(con, tmp_path)
    without = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
    assert not without["saved"] and "Cite at least one buyer quote from the brain." in without["problems"]
    nothing = emails(url)
    for e in nothing:
        e["sources"] = []
    assert "Cite at least one quote from this company's own site." in (await drafts.save(con, account, nothing))["problems"]
    assert (await drafts.save(con, account, emails(url, buyer=fact), now=DRAFTED_AT))["saved"]


@pytest.mark.parametrize("step, field, value, problem", [
    (1, "body", "We think you will love this! " * 3, "Step 1"),
    (1, "subject", "A very long subject line that keeps on going", "Step 1"),
    (3, "body", "Hi Ana,\n\n" + "word " * 40, "Step 3"),
    (1, "angle", "", "angle"),
])
async def test_sellbird_s_style_rules_and_the_angle_are_enforced(con, step, field, value, problem):
    account, url = await prepared(con)
    bad = emails(url)
    bad[step - 1][field] = value
    out = await drafts.save(con, account, bad, now=DRAFTED_AT)
    assert not out["saved"] and any(problem in p for p in out["problems"])


async def test_exactly_three_steps_are_needed(con):
    account, url = await prepared(con)
    with pytest.raises(ValueError, match="exactly three emails"):
        await drafts.save(con, account, emails(url)[:2])


async def test_a_new_draft_replaces_an_unapproved_one_but_never_an_approved_one(con):
    account, first = await drafted(con)
    url = "https://lakeview.example/booking"
    again = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
    states = {r["id"]: r["status"] for r in sb.rows("SELECT id, status FROM outbox")}
    assert all(states[i] == "cancelled" for i in first) and all(states[i["id"]] == "pending_review" for i in again["items"])
    st = await sb.state()
    await st.update_outbox_item(again["items"][0]["id"], status="approved")
    with pytest.raises(ValueError, match="already has approved or sent emails"):
        await drafts.save(con, account, emails(url), now=DRAFTED_AT)


async def test_a_company_without_a_sendable_person_cannot_be_drafted(con):
    save_settings(con)
    company, account = await add_company(con)
    fit_company(con, account)
    await add_person(con, company, account, status="guess")
    with pytest.raises(ValueError, match="no person with an address"):
        drafts.context(con, account)


async def test_a_company_never_searched_is_told_to_find_a_person_first(con):
    save_settings(con)
    _, account = await add_company(con)
    fit_company(con, account)
    with pytest.raises(ValueError, match="Use outreach_find_person first"):
        drafts.context(con, account)


async def test_after_a_find_the_refusal_repeats_its_reason_and_says_what_would_unblock_it(con, memory_keyring):
    save_settings(con, smtp_check=False)
    company, account = await add_company(con)
    fit_company(con, account)
    await add_person(con, company, account, status="guess")
    with pytest.raises(ValueError) as error:
        drafts.context(con, account)
    said = str(error.value)
    assert "outreach_find_person first" not in said
    assert "could not be confirmed (graded guess)" in said
    assert "outreach_save_key" in said and "smtp_check" in said and "outreach_next_company" in said
    memory_keyring.set_password("hunter-outreach", "key:REOON_API_KEY", "k")
    save_settings(con, smtp_check=True)
    with pytest.raises(ValueError) as error:
        drafts.context(con, account)
    assert "outreach_save_key" not in str(error.value) and "smtp_check" not in str(error.value)
    assert "outreach_next_company" in str(error.value)


async def test_a_buyer_source_must_be_a_quote_from_a_won_deal(con, tmp_path):
    account, url = await prepared(con)
    won = buyer_fact(con, tmp_path)
    con.execute("UPDATE object SET props=json_set(props, '$.outcome', 'lost') WHERE type='deal'")
    lost = await drafts.save(con, account, emails(url, buyer=won), now=DRAFTED_AT)
    assert not lost["saved"] and f"Step 2: Fact {won} is not a quote from a deal you won." in lost["problems"]
    con.execute("UPDATE object SET props=json_set(props, '$.outcome', 'won') WHERE type='deal'")
    page_fact = con.execute("SELECT id FROM fact WHERE predicate != 'pain' LIMIT 1").fetchone()
    other = page_fact[0] if page_fact else won + 1000
    out = await drafts.save(con, account, emails(url, buyer=other), now=DRAFTED_AT)
    assert not out["saved"] and any(f"Fact {other} is not a quote" in p for p in out["problems"])
    assert (await drafts.save(con, account, emails(url, buyer=won), now=DRAFTED_AT))["saved"]


async def test_the_draft_context_says_who_else_contacted_the_person(con, tmp_path):
    from hunter import platforms

    account, _ = await prepared(con)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana@lakeview.example,Spring,sent,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    assert drafts.context(con, account)["also_contacted"] == [
        {"tool": "another tool", "campaign": "Spring", "first_sent": "2026-10-01", "replied": False}]


async def test_imported_won_deals_never_change_the_draft_context_s_patterns(con, tmp_path):
    from hunter import analyze, platforms

    account, _ = await prepared(con)
    before = drafts.context(con, account)["won_patterns"]
    lines = ["Created At,Company,Website,Work Email,First Name,Last Name,Job Title,Lead Source,Status,Employees,UTM Campaign"]
    for i in range(16):
        won = i < 8
        lines.append(f"2026-09-01,Co{i},co{i}.example,p{i}@co{i}.example,P,Q,Owner,{'Demo form' if won else 'Pricing page'},"
                     f"{'Closed won' if won else 'Closed lost'},40,")
    path = tmp_path / "inbound-many.csv"
    path.write_text("\n".join(lines) + "\n")
    platforms.import_inbound(con, path)
    assert any(p["dimension"] == "channel" for p in analyze.patterns(con)["patterns"])  # the leak, were it counted
    assert drafts.context(con, account)["won_patterns"] == before


async def test_a_crm_imported_as_hubspot_stays_in_the_draft_patterns_while_hubspot_sequences_do_not(con, tmp_path):
    from hunter import analyze, ingest, platforms

    account, _ = await prepared(con)
    rows = [{"_id": f"H{i}", "name": f"H{i}", "stage": "Closed Won" if i < 8 else "Closed Lost",
             "industry": "alpha" if i < 8 else "beta"} for i in range(16)]
    ingest.import_rows(con, "deal", rows, "hubspot")
    patterns = drafts.context(con, account)["won_patterns"]
    assert any(p["value"] == "alpha" for p in patterns)
    lines = ["Email,Campaign,Status,Sent Date"] + [f"p{i}@co{i}.example,Spring,replied,2026-10-01" for i in range(12)]
    path = tmp_path / "hubspot-seq.csv"
    path.write_text("\n".join(lines) + "\n")
    platforms.import_outbound(con, path, "hubspot")
    assert drafts.context(con, account)["won_patterns"] == patterns
    assert "hubspot (sequences)" in analyze.win_loss(con, goal="replied")["counted_by_source"]


async def test_a_draft_approved_while_a_new_one_is_saved_is_never_cancelled(con, monkeypatch):
    import sqlite3

    from conftest import DRAFTED_AT, drafted, emails
    from hunter_outreach import drafts, sb

    account, ids = await drafted(con)
    real = sb.state

    async def approved_meanwhile(*args, **kwargs):  # the owner's approval lands between the read and the cancel
        raw = sqlite3.connect(sb.db_path())
        raw.execute("UPDATE outbox SET status='approved', approved_by='you' WHERE id=?", (ids[0],))
        raw.commit()
        raw.close()
        return await real(*args, **kwargs)

    monkeypatch.setattr(sb, "state", approved_meanwhile)
    with pytest.raises(ValueError, match="changed"):
        await drafts.save(con, account, emails(), now=DRAFTED_AT)
    monkeypatch.setattr(sb, "state", real)
    assert sb.rows("SELECT status FROM outbox WHERE id=?", (ids[0],))[0]["status"] == "approved"


CONTACT = "https://lakeview.example/contact"


async def test_the_context_carries_need_evidence_and_cautions_but_never_a_sign_not_seen(con):
    account, _ = await prepared(con)
    before = drafts.context(con, account)
    assert before["need_evidence"] == [] and before["need_caution"] == [] and drafts.NEED_RULE not in before["rules"]
    needs.save_set(con, NEEDS, "x", "test")
    checks.save_page(con, account, CONTACT, NEED_TEXT)
    con.commit()
    needs.record(con, account, [
        {"slug": "voicemail_language", "state": "evidenced", "quote": "If we miss your call, please leave a message",
         "url": CONTACT},
        {"slug": "answering_service", "state": "met", "quote": "Our 24/7 answering service takes your call",
         "url": CONTACT},
        {"slug": "call_to_book", "state": "not_found"},
    ], "agent")
    out = drafts.context(con, account)
    assert out["need_evidence"] == [{"signal": NEEDS[0]["question"],
                                     "quote": "If we miss your call, please leave a message", "url": CONTACT}]
    assert [c["quote"] for c in out["need_caution"]] == ["Our 24/7 answering service takes your call"]
    shown = json.dumps(out)
    assert "not_found" not in shown and "pages_read" not in shown and NEEDS[1]["question"] not in shown
    assert drafts.NEED_RULE in out["rules"] and "Never mention a sign that was not seen" in drafts.NEED_RULE


async def test_a_person_sellbird_keeps_at_another_company_never_reaches_this_company_s_draft(con):
    save_settings(con)
    first, first_account = await add_company(con)
    fit_company(con, first_account)
    await add_person(con, first, first_account, email="frontdesk@shared.example")
    second, second_account = await add_company(con, name="Harbor Dental", domain="harbor.example")
    fit_company(con, second_account, domain="harbor.example")
    pid = await add_person(con, second, second_account, email="frontdesk@shared.example")  # Sellbird keeps one row
    assert sb.rows("SELECT company_id FROM prospects WHERE id=?", (pid,))[0]["company_id"] == first
    assert drafts.context(con, first_account)["person"]["email"] == "frontdesk@shared.example"
    with pytest.raises(ValueError, match="has no person with an address that can be emailed.*another company"):
        drafts.context(con, second_account)
