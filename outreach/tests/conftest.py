import asyncio
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

REAL_HUNTER_HOME = Path.home() / ".hunter"  # read once, before any test can change HOME

# Before hunter_outreach.sb chooses Sellbird's folder, and before anything imports Sellbird.
os.environ["HUNTER_HOME"] = tempfile.mkdtemp(prefix="hunter-outreach-test-")
os.environ.pop("HUNTER_WORKSPACE", None)

import httpx  # noqa: E402
import keyring  # noqa: E402
import keyring.backend  # noqa: E402
import keyring.errors  # noqa: E402
import pytest  # noqa: E402

from hunter import store  # noqa: E402
from hunter_outreach import pages  # noqa: E402


class MemoryKeyring(keyring.backend.KeyringBackend):
    """The operating system's keychain, kept in memory for tests."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.items = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        if self.items.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError(username)


@pytest.fixture(autouse=True)
def private_hunter_home(tmp_path_factory, monkeypatch):
    """Every test gets its own HUNTER_HOME, and a test that resolves the owner's real ~/.hunter fails at once."""
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path_factory.mktemp("hunter-home")))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    monkeypatch.delenv("CLAUDECODE", raising=False)  # tests run inside Claude Code too; the dashboard reads it
    real = store.home

    def guarded() -> Path:
        path = Path(real()).expanduser()
        if path == REAL_HUNTER_HOME or REAL_HUNTER_HOME in path.parents:
            pytest.fail(f"A test resolved the real ~/.hunter ({path}). Use the con fixture or set HUNTER_HOME.")
        return path

    monkeypatch.setattr(store, "home", guarded)


@pytest.fixture(autouse=True)
def no_real_dns(monkeypatch):
    """No test asks real DNS: a test that needs an MX or TXT answer patches in its own stand-in."""
    import dns.resolver

    asked = []

    def refuse(*args, **kwargs):
        asked.append(args[:2])
        raise dns.resolver.NoNameservers("tests never use real DNS")

    monkeypatch.setattr(dns.resolver, "resolve", refuse)
    monkeypatch.setattr(dns.resolver.Resolver, "resolve", lambda self, *a, **k: refuse(*a, **k))
    yield
    assert not asked, f"A test asked real DNS: {asked}"


@pytest.fixture(autouse=True)
def memory_keyring():
    ring = MemoryKeyring()
    keyring.set_keyring(ring)
    return ring


@pytest.fixture(autouse=True)
def no_real_login_item(tmp_path, monkeypatch):
    """Tests never read the owner's ~/Library: the login item lives under each test's own folder."""
    from hunter_outreach import login

    real = login.path
    monkeypatch.setattr(login, "path", lambda home=None: real(home or tmp_path / "home"))


@pytest.fixture
def con(tmp_path, monkeypatch):
    from hunter_outreach import registry

    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "hunter"))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    registry.register()
    connection = store.connect()
    yield connection
    connection.close()


SETTINGS = {
    "sender_name": "Sam Rivera", "address": "sam@owner.example",
    "postal_address": "12 Harbor Road, Springfield, IL 62701", "daily_limit": 20,
    "hours_start": "09:00", "hours_end": "17:00", "timezone": "America/Chicago", "ramp_start": "2026-11-01",
}


def save_settings(con, **changes):
    from hunter import actions

    shown = actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, **changes})
    return actions.run(con, shown["preview_id"], "test")["settings"]


class _Trickle(httpx.AsyncByteStream):
    """A body that never finishes: a few bytes, then a pause, over and over."""

    async def __aiter__(self):
        for _ in range(1000):
            await asyncio.sleep(0.05)
            yield b"<p>x</p>"


