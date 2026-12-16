import csv
import json
import sqlite3
from pathlib import Path

import pytest
from conftest import DEALS, write_csv

from hunter import platforms

FIXTURES = Path(__file__).parent / "fixtures" / "platforms"
LAYOUT_FILES = {"instantly": "instantly.csv", "smartlead": "smartlead.csv", "lemlist": "lemlist.csv",
                "apollo": "apollo.csv", "hubspot": "hubspot-sequences.csv"}
# Headers of exports a CRM or form tool gives, with no outbound results in them.
CRM_HEADERS = [
    ["Record ID", "Deal Name", "Deal Stage", "Amount", "Close Date", "Associated Company", "Company Domain"],
    ["Record ID", "First Name", "Last Name", "Email", "Lead Status", "Lifecycle Stage", "Original Source"],
    ["Opportunity ID", "Opportunity Name", "StageName", "Amount", "CloseDate", "Account Name", "Lead Source"],
    ["Record ID", "Company name", "Company Domain Name", "Industry", "Number of Employees", "Country/Region"],
    ["Email", "Status", "Subject", "Comment", "Ticket ID", "Created"],
]


@pytest.mark.parametrize("layout, file", sorted(LAYOUT_FILES.items()))
def test_each_tool_s_fixture_is_detected_as_its_own_layout_and_no_other(layout, file):
    assert platforms.detect(platforms.headers_of(FIXTURES / file)) == [layout]
    assert platforms.claims(FIXTURES / file)


def test_the_generic_and_inbound_fixtures_match_no_signature():
    for file in ("generic-outbound.csv", "inbound.csv"):
        assert not platforms.claims(FIXTURES / file)


def test_no_crm_export_and_no_other_fixture_is_read_as_another_tool_s_export(tmp_path):
    from hunter import sample

    for headers in [*CRM_HEADERS, list(DEALS[0])]:
        assert platforms.detect(headers) == [], headers
    sample.generate(tmp_path / "sample")
    others = [p for p in (Path(__file__).parent / "fixtures").rglob("*.csv") if "platforms" not in p.parts]
    for path in [*(tmp_path / "sample").rglob("*.csv"), *others, write_csv(tmp_path / "deals.csv", DEALS)]:
        assert not platforms.claims(path), path


def test_matching_ignores_case_spaces_at_either_end_and_underscores_or_dashes():
    assert platforms.detect(["  EMAIL ", "lead-status", "campaign_name"]) == ["instantly"]
    assert platforms.norm(" Lead_Status ") == platforms.norm("lead-status") == "lead status"


def test_headers_that_match_two_layouts_are_reported_as_both():
    both = ["Email", "Lead Status", "Campaign", "lead_category", "campaign_name"]
    assert platforms.detect(both) == ["instantly", "smartlead"]


def test_a_hubspot_sequence_export_with_a_replied_column_is_not_also_read_as_apollo():
    assert platforms.detect(["Email", "Sequence", "Enrollment status", "Replied"]) == ["hubspot"]
    assert platforms.detect(["Email", "Sequence", "Replied"]) == ["apollo"]


GENERIC = platforms.LAYOUTS["generic"]


def read(**cells):
    """One row of the generic layout, read; only the columns given exist in the file."""
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", *cells])
    return platforms.read_outbound(cols, {"email": "ana@aspen.example", **cells})


@pytest.mark.parametrize("value, expected", [
    ("yes", "yes"), ("TRUE", "yes"), ("1", "yes"), ("3", "yes"), ("2026-03-02", "yes"),
    ("no", "no"), ("false", "no"), ("0", "no"), ("", "no"), ("maybe", None),
])
def test_a_flag_is_yes_no_or_unreadable(value, expected):
    assert platforms.flag(value) == expected


@pytest.mark.parametrize("status, replied, interested, meeting", [
    (s, True, True, False) for s in ("interested", "positive", "meeting request", "hot")
] + [
    (s, True, True, True) for s in ("meeting booked", "meeting scheduled", "booked meeting", "demoed")
] + [
    (s, True, False, False) for s in ("not interested", "negative", "wrong person", "not now")
] + [
    (s, True, False, False) for s in ("replied", "completed with reply")
])
def test_each_reply_status_means_what_the_table_says(status, replied, interested, meeting):
    row = read(status=status)
    assert (row["sent"], row["replied"], row["interested"], row["meeting"]) == (True, replied, interested, meeting)


@pytest.mark.parametrize("status", ["out of office", "Auto-Reply", "automated_reply"])
def test_an_auto_reply_is_not_a_reply(status):
    row = read(status=status)
    assert row["auto_reply"] and row["sent"] and not row["replied"]


@pytest.mark.parametrize("status", ["unsubscribed", "do not contact", "opted out"])
def test_an_unsubscribe_is_never_a_reply(status):
    row = read(status=status, replied="yes")
    assert row["unsubscribed"] and not row["replied"] and row["disagree"] == 1


@pytest.mark.parametrize("status", ["bounced", "invalid", "bounce"])
def test_a_bounce_status_is_a_bounce(status):
    assert read(status=status)["bounced"]


@pytest.mark.parametrize("status, sent", [(s, True) for s in ("contacted", "active", "in progress", "completed", "finished", "sent")]
                         + [(s, False) for s in ("not yet contacted", "paused", "draft", "not started")])
def test_a_sending_status_says_whether_it_was_sent_and_never_that_they_replied(status, sent):
    row = read(status=status)
    assert row["sent"] is sent and not row["replied"] and not row["unreadable"]


def test_an_unknown_status_makes_the_row_unreadable_and_is_reported_as_written():
    row = read(status="Pending Review", replied="yes")
    assert row["unreadable"] and ["status", "Pending Review"] in row["unread"]
    assert platforms.combine([row])["unreadable"] and not platforms.combine([row])["replied"]


def test_a_meeting_without_a_reply_is_not_a_meeting_and_interest_needs_a_reply_too():
    row = read(replied="no", meeting="yes", interested="yes")
    assert not row["replied"] and not row["meeting"] and not row["interested"]


def test_an_explicit_flag_wins_over_the_status_and_the_disagreement_is_counted():
    row = read(status="interested", interested="no")
    assert row["replied"] and not row["interested"] and row["disagree"] == 1


def test_an_unreadable_flag_or_date_is_reported_and_left_empty():
    row = read(replied="sometimes", sent_date="last spring")
    assert ["replied", "sometimes"] in row["unread"] and ["sent date", "last spring"] in row["unread"]
    assert not row["replied"] and row["sent_date"] is None


def test_without_a_status_or_send_date_a_row_is_not_counted_as_sent():
    assert read()["sent"] is None and read(sent_date="")["sent"] is False and read(sent_date="2026-08-02")["sent"]


