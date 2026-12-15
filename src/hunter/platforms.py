"""Other tools' exports: past outbound results and inbound leads, read from CSV files the owner downloaded.

A layout is one tool's column names and a signature that recognises its export. Every vendor column
name and status value here is UNVERIFIED: the research confirmed what each tool's API returns, not
the headers of its CSV export. A column, status or outcome Hunter does not know is reported, never
guessed. Imported history keeps its source and is never added to Hunter's own sends.
Nothing here calls a model or the network.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from . import ingest

KINDS = ("outbound", "inbound")
TOOLS = ("instantly", "smartlead", "lemlist", "apollo", "hubspot")
LAYOUT_NAMES = (*TOOLS, "generic")
TOOL_NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "apollo": "Apollo",
              "hubspot": "HubSpot sequences", "generic": "another tool", "inbound": "inbound leads"}
OPENS = "opens are not reliable"
CLICKS = "clicks are not used"

# UNVERIFIED: every vendor name below is a starting list, to be checked against a real export of each tool.
# A signature is groups of column names; each group must have one column present. "never" rules a layout out.
LAYOUTS = {
    "instantly": {
        "columns": {
            "email": ["Email"], "first_name": ["First Name"], "last_name": ["Last Name"], "company": ["Company Name"],
            "domain": ["Website", "Company Domain"], "campaign": ["Campaign", "Campaign Name"],
            "step": ["Step", "Last Step"], "template": ["Variant", "Step Variant"],
            "sent_date": ["Last Contacted", "Sent At"], "replied": ["Reply Count", "Replied"],
            "status": ["Lead Status", "Status"], "interested": ["Interest Status"], "bounced": ["Bounced"],
            "unsubscribed": ["Unsubscribed"], "meeting": ["Meeting Booked"],
        },
        "ignored": {"Open Count": OPENS, "Click Count": CLICKS},
        "signature": [["Email"], ["Lead Status"], ["Campaign", "Campaign Name"]],
    },
    "smartlead": {
        "columns": {
            "email": ["email", "Lead Email"], "first_name": ["first_name"], "last_name": ["last_name"],
            "company": ["company_name"], "domain": ["website", "company_url"], "campaign": ["campaign_name"],
            "step": ["sequence_number", "email_sequence_number"], "template": ["variant", "variant_id"],
            "sent_date": ["sent_time"], "replied": ["reply_time", "is_replied"],
            "status": ["lead_category", "category", "status"], "bounced": ["is_bounced"],
            "unsubscribed": ["is_unsubscribed"],
        },
        "ignored": {"open_count": OPENS, "click_count": CLICKS},
        "signature": [["email", "Lead Email"], ["lead_category"], ["campaign_name"]],
    },
    "lemlist": {
        "columns": {
            "email": ["email"], "first_name": ["firstName"], "last_name": ["lastName"], "company": ["companyName"],
            "domain": ["companyDomain", "companyUrl"], "campaign": ["campaignName"], "step": ["step", "lastStep"],
            "template": ["sequenceStep"], "sent_date": ["sentAt", "lastContactedDate"],
            "replied": ["replied", "emailsReplied"], "status": ["status", "state", "lastState"],
            "interested": ["interested"], "bounced": ["bounced", "emailsBounced"],
            "unsubscribed": ["unsubscribed", "emailsUnsubscribed"], "meeting": ["meetingBooked"],
        },
        "ignored": {"opened": OPENS, "emailsOpened": OPENS, "clicked": CLICKS, "emailsClicked": CLICKS},
        "signature": [["email"], ["campaignName"], ["status", "state"]],
    },
    "apollo": {
        "columns": {
            "email": ["Email"], "first_name": ["First Name"], "last_name": ["Last Name"], "company": ["Company"],
            "domain": ["Website"], "campaign": ["Sequence", "Sequence Name"], "step": ["Current Step"],
            "template": ["Template"], "sent_date": ["Last Contacted"], "replied": ["Replied"],
            "status": ["Sequence Status", "Stage"], "bounced": ["Email Bounced"], "unsubscribed": ["Unsubscribed"],
            "meeting": ["Demoed", "Meeting Booked"],
        },
        "ignored": {"Email Open": OPENS, "Email Click": CLICKS},
        "signature": [["Email"], ["Sequence", "Sequence Name"], ["Replied", "Email Bounced"]],
        "never": ["Enrollment status"],  # HubSpot's own column: its sequence exports also carry Email, Sequence and Replied
    },
    "hubspot": {
        "columns": {
            "email": ["Email", "Contact email"], "first_name": ["First name"], "last_name": ["Last name"],
            "company": ["Company name"], "domain": ["Company domain"], "campaign": ["Sequence", "Sequence name"],
            "step": ["Current step", "Step"], "template": ["Template"], "sent_date": ["Enrolled at", "Last email sent"],
            "replied": ["Replied"], "status": ["Enrollment status", "Status"], "bounced": ["Bounced"],
            "unsubscribed": ["Unsubscribed"], "meeting": ["Meeting booked"],
        },
        "ignored": {"Opens": OPENS, "Clicks": CLICKS},
        "signature": [["Email", "Contact email"], ["Sequence", "Sequence name"], ["Enrollment status"]],
    },
    "generic": {  # Hunter's own names, so not marked UNVERIFIED. Used only when named, or with kind outbound.
        "columns": {
            "email": ["email"], "first_name": ["first_name"], "last_name": ["last_name"], "company": ["company"],
            "domain": ["domain"], "campaign": ["campaign"], "step": ["step"], "template": ["template"],
            "sent_date": ["sent_date"], "replied": ["replied"], "status": ["status"], "interested": ["interested"],
            "bounced": ["bounced"], "unsubscribed": ["unsubscribed"], "meeting": ["meeting"],
        },
        "ignored": {"opens": OPENS, "clicks": CLICKS},
        "signature": [],
    },
}
REQUIRED = {"outbound": ("email",), "inbound": ("date",)}
# Inbound leads have one layout, Hunter's own: the names form tools and CRMs commonly use.
INBOUND = {
    "date": ["date", "created", "created at", "submitted at", "signup date", "create date"],
    "company": ["company", "company name", "organisation", "organization"],
    "domain": ["domain", "website", "company domain", "company website"],
    "email": ["email", "email address", "work email"],
    "name": ["name", "full name"], "first_name": ["first name"], "last_name": ["last name"],
    "title": ["job title", "title", "role"],
    "channel": ["channel", "source", "lead source", "utm_source", "form", "form name", "original source"],
    "outcome": ["outcome", "status", "lead status", "result"],
    "meeting": ["meeting", "meeting booked", "demo booked"],
    "won": ["won", "closed won", "customer"],
}


def norm(text) -> str:
    """A column name or a value as Hunter matches it: lower case, trimmed, and `_` or `-` read as a space."""
    return " ".join(re.sub(r"[_\-]+", " ", str(text or "")).lower().split())


def headers_of(path: Path) -> list[str]:
    """A CSV file's column names, with the separator it uses."""
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        return next(csv.reader(handle, ingest.csv_dialect(path)), [])


