import csv
import io
import sqlite3
from pathlib import Path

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


# --- the action ---------------------------------------------------------------------------------


def out_folder(tmp_path):
    """A folder of the owner's for the export, apart from the test's Hunter folder."""
    folder = tmp_path / "Desktop"
    folder.mkdir(exist_ok=True)
    return folder


async def run_export(con, preview):
    from hunter import actions

    done = actions.run(con, preview["preview_id"], "test")
    return await export.after_run(con, done)


def statuses():
    return [r["status"] for r in sb.rows("SELECT status FROM outbox ORDER BY id")]


async def test_the_preview_shows_every_lead_and_word_and_says_hunter_s_checks_stop_at_the_file(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    lead = shown["leads"][0]
    assert lead["to"] == "ana@haulier1.example" and [e["step"] for e in lead["emails"]] == [1, 2, 3]
    body = sb.rows("SELECT body FROM outbox WHERE step=1")[0]["body"]
    assert lead["emails"][0]["body"] == body
    said = shown["will_happen"]
    assert "This writes 1 lead from plan 1 version 1 in Instantly's upload layout" in said
    assert "cancels their 3 drafts in Hunter's own outbox" in said and "not Hunter's six send checks" in said
    assert "personal data" in said and shown["files"]["csv"].endswith("instantly-plan1-" + export.today() + ".csv")
    assert statuses() == ["pending_review"] * 3 and not list(out_folder(tmp_path).iterdir())


async def test_the_run_writes_three_files_cancels_the_drafts_and_logs_the_export(con, tmp_path):
    await approved_plan(con)
    _, arm = await planned_draft(con)
    out = await run_export(con, export.preview(con, {"plan_id": 1, "layout": "smartlead", "folder": str(out_folder(tmp_path))}))
    assert out["written"] and out["leads"] == 1 and out["drafts_cancelled"] == 3
    files = sorted(p.name for p in out_folder(tmp_path).iterdir())
    day = export.today()
    assert files == [f"smartlead-plan1-{day}-do-not-contact.csv", f"smartlead-plan1-{day}-sequence.txt",
                     f"smartlead-plan1-{day}.csv"]
    rows = list(csv.DictReader((out_folder(tmp_path) / f"smartlead-plan1-{day}.csv").open(newline="")))
    assert rows[0]["email"] == "ana@haulier1.example" and rows[0]["hunter_plan"] == "1.1"
    assert statuses() == ["cancelled"] * 3
    assert {r["error"] for r in sb.rows("SELECT error FROM outbox")} == {"exported to Smartlead"}
    logged = con.execute("SELECT payload FROM event WHERE type='campaign_exported'").fetchall()
    assert len(logged) == 1 and '"leads": [{"email": "ana@haulier1.example", "arm": "' + arm["id"] in logged[0][0]


async def test_after_the_export_hunter_never_sends_to_that_person(con, tmp_path):
    from hunter_outreach import batch, sendcheck

    await approved_plan(con)
    await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    with pytest.raises(ValueError, match="There are no drafts to approve"):
        batch.preview(con)
    assert sendcheck.stop_reason(con, "ana@haulier1.example") == "The address was exported to Instantly for plan 1"
    assert batch.left_out(con, [{"to_email": "ana@haulier1.example"}])[1][0]["reason"].startswith("The address was exported")


REFUSALS = {"draft": export.CHANGED, "name": export.CHANGED, "blocked": "No lead of plan 1 is ready to export",
            "plan": "There is no approved plan to export", "git": "inside a Git working tree"}


@pytest.mark.parametrize("change", ["draft", "name", "blocked", "plan", "git"])
async def test_anything_changed_after_the_preview_makes_the_run_refuse_and_write_nothing(con, tmp_path, change):
    from hunter import actions

    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    if change == "draft":
        edit(sb.rows("SELECT id FROM outbox WHERE step=3")[0]["id"], subject="A new subject")
    elif change == "name":
        raw = sqlite3.connect(sb.db_path())
        raw.execute("UPDATE companies SET name='Renamed Ltd'")
        raw.commit()
        raw.close()
    elif change == "blocked":
        import_results(con, tmp_path, "ana@haulier1.example", "unsubscribed", unsubscribed="yes")
    elif change == "plan":
        actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    else:
        (out_folder(tmp_path) / ".git").mkdir()
    with pytest.raises(ValueError, match=REFUSALS[change]):
        actions.run(con, shown["preview_id"], "test")
    assert statuses() == ["pending_review"] * 3
    assert not [p for p in out_folder(tmp_path).iterdir() if p.suffix in (".csv", ".txt")]


async def test_a_failure_after_writing_removes_the_files_and_leaves_the_drafts_as_they_were(con, tmp_path, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "lemlist", "folder": str(out_folder(tmp_path))})

    async def broken(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sb, "cancel_drafts", broken)
    out = await run_export(con, shown)
    assert not out["written"] and "database is locked" in out["error"]
    assert list(out_folder(tmp_path).iterdir()) == [] and statuses() == ["pending_review"] * 3
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='campaign_export_failed'").fetchone()[0] == 1
    assert platforms.exported(con) == {}  # the export logged before the cancel is voided: it stops nothing


