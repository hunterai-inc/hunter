"""The owner's outreach settings: who sends, from which address, how many a day and when.

Saved only through a preview the owner said yes to. The latest 'outreach_settings' event wins.
"""

from __future__ import annotations

import json
import re
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from hunter.store import log

from . import sb

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
HOURS = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MAX_DAILY = 50
RAMP_START = 5   # first emails on the ramp's first day
RAMP_STEP = 2    # more each day after, up to the daily limit
DEFAULTS = {"signature": "", "daily_limit": 20, "hours_start": "09:00", "hours_end": "17:00",
            "opt_out_line": sb.DEFAULT_OPT_OUT_LINE, "do_not_contact": [], "smtp_check": True, "currency": ""}
SMTP_ON = ("When Hunter grades a person's address at a company with its own small mail server, it asks that server, "
           "from this computer's internet address, whether the address exists (an SMTP check). Many networks block it, "
           "and where it works, the company's mail server sees your address. Turn the mail server check off to grade "
           "only from addresses the company publishes and from paid checks.")
SMTP_OFF = "Hunter never asks a company's mail server whether an address exists (the SMTP check is off)."
CURRENCY = re.compile(r"^[A-Z]{3}$")


def smtp_check(s: dict | None) -> bool:
    """Whether finding a person may ask the company's own mail server about an address. On until the owner turns it off."""
    return bool((s or {}).get("smtp_check", True))