def detect(headers: list[str]) -> list[str]:
    """Every outbound layout whose signature these headers match. More than one means Hunter cannot tell."""
    have = {norm(h) for h in headers if h}
    found = []
    for name, layout in LAYOUTS.items():
        groups = layout["signature"]
        never = {norm(n) for n in layout.get("never", ())}
        if groups and all(have & {norm(n) for n in group} for group in groups) and not have & never:
            found.append(name)
    return found


def claims(path: Path) -> bool:
    """Whether a CSV file is another tool's outbound export: its headers match at least one layout's signature."""
    return path.suffix.lower() == ".csv" and path.is_file() and bool(detect(headers_of(path)))


# --- columns and values ------------------------------------------------------------------

FLAGS = ("replied", "interested", "bounced", "unsubscribed", "meeting")
YES, NO = "yes", "no"
# UNVERIFIED for every vendor: a status value -> what it says about the person.
STATUS: dict[str, dict] = {}
for _words, _meaning in (
    (("interested", "positive", "meeting request", "hot"), {"replied": True, "interested": True}),
    (("meeting booked", "meeting scheduled", "booked meeting", "demoed"), {"replied": True, "interested": True, "meeting": True}),
    (("not interested", "negative", "wrong person", "not now"), {"replied": True, "interested": False}),
    (("replied", "completed with reply"), {"replied": True}),
    (("out of office", "auto reply", "automated reply"), {"replied": False, "auto_reply": True}),
    (("unsubscribed", "do not contact", "opted out"), {"unsubscribed": True, "replied": False}),
    (("bounced", "invalid", "bounce"), {"bounced": True}),
    (("contacted", "active", "in progress", "completed", "finished", "sent"), {"sent": True}),
    (("not yet contacted", "paused", "draft", "not started"), {"sent": False}),
):
    STATUS.update(dict.fromkeys(_words, _meaning))
