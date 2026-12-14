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
