import csv
import io
import sqlite3

import pytest
from conftest import DRAFTED_AT, approved_plan, arm_emails, planned_company, save_settings

from hunter import platforms
from hunter.store import log
from hunter_outreach import drafts, export, plan, sb


async def planned_draft(con, n=1):
    """Under the approved plan: a company that fits, its person, and three saved drafts on its arm. (account, arm)."""
    account, url = await planned_company(con, name=f"Haulier {n} Ltd", domain=f"haulier{n}.example",
                                         email=f"ana@haulier{n}.example")
    arm = drafts.context(con, account)["arm"]
    out = await drafts.save(con, account, arm_emails(url, arm), now=DRAFTED_AT)
    assert out["saved"], out
    return account, arm


def import_results(con, tmp_path, email, status, **flags):
    path = tmp_path / f"results-{status}.csv"
    path.write_text("email,campaign,status,sent_date,unsubscribed\n"
                    f"{email},Spring,{status},2026-10-01,{flags.get('unsubscribed', 'no')}\n")
    platforms.import_outbound(con, path, "generic")


def edit(item_id, **fields):
    raw = sqlite3.connect(sb.db_path())
    for name, value in fields.items():
        raw.execute(f"UPDATE outbox SET {name}=? WHERE id=?", (value, item_id))
    raw.commit()
    raw.close()


# --- who goes in -------------------------------------------------------------------------------


async def test_a_lead_is_one_person_s_three_waiting_drafts_on_a_live_arm(con):
    _, v = await approved_plan(con)
    _, arm = await planned_draft(con)
    leads, left = export.select(con, plan.current(con))
    assert left == [] and len(leads) == 1
    lead = leads[0]
    assert (lead["email"], lead["company"], lead["domain"], lead["arm"]) == (
        "ana@haulier1.example", "Haulier 1 Ltd", "haulier1.example", arm["id"])
    assert [e["step"] for e in lead["emails"]] == [1, 2, 3] and len(lead["fingerprints"]) == 3
    assert lead["arm_name"] == plan.arm_name(v, next(a for a in v["arms"] if a["id"] == arm["id"]))


async def test_people_another_tool_stopped_or_who_replied_there_are_left_out_with_the_reason(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con, 1)
    await planned_draft(con, 2)
    import_results(con, tmp_path, "ana@haulier1.example", "unsubscribed", unsubscribed="yes")
    import_results(con, tmp_path, "ana@haulier2.example", "interested")
    leads, left = export.select(con, plan.current(con))
    assert leads == []
    assert [x["reason"] for x in left] == [
        "the address opted out in another tool's results",
        "they replied in another tool's results (Spring); name them in include to export them anyway"]
    leads, left = export.select(con, plan.current(con), include=["ANA@haulier2.example"])
    assert [l["email"] for l in leads] == ["ana@haulier2.example"] and len(left) == 1


async def test_someone_already_exported_or_on_a_do_not_contact_list_is_left_out(con):
    await approved_plan(con)
    await planned_draft(con, 1)
    await planned_draft(con, 2)
    await planned_draft(con, 3)
    log(con, "campaign_exported", "chat", plan=1, version=1, layout="lemlist", files=[], preview_id="1-x",
        leads=[{"email": "ana@haulier1.example", "arm": "arm-x"}])
    con.commit()
    save_settings(con, do_not_contact=["haulier2.example"])
    st = await sb.state()
    await st.add_suppression("address", "ana@haulier3.example", "manual", "owner")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and [x["reason"] for x in left] == [
        "the address was exported to lemlist for plan 1", "the address is on your do-not-contact list",
        "the address is on do-not-contact in the outreach records"]


@pytest.mark.parametrize("field, before, reason", [
    ("subject", "=HYPERLINK(1) ", "may run as a formula"),
    ("subject", "+44 ", "may run as a formula"),
    ("body", "{{first_name}}, ", "{{ or }}"),
])
async def test_a_formula_cell_or_a_variable_holds_the_lead_and_its_text_is_never_changed(con, field, before, reason):
    await approved_plan(con)
    await planned_draft(con)
    row = sb.rows("SELECT * FROM outbox WHERE step=2")[0]
    item, value = row["id"], before + row[field]
    edit(item, **{field: value})
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and reason in left[0]["reason"]
    assert sb.rows("SELECT * FROM outbox WHERE id=?", (item,))[0][field] == value


async def test_emails_without_the_current_opt_out_line_are_held(con):
    await approved_plan(con)
    await planned_draft(con)
    save_settings(con, opt_out_line="Write back with the word stop and we will not email you again.")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and "opt-out line or postal address" in left[0]["reason"]


