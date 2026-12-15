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