class Web:
    """Invented websites served from memory, through httpx.MockTransport. Every request is recorded."""

    def __init__(self, sites: dict):
        self.sites, self.requests, self.agents = sites, [], set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        self.agents.add(request.headers.get("user-agent", ""))
        site = self.sites.get(request.url.host)
        if site is None:
            return httpx.Response(404)
        path = request.url.path
        if path in site.get("redirects", {}):
            return httpx.Response(301, headers={"location": site["redirects"][path]})
        if path == "/robots.txt":
            if site.get("robots_raises"):
                raise httpx.ConnectError("connection refused")
            if "robots_status" in site:
                return httpx.Response(site["robots_status"], text="")
            robots = site.get("robots")
            return httpx.Response(200, text=robots) if robots is not None else httpx.Response(404)
        body = site.get("pages", {}).get(path)
        if body is None:
            return httpx.Response(404)
        if site.get("trickle"):
            return httpx.Response(200, stream=_Trickle(), headers={"content-type": "text/html"})
        content = body.encode() if isinstance(body, str) else body
        return httpx.Response(200, content=content, headers={"content-type": site.get("type", "text/html; charset=utf-8")})

    def client(self, agent: bool = True) -> httpx.AsyncClient:
        headers = {"User-Agent": pages.USER_AGENT} if agent else {}
        return httpx.AsyncClient(transport=httpx.MockTransport(self), headers=headers,
                                 timeout=pages.TIMEOUT, follow_redirects=True)


class Sleeps:
    def __init__(self):
        self.calls = []

    async def __call__(self, seconds):
        self.calls.append(seconds)


# check slug -> (a sentence meaning yes, a sentence meaning no)
MARKERS = {
    "phone_only_booking": ("We take appointments by phone only.", "Book online any time with our online booking."),
    "several_dentists": ("Dr. Avery and Dr. Brooks see patients", "Our dentist, Dr. Avery, sees every patient"),
    "evening_hours": ("Open until 8 pm on weekdays.", "We close at 5 pm every day."),
}
CHECKS = [
    {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must"},
    {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must"},
    {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice"},
]


def dental(phone_only=True, two=True, evenings=False, robots=""):
    """An invented dental practice website: a home page linking to booking, team and blog pages."""
    pick = lambda slug, yes: MARKERS[slug][0 if yes else 1]
    return {"robots": robots, "pages": {
        "/": ("<html><body><h1>Smile Dental</h1><p>Family dentistry since 1998. We look after the whole family, "
              "from first teeth to dentures, in a calm and friendly practice near the park.</p>"
              '<a href="/booking">Book a visit</a> <a href="/team">Our team</a> <a href="/blog">Blog</a></body></html>'),
        "/booking": f"<html><body><p>{pick('phone_only_booking', phone_only)}</p><p>{pick('evening_hours', evenings)}</p></body></html>",
        "/team": f"<html><body><p>{pick('several_dentists', two)} at our practice.</p></body></html>",
        "/blog": "<html><body><p>Ten tips for brighter teeth.</p></body></html>",
    }}


def pages_in(prompt: str) -> dict[str, str]:
    parts = re.split(r"^=== (\S+) ===$", prompt, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts) - 1, 2)}


async def think(prompt: str) -> dict:
    """A stand-in for Claude: answers each check from the marker sentences on the pages."""
    found, answers = pages_in(prompt), []
    for slug, (yes, no) in MARKERS.items():
        if f"- {slug}:" not in prompt:
            continue
        for url, text in found.items():
            if yes in text or no in text:
                answer, quote = ("yes", yes) if yes in text else ("no", no)
                answers.append({"slug": slug, "answer": answer, "quote": quote, "url": url})
                break
        else:
            answers.append({"slug": slug, "answer": "unclear", "reason": "not on the pages"})
    return {"answers": answers}


def connect(address="sam@owner.example"):
    """Gmail connected, as the sign-in would leave it: the client and the token in the keychain."""
    import json

    from hunter_outreach import keychain

    keychain.put("gmail-client", json.dumps({"client_id": "cid", "client_secret": "csecret"}))
    keychain.Tokens(address).save({"refresh_token": "r1"})


def domain_checked(con, domain="owner.example", ready=True, ts=None):
    import json

    from hunter.store import now

    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?, 'domain_checked', 'test', ?)",
                (ts or now(), json.dumps({"domain": domain, "ready": ready, "results": []})))
    con.commit()


