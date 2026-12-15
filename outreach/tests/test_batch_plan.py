import json

import pytest
from conftest import DRAFTED_AT, approved_plan, arm_emails, batch_approved, plan_inputs, planned_company, run_plan

from hunter import actions
from hunter.store import log
from hunter_outreach import batch, drafts, plan


async def drafted_under_plan(con, n=2):
    ids = []
    for i in range(1, n + 1):
        account, url = await planned_company(con, name=f"Haulier {i} Ltd", domain=f"haulier{i}.example",
                                             email=f"ana@haulier{i}.example")
        arm = drafts.context(con, account)["arm"]
        out = await drafts.save(con, account, arm_emails(url, arm), now=DRAFTED_AT)
        assert out["saved"], out
        ids += [item["id"] for item in out["items"]]
    return ids


async def test_the_batch_preview_groups_emails_by_arm_and_shows_the_split_it_approves(con):
    _, v = await approved_plan(con)
    ids = await drafted_under_plan(con)
    shown = batch.preview(con)
    assert sum(a["first_emails"] for a in shown["split"]) == 2 and [a["slots"] for a in shown["split"]] == [10, 10]
    assert all(e["arm"] for e in shown["emails"]) and sorted(e["id"] for e in shown["emails"]) == sorted(ids)
    assert "It also approves this split" in shown["will_happen"] and "planned" in shown["will_happen"]
    assert {"sent", "counted", "interested"} <= set(shown["split"][0]["counts"])
    allocation = plan.open_allocation(con, create=False)["allocation"]
    actions.run(con, shown["preview_id"], "test")
    assert plan.open_allocation(con)["allocation"] != allocation  # approving the batch closed its allocation


async def test_changing_an_email_s_arm_after_the_preview_makes_approval_fail(con):
    _, v = await approved_plan(con)
    ids = await drafted_under_plan(con, n=1)
    shown = batch.preview(con)
    other = next(a["id"] for a in v["arms"] if a["id"] != shown["emails"][0]["arm"])
    log(con, "outreach_draft", "agent", target=f"outbox:{ids[0]}", account=0, prospect="x", step=1, arm=other,
        plan_version="1.1", angle="", sources=[])
    con.commit()
    with pytest.raises(ValueError, match="arm changed after it was shown"):
        actions.run(con, shown["preview_id"], "test")


async def test_changing_the_allocation_after_the_preview_makes_approval_fail(con):
    await approved_plan(con)
    await drafted_under_plan(con, n=1)
    shown = batch.preview(con)
    batch_approved(con, plan.open_allocation(con, create=False)["allocation"])
    plan.open_allocation(con)
    with pytest.raises(ValueError, match="split changed after it was shown"):
        actions.run(con, shown["preview_id"], "test")


async def test_drafts_on_an_arm_no_longer_live_are_refused_in_the_preview(con):
    sources, v = await approved_plan(con)
    await drafted_under_plan(con)
    inputs = plan_inputs(sources, v["check_set"])
    inputs["angles"], inputs["arms"] = inputs["angles"][:1], inputs["arms"][:1]
    run_plan(con, inputs)
    plan.open_allocation(con)
    with pytest.raises(ValueError, match="no longer live"):
        batch.preview(con)


async def test_a_plan_approved_after_a_batch_was_shown_stops_its_approval(con):
    from conftest import drafted

    await drafted(con)
    shown = batch.preview(con)
    await approved_plan(con)
    with pytest.raises(ValueError, match="The plan changed after this batch was shown"):
        actions.run(con, shown["preview_id"], "test")


async def test_the_arm_shown_for_each_email_is_the_arm_bound_into_the_preview(con):
    await approved_plan(con)
    ids = await drafted_under_plan(con)
    log(con, "outreach_draft", "agent", target=f"outbox:{ids[0]}", account=0, prospect="x", step=1, angle="later",
        sources=[])  # a later draft event without an arm: the bound arm stays the one drafted_arms gives
    con.commit()
    shown = batch.preview(con)
    import json
    bound = json.loads(con.execute("SELECT payload FROM proposal WHERE id=?", (shown["preview_id"].split("-")[0],)).fetchone()["payload"])
    assert {i["id"]: i["arm"] for i in bound["inputs"]["items"]} == {e["id"]: e["arm"] for e in shown["emails"]}


async def test_an_arm_paused_after_the_allocation_opened_is_shown_paused_with_no_slots_and_no_share(con):
    _, v = await approved_plan(con)
    await drafted_under_plan(con, n=1)
    paused = v["arms"][0]["id"]
    log(con, "gtm_arm_paused", "hunter", plan=v["plan"], version=v["version"], arm=paused, rule="bounces: 1 of 10",
        sent=10, opted_out=0, bounced=1, cancelled=0)
    con.commit()
    shown = plan.split_view(con, plan.current(con), plan.open_allocation(con, create=False))
    row = next(r for r in shown if r["arm"] == paused)
    assert row["status"] == "paused" and row["slots"] == 0 and row["share"] == 0.0


async def test_with_no_plan_approved_drafts_made_under_a_retired_plan_are_refused_in_the_preview(con):
    await approved_plan(con)
    ids = await drafted_under_plan(con, n=1)
    actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    assert plan.current(con) is None
    with pytest.raises(ValueError, match="it was drafted under a plan that is no longer approved; draft it again") as no:
        batch.preview(con)
    assert f"{ids[0]}" in str(no.value)
    with pytest.raises(ValueError, match="no longer approved"):
        batch.preview(con, ids[1:])  # a follow-up alone is refused too


async def test_a_company_drafted_but_left_out_of_an_approved_batch_goes_in_the_next_one(con):
    await approved_plan(con)
    ids = await drafted_under_plan(con, n=1)
    batch_approved(con, plan.open_allocation(con, create=False)["allocation"])  # approved without it
    with pytest.raises(ValueError, match="No batch is open"):
        batch.preview(con)
    account = json.loads(con.execute("SELECT payload FROM event WHERE type='gtm_assigned'").fetchone()[0])["account"]
    arm = drafts.context(con, account)["arm"]  # asking again opens the next batch
    shown = batch.preview(con)
    assert sorted(e["id"] for e in shown["emails"]) == sorted(ids) and {e["arm"] for e in shown["emails"]} == {arm["id"]}


async def test_a_batch_preview_that_shows_per_arm_counts_carries_the_caveat(con):
    await approved_plan(con)
    await drafted_under_plan(con, n=1)
    shown = batch.preview(con)
    assert shown["split"][0]["counts"] and shown["caveat"] == plan.CAVEAT


async def test_a_batch_preview_with_no_plan_has_no_split_and_no_caveat(con):
    from conftest import drafted

    await drafted(con)
    shown = batch.preview(con)
    assert "split" not in shown and "caveat" not in shown
