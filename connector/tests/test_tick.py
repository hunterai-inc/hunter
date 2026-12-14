import asyncio
import json

from types import SimpleNamespace

import pytest
from conftest import CHECKS, Sleeps, Web, dental, make_sellbird, think

from hunter import actions, checks, ingest
from hunter_sellbird import tick

CTX = SimpleNamespace(config=None, state=None)


@pytest.fixture
async def world(con, tmp_path):
    home = await make_sellbird(tmp_path / "sellbird", [(f"c{i}", f"Practice {i}", f"p{i}.example") for i in range(7)])
    checks.save_set(con, CHECKS, "AI receptionists for dental practices", "test")
    con.commit()
    web = Web({f"p{i}.example": dental(two=i % 2 == 0) for i in range(7)})
    return SimpleNamespace(home=home, web=web)


async def beat(world, answer=think):
    async with world.web.client() as client:
        await tick.step(CTX, think=answer, client=client, sleep=Sleeps(), sellbird_home=world.home)


async def test_a_heartbeat_brings_companies_in_and_checks_up_to_five(con, world):
    await beat(world)
    ranked = checks.rank(con)
    assert ranked["counts"]["not checked"] == 2 and sum(ranked["counts"].values()) == 7
    await beat(world)
    ranked = checks.rank(con)
    assert ranked["counts"] == {"fits": 4, "unclear": 0, "does not fit": 3, "not checked": 0}


async def test_no_reply_from_claude_pauses_checking(con, world):
    async def silent(prompt):
        return None
    await beat(world, silent)
    assert checks.checking_status(con)["state"] == "paused"
    assert checks.rank(con)["counts"]["not checked"] == 7


async def test_a_reply_that_is_not_json_leaves_every_check_unclear(con, world):
    async def garbled(prompt):
        return "not json"
    await beat(world, garbled)
    lead = checks.leads(con)[0]
    got = checks.answers(con, lead["account_id"], checks.active_set(con))
    assert {a["reason"] for a in got.values()} == {"no usable answer"}


async def test_a_site_that_cannot_be_read_is_unclear_with_the_reason(con, world):
    world.web.sites["p6.example"] = dental(robots="User-agent: *\nDisallow: /")
    await beat(world)
    await beat(world)  # two heartbeats check all seven, whatever order they come in
    account = checks.account_for_company(con, "c6")
    got = checks.answers(con, account, checks.active_set(con))
    assert got["phone_only_booking"]["reason"] == "couldn't read the website: its robots.txt asks robots not to read it"


async def test_saved_pages_are_reused_and_a_recheck_reads_them_again(con, world):
    await beat(world)
    await beat(world)
    asked = len(world.web.requests)
    checks.save_set(con, CHECKS, "a new offer", "test")
    con.commit()
    await beat(world)
    assert len(world.web.requests) == asked  # pages under 30 days old are reused
    account = checks.account_for_company(con, "c0")
    actions.run(con, actions.preview(con, "recheck_lead", account)["preview_id"], "chat")
    await beat(world)
    assert any(url.startswith("https://p0.example/") for url in world.web.requests[asked:])


async def test_nothing_is_checked_without_checks_or_with_the_demo_loaded(con, world):
    con.execute("DELETE FROM proposal")
    con.commit()
    await beat(world)
    assert world.web.requests == []
    checks.save_set(con, CHECKS, "x", "test")
    ingest.put_source(con, "sample", "deal", "x", {})
    con.commit()
    await beat(world)
    assert world.web.requests == []


async def test_one_company_failing_does_not_stop_the_others(con, world):
    failed = []

    async def flaky(prompt):
        domain = next(f"p{i}.example" for i in range(7) if f"p{i}.example" in prompt)
        if not failed:
            failed.append(domain)
        if domain == failed[0]:
            raise RuntimeError("boom")
        return await think(prompt)
    await beat(world, flaky)
    account = checks.account_for_company(con, f"c{failed[0][1]}")
    got = checks.answers(con, account, checks.active_set(con))
    assert {a["reason"] for a in got.values()} == {"Hunter could not check this company (RuntimeError)"}
    assert checks.rank(con)["counts"]["not checked"] == 2  # five were attempted, the failing one included


async def test_a_slow_company_is_held_as_unclear_when_the_step_limit_passes(con, world, monkeypatch):
    import asyncio
    import time

    monkeypatch.setattr(tick, "STEP_SECONDS", 0.3)

    async def slow(prompt):
        await asyncio.sleep(5)
        return await think(prompt)
    began = time.monotonic()
    await beat(world, slow)
    assert time.monotonic() - began < 2
    counts = checks.rank(con)["counts"]
    assert counts["unclear"] == 1 and counts["not checked"] == 6