async def test_cancelling_the_drafts_is_all_or_none(con):
    await approved_plan(con)
    await planned_draft(con)
    st = await sb.state()
    ids = [r["id"] for r in sb.rows("SELECT id FROM outbox ORDER BY id")]
    await st.approve_outbox(ids[0])
    assert not await sb.cancel_drafts(st, ids, "exported to Instantly")
    assert statuses() == ["approved", "pending_review", "pending_review"]


async def test_the_run_never_overwrites_a_file_already_there(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "generic", "folder": str(out_folder(tmp_path))})
    (out_folder(tmp_path) / f"generic-plan1-{export.today()}.csv").write_text("the owner's own file")
    out = await run_export(con, shown)
    assert out["files"]["csv"].endswith(f"generic-plan1-{export.today()}-2.csv")
    assert (out_folder(tmp_path) / f"generic-plan1-{export.today()}.csv").read_text() == "the owner's own file"


async def test_export_refuses_without_settings_a_plan_a_layout_or_a_ready_lead(con, tmp_path):
    with pytest.raises(ValueError, match="Save the outreach settings first"):
        export.preview(con, {"plan_id": 1, "layout": "instantly"})
    await approved_plan(con)
    save_settings(con)
    with pytest.raises(ValueError, match="layout is one of: instantly, smartlead, lemlist, generic"):
        export.preview(con, {"plan_id": 1, "layout": "apollo"})
    with pytest.raises(ValueError, match="Plan 2 is not the approved plan"):
        export.preview(con, {"plan_id": 2, "layout": "instantly"})
    with pytest.raises(ValueError, match="No lead of plan 1 is ready to export"):
        export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})


async def test_the_demo_refuses_an_export(con):
    from hunter import ingest

    await approved_plan(con)
    await planned_draft(con)
    ingest.mark_demo(con)  # the demo is marked by its loader, not by a source named sample (audit I7)
    with pytest.raises(ValueError, match="The demo is on"):
        export.preview(con, {"plan_id": 1, "layout": "instantly"})


async def test_the_tool_s_results_imported_later_are_linked_to_the_plan_and_arm(con, tmp_path):
    await approved_plan(con)
    _, arm = await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    results = tmp_path / "instantly-results.csv"
    day = platforms.exported(con)["ana@haulier1.example"][0]["day"]  # the log's UTC day, not the machine's local date
    results.write_text("Email,Campaign,Lead Status,Last Contacted\n"
                       f"ana@haulier1.example,Plan 1 haulage,Interested,{day}\n")
    platforms.import_outbound(con, results)
    row = next(h for h in platforms.history(con) if h["email"] == "ana@haulier1.example")
    assert row["via_export"] == {"tool": "instantly", "plan": 1, "version": 1, "arm": arm["id"]}
    assert row["source"] == "instantly"


def test_outreach_preview_lists_export_campaign_and_the_tool_list_is_unchanged():
    from hunter_outreach import mcp_server, registry

    assert "export_campaign" in mcp_server.OUTREACH_ACTIONS and "export_campaign" in registry.HOOKS
    doc = " ".join(mcp_server.outreach_preview.__doc__.split())
    assert "export_campaign (plan_id, layout: instantly, smartlead, lemlist or generic, folder, include)" in doc
    assert len(mcp_server.TOOLS) == 21


async def test_exporting_the_same_plan_again_finds_no_lead_and_says_why(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    with pytest.raises(ValueError, match="No lead of plan 1 is ready to export"):
        export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})


async def test_two_interleaved_exports_each_write_their_own_run(con, tmp_path):
    from hunter import actions

    await approved_plan(con)
    await planned_draft(con)
    a = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    b = export.preview(con, {"plan_id": 1, "layout": "lemlist", "folder": str(out_folder(tmp_path))})
    done_a = actions.run(con, a["preview_id"], "test")
    done_b = actions.run(con, b["preview_id"], "test")  # the later run is logged before the earlier one is written
    out = await export.after_run(con, done_a)
    assert out["written"] and Path(out["files"]["csv"]).name.startswith("instantly-")
    later = await export.after_run(con, done_b)
    assert not later["written"]  # its leads were exported by the first
    logged = con.execute("SELECT payload FROM event WHERE type='campaign_exported'").fetchall()
    assert len(logged) == 1 and a["preview_id"] in logged[0][0]


