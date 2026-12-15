import json
import math
import random
import re
from datetime import date, timedelta

import pytest

from hunter import facts, ingest, predict, store

# --- the Beta maths, the base rate and segment rates ---------------------------------------------


def test_the_incomplete_beta_function_matches_closed_forms():
    for x in (0.05, 0.3, 0.5, 0.8, 0.97):
        assert predict.incbeta(x, 1, 1) == pytest.approx(x, abs=1e-12)
        assert predict.incbeta(x, 2.5, 1) == pytest.approx(x ** 2.5, abs=1e-12)
        assert predict.incbeta(x, 1, 3.5) == pytest.approx(1 - (1 - x) ** 3.5, abs=1e-12)
        assert predict.incbeta(x, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(x)), abs=1e-12)
        closed = 2 / math.pi * (math.asin(math.sqrt(x)) - math.sqrt(x * (1 - x)))
        assert predict.incbeta(x, 1.5, 0.5) == pytest.approx(closed, abs=1e-12)
    assert predict.incbeta(0.3, 1.5, 0.5) == pytest.approx(0.0772743, abs=1e-7)
    assert (predict.incbeta(0, 2, 3), predict.incbeta(1, 2, 3)) == (0.0, 1.0)


def test_the_incomplete_beta_function_is_symmetric():
    for x in (0.1, 0.25, 0.5, 0.75, 0.9):
        for a, b in ((0.5, 3.5), (2, 7), (23.5, 51.5), (1.2, 0.8)):
            assert predict.incbeta(x, a, b) == pytest.approx(1 - predict.incbeta(1 - x, b, a), abs=1e-12)


def test_beta_quantiles_of_the_jeffreys_prior():
    assert predict.beta_quantile(0.05, 0.5, 0.5) == pytest.approx(0.0061558, abs=1e-7)
    assert predict.beta_quantile(0.95, 0.5, 0.5) == pytest.approx(0.9938442, abs=1e-7)
    for q in (0.1, 0.5, 0.9):
        assert predict.beta_quantile(q, 0.5, 0.5) == pytest.approx(math.sin(math.pi * q / 2) ** 2, abs=1e-9)


def test_the_base_rate_is_jeffreys():
    estimate, lo, hi = predict.jeffreys(23, 74)
    assert estimate == pytest.approx(23.5 / 75)
    assert lo < estimate < hi
    assert predict.jeffreys(0, 30)[1] == 0.0 and predict.jeffreys(30, 30)[2] == 1.0


def test_an_estimate_is_shown_in_steps_of_five_points():
    assert predict.shown(0.539, 0.387, 0.687) == "estimated chance about 55% (90% interval 39% to 69%)"
    assert predict.shown(0.03, 0.0, 0.11).startswith("estimated chance under 5% (")
    assert predict.shown(0.97, 0.9, 1.0).startswith("estimated chance over 95% (")
    assert "approximate 90% interval" in predict.shown(0.6, 0.44, 0.75, approximate=True)


def test_the_method_of_moments_matches_a_worked_example():
    alpha, beta = predict.moments([(2, 10), (5, 10), (8, 10)])  # mu 0.5, S 1.8, rho 13/45, m 32/13
    assert alpha == pytest.approx(16 / 13) and beta == pytest.approx(16 / 13)
    assert predict.segment_rate(alpha, beta, 2, 10)[0] == pytest.approx(7 / 27)


def test_segments_with_the_same_rate_are_not_used():
    assert predict.moments([(5, 10), (5, 10)]) is None
    assert predict.moments([(0, 10), (0, 10)]) is None  # the pooled rate is 0


def test_a_segment_of_four_gets_no_rate_of_its_own():
    values = ["a"] * 12 + ["b"] * 12 + ["c"] * 4
    ys = [1] * 10 + [0] * 2 + [0] * 10 + [1] * 2 + [1, 1, 1, 1]
    fitted = predict.fit_segments("industry", values, ys)
    assert set(fitted.counts) == {"a", "b"} and fitted.counts["a"] == (10, 12)


def test_the_segment_field_is_the_one_that_predicts_past_outcomes():
    rng = random.Random(3)
    ys = [int(i < 30) for i in range(60)]
    table = {"industry": ["a" if (y and rng.random() < 0.85) or (not y and rng.random() < 0.15) else "b" for y in ys],
             "colour": [rng.choice(["red", "blue"]) for _ in ys]}
    best, gains = predict.choose_segments(table, ys)
    assert best.dimension == "industry" and best.gain > 0
    even = ["red" if i % 2 else "blue" for i in range(60)]  # 15 of 30 won in each colour: no difference
    assert predict.choose_segments({"colour": even}, ys) == (None, {})

# --- the model: ridge logistic regression by IRLS ------------------------------------------------

ONE = [(0, 1.0)]


def two_groups():
    """6 of 10 won with the column at 1, 3 of 10 with it at 0."""
    rows = [[(0, 1.0), (1, 1.0)]] * 10 + [[(0, 1.0), (1, 0.0)]] * 10
    return rows, [1.0] * 6 + [0.0] * 4 + [1.0] * 3 + [0.0] * 7, [1.0] * 20


@pytest.mark.parametrize("lam", [1e-9, 1.0, 100.0])
def test_an_intercept_alone_gives_the_log_odds_whatever_the_penalty(lam):
    fit = predict.fit_logistic([ONE] * 10, [1.0] * 3 + [0.0] * 7, [1.0] * 10, [0.0])
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-9)


def test_one_column_with_almost_no_penalty_gives_the_log_odds_ratio():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1e-9])
    assert fit.coef[1] == pytest.approx(math.log(3.5), abs=1e-6)
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-6)


@pytest.mark.parametrize("lam", [0.3, 3.0, 30.0])
def test_the_gradient_is_zero_at_the_answer(lam):
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, lam])
    grad, _ = predict.gradient_and_curvature(rows, ys, ws, [0.0, lam], fit.coef)
    assert max(abs(g) for g in grad) < 1e-8


def test_a_penalty_pulls_the_weight_toward_zero():
    rows, ys, ws = two_groups()
    weights = [predict.fit_logistic(rows, ys, ws, [0.0, lam]).coef[1] for lam in (0.3, 3.0, 30.0)]
    assert weights[0] > weights[1] > weights[2] > 0


def test_cholesky_refuses_a_matrix_that_is_not_positive_definite():
    assert predict.cholesky([[1.0, 2.0], [2.0, 1.0]]) is None
    lower = predict.cholesky([[4.0, 2.0], [2.0, 3.0]])
    assert predict.solve(lower, [6.0, 5.0]) == pytest.approx([1.0, 1.0])


def test_the_model_interval_holds_its_estimate():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1.0])
    p, lo, hi = predict.model_interval(fit, rows[0])
    assert lo < p < hi and 0 < lo and hi < 1

# --- deal units and the leakage guard ------------------------------------------------------------

OBJECTION = "Honestly, the implementation looks complex for a team our size."


def add_deals(con, rows, source="crm"):
    ingest.import_rows(con, "deal", rows, source)


def deal(i, stage, created, closed="", **extra):
    return {"_id": f"D{i}", "name": f"Deal {i}", "stage": stage, "create_date": created, "close_date": closed, **extra}


