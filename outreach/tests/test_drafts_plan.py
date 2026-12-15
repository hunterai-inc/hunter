import json

import pytest
from conftest import DRAFTED_AT, approved_plan, arm_emails, emails, planned_company

from hunter_outreach import drafts, plan


async def test_under_a_plan_the_context_names_the_company_s_arm_with_its_angle_pain_and_proof(con):
    _, v = await approved_plan(con)
    account, _ = await planned_company(con)
    out = drafts.context(con, account)
    arm = out["arm"]
    assert arm["id"] in {a["id"] for a in v["arms"]} and arm["plan_version"] == "1.1"
    assert arm["angle"] in {a["name"] for a in v["angles"]} and arm["pain"]["evidence"]["quote"]
    assert out["offer"] == v["offer"] and drafts.PLAN_RULE in out["rules"]
    assert drafts.context(con, account)["arm"]["id"] == arm["id"]  # chosen once


async def test_a_draft_citing_its_arm_is_saved_with_the_arm_and_plan_version(con):
    await approved_plan(con)
    account, url = await planned_company(con)
    arm = drafts.context(con, account)["arm"]
    out = await drafts.save(con, account, arm_emails(url, arm), now=DRAFTED_AT)
    assert out["saved"], out
    logged = [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type='outreach_draft'")]
    assert {(e["arm"], e["plan_version"]) for e in logged} == {(arm["id"], "1.1")} and len(logged) == 3


async def test_a_draft_that_does_not_cite_its_arm_or_carry_its_angle_is_refused(con):
    await approved_plan(con)
    account, url = await planned_company(con)
    arm = drafts.context(con, account)["arm"]
    out = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
    assert not out["saved"]
    assert "Cite the arm's pain or proof, with its quote, in at least one email." in out["problems"]
    assert any("must be this company's arm's angle" in p for p in out["problems"])
    wrong = arm_emails(url, arm)
    wrong[0]["sources"][-1]["quote"] = "We cut payroll corrections to zero"
    assert not (await drafts.save(con, account, wrong, now=DRAFTED_AT))["saved"]


async def test_a_draft_under_a_plan_needs_its_context_first(con):
    await approved_plan(con)
    account, url = await planned_company(con)
    with pytest.raises(ValueError, match="draft context first"):
        await drafts.save(con, account, emails(url), now=DRAFTED_AT)
