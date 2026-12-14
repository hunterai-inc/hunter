"""The heartbeat step: bring Sellbird's results in, then read and check a few new companies.

At most five companies a heartbeat, one at a time, so a site is never asked more than once a
second and far fewer than twenty sites are read a minute. The step stops starting new
companies after 40 seconds, and stops a company that is still running at 100 seconds, because
Sellbird stops any step that runs past two minutes. Only the first company of a heartbeat had the full
budget: if it is stopped it is recorded as unclear, so the next heartbeat moves on. A later company that
runs out of time gets no reading and is first in line next heartbeat.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

import httpx

from hunter import checks, ingest, store
from hunter import sellbird as hunter_sellbird

from . import judge, pages

logger = logging.getLogger("hunter_sellbird")
LEADS_PER_TICK = 5
BUDGET_SECONDS = 40.0
STEP_SECONDS = 100.0
THINK_SECONDS = 45.0
REUSE_DAYS = 30
JSON_ONLY = "\n\nRespond ONLY with valid JSON. No markdown, no explanation."


def _brain_think(ctx):
    """Sellbird's own Claude runtime: tools off, an empty folder, its usage limits and its login."""
    from sellbird.brain import Brain

    brain = Brain(ctx.state, getattr(ctx.config, "brain", None))

    async def think(prompt: str):
        text = await brain.think(prompt + JSON_ONLY, timeout=THINK_SECONDS, max_retries=0, agent="hunter", task="check_lead")
        if not text:
            return None
        return Brain._extract_json(text) or "not json"

    think.paused_reason = lambda: brain.paused_reason
    return think


NO_TEXT = "There was no readable text on the website"
TOO_LONG = "Hunter could not finish checking this company in time"


def _failed(con, lead: dict, current: dict, reason: str) -> bool:
    """Record one company as unclear after its check failed. False when even that could not be recorded."""
    try:
        con.rollback()
        _all_unclear(con, lead["account_id"], current, reason)
        return True
    except Exception:
        logger.exception("Hunter could not record the failure either; ending this step")
        return False


def _fresh(saved: list[dict], domain: str) -> list[dict]:
    """Saved pages worth reusing: read in the last 30 days, with text, from the company's website or one of its subdomains."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=REUSE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [p for p in saved if p["text"] and (p["fetched_at"] or "") >= cutoff and checks.on_site(p["url"], domain)]


def _all_unclear(con, account: int, current: dict, reason: str) -> None:
    checks.record_answers(con, account, [{"slug": c["slug"], "answer": "unclear", "reason": reason} for c in current["checks"]], "hunter")


async def check_one(con, lead: dict, current: dict, think, client, sleep) -> bool:
    """Read and check one company. False when checking must pause because Claude gave no reply at all."""
    account = lead["account_id"]
    domain = ingest.norm_domain(lead["domain"])
    if not checks.own_site(domain):
        _all_unclear(con, account, current, checks.NO_SITE)
        return True
    saved = [] if checks.recheck_pending(con, account) else _fresh(checks.pages(con, account), domain)
    if not saved:
        try:
            read = await pages.read_site(lead["domain"], client, sleep=sleep)
            for page in read:
                checks.save_page(con, account, page["url"], page["text"])
            con.commit()
        except pages.Unreadable as why:
            _all_unclear(con, account, current, f"couldn't read the website: {why}")
            return True
        saved = [p for p in read if p["text"].strip()]  # what was just read, never a list filtered by age again
    if not saved:  # Claude is never asked about no pages
        _all_unclear(con, account, current, NO_TEXT)
        return True
    reply = await think(judge.prompt(current.get("offer", ""), current["checks"], saved))
    if reply is None:
        checks.set_checking_status(con, "paused", "Claude did not answer. Hunter will try again next cycle.")
        return False
    checks.record_answers(con, account, judge.parse(reply) or [], "hunter")
    checks.set_checking_status(con, "running")
    return True


async def step(ctx, *, think=None, client=None, sleep=None, clock=time.monotonic, sellbird_home=None) -> None:
    """One heartbeat. Sellbird calls step(ctx); the keyword arguments are for tests."""
    if sellbird_home is None:
        from sellbird import paths

        sellbird_home = paths.PROJECT_ROOT
    started = clock()
    think = think or _brain_think(ctx)
    inner, calls = think, 0

    async def think(prompt: str):  # counts Claude calls for the heartbeat event
        nonlocal calls
        calls += 1
        return await inner(prompt)

    think.paused_reason = getattr(inner, "paused_reason", lambda: "")
    with closing(store.connect()) as con:
        try:
            hunter_sellbird.sync(con, sellbird_home)
        except Exception as error:
            logger.warning(f"Hunter did not bring Sellbird's results in: {error}")
        checks.expire_pages(con)
        con.commit()
        current = checks.active_set(con)
        if not current or checks.showing_sample(con):
            return
        checks.suggest_changes(con)
        todo = [l for l in checks.leads(con) if l["domain"] and checks.answers(con, l["account_id"], current) is None]
        if not todo:
            checks.set_checking_status(con, "running")
            return
        paused = getattr(think, "paused_reason", lambda: "")()
        if paused:
            checks.set_checking_status(con, "paused", paused)
            return
        own = client is None
        client = client or httpx.AsyncClient(headers={"User-Agent": pages.USER_AGENT}, timeout=pages.TIMEOUT, follow_redirects=True)
        checked = 0
        try:
            for index, lead in enumerate(todo[:LEADS_PER_TICK]):
                elapsed = clock() - started
                remaining = STEP_SECONDS - elapsed
                if elapsed > BUDGET_SECONDS or remaining <= 0:
                    break
                deadline = asyncio.timeout(remaining)
                try:
                    async with deadline:
                        if not await check_one(con, lead, current, think, client, sleep or asyncio.sleep):
                            break
                        checked += 1
                except TimeoutError as error:
                    if deadline.expired():  # the step's own deadline
                        con.rollback()
                        if index == 0:  # it had the full budget and still did not finish: held as unclear
                            checked += _failed(con, lead, current, TOO_LONG)
                        break  # a later company is only unlucky: no reading, so it is first in line next heartbeat
                    logger.exception(f"Hunter could not check {lead['domain']}")
                    if not _failed(con, lead, current, f"Hunter could not check this company ({type(error).__name__})"):
                        break
                    checked += 1
                except Exception as error:
                    logger.exception(f"Hunter could not check {lead['domain']}")
                    if not _failed(con, lead, current, f"Hunter could not check this company ({type(error).__name__})"):
                        break
                    checked += 1
        finally:
            if checked or calls:
                try:
                    store.log(con, "heartbeat", "hunter", checked=checked, claude_calls=calls, seconds=round(clock() - started, 1))
                    con.commit()
                except Exception:
                    logger.exception("Hunter could not record this heartbeat's time")
            if own:
                await client.aclose()