TARGET = {"industries": ["dentist"], "cities": ["Denver, CO"], "company_size": "2 to 20 staff",
          "titles": ["Owner", "Practice manager"], "offer": "A phone answering service for busy dental practices."}


def save_target(con, **changes):
    from hunter import actions

    shown = actions.preview(con, "save_target", 0, {**TARGET, **changes})
    return actions.run(con, shown["preview_id"], "test")["target"]


async def add_company(con, name="Lakeview Dental", domain="lakeview.example", location="Denver, CO"):
    """One company in the outreach records, synced into the brain as a lead."""
    from hunter import checks
    from hunter_outreach import find, sb

    st = await sb.state()
    company = await st.add_company(sb.Company(name=name, domain=domain, website=f"https://{domain}",
                                              location=location, source="discover:osm"))
    find.sync(con)
    return company, checks.account_for_company(con, company)


BOOKING = "We take appointments by phone only."
TEAM = "Dr. Avery and Dr. Brooks see patients"
EVENINGS = "Open until 8 pm on weekdays."


def fit_company(con, account, domain="lakeview.example"):
    """The company's saved page and a reading that passes every check, as Claude would record it in chat."""
    from hunter import checks

    if not checks.active_set(con):
        checks.save_set(con, CHECKS, "A phone answering service for busy dental practices.", "test")
        con.commit()
    url = f"https://{domain}/booking"
    checks.save_page(con, account, url, f"{BOOKING} {EVENINGS} {TEAM} at our practice.")
    con.commit()
    checks.record_answers(con, account, [
        {"slug": "phone_only_booking", "answer": "yes", "quote": BOOKING, "url": url},
        {"slug": "several_dentists", "answer": "yes", "quote": TEAM, "url": url},
        {"slug": "evening_hours", "answer": "yes", "quote": EVENINGS, "url": url},
    ], "test")
    return url


async def add_person(con, company, account, email="ana@lakeview.example", status="verified", source="finder"):
    """A person at the company, as outreach_find_person leaves one."""
    from hunter.store import log
    from hunter_outreach import find, people, sb

    st = await sb.state()
    pid = await st.add_prospect(sb.Prospect(company_id=company, first_name="Ana", last_name="Avery", title="Owner",
                                            email=email, email_status=status, email_verified=status == "verified",
                                            source=source), lead_source="hunter")
    ok, why = people.address_ok(email, status, source)
    log(con, "person_found", "test", target=f"account:{account}", prospect=pid, status=status, source=source,
        sendable=ok, reason=why)
    con.commit()
    find.sync(con)
    return pid


NOW = datetime(2026, 12, 14, 17, 0)  # a Monday: 10:00 in Denver, 11:00 in Chicago (naive UTC, like Sellbird)
DRAFTED_AT = datetime(2026, 12, 1, 15, 0)  # a Tuesday, in the past, so Sellbird's claim of a due email works


def emails(url="https://lakeview.example/booking", buyer=None):
    site = {"kind": "site", "url": url, "quote": BOOKING}
    second = [site] + ([{"kind": "buyer", "fact_id": buyer, "quote": "The phones never stop ringing at lunch."}]
                       if buyer else [])
    return [
        {"step": 1, "subject": "Phone bookings at Lakeview", "angle": "Phone only booking misses evening callers",
         "body": "Hi Ana,\n\nYour booking page says appointments are by phone only. Busy front desks often miss "
                 "evening calls. Would a short call next week be useful?", "sources": [site]},
        {"step": 2, "subject": "Lunchtime calls at Lakeview",
         "body": "Hi Ana,\n\nOne more thought on phone bookings. Owners we work with told us the phones never stop "
                 "at lunch. Is that true at Lakeview too?", "sources": second},
        {"step": 3, "subject": "Last note on bookings",
         "body": "Hi Ana,\n\nThis is my last note. Reply any time if phone bookings become a priority.",
         "sources": []},
    ]


