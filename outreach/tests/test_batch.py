import sqlite3

import pytest
from conftest import approve, drafted, save_settings

from hunter import actions
from hunter_outreach import batch, sb


async def test_one_preview_shows_every_email_with_its_time_and_reasons(con):
    _, ids = await drafted(con)
    shown = batch.preview(con)
    assert [e["id"] for e in shown["emails"]] == ids
    first = shown["emails"][0]
    assert first["to"] == "ana@lakeview.example" and first["company"] == "Lakeview Dental" and first["person"] == "Ana Avery"
    assert first["angle"] == "Phone only booking misses evening callers" and first["sources"]
    assert "Tue 01 Dec 2026, 09:00" in first["not_before"]  # America/Chicago
    assert "3 emails to 1 person: 1 first email and 2 follow-ups" in shown["will_happen"] and "Nothing else is sent" in shown["will_happen"]


async def test_approval_marks_each_email_approved_and_logs_its_fingerprint(con):
    _, ids = await drafted(con)
    done = await approve(con, ids)
    assert set(done["approved"]) == set(ids)
    assert {r["status"] for r in sb.rows("SELECT status FROM outbox")} == {"approved"}
    marks = batch.approvals(con)
    row = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert marks[ids[0]]["fingerprint"] == batch.fingerprint(row) and marks[ids[0]]["from"] == "sam@owner.example"


@pytest.mark.parametrize("field, value", [("body", "Changed text"), ("to_email", "someone@else.example"),
                                          ("send_at", "2026-12-02T15:00:00")])
async def test_changing_any_recipient_text_or_time_after_the_preview_makes_approval_fail(con, field, value):
    _, ids = await drafted(con)
    shown = batch.preview(con, ids)
    raw = sqlite3.connect(sb.db_path())
    raw.execute(f"UPDATE outbox SET {field}=? WHERE id=?", (value, ids[1]))
    raw.commit()
    raw.close()
    with pytest.raises(ValueError, match="changed after it was shown"):
        actions.run(con, shown["preview_id"], "test")
    assert batch.approvals(con) == {}


async def test_only_the_emails_the_preview_showed_are_approved(con):
    _, ids = await drafted(con)
    await approve(con, ids[:1])
    states = {r["id"]: r["status"] for r in sb.rows("SELECT id, status FROM outbox")}
    assert states[ids[0]] == "approved" and states[ids[1]] == states[ids[2]] == "pending_review"
    with pytest.raises(ValueError, match="not drafts waiting"):
        batch.preview(con, ["no-such-id"])


async def test_changing_the_sending_address_after_the_preview_makes_approval_fail(con):
    _, ids = await drafted(con)
    shown = batch.preview(con, ids)
    save_settings(con, address="other@owner.example")
    with pytest.raises(ValueError, match="sending address changed"):
        actions.run(con, shown["preview_id"], "test")


async def test_an_email_cancelled_before_the_approval_landed_stays_cancelled(con):
    _, ids = await drafted(con)
    shown = batch.preview(con, ids)
    done = actions.run(con, shown["preview_id"], "test")
    st = await sb.state()
    await st.update_outbox_item(ids[2], status="cancelled", error="replied")
    out = await batch.after_run(con, done)
    assert {r["id"]: r["status"] for r in sb.rows("SELECT id, status FROM outbox")}[ids[2]] == "cancelled"
    assert out["approved"] == 2
    assert out["skipped"] == [{"id": ids[2], "reason": "It was already cancelled"}]
    assert "1 of the emails you approved were not marked approved" in out["next"]


async def test_an_email_edited_between_the_approval_and_the_hook_is_skipped_and_named(con):
    _, ids = await drafted(con)
    shown = batch.preview(con, ids)
    done = actions.run(con, shown["preview_id"], "test")
    st = await sb.state()
    await st.update_outbox_item(ids[1], body="Edited after the yes")
    out = await batch.after_run(con, done)
    states = {r["id"]: r["status"] for r in sb.rows("SELECT id, status FROM outbox")}
    assert states[ids[1]] == "pending_review" and states[ids[0]] == states[ids[2]] == "approved"
    assert out["approved"] == 2
    assert out["skipped"] == [{"id": ids[1], "reason": "It changed after you approved it"}]
    assert "preview them again with outreach_preview approve_emails" in out["next"]


def import_results(con, tmp_path, status, **flags):
    """Another tool's export naming Ana, imported into the brain as hunter_import would."""
    from hunter import platforms

    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date,unsubscribed\n"
                    f"ana@lakeview.example,Spring,{status},2026-10-01,{flags.get('unsubscribed', 'no')}\n")
    platforms.import_outbound(con, path, "generic")


