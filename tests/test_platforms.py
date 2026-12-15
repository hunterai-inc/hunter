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