async def test_a_cancel_that_fails_leaves_no_stop_and_no_files_and_one_that_works_keeps_its_stop(con, tmp_path, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    real = sb.cancel_drafts

    async def refused(*args):
        return False

    monkeypatch.setattr(sb, "cancel_drafts", refused)
    out = await run_export(con, shown)
    assert not out["written"] and platforms.exported(con) == {} and list(out_folder(tmp_path).iterdir()) == []
    monkeypatch.setattr(sb, "cancel_drafts", real)
    again = await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    assert again["written"] and list(platforms.exported(con)) == ["ana@haulier1.example"]


async def test_a_locked_database_after_the_cancel_cannot_lose_the_stop(con, tmp_path, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    real = sb.cancel_drafts

    async def cancel_then_lock(*args):
        done = await real(*args)
        monkeypatch.setattr(export, "log", lambda *a, **k: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
        return done

    monkeypatch.setattr(sb, "cancel_drafts", cancel_then_lock)
    out = await run_export(con, shown)
    assert out["written"] and statuses() == ["cancelled"] * 3
    assert list(platforms.exported(con)) == ["ana@haulier1.example"]


@pytest.mark.parametrize("field, before", [("subject", "\t"), ("subject", "\r"), ("body", "\t=SUM(1) ")])
async def test_a_tab_or_carriage_return_at_the_start_holds_the_lead_even_before_stripping(con, field, before):
    await approved_plan(con)
    await planned_draft(con)
    row = sb.rows("SELECT * FROM outbox WHERE step=2")[0]
    edit(row["id"], **{field: before + row[field]})
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and "may run as a formula" in left[0]["reason"]


async def test_an_arm_name_that_starts_like_a_formula_holds_the_lead(con, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    monkeypatch.setattr(plan, "arm_name", lambda v, arm: "=HYPERLINK(1)")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and "may run as a formula" in left[0]["reason"]


async def test_the_do_not_contact_file_quotes_a_value_a_spreadsheet_could_run_and_the_run_says_so(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    save_settings(con, do_not_contact=["rival.example"])
    log(con, "do_not_contact_added", "hunter", value="=cmd@x.example", kind="address", source="instantly")
    con.commit()
    out = await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    text = Path(out["files"]["do_not_contact"]).read_text()
    assert "\n'=cmd@x.example\n" in text and "\nrival.example\n" in text and out["do_not_contact_quoted"] == ["=cmd@x.example"]


async def test_a_failure_to_remove_a_file_still_logs_the_failure(con, tmp_path, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "lemlist", "folder": str(out_folder(tmp_path))})

    async def broken(*args):
        raise sqlite3.OperationalError("database is locked")

    def stuck(self, missing_ok=False):
        raise PermissionError("not allowed")

    monkeypatch.setattr(sb, "cancel_drafts", broken)
    monkeypatch.setattr(Path, "unlink", stuck)
    out = await run_export(con, shown)
    assert not out["written"] and "could not be removed" in out["next"]
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='campaign_export_failed'").fetchone()[0] == 1


async def test_drafts_made_with_no_plan_are_not_exported(con, tmp_path):
    from hunter import actions

    await approved_plan(con)
    await planned_draft(con)
    actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    with pytest.raises(ValueError, match="There is no approved plan to export"):
        export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})


async def test_a_lead_whose_draft_address_no_longer_matches_the_person_s_is_left_out_as_check_2_holds_it(con):
    await approved_plan(con)
    await planned_draft(con, 1)
    raw = sqlite3.connect(sb.db_path())
    raw.execute("UPDATE prospects SET email='ana.new@haulier1.example' WHERE email='ana@haulier1.example'")
    raw.commit()
    raw.close()
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and left == [{"to": "ana@haulier1.example", "company": "Haulier 1 Ltd",
                                     "reason": "the address no longer matches the person's"}]


def test_the_do_not_contact_file_is_proper_csv_whatever_a_value_holds():
    values = ['a"b@x.example', "c,d@x.example", "=cmd@x.example", "plain.example"]
    text, quoted = export.guarded(values)
    assert list(csv.reader(io.StringIO(text))) == [["email_or_domain"], *[[v] for v in values[:2]], ["'=cmd@x.example"],
                                                    ["plain.example"]]
    assert quoted == ["=cmd@x.example"]


@pytest.mark.parametrize("written", ["ana+spring@haulier1.example", "Ana@WWW.Haulier1.example", "ana@haulier1.example."])
async def test_a_reply_imported_under_another_form_of_the_address_leaves_the_lead_out(con, tmp_path, written):
    await approved_plan(con)
    await planned_draft(con, 1)
    path = tmp_path / "results.csv"
    path.write_text(f"email,campaign,status,sent_date\n{written},Spring,interested,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and left[0]["reason"].startswith("they replied in another tool's results")
    leads, left = export.select(con, plan.current(con), include=["ANA+x@haulier1.example"])
    assert [l["email"] for l in leads] == ["ana@haulier1.example"] and left == []


async def test_every_field_the_run_returns_is_documented_in_the_tool_reference(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    out = await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    docs = Path(__file__).resolve().parents[2] / "docs" / "tools.md"
    row = next(line for line in docs.read_text().splitlines() if line.startswith("| `export_campaign` |"))
    assert [k for k in out if f"`{k}`" not in row] == []


async def test_the_exported_files_can_be_read_only_by_the_owner(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "generic", "folder": str(out_folder(tmp_path))}))
    modes = {p.name: p.stat().st_mode & 0o777 for p in out_folder(tmp_path).iterdir()}
    assert modes and set(modes.values()) == {0o600}, modes
