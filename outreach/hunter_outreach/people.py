"""Finding the person to email at a company that fits, with Sellbird's people parser and email finder."""

from __future__ import annotations

import asyncio

from hunter import checks, ingest
from hunter.store import log

from . import find, fit, keychain, pages, sb, settings

PUBLISHED = ("published", "company_inbox")
INBOX_TITLE = "General inbox"
INBOXES = ("info", "hello", "office", "contact", "admin", "enquiries", "inquiries")


def address_ok(email: str, status: str, source: str) -> tuple[bool, str]:
    """Only an address Sellbird grades deliverable, or one the company publishes on its own site, is emailed."""
    if not email:
        return False, "No address could be found for this company"
    if status == "verified":
        return True, ""
    if source in PUBLISHED and status != "invalid":
        return True, ""
    return False, f"The address {email} could not be confirmed (graded {status or 'not graded'}), so it is not emailed"


def _lead(con, account_id: int) -> dict:
    lead = next((l for l in checks.leads(con) if l["account_id"] == account_id), None)
    if not lead:
        raise ValueError(f"No company found by outreach has id {account_id}.")
    return lead


async def _grade(found, published, domain, env, st, finder, grade) -> tuple:
    """(first, last, title, source, evidence, email, status) for the best person on the site, or the company inbox."""
    first = last = title = source = evidence = email = status = ""
    if found:
        person = found[0]
        names = [(p["first_name"], p["last_name"]) for p in found]
        known, pattern, _ = sb.site_email_evidence(published, names, domain)
        result = await (finder or sb.find_email)(
            person["first_name"], person["last_name"], domain, verify=True, env=env, state=st, known_emails=known,
            default_pattern=pattern or sb.DEFAULT_PATTERN, other_people=names[1:])
        email, status = (result.email or "").lower(), result.status
        first, last, title = person["first_name"], person["last_name"], person["title"] or "Owner"
        source = "published" if email and email in published else "finder"
        evidence = person.get("evidence_url", "")
    if not email and published:  # no named person, or no address for them: the company's own inbox
        email = next((a for a in published if a.split("@")[0] in INBOXES), published[0])
        status = await (grade or sb.verify_published_address)(email, env)
        first, last, title, source, evidence = "", "", INBOX_TITLE, "company_inbox", ""
    return first, last, title, source, evidence, email, status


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
        first, last, title, source, evidence, email, status = await _grade(found, published, domain, env, st, finder,
                                                                           grade)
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
            "smtp_check": probe,
            "reason": why or None,
            "next": ("Draft the email and two follow-ups: outreach_draft_context, then outreach_save_drafts." if ok
                     else "This company waits. Move on to the next one.")}