async def test_a_failing_sync_still_lets_known_companies_be_checked(con, world, monkeypatch):
    import sqlite3

    async def silent(prompt):
        return None
    await beat(world, silent)  # brings the companies in, checks none
    def broken(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(tick.hunter_sellbird, "sync", broken)
    await beat(world)
    assert checks.rank(con)["counts"]["not checked"] == 2


async def test_the_sellbird_brain_is_wrapped_as_a_think_function(monkeypatch):
    import sellbird.brain

    calls, replies = [], iter(["", "no json here", '{"answers": []}'])

    class FakeBrain:
        paused_reason = "usage limit"

        def __init__(self, state, config=None):
            pass

        async def think(self, prompt, **kwargs):
            calls.append(kwargs)
            return next(replies)

        @staticmethod
        def _extract_json(text):
            return {"answers": []} if text.startswith("{") else None

    monkeypatch.setattr(sellbird.brain, "Brain", FakeBrain)
    think_fn = tick._brain_think(CTX)
    assert await think_fn("p") is None
    assert await think_fn("p") == "not json"
    assert await think_fn("p") == {"answers": []}
    assert think_fn.paused_reason() == "usage limit"
    assert all(c["timeout"] == tick.THINK_SECONDS and c["max_retries"] == 0 for c in calls)


async def test_pages_read_long_ago_and_unchanged_still_count_after_a_new_check_set(con, world):
    await beat(world)
    await beat(world)
    con.execute("UPDATE source_record SET source_ts='2026-11-04T00:00:00Z' WHERE source='web'")  # read 40 days ago
    checks.save_set(con, CHECKS, "the same checks again", "test")
    con.commit()
    await beat(world)
    await beat(world)
    assert checks.rank(con)["counts"] == {"fits": 4, "unclear": 0, "does not fit": 3, "not checked": 0}


async def test_a_recheck_of_pages_read_long_ago_and_unchanged_still_fits(con, world):
    await beat(world)
    await beat(world)
    con.execute("UPDATE source_record SET source_ts='2026-11-04T00:00:00Z' WHERE source='web'")
    con.commit()
    account = checks.account_for_company(con, "c0")
    actions.run(con, actions.preview(con, "recheck_lead", account)["preview_id"], "chat")
    await beat(world)
    assert checks.gate(con, "c0") == ("send", "")


async def test_claude_is_never_asked_about_a_site_with_no_text(con, world, monkeypatch):
    asked = []

    async def counting(prompt):
        asked.append(prompt)
        return await think(prompt)

    async def blank(domain, client, sleep=None):
        return [{"url": f"https://{domain}/", "text": ""}]
    monkeypatch.setattr(tick.pages, "read_site", blank)
    await beat(world, counting)
    assert asked == []
    current = checks.active_set(con)
    read = [checks.answers(con, l["account_id"], current) for l in checks.leads(con)]
    read = [got for got in read if got is not None]
    assert len(read) == 5
    assert {a["reason"] for got in read for a in got.values()} == {"There was no readable text on the website"}


async def test_a_company_on_a_shared_host_is_not_read(con, tmp_path):
    home = await make_sellbird(tmp_path / "sellbird", [("c0", "Practice 0", "p0.example"),
                                                       ("c9", "Pine Bakery", "sites.google.com/view/pine-bakery")])
    checks.save_set(con, CHECKS, "x", "test")
    con.commit()
    world = SimpleNamespace(home=home, web=Web({"p0.example": dental(), "sites.google.com": dental()}))
    await beat(world)
    assert not any("sites.google.com" in url for url in world.web.requests)
    got = checks.answers(con, checks.account_for_company(con, "c9"), checks.active_set(con))
    assert {a["reason"] for a in got.values()} == {"there is no website of its own to check"}
    assert checks.gate(con, "c0") == ("send", "")


async def test_two_sellbird_companies_in_one_account_are_checked_once(con, tmp_path):
    home = await make_sellbird(tmp_path / "sellbird", [("c1", "Smile Dental", "smile.example"),
                                                       ("c2", "Smile Dental LLC", "")])
    checks.save_set(con, CHECKS, "x", "test")
    con.commit()
    world = SimpleNamespace(home=home, web=Web({"smile.example": dental()}))
    asked = []

    async def counting(prompt):
        asked.append(prompt)
        return await think(prompt)
    await beat(world, counting)
    assert len(asked) == 1
    assert checks.gate(con, "c1") == ("send", "") and checks.gate(con, "c2")[0] == "hold"


async def test_a_company_whose_website_changes_is_read_at_its_new_address(con, world):
    import sqlite3

    await beat(world)
    await beat(world)
    assert checks.gate(con, "c0") == ("send", "")
    world.web.sites["p0-new.example"] = dental(two=False)
    with sqlite3.connect(world.home / "data" / "sellbird.db") as raw:
        raw.execute("UPDATE companies SET domain='p0-new.example' WHERE id='c0'")
    await beat(world)
    assert any(url.startswith("https://p0-new.example/") for url in world.web.requests)
    assert checks.gate(con, "c0")[1].startswith("Doesn't fit:")


@pytest.mark.parametrize("domain", ["facebook.com/pinebakery", "gmail.com", "m.facebook.com/pine"])
async def test_a_company_listed_only_by_a_social_or_free_mail_address_is_not_read(con, tmp_path, domain):
    home = await make_sellbird(tmp_path / "sellbird", [("c9", "Pine Bakery", domain)])
    checks.save_set(con, CHECKS, "x", "test")
    con.commit()
    world = SimpleNamespace(home=home, web=Web({"facebook.com": dental(), "gmail.com": dental(), "m.facebook.com": dental()}))
    asked = []

    async def counting(prompt):
        asked.append(prompt)
        return await think(prompt)

    await beat(world, counting)
    assert world.web.requests == [] and asked == []
    got = checks.answers(con, checks.account_for_company(con, "c9"), checks.active_set(con))
    assert {a["answer"] for a in got.values()} == {"unclear"}
    assert {a["reason"] for a in got.values()} == {checks.NO_SITE}


async def test_a_timeout_inside_one_company_is_that_company_s_failure_only(con, world):
    seen = []

    async def times_out_once(prompt):
        seen.append(prompt)
        if len(seen) == 1:
            raise TimeoutError("Claude took too long")
        return await think(prompt)

    await beat(world, times_out_once)
    counts = checks.rank(con)["counts"]
    assert counts["not checked"] == 2  # five handled this beat, not one
    assert counts["unclear"] == 1


async def test_a_company_that_never_finishes_is_held_and_the_next_beat_moves_on(con, world, monkeypatch):
    monkeypatch.setattr(tick, "STEP_SECONDS", 1.0)
    stuck = {}

    async def stuck_once(prompt):
        if not stuck:
            stuck["prompt"] = prompt
            await asyncio.sleep(60)
        return await think(prompt)

    await beat(world, stuck_once)
    ranked = checks.rank(con)
    assert ranked["counts"]["unclear"] == 1
    held = next(l for l in ranked["leads"] if l["fit"] == "unclear")
    assert {c["reason"] for c in checks.lead_detail(con, held["account_id"])["checks"]} == {tick.TOO_LONG}
    monkeypatch.setattr(tick, "STEP_SECONDS", 100.0)
    await beat(world, stuck_once)
    assert checks.rank(con)["counts"]["not checked"] == 1


async def test_a_second_company_past_the_deadline_gets_no_reading_and_is_first_next_beat(con, world, monkeypatch):
    monkeypatch.setattr(tick, "STEP_SECONDS", 1.0)
    prompts = []

    async def second_hangs(prompt):
        prompts.append(prompt)
        if len(prompts) == 2:
            await asyncio.sleep(60)
        return await think(prompt)

    await beat(world, second_hangs)
    counts = checks.rank(con)["counts"]
    assert counts["unclear"] == 0 and counts["not checked"] == 6  # only the first was read
    assert not [e for e in con.execute("SELECT payload FROM event WHERE type='lead_checked'") if tick.TOO_LONG in e["payload"]]
    monkeypatch.setattr(tick, "STEP_SECONDS", 100.0)
    asked = []

    async def counting(prompt):
        asked.append(prompt)
        return await think(prompt)

    await beat(world, counting)
    assert asked[0] == prompts[1]  # the company that ran out of time is first in line, with the full budget
    assert checks.rank(con)["counts"]["not checked"] == 1


def test_saved_pages_from_a_subdomain_of_the_company_are_reused():
    from datetime import datetime, timezone

    domain = "smile.example"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    saved = [{"url": f"https://book.{domain}/", "text": "x", "fetched_at": now},
             {"url": f"https://www.{domain}/", "text": "x", "fetched_at": now},
             {"url": "https://other.example/", "text": "x", "fetched_at": now}]
    assert [p["url"] for p in tick._fresh(saved, domain)] == [saved[0]["url"], saved[1]["url"]]
    assert tick._fresh([{"url": f"https://{domain}/", "text": "x", "fetched_at": now}], "shop." + domain) == []


async def test_paused_does_not_stay_shown_once_there_is_nothing_to_wait_for(con, world):
    await beat(world)
    await beat(world)
    assert checks.rank(con)["counts"]["not checked"] == 0
    checks.set_checking_status(con, "paused", "Claude did not answer. Hunter will try again next cycle.")
    await beat(world)
    assert checks.checking_status(con)["state"] == "running"


async def test_a_heartbeat_that_checked_companies_records_its_time(con, world):
    await beat(world)
    rows = con.execute("SELECT payload FROM event WHERE type='heartbeat'").fetchall()
    assert len(rows) == 1 and json.loads(rows[0]["payload"])["checked"] == 5
    assert json.loads(rows[0]["payload"])["claude_calls"] == 5
    await beat(world)
    await beat(world)  # nothing left to check: no event
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='heartbeat'").fetchone()[0] == 2


def test_the_trial_script_copies_tick_s_reason_strings():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "scripts" / "trial.py"
    spec = importlib.util.spec_from_file_location("trial", path)
    trial = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trial)
    assert trial.NO_TEXT == tick.NO_TEXT and trial.TOO_LONG == tick.TOO_LONG
