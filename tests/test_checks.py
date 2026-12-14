import pytest
from conftest import BOOKING, CHECKS, TEAM

from hunter import checks, store

BOOKING_URL, TEAM_URL = "https://lakeview.example/booking", "https://lakeview.example/team"
PHONE = {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": BOOKING_URL}
TWO = {"slug": "several_dentists", "answer": "yes", "quote": "Dr. Avery and Dr. Brooks see patients", "url": TEAM_URL}


@pytest.fixture
def ready(con, lead):
    checks.save_set(con, CHECKS, "AI receptionists for dental practices", "test")
    checks.save_page(con, lead, BOOKING_URL, BOOKING)
    checks.save_page(con, lead, TEAM_URL, TEAM)
    con.commit()
    return lead


@pytest.mark.parametrize("bad, message", [
    (CHECKS[:2], "3 to 8 checks"),
    ([*CHECKS, {**CHECKS[0]}], "Two checks use the id"),
    ([{**CHECKS[0], "slug": "Bad Id"}, *CHECKS[1:]], "not a usable id"),
    ([{**CHECKS[0], "question": "Phone?"}, *CHECKS[1:]], "ending with '?'"),
    ([{**CHECKS[0], "role": "maybe"}, *CHECKS[1:]], "role must or nice"),
    ([{**c, "role": "nice"} for c in CHECKS], "At least one check must be a must-have"),
])
def test_a_check_set_must_be_usable(bad, message):
    with pytest.raises(ValueError, match=message):
        checks.validate(bad)


def test_the_newest_saved_set_is_active(con):
    first = checks.save_set(con, CHECKS, "first", "test")
    second = checks.save_set(con, [{**c, "role": "must"} for c in CHECKS], "second", "test")
    current = checks.active_set(con)
    assert (current["id"], current["offer"]) == (second, "second") and first < second
    assert current["checks"][0] == {**CHECKS[0], "source": "offer"}


def test_pages_are_kept_per_company_and_their_text_expires(con, lead):
    checks.save_page(con, lead, BOOKING_URL, BOOKING, fetched_at="2026-01-01T00:00:00Z")
    checks.save_page(con, lead, TEAM_URL, TEAM)
    assert [p["url"] for p in checks.pages(con, lead)] == [BOOKING_URL, TEAM_URL]
    assert checks.expire_pages(con, days=90) == 1
    assert [p["text"] for p in checks.pages(con, lead)] == ["", TEAM]


def test_a_company_from_sellbird_is_a_lead(con, lead):
    assert checks.account_for_company(con, "c1") == lead
    assert checks.leads(con)[0] | {"props": None} == {
        "account_id": lead, "name": "Lakeview Dental", "domain": "lakeview.example", "sellbird_company_id": "c1", "companies": 1,
        "props": None,
    }


def test_answers_with_quotes_on_the_page_are_kept(con, ready):
    got = checks.record_answers(con, ready, [PHONE, TWO], "test")
    assert got["phone_only_booking"] == {"answer": "yes", "quote": PHONE["quote"], "url": BOOKING_URL}
    assert got["evening_hours"] == {"answer": "unclear", "reason": "no usable answer"}
    assert checks.answers(con, ready, checks.active_set(con)) == got


@pytest.mark.parametrize("answer, reason", [
    ({**PHONE, "quote": "Book online any time you like."}, "quote not found on page"),
    ({**PHONE, "url": "https://lakeview.example/nowhere"}, "quote not found on page"),
    ({**PHONE, "answer": "probably"}, "no usable answer"),
    ({"slug": "phone_only_booking", "answer": "unclear", "reason": "the booking page did not load"}, "the booking page did not load"),
])
def test_an_answer_that_cannot_be_checked_is_unclear(con, ready, answer, reason):
    got = checks.record_answers(con, ready, [answer], "test")
    assert got["phone_only_booking"] == {"answer": "unclear", "reason": reason}


def test_unknown_and_repeated_check_ids_in_a_reply_are_handled(con, ready):
    no_two = {**TWO, "answer": "no"}
    got = checks.record_answers(con, ready, [{"slug": "made_up", "answer": "yes"}, no_two, TWO, "not a dict"], "test")
    assert set(got) == {c["slug"] for c in CHECKS}
    assert got["several_dentists"]["answer"] == "yes"  # the last answer for an id wins


def test_a_new_reading_replaces_the_last_one(con, ready):
    checks.record_answers(con, ready, [PHONE], "test")
    checks.record_answers(con, ready, [], "test")
    assert checks.answers(con, ready, checks.active_set(con))["phone_only_booking"]["answer"] == "unclear"


def test_a_company_is_not_checked_until_read_against_the_active_set(con, ready):
    assert checks.answers(con, ready, checks.active_set(con)) is None
    checks.record_answers(con, ready, [PHONE, TWO], "test")
    checks.save_set(con, CHECKS, "new offer", "test")
    assert checks.answers(con, ready, checks.active_set(con)) is None


def test_a_requested_recheck_makes_a_company_not_checked(con, ready):
    checks.record_answers(con, ready, [PHONE, TWO], "test")
    store.log(con, "action", "chat", action="recheck_lead", target=f"account:{ready}")
    assert checks.recheck_pending(con, ready)
    assert checks.answers(con, ready, checks.active_set(con)) is None


def test_the_owners_latest_decision_is_the_leads_state(con, lead):
    assert checks.lead_state(con, lead) == ""
    store.log(con, "action", "chat", action="release_lead", target=f"account:{lead}")
    assert checks.lead_state(con, lead) == "released"
    store.log(con, "action", "chat", action="cancel_lead", target=f"account:{lead}", error="it failed")
    assert checks.lead_state(con, lead) == "released"  # a failed action decides nothing
    store.log(con, "action", "chat", action="cancel_lead", target=f"account:{lead}")
    assert checks.lead_state(con, lead) == "cancelled"


@pytest.mark.parametrize("must, fit", [
    (("yes", "yes"), "fits"), (("yes", "no"), "does not fit"), (("unclear", "no"), "does not fit"),
    (("yes", "unclear"), "unclear"),
])
def test_fit_comes_from_the_must_haves(must, fit):
    current = {"checks": [{**c, "source": "offer"} for c in CHECKS]}
    got = {"phone_only_booking": {"answer": must[0]}, "several_dentists": {"answer": must[1]}, "evening_hours": {"answer": "no"}}
    assert checks.fit(current, got) == fit
    assert checks.fit(current, None) == "not checked"


def test_checking_status_is_noted_once_per_change(con):
    assert checks.checking_status(con) == {"state": "running", "reason": ""}
    checks.set_checking_status(con, "paused", "Claude is not signed in")
    checks.set_checking_status(con, "paused", "Claude is not signed in")
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='checking_status'").fetchone()[0] == 1
    assert checks.checking_status(con) == {"state": "paused", "reason": "Claude is not signed in"}


def test_a_reference_names_a_metric_and_its_filters():
    assert checks.ref("emailed", check="evening_hours", answer="yes", fit="") == "emailed?answer=yes&check=evening_hours"


def test_reading_an_unchanged_page_again_refreshes_when_it_was_read(con, lead):
    checks.save_page(con, lead, BOOKING_URL, BOOKING, fetched_at="2026-01-01T00:00:00Z")
    con.commit()
    events = con.execute("SELECT COUNT(*) FROM event").fetchone()[0]
    checks.save_page(con, lead, BOOKING_URL, BOOKING)
    assert checks.pages(con, lead)[0]["fetched_at"][:10] == store.now()[:10]
    assert con.execute("SELECT COUNT(*) FROM event").fetchone()[0] == events  # the event log is not touched


def test_reading_an_expired_page_again_brings_its_text_back(con, lead):
    checks.save_page(con, lead, BOOKING_URL, BOOKING, fetched_at="2026-01-01T00:00:00Z")
    checks.expire_pages(con, days=90)
    checks.save_page(con, lead, BOOKING_URL, BOOKING)
    assert checks.pages(con, lead)[0]["text"] == BOOKING
