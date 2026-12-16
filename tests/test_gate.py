import json

import pytest
from conftest import BOOKING, CHECKS, NEED_PAGE, NEED_QUOTES, NEED_URL, NEEDS, TEAM, need

from hunter import actions, checks, facts, ingest, needs, store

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
    assert checks.gate(con, "c9") == ("hold", "Couldn't confirm: there is no website of its own to check")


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
    assert checks.gate(con, "c1")[0] != "hold" or checks.gate(con, "c1")[1] != "Hunter is showing sample data"
    ingest.mark_demo(con)  # the demo is marked by its loader, not by a record under the source name sample (audit I7)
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


SMILE_URL = "https://smile-north.example/"
SMILE = "We take appointments by phone only. Dr. Avery and Dr. Brooks see patients here."
SMILE_YES = [
    {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": SMILE_URL},
    {"slug": "several_dentists", "answer": "yes", "quote": "Dr. Avery and Dr. Brooks see patients", "url": SMILE_URL},
]


def fits(con, account, url=SMILE_URL, text=SMILE, answers=SMILE_YES):
    checks.save_page(con, account, url, text)
    con.commit()
    checks.record_answers(con, account, answers, "test")


def test_a_company_merged_by_name_never_goes_on_the_other_companys_checks(con):
    ingest.import_rows(con, "account", [
        {"_id": "c1", "name": "Smile Dental", "domain": "smile-north.example"},
        {"_id": "c2", "name": "Smile Dental LLC", "domain": ""},
    ], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    account = checks.account_for_company(con, "c1")
    assert checks.account_for_company(con, "c2") == account  # the import merges them by name
    fits(con, account)
    assert checks.gate(con, "c1") == ("send", "")
    assert checks.gate(con, "c2") == ("hold", "Couldn't confirm: there is no website of its own to check")
    act(con, "release_lead", account)
    assert checks.gate(con, "c2") == ("hold", "Couldn't confirm: there is no website of its own to check")


def test_a_company_whose_own_website_is_not_the_one_checked_waits(con):
    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Smile Dental"}], "sellbird")
    ingest.import_rows(con, "account", [{"_id": "c2", "name": "Smile Dental LLC", "domain": "smile-south.example"}], "sellbird")
    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Smile Dental", "domain": "smile-north.example"}], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    account = checks.account_for_company(con, "c1")
    assert checks.account_for_company(con, "c2") == account
    fits(con, account)
    assert checks.gate(con, "c1") == ("send", "")
    assert checks.gate(con, "c2") == ("hold", "Couldn't confirm: it was matched to another company with the same name")


def test_a_company_on_a_shared_host_waits(con):
    ingest.import_rows(con, "account", [
        {"_id": "c5", "name": "Pine Bakery", "domain": "https://sites.google.com/view/pine-bakery"},
        {"_id": "c6", "name": "Oak Bakery", "domain": "sites.google.com/view/oak-bakery"},
    ], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    account = checks.account_for_company(con, "c5")
    fits(con, account, url="https://sites.google.com/view/pine-bakery")
    act(con, "release_lead", account)
    assert checks.gate(con, "c5") == ("hold", "Couldn't confirm: there is no website of its own to check")
    assert checks.gate(con, "c6") == ("hold", "Couldn't confirm: there is no website of its own to check")
    assert checks.SHARED_HOSTS >= {"sites.google.com", "www.sites.google.com", "facebook.com", "www.facebook.com",
                                   "instagram.com", "www.instagram.com", "linktr.ee", "www.linktr.ee", "yelp.com", "www.yelp.com"}


def test_leads_has_one_row_per_company_account(con):
    ingest.import_rows(con, "account", [
        {"_id": "c1", "name": "Smile Dental", "domain": "smile-north.example"},
        {"_id": "c2", "name": "Smile Dental LLC", "domain": ""},
        {"_id": "c3", "name": "Brookside Dental", "domain": "brookside.example"},
    ], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    found = {l["name"]: (l["sellbird_company_id"], l["companies"]) for l in checks.leads(con)}
    assert found == {"Smile Dental LLC": ("c1", 2), "Brookside Dental": ("c3", 1)}
    ranked = checks.rank(con)
    assert sum(ranked["counts"].values()) == 2 and ranked["total"] == 2
    assert {r["name"]: r["sellbird_companies"] for r in ranked["leads"]} == {"Smile Dental LLC": 2, "Brookside Dental": 1}


def test_a_person_with_no_sellbird_company_waits_and_says_why(con, checked):
    checked(YES)
    assert checks.gate(con, "") == ("hold", "Couldn't confirm: Sellbird has no company for this person")


def test_a_company_whose_website_changes_is_checked_again(con, lead, checked):
    checked(YES)
    assert checks.gate(con, "c1") == ("send", "")
    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview-dental.example"}], "sellbird")
    con.commit()
    assert checks.gate(con, "c1") == ("hold", "Waiting to be checked")
    event = json.loads(con.execute("SELECT payload FROM event WHERE type='lead_checked'").fetchone()["payload"])
    assert event["domain"] == "lakeview.example"


def test_a_reading_from_before_domains_were_kept_still_counts(con, lead, checked):
    checked(YES)
    store.log(con, "lead_checked", "hunter", target=f"account:{lead}", check_set=checks.active_set(con)["id"])
    assert checks.gate(con, "c1") == ("send", "")


def test_a_persons_confirmed_answer_beats_a_newer_reading(con, lead, checked):
    checked(NO_TEAM)
    no = con.execute("SELECT id FROM fact WHERE predicate='check:several_dentists' AND value='no'").fetchone()["id"]
    facts.review(con, no, "confirmed")
    checked(YES)  # a later reading says yes
    assert checks.fit(checks.active_set(con), checks.answers(con, lead, checks.active_set(con))) == "does not fit"
    assert checks.gate(con, "c1")[0] == "hold"


@pytest.mark.parametrize("domain, own", [
    ("m.facebook.com", False), ("https://www.facebook.com/x", False), ("facebook.com/pinebakery", False),
    ("gmail.com", False), ("sites.google.com", False), ("", False), (None, False),
    ("smile-north.example", True), ("https://www.smile-north.example/about", True),
])
def test_own_site_normalises_and_refuses_shared_hosts(domain, own):
    assert checks.own_site(domain) is own


def test_a_cancelled_lead_is_cancelled_even_without_a_website_of_its_own(con):
    ingest.import_rows(con, "account", [
        {"_id": "c1", "name": "Smile Dental", "domain": "smile-north.example"},
        {"_id": "c2", "name": "Smile Dental LLC", "domain": ""},
    ], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    account = checks.account_for_company(con, "c1")
    assert checks.account_for_company(con, "c2") == account
    fits(con, account)
    act(con, "release_lead", account)
    assert checks.gate(con, "c2")[0] == "hold"
    act(con, "cancel_lead", account)
    assert checks.gate(con, "c2") == ("cancel", "Cancelled in Hunter")
    assert checks.gate(con, "c1") == ("cancel", "Cancelled in Hunter")


def test_a_need_level_of_some_holds_a_fitted_company_below_it_with_the_reason(con, lead, checked):
    checked(YES)
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    con.commit()
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (Not checked enough)")
    needs.record(con, lead, [need(s["slug"], "not_found") for s in NEEDS], "test")
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (No need evidence found)")
    needs.record(con, lead, [need("call_to_book")], "test")
    assert checks.gate(con, "c1") == ("send", "")
    needs.record(con, lead, [need("call_to_book"), need("answering_service", "met")], "test")
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (Need may already be met)")


def test_a_persons_confirmed_need_finding_beats_a_newer_reading(con, lead, checked):
    checked(YES)
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    con.commit()
    needs.record(con, lead, [need("voicemail_language"), need("call_to_book"), need("answering_service")], "test")
    held = ("hold", "Need evidence below the level you chose (Need may already be met)")
    assert checks.gate(con, "c1") == held
    met = con.execute("SELECT id FROM fact WHERE predicate='need:answering_service' AND value='met'").fetchone()["id"]
    facts.review(con, met, "confirmed")
    needs.record(con, lead, [need("voicemail_language"), need("call_to_book"), need("answering_service", "not_found")],
                 "test")  # a later reading misses the line
    current = needs.active_set(con)
    found = needs.findings(con, lead, current)
    assert found["answering_service"]["state"] == "met" and found["answering_service"]["fact_id"] == met
    assert needs.for_account(con, lead, current)["tier"] == "met"
    assert checks.gate(con, "c1") == held


def test_a_confirmed_sign_of_need_never_lets_email_go_past_a_newer_reading(con, lead, checked):
    checked(YES)
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    con.commit()
    needs.record(con, lead, [need("call_to_book")], "test")
    fact = con.execute("SELECT id FROM fact WHERE predicate='need:call_to_book'").fetchone()["id"]
    facts.review(con, fact, "confirmed")
    assert checks.gate(con, "c1") == ("send", "")
    needs.record(con, lead, [need(s["slug"], "not_found") for s in NEEDS], "test")
    got = needs.findings(con, lead, needs.active_set(con))["call_to_book"]
    assert got["state"] == "not_found"
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (No need evidence found)")
    needs.record_unread(con, lead, "couldn't read the website: 404")
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (Not checked enough)")


def test_a_need_level_of_any_never_holds_email_and_a_new_set_does_not_pause_it(con, lead, checked):
    checked(YES)
    needs.save_set(con, NEEDS, "x", "test")
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    con.commit()
    assert checks.gate(con, "c1") == ("send", "")
    needs.record(con, lead, [need("answering_service", "met")], "test")
    assert checks.gate(con, "c1") == ("send", "")  # may already be met ranks last, and is not held


def test_a_strong_level_applies_to_a_new_set_at_once_but_a_released_lead_still_goes(con, lead, checked):
    checked(YES)
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")
    con.commit()
    needs.record(con, lead, [need("voicemail_language")], "test")
    assert checks.gate(con, "c1") == ("send", "")
    needs.save_set(con, NEEDS, "x", "test", min_tier="strong")
    con.commit()
    assert checks.gate(con, "c1") == ("hold", "Need evidence below the level you chose (Not checked enough)")
    act(con, "release_lead", lead)
    assert checks.gate(con, "c1") == ("send", "")
    act(con, "cancel_lead", lead)
    assert checks.gate(con, "c1") == ("cancel", "Cancelled in Hunter")


def ranked_company(con, cid, name, given, fits=True):
    """A company that passes (or fails) the checks, read against the need signals as given (None: not read)."""
    ingest.import_rows(con, "account", [{"_id": cid, "name": name, "domain": f"{cid}.example"}], "sellbird")
    account = ingest.find_alias(con, "account", f"id:sellbird:{cid}")
    url = f"https://{cid}.example/"
    checks.save_page(con, account, url, f"{BOOKING} {TEAM} {NEED_PAGE}")
    con.commit()
    checks.record_answers(con, account, [{**YES[0], "url": url},
                                         {**YES[1], "url": url, "answer": "yes" if fits else "no"}], "test")
    if given is not None:
        needs.record(con, account, [need(slug, state, url) for slug, state in given], "test")
    return account


def test_leads_that_fit_are_ordered_by_need_tier_then_count_then_points(con):
    checks.save_set(con, CHECKS, "x", "test")
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    strong = [("voicemail_language", "evidenced"), ("call_to_book", "evidenced")]
    ranked_company(con, "r1", "Aster Dental", [*strong, ("answering_service", "met")])
    ranked_company(con, "r2", "Birch Dental", strong, fits=False)
    ranked_company(con, "r3", "Violet Dental", None)
    ranked_company(con, "r4", "Willow Dental", [(s["slug"], "not_found") for s in NEEDS])
    ranked_company(con, "r5", "Yarrow Dental", [("call_to_book", "evidenced")])
    ranked_company(con, "r6", "Xenia Dental", [("short_hours", "evidenced")])
    ranked_company(con, "r7", "Upton Dental", [("call_to_book", "evidenced"), ("short_hours", "evidenced")])
    ranked_company(con, "r8", "Zephyr Dental", strong)
    out = checks.rank(con)
    assert [r["name"] for r in out["leads"]] == [
        "Zephyr Dental", "Upton Dental", "Yarrow Dental", "Xenia Dental", "Willow Dental", "Violet Dental",
        "Aster Dental", "Birch Dental"]
    assert [r["need"]["tier"] for r in out["leads"]] == [
        "strong", "some", "some", "some", "none", "unchecked", "met", "strong"]
    assert out["leads"][0]["need"] == {"tier": "strong", "label": "Strong need evidence", "evidenced_count": 2,
                                       "need_points": 5, "coverage": 0.5, "met": False}
    assert out["need_set"]["id"] == needs.active_set(con)["id"]


def test_without_need_signals_every_lead_is_not_checked_enough(con, lead, checked):
    checked(YES)
    ranked = checks.rank(con)
    assert ranked["need_set"] is None
    assert ranked["leads"][0]["need"] == {"tier": "unchecked", "label": "Not checked enough", "evidenced_count": 0,
                                          "need_points": 0, "coverage": 0.0, "met": False}