def add_call(con, tmp_path, deal_name, day, said=None):
    """One conversation about a deal, dated `day`; read, with an objection when said is given."""
    folder = tmp_path / f"call-{deal_name.replace(' ', '-')}-{day}"
    folder.mkdir()
    (folder / "c.md").write_text(f"deal: {deal_name}\ndate: {day}\ntype: call\n\nBuyer: {said or 'We spoke about timing.'}\n")
    ingest.import_conversations(con, folder)
    interaction = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (f"files:{folder.name}/c.md",)).fetchone()["id"]
    facts.record(con, interaction, [{"type": "objection", "value": "complexity", "quote": said}] if said else [])
    return interaction


def by_name(found):
    return {u.name: u for u in found}


def test_deal_units_follow_the_as_of_day(con):
    add_deals(con, [
        deal(0, "Closed Won", "2025-01-10", "2025-03-05", industry="retail"),
        deal(1, "Closed Lost", "2025-02-01", "2025-06-01"),
        deal(2, "Proposal", "2025-04-01"),
        deal(3, "Proposal", "2025-08-01"),
        deal(4, "Closed Won", "2025-02-01"),
    ])
    found, info = predict.deal_units(con, "2025-05-01")
    units = by_name(found)
    assert (units["Deal 0"].outcome, units["Deal 0"].decided_at, units["Deal 0"].start) == (1, "2025-03-05", "2025-01-10")
    assert units["Deal 1"].outcome is None and units["Deal 2"].outcome is None  # Deal 1 was decided after that day
    assert "Deal 3" not in units and "Deal 4" not in units
    assert info["created_after_as_of"] == 1 and info["left_out_no_close_date"] == 1
    now = by_name(predict.deal_units(con, predict.today())[0])
    assert (now["Deal 4"].outcome, now["Deal 4"].decided_at, now["Deal 4"].close_known) == (1, predict.today(), False)
    assert now["Deal 1"].outcome == 0


def test_a_value_counts_only_from_the_day_after_it_is_dated():
    unit = predict.Unit("1", "Deal 1", "2025-01-10", None, None, [
        predict.Feature("industry", "retail", None, "record_snapshot"),
        predict.Feature("objection", "absent", "2025-02-01", "conversation_date", "fact"),
        predict.Feature("objection", "present", "2025-03-01", "conversation_date", "fact"),
        predict.Feature("objection", "absent", "2025-04-01", "conversation_date", "fact"),
        predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN),
        predict.Feature(predict.RECENT, 0.0, None, "conversation_date", "recent"),
        predict.Feature(predict.RECENT, 1.0, "2025-03-01", "conversation_date", "recent"),
    ])
    assert predict.row_at(unit, "2025-01-09") == {}  # not started yet
    assert predict.row_at(unit, "2025-01-10") == {"industry": "retail", "days_open": 0.0, predict.RECENT: 0.0}
    assert predict.row_at(unit, "2025-03-01")["objection"] == "absent"  # the present fact is dated that day
    later = predict.row_at(unit, "2025-04-15")
    assert later["objection"] == "present" and later["days_open"] == 95.0 and later[predict.RECENT] == 0.0
    assert predict.row_at(unit, "2025-03-20")[predict.RECENT] == 1.0


def test_fact_types_are_present_absent_or_unknown(con, tmp_path):
    add_deals(con, [deal(0, "Proposal", "2025-01-10"), deal(1, "Proposal", "2025-01-10")])
    add_call(con, tmp_path, "Deal 0", "2025-02-01", OBJECTION)
    add_call(con, tmp_path, "Deal 1", "2025-02-01")
    units = by_name(predict.deal_units(con, "2025-06-01")[0])
    assert predict.row_at(units["Deal 0"], "2025-02-01").get("objection") is None
    assert predict.row_at(units["Deal 0"], "2025-02-02")["objection"] == "present"
    assert predict.row_at(units["Deal 1"], "2025-02-02")["objection"] == "absent"
    assert predict.row_at(units["Deal 1"], "2025-02-02")["pain"] == "absent"


def test_a_fact_said_on_the_close_date_is_not_in_the_values_used_for_segments(con, tmp_path):
    add_deals(con, [deal(0, "Closed Lost", "2025-01-10", "2025-03-01")])
    add_call(con, tmp_path, "Deal 0", "2025-03-01", OBJECTION)
    unit = by_name(predict.deal_units(con, "2025-06-01")[0])["Deal 0"]
    assert predict.row_at(unit, unit.decided_at).get("objection") is None


def test_the_guard_excludes_fields_that_restate_the_outcome(con):
    rows = [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-01-10", "2025-03-01", region="north") for i in range(12)]
    for i, row in enumerate(rows):
        row["final_value"] = str(1000 + i)  # filled in only once a deal is decided
        if not i % 2:
            row["lost_reason"] = "budget"
    rows += [deal(20, "Proposal", "2025-02-01", region="south")]
    for i in (30, 31, 32, 33, 34, 35):
        rows.append(deal(i, "Closed Lost", "2025-01-10", "2025-03-01", region="north", trial_offer="yes"))
    rows.append(deal(36, "Proposal", "2025-02-01", trial_offer="yes"))
    add_deals(con, rows)
    excluded, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    rules = {e["dimension"]: e["rule"] for e in excluded}
    assert rules == {"stage": 1, "lost_reason": 1, "final_value": 2, "trial_offer": 3}
    assert "region" not in rules and notes == []


def test_stage_is_never_a_feature_whatever_its_values(con):
    add_deals(con, [deal(i, "Discovery", "2025-01-10") for i in range(3)])
    excluded, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    assert [e["dimension"] for e in excluded] == ["stage"]


def test_with_no_open_deals_the_guard_says_rule_two_could_not_run(con):
    add_deals(con, [deal(i, "Closed Won", "2025-01-10", "2025-03-01") for i in range(3)])
    _, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    assert "no open deals" in notes[0]


def test_the_demo_company_s_lost_reason_is_excluded(con, tmp_path):
    from hunter import sample

    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    excluded, _ = predict.guard(predict.deal_units(con, "2026-12-15")[0])
    assert {"dimension": "lost_reason", "rule": 1, "reason": "it restates whether the deal was won or lost"} in excluded


def test_units_as_of_a_quiet_past_day_match_units_as_of_today(con, tmp_path):
    add_deals(con, [deal(0, "Closed Won", "2025-01-10", "2025-03-05", industry="retail"), deal(1, "Proposal", "2025-04-01")])
    add_call(con, tmp_path, "Deal 0", "2025-02-01", OBJECTION)
    past, now = predict.deal_units(con, "2025-12-31")[0], predict.deal_units(con, predict.today())[0]
    assert [(u.id, u.outcome, u.decided_at, sorted(map(repr, u.features))) for u in past] == \
           [(u.id, u.outcome, u.decided_at, sorted(map(repr, u.features))) for u in now]


def test_a_decided_deal_with_a_close_date_after_today_counts_as_decided_today(con):
    add_deals(con, [deal(0, "Closed Won", "2025-01-10", "2999-01-01")])
    found, info = predict.deal_units(con, predict.today())
    assert (found[0].outcome, found[0].decided_at) == (1, predict.today()) and info["close_date_after_today"] == 1

# --- prospect units, from the outreach events ------------------------------------------------------


def event(con, ts, type_, **payload):
    """An event at a given time, as hunter-outreach logs it."""
    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?,?,?,?)", (ts, type_, "test", json.dumps(payload)))


