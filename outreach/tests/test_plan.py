import json
from datetime import date

import pytest
from conftest import (AUDIT, PLAN_OFFER, RERUNS, SEGMENT, TARGET, angle, approved_plan, owner_material, plan_checks,
                      plan_inputs, run_plan, save_settings, won_deals)

from hunter import actions, checks
from hunter_outreach import plan, settings, target


async def test_a_plan_is_shown_whole_and_saved_only_when_its_preview_runs(con):
    sources = await owner_material(con)
    shown = plan.preview(con, plan_inputs(sources, plan_checks(con)))
    said = shown["will_happen"]
    assert "plan 1 version 1" in said and RERUNS in said and "your description" in said
    assert "hate re-running payroll" in said and plan.CAVEAT in said and "Nothing is searched or sent" in said
    assert plan.current(con) is None
    actions.run(con, shown["preview_id"], "test")
    v = plan.current(con)
    assert (v["plan"], v["version"], v["parent"], v["status"]) == (1, 1, None, "approved")
    assert v["preview_id"] == shown["preview_id"] and isinstance(v["seed"], int)
    assert v["sequence"] == {"steps": [1, 2, 3], "words": [60, 50, 30], "days": [0, 3, 7]}
    assert (v["floor"], v["reply_window_days"], v["batch_size"]) == (0.2, 14, 20)
    assert [a["status"] for a in v["arms"]] == ["live", "live"] and all(a["id"].startswith("arm-") for a in v["arms"])
    assert v["basis"]["won_deals_with_quotes"] == 0


async def test_a_new_version_retires_its_parent_and_keeps_the_ids_of_what_did_not_change(con):
    sources, first = await approved_plan(con)
    second = run_plan(con, plan_inputs(sources, first["check_set"], batch_size=30))
    assert (second["plan"], second["version"], second["parent"]) == (1, 2, 1)
    assert [a["id"] for a in second["arms"]] == [a["id"] for a in first["arms"]]
    statuses = [json.loads(r[0])["status"] for r in con.execute("SELECT payload FROM event WHERE type='gtm_plan'")]
    assert statuses == ["approved", "retired", "approved"]
    edited = {**SEGMENT, "titles": ["Payroll manager"]}
    third = run_plan(con, plan_inputs(sources, first["check_set"], segments=[edited]))
    assert not {a["id"] for a in third["arms"]} & {a["id"] for a in first["arms"]}  # an edited segment starts fresh
    fresh = run_plan(con, plan_inputs(sources, first["check_set"], segments=[edited], new_plan=True,
                                      offer="Payroll checks that finance teams trust every single week."))
    assert (fresh["plan"], fresh["version"], fresh["parent"]) == (2, 1, None)
    assert not {a["id"] for a in fresh["arms"]} & {a["id"] for a in third["arms"]}  # a new plan's counts start fresh


async def test_a_version_that_changes_both_the_segments_and_the_angles_is_refused(con):
    sources, first = await approved_plan(con)
    inputs = plan_inputs(sources, first["check_set"], segments=[{**SEGMENT, "titles": ["Payroll manager"]}])
    inputs["angles"][1]["name"] = "Audit: overtime answered before anyone asks"
    inputs["arms"][1]["angle"] = inputs["angles"][1]["name"]
    with pytest.raises(ValueError, match="changes both the segments"):
        plan.preview(con, inputs)


async def test_a_changed_check_set_counts_as_a_segment_change(con):
    sources, first = await approved_plan(con)
    newer = checks.save_set(con, [{**c, "role": "must"} for c in checks.active_set(con)["checks"]], "x", "test")
    con.commit()
    inputs = plan_inputs(sources, newer)
    inputs["angles"][1]["name"] = "Audit: overtime answered before anyone asks"
    inputs["arms"][1]["angle"] = inputs["angles"][1]["name"]
    with pytest.raises(ValueError, match="changes both the segments \\(or the fit checks\\)"):
        plan.preview(con, inputs)