def buyer_fact(con, tmp_path):
    """A won deal whose buyer said something, as the brain holds it after an import and a read."""
    from hunter import facts, ingest

    deals = tmp_path / "deals.csv"
    deals.write_text("Record ID,Deal Name,Deal Stage,Associated Company,Company Domain\n"
                     "1,Harbor expansion,Closed Won,Harbor Dental,harbor.example\n")
    ingest.import_csv(con, deals)
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "a.md").write_text("deal: Harbor expansion\ndate: 2026-10-01\ntype: call\n\n"
                                "Buyer: The phones never stop ringing at lunch.\n")
    ingest.import_conversations(con, calls)
    interaction = con.execute("SELECT from_id FROM link WHERE type='interaction_deal'").fetchone()[0]
    facts.record(con, interaction, [{"type": "pain", "value": "busy phones", "quote": "The phones never stop ringing at lunch."}])
    return con.execute("SELECT id FROM fact WHERE predicate='pain'").fetchone()[0]


async def drafted(con, **settings_changes):
    """Lakeview Dental, fitting, with Ana's verified address and a saved three-email draft."""
    from hunter_outreach import drafts, settings

    if not settings.current(con):
        save_settings(con, **settings_changes)
    company, account = await add_company(con)
    url = fit_company(con, account)
    await add_person(con, company, account)
    out = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
    assert out["saved"], out
    return account, [item["id"] for item in out["items"]]


async def approve(con, ids):
    from hunter import actions
    from hunter_outreach import batch

    shown = batch.preview(con, ids)
    done = actions.run(con, shown["preview_id"], "test")
    await batch.after_run(con, done)
    return done


async def sendable(con, **changes):
    """One approved sequence to Ana at Lakeview Dental, Gmail connected and the domain checked."""
    save_settings(con, **changes)
    connect()
    domain_checked(con)
    account, ids = await drafted(con)
    await approve(con, ids)
    return account, ids


def item(item_id):
    from hunter_outreach import sb

    return sb.rows("SELECT * FROM outbox WHERE id=?", (item_id,))[0]


class StandInGmail:
    """The same methods as Sellbird's GmailProvider, recording every send. No network.

    `threads` maps a Gmail thread id to the From address of each message in it, in order. Every
    send adds the owner's address to its thread; a test adds a reply that never reached the inbox.
    `_request` answers Gmail's thread read from it, as Sellbird's provider does: None for an error.
    """

    def __init__(self, inbox=(), fail=None, address="sam@owner.example"):
        self.sent, self.inbox, self.fail, self.confirmed = [], list(inbox), fail, 0
        self.address, self.threads, self.requests = address, {}, []

    def is_configured(self):
        return True

    async def send_email(self, to_email, subject, body, thread_ref="", in_reply_to="", headers=()):
        if self.fail == "raise":
            raise RuntimeError("Gmail send outcome is unknown")
        if self.fail == "refuse":
            return SimpleNamespace(ok=False, error="gmail send failed", message_id="", thread_ref="")
        n = len(self.sent) + 1
        self.sent.append({"to": to_email, "subject": subject, "body": body, "thread_ref": thread_ref,
                          "in_reply_to": in_reply_to, "headers": list(headers)})
        thread = thread_ref or f"t{n}"
        self.threads.setdefault(thread, []).append(self.address)
        return SimpleNamespace(ok=True, message_id=f"<m{n}@mail.example>", thread_ref=thread, error="")

    async def _request(self, method, path, **kwargs):
        self.requests.append((method, path, kwargs))
        if self.fail == "thread_raise":
            raise RuntimeError("Gmail thread read failed")
        if self.fail == "thread" or not path.startswith("/threads/"):
            return None
        senders = self.threads.get(path.removeprefix("/threads/"))
        if senders is None:
            return None  # Gmail's 404, which Sellbird's request answers with None
        return {"id": path.removeprefix("/threads/"), "messages": [
            {"id": f"g{n}", "payload": {"headers": [{"name": "From", "value": f"Someone <{who}>"}]}}
            for n, who in enumerate(senders)]}

    async def get_replies(self, limit=500):
        if self.fail == "read":
            raise RuntimeError("Gmail read failed")
        return list(self.inbox)

    def confirm_read(self):
        self.confirmed += 1