def sent(con, pid, *days):
    for step, day in enumerate(days, start=1):
        event(con, f"{day}T10:00:00Z", "outreach_sent", target=f"outbox:{pid}-{step}", step=step, prospect=pid)


def replied(con, pid, day, conversation, sort=None, kind="outreach_reply"):
    event(con, f"{day}T11:00:00Z", kind, target=f"prospect:{pid}", conversation=conversation)
    if sort:
        event(con, f"{day}T12:00:00Z", "reply_sorted", target=f"prospect:{pid}", conversation=conversation, sort=sort,
              quote="a quote from the reply")


@pytest.fixture
def outreach(con):
    sent(con, "p-quiet", "2026-01-05", "2026-01-08", "2026-01-12")
    sent(con, "p-recent", "2026-03-20")
    sent(con, "p-yes", "2026-01-05")
    replied(con, "p-yes", "2026-01-07", "c-yes", "interested")
    sent(con, "p-later", "2026-01-05")
    replied(con, "p-later", "2026-01-07", "c-later", "not now")
    sent(con, "p-out", "2026-01-05")
    replied(con, "p-out", "2026-01-09", "c-out", kind="outreach_opt_out")
    sent(con, "p-bounce", "2026-01-05")
    event(con, "2026-01-05T10:05:00Z", "outreach_bounce", target="prospect:p-bounce", cancelled=2)
    sent(con, "p-away", "2026-01-05")
    replied(con, "p-away", "2026-01-06", "c-away", "out of office")
    sent(con, "p-unsorted", "2026-01-05")
    replied(con, "p-unsorted", "2026-01-06", "c-unsorted")
    sent(con, "p-thread", "2026-01-05")
    event(con, "2026-01-06T11:00:00Z", "outreach_reply", target="prospect:p-thread", conversation="", found="thread")
    con.commit()
    return con


def test_prospects_are_decided_by_the_reply_rules(outreach):
    found, info = predict.prospect_units(outreach, "2026-03-31")
    units = {u.id: u for u in found}
    assert (units["p-quiet"].outcome, units["p-quiet"].decided_at) == (0, "2026-01-26")  # 14 days after the last email
    assert units["p-recent"].outcome is None
    assert (units["p-yes"].outcome, units["p-yes"].decided_at) == (1, "2026-01-07")
    assert (units["p-later"].outcome, units["p-out"].outcome) == (0, 0)
    assert "p-bounce" not in units
    # out of office, or seen only in the thread: a no once the 14 days close, as the GTM plan counts it
    assert [(units[p].outcome, units[p].decided_at) for p in ("p-away", "p-thread")] == [(0, "2026-01-19")] * 2
    assert units["p-unsorted"].outcome is None  # a reply nobody has sorted yet keeps the answer open
    assert info == {"bounced": 1, "waiting": 1, "not_sorted": 1}
    early = {u.id: u.outcome for u in predict.prospect_units(outreach, "2026-01-18")[0]}
    assert early["p-away"] is None and early["p-thread"] is None
    assert units["p-yes"].start == "2026-01-05"


def test_a_no_comes_14_days_after_the_last_email_sent(con):
    sent(con, "p-1", "2026-01-01", "2026-01-15")
    con.commit()
    assert predict.prospect_units(con, "2026-01-28")[0][0].outcome is None
    assert predict.prospect_units(con, "2026-01-29")[0][0].decided_at == "2026-01-29"
    sent(con, "p-2", "2026-01-01")
    con.commit()
    two = {u.id: u for u in predict.prospect_units(con, "2026-01-15")[0]}
    assert (two["p-2"].outcome, two["p-2"].decided_at) == (0, "2026-01-15")  # one email: 14 days, not 21


def test_a_reply_sorted_after_the_as_of_day_is_still_open_then(outreach):
    event(outreach, "2026-02-10T10:00:00Z", "reply_sorted", target="prospect:p-unsorted", conversation="c-unsorted",
          sort="interested", quote="a quote from the reply")
    assert {u.id: u.outcome for u in predict.prospect_units(outreach, "2026-02-01")[0]}["p-unsorted"] is None
    assert {u.id: u.outcome for u in predict.prospect_units(outreach, "2026-02-10")[0]}["p-unsorted"] == 1


