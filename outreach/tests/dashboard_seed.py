"""Fill a throwaway Hunter home to look at the dashboard by hand: settings, one company that fits with three drafted
emails, five won deals with buyer quotes and amounts, two lost deals, three open deals (one past its close date), and
a sorted reply, and need signals for an invented "Acme Voice (example)" AI receptionist, read on four companies so the
dashboard shows Strong, Some, No need evidence found and Need may already be met. Invented data only, on .example domains; never the owner's ~/.hunter.

    uv run --project outreach python outreach/tests/dashboard_seed.py

It prints the HUNTER_HOME it filled. Then start the dashboard there and open the link it prints:

    HUNTER_HOME=<that folder> uv run --project outreach hunter-outreach dashboard
    HUNTER_HOME=<that folder> uv run --project outreach hunter-outreach dashboard --stop
"""

import asyncio
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import conftest  # noqa: E402  (sets HUNTER_HOME to a new temporary folder before Sellbird is imported)

from hunter import actions, checks, ingest, needs, store  # noqa: E402
from hunter_outreach import registry  # noqa: E402

# The won deals again with their amounts and close dates, then lost and open ones, so Home's tiles read like a business.
DEALS = ("Record ID,Deal Name,Deal Stage,Associated Company,Company Domain,Amount,Close Date\n"
         "1,Fleet deal 1,Closed Won,Fleet 1,fleet1.example,8400,2026-09-12\n"
         "2,Fleet deal 2,Closed Won,Fleet 2,fleet2.example,12600,2026-09-30\n"
         "3,Fleet deal 3,Closed Won,Fleet 3,fleet3.example,6200,2026-10-14\n"
         "4,Fleet deal 4,Closed Won,Fleet 4,fleet4.example,15800,2026-10-28\n"
         "5,Fleet deal 5,Closed Won,Fleet 5,fleet5.example,9900,2026-11-18\n"
         "6,Fleet deal 6,Closed Lost,Fleet 6,fleet6.example,7300,2026-10-02\n"
         "7,Fleet deal 7,Closed Lost,Fleet 7,fleet7.example,11200,2026-11-05\n"
         "8,Fleet deal 8,Proposal,Fleet 8,fleet8.example,10400,2027-01-20\n"
         "9,Fleet deal 9,Negotiation,Fleet 9,fleet9.example,14500,2027-02-10\n"
         "10,Fleet deal 10,Proposal,Fleet 10,fleet10.example,5600,2026-12-01\n")

OFFER = "Acme Voice (example), an AI receptionist that answers a practice's phone calls at any hour."
SIGNALS = {"signals": [
    {"slug": "voicemail_language", "question": "Does the site ask callers to leave a message?",
     "observable": "Words such as 'leave a message' or 'if we miss your call'.", "polarity": "need", "points": 3,
     "why": "Missed calls are the problem an AI receptionist solves."},
    {"slug": "call_to_book", "question": "Does the site ask people to call to book, with no booking link?",
     "observable": "Words such as 'call us to schedule' and no online booking.", "polarity": "need", "points": 2,
     "why": "Every booking needs someone free to pick up the phone."},
    {"slug": "short_hours", "question": "Does the practice close by 5 pm or at weekends?",
     "observable": "Opening hours that end by 17:00, or closed on weekends.", "polarity": "need", "points": 1,
     "why": "Calls after hours go unanswered."},
    {"slug": "answering_service", "question": "Does the site mention a 24/7 answering service?",
     "observable": "Words such as '24/7 answering service' or 'calls answered around the clock'.",
     "polarity": "met", "points": 0, "why": "They may already have their calls answered for them."},
], "min_tier": "any", "offer": OFFER}

LEAD = "If we miss your call, please leave a message and we will ring you back."
CALL = "Call us to schedule your visit."
HOURS = "Open Monday to Friday, 9 am to 4:30 pm. Closed weekends."
SERVICE = "Our 24/7 answering service picks up every call."
# company, domain, page text, readings: signal -> quote (None is not found)
READ = [
    ("Lakeview Dental", "lakeview.example", f"{LEAD} {CALL} {HOURS}",
     {"voicemail_language": LEAD, "call_to_book": CALL, "short_hours": HOURS, "answering_service": None}),
    ("Maple Family Dental", "maple.example", f"{CALL} {HOURS}",
     {"voicemail_language": None, "call_to_book": CALL, "short_hours": HOURS, "answering_service": None}),
    ("Cedar Dental Care", "cedar.example", "Book online any time at our booking page. We answer the phone until 8 pm.",
     {"voicemail_language": None, "call_to_book": None, "short_hours": None, "answering_service": None}),
    ("Summit Smiles", "summit.example", f"{LEAD} {SERVICE}",
     {"voicemail_language": LEAD, "call_to_book": None, "short_hours": None, "answering_service": SERVICE}),
]


async def need_evidence(con, lakeview: int) -> None:
    """Save the need signals through the same preview and run as chat, then read four companies against them."""
    shown = actions.preview(con, "save_needs", 0, SIGNALS)
    actions.run(con, shown["preview_id"], "seed")
    for name, domain, text, got in READ:
        if domain == "lakeview.example":
            account = lakeview
        else:
            _, account = await conftest.add_company(con, name=name, domain=domain)
            conftest.fit_company(con, account, domain=domain)
        url = f"https://{domain}/need"
        checks.save_page(con, account, url, text)
        con.commit()
        needs.record(con, account, [
            {"slug": slug, "state": "met" if slug == "answering_service" else "evidenced", "quote": quote, "url": url}
            if quote else {"slug": slug, "state": "not_found"} for slug, quote in got.items()], "seed")


async def seed() -> Path:
    registry.register()
    with closing(store.connect()) as con:
        lakeview, _ = await conftest.drafted(con)
        folder = Path(tempfile.mkdtemp(prefix="hunter-seed-"))
        conftest.won_deals(con, folder)
        (folder / "deals.csv").write_text(DEALS)
        ingest.import_csv(con, folder / "deals.csv")
        conftest.reply_event(con, "p-seed", sort="interested")
        await need_evidence(con, lakeview)
    return store.home()


if __name__ == "__main__":
    print(asyncio.run(seed()))
