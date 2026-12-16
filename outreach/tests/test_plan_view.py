import json
from datetime import datetime

from conftest import approved_plan, first_sent, plan_inputs, reply_event

from hunter import actions
from hunter.store import log
from hunter_outreach import plan, report

SENT = "2026-11-02T15:00:00"
LATER = datetime(2026, 12, 1, 15, 0)


async def test_the_plan_view_shows_each_arm_s_counts_chance_label_guardrail_and_the_caveat(con):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    for n in range(plan.LABEL_MIN):  # enough counted on each side for the chance to be shown as a number
        await first_sent(con, a, f"a{n}", SENT)
        await first_sent(con, b, f"b{n}", SENT)
    for n in range(3):
        reply_event(con, f"a{n}", sort="interested")
    out = await plan.view(con, now=LATER)
    rows = {r["arm"]: r for r in out["arms"]}
    assert (rows[a]["sent"], rows[a]["counted"], rows[a]["interested"], rows[a]["alpha"], rows[a]["beta"]) == (
        30, 30, 3, 4, 28)
    assert rows[a]["chance_of_being_best_from_these_counts"] > rows[b]["chance_of_being_best_from_these_counts"]
    assert rows[a]["next_slots"] > rows[b]["next_slots"] >= 4 and out["split"] == "next"
    assert {r["label"] for r in out["arms"]} <= {"strong", "preliminary", "no clear difference", "insufficient data"}
    assert rows[a]["guardrail"] == "ok" and out["caveat"] == plan.CAVEAT
    text = json.dumps(out)
    assert "winner" not in text and "proven" not in text and "drives" not in text
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='gtm_allocation'").fetchone()[0] == 0  # nothing logged


async def test_the_view_suggests_retiring_only_past_100_counted_and_under_5_percent(con, monkeypatch):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    fake = {a: {"sent": 120, "counted": 100, "interested": 0, "failures": 100, "replied": 0, "opted_out": 0,
                "bounced": 0, "alpha": 1, "beta": 101},
            b: {"sent": 120, "counted": 100, "interested": 12, "failures": 88, "replied": 12, "opted_out": 0,
                "bounced": 0, "alpha": 13, "beta": 89}}
    monkeypatch.setattr(plan, "counts", lambda con, version, now=None: fake)
    out = await plan.view(con)
    assert len(out["suggestions"]) == 1 and "Hunter suggests retiring" in out["suggestions"][0]
    assert "from these counts" in out["suggestions"][0]


async def test_a_paused_arm_is_shown_with_its_rule_and_every_arm_paused_says_what_to_do(con):
    _, v = await approved_plan(con)
    for arm in v["arms"]:
        log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=arm["id"], rule="bounces: 1 of 10", sent=10,
            opted_out=0, bounced=1, cancelled=0)
    con.commit()
    out = await plan.view(con)
    assert {r["guardrail"] for r in out["arms"]} == {"bounces: 1 of 10"} and len(out["suggestions"]) == 2
    assert out["next"].startswith("Every arm is paused")


async def test_retiring_an_arm_the_counts_do_not_show_doing_worse_says_so(con):
    sources, v = await approved_plan(con)
    inputs = plan_inputs(sources, v["check_set"])
    inputs["angles"], inputs["arms"] = inputs["angles"][:1], inputs["arms"][:1]
    shown = plan.preview(con, inputs)
    assert "The counts do not show" in shown["will_happen"] and "from these counts" in shown["will_happen"]


async def test_the_report_counts_plans_arms_and_re_runs_every_allocation(con):
    _, v = await approved_plan(con)
    a = v["arms"][0]["id"]
    await first_sent(con, a, "a1", SENT)
    plan.open_allocation(con)
    measured, trial = report.measures(con), report.trial(con)
    assert measured["plans"]["versions"] == 1 and measured["plans"]["arms"] == 2
    assert measured["plans"]["caveat"] == plan.CAVEAT and len(measured["plans"]["by_arm"]) == 2
    assert (trial["plan_versions"], trial["arms"], trial["allocations"], trial["allocations_matched_on_rerun"]) == (1, 2, 1, 1)
    assert trial["plan_quotes"] == trial["plan_quotes_found_word_for_word"] == 4
    assert trial["wikidata_companies_found"] == 0
    assert not [value for value in trial.values() if isinstance(value, str)]


async def test_without_a_plan_the_view_says_how_to_make_one(con):
    out = await plan.view(con)
    assert out["plan"] is None and "outreach_read_own_site" in out["next"]


async def test_the_view_still_reads_when_the_fit_checks_changed_and_says_a_new_version_is_needed(con):
    from hunter import checks

    await approved_plan(con)
    checks.save_set(con, [{**c, "role": "must"} for c in checks.active_set(con)["checks"]], "x", "test")
    con.commit()
    out = await plan.view(con)
    assert out["split"] == "next" and any("check set changed" in s and "new plan version" in s for s in out["suggestions"])


def _fake(counted, interested):
    return {"sent": counted, "counted": counted, "interested": interested, "failures": counted - interested,
            "replied": interested, "opted_out": 0, "bounced": 0, "alpha": 1 + interested,
            "beta": 1 + counted - interested}