def test_prospect_features_come_from_before_the_first_send(con):
    from hunter import checks

    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview.example",
                                         "industry": "dental", "company_size": "11-50"}], "sellbird")
    account = ingest.find_alias(con, "account", "id:sellbird:c1")
    set_id = checks.save_set(con, [
        {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must", "source": "offer"},
        {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must", "source": "offer"},
        {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice", "source": "offer"},
    ], "Booking software", "chat")
    con.execute("UPDATE proposal SET created_at='2026-01-01T09:00:00Z', decided_at='2026-01-01T09:00:00Z' WHERE id=?", (set_id,))
    page = ingest.put_source(con, "web", "web_page", "https://lakeview.example/", {"account_id": account, "url": "x"},
                             "Booking by phone only. Dr. Avery and Dr. Brooks.")[0]
    for slug in ("phone_only_booking", "several_dentists"):
        con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                    " VALUES (?,?,?,?,?,?,?,?)", (account, f"check:{slug}", "yes", "extracted", page, "Booking by phone only.",
                                                  "2026-01-02T09:00:00Z", "agent"))
    event(con, "2026-01-02T09:00:00Z", "lead_checked", target=f"account:{account}", check_set=set_id, domain="lakeview.example")
    event(con, "2026-01-03T09:00:00Z", "person_found", target=f"account:{account}", prospect="p-1", status="verified",
          source="published", sendable=True, reason="")
    event(con, "2026-01-04T09:00:00Z", "outreach_draft", target="outbox:1", account=account, prospect="p-1", step=1,
          angle="phone bookings", sources=[])
    sent(con, "p-1", "2026-01-05")
    con.commit()
    unit = predict.prospect_units(con, "2026-03-01")[0][0]
    row = predict.row_at(unit, unit.start)
    assert row == {"industry": "dental", "company_size": "11-50", "angle": "phone bookings", "source": "published", "fit": "fits"}
    assert {f.name: f.known_from for f in unit.features}["angle"] == "event_time"
    event(con, "2026-02-01T09:00:00Z", "lead_checked", target=f"account:{account}", check_set=set_id, domain="lakeview.example")
    con.commit()
    assert "fit" not in predict.row_at(predict.prospect_units(con, "2026-03-01")[0][0], "2026-01-05")  # checked again since


def test_a_prospect_emailed_again_later_waits_for_the_last_email(con):
    sent(con, "p-1", "2026-01-01")
    sent(con, "p-1", "2026-03-01")
    con.commit()
    assert predict.prospect_units(con, "2026-02-01")[0][0].outcome == 0
    assert predict.prospect_units(con, "2026-03-10")[0][0].outcome is None
    assert predict.prospect_units(con, "2026-03-15")[0][0].decided_at == "2026-03-15"


# --- choosing the tier and estimating -------------------------------------------------------------


def unit(i, y, start="2025-01-01", decided="2025-06-01", **values):
    features = [predict.Feature(k, v, None, "record_snapshot") for k, v in values.items()]
    return predict.Unit(str(i), f"Deal {i}", start, decided if y is not None else None, y, features)


def history(n, yes, **fields):
    """n decided units, the first `yes` of them won. Each field maps to a function of (index, outcome)."""
    return [unit(i, int(i < yes), **{k: f(i, int(i < yes)) for k, f in fields.items()}) for i in range(n)]


def leaning(i, y):
    """Won units mostly in a, lost units mostly in b, without separating them completely."""
    return "a" if (y and i % 5) or (not y and i % 3 == 0) else "b"


AT = "2025-07-01"


def test_under_twenty_decided_is_not_enough_data():
    assert predict.fit_tiers(history(19, 9), AT).allowed == "none"
    assert predict.fit_tiers(history(20, 9), AT).allowed == "T0"


def test_segment_rates_need_ten_of_the_rarer_outcome():
    assert predict.fit_tiers(history(30, 9, industry=leaning), AT).allowed == "T0"
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    assert fitted.allowed == "T1" and fitted.segments.dimension == "industry"


@pytest.mark.parametrize("n, yes, allowed", [(99, 30, "T1"), (100, 24, "T1"), (100, 25, "T2")])
def test_the_model_needs_a_hundred_decided_and_twenty_five_of_the_rarer(n, yes, allowed):
    assert predict.fit_tiers(history(n, yes, industry=leaning), AT).allowed == allowed


def test_the_model_keeps_within_its_column_cap():
    region = lambda i, y: ("north" if i % 4 else "east") if y else ("south" if i % 2 else "west")  # 3 columns
    fitted = predict.fit_tiers(history(100, 25, region=region, plan=leaning), AT)  # 25 of the rarer: a cap of 2
    assert fitted.allowed == "T2" and fitted.model.fields == ["plan"] and len(fitted.model.columns) <= 2
    assert predict.MAX_COLUMNS == 20


def test_a_rare_value_is_pooled_into_other():
    rare = lambda i, y: "tiny" if i in (0, 50, 51, 52) else leaning(i, y)
    fitted = predict.fit_tiers(history(60, 25, industry=rare), AT)
    assert "tiny" not in fitted.kept["industry"]
    preds = predict.predict_unit(fitted, unit(99, None, industry="tiny"), AT)
    assert preds["segment"]["value"] == "other"


def test_a_unit_with_no_value_for_the_segment_field_gets_the_base_rate():
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    preds = predict.predict_unit(fitted, unit(99, None), AT)
    assert preds["T1"] == fitted.base and preds["segment"] == {"dimension": "industry", "value": "unknown", "yes": None, "of": None,
                                                    "reason": "no industry is recorded for this deal"}


def test_one_outcome_only_gives_the_base_rate_and_says_why():
    fitted = predict.fit_tiers(history(30, 30, industry=leaning), AT)
    assert fitted.allowed == "T0" and fitted.base[2] == 1.0
    assert "Every decided deal was won" in fitted.notes[0]


def test_a_model_that_does_not_settle_falls_back_and_says_so(monkeypatch):
    monkeypatch.setattr(predict, "fit_logistic", lambda *args, **kwargs: None)
    fitted = predict.fit_tiers(history(100, 25, industry=leaning), AT)
    assert fitted.allowed == "T1" and "The model fit did not settle." in fitted.notes


def test_estimate_gives_every_target_each_tier_it_can():
    fitted, preds = predict.estimate(history(100, 25, industry=leaning), [unit(99, None, industry="a")], AT)
    (target, pred), = preds
    assert set(pred) >= {"T0", "T1", "T2"} and pred["segment"]["value"] == "a"
    assert pred["T1"][0] > fitted.base[0]


def test_a_field_with_more_than_thirty_values_is_skipped():
    fitted = predict.fit_tiers(history(200, 60, industry=leaning, note=lambda i, y: f"note {i % 40}"), AT)
    assert {"dimension": "note", "reason": "40 distinct values, more than 30"} in fitted.skipped


# --- scores and the backtest ----------------------------------------------------------------------


def test_scores_match_values_worked_out_by_hand():
    ps, ys, ws = [0.8, 0.3, 0.6], [1, 0, 0], [1.0, 1.0, 1.0]
    assert predict.brier(ps, ys, ws) == pytest.approx(0.163333, abs=1e-6)
    assert predict.log_loss(ps, ys, ws) == pytest.approx(0.498703, abs=1e-6)
    assert predict.brier([1 / 3] * 3, ys, ws) == pytest.approx(2 / 9)
    assert predict.skill(predict.brier(ps, ys, ws), 2 / 9) == pytest.approx(0.265, abs=1e-6)
    assert predict.skill(0.1, 0.0) is None


def test_the_bootstrap_gives_the_same_interval_twice():
    rng = random.Random(1)
    groups = [[(rng.random(), 0.4, rng.randrange(2), 1.0)] for _ in range(50)]
    first, second = predict.scores(groups), predict.scores(groups)
    assert first == second and first["skill_interval"][0] <= first["skill"] <= first["skill_interval"][1]


def test_a_calibration_table_needs_two_hundred_of_each():
    def predictions(yes, no):
        return [(0.3 + 0.4 * (i % 10) / 10, int(i < yes), 1.0, str(i)) for i in range(yes + no)]

    absent = predict.calibration(predictions(199, 200))
    assert absent == {"shown": False, "reason": "A calibration table needs 200 won and 200 lost among the scored deals. "
                                                "This history has 199 won and 200 lost."}
    table = predict.calibration(predictions(200, 200))
    assert table["shown"] and len(table["rows"]) == 10 and sum(r["units"] for r in table["rows"]) == 400


def test_tied_estimates_share_one_calibration_row():
    tied = [(0.3, int(i < 400), 1.0, str(i)) for i in range(1000)]
    assert predict.calibration(tied)["rows"] == [{"mean_estimate": 0.3, "observed_rate": 0.4, "units": 1000, "yes": 400, "no": 600}]
    two = [(0.1 if i % 2 else 0.5, int(i % 5 == 0), 1.0, str(i)) for i in range(2000)]
    rows = predict.calibration(two)["rows"]
    assert [(r["mean_estimate"], r["units"], r["observed_rate"]) for r in rows] == [(0.1, 1000, 0.2), (0.5, 1000, 0.2)]


def test_origins_start_once_twenty_are_decided_and_keep_the_latest_24():
    found = [unit(i, i % 2, start="2020-01-01", decided=f"20{20 + i // 12}-{i % 12 + 1:02d}-15") for i in range(72)]
    origins = predict.origins_for(found, "2025-12-31")
    assert len(origins) == 24 and origins[-1] == "2025-12-01" and origins[0] == "2024-01-01"
    assert predict.origins_for(found[:30], "2022-06-30")[0] == "2021-09-01"  # the 20th was decided 2021-08-15


INDUSTRIES = ["logistics", "retail", "healthcare", "software"]


def synthetic(seed, decided=600, signal=True, months=24, first="2024-01-01"):
    """Deals over 24 months whose true chance is σ(−1 + 1.2·[logistics] + 0.8·[competitor named]), or σ(−1)."""
    rng = random.Random(seed)
    begin = date.fromisoformat(first)
    as_of = begin + timedelta(days=months * 30)
    out = []
    while sum(u.outcome is not None for u in out) < decided:
        i = len(out)
        industry, competitor = rng.choice(INDUSTRIES), rng.random() < 0.4
        logit = -1 + (1.2 * (industry == "logistics") + 0.8 * competitor if signal else 0)
        y = int(rng.random() < 1 / (1 + math.exp(-logit)))
        created = begin + timedelta(days=rng.randrange(months * 30 - 10))
        closed = created + timedelta(days=rng.randrange(10, 90))
        features = [predict.Feature("industry", industry, None, "record_snapshot"),
                    predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN),
                    predict.Feature("competitor", "present" if competitor else "absent",
                                    (created + timedelta(days=5)).isoformat(), "conversation_date", "fact")]
        done = closed <= as_of
        out.append(predict.Unit(str(i), f"Deal {i}", created.isoformat(), closed.isoformat() if done else None,
                                y if done else None, features))
    return out, as_of.isoformat()


def test_the_backtest_finds_a_planted_signal():
    found, as_of = synthetic(seed=0)
    bt = predict.backtest_units(found, "deal", as_of)
    fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of))
    assert fitted.segments.dimension == "industry"
    assert bt["tiers"]["T2"]["skill_interval"][0] > 0
    assert predict.tier_and_label(fitted, bt)[:2] == ("T2", "backtested")
    assert bt["unresolved"] > 0 and len(bt["origins"]) <= 24


