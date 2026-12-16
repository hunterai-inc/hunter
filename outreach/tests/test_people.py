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


def site(team=True, contact=True):
    found = {"/": HOME, "/contact": CONTACT} if contact else {"/": HOME.replace('<a href="/contact">Contact</a>', "")}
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
    out = await people.find_person(con, account, http=Web(site(contact=False)).client(), sleep=Sleeps(),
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
    web = lambda: Web(site(contact=False)).client()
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
    assert "this computer's internet address" in on and "Turn the mail server check off" in on
    off = actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "smtp_check": False})["will_happen"]
    assert "never asks a company's mail server" in off


def test_the_smtp_check_setting_must_be_yes_or_no(con):
    from conftest import SETTINGS
    from hunter import actions

    with pytest.raises(ValueError, match="smtp_check"):
        actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "smtp_check": "maybe"})


# --- the company's own published address, and names with accents (live run, 2026-12-15) ---------------


def graded(status):
    async def grade(email, env):
        return status

    return grade


async def test_a_published_inbox_is_used_when_the_named_person_can_only_be_guessed(con):
    _, account = await ready(con)
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(),
                                   finder=finder("ana.avery@lakeview.example", "guess", []), grade=graded("guess"))
    assert out["email"] == "hello@lakeview.example" and out["sendable"] and out["source"] == "own site"
    assert out["graded"] == "guess" and out["title"] == "General inbox"
    assert "ana.avery@lakeview.example" in out["chosen_because"] and "own site" in out["chosen_because"]
    latest = con.execute("SELECT payload FROM event WHERE type='person_found' ORDER BY id DESC").fetchone()["payload"]
    assert '"source": "company_inbox"' in latest and '"sendable": true' in latest
    assert people.address_ok(out["email"], out["graded"], "company_inbox") == (True, "")  # the rule check 2 applies


async def test_a_verified_named_person_still_wins_over_the_published_inbox(con):
    _, account = await ready(con)
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(),
                                   finder=finder("ana.avery@lakeview.example", "verified", []),
                                   grade=graded("risky"))
    assert out["email"] == "ana.avery@lakeview.example" and out["person"] == "Ana Avery" and out["source"] != "own site"


async def test_a_published_inbox_graded_invalid_is_not_chosen_over_the_guess(con):
    _, account = await ready(con)
    out = await people.find_person(con, account, http=Web(site()).client(), sleep=Sleeps(),
                                   finder=finder("ana.avery@lakeview.example", "guess", []),
                                   grade=graded("invalid"))
    assert out["email"] == "ana.avery@lakeview.example" and not out["sendable"]


@pytest.mark.parametrize("published, chosen", [
    (["finance@trembit.example", "sr@trembit.example", "welcome@trembit.example"], "welcome@trembit.example"),
    (["billing@x.example", "careers@x.example", "info@x.example"], "info@x.example"),
    (["accounts@x.example", "contact@x.example", "hello@x.example"], "hello@x.example"),
    (["finance@x.example", "sr@x.example"], "sr@x.example"),
    (["noreply@x.example", "finance@x.example"], "finance@x.example"),
])
async def test_the_company_inbox_prefers_a_general_contact_address_over_a_role_one(published, chosen):
    got = await people._grade([], published, published[0].split("@")[1], None, None, finder("", "", []),
                              graded("guess"))
    assert got[5] == chosen


async def test_a_no_reply_address_is_never_the_company_inbox():
    got = await people._grade([], ["noreply@x.example", "no-reply@x.example"], "x.example", None, None,
                              finder("", "", []), graded("guess"))
    assert got[5] == ""


@pytest.mark.parametrize("name, folded", [
    ("Ünlü", "Unlu"), ("Strauß", "Strauss"), ("Ærø", "AEro"), ("Łukasz", "Lukasz"), ("Søren", "Soren"),
    ("José", "Jose"), ("Đorđe", "Dorde"), ("Œuvre", "OEuvre"), ("Þór", "Thor"), ("Smith-Jones", "Smith-Jones"),
])
def test_names_are_folded_to_ascii(name, folded):
    assert people.ascii_name(name) == folded


async def test_a_name_with_accents_is_folded_before_an_address_is_guessed():
    calls = []
    found = [{"first_name": "Bora", "last_name": "Ünlü", "title": "CEO", "evidence_url": ""}]
    got = await people._grade(found, [], "teamflect.example", None, None, finder("", "guess", calls),
                              graded("guess"))
    assert calls[0]["name"] == ("Bora", "Unlu")
    assert sb._email_finder.build_email(sb.DEFAULT_PATTERN, *calls[0]["name"], "teamflect.example") \
        == "bora.unlu@teamflect.example"
    assert got[1] == "Ünlü"  # the greeting keeps the name as the site writes it
