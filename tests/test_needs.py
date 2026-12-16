import json

import pytest
from conftest import NEED_PAGE, NEED_QUOTES, NEED_URL, NEEDS, need

from hunter import actions, checks, facts, ingest, needs, predict

SLUGS = [s["slug"] for s in NEEDS]


@pytest.mark.parametrize("bad, message", [
    ("not a list", "Give the need signals as a list"),
    (NEEDS[:2], "3 to 8 need signals"),
    ([*NEEDS, {**NEEDS[0]}], "Two need signals use the id"),
    ([{**NEEDS[0], "slug": "Bad Id"}, *NEEDS[1:]], "not a usable id"),
    ([{**NEEDS[0], "question": "Voice?"}, *NEEDS[1:]], "ending with"),
    ([{**NEEDS[0], "question": "x" * 150 + "?"}, *NEEDS[1:]], "over 150 characters"),
    ([{**NEEDS[0], "observable": "short"}, *NEEDS[1:]], "needs observable of 10 to 200 characters"),
    ([{**NEEDS[0], "why": ""}, *NEEDS[1:]], "needs why of 10 to 200 characters"),
    ([{**NEEDS[0], "polarity": "maybe"}, *NEEDS[1:]], "polarity need or met"),
    ([{**NEEDS[0], "points": 0}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": 4}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": True}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": "3"}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([*NEEDS[:3], {**NEEDS[3], "points": 2}], "0 points"),
    ([{**s, "polarity": "met", "points": 0} for s in NEEDS], "At least one need signal must be a sign of need"),
])
def test_a_need_set_must_be_usable(bad, message):
    with pytest.raises(ValueError, match=message):
        needs.validate(bad)


def test_the_lowest_tier_to_email_is_any_some_or_strong():
    assert needs.validate(NEEDS)["min_tier"] == "any"
    assert needs.validate(NEEDS, "strong")["min_tier"] == "strong"
    with pytest.raises(ValueError, match="min_tier must be any, some or strong"):
        needs.validate(NEEDS, "hot")


def test_a_clean_need_set_keeps_its_fields_and_a_met_signal_may_leave_out_points():
    loose = [{**NEEDS[0], "question": "  Does the site ask callers   to leave a message?"}, *NEEDS[1:3],
             {k: v for k, v in NEEDS[3].items() if k != "points"}]
    clean = needs.validate(loose)
    assert clean["signals"][0]["question"] == "Does the site ask callers to leave a message?"
    assert clean["signals"][3]["points"] == 0
    assert set(clean["signals"][0]) == {"slug", "question", "observable", "polarity", "points", "why"}


def test_the_newest_saved_need_set_is_active(con):
    assert needs.active_set(con) is None
    first = needs.save_set(con, NEEDS, "first", "test")
    second = needs.save_set(con, NEEDS, "second", "test", min_tier="strong")
    current = needs.active_set(con)
    assert (current["id"], current["offer"], current["min_tier"]) == (second, "second", "strong") and first < second
    assert [s["slug"] for s in current["signals"]] == SLUGS

@pytest.fixture
def ready(con, lead):
    needs.save_set(con, NEEDS, "AI receptionists for dental practices", "test")
    checks.save_page(con, lead, NEED_URL, NEED_PAGE)
    con.commit()
    return lead


def test_recording_needs_without_a_need_set_says_what_to_do(con, lead):
    with pytest.raises(ValueError, match="no need signals yet"):
        needs.record(con, lead, [], "test")


def test_a_quoted_finding_is_kept_and_a_quote_that_cannot_be_checked_is_refused(con, ready):
    got = needs.record(con, ready, [
        need("voicemail_language"),
        {**need("call_to_book"), "quote": "We answer every call within two rings."},
        {**need("short_hours"), "url": "https://lakeview.example/nowhere"},
        {"slug": "answering_service", "state": "maybe"},
    ], "test")
    assert got["voicemail_language"] == {"state": "evidenced", "quote": NEED_QUOTES["voicemail_language"], "url": NEED_URL}
    assert got["call_to_book"] == {"state": "not_checked", "reason": checks.QUOTE_NOT_FOUND}
    assert got["short_hours"] == {"state": "not_checked", "reason": checks.PAGE_NOT_SAVED}
    assert got["answering_service"] == {"state": "not_checked", "reason": needs.NO_STATE}
    assert [tuple(r) for r in con.execute("SELECT predicate, value FROM fact")] == [("need:voicemail_language", "evidenced")]
    reading = json.loads(con.execute("SELECT payload FROM event WHERE type='need_checked'").fetchone()["payload"])
    assert reading["results"]["call_to_book"] == {"state": "not_checked", "reason": checks.QUOTE_NOT_FOUND}
    assert reading["results"]["voicemail_language"] == {"state": "evidenced"}  # the quote lives in the fact
    short = needs.record(con, ready, [{**need("voicemail_language"), "quote": "leave a"}], "test")
    assert short["voicemail_language"] == {"state": "not_checked", "reason": checks.QUOTE_TOO_SHORT}
    assert short["call_to_book"] == {"state": "not_checked", "reason": checks.QUOTE_NOT_FOUND, "kept": True}


def test_not_found_keeps_the_pages_read_earns_nothing_and_is_never_a_fact(con, ready):
    got = needs.record(con, ready, [need(s["slug"], "not_found") for s in NEEDS], "test")
    assert got["voicemail_language"] == {"state": "not_found", "pages_read": [NEED_URL]}
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 0
    current = needs.active_set(con)
    assert needs.findings(con, ready, current)["voicemail_language"]["shown"] == "not seen on 1 page"
    assert needs.for_account(con, ready, current) == {
        "tier": "none", "label": "No need evidence found", "evidenced_count": 0, "need_points": 0, "coverage": 1.0,
        "met": False}


def test_not_found_needs_a_page_of_the_company_s_own_site_and_so_does_a_quote(con, lead):
    needs.save_set(con, NEEDS, "x", "test")
    checks.save_page(con, lead, "https://facebook.com/lakeview", NEED_PAGE)
    con.commit()
    got = needs.record(con, lead, [need("voicemail_language", "not_found"),
                                   need("call_to_book", url="https://facebook.com/lakeview")], "test")
    assert got["voicemail_language"] == {"state": "not_checked", "reason": needs.NO_PAGES}
    assert got["call_to_book"] == {"state": "not_checked", "reason": needs.OFF_SITE}
    assert needs.for_account(con, lead, needs.active_set(con))["tier"] == "unchecked"


def test_evidence_for_a_met_signal_is_stored_as_met_and_met_for_a_need_signal_is_refused(con, ready):
    got = needs.record(con, ready, [need("answering_service", "evidenced"), need("voicemail_language", "met")], "test")
    assert got["answering_service"] == {"state": "met", "quote": NEED_QUOTES["answering_service"], "url": NEED_URL}
    assert got["voicemail_language"] == {"state": "not_checked", "reason": needs.MET_FOR_NEED}
    assert needs.for_account(con, ready, needs.active_set(con))["tier"] == "met"


def test_a_new_reading_of_a_signal_replaces_its_last_one(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    needs.record(con, ready, [need("voicemail_language", "not_found"), need("short_hours", "not_found")], "test")
    found = needs.findings(con, ready, needs.active_set(con))
    assert found["voicemail_language"]["state"] == "not_found" and found["short_hours"]["state"] == "not_found"
    assert found["call_to_book"]["state"] == "evidenced"
    assert [r["predicate"] for r in con.execute("SELECT predicate FROM fact")] == ["need:call_to_book"]


def test_a_finding_whose_quote_the_owner_rejected_reads_as_not_checked(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    current = needs.active_set(con)
    found = needs.findings(con, ready, current)
    assert needs.score(current, found)["tier"] == "strong"
    facts.review(con, found["voicemail_language"]["fact_id"], "rejected")
    again = needs.findings(con, ready, current)
    assert again["voicemail_language"] == {"state": "not_checked", "reason": needs.REJECTED}
    assert needs.score(current, again)["tier"] == "some"


def test_recording_again_reports_what_is_stored_after_a_review(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    found = needs.findings(con, ready, needs.active_set(con))
    facts.review(con, found["voicemail_language"]["fact_id"], "rejected")
    facts.review(con, found["call_to_book"]["fact_id"], "confirmed")
    got = needs.record(con, ready, [
        {**need("voicemail_language"), "quote": "please leave a message and we will call you back"},
        {**need("call_to_book"), "quote": "Call us to schedule your visit"},
    ], "test")  # the same page keeps the reviewed row, whatever the new quote
    assert got["voicemail_language"] == {"state": "not_checked", "reason": needs.REJECTED}
    assert got["call_to_book"] == {"state": "evidenced", "quote": NEED_QUOTES["call_to_book"], "url": NEED_URL}
    shown = needs.findings(con, ready, needs.active_set(con))
    assert shown["voicemail_language"] == got["voicemail_language"]
    assert {k: v for k, v in shown["call_to_book"].items() if k != "fact_id"} == got["call_to_book"]


def test_findings_belong_to_one_need_set_and_one_website(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    assert not needs.missing(con, ready, needs.active_set(con))
    needs.save_set(con, [{**s, "observable": s["observable"] + " Anywhere."} for s in NEEDS], "a new offer", "test")
    con.commit()
    current = needs.active_set(con)
    assert {f["reason"] for f in needs.findings(con, ready, current).values()} == {needs.CHANGED}
    assert needs.missing(con, ready, current) and needs.for_account(con, ready, current)["tier"] == "unchecked"
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    assert needs.for_account(con, ready, current)["tier"] == "strong"
    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview-dental.example"}],
                       "sellbird")
    con.commit()
    assert needs.findings(con, ready, current) is None and needs.missing(con, ready, current)


def test_an_unreadable_site_is_recorded_as_not_checked_with_its_reason(con, ready):
    needs.record_unread(con, ready, "couldn't read the website: timed out", "hunter")
    current = needs.active_set(con)
    assert not needs.missing(con, ready, current)
    assert {f["reason"] for f in needs.findings(con, ready, current).values()} == {"couldn't read the website: timed out"}
    assert needs.missing(con, ready, None) is False


@pytest.mark.parametrize("states, tier", [
    ({"voicemail_language": "evidenced", "call_to_book": "evidenced"}, "strong"),
    ({"call_to_book": "evidenced", "short_hours": "evidenced"}, "some"),  # two signs, none worth 3 points
    ({"voicemail_language": "evidenced"}, "some"),  # a 3-pointer alone
    ({"voicemail_language": "evidenced", "call_to_book": "evidenced", "short_hours": "evidenced",
      "answering_service": "met"}, "met"),  # met beats any number of evidenced signals
    ({"voicemail_language": "not_found", "call_to_book": "not_found"}, "none"),  # half the signals checked
    ({"voicemail_language": "not_found"}, "unchecked"),  # a quarter checked
    ({}, "unchecked"),
])
def test_tiers_follow_the_rules_in_order(states, tier):
    current = needs.validate(NEEDS)
    assert needs.score(current, {slug: {"state": s} for slug, s in states.items()})["tier"] == tier


def test_with_no_need_set_every_company_is_not_checked_enough():
    assert needs.score(None, None) == {"tier": "unchecked", "label": "Not checked enough", "evidenced_count": 0,
                                       "need_points": 0, "coverage": 0.0, "met": False}


def test_one_lead_shows_each_signal_with_its_quote_or_the_pages_read(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("short_hours", "not_found")], "test")
    detail = checks.lead_detail(con, ready)
    shown = {n["slug"]: n for n in detail["needs"]}
    assert shown["voicemail_language"] | {"fact_id": None} == {
        **needs.active_set(con)["signals"][0], "state": "evidenced", "quote": NEED_QUOTES["voicemail_language"],
        "url": NEED_URL, "fact_id": None}
    assert shown["short_hours"]["shown"] == "not seen on 1 page" and shown["short_hours"]["pages_read"] == [NEED_URL]
    assert shown["call_to_book"]["state"] == "not_checked" and shown["call_to_book"]["reason"] == needs.NOT_ANSWERED
    assert detail["need"]["tier"] == "some" and detail["need"]["label"] == "Some need evidence"


def test_one_lead_not_yet_read_against_the_signals_says_so(con, ready):
    shown = checks.lead_detail(con, ready)["needs"]
    assert {n["state"] for n in shown} == {"not_checked"} and {n["reason"] for n in shown} == {needs.NOT_YET}


def event(con, ts, type_, **payload):
    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?,?,?,?)", (ts, type_, "test", json.dumps(payload)))


def emailed(con, account, pid, interested):
    """One person at a company, emailed once in January: interested, or no answer after 14 days."""
    event(con, "2026-01-04T10:00:00Z", "person_found", target=f"account:{account}", prospect=pid, sendable=True)
    event(con, "2026-01-05T10:00:00Z", "outreach_sent", target=f"outbox:{pid}-1", step=1, prospect=pid)
    if interested:
        event(con, "2026-01-07T11:00:00Z", "outreach_reply", target=f"prospect:{pid}", conversation=f"c-{pid}")
        event(con, "2026-01-07T12:00:00Z", "reply_sorted", target=f"prospect:{pid}", conversation=f"c-{pid}",
              sort="interested", quote="a quote from the reply")


def company(con, cid, given):
    ingest.import_rows(con, "account", [{"_id": cid, "name": f"Practice {cid}", "domain": f"{cid}.example"}], "sellbird")
    account = ingest.find_alias(con, "account", f"id:sellbird:{cid}")
    url = f"https://{cid}.example/"
    checks.save_page(con, account, url, NEED_PAGE)
    con.commit()
    needs.record(con, account, [need(slug, state, url) for slug, state in given], "test")
    return account


def test_results_are_empty_without_a_need_set(con):
    assert needs.results(con) == {"decided": 0, "by_tier": [], "by_signal": [], "note": needs.RESULTS_NOTE}


def test_reply_rates_by_tier_and_by_signal_count_companies_and_carry_labels(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    for i in range(8):  # two people at each company: a company is yes when anyone there replied interested
        strong = company(con, f"s{i}", [("voicemail_language", "evidenced"), ("call_to_book", "evidenced")])
        emailed(con, strong, f"s{i}a", i < 7)
        emailed(con, strong, f"s{i}b", False)
        none = company(con, f"n{i}", [(s["slug"], "not_found") for s in NEEDS])
        emailed(con, none, f"n{i}a", i < 1)
        emailed(con, none, f"n{i}b", False)
    con.commit()
    out = needs.results(con)
    tiers = {t["key"]: t for t in out["by_tier"]}
    assert out["decided"] == 16 and list(tiers) == list(needs.TIERS)
    assert tiers["strong"]["title"] == "Strong need evidence"
    assert tiers["strong"]["this"] == {"decided": 8, "interested": 7, "rate": 0.875}
    assert tiers["strong"]["the rest"] == {"decided": 8, "interested": 1, "rate": 0.125}
    assert tiers["strong"]["label"] == "strong" and tiers["some"]["label"] == "insufficient data"
    voice = next(s for s in out["by_signal"] if s["key"] == "voicemail_language")
    assert voice["seen"] == {"decided": 8, "interested": 7, "rate": 0.875} and voice["not seen"]["decided"] == 8
    met = next(s for s in out["by_signal"] if s["key"] == "answering_service")
    assert met["seen"]["decided"] == 0 and met["label"] == "insufficient data"


def test_many_people_at_one_company_count_as_one_company(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    strong = company(con, "c1", [("voicemail_language", "evidenced"), ("call_to_book", "evidenced")])
    none = company(con, "c2", [(s["slug"], "not_found") for s in NEEDS])
    for i in range(10):
        emailed(con, strong, f"s{i}", i < 8)
        emailed(con, none, f"n{i}", i < 1)
    con.commit()
    out = needs.results(con)
    tiers = {t["key"]: t for t in out["by_tier"]}
    assert out["decided"] == 2
    assert tiers["strong"]["this"] == {"decided": 1, "interested": 1, "rate": None}
    assert tiers["strong"]["the rest"] == {"decided": 1, "interested": 1, "rate": None}  # one of ten said yes
    assert tiers["strong"]["label"] == "insufficient data" and tiers["strong"]["p_value"] is None


def test_a_company_found_met_counts_on_the_seen_side_of_its_met_signal(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    met = company(con, "c1", [("answering_service", "evidenced"), ("voicemail_language", "evidenced")])
    other = company(con, "c2", [(s["slug"], "not_found") for s in NEEDS])
    emailed(con, met, "m1", True)
    emailed(con, other, "o1", False)
    con.commit()
    out = needs.results(con)
    answering = next(s for s in out["by_signal"] if s["key"] == "answering_service")
    assert answering["seen"] == {"decided": 1, "interested": 1, "rate": None}
    assert answering["not seen"] == {"decided": 1, "interested": 0, "rate": None}
    assert next(t for t in out["by_tier"] if t["key"] == "met")["this"]["decided"] == 1


def test_undecided_people_and_people_with_no_company_are_left_out(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    decided = company(con, "c0", [("voicemail_language", "evidenced")])
    emailed(con, decided, "p0", False)
    account = company(con, "c1", [("voicemail_language", "evidenced")])
    emailed(con, account, "p1", False)  # a no, but a colleague's answer is still open: c1 is not decided yet
    # a reply not sorted yet keeps p2's answer open
    event(con, "2026-01-04T10:00:00Z", "person_found", target=f"account:{account}", prospect="p2", sendable=True)
    event(con, "2026-01-05T10:00:00Z", "outreach_sent", target="outbox:p2-1", step=1, prospect="p2")
    event(con, "2026-01-07T11:00:00Z", "outreach_reply", target="prospect:p2", conversation="c-p2")
    # p3 was emailed with no company on record, and replied interested
    event(con, "2026-01-05T10:00:00Z", "outreach_sent", target="outbox:p3-1", step=1, prospect="p3")
    event(con, "2026-01-07T11:00:00Z", "outreach_reply", target="prospect:p3", conversation="c-p3")
    event(con, "2026-01-07T12:00:00Z", "reply_sorted", target="prospect:p3", conversation="c-p3", sort="interested",
          quote="a quote from the reply")
    con.commit()
    out = needs.results(con)
    some = next(t for t in out["by_tier"] if t["key"] == "some")
    assert out["decided"] == 1 and some["this"] == {"decided": 1, "interested": 0, "rate": None}


def test_a_few_companies_get_counts_but_no_rate(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    for cid, interested in (("c1", True), ("c2", False)):
        account = company(con, cid, [("voicemail_language", "evidenced")])
        emailed(con, account, f"{cid}-p", interested)
    con.commit()
    some = next(t for t in needs.results(con)["by_tier"] if t["key"] == "some")
    assert some["this"] == {"decided": 2, "interested": 1, "rate": None} and some["label"] == "insufficient data"


def unit(pid, account, outcome):
    return predict.Unit(pid, f"prospect {pid}", "2026-01-05", "2026-01-19" if outcome is not None else None, outcome,
                        account=account)


def test_a_company_with_one_no_and_one_answer_still_open_is_not_decided():
    assert needs.decided_companies([unit("a", 1, 0), unit("b", 1, None)]) == []


def test_a_company_is_yes_as_soon_as_anyone_there_replied_interested():
    assert needs.decided_companies([unit("a", 1, 0), unit("b", 1, 1)]) == [(1, True)]
    assert needs.decided_companies([unit("a", 1, None), unit("b", 1, 1)]) == [(1, True)]  # even with one still open


def test_a_company_is_no_only_when_everyone_emailed_there_is_decided_no():
    assert needs.decided_companies([unit("a", 1, 0), unit("b", 1, 0), unit("c", 2, 0), unit("d", 2, None),
                                    unit("e", None, 1)]) == [(1, False)]


# --- the Fable ranking audit ---------------------------------------------------------


def test_a_needs_list_records_only_the_signals_it_names_and_the_others_stay(con, ready):
    needs.record(con, ready, [need("voicemail_language"), {**need("call_to_book"), "quote": "We answer every call."},
                              need("answering_service", "met")], "test")
    current = needs.active_set(con)
    assert needs.for_account(con, ready, current)["tier"] == "met"
    got = needs.record(con, ready, [need("call_to_book")], "test")  # the retry of the refused signal only
    assert got["call_to_book"]["state"] == "evidenced"
    assert got["voicemail_language"]["state"] == "evidenced" and got["voicemail_language"]["kept"] is True
    found = needs.findings(con, ready, current)
    assert {slug: f["state"] for slug, f in found.items()} == {
        "voicemail_language": "evidenced", "call_to_book": "evidenced", "short_hours": "not_checked",
        "answering_service": "met"}
    assert needs.for_account(con, ready, current)["tier"] == "met"


def test_a_signal_given_twice_in_one_call_is_refused_and_nothing_is_stored(con, ready):
    with pytest.raises(ValueError, match="'voicemail_language' is given twice"):
        needs.record(con, ready, [need("voicemail_language"), need("voicemail_language", "not_found")], "test")
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 0
    assert needs.missing(con, ready, needs.active_set(con))


def test_a_finding_counts_only_while_its_quote_is_on_the_page_as_saved_now(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    current = needs.active_set(con)
    assert needs.for_account(con, ready, current)["tier"] == "strong" and not needs.missing(con, ready, current)
    checks.save_page(con, ready, NEED_URL, "Call us to schedule your visit. Book online any time.")
    con.commit()
    found = needs.findings(con, ready, current)
    assert found["voicemail_language"] == {"state": "not_checked", "reason": needs.QUOTE_GONE}
    assert found["call_to_book"]["state"] == "evidenced"
    assert needs.for_account(con, ready, current)["tier"] == "some"
    assert needs.missing(con, ready, current)  # handed out again, so it can be answered on the new text
    con.execute("UPDATE source_record SET text=NULL WHERE kind='web_page'")  # the text expired
    con.commit()
    assert {f["reason"] for f in needs.findings(con, ready, current).values() if f["state"] == "not_checked"} >= {
        needs.QUOTE_GONE}
    assert needs.findings(con, ready, current)["call_to_book"] == {"state": "not_checked", "reason": needs.QUOTE_GONE}


def test_a_confirmed_finding_also_counts_only_while_its_quote_is_on_the_page(con, ready):
    needs.record(con, ready, [need("answering_service", "met")], "test")
    current = needs.active_set(con)
    facts.review(con, needs.findings(con, ready, current)["answering_service"]["fact_id"], "confirmed")
    checks.save_page(con, ready, NEED_URL, "We close at 5 pm and are closed on weekends. Leave a message any time.")
    con.commit()
    needs.record(con, ready, [need("answering_service", "not_found")], "test")
    assert needs.findings(con, ready, current)["answering_service"]["state"] == "not_found"


def test_a_confirmed_sign_of_need_never_overrides_a_later_reading(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")
    current = needs.active_set(con)
    found = needs.findings(con, ready, current)
    for slug in ("voicemail_language", "call_to_book"):  # the model confirms its own findings
        facts.review(con, found[slug]["fact_id"], "confirmed")
    needs.record(con, ready, [need(s["slug"], "not_found") for s in NEEDS], "test")
    assert {f["state"] for f in needs.findings(con, ready, current).values()} == {"not_found"}
    needs.record_unread(con, ready, "couldn't read the website: 404")
    assert needs.for_account(con, ready, current)["tier"] == "unchecked"
    needs.record(con, ready, [need("voicemail_language")], "test")  # seen again: the confirmed row is shown
    assert needs.findings(con, ready, current)["voicemail_language"]["fact_id"] == found["voicemail_language"]["fact_id"]


def test_a_rejected_quote_stays_rejected_on_any_page_and_another_quote_on_its_page_is_allowed(con, ready):
    home = "https://lakeview.example/"
    checks.save_page(con, ready, home, NEED_PAGE)
    con.commit()
    needs.record(con, ready, [need("voicemail_language")], "test")
    current = needs.active_set(con)
    facts.review(con, needs.findings(con, ready, current)["voicemail_language"]["fact_id"], "rejected")
    again = needs.record(con, ready, [need("voicemail_language", url=home)], "test")
    assert again["voicemail_language"] == {"state": "not_checked", "reason": needs.REJECTED}
    inside = needs.record(con, ready, [{**need("voicemail_language", url=home), "quote": "miss your call, please"}],
                          "test")
    assert inside["voicemail_language"] == {"state": "not_checked", "reason": needs.REJECTED}
    other = needs.record(con, ready, [{**need("voicemail_language"), "quote": "and we will call you back"}], "test")
    assert other["voicemail_language"] == {"state": "evidenced", "quote": "and we will call you back", "url": NEED_URL}
    assert needs.findings(con, ready, current)["voicemail_language"]["quote"] == "and we will call you back"
    statuses = {r["quote"]: r["status"] for r in con.execute("SELECT quote, status FROM fact")}
    assert statuses == {NEED_QUOTES["voicemail_language"]: "rejected", "and we will call you back": "extracted"}
    assert "need:voicemail_language" not in facts.vocabulary(con) or all(
        " (replaced " not in v for v in facts.vocabulary(con)["need:voicemail_language"])


def test_one_quote_given_for_two_signals_counts_once_towards_strong(con, ready):
    same = NEED_QUOTES["call_to_book"]
    needs.record(con, ready, [{**need("voicemail_language"), "quote": same}, need("call_to_book")], "test")
    got = needs.for_account(con, ready, needs.active_set(con))
    assert (got["tier"], got["evidenced_count"], got["need_points"]) == ("some", 1, 3)
    needs.record(con, ready, [need("voicemail_language")], "test")
    assert needs.for_account(con, ready, needs.active_set(con))["tier"] == "strong"


def test_no_need_evidence_found_needs_a_sign_of_need_checked():
    met = {**NEEDS[3], "slug": "online_booking", "question": "Does the site offer online booking?"}
    current = needs.validate([NEEDS[0], NEEDS[3], met])
    only_met = {"answering_service": {"state": "not_found"}, "online_booking": {"state": "not_found"}}
    assert needs.score(current, only_met)["tier"] == "unchecked"
    assert needs.score(current, {**only_met, "voicemail_language": {"state": "not_found"}})["tier"] == "none"


def test_not_seen_says_when_a_page_was_shown_only_in_part(con, ready):
    long_url = "https://lakeview.example/about"
    checks.save_page(con, ready, long_url, "x " * 8_000 + "If we miss your call, please leave a message.")
    con.commit()
    needs.record(con, ready, [need("voicemail_language", "not_found")], "test")
    shown = needs.findings(con, ready, needs.active_set(con))["voicemail_language"]["shown"]
    assert shown == "not seen on 1 page, nor in the first 15,000 characters of 1 longer page"


def test_a_quote_over_the_limit_is_refused_plainly(con, ready):
    long_url = "https://lakeview.example/long"
    checks.save_page(con, ready, long_url, NEED_PAGE * 3)
    con.commit()
    got = needs.record(con, ready, [{**need("voicemail_language", url=long_url), "quote": NEED_PAGE * 2}], "test")
    assert got["voicemail_language"] == {"state": "not_checked", "reason": checks.QUOTE_TOO_LONG}
    assert checks.QUOTE_TOO_LONG == f"quote too long (maximum {facts.MAX_NEED_QUOTE} characters)"
    assert facts.MAX_NEED_QUOTE == 400


def test_saving_the_same_signals_again_keeps_every_reading_and_a_changed_one_is_read_again(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book"), need("answering_service", "not_found")],
                 "test")
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")  # only the level changed
    con.commit()
    current = needs.active_set(con)
    assert needs.for_account(con, ready, current)["tier"] == "strong" and not needs.missing(con, ready, current)
    changed = [{**NEEDS[0], "question": "Does the site tell callers to leave a voicemail?"}, *NEEDS[1:3],
               {**NEEDS[3], "points": 0}]
    needs.save_set(con, changed, "x", "test", min_tier="some")
    con.commit()
    current = needs.active_set(con)
    found = needs.findings(con, ready, current)
    assert found["voicemail_language"] == {"state": "not_checked", "reason": needs.CHANGED}
    assert found["call_to_book"]["state"] == "evidenced" and found["answering_service"]["state"] == "not_found"
    assert needs.missing(con, ready, current)  # handed out again for the changed signal
    needs.record(con, ready, [need("voicemail_language")], "test")
    assert not needs.missing(con, ready, current) and needs.for_account(con, ready, current)["tier"] == "strong"


def test_not_seen_counts_only_companies_checked_against_the_signal(con):
    needs.save_set(con, NEEDS, "x", "test")
    con.commit()
    for i in range(8):
        seen = company(con, f"s{i}", [("voicemail_language", "evidenced")])
        emailed(con, seen, f"s{i}a", i < 7)
        ingest.import_rows(con, "account", [{"_id": f"u{i}", "name": f"Practice u{i}", "domain": f"u{i}.example"}],
                           "sellbird")
        unread = ingest.find_alias(con, "account", f"id:sellbird:u{i}")  # never read against the signals
        emailed(con, unread, f"u{i}a", i < 1)
    con.commit()
    voice = next(s for s in needs.results(con)["by_signal"] if s["key"] == "voicemail_language")
    assert voice["seen"] == {"decided": 8, "interested": 7, "rate": 0.875}
    assert voice["not seen"] == {"decided": 0, "interested": 0, "rate": None} and voice["not checked"] == 8
    assert voice["label"] == "insufficient data"


def held_at_some(con, ready):
    """A company read with two signs of need and a "need may already be met", at the level some."""
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")
    con.commit()
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book"), need("answering_service", "met")],
                 "test")
    assert needs.hold_reason(con, ready) == "Need evidence below the level you chose (Need may already be met)"
    return needs.findings(con, ready, needs.active_set(con))["answering_service"]["fact_id"]


@pytest.mark.parametrize("confirmed_first", [True, False])
def test_rejecting_a_met_finding_that_held_email_never_by_itself_releases_it(con, ready, confirmed_first):
    met = held_at_some(con, ready)
    if confirmed_first:  # the verifier's probe: confirmed, then read again without it, then rejected
        facts.review(con, met, "confirmed")
        needs.record(con, ready, [need("answering_service", "not_found")], "test")
        needs.record_unread(con, ready, "couldn't read the website: 404")
        needs.record(con, ready, [need("voicemail_language"), need("call_to_book"),
                                  need("answering_service", "not_found")], "test")
        assert needs.hold_reason(con, ready)
    facts.review(con, met, "rejected")
    current = needs.active_set(con)
    assert needs.findings(con, ready, current)["answering_service"] == {"state": "not_checked",
                                                                         "reason": needs.MET_REJECTED}
    assert needs.for_account(con, ready, current)["tier"] == "unchecked"
    assert needs.hold_reason(con, ready) == "Need evidence below the level you chose (Not checked enough)"
    assert needs.missing(con, ready, current)  # handed out again, to be read for that signal


def test_after_a_met_finding_is_rejected_only_a_new_reading_of_that_signal_releases_email(con, ready):
    met = held_at_some(con, ready)
    facts.review(con, met, "rejected")
    needs.record(con, ready, [need("voicemail_language"), need("call_to_book")], "test")  # not that signal
    assert needs.hold_reason(con, ready)
    refused = needs.record(con, ready, [need("answering_service", "met")], "test")  # the rejected quote again
    assert refused["answering_service"]["reason"] == needs.REJECTED and needs.hold_reason(con, ready)
    needs.save_set(con, NEEDS, "x", "test", min_tier="some")  # a carried reading is not a new one
    con.commit()
    assert needs.hold_reason(con, ready)
    needs.record(con, ready, [need("answering_service", "not_found")], "test")
    current = needs.active_set(con)
    assert needs.for_account(con, ready, current)["tier"] == "strong" and not needs.missing(con, ready, current)
    assert needs.hold_reason(con, ready) == ""
    with_level_any = needs.save_set(con, NEEDS, "x", "test")  # at the level any nothing waits for need evidence
    con.commit()
    assert with_level_any and needs.hold_reason(con, ready) == ""


HIRING = {**NEEDS[0], "question": "Is the practice hiring a receptionist right now?",
          "observable": "A job advert for a receptionist or front desk role."}


def test_a_confirmed_finding_counts_only_while_its_signal_asks_the_same_question(con, ready):
    needs.record(con, ready, [need("voicemail_language"), need("answering_service", "met")], "test")
    found = needs.findings(con, ready, needs.active_set(con))
    for slug in ("voicemail_language", "answering_service"):
        facts.review(con, found[slug]["fact_id"], "confirmed")
    changed = [HIRING, *NEEDS[1:3], {**NEEDS[3], "question": "Does the site say calls are answered 24/7?"}]
    said = actions.preview(con, "save_needs", 0, {"signals": changed, "offer": "x"})["will_happen"]
    assert ("2 signals now ask another question or the other polarity, so every finding for them, a quote a person "
            "confirmed included, is set aside: Is the practice hiring a receptionist right now?; Does the site say "
            "calls are answered 24/7?") in said
    needs.save_set(con, changed, "x", "test")
    con.commit()
    current = needs.active_set(con)
    after = needs.findings(con, ready, current)
    assert after["voicemail_language"] == after["answering_service"] == {"state": "not_checked", "reason": needs.CHANGED}
    other = "Call us to schedule your visit."  # Claude's own quote for the new question
    got = needs.record(con, ready, [{**need("voicemail_language"), "quote": other},
                                    need("answering_service", "not_found")], "test")
    assert got["voicemail_language"] == {"state": "evidenced", "quote": other, "url": NEED_URL}
    shown = needs.findings(con, ready, current)
    assert shown["voicemail_language"]["quote"] == other and shown["answering_service"]["state"] == "not_found"
    assert needs.for_account(con, ready, current)["tier"] != "met"


def test_a_polarity_change_drops_a_confirmed_finding_and_an_observable_change_keeps_it(con, ready):
    needs.record(con, ready, [need("voicemail_language")], "test")
    fact_id = needs.findings(con, ready, needs.active_set(con))["voicemail_language"]["fact_id"]
    facts.review(con, fact_id, "confirmed")
    needs.save_set(con, [{**NEEDS[0], "observable": "Any words asking callers to leave a voicemail."}, *NEEDS[1:]],
                   "x", "test")
    con.commit()
    needs.record(con, ready, [need("voicemail_language")], "test")
    assert needs.findings(con, ready, needs.active_set(con))["voicemail_language"]["fact_id"] == fact_id
    flipped = [{**NEEDS[0], "polarity": "met", "points": 0}, *NEEDS[1:]]
    needs.save_set(con, flipped, "x", "test")
    con.commit()
    needs.save_set(con, NEEDS, "x", "test")  # and back: the confirmed row was for the earlier set
    con.commit()
    needs.record(con, ready, [{**need("voicemail_language"), "quote": "please leave a message and we will call"}],
                 "test")
    again = needs.findings(con, ready, needs.active_set(con))["voicemail_language"]
    assert again["fact_id"] != fact_id and again["quote"] == "please leave a message and we will call"


def test_when_a_confirmed_quote_wins_over_claude_s_the_result_says_so(con, ready):
    home = "https://lakeview.example/"
    checks.save_page(con, ready, home, "Welcome. Call us to schedule your visit, or leave a message after hours.")
    con.commit()
    needs.record(con, ready, [need("voicemail_language")], "test")
    facts.review(con, needs.findings(con, ready, needs.active_set(con))["voicemail_language"]["fact_id"], "confirmed")
    for url, quote in ((NEED_URL, "and we will call you back"), (home, "leave a message after hours")):
        got = needs.record(con, ready, [{**need("voicemail_language", url=url), "quote": quote}], "test")
        assert got["voicemail_language"] == {
            "state": "evidenced", "quote": NEED_QUOTES["voicemail_language"], "url": NEED_URL,
            "not_used": quote, "note": needs.CONFIRMED_KEPT}
    assert needs.CONFIRMED_KEPT == ("A person confirmed another quote for this signal, so that quote is the one "
                                    "kept and shown. Yours, in not_used, was not used.")
    same = needs.record(con, ready, [{**need("voicemail_language"), "quote": "If we miss your call"}], "test")
    assert "note" not in same["voicemail_language"]  # the same words as the confirmed quote: nothing to say