def test_with_no_signal_nothing_is_labelled_backtested():
    for seed in range(10):
        found, as_of = synthetic(seed=seed, signal=False)
        bt = predict.backtest_units(found, "deal", as_of)
        fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of))
        assert predict.tier_and_label(fitted, bt)[1] != "backtested", seed
        for tier in ("T1", "T2"):
            if tier in bt["tiers"] and bt["tiers"][tier].get("skill") is not None:
                assert bt["tiers"][tier]["skill"] < 0.02, (seed, tier)


def test_a_fact_equal_to_the_outcome_dated_on_the_close_day_gives_no_skill(monkeypatch):
    seen = []
    real = predict.fit_tiers

    def spy(train, at, *args, **kwargs):
        seen.append((at, [u for u in train if not u.decided_at or u.decided_at >= at]))
        return real(train, at, *args, **kwargs)

    monkeypatch.setattr(predict, "fit_tiers", spy)
    for seed in range(3):
        found, as_of = synthetic(seed=seed, signal=False)
        for u in found:
            if u.outcome is not None:
                u.features.append(predict.Feature("leak", "yes" if u.outcome else "no", u.decided_at, "conversation_date"))
        bt = predict.backtest_units(found, "deal", as_of)
        fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of))
        for tier in ("T1", "T2"):
            interval = bt["tiers"].get(tier, {}).get("skill_interval")
            assert not interval or interval[0] <= 0, (seed, tier)
        assert predict.tier_and_label(fitted, bt)[1] != "backtested", seed
    assert seen and all(not late for _, late in seen)


def test_a_tier_with_under_twenty_resolved_predictions_is_not_scored():
    found, as_of = synthetic(seed=2, decided=40, months=4)
    bt = predict.backtest_units(found, "deal", as_of)
    assert bt["tiers"]["T0"]["verdict"] == "too few resolved predictions to check"
    assert all(e["verdict"] == "too few resolved predictions to check" for e in bt["tiers"].values())


def test_with_no_create_dates_the_history_cannot_be_replayed():
    found = [predict.Unit(str(i), f"Deal {i}", None, "2025-05-01", i % 2) for i in range(30)]
    bt = predict.backtest_units(found, "deal", "2025-12-31")
    assert bt["notes"] == ["No deal has a create date, so the history cannot be replayed."] and bt["undated"] == 30


def test_a_deal_closed_before_it_was_created_is_never_scored():
    found, as_of = synthetic(seed=3, decided=200)
    found.append(predict.Unit("odd", "Odd deal", "2025-06-01", "2025-03-01", 1))
    bt = predict.backtest_units(found, "deal", as_of)
    assert bt["undated"] >= 1 and bt["resolved"] == predict.backtest_units(found[:-1], "deal", as_of)["resolved"]


# --- the two tools -------------------------------------------------------------------------------

AS_OF = "2026-01-01"
WILL = re.compile(r"\bwill\b|going to close|going to reply", re.I)


def crm(con, decided=60, open_=6, seed=1, extra=None):
    """A company's deals over 20 months: logistics wins more. extra(i, won) adds fields to decided deal i."""
    rng = random.Random(seed)
    rows = []
    for i in range(decided + open_):
        industry = rng.choice(INDUSTRIES)
        created = date(2024, 1, 1) + timedelta(days=rng.randrange(600))
        row = deal(i, "Proposal", created.isoformat(), industry=industry)
        if i < decided:
            won = rng.random() < (0.6 if industry == "logistics" else 0.2)
            row.update(stage="Closed Won" if won else "Closed Lost",
                       close_date=(created + timedelta(days=rng.randrange(10, 60))).isoformat(), **(extra(i, won) if extra else {}))
        rows.append(row)
    add_deals(con, rows)
    return con


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def test_every_open_deal_gets_an_estimate_with_its_counts(con):
    result = predict.predict(crm(con), "deal", as_of=AS_OF)
    assert result["open"] == 6 and result["total"] == 6 and len(result["estimates"]) == 6
    assert result["decided"]["total"] == 60 and result["tier_allowed"] in ("T0", "T1")
    for e in result["estimates"]:
        assert e["shown"].startswith("estimated chance") and e["label"] in ("estimate", "backtested", "base rate")
        assert e["tier"] in ("T0", "T1") and len(e["interval"]) == 2
    assert [e["estimate"] for e in result["estimates"]] == sorted((e["estimate"] for e in result["estimates"]), reverse=True)
    assert result["base_rate"]["of"] == 60 and result["backtest"]["stored_as_event"]


def test_the_demo_company_gets_estimates_and_its_lost_reason_is_excluded(con, tmp_path):
    from hunter import sample

    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    result = predict.predict(con, "deal", as_of="2026-12-15", limit=500)
    assert len(result["estimates"]) == result["open"] > 0
    assert "lost_reason" in {e["dimension"] for e in result["excluded"]}
    assert all(e["tier"] and e["label"] and e["interval"] for e in result["estimates"])


def test_a_second_call_reuses_the_stored_backtest_until_the_data_changes(con):
    crm(con)
    first = predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"]
    assert predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"] == first
    assert predict.backtest(con, "deal", as_of=AS_OF)["stored_as_event"] == first
    add_deals(con, [deal(500, "Closed Won", "2025-03-01", "2025-04-01", industry="retail")])
    assert predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"] > first


def test_a_backtest_event_holds_counts_and_no_names_or_quotes(con, tmp_path):
    crm(con)
    add_call(con, tmp_path, "Deal 1", "2025-01-15", OBJECTION)
    predict.backtest(con, "deal", as_of=AS_OF)
    payload = con.execute("SELECT payload FROM event WHERE type='backtest'").fetchone()["payload"]
    assert "Deal " not in payload and "@" not in payload and "complex" not in payload and "logistics" not in payload