# Account and contact columns the brain already knows are read through ingest's own synonyms.
EXTRA = {
    **{norm(name): ("account", field) for field in ("industry", "employees", "country", "revenue")
       for name in ingest.SYNONYMS["account"][field]},
    **{norm(name): ("contact", "title") for name in ingest.SYNONYMS["contact"]["title"]},
}


# Columns this version never uses, whatever the tool: replies are counted, not read.
NOT_READ = {norm(n): "reply text is not read in this version" for n in ("Reply Text", "Reply Body", "Reply Message")}


def flag(value) -> str | None:
    """yes, no, or None when Hunter cannot read it. An empty cell is no: the column exists and holds nothing."""
    text = str(value or "").strip()
    word = norm(text)
    if word in ("", "no", "false"):
        return NO
    if word in ("yes", "true"):
        return YES
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return YES if float(text) > 0 else NO
    return YES if ingest.parse_date(text) else None


def columns_of(fields: dict[str, list[str]], ignored: dict[str, str], headers: list[str]) -> dict:
    """Where each column goes: read into a field, read as a company or person detail, ignored with its reason,
    or unknown. An unknown column stays in the stored row as it was and is never a field or a pattern."""
    names = {norm(n): field for field, listed in fields.items() for n in listed}
    skip = {**NOT_READ, **{norm(n): why for n, why in ignored.items()}}
    out: dict = {"fields": {}, "extra": {}, "ignored": [], "unknown": []}
    for header in headers:
        if not header:
            continue
        key = norm(header)
        field = names.get(key)
        if field and field not in out["fields"]:
            out["fields"][field] = header
        elif field:
            out["ignored"].append({"column": header, "reason": f"another column already gives {field.replace('_', ' ')}"})
        elif key in skip:
            out["ignored"].append({"column": header, "reason": skip[key]})
        elif key in EXTRA and EXTRA[key] not in out["extra"].values():
            out["extra"][header] = EXTRA[key]
        else:
            out["unknown"].append(header)
    return out


def _cell(cols: dict, raw: dict, field: str) -> str | None:
    """The row's value for a field, trimmed; None when the file has no column for it."""
    header = cols["fields"].get(field)
    return None if header is None else str(raw.get(header) or "").strip()


def _extra(cols: dict, raw: dict) -> tuple[dict, str]:
    account, title = {}, ""
    for header, (kind, field) in cols["extra"].items():
        value = str(raw.get(header) or "").strip()
        if not value:
            continue
        if kind == "contact":
            title = value
        else:
            account[field] = ingest.parse_number(value) if field in ("employees", "revenue") else value
    return account, title


