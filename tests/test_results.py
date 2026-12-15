import pytest
from conftest import CHECKS

from hunter import actions, checks, ingest, query

FOUR = [*CHECKS, {"slug": "has_parking", "question": "Does the practice mention parking for patients?", "role": "nice"}]


def company(con, cid, answers, people):
    """A Sellbird company with check answers given as {slug: 'yes' | 'no'} and people as a list of replied booleans."""
    ingest.import_rows(con, "account", [{"_id": cid, "name": f"Practice {cid}", "domain": f"{cid}.example"}], "sellbird")
    account = ingest.find_alias(con, "account", f"id:sellbird:{cid}")
    text = " ".join(f"Sentence {slug} {value} here." for slug, value in answers.items())
    checks.save_page(con, account, f"https://{cid}.example/", text)
    ingest.import_rows(con, "deal", [
        {"_id": f"{cid}-p{i}", "name": f"Person {i} at {cid}", "replied": "yes" if replied else "no", "account_id": cid}
        for i, replied in enumerate(people)
    ], "sellbird")
    con.commit()
    checks.record_answers(con, account, [
        {"slug": slug, "answer": value, "quote": f"Sentence {slug} {value} here.", "url": f"https://{cid}.example/"}
        for slug, value in answers.items()
    ], "test")
    return account


def companies(con, prefix, answers, replied):
    """One company per entry of replied, each with one person who replied or not, all with the same answers."""
    return [company(con, f"{prefix}{i}", answers, [r]) for i, r in enumerate(replied)]


def test_each_check_is_tested_against_replies(con):
    checks.save_set(con, CHECKS, "x", "test")
    companies(con, "y", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}, [True] * 9 + [False])
    for i in range(10):  # two people at each: a company replied when anyone there replied
        company(con, f"n{i}", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "no"},
                [i < 1, False])
    evening = next(t for t in checks.results(con)["checks"] if t["key"] == "evening_hours")
    assert evening["yes"] | {"rows": None} == {"emailed": 10, "replied": 9, "reply_rate": 0.9, "rows": None}
    assert evening["no"] | {"rows": None} == {"emailed": 10, "replied": 1, "reply_rate": 0.1, "rows": None}
    assert evening["label"] == "strong"
    phone = next(t for t in checks.results(con)["checks"] if t["key"] == "phone_only_booking")
    assert phone["no"]["emailed"] == 0 and phone["label"] == "insufficient data" and phone["no"]["reply_rate"] is None


def test_many_people_at_one_company_count_as_one_company(con):
    checks.save_set(con, CHECKS, "x", "test")
    company(con, "c1", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}, [True] * 18 + [False] * 2)
    company(con, "c2", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "no"}, [True] * 2 + [False] * 18)
    evening = next(t for t in checks.results(con)["checks"] if t["key"] == "evening_hours")
    assert evening["yes"] | {"rows": None} == {"emailed": 1, "replied": 1, "reply_rate": None, "rows": None}
    assert evening["no"] | {"rows": None} == {"emailed": 1, "replied": 1, "reply_rate": None, "rows": None}
    assert evening["label"] == "insufficient data" and evening["p_value"] is None
    assert checks.lead_detail(con, checks.account_for_company(con, "c1"))["emailed"] == 20  # one lead still shows its people


def test_every_count_opens_rows_of_the_same_size(con):
    checks.save_set(con, CHECKS, "x", "test")
    company(con, "c1", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}, [True] * 6 + [False] * 4)
    company(con, "c2", {"phone_only_booking": "yes", "several_dentists": "no", "evening_hours": "no"}, [True] * 1 + [False] * 5)
    out = checks.results(con)
    for test in [*out["checks"], out["released_vs_passed"], *out["released_failing"]]:
        for side in ("yes", "no", "released", "passed"):
            if side in test:
                assert query.rows(con, test[side]["rows"])["total"] == test[side]["emailed"]
    evening = next(t for t in out["checks"] if t["key"] == "evening_hours")
    opened = query.rows(con, evening["yes"]["rows"])
    assert opened["label"] == "companies emailed" and opened["rows"][0] | {"account_id": None} == {
        "account_id": None, "company": "Practice c1", "people": 10, "replied": "yes"}
    rate = query.rate(con, "replied", "emailed", fit="fits")
    assert (rate["numerator"], rate["denominator"], rate["shown"]) == (6, 10, "60.0%")
    assert query.rows(con, rate["rows"])["total"] == 6
    assert query.metric(con, "leads", fit="does not fit")["value"] == 1


