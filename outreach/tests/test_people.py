from types import SimpleNamespace

import pytest
from conftest import Sleeps, Web, add_company, fit_company

from hunter_outreach import people, sb

HOME = ("<html><body><h1>Lakeview Dental</h1><p>Family dentistry in Denver since 1998. We care for every smile, "
        "from first teeth to dentures, in a calm and friendly practice by the lake, with parking at the door and "
        "a team that knows every patient by name.</p><a href=\"/team\">Our team</a> <a href=\"/contact\">Contact</a>"
        "</body></html>")
TEAM_PAGE = ('<html><body><script type="application/ld+json">{"@context": "https://schema.org", "@type": "Person", '
             '"name": "Ana Avery", "jobTitle": "Owner"}</script><p>Dr. Ana Avery, Owner, leads our team.</p></body></html>')
CONTACT = '<html><body><p>Write to <a href="mailto:hello@lakeview.example">hello@lakeview.example</a>.</p></body></html>'


def site(team=True):
    found = {"/": HOME, "/contact": CONTACT}
    if team:
        found["/team"] = TEAM_PAGE
    return {"lakeview.example": {"robots": "", "pages": found}}


def finder(email, status, calls):
    async def find(first, last, domain, **kwargs):
        calls.append({"name": (first, last), "domain": domain, **kwargs})
        return SimpleNamespace(email=email, status=status)

    return find


async def ready(con):
    company, account = await add_company(con)
    fit_company(con, account)
    return company, account


@pytest.mark.parametrize("address, status, sendable", [
    ("", "", False), ("a@x.example", "verified", True), ("a@x.example", "risky", False), ("a@x.example", "guess", False),
])
def test_only_a_verified_address_is_sendable_unless_the_company_publishes_it(address, status, sendable):
    assert people.address_ok(address, status, "finder")[0] is sendable


@pytest.mark.parametrize("status, sendable", [("verified", True), ("risky", True), ("guess", True), ("invalid", False)])
def test_an_address_the_company_publishes_is_sendable_unless_graded_invalid(status, sendable):
    assert people.address_ok("hello@x.example", status, "published")[0] is sendable


async def test_the_best_person_on_the_site_is_found_and_their_verified_address_is_sendable(con):
    _, account = await ready(con)
    calls = []
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(),
                                   finder=finder("ana.avery@lakeview.example", "verified", calls))
    assert out["person"] == "Ana Avery" and out["sendable"] and out["graded"] == "verified"
    assert calls[0]["name"] == ("Ana", "Avery") and calls[0]["domain"] == "lakeview.example"
    st = await sb.state()
    assert (await st.get_prospect_by_email("ana.avery@lakeview.example")).email_status == "verified"
    event = con.execute("SELECT payload FROM event WHERE type='person_found'").fetchone()
    assert '"sendable": true' in event["payload"]


async def test_an_address_that_cannot_be_confirmed_is_kept_but_held_with_its_reason(con):
    _, account = await ready(con)
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(),
                                   finder=finder("ana.avery@lakeview.example", "guess", []))
    assert not out["sendable"] and "could not be confirmed" in out["reason"] and "waits" in out["next"]


async def test_with_no_named_person_the_published_inbox_is_graded_and_used(con):
    _, account = await ready(con)

    async def grade(email, env):
        return "risky"

    out = await people.find_person(con, account, http=Web(site(team=False)).client(), sleep=Sleeps(),
                                   finder=finder("", "invalid", []), grade=grade)
    assert out["email"] == "hello@lakeview.example" and out["title"] == "General inbox" and out["sendable"]


async def test_a_company_that_does_not_fit_gets_no_person_search(con):
    company, account = await add_company(con)
    with pytest.raises(ValueError, match="not ready for email"):
        await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(), finder=finder("", "", []))


async def test_finding_the_same_address_again_replaces_its_stored_grade(con):
    _, account = await ready(con)
    web = lambda: Web(site()).client()
    first = await people.find_person(con, account, http=web(), sleep=Sleeps(),
                                     finder=finder("ana.avery@lakeview.example", "verified", []))
    assert first["sendable"]
    second = await people.find_person(con, account, http=web(), sleep=Sleeps(),
                                      finder=finder("ana.avery@lakeview.example", "guess", []))
    assert not second["sendable"]
    st = await sb.state()
    row = await st.get_prospect_by_email("ana.avery@lakeview.example")
    assert row.email_status == "guess" and not row.email_verified
    last = con.execute("SELECT payload FROM event WHERE type='person_found' ORDER BY rowid DESC").fetchone()
    assert '"sendable": false' in last["payload"]


async def test_a_different_person_at_the_same_company_is_added_and_named_by_the_latest_event(con):
    _, account = await ready(con)
    web = lambda: Web(site()).client()
    await people.find_person(con, account, http=web(), sleep=Sleeps(),
                             finder=finder("ana.avery@lakeview.example", "verified", []))
    await people.find_person(con, account, http=web(), sleep=Sleeps(),
                             finder=finder("ana@lakeview.example", "verified", []))
    st = await sb.state()
    old = await st.get_prospect_by_email("ana.avery@lakeview.example")
    new = await st.get_prospect_by_email("ana@lakeview.example")
    assert old and new and old.id != new.id
    last = con.execute("SELECT payload FROM event WHERE type='person_found' ORDER BY rowid DESC").fetchone()
    assert new.id in last["payload"]


# --- the SMTP check is disclosed and the owner can turn it off (audit I9) ------------------------------


def smtp_recorder(monkeypatch):
    from sellbird.integrations import email_finder

    asked = []

    async def mx(domain):
        return "mail.lakeview.example"  # a small self-hosted server: the kind Sellbird asks over SMTP

    async def smtp(email):
        asked.append(email)
        return True

    monkeypatch.setattr(email_finder, "get_mx_host", mx)
    monkeypatch.setattr(email_finder, "verify_email_smtp", smtp)
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    return asked


@pytest.mark.parametrize("allowed", [True, False])
async def test_the_smtp_check_runs_only_while_the_owner_allows_it(con, monkeypatch, allowed):
    from conftest import save_settings

    save_settings(con, smtp_check=allowed)
    asked = smtp_recorder(monkeypatch)
    _, account = await ready(con)
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps())
    assert bool(asked) is allowed and out["smtp_check"] is allowed
    if not allowed:
        assert out["graded"] != "verified"


def test_the_settings_preview_says_what_the_smtp_check_does_and_how_to_turn_it_off(con):
    from conftest import SETTINGS
    from hunter import actions

    on = actions.preview(con, "save_outreach_settings", 0, SETTINGS)["will_happen"]
    assert "this computer's internet address" in on and "smtp_check" in on
    off = actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "smtp_check": False})["will_happen"]
    assert "never asks a company's mail server" in off


def test_the_smtp_check_setting_must_be_yes_or_no(con):
    from conftest import SETTINGS
    from hunter import actions

    with pytest.raises(ValueError, match="smtp_check"):
        actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "smtp_check": "maybe"})
