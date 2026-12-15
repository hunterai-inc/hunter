"""Checking fit in chat: Hunter reads one company's own site, and Claude answers the checks from it.

Claude records its answers with the brain's hunter_record_checks, which keeps a yes or no only
when its quote is on a saved page of that company's own site.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from hunter import checks, ingest

from . import pages

NO_TEXT = "There was no readable text on the website"
REUSE_DAYS = 30
READS_PER_CALL = 5


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": pages.USER_AGENT}, timeout=pages.TIMEOUT, follow_redirects=True)


def _all_unclear(con, account: int, current: dict, reason: str) -> None:
    checks.record_answers(con, account, [{"slug": c["slug"], "answer": "unclear", "reason": reason}
                                         for c in current["checks"]], "hunter")


def _fresh(saved: list[dict], domain: str) -> list[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=REUSE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [p for p in saved if p["text"] and (p["fetched_at"] or "") >= cutoff and checks.on_site(p["url"], domain)]


async def _read(con, lead: dict, current: dict, web, sleep) -> bool:
    """Make sure the company's pages are saved. False when it was recorded as unclear instead."""
    account, domain = lead["account_id"], ingest.norm_domain(lead["domain"])
    if not checks.own_site(domain):
        _all_unclear(con, account, current, checks.NO_SITE)
        return False
    if not checks.recheck_pending(con, account) and _fresh(checks.pages(con, account), domain):
        return True
    try:
        found = await pages.read_site(domain, web, sleep=sleep)
    except pages.Unreadable as why:
        _all_unclear(con, account, current, f"couldn't read the website: {why}")
        return False
    for page in found:
        checks.save_page(con, account, page["url"], page["text"])
    con.commit()
    if not any(p["text"].strip() for p in found):
        _all_unclear(con, account, current, NO_TEXT)
        return False
    return True


async def next_company(con, *, http=None, sleep=asyncio.sleep) -> dict:
    """The next company that has not been checked, with its pages. One at a time keeps each step small."""
    current = checks.active_set(con)
    if not current:
        raise ValueError("There are no fit checks yet. Save them first with hunter_preview_action save_checks.")
    tried = 0
    async with (http or client()) as web:
        for lead in checks.leads(con):
            if checks.fit(current, checks.answers(con, lead["account_id"], current)) != "not checked":
                continue
            if tried >= READS_PER_CALL:
                return {"more": True, "next": "Some websites could not be read. Call outreach_next_company again."}
            tried += 1
            if not await _read(con, lead, current, web, sleep):
                continue
            detail = checks.lead_detail(con, lead["account_id"])
            return {
                "account_id": lead["account_id"], "name": lead["name"], "domain": lead["domain"],
                "offer": current.get("offer", ""),
                "checks": [{k: c[k] for k in ("slug", "question", "role")} for c in current["checks"]],
                "pages": detail["pages"], "note": checks.PAGE_NOTE,
                "next": "Answer every check from these pages with hunter_record_checks: a yes or no needs a quote "
                        "copied word for word from one page, with its url. Then call outreach_next_company again.",
            }
    return {"done": True, "next": "Every company has been checked. hunter_leads shows who fits; use "
                                  "outreach_find_person for each company that fits."}