async def test_drafts_from_another_plan_version_or_with_no_plan_are_not_leads(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    other = {**v, "version": v["version"] + 1}
    assert export.select(con, other) == ([], [])


# --- the files -------------------------------------------------------------------------------


def test_each_layout_s_columns_are_exact():
    assert export.headers("instantly") == [
        "email", "first_name", "last_name", "company_name", "website", "hunter_subject_1", "hunter_subject_2",
        "hunter_subject_3", "hunter_body_1", "hunter_body_2", "hunter_body_3", "hunter_plan", "hunter_arm"]
    assert export.headers("smartlead") == export.headers("instantly")
    assert export.headers("lemlist")[:5] == ["email", "firstName", "lastName", "companyName", "companyDomain"]
    assert export.headers("generic") == [
        "email", "first_name", "last_name", "company", "domain", "step_1_subject", "step_1_body", "step_1_day",
        "step_2_subject", "step_2_body", "step_2_day", "step_3_subject", "step_3_body", "step_3_day", "plan", "arm"]


async def test_the_csv_holds_each_approved_word_and_keeps_line_breaks_in_quoted_cells(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    leads, _ = export.select(con, v)
    for layout in export.LAYOUTS:
        rows = list(csv.DictReader(io.StringIO(export.table(layout, v, leads))))
        assert len(rows) == 1
        body = "step_1_body" if layout == "generic" else "hunter_body_1"
        assert rows[0][body] == leads[0]["emails"][0]["body"] and "\n" in rows[0][body]
    generic = list(csv.DictReader(io.StringIO(export.table("generic", v, leads))))[0]
    assert (generic["step_1_day"], generic["step_2_day"], generic["step_3_day"], generic["plan"]) == ("0", "3", "7", "1.1")


async def test_the_sequence_file_holds_only_variables_for_a_tool_and_every_step_for_the_generic_layout(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    leads, _ = export.select(con, v)
    vendor = export.sequence_text("instantly", v, leads, "2026-12-15")
    assert "Body: {{hunter_body_1}}" in vendor and "Step 2, on day 3" in vendor and "not confirmed" in vendor
    assert leads[0]["emails"][0]["body"] not in vendor
    generic = export.sequence_text("generic", v, leads, "2026-12-15")
    assert all(e["body"] in generic for e in leads[0]["emails"]) and "{{" not in generic
    assert "its own sending rules apply, not Hunter's send checks" in generic


def test_a_folder_inside_a_git_working_tree_is_refused(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    (tmp_path / "repo" / "out").mkdir()
    with pytest.raises(ValueError, match="inside a Git working tree"):
        export.folder_for(str(tmp_path / "repo" / "out"))
    with pytest.raises(ValueError, match="There is no folder at"):
        export.folder_for(str(tmp_path / "nowhere"))


def test_the_default_folder_is_the_workspace_s_exports_folder(con):
    from hunter import store

    assert export.folder_for(None) == (store.workspace_dir() / "exports").resolve()


def test_an_existing_file_is_never_overwritten(tmp_path):
    first = export.file_names(tmp_path, "instantly", 3, "2026-12-15")
    assert first["csv"].name == "instantly-plan3-2026-12-15.csv"
    first["sequence"].write_text("an earlier export")
    second = export.file_names(tmp_path, "instantly", 3, "2026-12-15")
    assert second["csv"].name == "instantly-plan3-2026-12-15-2.csv"
    assert second["do_not_contact"].name == "instantly-plan3-2026-12-15-2-do-not-contact.csv"


async def test_the_do_not_contact_file_lists_every_address_and_domain_hunter_will_not_email(con, tmp_path):
    save_settings(con, do_not_contact=["rival.example"])
    st = await sb.state()
    await st.add_suppression("address", "ann@ash.example", "opted_out", "reply")
    import_results(con, tmp_path, "bo@birch.example", "unsubscribed", unsubscribed="yes")
    assert export.do_not_contact(con) == ["ann@ash.example", "bo@birch.example", "rival.example"]


def test_a_symlink_in_the_folder_is_never_written_through(tmp_path):
    folder, elsewhere = tmp_path / "out", tmp_path / "elsewhere"
    folder.mkdir()
    elsewhere.mkdir()
    (folder / "instantly-plan3-2026-12-15.csv").symlink_to(elsewhere / "target.csv")
    names = export.file_names(folder, "instantly", 3, "2026-12-15")
    assert names["csv"].name == "instantly-plan3-2026-12-15-2.csv"
    assert all(p.resolve().parent == folder.resolve() for p in names.values())


def test_a_folder_that_is_a_symlink_into_a_git_working_tree_is_refused(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    (tmp_path / "repo" / "out").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "repo" / "out")
    with pytest.raises(ValueError, match="inside a Git working tree"):
        export.folder_for(str(tmp_path / "link"))