def read_outbound(cols: dict, raw: dict) -> dict:
    """One row of an outbound export, read.

    An explicit flag column wins over the status column, and each disagreement is counted. An auto-reply or an
    unsubscribe is never a reply, and interested and meeting count only for someone who replied. A status Hunter
    cannot read makes the row unreadable: it is stored and counted, and only its explicit bounce or unsubscribe is used.
    """
    get = lambda field: _cell(cols, raw, field)
    unread: list[list[str]] = []
    step = re.search(r"\d+", get("step") or "")
    sent_text = get("sent_date") or ""
    sent_date = ingest.parse_date(sent_text)
    if sent_text and not sent_date:
        unread.append(["sent date", sent_text])
    status = get("status") or ""
    meaning = STATUS.get(norm(status), {}) if status else {}
    unreadable = bool(status) and norm(status) not in STATUS
    if unreadable:
        unread.append(["status", status])
    values, disagree = {}, 0
    for name in FLAGS:
        text = get(name)
        if text is None:
            continue
        got = flag(text)
        if got is None:
            unread.append([name, text])
            continue
        values[name] = got == YES
        if name in meaning and meaning[name] != values[name]:
            disagree += 1
    for name in FLAGS:
        if name not in values and name in meaning:
            values[name] = meaning[name]
    auto = bool(meaning.get("auto_reply"))
    replied = values.get("replied", False) and not auto and not values.get("unsubscribed", False)
    bounced, unsubscribed = values.get("bounced", False), values.get("unsubscribed", False)
    if replied or bounced or unsubscribed or auto:
        sent = True
    elif "sent" in meaning:
        sent = meaning["sent"]
    elif sent_date:
        sent = True
    else:  # no status and no send date: Hunter cannot tell, so the row is not counted as sent
        sent = False if "sent_date" in cols["fields"] else None
    account, title = _extra(cols, raw)
    return {
        "email": (get("email") or "").lower(), "first_name": get("first_name") or "", "last_name": get("last_name") or "",
        "company": get("company") or "", "domain": get("domain") or "", "campaign": get("campaign") or "",
        "step": int(step.group()) if step else None, "template": get("template") or "", "sent_date": sent_date,
        "sent": sent, "replied": replied, "interested": replied and values.get("interested", False),
        "meeting": replied and values.get("meeting", False), "bounced": bounced, "unsubscribed": unsubscribed,
        "auto_reply": auto, "unreadable": unreadable, "unread": unread, "disagree": disagree,
        "account": account, "title": title,
    }


def combine(reads: list[dict]) -> dict:
    """One person in one campaign, from every row read for them, so a file with a row per step and a file with a
    row per person give the same answer. An unreadable row counts only for its bounce or unsubscribe."""
    usable = [r for r in reads if not r["unreadable"]]
    sent_rows = [r for r in usable if r["sent"]]
    unsubscribed = any(r["unsubscribed"] for r in reads)
    replied_rows = [r for r in usable if r["replied"]] if not unsubscribed else []
    steps = [r["step"] for r in sent_rows if r["step"] is not None]
    dates = sorted(r["sent_date"] for r in sent_rows if r["sent_date"])
    first = min(sent_rows, key=lambda r: (r["step"] is None, r["step"] or 0), default={})
    return {
        "sent": bool(sent_rows), "replied": bool(replied_rows),
        "interested": any(r["interested"] for r in replied_rows), "meeting": any(r["meeting"] for r in replied_rows),
        "bounced": any(r["bounced"] for r in reads), "unsubscribed": unsubscribed,
        "auto_reply": any(r["auto_reply"] for r in usable), "unreadable": not usable,
        "steps_sent": max(steps) if steps else None,
        "reply_step": min((r["step"] for r in replied_rows if r["step"] is not None), default=None),
        "template": first.get("template") or "", "first_sent": dates[0] if dates else None,
        "last_sent": dates[-1] if dates else None,
    }