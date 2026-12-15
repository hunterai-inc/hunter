"""Finding the person to email at a company that fits, with Sellbird's people parser and email finder."""

from __future__ import annotations

import asyncio
import unicodedata

from hunter import checks, ingest
from hunter.store import log

from . import find, fit, keychain, pages, sb, settings

PUBLISHED = ("published", "company_inbox")
OWN_SITE = "own site"  # how a published address's source is shown to the owner
INBOX_TITLE = "General inbox"
# A company's general contact address, best first for a sales email; then any other address it publishes, then a
# role address (finance@, careers@), which reaches the wrong team. A no-reply address is never used.
INBOXES = ("hello", "welcome", "contact", "info", "hi", "enquiries", "inquiries", "enquiry", "team", "office",
           "sales", "admin")
ROLE_INBOXES = ("finance", "billing", "accounts", "accounting", "invoices", "invoice", "payroll", "careers", "jobs",
                "job", "hr", "recruiting", "recruitment", "talent", "privacy", "legal", "gdpr", "dpo", "compliance",
                "security", "abuse", "press", "media", "pr", "support", "help", "webmaster")
NEVER_INBOXES = ("noreply", "no-reply", "no_reply", "donotreply", "do-not-reply", "postmaster", "mailer-daemon",
                 "bounce", "bounces", "unsubscribe")
# Letters NFKD does not split into a base letter and a mark.
FOLDS = str.maketrans({"ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ø": "o", "Ø": "O",
                       "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th",
                       "ı": "i", "ħ": "h", "Ħ": "H", "ŧ": "t", "Ŧ": "T", "ŋ": "ng", "Ŋ": "NG", "ĸ": "k"})


def ascii_name(name: str) -> str:
    """A name in plain ASCII letters, for building a guessed address: Ünlü is Unlu, Strauß is Strauss. Letters with
    no ASCII form are dropped, as Sellbird's own cleaner would drop them."""
    decomposed = unicodedata.normalize("NFKD", (name or "").translate(FOLDS))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).encode("ascii", "ignore").decode()


def company_inbox(published: list[str]) -> str:
    """The published address a sales email should go to: a general contact address before any other, and a role
    address such as finance@ only when the site publishes nothing else. Never a no-reply address."""
    usable = [a for a in published if a.split("@")[0] not in NEVER_INBOXES]

    def rank(address: str) -> tuple:
        local = address.split("@")[0]
        if local in INBOXES:
            return 0, INBOXES.index(local), address
        return (2 if local in ROLE_INBOXES else 1), 0, address

    return min(usable, key=rank, default="")


def address_ok(email: str, status: str, source: str) -> tuple[bool, str]:
    """Only an address Sellbird grades deliverable, or one the company publishes on its own site, is emailed."""
    if not email:
        return False, "No address could be found for this company"
    if status == "verified":
        return True, ""
    if source in PUBLISHED and status != "invalid":
        return True, ""
    return False, f"The address {email} could not be confirmed (graded {status or 'not graded'}), so it is not emailed"


VERIFIER_KEYS = ("REOON_API_KEY", "ZEROBOUNCE_API_KEY", "HUNTER_API_KEY")


def unblock(con) -> str:
    """What would let Hunter confirm an address it could not: a paid check, the SMTP check, or another company."""
    ways = []
    if not any(name in VERIFIER_KEYS for name in keychain.keys()):
        ways.append("save a paid email-checking key (outreach_save_key with REOON_API_KEY, ZEROBOUNCE_API_KEY or "
                    "HUNTER_API_KEY) and find the person again")
    if not settings.smtp_check(settings.current(con)):
        ways.append("turn the SMTP check back on (save the outreach settings with smtp_check true) and find the "
                    "person again")
    ways.append("move on to the next company (outreach_next_company)")
    return "To go on: " + "; or ".join(ways) + "."


def _lead(con, account_id: int) -> dict:
    lead = next((l for l in checks.leads(con) if l["account_id"] == account_id), None)
    if not lead:
        raise ValueError(f"No company found by outreach has id {account_id}.")
    return lead


