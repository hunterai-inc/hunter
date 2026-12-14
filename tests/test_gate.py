import pytest
from conftest import BOOKING, CHECKS, TEAM

from hunter import actions, checks, ingest

BOOKING_URL, TEAM_URL = "https://lakeview.example/booking", "https://lakeview.example/team"
YES = [
    {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": BOOKING_URL},
    {"slug": "several_dentists", "answer": "yes", "quote": "Dr. Avery and Dr. Brooks see patients", "url": TEAM_URL},
]
NO_TEAM = [YES[0], {**YES[1], "answer": "no"}]


@pytest.fixture
def checked(con, lead):
    def read(answers):
        checks.record_answers(con, lead, answers, "test")
    checks.save_set(con, CHECKS, "AI receptionists", "test")
    checks.save_page(con, lead, BOOKING_URL, BOOKING)
    checks.save_page(con, lead, TEAM_URL, TEAM)
    con.commit()
    return read


def act(con, name, target):
    actions.run(con, actions.preview(con, name, target)["preview_id"], "chat")


def test_no_checks_yet_means_cold_email_waits(con, lead):
    assert checks.gate(con, "c1") == ("hold", "Hunter has no checks yet")


def test_a_company_hunter_has_not_seen_or_checked_waits(con, checked):
    assert checks.gate(con, "c-unknown") == ("hold", "Waiting to be checked")
    assert checks.gate(con, "c1") == ("hold", "Waiting to be checked")


def test_a_company_with_no_website_says_so(con):
    ingest.import_rows(con, "account", [{"_id": "c9", "name": "Hilltop Dental"}], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    assert checks.gate(con, "c9") == ("hold", "Couldn't confirm: there is no website to check")


def test_a_company_that_passes_every_must_have_goes(con, checked):
    checked(YES)
    assert checks.gate(con, "c1") == ("send", "")


def test_a_company_that_fails_a_must_have_waits_with_the_quote(con, checked):
    checked(NO_TEAM)
    verdict, reason = checks.gate(con, "c1")
    assert verdict == "hold"
    assert reason == "Doesn't fit: Does the practice have more than one dentist? The site says: \"Dr. Avery and Dr. Brooks see patients\""


def test_an_unconfirmed_must_have_waits(con, checked):
    checked(YES[:1])
    assert checks.gate(con, "c1") == ("hold", "Couldn't confirm: Does the practice have more than one dentist?")


def test_the_owner_can_release_or_cancel_and_the_latest_decision_wins(con, lead, checked):
    checked(NO_TEAM)
    act(con, "release_lead", lead)
    assert checks.gate(con, "c1") == ("send", "")
    act(con, "cancel_lead", lead)
    assert checks.gate(con, "c1") == ("cancel", "Cancelled in Hunter")


def test_a_requested_recheck_or_a_new_check_set_makes_a_company_wait(con, lead, checked):
    checked(YES)
    act(con, "recheck_lead", lead)
    assert checks.gate(con, "c1") == ("hold", "Waiting to be checked")
    checked(YES)
    assert checks.gate(con, "c1") == ("send", "")
    checks.save_set(con, CHECKS, "a new offer", "test")
    assert checks.gate(con, "c1") == ("hold", "Waiting to be checked")


def test_nothing_goes_while_the_demo_is_loaded(con, checked):
    checked(YES)
    ingest.put_source(con, "sample", "deal", "x", {})
    assert checks.gate(con, "c1") == ("hold", "Hunter is showing sample data")


def test_a_winning_pattern_matches_a_property_of_the_company():
    wins = [{"dimension": "industry", "value": "dental", "won": 27, "n": 47, "direction": "wins more"},
            {"dimension": "company_size", "value": "11-50", "won": 9, "n": 20, "direction": "wins more"}]
    assert checks.matched_patterns({"industry": "dental", "employees": 30}, wins) == [
        "industry = dental: 27 of 47 won", "company_size = 11-50: 9 of 20 won",
    ]
    assert checks.matched_patterns({"industry": "retail"}, wins) == []


def test_leads_are_ranked_by_fit_then_nice_to_haves(con, lead, checked):
    ingest.import_rows(con, "account", [{"_id": "c2", "name": "Brookside Dental", "domain": "brookside.example"}], "sellbird")
    checked(YES)
    ranked = checks.rank(con)
    assert [(r["name"], r["fit"]) for r in ranked["leads"]] == [("Lakeview Dental", "fits"), ("Brookside Dental", "not checked")]
    assert ranked["counts"] == {"fits": 1, "unclear": 0, "does not fit": 0, "not checked": 1}
    assert ranked["leads"][0]["must_met"] == "2 of 2" and ranked["leads"][0]["nice_met"] == "0 of 1"
    assert [r["name"] for r in checks.rank(con, "not checked")["leads"]] == ["Brookside Dental"]
    with pytest.raises(ValueError, match="is not a fit"):
        checks.rank(con, "great")