def test_rows_refuse_unknown_metrics_and_filters(con):
    with pytest.raises(ValueError, match="is not a metric"):
        query.rows(con, "revenue")
    with pytest.raises(ValueError, match="is not a filter"):
        query.rows(con, "leads?colour=red")


def test_a_check_that_makes_no_difference_is_suggested_for_dropping(con):
    checks.save_set(con, FOUR, "x", "test")
    common = {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}
    companies(con, "p", {**common, "has_parking": "yes"}, [True] * 10 + [False] * 10)
    companies(con, "q", {**common, "has_parking": "no"}, [True] * 10 + [False] * 10)
    made = checks.suggest_changes(con)
    pending = checks.suggestions(con)
    assert [(p["slug"], p["change"]) for p in pending] == [("has_parking", "drop")] and len(made) == 1
    assert "40 companies emailed" in pending[0]["why"]
    assert checks.suggest_changes(con) == []  # never suggested twice


def test_two_big_companies_are_too_few_to_drop_a_check(con):
    checks.save_set(con, FOUR, "x", "test")
    common = {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}
    company(con, "c1", {**common, "has_parking": "yes"}, [True] * 10 + [False] * 10)
    company(con, "c2", {**common, "has_parking": "no"}, [True] * 10 + [False] * 10)
    assert checks.suggest_changes(con) == []


def test_a_must_have_that_released_leads_beat_is_suggested_as_a_nice_to_have(con):
    checks.save_set(con, CHECKS, "x", "test")
    companies(con, "p", {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "no"}, [True] + [False] * 9)
    held = companies(con, "r", {"phone_only_booking": "yes", "several_dentists": "no", "evening_hours": "no"},
                     [True] * 9 + [False])
    for account in held:
        actions.run(con, actions.preview(con, "release_lead", account)["preview_id"], "chat")
    checks.suggest_changes(con)
    assert [(p["slug"], p["change"]) for p in checks.suggestions(con)] == [("several_dentists", "make_nice")]


def no_difference(con):
    common = {"phone_only_booking": "yes", "several_dentists": "yes", "evening_hours": "yes"}
    companies(con, "p", {**common, "has_parking": "yes"}, [True] * 10 + [False] * 10)
    companies(con, "q", {**common, "has_parking": "no"}, [True] * 10 + [False] * 10)


def test_accepting_a_suggestion_saves_a_new_check_set_and_declining_closes_it(con):
    checks.save_set(con, FOUR, "x", "test")
    no_difference(con)
    [pid] = checks.suggest_changes(con)
    shown = actions.preview(con, "accept_check_change", pid)
    assert "Nothing is sent." in shown["will_happen"]
    actions.run(con, shown["preview_id"], "chat")
    assert [c["slug"] for c in checks.active_set(con)["checks"]] == [c["slug"] for c in CHECKS]
    assert checks.suggestions(con) == []
    with pytest.raises(ValueError, match="already decided"):
        actions.preview(con, "decline_check_change", pid)


def test_a_suggestion_for_an_older_check_set_no_longer_applies(con):
    checks.save_set(con, FOUR, "x", "test")
    no_difference(con)
    [pid] = checks.suggest_changes(con)
    shown = actions.preview(con, "accept_check_change", pid)
    checks.save_set(con, FOUR, "changed meanwhile", "test")
    con.commit()
    with pytest.raises(ValueError, match="checks have changed"):
        actions.run(con, shown["preview_id"], "chat")
