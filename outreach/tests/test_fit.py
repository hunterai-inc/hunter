import importlib.util
from pathlib import Path

import pytest
from conftest import CHECKS, Sleeps, Web, add_company, dental

from hunter import checks
from hunter_outreach import fit


def save_checks(con):
    checks.save_set(con, CHECKS, "A phone answering service for busy dental practices.", "test")
    con.commit()


async def test_fit_checking_needs_checks_first(con):
    with pytest.raises(ValueError, match="no fit checks"):
        await fit.next_company(con)


async def test_the_next_company_comes_with_its_own_pages_for_claude_to_answer(con):
    save_checks(con)
    await add_company(con)
    web = Web({"lakeview.example": dental()})
    out = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    assert out["name"] == "Lakeview Dental" and [c["slug"] for c in out["checks"]] == [c["slug"] for c in CHECKS]
    assert any("We take appointments by phone only." in p["text"] for p in out["pages"])
    assert "hunter_record_checks" in out["next"]
    assert all(agent.startswith("HunterBot/") for agent in web.agents)


async def test_companies_are_handed_over_one_at_a_time_and_a_checked_one_is_not_read_again(con):
    save_checks(con)
    _, first = await add_company(con)
    _, second = await add_company(con, name="Harbor Dental", domain="harbor.example")
    web = Web({"lakeview.example": dental(), "harbor.example": dental()})
    one = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    answers = [{"slug": c["slug"], "answer": "unclear", "reason": "not on the pages"} for c in CHECKS]
    checks.record_answers(con, one["account_id"], answers, "agent")
    two = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    assert {one["account_id"], two["account_id"]} == {first, second}
    checks.record_answers(con, two["account_id"], answers, "agent")
    assert (await fit.next_company(con, http=web.client(), sleep=Sleeps()))["done"]


async def test_a_company_without_a_site_of_its_own_or_with_an_unreadable_one_is_recorded_unclear(con):
    save_checks(con)
    _, page_only = await add_company(con, name="Page Only", domain="facebook.com")
    _, gone = await add_company(con, name="Gone Dental", domain="gone.example")
    out = await fit.next_company(con, http=Web({}).client(), sleep=Sleeps())
    assert out["done"]
    current = checks.active_set(con)
    for account in (page_only, gone):
        assert checks.fit(current, checks.answers(con, account, current)) == "unclear"
    reasons = {c.get("reason") for c in checks.lead_detail(con, page_only)["checks"]}
    assert reasons == {checks.NO_SITE}


def test_the_trial_script_copies_fit_s_reason_string():
    path = Path(__file__).resolve().parents[2] / "scripts" / "trial.py"
    spec = importlib.util.spec_from_file_location("trial", path)
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    assert trial.NO_TEXT == fit.NO_TEXT
