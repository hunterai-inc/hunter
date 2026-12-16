import importlib.util
from pathlib import Path

import pytest
from conftest import BOOKING, CHECKS, EVENINGS, NEEDS, TEAM, Sleeps, Web, add_company, dental, fit_company

from hunter import checks, needs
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


def save_needs(con):
    needs.save_set(con, NEEDS, "A phone answering service for busy dental practices.", "test")
    con.commit()


async def test_with_need_signals_saved_the_checks_and_the_signals_come_together(con):
    save_checks(con)
    save_needs(con)
    await add_company(con)
    out = await fit.next_company(con, http=Web({"lakeview.example": dental()}).client(), sleep=Sleeps())
    assert [c["slug"] for c in out["checks"]] == [c["slug"] for c in CHECKS]
    assert [n["slug"] for n in out["needs"]] == [s["slug"] for s in NEEDS]
    assert set(out["needs"][0]) == {"slug", "question", "observable", "polarity"}
    assert "answers" in out["next"] and "needs" in out["next"] and "need_hint" not in out


async def test_without_need_signals_the_company_comes_with_a_hint_to_save_them(con):
    save_checks(con)
    await add_company(con)
    out = await fit.next_company(con, http=Web({"lakeview.example": dental()}).client(), sleep=Sleeps())
    assert "needs" not in out and out["need_hint"] == fit.NO_NEEDS and "save_needs" in fit.NO_NEEDS


async def test_a_checked_company_comes_back_once_for_its_need_signals_without_reading_again(con):
    save_checks(con)
    _, account = await add_company(con)
    await fit.next_company(con, http=Web({"lakeview.example": dental()}).client(), sleep=Sleeps())
    checks.record_answers(con, account, [{"slug": c["slug"], "answer": "unclear", "reason": "not on the pages"}
                                         for c in CHECKS], "agent")
    save_needs(con)
    quiet = Web({})
    again = await fit.next_company(con, http=quiet.client(), sleep=Sleeps())
    assert again["account_id"] == account and "checks" not in again
    assert [n["slug"] for n in again["needs"]] == [s["slug"] for s in NEEDS]
    assert "no answers" in again["next"] and quiet.requests == []
    needs.record(con, account, [{"slug": "voicemail_language", "state": "not_found"}], "agent")
    assert (await fit.next_company(con, http=quiet.client(), sleep=Sleeps()))["done"]


async def test_a_company_that_does_not_fit_is_not_asked_for_its_need_signals(con):
    save_checks(con)
    _, account = await add_company(con)
    web = Web({"lakeview.example": dental(phone_only=False)})
    first = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    page = next(p["url"] for p in first["pages"] if "Book online any time" in p["text"])
    checks.record_answers(con, account, [{"slug": "phone_only_booking", "answer": "no",
                                          "quote": "Book online any time with our online booking.", "url": page}], "agent")
    save_needs(con)
    assert (await fit.next_company(con, http=web.client(), sleep=Sleeps()))["done"]


async def test_filling_in_needs_never_overwrites_a_fit_reading_when_the_site_cannot_be_read(con):
    _, account = await add_company(con)
    url = fit_company(con, account)
    checks.save_page(con, account, url, f"{BOOKING} {EVENINGS} {TEAM} at our practice.",
                     fetched_at="2026-01-01T00:00:00Z")  # read long ago, so it is read again
    con.commit()
    save_needs(con)
    current = checks.active_set(con)
    assert checks.fit(current, checks.answers(con, account, current)) == "fits"
    assert (await fit.next_company(con, http=Web({}).client(), sleep=Sleeps()))["done"]
    assert checks.fit(current, checks.answers(con, account, current)) == "fits"
    found = needs.findings(con, account, needs.active_set(con))
    assert {f["state"] for f in found.values()} == {"not_checked"}
    assert all(f["reason"].startswith(("couldn't read the website", fit.NO_TEXT)) for f in found.values())


async def test_a_need_refill_that_reads_the_site_again_is_a_full_recheck_and_email_waits(con):
    company, account = await add_company(con)
    save_checks(con)
    await fit.next_company(con, http=Web({"lakeview.example": dental()}).client(), sleep=Sleeps())
    checks.record_answers(con, account, [
        {"slug": "phone_only_booking", "answer": "yes", "quote": BOOKING, "url": "https://lakeview.example/booking"},
        {"slug": "several_dentists", "answer": "yes", "quote": TEAM, "url": "https://lakeview.example/team"}], "agent")
    assert checks.gate(con, company) == ("send", "")
    con.execute("UPDATE source_record SET source_ts='2026-01-01T00:00:00Z' WHERE kind='web_page'")  # read long ago
    con.commit()
    save_needs(con)
    web = Web({"lakeview.example": dental(phone_only=False)})  # the practice added online booking since
    out = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    assert web.requests and out["account_id"] == account
    assert [c["slug"] for c in out["checks"]] == [c["slug"] for c in CHECKS] and out["next"] == fit.NEXT_BOTH
    assert checks.gate(con, company) == ("hold", "Waiting to be checked")
    needs.record(con, account, [{"slug": s["slug"], "state": "not_found"} for s in NEEDS], "agent")
    assert checks.gate(con, company) == ("hold", "Waiting to be checked")  # needs alone do not release it
    again = await fit.next_company(con, http=web.client(), sleep=Sleeps())
    assert again["account_id"] == account and "checks" in again
    assert len(web.requests) == len(set(web.requests))  # the pages just read are not read a second time
    page = next(p["url"] for p in again["pages"] if "Book online any time" in p["text"])
    checks.record_answers(con, account, [{"slug": "phone_only_booking", "answer": "no",
                                          "quote": "Book online any time with our online booking.", "url": page}],
                          "agent")
    assert checks.gate(con, company)[0] == "hold" and checks.gate(con, company)[1].startswith("Doesn't fit")