async def test_no_retire_suggestion_at_99_counted_or_at_5_percent_or_more(con, monkeypatch):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    monkeypatch.setattr(plan, "counts", lambda con, version, now=None: {a: _fake(99, 0), b: _fake(99, 12)})
    monkeypatch.setattr(plan, "next_split", lambda con, version, now=None: {
        "chance": {a: 0.01, b: 0.99}, "shares": {a: 0.2, b: 0.8}, "slots": {a: 2, b: 8}})
    assert (await plan.view(con))["suggestions"] == []  # 99 counted
    monkeypatch.setattr(plan, "counts", lambda con, version, now=None: {a: _fake(100, 5), b: _fake(100, 6)})
    monkeypatch.setattr(plan, "next_split", lambda con, version, now=None: {
        "chance": {a: 0.05, b: 0.95}, "shares": {a: 0.2, b: 0.8}, "slots": {a: 2, b: 8}})
    assert (await plan.view(con))["suggestions"] == []  # exactly 5%


def test_under_5_counted_is_insufficient_data():
    got = {"x": _fake(4, 4), "y": _fake(4, 0)}
    assert plan.labels(got) == {"x": "insufficient data", "y": "insufficient data"}


async def test_the_report_counts_a_wikidata_company_as_readable_when_its_page_record_exists(con):
    from hunter import checks
    from hunter_outreach import find, sb
    from conftest import fit_company

    st = await sb.state()
    ids = {}
    for name, domain in (("Fitting Ltd", "fitting.example"), ("Bare Ltd", "bare.example")):
        ids[domain] = await st.add_company(sb.Company(name=name, domain=domain, website=f"https://{domain}",
                                                      source="wikidata", external_id=f"wikidata:{domain}"))
    find.sync(con)
    account = checks.account_for_company(con, ids["fitting.example"])
    fit_company(con, account, "fitting.example")
    con.execute("UPDATE source_record SET text=NULL WHERE kind='web_page'")  # its text expired
    con.commit()
    trial = report.trial(con)
    assert (trial["wikidata_companies_found"], trial["wikidata_companies_readable"],
            trial["wikidata_companies_fitting"]) == (2, 1, 1)


async def test_with_an_allocation_open_the_view_s_chance_is_from_today_s_counts_and_its_slots_are_the_open_split(con):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    opened = plan.open_allocation(con)  # nothing counted yet: an even chance
    for n in range(plan.LABEL_MIN):
        await first_sent(con, a, f"a{n}", SENT)
        await first_sent(con, b, f"b{n}", SENT)
    for n in range(4):
        reply_event(con, f"a{n}", sort="interested")
    out = await plan.view(con, now=LATER)
    rows = {r["arm"]: r for r in out["arms"]}
    assert out["split"] == "open"
    assert {arm: rows[arm]["next_slots"] for arm in (a, b)} == opened["slots"]
    today = plan.next_split(con, v, now=LATER)["chance"]
    assert {arm: rows[arm]["chance_of_being_best_from_these_counts"] for arm in (a, b)} == today
    assert rows[a]["chance_of_being_best_from_these_counts"] > opened["chance"][a] + 0.3


# --- five lucky replies never read as proof (audit I7) ----------------------------------------------------


def test_five_interested_of_five_against_none_of_five_is_never_strong():
    assert plan.labels({"x": _fake(5, 5), "y": _fake(5, 0)}) == {"x": "preliminary", "y": "preliminary"}
    assert set(plan.labels({"x": _fake(5, 4), "y": _fake(6, 0)}).values()) == {"preliminary"}


def test_strong_needs_the_minimum_counted_on_each_side_compared():
    assert plan.labels({"x": _fake(plan.LABEL_MIN, 12), "y": _fake(plan.LABEL_MIN, 0)}) == {"x": "strong", "y": "strong"}
    assert plan.labels({"x": _fake(plan.LABEL_MIN, 12), "y": _fake(plan.LABEL_MIN - 1, 0)}) == {
        "x": "preliminary", "y": "preliminary"}


async def test_below_the_minimum_counted_the_chance_reads_too_few_to_say_and_the_view_says_the_split_was_adaptive(con):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    for n in range(3):
        await first_sent(con, a, f"a{n}", SENT)
        await first_sent(con, b, f"b{n}", SENT)
    reply_event(con, "a0", sort="interested")
    out = await plan.view(con, now=LATER)
    assert {r["chance_of_being_best_from_these_counts"] for r in out["arms"]} == {"too few to tell"}
    assert "adaptive" in out["labels_note"] and str(plan.LABEL_MIN) in out["labels_note"]


async def test_the_snapshot_reads_the_plan_without_pausing_an_arm(con):
    _, v = await approved_plan(con)
    a = v["arms"][0]["id"]
    for n in range(10):
        await first_sent(con, a, f"p{n}", SENT)
    reply_event(con, "p0", kind="outreach_bounce")
    before = con.execute("SELECT COUNT(*) FROM event").fetchone()[0]
    row = next(r for r in plan.snapshot(con)["arms"] if r["arm"] == a)
    assert row["status"] == "live"
    assert row["guardrail"].startswith("breaks a rule, paused at the sender's next cycle: bounces: 1 of 10")
    assert con.execute("SELECT COUNT(*) FROM event").fetchone()[0] == before
    viewed = next(r for r in (await plan.view(con))["arms"] if r["arm"] == a)
    assert viewed["status"] == "paused" and viewed["guardrail"].startswith("bounces: 1 of 10")