def test_columns_are_read_ignored_with_a_reason_or_unknown():
    spec = platforms.LAYOUTS["instantly"]
    cols = platforms.columns_of(spec["columns"], spec["ignored"], platforms.headers_of(FIXTURES / "instantly.csv"))
    assert cols["fields"]["email"] == "Email" and cols["fields"]["status"] == "Lead Status"
    assert cols["extra"] == {"Industry": ("account", "industry")}
    assert cols["ignored"] == [{"column": "Open Count", "reason": "opens are not reliable"},
                               {"column": "Click Count", "reason": "clicks are not used"}]
    assert cols["unknown"] == ["Personalization"]


def test_rows_per_step_and_one_row_per_person_give_the_same_person():
    per_step = [read(step="1", sent_date="2026-04-01", status="sent", template="A"),
                read(step="2", sent_date="2026-04-04", status="interested", template="B")]
    per_person = [read(step="2", sent_date="2026-04-04", status="interested", template="A")]
    a, b = platforms.combine(per_step), platforms.combine(per_person)
    assert (a["sent"], a["replied"], a["interested"], a["steps_sent"], a["reply_step"]) == (True, True, True, 2, 2)
    assert {k: a[k] for k in ("sent", "replied", "interested", "steps_sent", "reply_step")} == \
           {k: b[k] for k in ("sent", "replied", "interested", "steps_sent", "reply_step")}
    assert a["template"] == "A" and a["first_sent"] == "2026-04-01"


def test_a_reply_text_column_is_ignored_with_its_reason():
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", "Reply Text"])
    assert cols["ignored"] == [{"column": "Reply Text", "reason": "reply text is not read in this version"}]


# --- importing outbound history ---------------------------------------------------------

EXPECTED = {  # what each fixture was built to give
    "instantly.csv": dict(layout="instantly", rows=10, skipped_no_email=1, people=9, campaigns=2, sent=7, replied=2,
                          interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=1,
                          unreadable={"status": {"Pending Review": 1}}, unknown=["Personalization"], deals=6),
    "smartlead.csv": dict(layout="smartlead", rows=12, skipped_no_email=1, people=9, campaigns=1, sent=8, replied=3,
                          interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                          unreadable={"status": {"Wrong Campaign": 1}}, unknown=["lead_owner"], deals=7),
    "lemlist.csv": dict(layout="lemlist", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7, replied=2,
                        interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                        unreadable={"status": {"reviewed": 1}}, unknown=["icebreaker"], deals=6),
    "apollo.csv": dict(layout="apollo", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7, replied=2,
                       interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                       unreadable={"status": {"Snoozed": 1}}, unknown=["Lead Owner"], deals=6),
    "hubspot-sequences.csv": dict(layout="hubspot", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7,
                                  replied=2, interested=1, meetings=1, bounced=1, unsubscribed=1, auto_replies=1,
                                  not_sent=0, unreadable={"status": {"Unenrolled manually": 1}},
                                  unknown=["Contact owner"], deals=6),
    "generic-outbound.csv": dict(layout="generic", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7,
                                 replied=2, interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1,
                                 not_sent=0, unreadable={"status": {"archived": 1}}, unknown=["notes"], deals=6),
}


def deals(con, source):
    return {r["key"]: json.loads(r["props"]) for r in con.execute(
        "SELECT key, props FROM object WHERE type='deal' AND key LIKE ?", (f"{source}:%",))}


def snapshot(con):
    return {table: con.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ("source_record", "object", "link", "event")}


@pytest.mark.parametrize("file", sorted(EXPECTED))
def test_each_fixture_imports_with_the_counts_it_was_built_to_give(con, file):
    want = dict(EXPECTED[file])
    out = platforms.import_outbound(con, FIXTURES / file, "generic" if file.startswith("generic") else None)
    assert len(deals(con, want["layout"])) == want.pop("deals")
    assert out["columns"]["unknown"] == want.pop("unknown")
    assert {k: out[k] for k in want} == want
    assert out["disagreements"] == 0 and out["merged_rows"] == 0
    assert all(i["reason"] in (platforms.OPENS, platforms.CLICKS) for i in out["columns"]["ignored"])


