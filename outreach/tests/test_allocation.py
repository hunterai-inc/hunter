import json

import pytest
from conftest import add_company, approved_plan, batch_approved, found_under, plan_inputs, run_plan

from hunter import checks
from hunter.store import log
from hunter_outreach import allocate, plan


def logged(con, type_):
    return [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type=? ORDER BY id", (type_,))]


async def test_a_batch_opens_one_allocation_with_its_seed_and_counts_and_reuses_it_until_approved(con):
    _, v = await approved_plan(con)
    first = plan.open_allocation(con)
    assert first["allocation"] == "1.1.1" and first["seed"] == v["seed"]
    assert first["slots"] == {a["id"]: 10 for a in v["arms"]}  # no counts yet: an even split
    assert {a["alpha"] for a in first["arms"]} == {1} and {a["beta"] for a in first["arms"]} == {1}
    assert plan.open_allocation(con) == first and len(logged(con, "gtm_allocation")) == 1
    batch_approved(con, first["allocation"])
    second = plan.open_allocation(con)
    assert second["allocation"] == "1.1.2" and second["seed"] == v["seed"] + 1


async def test_a_logged_allocation_runs_again_to_the_same_result(con):
    await approved_plan(con)
    got = plan.open_allocation(con)
    again = allocate.allocate([(a["arm"], a["alpha"], a["beta"]) for a in got["arms"]], got["seed"], got["batch_size"])
    assert {k: got[k] for k in ("chance", "shares", "slots")} == again


async def test_a_new_plan_version_voids_the_open_allocation(con):
    sources, v = await approved_plan(con)
    plan.open_allocation(con)
    run_plan(con, plan_inputs(sources, v["check_set"], batch_size=30))
    fresh = plan.open_allocation(con)
    assert fresh["allocation"] == "1.2.1" and sum(fresh["slots"].values()) == 30


async def test_a_paused_arm_gets_no_slots_and_with_every_arm_paused_no_batch_opens(con):
    _, v = await approved_plan(con)
    a, b = (arm["id"] for arm in v["arms"])
    log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=a, rule="bounces", sent=10, opted_out=0, bounced=1,
        cancelled=0)
    con.commit()
    assert plan.open_allocation(con)["slots"] == {b: 20}
    batch_approved(con, "1.1.1")
    log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=b, rule="bounces", sent=10, opted_out=0, bounced=1,
        cancelled=0)
    con.commit()
    with pytest.raises(ValueError, match="Every arm of the plan is paused"):
        plan.open_allocation(con)


async def test_changed_fit_checks_stop_batch_steps_until_a_version_names_them(con):
    await approved_plan(con)
    checks.save_set(con, [{**c, "role": "must"} for c in checks.active_set(con)["checks"]], "x", "test")
    con.commit()
    with pytest.raises(ValueError, match="The fit checks changed after the plan was approved"):
        plan.open_allocation(con)


async def test_a_counting_error_opens_no_batch(con, monkeypatch):
    await approved_plan(con)

    def broken(*args, **kwargs):
        raise KeyError("arm")

    monkeypatch.setattr(plan, "counts", broken)
    with pytest.raises(ValueError, match="could not count the arms"):
        plan.open_allocation(con)
    assert logged(con, "gtm_allocation") == []


async def test_a_company_goes_to_the_arm_of_its_segment_with_the_most_slots_left_once_and_for_good(con):
    _, v = await approved_plan(con, batch_size=5)
    segment = v["segments"][0]["id"]
    accounts = []
    for n in range(6):
        company, account = await add_company(con, name=f"Haulier {n}", domain=f"haulier{n}.example")
        found_under(con, segment, company)
        accounts.append(account)
    picks = [plan.assign(con, account)["arm"] for account in accounts[:5]]
    slots = plan.open_allocation(con)["slots"]
    assert {arm: picks.count(arm) for arm in slots} == slots  # 3 and 2: each arm filled to its slots
    assert plan.assign(con, accounts[0])["arm"] == picks[0] and len(logged(con, "gtm_assigned")) == 5
    with pytest.raises(ValueError, match="waits for the next batch"):
        plan.assign(con, accounts[5])


async def test_a_tie_is_drawn_from_the_allocation_seed_and_the_company(con):
    _, v = await approved_plan(con)
    company, account = await add_company(con)
    found_under(con, v["segments"][0]["id"], company)
    first = plan.assign(con, account)
    assert first["arm"] in {a["id"] for a in v["arms"]} and first["angle"]["name"] and first["plan_version"] == "1.1"


async def test_a_company_found_before_the_plan_gets_no_arm(con):
    await approved_plan(con)
    _, account = await add_company(con)
    with pytest.raises(ValueError, match="found before this plan"):
        plan.assign(con, account)


async def test_without_a_plan_nothing_is_allocated_or_assigned(con):
    _, account = await add_company(con)
    assert plan.open_allocation(con) is None and plan.assign(con, account) is None


async def test_an_assigned_company_keeps_its_arm_and_opens_the_next_batch_only_once_its_own_has_closed(con):
    _, v = await approved_plan(con)
    company, account = await add_company(con)
    found_under(con, v["segments"][0]["id"], company)
    first = plan.assign(con, account)
    assert plan.assign(con, account)["arm"] == first["arm"] and len(logged(con, "gtm_allocation")) == 1  # still open
    batch_approved(con, first["allocation"])  # its batch closed without it
    again = plan.assign(con, account)
    assert again["arm"] == first["arm"] and len(logged(con, "gtm_assigned")) == 1  # the choice does not change
    assert len(logged(con, "gtm_allocation")) == 2 and plan.open_allocation(con, create=False)["number"] == 2


async def test_a_company_with_no_arm_is_told_so_even_when_every_arm_is_paused(con):
    _, v = await approved_plan(con)
    for arm in v["arms"]:
        log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=arm["id"], rule="bounces", sent=10, opted_out=0,
            bounced=1, cancelled=0)
    con.commit()
    _, account = await add_company(con)
    with pytest.raises(ValueError, match="found before this plan"):
        plan.assign(con, account)
    assert logged(con, "gtm_allocation") == []


async def test_a_company_keeps_a_live_arm_and_moves_only_when_its_arm_is_no_longer_live(con):
    _, v = await approved_plan(con)
    company, account = await add_company(con)
    found_under(con, v["segments"][0]["id"], company)
    first = plan.assign(con, account)
    assert "replaces" not in logged(con, "gtm_assigned")[0]
    other = next(a["id"] for a in v["arms"] if a["id"] != first["arm"])
    log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=other, rule="bounces", sent=10, opted_out=0,
        bounced=1, cancelled=0)
    con.commit()
    assert plan.assign(con, account)["arm"] == first["arm"] and len(logged(con, "gtm_assigned")) == 1


async def test_a_company_whose_arm_was_paused_gets_a_live_arm_and_the_old_one_is_recorded(con):
    _, v = await approved_plan(con)
    company, account = await add_company(con)
    found_under(con, v["segments"][0]["id"], company)
    first = plan.assign(con, account)
    other = next(a["id"] for a in v["arms"] if a["id"] != first["arm"])
    log(con, "gtm_arm_paused", "hunter", plan=1, version=1, arm=first["arm"], rule="bounces", sent=10, opted_out=0,
        bounced=1, cancelled=0)
    con.commit()
    moved = plan.assign(con, account)
    assert moved["arm"] == other
    assert logged(con, "gtm_assigned")[-1]["replaces"] == first["arm"]
