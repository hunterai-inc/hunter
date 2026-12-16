"""Checking fit in chat: Hunter reads one company's own site, and Claude answers the checks and need signals from it.

Claude records its answers with the brain's hunter_record_checks, which keeps a yes or no, or a need finding,
only when its quote is on a saved page of that company's own site.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from hunter import checks, ingest, needs

from . import pages

NO_TEXT = "There was no readable text on the website"
REUSE_DAYS = 30
READS_PER_CALL = 5
NO_NEEDS = ("There are no need signals yet, so leads that fit are ranked by fit alone. Propose 3 to 8 from the "
            "owner's own site and description, and save them with hunter_preview_action save_needs.")
NEXT_BOTH = ("Answer every check and every need signal from these pages in one hunter_record_checks call: answers "
             "for the checks (a yes or no needs a quote copied word for word from one page, with its url) and needs "
             "for the signals (evidenced or met with a word-for-word quote and its url, or not_found). Then call "
             "outreach_next_company again.")
NEXT_CHECKS = ("Answer every check from these pages with hunter_record_checks: a yes or no needs a quote "
               "copied word for word from one page, with its url. Then call outreach_next_company again.")
NEXT_NEEDS = ("This company's fit is already recorded. Answer only the need signals, with hunter_record_checks and "
              "needs, no answers: evidenced or met with a word-for-word quote and its url, or not_found. Then call "
              "outreach_next_company again.")


def client() -> httpx.AsyncClient:
    return pages.client()  # never the owner's own network: see pages.PublicOnly


def _all_unclear(con, account: int, current: dict, reason: str) -> None:
    checks.record_answers(con, account, [{"slug": c["slug"], "answer": "unclear", "reason": reason}
                                         for c in current["checks"]], "hunter")


def _unread(con, account: int, current: dict, need_set: dict | None, reason: str, fit_missing: bool) -> None:
    """Record a company whose site gave nothing to read. Its checks become unclear only when they were missing (or
    the pages they stood on were just replaced): a fit reading is never overwritten when the site could not be read."""
    if fit_missing:
        _all_unclear(con, account, current, reason)
    if need_set:
        needs.record_unread(con, account, reason, "hunter")


def _fresh(saved: list[dict], domain: str) -> list[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=REUSE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [p for p in saved if p["text"] and (p["fetched_at"] or "") >= cutoff and checks.on_site(p["url"], domain)]


async def _read(con, lead: dict, current: dict, need_set: dict | None, fit_missing: bool, web, sleep) -> str:
    """Make sure the company's pages are saved: 'reused' when fresh pages were kept, 'read' when the site was read
    again, '' when it was recorded as unread instead.

    Reading the site again to fill in need signals replaces the pages its fit answers stood on, so the fit is asked
    again too, and its email waits until it is answered (checks.pages_reread).
    """
    account, domain = lead["account_id"], ingest.norm_domain(lead["domain"])
    if not checks.own_site(domain):
        _unread(con, account, current, need_set, checks.NO_SITE, fit_missing)
        return ""
    if not checks.recheck_asked(con, account) and _fresh(checks.pages(con, account), domain):
        return "reused"
    try:
        found = await pages.read_site(domain, web, sleep=sleep)
    except pages.Unreadable as why:
        _unread(con, account, current, need_set, f"couldn't read the website: {why}", fit_missing)
        return ""
    for page in found:
        checks.save_page(con, account, page["url"], page["text"])
    if not fit_missing:
        checks.pages_reread(con, account)
    con.commit()
    if not any(p["text"].strip() for p in found):
        _unread(con, account, current, need_set, NO_TEXT, True)
        return ""
    return "read"


async def next_company(con, *, http=None, sleep=asyncio.sleep) -> dict:
    """The next company whose fit, or whose need signals, are not yet answered, with its pages.

    One at a time keeps each step small. A company that does not fit is not asked for need signals: its tier
    would change neither its place nor its email.
    """
    current = checks.active_set(con)
    if not current:
        raise ValueError("There are no fit checks yet. Save them first with hunter_preview_action save_checks.")
    need_set = needs.active_set(con)
    tried = 0
    async with (http or client()) as web:
        for lead in checks.leads(con):
            account = lead["account_id"]
            verdict = checks.fit(current, checks.answers(con, account, current))
            fit_missing = verdict == "not checked"
            needs_missing = verdict != "does not fit" and needs.missing(con, account, need_set)
            if not fit_missing and not needs_missing:
                continue
            if tried >= READS_PER_CALL:
                return {"more": True, "next": "Some websites could not be read. Call outreach_next_company again."}
            tried += 1
            got = await _read(con, lead, current, need_set, fit_missing, web, sleep)
            if not got:
                continue
            fit_missing = fit_missing or got == "read"  # pages replaced: the fit is asked again with the signals
            detail = checks.lead_detail(con, account)
            out = {"account_id": account, "name": lead["name"], "domain": lead["domain"],
                   "offer": current.get("offer", ""), "pages": detail["pages"], "note": checks.PAGE_NOTE}
            if fit_missing:
                out["checks"] = [{k: c[k] for k in ("slug", "question", "role")} for c in current["checks"]]
            if need_set:
                out["needs"] = [{k: s[k] for k in ("slug", "question", "observable", "polarity")}
                                for s in need_set["signals"]]
            else:
                out["need_hint"] = NO_NEEDS
            out["next"] = NEXT_BOTH if fit_missing and need_set else NEXT_CHECKS if fit_missing else NEXT_NEEDS
            return out
    return {"done": True, "next": "Every company has been checked. hunter_leads lists them in order: fit first, then "
                                  "need evidence. Use outreach_find_person for the companies that fit, in that order."}