def test_a_replied_person_s_deal_is_built_like_hunter_s_own_and_a_silent_one_is_no_reply(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    got = deals(con, "instantly")
    ben, ana = got["instantly:spring_clinics:ben@northwind.example"], got["instantly:spring_clinics:ana@brightledger.example"]
    assert {k: ben[k] for k in ("origin", "sender", "campaign", "template", "replied", "interested", "meeting", "outcome",
                                "steps_sent", "first_sent")} == {
        "origin": "outbound", "sender": "instantly", "campaign": "Spring clinics", "template": "A", "replied": "yes",
        "interested": "yes", "meeting": "no", "outcome": "open", "steps_sent": 1, "first_sent": "2026-03-02"}
    assert ana["replied"] == "no" and ana["outcome"] == "none" and "meeting" not in ana and ana["steps_sent"] == 3
    assert got["instantly:winter_clinics:cara@harbor.example"]["meeting"] == "yes"
    name = con.execute("SELECT name FROM object WHERE key='instantly:spring_clinics:ben@northwind.example'").fetchone()[0]
    assert name == "Ben Brook at Northwind Clinics (Spring clinics, Instantly)"


def test_no_deal_for_a_bounce_an_unreadable_row_or_someone_never_sent_to(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    keys = set(deals(con, "instantly"))
    assert not {k for k in keys if k.endswith(("dev@cedar.example", "gus@pine.example", "jo@birch.example"))}


def test_companies_and_people_come_with_the_deals_and_a_free_mail_domain_makes_no_company(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    northwind = con.execute("SELECT props FROM object WHERE type='account' AND key='northwind.example'").fetchone()
    assert json.loads(northwind["props"])["industry"] == "Healthcare"
    assert not con.execute("SELECT 1 FROM object WHERE type='account' AND key='gmail.com'").fetchone()
    hal = con.execute("SELECT o.name, o.key FROM link l JOIN object c ON c.id=l.from_id JOIN object o ON o.id=l.to_id "
                      "WHERE l.type='contact_account' AND c.key='hal@gmail.com'").fetchone()
    assert hal["name"] == "Hart Consulting" and hal["key"] == "name:hart_consulting"


def test_the_same_file_twice_or_under_another_name_changes_nothing(con, tmp_path):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    before = snapshot(con)
    again = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    renamed = tmp_path / "instantly-export-december.csv"
    renamed.write_bytes((FIXTURES / "instantly.csv").read_bytes())
    platforms.import_outbound(con, renamed)
    assert again["new_or_changed"] == 0 and snapshot(con) == before


def test_one_changed_row_changes_one_deal_and_logs_one_event(con, tmp_path):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    events = con.execute("SELECT COUNT(*) FROM event WHERE type='platform_import'").fetchone()[0]
    changed = tmp_path / "instantly.csv"
    text = (FIXTURES / "instantly.csv").read_text()
    changed.write_text(text.replace("Spring clinics,3,A,2026-03-10,0,Completed", "Spring clinics,3,A,2026-03-10,1,Interested"))
    before = deals(con, "instantly")
    out = platforms.import_outbound(con, changed)
    after = deals(con, "instantly")
    assert out["new_or_changed"] == 1
    assert [k for k in after if after[k] != before[k]] == ["instantly:spring_clinics:ana@brightledger.example"]
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='platform_import'").fetchone()[0] == events + 1


def test_a_file_with_a_row_per_step_and_one_with_a_row_per_person_give_the_same_deal(con, tmp_path, monkeypatch):
    from hunter import store

    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    per_step = deals(con, "smartlead")["smartlead:spring_clinics:ana@quill.example"]
    one = tmp_path / "one.csv"
    lines = (FIXTURES / "smartlead.csv").read_text().splitlines()
    one.write_text("\n".join([lines[0], lines[2]]) + "\n")
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "other"))
    other = store.connect()
    platforms.import_outbound(other, one)
    per_person = deals(other, "smartlead")["smartlead:spring_clinics:ana@quill.example"]
    other.close()
    keep = ("replied", "interested", "meeting", "outcome", "steps_sent", "reply_step")
    assert {k: per_step[k] for k in keep} == {k: per_person[k] for k in keep}
    assert per_step["reply_step"] == 2 and per_step["first_sent"] == "2026-04-01"


def test_the_same_row_twice_in_one_file_is_merged_and_counted(con, tmp_path):
    doubled = tmp_path / "twice.csv"
    lines = (FIXTURES / "instantly.csv").read_text().splitlines()
    later = lines[2].replace("Interested,1,0,0,0,", "Interested,1,0,0,1,")
    assert later != lines[2]
    doubled.write_text("\n".join([*lines, later]) + "\n")
    assert platforms.import_outbound(con, doubled)["merged_rows"] == 1
    key = "instantly:spring_clinics:ben@northwind.example"
    assert con.execute("SELECT COUNT(*) FROM source_record WHERE source_id LIKE 'spring_clinics:ben@northwind.example:%'").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM object WHERE key=?", (key,)).fetchone()[0] == 1
    assert deals(con, "instantly")[key]["meeting"] == "yes"


def test_a_person_hunter_emailed_and_found_in_an_import_is_one_contact_with_two_deals(con):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Ben Brook at Northwind Clinics", "outcome": "none",
                                      "replied": "no", "contact_email": "ben@northwind.example"}], "sellbird")
    out = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert out["also_emailed_by_hunter"] == 1
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact' AND key='ben@northwind.example'").fetchone()[0] == 1
    linked = con.execute("SELECT d.key FROM link l JOIN object d ON d.id=l.from_id JOIN object c ON c.id=l.to_id "
                         "WHERE l.type='deal_contact' AND c.key='ben@northwind.example' ORDER BY d.key").fetchall()
    assert [r[0] for r in linked] == ["instantly:spring_clinics:ben@northwind.example", "sellbird:p1"]


def test_a_named_layout_without_its_email_column_imports_nothing_and_names_it(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [{"Lead Email Address": "a@b.example", "Campaign": "c", "Lead Status": "sent"}])
    with pytest.raises(ValueError, match=r"no email column for Instantly \(Email\).*Lead Email Address, Campaign, Lead Status"):
        platforms.import_outbound(con, path, "instantly")
    with pytest.raises(ValueError, match="no email column for the generic layout"):
        platforms.import_outbound(con, path)
    assert not con.execute("SELECT 1 FROM source_record").fetchone()


def test_a_file_that_matches_two_layouts_imports_nothing_and_names_both(con, tmp_path):
    path = write_csv(tmp_path / "both.csv", [{"Email": "a@b.example", "Lead Status": "sent", "Campaign": "c",
                                              "lead_category": "", "campaign_name": "c"}])
    with pytest.raises(ValueError, match="matches two layouts, Instantly and Smartlead"):
        platforms.import_outbound(con, path)
    assert platforms.import_outbound(con, path, "smartlead")["layout"] == "smartlead"


def test_an_import_that_fails_part_way_stores_nothing(con, monkeypatch):
    calls = []

    def broken(*args):
        calls.append(args)
        if len(calls) == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return real(*args)

    real = platforms.rebuild
    monkeypatch.setattr(platforms, "rebuild", broken)
    with pytest.raises(sqlite3.OperationalError):
        platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert not con.execute("SELECT 1 FROM source_record").fetchone()
    assert not con.execute("SELECT 1 FROM object").fetchone()