def test_a_planted_leak_changes_no_estimate(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))  # two workspaces of a temporary home, never ~/.hunter
    plain, leaky = store.connect("plain"), store.connect("leaky")
    crm(plain)
    crm(leaky, extra=lambda i, won: {"final_value": "1" if won else "0"})  # equal to the outcome, filled in only at close
    a, b = predict.predict(plain, "deal", as_of=AS_OF), predict.predict(leaky, "deal", as_of=AS_OF)
    assert "final_value" in {e["dimension"] for e in b["excluded"]}
    assert [(e["id"], e["estimate"]) for e in a["estimates"]] == [(e["id"], e["estimate"]) for e in b["estimates"]]
    assert a["backtest"]["tiers"] == b["backtest"]["tiers"]
    plain.close(), leaky.close()


def test_a_conversation_after_the_as_of_day_changes_no_estimate(con, tmp_path):
    crm(con)
    before = predict.predict(con, "deal", as_of=AS_OF)
    open_deal = before["estimates"][0]["name"]
    add_call(con, tmp_path, open_deal, "2026-01-05", OBJECTION)
    after = predict.predict(con, "deal", as_of=AS_OF)
    assert [(e["id"], e["estimate"]) for e in before["estimates"]] == [(e["id"], e["estimate"]) for e in after["estimates"]]


def test_a_deal_with_no_value_in_the_segment_field_gets_the_base_rate(con):
    crm(con)
    add_deals(con, [deal(900, "Proposal", "2025-10-01")])  # no industry
    result = predict.predict(con, "deal", as_of=AS_OF, limit=100)
    lone = next(e for e in result["estimates"] if e["name"] == "Deal 900")
    assert result["tier_used"] == "T1" and result["segment_field"]["dimension"] == "industry"
    assert lone["tier"] == "T0" and lone["label"] == "base rate" and "no industry is recorded" in lone["why_this_tier"]
    assert lone["estimate"] == result["base_rate"]["estimate"]


def test_errors_are_one_plain_sentence(con):
    with pytest.raises(ValueError, match="kind must be deal or prospect."):
        predict.predict(con, "lead")
    with pytest.raises(ValueError, match="as_of must be a past date written YYYY-MM-DD."):
        predict.predict(con, "deal", as_of="yesterday")
    with pytest.raises(ValueError, match="as_of must be a past date written YYYY-MM-DD."):
        predict.predict(con, "deal", as_of="2999-01-01")
    empty = predict.predict(con, "deal")
    assert empty["label"] == "insufficient data" and empty["said"] == "No deals are loaded." and "hunter_import" in empty["next"]
    assert predict.predict(con, "prospect")["said"].startswith("No outreach has been sent from Hunter yet")
    crm(con)
    with pytest.raises(ValueError, match="No deal has id 999999."):
        predict.predict(con, "deal", ids=["999999"], as_of=AS_OF)


def test_an_id_already_decided_comes_back_with_its_outcome(con):
    crm(con)
    decided = next(u for u in predict.deal_units(con, AS_OF)[0] if u.outcome is not None)
    result = predict.predict(con, "deal", ids=[decided.id], as_of=AS_OF)
    word = "won" if decided.outcome else "lost"
    assert result["already_decided"] == [{"id": decided.id, "name": decided.name, "outcome": word,
                                          "said": f"Already decided: {word} on {decided.decided_at}."}]
    assert result["estimates"] == []


def test_no_open_deals_still_gives_the_counts_and_the_backtest(con):
    crm(con, open_=0)
    result = predict.predict(con, "deal", as_of=AS_OF)
    assert result["said"] == "No open deals to estimate." and result["decided"]["total"] == 60 and "backtest" in result


def test_too_few_decided_prospects_is_not_enough_data(outreach):
    result = predict.predict(outreach, "prospect", as_of="2026-03-31")
    assert result["label"] == "insufficient data" and result["said"].startswith("Not enough data yet. 6 prospects")
    assert "1 more were emailed too recently" in result["said"] and "1 whose address bounced" in result["said"]
    assert "1 more have a reply not sorted yet" in result["said"]


def test_no_tool_result_says_will(con, tmp_path, outreach):
    from hunter import sample

    results = [predict.predict(outreach, "prospect", as_of="2026-03-31"), predict.backtest(outreach, "prospect", as_of="2026-03-31")]
    results.append(predict.predict(con, "deal"))
    crm(con)
    add_deals(con, [deal(900, "Proposal", "2025-10-01")])
    decided = next(u.id for u in predict.deal_units(con, AS_OF)[0] if u.outcome is not None)
    results += [predict.predict(con, "deal", as_of=AS_OF, limit=100), predict.backtest(con, "deal", as_of=AS_OF),
                predict.predict(con, "deal", ids=[decided], as_of=AS_OF)]
    sample.generate(tmp_path / "s")
    demo = store.connect("demo-words")
    sample.load(demo, tmp_path / "s")
    results += [predict.predict(demo, "deal", as_of="2026-12-15", limit=500), predict.backtest(demo, "deal", as_of="2026-12-15")]
    for kind, as_of in (("lead", ""), ("deal", "2999-01-01"), ("deal", "soon")):
        with pytest.raises(ValueError) as error:
            predict.predict(con, kind, as_of=as_of)
        results.append({"error": str(error.value)})
    demo.close()
    for result in results:
        for text in strings(result):
            assert not WILL.search(text), text
    for result in results:
        for e in result.get("estimates", []):
            assert e["label"] and e["shown"].startswith("estimated chance")
        if not result.get("estimates") and "error" not in result and "origins" not in result:
            assert result["label"] in ("insufficient data", "base rate", "estimate", "backtested")


def test_ids_may_carry_spaces(con):
    crm(con)
    open_id = next(u.id for u in predict.deal_units(con, AS_OF)[0] if u.outcome is None)
    result = predict.predict(con, "deal", ids=[f" {open_id} "], as_of=AS_OF)
    assert [e["id"] for e in result["estimates"]] == [open_id]


# --- fix round 1 ---------------------------------------------------------------------------------


def test_rule_two_looks_at_the_deals_open_today_not_those_open_as_of(con):
    rows = [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-01-10", "2025-03-01", final_value=str(100 + i)) for i in range(8)]
    rows.append(deal(20, "Proposal", "2025-01-10"))
    add_deals(con, rows)
    excluded, _ = predict.guard(predict.deal_units(con, "2025-02-01")[0])
    assert {e["dimension"]: e["rule"] for e in excluded}["final_value"] == 2


def test_a_probability_field_is_excluded_whatever_its_values(con):
    rows = [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-01-10", "2025-03-01",
                 deal_probability="100" if i % 2 else "0") for i in range(12)]
    rows += [deal(20, "Proposal", "2025-02-01", deal_probability="40"), deal(21, "Proposal", "2025-02-01", deal_probability="60")]
    add_deals(con, rows)
    excluded, _ = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    assert {e["dimension"]: e["rule"] for e in excluded}["deal_probability"] == 1


def test_deals_without_a_create_date_are_counted(con):
    add_deals(con, [deal(0, "Proposal", ""), deal(1, "Proposal", "2025-01-10")])
    found, info = predict.deal_units(con, "2025-06-01")
    assert info["undated"] == 1 and [u.name for u in found] == ["Deal 1"]


