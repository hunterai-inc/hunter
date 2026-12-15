import json

import pytest
from conftest import DESCRIPTION, OWNER_SITE, Web, no_sleep, owner_material

from hunter import facts
from hunter_outreach import owner, pages


async def test_the_owner_s_site_and_description_are_saved_as_owner_records_to_quote(con):
    web = Web({"fernhill.example": OWNER_SITE})
    out = await owner.read_own_site(con, "https://www.fernhill.example/", DESCRIPTION, http=web.client(), sleep=no_sleep)
    kinds = sorted(s["kind"] for s in out["sources"])
    assert kinds == ["owner_description", "owner_page", "owner_page"] and out["unreadable"] is None
    page = next(s for s in out["sources"] if s["url"] == "https://fernhill.example/")
    assert facts.quote_problem("We cut payroll corrections by half", owner.text(con, page["source_id"], "owner_page")) is None
    described = next(s for s in out["sources"] if s["kind"] == "owner_description")
    assert owner.text(con, described["source_id"], "owner_description") == DESCRIPTION
    assert owner.text(con, described["source_id"], "owner_page") is None  # the kind must match
    assert web.agents == {pages.USER_AGENT}
    event = json.loads(con.execute("SELECT payload FROM event WHERE type='owner_sources_saved'").fetchone()[0])
    assert event["domain"] == "fernhill.example" and event["pages"] == 2 and len(event["sources"]) == 3


async def test_a_site_that_cannot_be_read_says_why_and_the_description_alone_is_saved(con):
    closed = {**OWNER_SITE, "robots": "User-agent: *\nDisallow: /"}
    out = await owner.read_own_site(con, "fernhill.example", DESCRIPTION,
                                    http=Web({"fernhill.example": closed}).client(), sleep=no_sleep)
    assert [s["kind"] for s in out["sources"]] == ["owner_description"]
    assert "robots.txt" in out["unreadable"]


@pytest.mark.parametrize("domain, description, message", [
    ("", "", "website, their description"),
    ("", "We sell.", "too short to quote"),
    ("facebook.com", "", "not a website of the owner's own"),
])
async def test_the_owner_s_material_needs_a_site_of_their_own_or_a_quotable_description(con, domain, description, message):
    with pytest.raises(ValueError, match=message):
        await owner.read_own_site(con, domain, description, http=Web({}).client(), sleep=no_sleep)


async def test_saved_owner_records_are_listed_newest_first(con):
    ids = await owner_material(con)
    listed = owner.sources(con)
    assert listed[0]["source_id"] == ids["description"] and {s["kind"] for s in listed} == {"owner_page", "owner_description"}


@pytest.mark.parametrize("domain", ["facebook.com/fernhill", "https://www.linkedin.com/company/fernhill",
                                    "sites.google.com", "linktr.ee/fernhill", "gmail.com"])
async def test_a_social_or_shared_host_with_a_description_reads_nothing_says_why_and_saves_the_description(con, domain):
    web = Web({})
    out = await owner.read_own_site(con, domain, DESCRIPTION, http=web.client(), sleep=no_sleep)
    assert [s["kind"] for s in out["sources"]] == ["owner_description"] and web.requests == []
    assert "is not a website of the owner's own" in out["unreadable"] and "was not read" in out["unreadable"]
    event = json.loads(con.execute("SELECT payload FROM event WHERE type='owner_sources_saved'").fetchone()[0])
    assert event["pages"] == 0 and event["unreadable"] == out["unreadable"] and len(event["sources"]) == 1