def test_a_file_with_no_reply_and_no_campaign_column_says_so(con, tmp_path):
    path = write_csv(tmp_path / "sends.csv", [{"email": "ana@aspen.example", "sent_date": "2026-08-02"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["sent"] == 1 and len(out["notes"]) == 2
    assert deals(con, "generic")["generic:unnamed:ana@aspen.example"]["replied"] == "no"


def test_a_date_hunter_cannot_read_is_reported_and_the_status_still_counts(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [{"email": "a@aspen.example", "campaign": "c", "status": "sent",
                                           "sent_date": "3/2/2026 9:15 AM"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["sent"] == 1 and out["unreadable"] == {"sent date": {"3/2/2026 9:15 AM": 1}}


def test_an_export_saved_by_a_european_spreadsheet_imports_the_same(con, tmp_path):
    text = (FIXTURES / "instantly.csv").read_text()
    europe = tmp_path / "instantly-excel.csv"
    europe.write_bytes(("﻿" + text.replace(",", ";").replace("\n", "\r\n")).encode("utf-8"))
    out = platforms.import_outbound(con, europe)
    want = {k: v for k, v in EXPECTED["instantly.csv"].items() if k not in ("deals", "unknown")}
    assert {k: out[k] for k in want} == want


def test_one_person_in_two_campaigns_is_one_contact_with_two_deals_and_counted_once(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [
        {"email": "a@aspen.example", "campaign": "Spring", "status": "interested"},
        {"email": "a@aspen.example", "campaign": "Winter", "status": "sent"}])
    out = platforms.import_outbound(con, path, "generic")
    assert (out["people"], out["campaigns"], out["sent"], out["replied"]) == (1, 2, 2, 1)
    assert set(deals(con, "generic")) == {"generic:spring:a@aspen.example", "generic:winter:a@aspen.example"}
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact'").fetchone()[0] == 1

# --- stops, history and exports -----------------------------------------------------------


def test_an_unsubscribe_goes_on_do_not_contact_once_however_often_it_is_imported(con, tmp_path):
    first = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    renamed = tmp_path / "again.csv"
    renamed.write_bytes((FIXTURES / "instantly.csv").read_bytes())
    again = platforms.import_outbound(con, renamed)
    assert (first["do_not_contact_added"], again["do_not_contact_added"]) == (1, 0)
    logged = [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type='do_not_contact_added'")]
    assert logged == [{"value": "eli@maple.example", "kind": "address", "source": "instantly", "reason": "opted_out"}]


def test_blocked_holds_every_opt_out_and_bounce_with_its_tool(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    assert platforms.blocked(con) == {
        "eli@maple.example": {"reason": "opted_out", "source": "instantly"},
        "fe@vale.example": {"reason": "opted_out", "source": "smartlead"},
        "dev@cedar.example": {"reason": "bounced", "source": "instantly"},
        "cy@sage.example": {"reason": "bounced", "source": "smartlead"},
    }
    assert platforms.why(platforms.blocked(con)["dev@cedar.example"]) == "bounced in Instantly's results"


def test_an_unsubscribe_or_bounce_with_an_unreadable_status_still_stops_the_address(con, tmp_path):
    path = write_csv(tmp_path / "odd.csv", [
        {"email": "kim@kite.example", "campaign": "c", "status": "archived", "unsubscribed": "yes", "bounced": "no"},
        {"email": "lee@lark.example", "campaign": "c", "status": "archived", "unsubscribed": "no", "bounced": "yes"}])
    platforms.import_outbound(con, path, "generic")
    assert set(platforms.blocked(con)) == {"kim@kite.example", "lee@lark.example"}


def test_history_is_one_row_per_person_per_campaign_and_never_hunter_s_own_sends(con):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Someone", "replied": "yes", "contact_email": "x@y.example"}],
                       "sellbird")
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    rows = platforms.history(con)
    assert {r["source"] for r in rows} == {"smartlead"} and len(rows) == 9
    ana = next(r for r in rows if r["email"] == "ana@quill.example")
    assert (ana["sent"], ana["replied"], ana["steps_sent"], ana["via_export"]) == (True, True, 2, None)


def exported_on(con, ts, layout, leads):
    """A campaign_exported event on a given day, as export_campaign logs one."""
    payload = {"plan": 3, "version": 1, "layout": layout, "files": [], "preview_id": "1-x",
               "leads": [{"email": email, "arm": arm} for email, arm in leads]}
    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?, 'campaign_exported', 'chat', ?)",
                (ts, json.dumps(payload)))
    con.commit()


def test_results_after_an_export_are_linked_to_its_plan_and_arm(con):
    exported_on(con, "2026-04-01T08:00:00Z", "smartlead", [("ana@quill.example", "arm-1"), ("ben@reed.example", "arm-2")])
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    by = {r["email"]: r["via_export"] for r in platforms.history(con)}
    assert by["ana@quill.example"] == {"tool": "smartlead", "plan": 3, "version": 1, "arm": "arm-1"}
    assert by["ben@reed.example"] == {"tool": "smartlead", "plan": 3, "version": 1, "arm": "arm-2"}
    assert by["di@teal.example"] is None


def test_results_from_another_tool_or_sent_before_the_export_are_not_linked(con):
    exported_on(con, "2026-04-01T08:00:00Z", "instantly", [("ana@quill.example", "arm-1")])
    exported_on(con, "2026-05-01T08:00:00Z", "smartlead", [("ben@reed.example", "arm-2")])
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    assert all(r["via_export"] is None for r in platforms.history(con))


def test_a_send_dated_one_local_day_before_the_utc_export_day_still_links(con, tmp_path):
    # An owner behind UTC exports on the evening of 12-15 local time; the log stamps it 12-16 UTC.
    exported_on(con, "2026-12-16T03:00:00Z", "smartlead", [("ana@quill.example", "arm-1"), ("ben@reed.example", "arm-2")])
    path = tmp_path / "smartlead.csv"
    path.write_text("email,campaign_name,sequence_number,sent_time\n"
                    "ana@quill.example,Pacific,1,2026-12-15T19:30:00\n"
                    "ben@reed.example,Pacific,1,2026-12-14T19:30:00\n")
    platforms.import_outbound(con, path, layout="smartlead")
    by = {r["email"]: r["via_export"] for r in platforms.history(con)}
    assert by["ana@quill.example"] == {"tool": "smartlead", "plan": 3, "version": 1, "arm": "arm-1"}
    assert by["ben@reed.example"] is None


def test_contacted_lists_who_another_tool_emailed(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    got = platforms.contacted(con)
    assert got["ben@northwind.example"] == [{"tool": "Instantly", "campaign": "Spring clinics",
                                             "first_sent": "2026-03-02", "replied": True}]
    assert "jo@birch.example" not in got


def test_an_address_in_another_case_or_with_spaces_is_the_same_person(con, tmp_path):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Ben", "replied": "no", "contact_email": "ben@northwind.example"}],
                       "sellbird")
    path = write_csv(tmp_path / "x.csv", [{"email": "  Ben@NorthWind.example ", "campaign": "c", "status": "unsubscribed"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["also_emailed_by_hunter"] == 1 and "ben@northwind.example" in platforms.blocked(con)
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact'").fetchone()[0] == 1

# --- inbound leads ------------------------------------------------------------------------


def test_the_inbound_fixture_imports_with_the_counts_it_was_built_to_give(con):
    out = platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert {k: out[k] for k in ("rows", "leads", "skipped", "meetings", "won", "lost", "also_deals_elsewhere")} == {
        "rows": 10, "leads": 8, "skipped": 2, "meetings": 2, "won": 2, "lost": 1, "also_deals_elsewhere": 0}
    assert out["channels"] == {"Demo form": 3, "Pricing page": 3, "Partner list": 2}
    assert out["unreadable"] == {"outcome": {"Pending review": 1}} and "outcomes" in out["next"]
    assert out["columns"]["unknown"] == ["UTM Campaign"] and "Employees" in out["columns"]["read"]
    assert len(deals(con, "inbound")) == 8


@pytest.mark.parametrize("value, meeting, outcome", [
    *[(v, "yes", "open") for v in ("meeting booked", "demo booked", "meeting held", "demo held", "no show")],
    *[(v, None, "open") for v in ("qualified", "sales accepted", "new", "open", "in progress", "working")],
    *[(v, "no", "open") for v in ("disqualified", "not a fit", "no response", "spam", "junk")],
    *[(v, None, "won") for v in ("won", "closed won", "customer", "paid")],
    *[(v, None, "lost") for v in ("lost", "closed lost", "churned")],
    ("pending review", None, None),
])
def test_each_inbound_outcome_means_what_the_table_says(value, meeting, outcome):
    cols = platforms.columns_of(platforms.INBOUND, {}, ["date", "email", "outcome"])
    lead = platforms.read_inbound(cols, {"date": "2026-09-01", "email": "a@b.example", "outcome": value}, {})
    assert (lead["meeting"], lead["outcome"]) == (meeting, outcome)


def test_an_explicit_meeting_or_won_column_wins_and_won_does_not_imply_a_meeting():
    cols = platforms.columns_of(platforms.INBOUND, {}, ["date", "email", "outcome", "meeting booked", "won"])
    row = {"date": "2026-09-01", "email": "a@b.example", "outcome": "demo booked", "meeting booked": "no", "won": "yes"}
    lead = platforms.read_inbound(cols, row, {})
    assert (lead["meeting"], lead["outcome"]) == ("no", "won")
    signup = platforms.read_inbound(cols, {"date": "2026-09-01", "email": "a@b.example", "outcome": "paid"}, {})
    assert (signup["meeting"], signup["outcome"]) == (None, "won")


def test_an_inbound_deal_has_its_origin_channel_date_and_outcome_and_no_replied_field(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    got = deals(con, "inbound")
    ana = got["inbound:ana@brightledger.example:2026-09-01"]
    assert {k: ana[k] for k in ("origin", "channel", "create_date", "meeting", "outcome")} == {
        "origin": "inbound", "channel": "Demo form", "create_date": "2026-09-01", "meeting": "yes", "outcome": "open"}
    assert "replied" not in ana and "outcome" not in got["inbound:eli@maple.example:2026-09-05"]
    assert got["inbound:oak.example:2026-09-06"]["meeting"] == "yes"
    assert got["inbound:hal@gmail.com:2026-09-07"]["outcome"] == "open"


def test_the_owner_s_meaning_for_an_unreadable_outcome_is_read_on_the_next_import(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    again = platforms.import_inbound(con, FIXTURES / "inbound.csv", {"Pending review": "lost"})
    assert again["new_or_changed"] == 1 and again["unreadable"] == {}
    assert deals(con, "inbound")["inbound:eli@maple.example:2026-09-05"]["outcome"] == "lost"


def test_a_meaning_outside_the_fixed_list_is_refused(con):
    with pytest.raises(ValueError, match="'maybe later' is not a meaning Hunter reads"):
        platforms.import_inbound(con, FIXTURES / "inbound.csv", {"Pending review": "maybe later"})


def test_an_inbound_file_without_a_date_column_imports_nothing(con, tmp_path):
    path = write_csv(tmp_path / "leads.csv", [{"Email": "a@b.example", "Company": "B"}])
    with pytest.raises(ValueError, match="has no column for a date"):
        platforms.import_inbound(con, path)


def test_the_same_inbound_file_twice_changes_nothing(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    before = snapshot(con)
    assert platforms.import_inbound(con, FIXTURES / "inbound.csv")["new_or_changed"] == 0 and snapshot(con) == before


def test_a_lead_whose_company_already_has_a_crm_deal_is_flagged_as_maybe_counted_twice(con, tmp_path):
    from hunter import ingest

    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", [
        {"Record ID": "9", "Deal Name": "Northwind renewal", "Deal Stage": "Closed Won", "Company Domain": "northwind.example"}]))
    out = platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert out["also_deals_elsewhere"] == 1 and "counted twice" in out["warning"]
    assert platforms.import_inbound(con, FIXTURES / "inbound.csv")["also_deals_elsewhere"] == 1
    northwind = con.execute("SELECT COUNT(*) FROM link WHERE type='deal_account' AND to_id="
                            "(SELECT id FROM object WHERE type='account' AND key='northwind.example')").fetchone()[0]
    assert northwind == 2  # not merged: one deal in two sources is two deals

# --- through hunter_import --------------------------------------------------------------


def test_hunter_import_recognises_a_tool_s_export_on_its_own_and_names_the_layout(con, tmp_path):
    from hunter import ingest

    out = ingest.import_path(con, FIXTURES / "instantly.csv")
    assert out["imported"][0]["layout"] == "instantly" and out["imported"][0]["kind"] == "outbound"
    generic = ingest.import_path(con, FIXTURES / "generic-outbound.csv", "outbound")
    assert generic["imported"][0]["layout"] == "generic"
    inbound = ingest.import_path(con, FIXTURES / "inbound.csv", "inbound", outcomes={"pending review": "nothing decided"})
    assert inbound["imported"][0]["leads"] == 8 and inbound["imported"][0]["unreadable"] == {}


def test_without_a_kind_a_file_no_layout_recognises_is_read_as_today(con):
    from hunter import ingest

    out = ingest.import_path(con, FIXTURES / "generic-outbound.csv")
    assert out["imported"][0] == {"file": "generic-outbound.csv", "kind": "deal", "rows": 9, "new_or_changed": 0,
                                  "skipped_no_identity": 9}
    assert out["not_imported"] == [] and not con.execute("SELECT 1 FROM source_record WHERE kind='outbound'").fetchone()


def test_a_folder_holding_a_crm_export_and_two_tools_exports_reads_each_one(con, tmp_path):
    from hunter import ingest

    folder = tmp_path / "exports"
    folder.mkdir()
    write_csv(folder / "deals.csv", DEALS)
    for name in ("instantly.csv", "smartlead.csv"):
        (folder / name).write_bytes((FIXTURES / name).read_bytes())
    write_csv(folder / "both.csv", [{"Email": "a@b.example", "Lead Status": "sent", "Campaign": "c",
                                     "lead_category": "", "campaign_name": "c"}])
    out = ingest.import_path(con, folder)
    assert [(i["file"], i["kind"]) for i in out["imported"]] == [("deals.csv", "deal"), ("instantly.csv", "outbound"),
                                                                  ("smartlead.csv", "outbound")]
    assert out["not_imported"][0]["file"] == "both.csv" and "two layouts" in out["not_imported"][0]["reason"]


@pytest.mark.parametrize("kwargs, message", [
    ({"kind": "deal", "layout": "instantly"}, "go with kind outbound or inbound"),
    ({"kind": "outbound", "outcomes": {"x": "won"}}, "outcomes go with kind inbound"),
    ({"kind": "inbound", "layout": "instantly"}, "layout goes with kind outbound"),
])
def test_layout_and_outcomes_go_with_their_own_kind(con, kwargs, message):
    from hunter import ingest

    with pytest.raises(ValueError, match=message):
        ingest.import_path(con, FIXTURES / "instantly.csv", **kwargs)


def test_kind_outbound_needs_one_csv_file(con):
    from hunter import ingest

    with pytest.raises(ValueError, match="Give one .csv file with kind outbound or inbound"):
        ingest.import_path(con, FIXTURES, "outbound")


def test_the_demo_refuses_every_import_of_another_tool_s_results(con):
    from hunter import ingest

    ingest.mark_demo(con)  # the demo is marked by its loader, not by a source named sample (audit I7)
    with pytest.raises(ValueError, match="The demo is on"):
        ingest.import_path(con, FIXTURES / "instantly.csv")


def test_the_import_tool_takes_layout_and_outcomes():
    import inspect

    from hunter import mcp_server

    params = inspect.signature(mcp_server.hunter_import).parameters
    assert {"layout", "outcomes"} <= set(params)
    doc = " ".join(mcp_server.hunter_import.__doc__.split())
    assert "kind outbound" in doc and "kind inbound" in doc and "Opens are never read" in doc


def test_reply_text_opens_and_clicks_are_never_stored(con, tmp_path):
    text = (FIXTURES / "generic-outbound.csv").read_text().splitlines()
    rows = [text[0] + ",Reply Text"] + [line + ",SECRETREPLY" for line in text[1:]]
    rows[1] = rows[1].replace(",3,0,met at a fair", ",7771,8881,met at a fair")
    path = tmp_path / "g.csv"
    path.write_text("\n".join(rows) + "\n")
    platforms.import_outbound(con, path, "generic")
    stored = " ".join(r[0] for r in con.execute("SELECT payload FROM source_record"))
    assert "SECRETREPLY" not in stored and "7771" not in stored and "8881" not in stored
    assert "met at a fair" not in stored and '"notes"' in stored  # an unknown column keeps its name, never its values
    assert platforms.import_outbound(con, path, "generic")["new_or_changed"] == 0


def test_a_bounce_seen_in_any_import_stays_a_stop_after_a_corrected_file(con, tmp_path):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert platforms.blocked(con)["dev@cedar.example"]["reason"] == "bounced"
    fixed = tmp_path / "instantly.csv"
    fixed.write_text((FIXTURES / "instantly.csv").read_text().replace("Spring clinics,1,A,2026-03-02,0,Bounced,0,1,", "Spring clinics,1,A,2026-03-02,0,Contacted,0,0,"))
    out = platforms.import_outbound(con, fixed)
    assert out["bounced"] == 0 and out["new_or_changed"] == 1
    assert platforms.blocked(con)["dev@cedar.example"]["reason"] == "bounced"


def test_an_existing_contact_keeps_hunter_s_name(con):
    from hunter import ingest

    ingest.import_rows(con, "contact", [{"_id": "k", "name": "Benjamin B", "email": "ben@northwind.example"}], "sellbird")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert con.execute("SELECT name FROM object WHERE type='contact' AND key='ben@northwind.example'").fetchone()[0] == "Benjamin B"


def test_inbound_leads_make_no_company_for_a_free_mail_domain_and_link_the_person_to_the_named_one(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert not con.execute("SELECT 1 FROM object WHERE type='account' AND key='gmail.com'").fetchone()
    hal = con.execute("SELECT o.name, o.key FROM link l JOIN object c ON c.id=l.from_id JOIN object o ON o.id=l.to_id "
                      "WHERE l.type='contact_account' AND c.key='hal@gmail.com'").fetchone()
    assert hal["name"] == "Hart Consulting" and hal["key"] == "name:hart_consulting"


# --- patterns, predictions and the plan's counts -------------------------------------------


def test_who_books_a_meeting_counts_inbound_leads_and_says_how_many_came_from_each_source(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    meeting = analyze.patterns(con, goal="meeting")
    assert meeting["counted_by_source"] == {"inbound": 3, "instantly (sequences)": 2}
    assert meeting["won"] + meeting["lost"] == 5


def test_who_replies_leaves_inbound_leads_out(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    replied = analyze.win_loss(con, goal="replied")
    assert replied["counted_by_source"] == {"instantly (sequences)": 6} and (replied["won"], replied["lost"]) == (2, 4)


def test_the_source_filter_counts_one_source_only_and_an_unknown_source_is_refused(con, tmp_path):
    from hunter import analyze, ingest

    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    everything = analyze.win_loss(con)
    assert everything["counted_by_source"] == {"inbound": 3, "csv": 2}
    only = analyze.patterns(con, source="inbound")
    assert only["counted_by_source"] == {"inbound": 3} and (only["won"], only["lost"]) == (2, 1)
    with pytest.raises(ValueError, match="No deal came from 'lemlist'. Sources: csv, inbound."):
        analyze.win_loss(con, source="lemlist")


def test_an_imported_outreach_result_is_never_a_pattern_dimension(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    dims = set(analyze.win_loss(con, goal="replied")["dimensions"])
    assert {"campaign", "template", "sender", "origin"} <= dims
    assert not dims & {"interested", "unsubscribed", "reply_step", "steps_sent", "first_sent"}


def test_imported_sends_never_become_prospects_for_estimated_chances(con):
    from hunter import predict

    before = predict.prospect_units(con, "2026-12-15")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert predict.prospect_units(con, "2026-12-15") == before


def test_an_imported_deal_carries_its_source_into_estimated_chances_and_no_outreach_result(con):
    from hunter import predict

    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    units, _ = predict.deal_units(con, predict.today())
    sources = {f.value for u in units for f in u.features if f.name == "source"}
    assert sources == {"inbound", "instantly (sequences)"}
    excluded, _ = predict.guard(units)
    assert {"interested", "unsubscribed", "steps_sent"} <= {e["dimension"] for e in excluded}


def test_an_exported_address_is_found_whatever_its_capitals_or_spaces(con):
    from hunter.store import log

    log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
        leads=[{"email": " Ana@LakeView.example ", "arm": "arm-1"}])
    con.commit()
    assert list(platforms.exported(con)) == ["ana@lakeview.example"]


# --- a stop shown in any column is a stop ---------------------------------------------------

INSTANTLY = platforms.LAYOUTS["instantly"]


def read_instantly(**cells):
    """One row of Instantly's layout with every stop column present: an empty cell means the file left it blank."""
    headers = ["Email", "Campaign", "Lead Status", "Bounced", "Unsubscribed"]
    cols = platforms.columns_of(INSTANTLY["columns"], INSTANTLY["ignored"], headers)
    return platforms.read_outbound(cols, {"Email": "ana@aspen.example", "Campaign": "c", "Bounced": "",
                                          "Unsubscribed": "", **cells})


@pytest.mark.parametrize("status, stop", [("Unsubscribed", "unsubscribed"), ("Do Not Contact", "unsubscribed"),
                                          ("Bounced", "bounced")])
def test_a_stop_shown_only_in_the_status_column_is_a_stop_when_its_flag_cell_is_empty(con, tmp_path, status, stop):
    row = read_instantly(**{"Lead Status": status})
    assert row[stop] and not row["replied"]
    path = write_csv(tmp_path / "instantly.csv", [{"Email": "ana@aspen.example", "Campaign": "c", "Lead Status": status,
                                                   "Bounced": "", "Unsubscribed": ""}])
    platforms.import_outbound(con, path)
    assert platforms.blocked(con)["ana@aspen.example"]["reason"] == ("opted_out" if stop == "unsubscribed" else "bounced")


def test_a_stop_flag_that_says_no_while_the_status_says_stop_is_still_a_stop_and_counted_as_a_disagreement():
    row = read_instantly(**{"Lead Status": "Unsubscribed", "Unsubscribed": "0"})
    assert row["unsubscribed"] and row["disagree"] == 1
    row = read_instantly(**{"Lead Status": "Bounced", "Bounced": "false"})
    assert row["bounced"] and row["disagree"] == 1


@pytest.mark.parametrize("value", ["3/2/2026 9:15 AM", "Y", "y", "x", "-1"])
@pytest.mark.parametrize("stop", ["Bounced", "Unsubscribed"])
def test_any_stop_value_but_an_explicit_no_is_a_stop(value, stop):
    row = read_instantly(**{"Lead Status": "Contacted", stop: value})
    assert row[stop.lower()]


@pytest.mark.parametrize("value", ["", "no", "No", "FALSE", "0", "0.0"])
def test_an_explicit_no_or_an_empty_stop_cell_with_no_stop_status_is_no_stop(value):
    row = read_instantly(**{"Lead Status": "Contacted", "Bounced": value, "Unsubscribed": value})
    assert not row["bounced"] and not row["unsubscribed"]


def test_a_date_valued_unsubscribe_in_an_import_puts_the_address_on_do_not_contact(con, tmp_path):
    path = write_csv(tmp_path / "instantly.csv", [
        {"Email": "kim@kite.example", "Campaign": "c", "Lead Status": "Contacted", "Bounced": "", "Unsubscribed": "3/2/2026 9:15 AM"},
        {"Email": "lee@lark.example", "Campaign": "c", "Lead Status": "Contacted", "Bounced": "Y", "Unsubscribed": ""}])
    out = platforms.import_outbound(con, path)
    assert out["unsubscribed"] == 1 and out["bounced"] == 1
    assert platforms.blocked(con) == {"kim@kite.example": {"reason": "opted_out", "source": "instantly"},
                                      "lee@lark.example": {"reason": "bounced", "source": "instantly"}}


@pytest.mark.parametrize("header", ["replyText", "lastReplyBody", "reply_content", "Reply message", "Last Reply",
                                    "lastReply", "REPLY_TEXT", "Email reply body"])
def test_reply_text_under_any_column_name_is_ignored_with_its_reason(header):
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", header])
    assert cols["ignored"] == [{"column": header, "reason": "reply text is not read in this version"}]


@pytest.mark.parametrize("header", ["Reply Count", "replyCount", "replied_at", "Replies"])
def test_a_reply_count_or_date_column_is_not_taken_for_reply_text(header):
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", header])
    assert cols["unknown"] == [header]


def test_lemlist_style_reply_text_and_a_last_reply_column_are_never_stored(con, tmp_path):
    text = (FIXTURES / "lemlist.csv").read_text().splitlines()
    rows = [text[0] + ",replyText,Last Reply"] + [line + ",SECRETREPLY,OTHERSECRET" for line in text[1:]]
    path = tmp_path / "lemlist.csv"
    path.write_text("\n".join(rows) + "\n")
    out = platforms.import_outbound(con, path)
    assert out["layout"] == "lemlist"
    stored = " ".join(r[0] for r in con.execute("SELECT payload FROM source_record"))
    assert "SECRETREPLY" not in stored and "OTHERSECRET" not in stored


# --- proposals learn from the CRM's and Hunter's own deals only --------------------------------

REASON = "We wanted quotes out the same day."


def own_deals(con):
    """Twelve CRM deals, each with a call that was read: six won, each with a buyer's reason, and six lost without one."""
    from hunter import facts, ingest

    ingest.import_rows(con, "deal", [{"_id": str(i), "name": f"Own {i}", "stage": "Closed Won" if i < 6 else "Closed Lost"}
                                     for i in range(12)], "crm")
    for i in range(12):
        ingest.add_interaction(con, "crm", f"t{i}", "t", f"Buyer: {REASON if i < 6 else 'We chose to wait.'}", {"deal": str(i)})
        interaction = con.execute("SELECT id FROM object WHERE key=?", (f"crm:t{i}",)).fetchone()["id"]
        found = [{"type": "buying_reason", "value": "same day quotes", "quote": REASON}] if i < 6 else []
        assert facts.record(con, interaction, found)["refused"] == []
    con.commit()


def imported_deals(con, tmp_path):
    """Imported history that would change every count were it mixed in: inbound leads won or lost by channel and
    industry, and outbound sends replied or not by industry."""
    inbound = ["Created At,Company,Website,Work Email,Lead Source,Status,Industry"]
    for i in range(20):
        won = i < 10
        inbound.append(f"2026-09-01,In{i},in{i}.example,p{i}@in{i}.example,{'Demo form' if won else 'Pricing page'},"
                       f"{'Closed won' if won else 'Closed lost'},{'Dental' if won else 'Retail'}")
    (tmp_path / "inbound.csv").write_text("\n".join(inbound) + "\n")
    platforms.import_inbound(con, tmp_path / "inbound.csv")
    outbound = ["email,campaign,status,sent_date,industry"]
    for i in range(20):
        replied = i < 10
        outbound.append(f"q{i}@out{i}.example,Spring,{'meeting booked' if replied else 'contacted'},2026-09-02,"
                        f"{'Dental' if replied else 'Retail'}")
    (tmp_path / "outbound.csv").write_text("\n".join(outbound) + "\n")
    platforms.import_outbound(con, tmp_path / "outbound.csv", "generic")
    from hunter import facts, ingest

    for i in range(5):  # a read call on a won inbound lead, with no buyer's reason in it
        deal = con.execute("SELECT id FROM object WHERE type='deal' AND key=?", (f"inbound:p{i}@in{i}.example:2026-09-01",)).fetchone()["id"]
        ingest.add_interaction(con, "calls", f"in{i}", "t", "Buyer: We liked the demo.", {})
        interaction = con.execute("SELECT id FROM object WHERE key=?", (f"calls:in{i}",)).fetchone()["id"]
        ingest.add_link(con, "interaction_deal", interaction, deal, None)
        facts.record(con, interaction, [])
    con.commit()


def test_imported_deals_change_no_check_idea_and_nothing_in_the_sellbird_brief(con, tmp_path):
    from hunter import analyze, checks, sellbird

    own_deals(con)
    before = (checks.pattern_candidates(con), sellbird.brief_text(con))
    assert before[0] and before[1]
    imported_deals(con, tmp_path)
    assert analyze.patterns(con)["counted_by_source"] != analyze.patterns(con, exclude_origins=analyze.IMPORTED_ORIGINS)["counted_by_source"]
    assert (checks.pattern_candidates(con), sellbird.brief_text(con)) == before


@pytest.mark.parametrize("cell", ["kim@kite.example, lee@lark.example", "kim@kite.example;lee@lark.example",
                                  " kim@kite.example ; lee@lark.example ,"])
@pytest.mark.parametrize("stop", ["unsubscribed", "bounced"])
def test_a_stop_cell_holding_several_addresses_stops_each_one(con, tmp_path, cell, stop):
    path = tmp_path / "odd.csv"
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows([["email", "campaign", "status", "sent_date", stop],
                                      [cell, "c", "contacted", "2026-03-02", "yes"]])
    platforms.import_outbound(con, path, "generic")
    assert set(platforms.blocked(con)) == {"kim@kite.example", "lee@lark.example"}


def test_an_inbound_lead_keeps_an_existing_contact_s_name_and_names_one_known_only_by_address(con, tmp_path):
    from hunter import ingest

    ingest.import_rows(con, "contact", [{"_id": "k", "name": "Benjamin B", "email": "ben@northwind.example"},
                                        {"_id": "m", "email": "cy@sage.example"}], "sellbird")
    path = write_csv(tmp_path / "leads.csv", [
        {"date": "2026-09-01", "email": "ben@northwind.example", "name": "Ben Brook", "company": "Northwind"},
        {"date": "2026-09-01", "email": "cy@sage.example", "name": "Cy Sage", "company": "Sage"}])
    platforms.import_inbound(con, path)
    names = dict(con.execute("SELECT key, name FROM object WHERE type='contact'").fetchall())
    assert names == {"ben@northwind.example": "Benjamin B", "cy@sage.example": "Cy Sage"}


def test_estimated_chances_label_each_source_as_patterns_do_and_never_use_the_first_send_date(con):
    from hunter import analyze, ingest, predict

    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    ingest.import_rows(con, "deal", [{"_id": "c1", "name": "CRM deal", "stage": "Closed Won"}], "inbound")
    units, _ = predict.deal_units(con, predict.today())
    sources = {f.value for u in units for f in u.features if f.name == "source"}
    assert sources == {d["source"] for d in analyze.deals(con)} == {"inbound", "inbound (CRM)", "instantly (sequences)"}
    assert not any(f.name == "first_sent" for u in units for f in u.features)


# --- fix-brain: what an import stores, stops in any status wording, and a re-read inbound outcome ----------


def test_an_outbound_import_stores_only_what_hunter_reads_and_the_names_of_other_columns(con, tmp_path):
    """Audit I3: Reply, Response, Last Message and Phone were stored word for word as unknown columns."""
    path = write_csv(tmp_path / "g.csv", [{
        "email": "ana@aspen.example", "campaign": "c", "status": "Interested", "Reply": "SECRET-ONE",
        "Response": "SECRET-TWO", "Last Message": "SECRET-THREE", "Phone": "+1 555 0100", "replied": "Call me maybe"}])
    out = platforms.import_outbound(con, path, "generic")
    stored = " ".join(r[0] for r in con.execute("SELECT payload FROM source_record"))
    assert not any(secret in stored for secret in ("SECRET", "555 0100", "Call me maybe")), stored
    payload = json.loads(con.execute("SELECT payload FROM source_record").fetchone()[0])
    assert payload["unknown_columns"] == ["Reply", "Response", "Last Message", "Phone"]
    assert out["columns"]["unknown"] == ["Reply", "Response", "Last Message", "Phone"]
    assert platforms.history(con)[0]["replied"]


def test_an_inbound_import_stores_no_phone_or_free_text_answer(con, tmp_path):
    path = write_csv(tmp_path / "leads.csv", [{"date": "2026-09-01", "email": "ana@aspen.example", "company": "Aspen",
                                               "phone": "+1 555 0100", "How can we help?": "SECRET we need help",
                                               "outcome": "Pending SECRET review"}])
    out = platforms.import_inbound(con, path)
    stored = " ".join(r[0] for r in con.execute("SELECT payload FROM source_record"))
    assert "555 0100" not in stored and "SECRET" not in stored, stored
    assert json.loads(con.execute("SELECT payload FROM source_record").fetchone()[0])["unknown_columns"] == [
        "phone", "How can we help?"]
    assert out["unreadable"] == {"outcome": {"Pending SECRET review": 1}}  # still reported in the result, never stored


@pytest.mark.parametrize("status, stop", [
    *[(s, "bounced") for s in ("Hard Bounce", "Soft bounce", "HARD_BOUNCED", "Undeliverable", "Invalid email",
                               "Email invalid", "Delivery failed")],
    *[(s, "unsubscribed") for s in ("Spam complaint", "Complained", "Marked as spam", "Blocked", "Do Not Email",
                                    "do-not-contact", "DNC", "Unsubscribed (manual)", "Opt-out", "OPTED_OUT", "optout",
                                    "Opt out requested", "Suppressed", "Blacklisted", "Abuse report", "Unsub")],
])
def test_a_status_that_reads_as_any_kind_of_stop_is_a_stop(con, tmp_path, status, stop):
    """From the outreach audit (I3): statuses outside the short list were only reported, never stops."""
    row = read(status=status)
    assert row[stop] and not row["replied"] and not row["unreadable"]
    path = write_csv(tmp_path / "g.csv", [{"email": "ana@aspen.example", "campaign": "c", "status": status}])
    platforms.import_outbound(con, path, "generic")
    assert platforms.blocked(con)["ana@aspen.example"]["reason"] == ("opted_out" if stop == "unsubscribed" else "bounced")


@pytest.mark.parametrize("status", ["Pending Review", "Waiting", "Lead"])
def test_a_status_that_says_nothing_of_a_stop_stays_unreadable(status):
    row = read(status=status)
    assert row["unreadable"] and not row["bounced"] and not row["unsubscribed"]


def test_a_re_imported_lead_whose_outcome_is_now_unreadable_loses_its_old_outcome(con, tmp_path):
    """Audit I8: a lead imported as won stayed won when next month's file said Pending review."""
    first = {"date": "2026-09-01", "email": "ana@aspen.example", "company": "Aspen", "outcome": "Closed won",
             "meeting": "yes"}
    platforms.import_inbound(con, write_csv(tmp_path / "a.csv", [first]))
    assert deals(con, "inbound")["inbound:ana@aspen.example:2026-09-01"]["outcome"] == "won"
    platforms.import_inbound(con, write_csv(tmp_path / "b.csv", [{**first, "outcome": "Pending review", "meeting": ""}]))
    got = deals(con, "inbound")["inbound:ana@aspen.example:2026-09-01"]
    assert "outcome" not in got and "meeting" not in got


def test_status_counts_rows_an_outbound_or_inbound_import_skipped_once_each(con):
    from hunter import query

    out = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    inb = platforms.import_inbound(con, FIXTURES / "inbound.csv")
    skipped = out["skipped_no_email"] + inb["skipped"]
    assert skipped == 3
    assert query.status(con)["gaps"]["rows_skipped_on_import"] == skipped
    platforms.import_outbound(con, FIXTURES / "instantly.csv")  # the same file again is not counted twice
    assert query.status(con)["gaps"]["rows_skipped_on_import"] == skipped