def current(con) -> dict | None:
    row = con.execute("SELECT payload FROM event WHERE type='outreach_settings' ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else None


def _ramp_start(con, given) -> str:
    if given:
        try:
            start = date.fromisoformat(str(given))
        except ValueError:
            raise ValueError("The ramp start is a date like 2026-11-01.") from None
        if start > date.today():
            raise ValueError("The ramp cannot start in the future.")
        return start.isoformat()
    return (current(con) or {}).get("ramp_start") or date.today().isoformat()


def _entries(values, postal: str, line: str) -> list[str]:
    """Do-not-contact entries in Sellbird's normal form, in order, each once."""
    try:
        return list(dict.fromkeys(sb.ComplianceConfig(postal_address=postal, opt_out_line=line,
                                                      do_not_contact=list(values or [])).do_not_contact))
    except ValueError as error:
        raise ValueError(f"The opt-out line or the do-not-contact list was refused: {error}") from None


def do_not_contact_change(con, inputs: dict, postal: str, line: str) -> tuple[list[str], list[str]]:
    """(the new list, the entries removed). The list only grows through do_not_contact: what is given is added to the
    saved list, so a list re-sent from memory, or an empty one, never drops an entry. An entry leaves only when named
    in remove_from_do_not_contact, and the preview names each one."""
    saved = _entries((current(con) or {}).get("do_not_contact"), postal, line)
    added = _entries((inputs or {}).get("do_not_contact"), postal, line)
    removed = _entries((inputs or {}).get("remove_from_do_not_contact"), postal, line)
    missing = [e for e in removed if e not in saved]
    if missing:
        raise ValueError(f"These are not on your do-not-contact list: {', '.join(missing)}. Nothing was changed.")
    kept = [e for e in dict.fromkeys([*saved, *added]) if e not in removed]
    return kept, removed


def validate(con, inputs: dict) -> dict:
    inputs = inputs or {}
    got = {**DEFAULTS, **(current(con) or {}), **{k: v for k, v in inputs.items() if v is not None}}
    name = " ".join(str(got.get("sender_name", "")).split())
    address = str(got.get("address", "")).strip().lower()
    postal = " ".join(str(got.get("postal_address", "")).split())
    if not name:
        raise ValueError("Give the sender's name, as it should appear on each email.")
    if not EMAIL.match(address):
        raise ValueError("Give the email address the emails are sent from.")
    from . import mailbox
    linked = mailbox.record(con)
    if linked and linked["address"] != address:
        raise ValueError(f"Hunter is connected to {linked['address']}, not {address}. Connect that mailbox first, in "
                         "the dashboard's Setup, or keep the connected address.")
    if len(postal) < 10:
        raise ValueError("Give a postal address for the footer of every email. Cold email law in many places requires one.")
    try:
        limit = int(got["daily_limit"])
    except (TypeError, ValueError):
        raise ValueError("The daily limit is a whole number.") from None
    if not 1 <= limit <= MAX_DAILY:
        raise ValueError(f"The daily limit must be between 1 and {MAX_DAILY} emails.")
    start, end = str(got["hours_start"]), str(got["hours_end"])
    if not (HOURS.match(start) and HOURS.match(end)) or start >= end:
        raise ValueError("Sending hours are two times like 09:00 and 17:00, the first earlier than the second.")
    zone = str(got.get("timezone", "")).strip()
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Give your time zone as a name like America/Denver or Europe/London.") from None
    try:
        compliance = sb.ComplianceConfig(postal_address=postal, opt_out_line=str(got["opt_out_line"]))
    except ValueError as error:
        raise ValueError(f"The opt-out line or the do-not-contact list was refused: {error}") from None
    if not compliance.opt_out_line:
        raise ValueError("Every email needs an opt-out line.")
    do_not_contact, _ = do_not_contact_change(con, inputs, postal, compliance.opt_out_line)
    if not isinstance(got.get("smtp_check", True), bool):
        raise ValueError("smtp_check is true or false: whether Hunter may ask a company's mail server about an address.")
    currency = str(got.get("currency") or "").strip().upper()
    if currency and not CURRENCY.match(currency):
        raise ValueError("The currency is a three-letter code such as USD, EUR or GBP, or empty for plain numbers.")
    return {
        "sender_name": name, "address": address, "postal_address": postal, "signature": str(got["signature"]).strip(),
        "daily_limit": limit, "hours_start": start, "hours_end": end, "timezone": zone,
        "opt_out_line": compliance.opt_out_line, "do_not_contact": do_not_contact,
        "ramp_start": _ramp_start(con, got.get("ramp_start")), "smtp_check": got.get("smtp_check", True),
        "currency": currency,
    }


def daily_cap(s: dict, today: date) -> int:
    """How many emails may go today: Sellbird's warm-up ramp, from the ramp start, up to the daily limit."""
    ramp = sb.WarmupConfig(start_date=s["ramp_start"], min_days=0, start_sends=RAMP_START, daily_increase=RAMP_STEP)
    return ramp.daily_cap(s["daily_limit"], today)


def _day(text: str) -> str:
    """'2026-11-01' as the dashboard says a day: 'Sun 01 Nov 2026'."""
    try:
        return date.fromisoformat(str(text)).strftime("%a %d %b %Y")
    except ValueError:
        return str(text)


def _describe(con, target_id, inputs):
    s = validate(con, inputs)
    _, removed = do_not_contact_change(con, inputs, s["postal_address"], s["opt_out_line"])
    gone = (f"It removes {len(removed)} {'entry' if len(removed) == 1 else 'entries'} from your do-not-contact list: "
            f"{', '.join(removed)}. They can be emailed again. ") if removed else ""
    money = (f"Amounts show in {s['currency']}." if s["currency"] else
             "Amounts show as plain numbers, with no currency.")
    return "outreach:settings", (
        f"This saves the outreach settings. Emails go from {s['sender_name']} <{s['address']}>, at most "
        f"{s['daily_limit']} a day, starting at {RAMP_START} a day from {_day(s['ramp_start'])} and rising by "
        f"{RAMP_STEP} "
        f"each day, between {s['hours_start']} and {s['hours_end']} on weekdays in each recipient's time zone. "
        f"Every email ends with {s['postal_address']} and the line \"{s['opt_out_line']}\". "
        f"{gone}Never emailed: {len(s['do_not_contact'])} addresses or domains on your do-not-contact list. "
        f"{SMTP_ON if s['smtp_check'] else SMTP_OFF} {money} Nothing is sent."
    )


def _apply(con, target_id, inputs, actor):
    s = validate(con, inputs)
    log(con, "outreach_settings", actor, **s)
    return {"settings": s}


ACTIONS = {"save_outreach_settings": (_describe, _apply)}
