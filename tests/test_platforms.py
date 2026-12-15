import json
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