@pytest.mark.parametrize("change, message", [
    ("four_live", "1 to 3 live arms; this one has 4"),
    ("unused_angle", "is used by no live arm"),
    ("fake_fact", "fact 999 is not a buyer quote from a deal you won"),
    ("not_on_page", "does not appear word for word in the owner's page"),
    ("old_checks", "check_set must be the active check set"),
    ("one_angle", "A first plan has 2 or 3"),
    ("unknown_field", "Hunter does not know daily_limit"),
    ("unknown_source", "'yelp' is not a source"),
    ("paid_without_key", "needs a key"),
    ("same_pair", "two arms are the same segment and angle"),
    ("bad_qid", "not a Wikidata id"),
])
async def test_each_refusal_names_its_reason(con, change, message):
    sources = await owner_material(con)
    inputs = plan_inputs(sources, plan_checks(con))
    if change == "four_live":
        inputs["segments"] = [SEGMENT, {**SEGMENT, "name": "UK haulage, larger", "size_band": "500 or more"}]
        inputs["arms"] += [{"segment": "UK haulage, larger", "angle": a, "status": "live"} for a in (RERUNS, AUDIT)]
    elif change == "unused_angle":
        inputs["arms"][1]["status"] = "paused"
    elif change == "fake_fact":
        inputs["angles"][0]["pain"]["evidence"] = {"kind": "fact", "fact_id": 999, "quote": "a quote of some length"}
    elif change == "not_on_page":
        inputs["angles"][0]["proof"]["evidence"]["quote"] = "We cut payroll corrections to zero"
    elif change == "old_checks":
        inputs["check_set"] = 999
    elif change == "one_angle":
        inputs["angles"], inputs["arms"] = inputs["angles"][:1], inputs["arms"][:1]
    elif change == "unknown_field":
        inputs["daily_limit"] = 50
    elif change == "unknown_source":
        inputs["segments"] = [{**SEGMENT, "source": "yelp"}]
    elif change == "paid_without_key":
        inputs["segments"] = [{**SEGMENT, "source": "serper", "filters": {"industries": ["haulage"], "cities": ["Leeds"]}}]
    elif change == "same_pair":
        inputs["arms"].append(dict(inputs["arms"][0]))
    elif change == "bad_qid":
        inputs["segments"] = [{**SEGMENT, "filters": {**SEGMENT["filters"], "industries": [{"qid": "Q1 }", "label": "x"}]}}]
    with pytest.raises(ValueError, match=message):
        plan.preview(con, inputs)
    assert plan.current(con) is None


async def test_no_plan_input_changes_the_daily_limit(con):
    s = save_settings(con)
    before = settings.daily_cap(s, date(2026, 12, 14))
    sources = await owner_material(con)
    with pytest.raises(ValueError):
        plan.preview(con, plan_inputs(sources, plan_checks(con), daily_limit=50, ramp_start="2026-01-01"))
    run_plan(con, plan_inputs(sources, plan_checks(con), batch_size=50))
    assert settings.daily_cap(settings.current(con), date(2026, 12, 14)) == before


async def test_a_stale_preview_fails_once_another_version_is_approved(con):
    sources, first = await approved_plan(con)
    stale = plan.preview(con, plan_inputs(sources, first["check_set"], batch_size=25))
    run_plan(con, plan_inputs(sources, first["check_set"], batch_size=30))
    with pytest.raises(ValueError, match="The plan changed after this was shown"):
        actions.run(con, stale["preview_id"], "test")
    assert plan.current(con)["batch_size"] == 30


async def test_a_new_offer_needs_a_new_plan(con):
    sources, first = await approved_plan(con)
    with pytest.raises(ValueError, match="A new offer starts a new plan"):
        plan.preview(con, plan_inputs(sources, first["check_set"], offer="Payroll checks, now with a phone line."))


async def test_once_five_won_deals_have_buyer_quotes_a_new_angle_must_cite_them(con, tmp_path):
    sources, first = await approved_plan(con)
    fact = won_deals(con, tmp_path)[0]
    owner_only = plan_inputs(sources, first["check_set"])
    owner_only["angles"][1]["name"] = "Audit: overtime answered before anyone asks"
    owner_only["arms"][1]["angle"] = owner_only["angles"][1]["name"]
    with pytest.raises(ValueError, match="a new angle's pain and proof cite won-deal facts"):
        plan.preview(con, owner_only)
    late = ("Timesheets arrive late", {"kind": "fact", "fact_id": fact, "quote": "timesheets arrive late every single week"})
    cited = plan_inputs(sources, first["check_set"])
    cited["angles"][1] = angle("Late timesheets", late, late)
    cited["arms"][1]["angle"] = "Late timesheets"
    v = run_plan(con, cited)  # the kept angle keeps its owner quotes
    assert v["version"] == 2 and v["basis"]["won_deals_with_quotes"] == 5