async def _grade(found, published, domain, env, st, finder, grade) -> tuple:
    """(first, last, title, source, evidence, email, status, why) for the best person on the site, or the company's
    own published address when no named person has a verified or published one. `why` says which was chosen."""
    first = last = title = source = evidence = email = status = why = ""
    if found:
        person = found[0]
        names = [(ascii_name(p["first_name"]), ascii_name(p["last_name"])) for p in found]
        known, pattern, _ = sb.site_email_evidence(published, names, domain)
        result = await (finder or sb.find_email)(
            *names[0], domain, verify=True, env=env, state=st, known_emails=known,
            default_pattern=pattern or sb.DEFAULT_PATTERN, other_people=names[1:])
        email, status = (result.email or "").lower(), result.status
        first, last, title = person["first_name"], person["last_name"], person["title"] or "Owner"
        source = "published" if email and email in published else "finder"
        evidence = person.get("evidence_url", "")
    if source == "published" or status == "verified":
        return first, last, title, source, evidence, email, status, why
    inbox = company_inbox(published)
    if not inbox:
        return first, last, title, source, evidence, email, status, why
    # no named person, or none with a verified or published address: the address the company publishes itself
    inbox_status = await (grade or sb.verify_published_address)(inbox, env)
    if email and inbox_status == "invalid":
        return first, last, title, source, evidence, email, status, why
    if email:
        why = (f"The guessed address {email} for {first} {last} could not be confirmed (graded {status or 'not graded'}),"
               f" so Hunter uses {inbox}, which the company publishes on its own site.")
    else:
        why = f"No named person's address was found, so Hunter uses {inbox}, which the company publishes on its own site."
    return "", "", INBOX_TITLE, "company_inbox", "", inbox, inbox_status, why


async def find_person(con, account_id: int, *, http=None, sleep=asyncio.sleep, finder=None, grade=None) -> dict:
    lead = _lead(con, account_id)
    verdict, reason = checks.gate(con, lead["sellbird_company_id"])
    if verdict != "send":
        raise ValueError(f"{lead['name']} is not ready for email: {reason}.")
    domain = ingest.norm_domain(lead["domain"])
    async with (http or fit.client()) as web:
        try:
            site = await pages.read_site(domain, web, sleep=sleep)
        except pages.Unreadable as why:
            raise ValueError(f"Could not read {domain} to find a person: {why}.") from None
    published = sorted({a.lower() for p in site for a in sb.emails_on_page(p["html"]) if a.lower().endswith("@" + domain)})
    found = sb.find_people([(p["url"], p["html"]) for p in site], domain, sb.site_name_from_html(site[0]["html"], domain))
    st = await sb.state()
    env = keychain.env()
    keychain.export_keys()  # Sellbird's finder reads one of its keys from the environment
    probe = settings.smtp_check(settings.current(con))
    with sb.smtp_probe(probe):
        first, last, title, source, evidence, email, status, chosen = await _grade(found, published, domain, env, st,
                                                                                   finder, grade)
    ok, why = address_ok(email, status, source)

    pid = ""
    if email:
        pid = await st.add_prospect(sb.Prospect(
            company_id=lead["sellbird_company_id"], first_name=first, last_name=last, email=email,
            email_status=status, email_verified=status == "verified", title=title, source=source,
            source_url=evidence), lead_source="hunter")
        await st.update_prospect_email(pid, email, status)  # a repeat find keeps the row, so store the new grade
    log(con, "person_found", "hunter", target=f"account:{account_id}", prospect=pid, status=status, source=source,
        sendable=ok, reason=why)
    con.commit()
    find.sync(con)
    return {"account_id": account_id, "company": lead["name"], "person": " ".join(filter(None, [first, last])) or None,
            "title": title or None, "email": email or None, "graded": status or None, "sendable": ok,
            "source": (OWN_SITE if source in PUBLISHED else "guessed from the name" if source == "finder" else None),
            "chosen_because": chosen or None,
            "smtp_check": probe,
            "reason": why or None,
            "next": ("Draft the email and two follow-ups: outreach_draft_context, then outreach_save_drafts." if ok
                     else f"This company waits. {unblock(con)}")}