def inbound(from_email, body, subject="Re: Phone bookings at Lakeview", provider_id="r1", in_reply_to="", bounce=False,
            thread_ref=""):
    from hunter_outreach import sb

    return sb.InboundMessage(provider_id=provider_id, from_email=from_email, subject=subject, body=body,
                             in_reply_to=in_reply_to, is_bounce=bounce, thread_ref=thread_ref)


async def no_sleep(seconds):
    return None


async def second_sendable(con, email="ben@harbor.example"):
    """A second approved sequence, to Harbor Dental, beside the one sendable() made."""
    from hunter_outreach import drafts

    company, account = await add_company(con, name="Harbor Dental", domain="harbor.example")
    url = fit_company(con, account, domain="harbor.example")
    await add_person(con, company, account, email=email)
    out = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
    assert out["saved"], out
    ids = [i["id"] for i in out["items"]]
    await approve(con, ids)
    return account, ids


OWNER_SITE = {"robots": "", "pages": {
    "/": ("<html><body><h1>Fernhill Payroll</h1><p>Payroll checks for haulage firms. We cut payroll corrections "
          "by half for finance teams that run weekly driver pay. Every payslip is checked against the timesheet "
          "before it goes out, so overtime questions are answered before anyone asks.</p>"
          '<a href="/contact">Contact us</a></body></html>'),
    "/contact": "<html><body><p>Talk to our payroll team on weekdays.</p></body></html>",
}}
DESCRIPTION = ("We sell payroll checks to UK haulage firms with 50 to 500 staff. Finance managers hate re-running "
               "payroll when drivers' hours come in wrong.")


async def owner_material(con):
    """The owner's site and description saved as owner records: {"page": home page id, "description": id}."""
    from hunter_outreach import owner

    out = await owner.read_own_site(con, "fernhill.example", DESCRIPTION,
                                    http=Web({"fernhill.example": OWNER_SITE}).client(), sleep=no_sleep)
    home = next(s["source_id"] for s in out["sources"] if s["url"] == "https://fernhill.example/")
    said = next(s["source_id"] for s in out["sources"] if s["kind"] == "owner_description")
    return {"page": home, "description": said}