async def test_a_draft_to_someone_who_opted_out_in_another_tool_is_left_out_and_cannot_be_included(con, tmp_path):
    await drafted(con)
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    with pytest.raises(ValueError, match="ana@lakeview.example: The address opted out in another tool's results"):
        batch.preview(con, include=["ana@lakeview.example"])


async def test_someone_who_replied_in_another_tool_is_left_out_unless_the_owner_names_them(con, tmp_path):
    _, ids = await drafted(con)
    import_results(con, tmp_path, "interested")
    with pytest.raises(ValueError, match="replied in another tool's results \\(Spring\\). Name them in include"):
        batch.preview(con)
    shown = batch.preview(con, include=[" Ana@Lakeview.example "])
    assert [e["id"] for e in shown["emails"]] == ids and shown["left_out"] == []
    assert shown["emails"][0]["also_contacted"] == [{"tool": "another tool", "campaign": "Spring",
                                                     "first_sent": "2026-10-01", "replied": True}]


async def test_a_draft_to_someone_only_emailed_by_another_tool_is_shown_with_that_contact(con, tmp_path):
    _, ids = await drafted(con)
    import_results(con, tmp_path, "sent")
    shown = batch.preview(con)
    assert [e["id"] for e in shown["emails"]] == ids and shown["left_out"] == []
    assert shown["emails"][0]["also_contacted"][0]["replied"] is False


async def test_a_left_out_person_is_never_approved_even_when_others_are(con, tmp_path):
    from conftest import DRAFTED_AT, add_company, add_person, emails, fit_company

    from hunter_outreach import drafts

    await drafted(con)
    company, account = await add_company(con, name="Harbor Dental", domain="harbor.example")
    url = fit_company(con, account, domain="harbor.example")
    await add_person(con, company, account, email="ben@harbor.example")
    assert (await drafts.save(con, account, emails(url), now=DRAFTED_AT))["saved"]
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    shown = batch.preview(con)
    assert shown["left_out"] == [{"to": "ana@lakeview.example", "reason": "The address opted out in another tool's results"}]
    assert {e["to"] for e in shown["emails"]}.isdisjoint({"ana@lakeview.example"}) and shown["emails"]


@pytest.mark.parametrize("written", ["ana+spring@lakeview.example", "Ana@WWW.Lakeview.example", "ana@lakeview.example."])
async def test_a_reply_imported_under_another_form_of_the_address_still_leaves_the_person_out(con, tmp_path, written):
    from hunter import platforms

    _, ids = await drafted(con)
    path = tmp_path / "results.csv"
    path.write_text(f"email,campaign,status,sent_date\n{written},Spring,interested,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    with pytest.raises(ValueError, match="replied in another tool's results"):
        batch.preview(con)
    shown = batch.preview(con, include=["ana+x@lakeview.example"])
    assert [e["id"] for e in shown["emails"]] == ids


async def test_a_preview_over_emails_already_approved_cannot_be_run(con):
    _, ids = await drafted(con)
    shown = batch.preview(con, ids)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE outbox SET status='approved', approved_by='you' WHERE id=?", (ids[0],))  # decided meanwhile
    raw.commit()
    raw.close()
    with pytest.raises(ValueError, match="already decided"):
        actions.run(con, shown["preview_id"], "test")


async def test_another_tool_s_contact_is_shown_under_any_form_of_the_address(con, tmp_path):
    from hunter import platforms

    await drafted(con)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nAna+spring@WWW.lakeview.example,Spring,sent,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    shown = batch.preview(con)
    assert shown["emails"][0]["also_contacted"] and shown["emails"][0]["also_contacted"][0]["campaign"] == "Spring"


async def test_a_time_already_passed_reads_as_soon_as_approved_as_the_dashboard_table_says(con):
    """Fable minor 4: one email, one date style. Its earliest time has passed (drafted 1 Dec), so the preview says it
    goes once approved, and keeps the time it had; a time to come is said as before."""
    _, ids = await drafted(con)
    first = batch.preview(con)["emails"][0]
    assert first["not_before"].startswith("As soon as approved, in the recipient's working hours")
    assert "(its earliest time, Tue 01 Dec 2026, 09:00 CST, has passed)" in first["not_before"]
    assert batch._local("2999-01-05T15:00:00", batch.ZoneInfo("America/Chicago")) == (
        "Sat 05 Jan 2999, 09:00 CST, or the recipient's next working hours after it")