def test_an_opt_out_after_an_interested_reply_is_a_no(con):
    sent(con, "p-1", "2026-01-05")
    replied(con, "p-1", "2026-01-06", "c1", "interested")
    replied(con, "p-1", "2026-01-08", "c2", kind="outreach_opt_out")
    con.commit()
    unit = predict.prospect_units(con, "2026-02-01")[0][0]
    assert (unit.outcome, unit.decided_at) == (0, "2026-01-08")


def test_the_counters_count_each_prospect_once(con):
    sent(con, "p-1", "2026-01-05")
    replied(con, "p-1", "2026-01-06", "c1")
    replied(con, "p-1", "2026-01-07", "c2")
    con.commit()
    assert predict.prospect_units(con, "2026-02-01")[1]["not_sorted"] == 1


def test_a_prospect_carries_no_person_fields(outreach):
    names = {f.name for u in predict.prospect_units(outreach, "2026-03-31")[0] for f in u.features}
    assert not names & {"seniority", "department"}


def test_a_draft_or_person_found_logged_after_the_first_send_is_ignored(con):
    event(con, "2026-01-06T09:00:00Z", "outreach_draft", target="outbox:9", account=1, prospect="p-1", step=1, angle="late angle", sources=[])
    event(con, "2026-01-06T09:00:00Z", "person_found", target="account:1", prospect="p-1", source="late", sendable=True)
    sent(con, "p-1", "2026-01-05")  # logged later than the draft, but its time is earlier
    con.commit()
    names = {f.name for f in predict.prospect_units(con, "2026-02-01")[0][0].features}
    assert not names & {"angle", "source"}


def test_a_bounce_after_the_as_of_day_is_not_counted(con):
    sent(con, "p-1", "2026-01-05")
    event(con, "2026-02-10T09:00:00Z", "outreach_bounce", target="prospect:p-1", cancelled=1)
    con.commit()
    found, info = predict.prospect_units(con, "2026-02-01")
    assert [u.id for u in found] == ["p-1"] and info["bounced"] == 0


# --- fix round 1 ----------------------------------------------------------------------------------


def test_a_small_other_segment_gives_the_base_rate_with_a_reason():
    rare = [unit(100 + i, i % 2, industry=f"rare{i}") for i in range(4)]
    fitted = predict.fit_tiers(history(30, 10, industry=leaning) + rare, AT)
    assert fitted.allowed == "T1"
    preds = predict.predict_unit(fitted, unit(999, None, industry="rare0"), AT)
    seg = preds["segment"]
    assert seg["value"] == "other" and seg["yes"] is None and seg["of"] is None
    assert "other" in seg["reason"] and "fewer than 5" in seg["reason"]
    assert preds["T1"] == fitted.base


def test_fit_tiers_drops_units_not_decided_before_the_cut_off():
    late = [unit(100 + i, i % 2, decided="2025-09-01", industry="a") for i in range(10)]
    on_day = [unit(200, 1, decided=AT, industry="a")]
    fitted = predict.fit_tiers(history(30, 10, industry=leaning) + late + on_day, AT)
    assert fitted.decided == 30 and fitted.yes == 10


def test_a_tier_that_never_ran_has_its_own_note():
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    _, _, notes = predict.tier_and_label(fitted, {"tiers": {"T0": {}}})
    assert notes and "too few resolved" not in notes[0] and "did not run" in notes[0]


def test_the_intervals_do_not_depend_on_the_order_of_the_units():
    found, as_of = synthetic(seed=5, decided=150)
    a = predict.backtest_units(found, "deal", as_of)["tiers"]
    b = predict.backtest_units(list(reversed(found)), "deal", as_of)["tiers"]
    assert a == b


def test_a_deal_closed_before_it_was_created_is_left_out_of_training_too():
    found, as_of = synthetic(seed=3, decided=200)
    plain = predict.backtest_units(found, "deal", as_of)["origins"]
    odd = predict.Unit("odd", "Odd deal", "2025-06-01", "2024-03-01", 1)
    assert predict.backtest_units(found + [odd], "deal", as_of)["origins"] == plain


# --- final review fixes ----------------------------------------------------------------------------


def test_an_export_with_no_create_date_column_still_estimates_today(con):
    rows = [{"_id": f"D{i}", "name": f"Deal {i}", "stage": "Closed Won" if i % 3 == 0 else "Closed Lost",
             "close_date": f"2025-{1 + i % 12:02d}-15", "industry": "retail"} for i in range(30)]
    rows += [{"_id": f"D{i}", "name": f"Deal {i}", "stage": "Proposal", "industry": "retail"} for i in range(30, 33)]
    add_deals(con, rows)
    result = predict.predict(con, "deal")
    assert result["label"] != "insufficient data" and len(result["estimates"]) == 3
    assert result["decided"]["total"] == result["base_rate"]["of"] == 30
    assert result["backtest"]["notes"] == ["No deal has a create date, so the history cannot be replayed."]
    assert predict.predict(con, "deal", as_of="2025-12-31")["left_out"]["undated"] == 33  # a past day cannot place them


def test_the_decided_count_shown_is_the_count_fitted(con):
    crm(con)
    add_deals(con, [deal(700 + i, "Closed Won" if i % 2 else "Closed Lost", "2025-02-01") for i in range(8)])  # no close date
    now = predict.predict(con, "deal")
    assert now["decided"]["total"] == now["base_rate"]["of"] == 68
    assert now["backtest"]["undated"] == 8  # decided today as far as Hunter knows, but the replay cannot place them
    past = predict.predict(con, "deal", as_of=AS_OF)
    assert past["decided"]["total"] == past["base_rate"]["of"] == 60 and past["left_out"]["left_out_no_close_date"] == 8
    assert predict.backtest(con, "deal", as_of=AS_OF)["decided"]["total"] == 60