class WikidataStandIn:
    """Wikidata's SPARQL endpoint, answered from memory through httpx.MockTransport. No network.

    `items` are {qid, label, websites, employees}; `label` is the English label, and an item may give `labels`, a
    {language: label} dict, instead. Like Wikidata's label service, the answer carries the label in the first language
    of the query's list that the item has, else the bare Q-id. `refusals` is a list of (status, Retry-After) answered
    first, one per request; from request number `refuse_from` on, every answer is a 503 asking for 600
    seconds. `delay` makes every answer that slow; `huge` sends an answer over 5 MB.
    """

    def __init__(self, items=(), labels=(), count=140, refusals=(), delay=0.0, huge=False, refuse_from=None):
        self.items, self.labels, self.count = list(items), list(labels), count
        self.refusals, self.delay, self.huge, self.refuse_from = list(refusals), delay, huge, refuse_from
        self.queries, self.agents, self.in_flight, self.most_in_flight = [], set(), 0, 0

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        query = request.url.params.get("query", "")
        self.queries.append(query)
        self.agents.add(request.headers.get("user-agent", ""))
        self.in_flight += 1
        self.most_in_flight = max(self.most_in_flight, self.in_flight)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.refuse_from is not None and len(self.queries) > self.refuse_from:
                return httpx.Response(503, headers={"retry-after": "600"})
            if self.refusals:
                status, wait = self.refusals.pop(0)
                return httpx.Response(status, headers={"retry-after": str(wait)} if wait is not None else {})
            if self.huge:
                return httpx.Response(200, content=b" " * 5_000_001)
            return httpx.Response(200, json={"results": {"bindings": self._answer(query)}})
        finally:
            self.in_flight -= 1

    def _answer(self, query):
        uri = lambda qid: {"type": "uri", "value": f"http://www.wikidata.org/entity/{qid}"}
        text = lambda value: {"type": "literal", "value": str(value)}
        if "EntitySearch" in query:
            return [{"item": uri(q), "itemLabel": text(label), "itemDescription": text(about)}
                    for q, label, about in self.labels]
        if "COUNT(" in query:
            return [{"count": text(self.count)}]
        rows = []
        languages = re.search(r'wikibase:language "([^"]*)"', query).group(1).split(",")
        for item in sorted(self.items, key=lambda i: f"http://www.wikidata.org/entity/{i['qid']}"):
            labels = item.get("labels") or ({"en": item["label"]} if item.get("label") else {})
            label = next((labels[lang] for lang in languages if lang in labels), item["qid"])
            for site in item["websites"]:
                row = {"item": uri(item["qid"]), "itemLabel": text(label), "website": text(site)}
                if item.get("employees") is not None:
                    row["employees"] = text(item["employees"])
                rows.append(row)
        offset = int(re.search(r"OFFSET (\d+)", query).group(1))
        return rows[offset:offset + 100]

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self), timeout=60.0)


ROAD_FREIGHT = {"qid": "Q7058", "label": "road freight transport"}
WIKIDATA_FILTERS = {"industries": [ROAD_FREIGHT], "countries": ["GB"], "employees": {"min": 50, "max": 500}}


def haulier(n, employees=120, websites=None):
    """An invented Wikidata company with a website of its own on an .example domain."""
    return {"qid": f"Q{9000 + n}", "label": f"Haulier {n} Ltd", "employees": employees,
            "websites": websites or [f"https://www.haulier{n}.example/"]}


RERUNS = "Re-runs: payroll run again when drivers' hours come in wrong"
AUDIT = "Audit: every payslip checked against the timesheet"
SEGMENT = {"name": "UK haulage", "source": "wikidata", "filters": WIKIDATA_FILTERS, "size_band": "50 to 500 staff",
           "titles": ["Finance manager"]}
PLAN_OFFER = "Payroll checks for haulage firms, so drivers are paid right the first time."


def angle(name, pain, proof):
    return {"name": name, "pain": {"words": pain[0], "evidence": pain[1]}, "proof": {"words": proof[0], "evidence": proof[1]}}


def plan_inputs(sources, check_set, **changes):
    """A first plan from the owner's own words: one Wikidata segment, two angles, two live arms."""
    page = lambda quote: {"kind": "owner_page", "source_id": sources["page"], "quote": quote}
    said = lambda quote: {"kind": "owner_description", "source_id": sources["description"], "quote": quote}
    return {
        "segments": [SEGMENT], "check_set": check_set, "offer": PLAN_OFFER,
        "angles": [
            angle(RERUNS, ("Payroll run again when hours come in wrong",
                           said("hate re-running payroll when drivers' hours come in wrong")),
                  ("Corrections cut by half", page("We cut payroll corrections by half"))),
            angle(AUDIT, ("Overtime questions", page("overtime questions are answered before anyone asks")),
                  ("Every payslip checked", page("Every payslip is checked against the timesheet"))),
        ],
        "arms": [{"segment": "UK haulage", "angle": RERUNS, "status": "live"},
                 {"segment": "UK haulage", "angle": AUDIT, "status": "live"}],
        "batch_size": 20, "spend_cap": 0, **changes}


