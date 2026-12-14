"""Sellbird's send rule: cold email goes only to companies that passed Hunter's checks.

Sellbird runs this after its own checks, before every email. It can stop an email and never
let one through that Sellbird stopped. If it raises, Sellbird holds the email.
"""

from __future__ import annotations

from contextlib import closing

from hunter import actions, checks, store

NAME = "hunter.fit"


async def rule(check):
    from sellbird.send_hooks import Cancel, Hold

    if not check.cold:
        return None  # a reply to someone who wrote back is never held
    company = str(getattr(check.prospect, "company_id", "") or "")
    with closing(store.connect()) as con:
        verdict, reason = checks.gate(con, company)
        if verdict != "send":
            actions.record_decision(con, "hold_email" if verdict == "hold" else "cancel_email",
                                    f"outbox:{check.item.get('id', '')}", reason=reason, company=company)
    if verdict == "send":
        return None
    return Cancel(reason) if verdict == "cancel" else Hold(reason)