def test_not_enough_data_never_quotes_twenty_or_more(con):
    add_deals(con, [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-02-01") for i in range(25)]
              + [deal(99, "Proposal", "2025-03-01")])
    labels = []
    for as_of in ("", "2025-12-31"):
        result = predict.predict(con, "deal", as_of=as_of)
        labels.append(result["label"])
        if result["label"] == "insufficient data":
            quoted = re.match(r"Not enough data yet\. (\d+) ", result["said"])
            assert int(quoted.group(1)) == result["decided"]["total"] < predict.MIN_DECIDED
            assert "25 decided with no close date" in result["said"]
    assert labels == ["base rate", "insufficient data"]


def test_account_fields_set_at_a_win_are_excluded(con):
    accounts = [{"name": f"Co {i}", "domain": f"co{i}.example", "type": " Customer " if i % 2 else "Prospect",
                 "lifecycle_stage": "evangelist" if i % 2 else "opportunity",
                 "industry": "retail" if i % 3 else "logistics"} for i in range(14)]
    ingest.import_rows(con, "account", accounts, "crm")
    rows = [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-01-10", "2025-03-01", account_domain=f"co{i}.example")
            for i in range(12)]
    rows += [deal(i, "Proposal", "2025-02-01", account_domain=f"co{i}.example") for i in (12, 13)]
    add_deals(con, rows)
    excluded, _ = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    rules = {e["dimension"]: e["rule"] for e in excluded}
    assert rules["type"] == 1 and rules["lifecycle_stage"] == 1 and "industry" not in rules


def test_the_snapshot_note_says_the_replay_can_look_better_than_live_estimates():
    note = predict.SNAPSHOT_NOTE.format(kind="deal")
    assert "look better than" in note and "final value" in note and "worse" not in note


def test_why_this_tier_says_predicted_better_only_when_the_replay_backed_it():
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    target = unit(99, None, industry="a")
    preds = predict.predict_unit(fitted, target, AT)
    estimate = predict._one(fitted, target, preds, "T1", "estimate", "deal", [])
    backed = predict._one(fitted, target, preds, "T1", "backtested", "deal", [])
    assert "predicted past" not in estimate["why_this_tier"] and "industry" in estimate["why_this_tier"]
    assert "predicted past deals better" in backed["why_this_tier"]


def test_a_model_dropped_to_the_base_rate_gives_the_drop_as_its_reason():
    fitted = predict.fit_tiers(history(100, 25, industry=leaning), AT)
    fitted.segments = None  # no segment field to fall back to
    tier, label, notes = predict.tier_and_label(fitted, {"tiers": {"T2": {"skill": -0.1, "skill_interval": [-0.2, -0.05]}}})
    target = unit(99, None, industry="a")
    one = predict._one(fitted, target, predict.predict_unit(fitted, target, AT), tier, label, "deal", notes)
    assert tier == "T0" and one["why_this_tier"] == "T0: " + notes[0] and "did worse" in notes[0]


def test_a_product_doc_never_reaches_units_or_the_fit(con, tmp_path):
    from pathlib import Path

    from hunter import sample

    sample.generate(tmp_path / "s", deals=120, accounts=30)
    sample.load(con, tmp_path / "s")

    def shape():
        found, info = predict.units(con, "deal", "2099-01-01")
        fitted = predict.fit_tiers(predict.trainable(found, "2099-01-01"), "2099-01-01")
        return json.dumps({"units": [(u.id, u.outcome, [(f.name, f.value, f.known_at) for f in u.features]) for u in found],
                           "info": info, "fitted": repr(fitted)}, sort_keys=True, default=repr)

    before = shape()
    ingest.import_product_docs(con, Path(__file__).parent / "fixtures" / "product_docs", "Route Planner")
    doc = con.execute("SELECT id, prop_source FROM object WHERE key LIKE 'product_doc:%' ORDER BY id").fetchone()
    src = json.loads(doc["prop_source"])["file"]
    deal = con.execute("SELECT id FROM object WHERE type='deal'").fetchone()["id"]
    con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                " VALUES (?, 'objection', 'complexity', 'extracted', ?, 'x', '', 'sql')", (deal, src))
    con.execute("INSERT INTO link(type, from_id, to_id) VALUES ('interaction_deal', ?, ?)", (doc["id"], deal))
    con.execute("UPDATE object SET props=json_set(props, '$.date', '2020-01-01') WHERE id=?", (doc["id"],))
    assert shape() == before


def test_a_check_answer_counts_only_from_a_web_page(con):
    con.execute("INSERT INTO object(type, key, name, props, prop_source, updated_at)"
                " VALUES ('account', 'a:1', 'A', '{}', '{}', '')")
    acct = con.execute("SELECT id FROM object WHERE key='a:1'").fetchone()["id"]
    for i, kind in enumerate(("slack_thread", "web_page")):
        src = con.execute("INSERT INTO source_record(source, kind, source_id, payload, text, imported_at, content_hash)"
                          " VALUES ('t', ?, ?, '{}', 'x', '', ?)", (kind, f"s{i}", f"h{i}")).lastrowid
        con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                    " VALUES (?, 'check:q', ?, 'extracted', ?, 'x', '2020-01-01', 'sql')", (acct, kind, src))
    row = con.execute(predict.CHECK_ANSWER_SQL, (acct, "check:q", "2030-01-01")).fetchone()
    assert row["value"] == "web_page"


def test_a_deal_s_linked_products_are_a_feature(con):
    add_deals(con, [deal(1, "Proposal", "2025-01-01", product="Route Planner;Fleet Tracker"), deal(2, "Proposal", "2025-01-01")])
    units, _ = predict.deal_units(con, AS_OF)
    found = {u.name: [f for f in u.features if f.name == "product"] for u in units}
    assert [(f.value, f.known_at, f.known_from) for f in found["Deal 1"]] == [("Fleet Tracker; Route Planner", None, "record_snapshot")]
    assert found["Deal 2"] == []


# --- decided deals with no close date (audit C1) ---------------------------------------------------


def no_close_dates(con, lost_dated=False):
    """400 decided deals with no signal (35% won), 30 open; lost deals carry no close date unless lost_dated."""
    rng, now = random.Random(7), date.fromisoformat(predict.today())
    rows = []
    for i in range(400):
        created = now - timedelta(days=rng.randrange(80, 700))
        won = rng.random() < 0.35
        closed = (created + timedelta(days=rng.randrange(10, 50))).isoformat()
        rows.append(deal(i, "Closed Won" if won else "Closed Lost", created.isoformat(),
                         closed if won or lost_dated else ""))
    for i in range(400, 430):
        rows.append(deal(i, "Proposal", (now - timedelta(days=6 + 50 * (i % 2))).isoformat()))
    add_deals(con, rows)
    return con


def test_a_decided_deal_with_no_close_date_invents_no_days_open_signal(con):
    result = predict.predict(no_close_dates(con), "deal", limit=100)
    base = result["base_rate"]["estimate"]
    assert all(abs(e["estimate"] - base) < 0.1 for e in result["estimates"]), \
        sorted({(e["estimate"], e["tier"]) for e in result["estimates"]})
    assert "days_open" not in (result.get("model") or {}).get("fields", [])
    assert any("no close date" in n for n in result["notes"])


def test_decided_deals_with_no_close_date_are_seen_once_with_no_dated_numbers():
    found = [unit(i, i % 3 == 0, start="2025-01-01", decided="2025-03-01") for i in range(150)]
    for u in found[::2]:
        u.features += [predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN)]
        u.decided_at, u.close_known = "2026-06-01", False
    assert predict._row_times(found[0], "deal", "2026-06-02") == ["2026-06-01"]
    fitted = predict.fit_tiers(found, "2026-06-02")
    assert predict.DAYS_OPEN not in fitted.kept and predict.DAYS_OPEN not in fitted.numbers


def test_with_every_close_date_known_days_open_still_counts(con):
    result = predict.predict(no_close_dates(con, lost_dated=True), "deal", limit=100)
    assert not any("no close date" in n for n in result["notes"])


def test_a_prospect_unit_names_the_company_it_was_found_at(con):
    event(con, "2026-01-04T10:00:00Z", "person_found", target="account:7", prospect="p-1", sendable=True)
    sent(con, "p-1", "2026-01-05")
    sent(con, "p-2", "2026-01-05")
    con.commit()
    units = {u.id: u for u in predict.prospect_units(con, "2026-03-31")[0]}
    assert units["p-1"].account == 7 and units["p-2"].account is None