def plan_checks(con):
    """The active fit checks, saved once; returns the set's id."""
    from hunter import checks

    if not checks.active_set(con):
        checks.save_set(con, CHECKS, "A phone answering service for busy dental practices.", "test")
        con.commit()
    return checks.active_set(con)["id"]


async def approved_plan(con, **changes):
    """The owner's material read, fit checks saved and plan 1 approved. Returns (sources, the approved version)."""
    from hunter import actions
    from hunter_outreach import plan

    sources = await owner_material(con)
    shown = plan.preview(con, plan_inputs(sources, plan_checks(con), **changes))
    actions.run(con, shown["preview_id"], "test")
    return sources, plan.current(con)


def run_plan(con, inputs):
    from hunter import actions
    from hunter_outreach import plan

    actions.run(con, plan.preview(con, inputs)["preview_id"], "test")
    return plan.current(con)


def won_deals(con, tmp_path, n=5):
    """n won deals whose buyers said something, as the brain holds them after an import and a read. Fact ids."""
    from hunter import facts, ingest

    deals = tmp_path / "won.csv"
    deals.write_text("Record ID,Deal Name,Deal Stage,Associated Company,Company Domain\n"
                     + "".join(f"{i},Fleet deal {i},Closed Won,Fleet {i},fleet{i}.example\n" for i in range(1, n + 1)))
    ingest.import_csv(con, deals)
    calls = tmp_path / "won-calls"
    calls.mkdir()
    for i in range(1, n + 1):
        (calls / f"c{i}.md").write_text(f"deal: Fleet deal {i}\ndate: 2026-10-0{i}\ntype: call\n\n"
                                        "Buyer: Our drivers' timesheets arrive late every single week.\n")
    ingest.import_conversations(con, calls)
    for row in con.execute("SELECT from_id FROM link WHERE type='interaction_deal'").fetchall():
        facts.record(con, row[0], [{"type": "pain", "value": "late timesheets",
                                    "quote": "Our drivers' timesheets arrive late every single week."}])
    return [r[0] for r in con.execute("SELECT id FROM fact WHERE predicate='pain' ORDER BY id")]


async def first_sent(con, arm, person, sent_at, waiting=False):
    """A first email on an arm, sent at sent_at (naive UTC text), as the sender and drafts would leave it."""
    from hunter.store import log
    from hunter_outreach import sb

    st = await sb.state()
    item = await st.add_outbox_item(prospect_id=person, to_email=f"{person}@people.example", subject="Hello",
                                    body="Hello", send_at=sent_at, status="sent", campaign_id=f"hunter:{person}:1",
                                    step=1)
    await st.update_outbox_item(item, sent_at=sent_at)
    log(con, "outreach_draft", "agent", target=f"outbox:{item}", account=0, prospect=person, step=1, arm=arm,
        plan_version="1.1", angle="", sources=[])
    if waiting:  # its follow-up, approved and not sent yet
        follow = await st.add_outbox_item(prospect_id=person, to_email=f"{person}@people.example", subject="Again",
                                          body="Again", send_at=sent_at, status="approved",
                                          campaign_id=f"hunter:{person}:1", step=2, approved_by="you")
        log(con, "outreach_draft", "agent", target=f"outbox:{follow}", account=0, prospect=person, step=2, arm=arm,
            plan_version="1.1", angle="", sources=[])
    log(con, "outreach_sent", "hunter", target=f"outbox:{item}", step=1, prospect=person)
    con.commit()
    return item


def reply_event(con, person, sort=None, kind="outreach_reply"):
    """A reply from a person, and its sort when one is given."""
    from hunter.store import log

    log(con, kind, "hunter", target=f"prospect:{person}", conversation=f"conv-{person}")
    if sort:
        log(con, "reply_sorted", "agent", target=f"prospect:{person}", conversation=f"conv-{person}", sort=sort,
            quote="a quote from the reply")
    con.commit()


def found_under(con, segment, *companies):
    """Companies found under a plan segment, as a search or a list import logs them."""
    from hunter.store import log

    log(con, "gtm_found", "hunter", segment=segment, provider="wikidata", companies=list(companies), plan=1, version=1)
    con.commit()


