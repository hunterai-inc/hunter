import csv
from pathlib import Path

import pytest

from hunter import store

REAL_HUNTER_HOME = Path.home() / ".hunter"  # read once, before any test can change HOME


def _inside_real_home(path: Path) -> bool:
    path = Path(path).expanduser()
    return path == REAL_HUNTER_HOME or REAL_HUNTER_HOME in path.parents


@pytest.fixture(autouse=True)
def private_hunter_home(tmp_path_factory, monkeypatch):
    """Every test gets its own HUNTER_HOME, and a test that resolves the owner's real ~/.hunter fails at once."""
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path_factory.mktemp("hunter-home")))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    real = store.home

    def guarded() -> Path:
        path = real()
        if _inside_real_home(path):
            pytest.fail(f"A test resolved the real ~/.hunter ({path}). Use the con fixture or set HUNTER_HOME.")
        return path

    monkeypatch.setattr(store, "home", guarded)


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    connection = store.connect()
    yield connection
    connection.close()


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


from hunter import ingest

DEALS = [
    {"Record ID": "1", "Deal Name": "Acme expansion", "Deal Stage": "Closed Won", "Amount": "$12,000.00",
     "Close Date": "10/12/2026", "Associated Company": "Acme Inc.", "Company Domain": "https://www.acme.example/pricing", "Segment": "mid"},
    {"Record ID": "2", "Deal Name": "Bolt pilot", "Deal Stage": "Closed Lost", "Amount": "8000",
     "Close Date": "2026-09-01", "Associated Company": "Bolt", "Company Domain": "", "Segment": "small"},
    {"Record ID": "3", "Deal Name": "Cedar new", "Deal Stage": "Proposal", "Amount": "",
     "Close Date": "", "Associated Company": "Cedar LLC", "Company Domain": "cedar.example", "Segment": "mid"},
]
COMPLEX = "Honestly, the implementation looks complex for a team our size."


@pytest.fixture
def world(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "a.md").write_text(
        f"deal: Acme expansion\ndate: 2026-10-01\ntype: call\n\nRep: What worries you?\nBuyer: {COMPLEX}\n"
        "Buyer: We want quotes out the same day.\n"
    )
    (calls / "b.txt").write_text("Buyer: we only spoke briefly about timing.\n")
    ingest.import_conversations(con, calls)
    return con


BOOKING = "To book a visit, call the front desk. We take appointments by phone only. Open until 8 pm on weekdays."
TEAM = "Dr. Avery and Dr. Brooks see patients at our practice."

CHECKS = [
    {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must"},
    {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must"},
    {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice"},
]


@pytest.fixture
def lead(con):
    """One company as Sellbird's sync brings it in: Sellbird company c1."""
    from hunter import ingest

    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview.example"}], "sellbird")
    con.commit()
    return ingest.find_alias(con, "account", "id:sellbird:c1")


def save_page(con, account_id, url, text):
    """A saved web page, the way checks.save_page stores one."""
    from hunter import ingest

    page_id, _ = ingest.put_source(con, "web", "web_page", url, {"account_id": account_id, "url": url}, text)
    return page_id




CRM_ACCOUNTS = [{"_id": "a1", "name": "Northwind", "domain": "northwind.example"},
                {"_id": "a2", "name": "Blue Harbor", "domain": "blueharbor.example"},
                {"_id": "a3", "name": "Lanternfly", "domain": "lanternfly.example"}]


@pytest.fixture
def crm(con):
    """The owner's CRM, as Slack and feedback find it: three accounts (Lanternfly is the owner's own company),
    one won deal and one known contact."""
    from hunter import ingest

    ingest.import_rows(con, "account", CRM_ACCOUNTS, "hubspot")
    ingest.import_rows(con, "deal", [{"_id": "d1", "name": "Northwind rollout", "stage": "Closed Won",
                                      "account_domain": "northwind.example"}], "hubspot")
    ingest.import_rows(con, "contact", [{"email": "dana@northwind.example", "first_name": "Dana", "last_name": "Reyes"}], "hubspot")
    return con


NEED_URL = "https://lakeview.example/contact"
NEED_PAGE = ("If we miss your call, please leave a message and we will call you back. Call us to schedule your visit. "
             "We close at 5 pm and are closed on weekends. Our 24/7 answering service takes your call at any hour.")
NEED_QUOTES = {
    "voicemail_language": "If we miss your call, please leave a message",
    "call_to_book": "Call us to schedule your visit.",
    "short_hours": "We close at 5 pm and are closed on weekends.",
    "answering_service": "Our 24/7 answering service takes your call",
}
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


def need(slug, state="evidenced", url=NEED_URL):
    """One need finding as Claude gives it to hunter_record_checks."""
    if state == "not_found":
        return {"slug": slug, "state": state}
    return {"slug": slug, "state": state, "quote": NEED_QUOTES[slug], "url": url}