async def test_while_a_plan_is_approved_the_target_is_refused_and_retiring_the_plan_brings_it_back(con):
    await approved_plan(con)
    with pytest.raises(ValueError, match="change the plan instead"):
        actions.preview(con, "save_target", 0, TARGET)
    shown = plan.retire_preview(con)
    assert "stops planning" in shown["will_happen"] and "cancelled" in shown["will_happen"]
    actions.run(con, shown["preview_id"], "test")
    assert plan.current(con) is None
    actions.preview(con, "save_target", 0, TARGET)
    with pytest.raises(ValueError, match="no approved plan"):
        plan.retire_preview(con)


async def test_a_plan_must_be_previewed_through_the_plan_preview(con):
    sources = await owner_material(con)
    with pytest.raises(ValueError, match="Preview the plan with outreach_preview save_plan"):
        actions.preview(con, "save_plan", 0, plan_inputs(sources, plan_checks(con)))


async def test_a_paused_arm_whose_counts_no_longer_break_the_rule_may_go_live_and_the_preview_says_the_rule_fired(con):
    from hunter.store import log

    sources, first = await approved_plan(con)
    arm = first["arms"][1]["id"]
    # a pause logged with counts the arm no longer has: nothing was sent on it, so no rule is broken now
    log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=arm, rule="bounces: 1 of 10 first emails, more than 5%",
        sent=10, opted_out=0, bounced=1, cancelled=0)
    con.commit()
    assert [a["status"] for a in plan.arms(con, plan.current(con))] == ["live", "paused"]
    shown = plan.preview(con, plan_inputs(sources, first["check_set"], batch_size=25))
    assert "The guardrail paused" in shown["will_happen"] and "bounces: 1 of 10" in shown["will_happen"]
    assert "no longer break that rule" in shown["will_happen"] and "sets it live again" in shown["will_happen"]
    actions.run(con, shown["preview_id"], "test")
    assert [a["status"] for a in plan.arms(con, plan.current(con))] == ["live", "live"]


async def test_a_paused_arm_whose_counts_still_break_the_rule_cannot_go_live_again(con):
    from conftest import first_sent, reply_event
    from hunter_outreach import allocate

    sources, first = await approved_plan(con)
    arm = first["arms"][1]["id"]
    for n in range(10):
        await first_sent(con, arm, f"b{n}", "2026-11-02T15:00:00")
    reply_event(con, "b0", kind="outreach_bounce")  # 1 of 10 bounced: over 5%
    assert (await plan.guard(con))["paused"][0]["arm"] == arm
    rule = allocate.guardrail(10, 0, 1)
    with pytest.raises(ValueError) as refused:
        plan.preview(con, plan_inputs(sources, first["check_set"], batch_size=25))
    assert (f"UK haulage x {AUDIT} was paused because {rule}. Its counts still break that rule, so it cannot go live "
            "again. To try again, change its segment or angle, which makes a new arm, or start a new plan."
            ) in str(refused.value)
    assert plan.current(con)["version"] == 1


async def test_a_preview_made_with_no_plan_goes_stale_once_a_plan_is_approved_and_retired(con):
    sources = await owner_material(con)
    stale = plan.preview(con, plan_inputs(sources, plan_checks(con)))
    run_plan(con, plan_inputs(sources, plan_checks(con), batch_size=30))
    actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    assert plan.current(con) is None
    with pytest.raises(ValueError, match="The plan changed after this was shown"):
        actions.run(con, stale["preview_id"], "test")
    assert plan.current(con) is None


async def test_a_boolean_is_not_a_spend_cap_or_a_fact_id(con):
    sources = await owner_material(con)
    with pytest.raises(ValueError, match="spend_cap is an amount"):
        plan.preview(con, plan_inputs(sources, plan_checks(con), spend_cap=True))
    inputs = plan_inputs(sources, plan_checks(con))
    inputs["angles"][0]["pain"]["evidence"] = {"kind": "fact", "fact_id": True, "quote": "a quote of some length"}
    with pytest.raises(ValueError, match="fact True is not a buyer quote"):
        plan.preview(con, inputs)