def batch_approved(con, allocation):
    """A batch preview approved under an allocation, as the approve_emails action logs it."""
    from hunter.store import log

    log(con, "action", "chat", action="approve_emails", target="outreach:batch",
        inputs={"items": [], "from": "sam@owner.example", "allocation": allocation}, preview_id="1-x", result={})
    con.commit()


async def approved_on(con, arm, person, step=1):
    """An approved, unsent email drafted on an arm."""
    from hunter.store import log
    from hunter_outreach import sb

    st = await sb.state()
    item = await st.add_outbox_item(prospect_id=person, to_email=f"{person}@people.example", subject="Hello",
                                    body="Hello", send_at="2026-11-02T15:00:00", status="approved",
                                    campaign_id=f"hunter:{person}:1", step=step, approved_by="you")
    log(con, "outreach_draft", "agent", target=f"outbox:{item}", account=0, prospect=person, step=step, arm=arm,
        plan_version="1.1", angle="", sources=[])
    con.commit()
    return item


def arm_emails(url, arm):
    """emails() for a company under a plan: step 1 carries the arm's angle and cites the arm's pain."""
    out = emails(url)
    evidence = dict(arm["pain"]["evidence"])
    if evidence["kind"] == "fact":
        evidence = {"kind": "buyer", "fact_id": evidence["fact_id"], "quote": evidence["quote"]}
    out[0]["angle"] = arm["angle"]
    out[0]["sources"] = [*out[0]["sources"], evidence]
    return out


async def planned_company(con, name="Haulier One Ltd", domain="haulier1.example", email="ana@haulier1.example"):
    """Under the approved plan: a company found under its segment, fitting, with a sendable person. (account, url)."""
    from hunter_outreach import plan, settings

    if not settings.current(con):
        save_settings(con)
    company, account = await add_company(con, name=name, domain=domain)
    found_under(con, plan.current(con)["segments"][0]["id"], company)
    url = fit_company(con, account, domain=domain)
    await add_person(con, company, account, email=email)
    return account, url


NEED_TEXT = "If we miss your call, please leave a message. Our 24/7 answering service takes your call at any hour."
NEEDS = [
    {"slug": "voicemail_language", "question": "Does the site ask callers to leave a message?",
     "observable": "Words such as 'leave a message' or 'if we miss your call'.", "polarity": "need", "points": 3,
     "why": "Missed calls are the problem an answering service solves."},
    {"slug": "call_to_book", "question": "Does the site ask people to call to book, with no booking link?",
     "observable": "Words such as 'call us to schedule' and no online booking.", "polarity": "need", "points": 2,
     "why": "Every booking needs someone free to pick up the phone."},
    {"slug": "short_hours", "question": "Does the practice close by 5 pm or at weekends?",
     "observable": "Opening hours that end by 17:00, or closed on weekends.", "polarity": "need", "points": 1,
     "why": "Calls after hours go unanswered."},
    {"slug": "answering_service", "question": "Does the site mention a 24/7 answering service?",
     "observable": "Words such as '24/7 answering service' or 'calls answered around the clock'.",
     "polarity": "met", "points": 0, "why": "They may already have their calls answered for them."},
]


@pytest.fixture
async def dash(con, tmp_path):
    """Hunter's dashboard on this test's workspace, and a client signed in with a pane session, as the browser pane
    is. The owner token and the sessions are on the client for tests that need them."""
    from hunter_outreach.dashboard import app, auth

    panes = auth.PaneSessions()
    token_path = tmp_path / "dashboard-token"
    served = app.create_app(token_path=token_path, instance="test-instance", panes=panes)
    session = panes.redeem(panes.mint())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=served), base_url="http://127.0.0.1:5577",
                                 headers={"Authorization": f"Bearer {session}"}) as client:
        client.owner_token = auth.load_or_create_token(token_path)
        client.panes = panes
        yield client
