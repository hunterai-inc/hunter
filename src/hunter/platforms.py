"""Other tools' exports: past outbound results and inbound leads, read from CSV files the owner downloaded.

A layout is one tool's column names and a signature that recognises its export. Every vendor column
name and status value here is UNVERIFIED: the research confirmed what each tool's API returns, not
the headers of its CSV export. A column, status or outcome Hunter does not know is reported, never
guessed. Imported history keeps its source and is never added to Hunter's own sends.
Nothing here calls a model or the network.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, timedelta
from pathlib import Path

from . import ingest
from .store import log

KINDS = ("outbound", "inbound")
TOOLS = ("instantly", "smartlead", "lemlist", "apollo", "hubspot")
LAYOUT_NAMES = (*TOOLS, "generic")
TOOL_NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "apollo": "Apollo",
              "hubspot": "HubSpot sequences", "generic": "another tool", "inbound": "inbound leads"}
UNNAMED = "unnamed"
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
STOPS = ("bounced", "unsubscribed")  # whenever Hunter is not sure, cold email waits: any column showing one counts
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
# fix-brain (outreach audit I3): a status outside the list above that reads as any kind of stop is a stop, so cold
# email waits. Matched as words inside the status, after norm (lower case, _ and - read as a space). Bounce first.
BOUNCE_WORDS = re.compile(r"bounc|undeliver|invalid|deliver(y|ed)? fail|fail(ed)? deliver|not deliver|mailbox (full|unavailable)"
                          r"|no such (user|mailbox|address)")
OPT_OUT_WORDS = re.compile(r"unsub|opt(ed|s)? ?out|do ?not (email|e mail|contact|mail|send|call|message)|don ?t (email|contact)"
                           r"|\bdnc\b|spam|complain|abuse|block|blacklist|suppress|remove(d)? (me|from)|gdpr|stop (email|mail|contact)")


def stop_meaning(status) -> dict:
    """What a status Hunter has no entry for says about a stop: a bounce, an opt-out, or nothing ({})."""
    word = norm(status)
    if BOUNCE_WORDS.search(word):
        return {"bounced": True}
    if OPT_OUT_WORDS.search(word):
        return {"unsubscribed": True, "replied": False}
    return {}
# Account and contact columns the brain already knows are read through ingest's own synonyms.
EXTRA = {
    **{norm(name): ("account", field) for field in ("industry", "employees", "country", "revenue")
       for name in ingest.SYNONYMS["account"][field]},
    **{norm(name): ("contact", "title") for name in ingest.SYNONYMS["contact"]["title"]},
}


# Columns this version never uses, whatever the tool: replies are counted, not read.
REPLY_TEXT = "reply text is not read in this version"


def not_read(header: str) -> bool:
    """Whether a column may hold reply text: its name, camelCase split, says reply with text, body, message or
    content, or says last reply. Such a column is never read or stored, whatever the tool calls it."""
    words = norm(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(header or ""))).split()
    return ("reply" in words and bool({"text", "body", "message", "content"} & set(words))) or "last reply" in " ".join(words)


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


def stop_flag(value) -> str:
    """A bounce or unsubscribe cell: no only when it is empty or says no, false or 0; any other value is yes."""
    got = flag(value)
    return NO if got == NO else YES


def columns_of(fields: dict[str, list[str]], ignored: dict[str, str], headers: list[str]) -> dict:
    """Where each column goes: read into a field, read as a company or person detail, ignored with its reason,
    or unknown. An unknown column keeps only its name in the stored row, and is never a field or a pattern."""
    names = {norm(n): field for field, listed in fields.items() for n in listed}
    skip = {norm(n): why for n, why in ignored.items()}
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
        elif not_read(header):
            out["ignored"].append({"column": header, "reason": REPLY_TEXT})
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

    An explicit flag column wins over the status column, and each disagreement is counted, except for a stop: a
    bounce or unsubscribe shown in either the flag or the status counts, and a stop cell holding anything but an
    empty value, no, false or 0 is a stop, as written ("Y", a date). An auto-reply or an unsubscribe is never a reply,
    and interested and meeting count only for someone who replied. A status Hunter cannot read makes the row
    unreadable: it is stored and counted, and only its bounce or unsubscribe is used.
    """
    def get(field):
        return _cell(cols, raw, field)

    unread: list[list[str]] = []
    step = re.search(r"\d+", get("step") or "")
    sent_text = get("sent_date") or ""
    sent_date = ingest.parse_date(sent_text)
    if sent_text and not sent_date:
        unread.append(["sent date", sent_text])
    status = get("status") or ""
    meaning = (STATUS.get(norm(status)) or stop_meaning(status)) if status else {}
    unreadable = bool(status) and not meaning
    if unreadable:
        unread.append(["status", status])
    values, disagree = {}, 0
    for name in FLAGS:
        text = get(name)
        if text is None:
            continue
        got = flag(text)
        if got is None:
            unread.append([name, text])  # reported as written; a stop column's value still counts as a stop below
            if name not in STOPS:
                continue
            got = stop_flag(text)
        values[name] = got == YES
        if name in meaning and meaning[name] != values[name]:
            disagree += 1
    for name in FLAGS:
        if name not in values and name in meaning:
            values[name] = meaning[name]
        elif name in STOPS and meaning.get(name):  # a stop is the flag OR the status: never lost to an empty cell
            values[name] = True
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


# --- outbound history -------------------------------------------------------------------


def _rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle, dialect=ingest.csv_dialect(path))
        rows = [{k: v or "" for k, v in raw.items() if k is not None} for raw in reader]
        return list(reader.fieldnames or []), rows


def _layout(path: Path, headers: list[str], named: str | None) -> str:
    """The layout named, else the one whose signature matches, else generic. Two matches import nothing."""
    if named:
        if named not in LAYOUT_NAMES:
            raise ValueError(f"'{named}' is not a layout. Use one of: {', '.join(LAYOUT_NAMES)}.")
        return named
    found = detect(headers)
    if len(found) > 1:
        raise ValueError(f"{path.name} matches two layouts, {' and '.join(TOOL_NAMES[f] for f in found)}, so nothing "
                         "was imported. Ask which tool it came from, and import it again with layout.")
    return found[0] if found else "generic"


def stored_payload(read: dict, cols: dict, **extra) -> dict:
    """What an imported row keeps: the values Hunter read, and only the names of the columns it did not read.

    Never a column's raw cells, so a reply, a phone number or a free-text answer under any column name is not
    stored. The values Hunter could not read are reported in the import's result and not stored either.
    """
    return {**extra, "read": {k: v for k, v in read.items() if k != "unread"}, "unknown_columns": list(cols["unknown"])}


def _counted(values: list[list[str]]) -> dict[str, dict[str, int]]:
    """Unreadable values, by what they were meant to be and as written: {"status": {"Pending Review": 8}}."""
    out: dict[str, dict[str, int]] = {}
    for what, value in values:
        out.setdefault(what, {}).setdefault(value, 0)
        out[what][value] += 1
    return out


def _latest(reads: list[dict], field: str) -> str:
    return next((r[field] for r in reversed(reads) if r.get(field)), "")


def _person(con, source: str, src_id: int, email: str, reads: list[dict]) -> tuple[int, int | None]:
    """The contact (known by its email, as Hunter's own sends are) and its account."""
    domain = _latest(reads, "domain") or email.rpartition("@")[2]
    account_props: dict = {}
    for r in reads:
        account_props.update(r.get("account") or {})
    account = ingest.resolve_account(con, src_id, source, _latest(reads, "company") or None, domain, props=account_props)
    name = " ".join(filter(None, [_latest(reads, "first_name"), _latest(reads, "last_name")]))
    known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
    contact = ingest.upsert_object(con, "contact", email, (known["name"] if known and known["name"] != email else None) or name or email,
                                   {"email": email, "title": _latest(reads, "title")}, src_id)
    if account:
        ingest.add_link(con, "contact_account", contact, account, src_id)
    return contact, account


def stored(con, source: str, campaign: str, email: str) -> list[tuple[int, dict]]:
    """Every stored row for one person in one campaign of one tool: (source record id, payload), oldest first."""
    prefix = f"{campaign}:{email}:"
    return [(r["id"], json.loads(r["payload"])) for r in con.execute(
        "SELECT id, payload FROM source_record WHERE source=? AND kind='outbound' AND substr(source_id, 1, ?)=? ORDER BY id",
        (source, len(prefix), prefix))]


def rebuild(con, source: str, campaign: str, email: str) -> None:
    """One person's deal for one campaign, built from every stored row with its key, as sellbird.py builds Hunter's own.

    A bounced address was never reached, and a person never sent to was never contacted: neither is a deal.
    """
    rows = stored(con, source, campaign, email)
    reads = [payload["read"] for _, payload in rows]
    person = combine(reads)
    key = f"{source}:{campaign}:{email}"
    if person["bounced"] or not person["sent"]:
        ingest.remove_object(con, "deal", key)
        return
    src_id = rows[-1][0]
    contact, account = _person(con, source, src_id, email, reads)
    name = " ".join(filter(None, [_latest(reads, "first_name"), _latest(reads, "last_name")])) or email
    where = _latest(reads, "company") or ingest.norm_domain(_latest(reads, "domain")) or "an unnamed company"
    campaign_name = _latest(reads, "campaign") or UNNAMED
    replied = person["replied"]
    props = {
        "origin": "outbound", "sender": source, "campaign": campaign_name, "template": person["template"],
        "replied": YES if replied else NO, "meeting": (YES if person["meeting"] else NO) if replied else None,
        "outcome": "open" if replied else "none", "interested": YES if person["interested"] else NO,
        "unsubscribed": YES if person["unsubscribed"] else NO, "reply_step": person["reply_step"],
        "steps_sent": person["steps_sent"], "first_sent": person["first_sent"],
    }
    deal = ingest.upsert_object(con, "deal", key, f"{name} at {where} ({campaign_name}, {TOOL_NAMES[source]})", props, src_id)
    if not replied:  # an import never clears a property, so a reply that no longer counts is cleared here
        ingest.clear_props(con, "deal", key, ("meeting", "reply_step"))
    if account:
        ingest.add_link(con, "deal_account", deal, account, src_id)
    ingest.add_link(con, "deal_contact", deal, contact, src_id)


def _emailed_by_hunter(con, emails: set[str]) -> int:
    """How many of these people Hunter's own outreach also emailed: they have a deal from its records."""
    return sum(bool(con.execute(
        "SELECT 1 FROM link l JOIN object d ON d.id=l.from_id JOIN object c ON c.id=l.to_id WHERE l.type='deal_contact'"
        " AND c.type='contact' AND c.key=? AND d.key LIKE 'sellbird:%' LIMIT 1", (email,)).fetchone()) for email in emails)


def import_outbound(con, path: str | Path, layout: str | None = None) -> dict:
    """Import one export of another tool's outbound results. Safe to repeat: a row known by its tool, campaign,
    email and step changes nothing when it has not changed, whatever the file is called. All or nothing."""
    path = Path(path)
    headers, raws = _rows(path)
    name = _layout(path, headers, layout)
    spec = LAYOUTS[name]
    cols = columns_of(spec["columns"], spec["ignored"], headers)
    if "email" not in cols["fields"]:
        raise ValueError(f"{path.name} has no email column for {TOOL_NAMES[name] if name != 'generic' else 'the generic layout'} "
                         f"({', '.join(spec['columns']['email'])}), so nothing was imported. Its columns are: "
                         f"{', '.join(h for h in headers if h)}.")
    counts = {"rows": len(raws), "skipped_no_email": 0, "merged_rows": 0, "new_or_changed": 0}
    merged: dict[tuple, tuple[dict, dict]] = {}
    for raw in raws:
        row = read_outbound(cols, raw)
        if "@" not in row["email"]:
            counts["skipped_no_email"] += 1
            continue
        ident = (ingest.slug(row["campaign"]) or UNNAMED, row["email"], row["step"])
        if ident in merged:  # the same row twice in one file: the later values fill in the earlier ones
            counts["merged_rows"] += 1
            raw = {**merged[ident][0], **{k: v for k, v in raw.items() if str(v).strip()}}
            row = read_outbound(cols, raw)
        merged[ident] = (raw, row)
    people: dict[tuple, list[dict]] = {}
    for (campaign, email, _), (_, row) in merged.items():
        people.setdefault((campaign, email), []).append(row)
    with ingest.all_or_nothing(con):
        changed = set()
        for (campaign, email, step), (raw, row) in merged.items():
            _, new = ingest.put_source(con, name, "outbound", f"{campaign}:{email}:{'' if step is None else step}",
                                       stored_payload(row, cols, layout=name), source_ts=row["sent_date"])
            if new:
                counts["new_or_changed"] += 1
                changed.add((campaign, email))
        for campaign, email in sorted(changed):
            rebuild(con, name, campaign, email)
        summary = [combine(reads) for reads in people.values()]
        reads = [row for _, row in merged.values()]
        counts["do_not_contact_added"] = _stops(con, name, reads)
        counts.update(
            people=len({email for _, email in people}), campaigns=len({campaign for campaign, _ in people}),
            sent=sum(p["sent"] for p in summary), replied=sum(p["replied"] for p in summary),
            interested=sum(p["interested"] for p in summary), meetings=sum(p["meeting"] for p in summary),
            bounced=sum(p["bounced"] for p in summary), unsubscribed=sum(p["unsubscribed"] for p in summary),
            auto_replies=sum(p["auto_reply"] for p in summary), disagreements=sum(r["disagree"] for r in reads),
            not_sent=sum(not p["sent"] and not p["unreadable"] for p in summary),
            unreadable_rows=sum(r["unreadable"] for r in reads),
        )
        if counts["new_or_changed"] or counts["do_not_contact_added"]:
            log(con, "platform_import", "hunter", kind="outbound", layout=name, **counts)
    result = {"file": path.name, "kind": "outbound", "layout": name, **counts,
              "unreadable": _counted([u for r in reads for u in r["unread"]]),
              "columns": {"read": list(cols["fields"].values()) + list(cols["extra"]), "ignored": cols["ignored"],
                          "unknown": cols["unknown"]},
              "also_emailed_by_hunter": _emailed_by_hunter(con, {email for _, email in people})}
    notes = []
    if "replied" not in cols["fields"] and "status" not in cols["fields"]:
        notes.append("This file has no reply or status column, so its rows count as sends only.")
    if "campaign" not in cols["fields"]:
        notes.append(f"This file has no campaign column, so its rows are under the campaign '{UNNAMED}'. Two such files "
                     "are merged person by person.")
    if notes:
        result["notes"] = notes
    return result


# --- inbound leads ------------------------------------------------------------------------

MEANINGS = ("booked a meeting", "nothing decided", "no meeting", "won", "lost")
OUTCOMES = {
    **dict.fromkeys(("meeting booked", "demo booked", "meeting held", "demo held", "no show"), "booked a meeting"),
    **dict.fromkeys(("qualified", "sales accepted", "new", "open", "in progress", "working"), "nothing decided"),
    **dict.fromkeys(("disqualified", "not a fit", "no response", "spam", "junk"), "no meeting"),
    **dict.fromkeys(("won", "closed won", "customer", "paid"), "won"),
    **dict.fromkeys(("lost", "closed lost", "churned"), "lost"),
}
DOUBLE_COUNT = ("{n} of these companies already have deals from another source, such as a CRM export. When you ask "
                "who buys, those may be counted twice: one deal in two sources is two deals.")


def _mapping(outcomes: dict | None) -> dict[str, str]:
    """The owner's meanings for outcome values Hunter could not read, onto the fixed meanings only."""
    out = {}
    for value, meaning in (outcomes or {}).items():
        if norm(meaning) not in MEANINGS:
            raise ValueError(f"'{meaning}' is not a meaning Hunter reads. Use one of: {', '.join(MEANINGS)}.")
        out[norm(value)] = norm(meaning)
    return out


def read_inbound(cols: dict, raw: dict, mapping: dict[str, str]) -> dict:
    """One inbound lead, read. An explicit meeting or won column wins over the outcome. A won lead does not
    imply a meeting: self-serve signups can buy without one."""
    get = lambda field: _cell(cols, raw, field) or ""
    unread: list[list[str]] = []
    date_text = get("date")
    date = ingest.parse_date(date_text)
    if date_text and not date:
        unread.append(["date", date_text])
    outcome = get("outcome")
    meaning = (mapping.get(norm(outcome)) or OUTCOMES.get(norm(outcome))) if outcome else None
    if outcome and not meaning:
        unread.append(["outcome", outcome])
    meeting = {"booked a meeting": YES, "no meeting": NO}.get(meaning)
    result = {"won": "won", "lost": "lost"}.get(meaning, "open" if meaning else None)
    for field in ("meeting", "won"):
        text = _cell(cols, raw, field)
        if text is None or not text.strip():
            continue
        got = flag(text)
        if got is None:
            unread.append([field, text])
        elif field == "meeting":
            meeting = got
        elif got == YES:
            result = "won"
    name = get("name") or " ".join(filter(None, [get("first_name"), get("last_name")]))
    account, title = _extra(cols, raw)
    return {"date": date, "email": get("email").lower() if "@" in get("email") else "", "domain": ingest.norm_domain(get("domain")),
            "company": get("company"), "name": name, "title": get("title") or title, "channel": get("channel"),
            "meeting": meeting, "outcome": result, "account": account, "unread": unread}


def _inbound_deal(con, ident: str, src_id: int, lead: dict) -> None:
    """The lead as a deal with origin inbound, and its company and person."""
    domain = lead["domain"] or lead["email"].rpartition("@")[2]
    account = ingest.resolve_account(con, src_id, "inbound", lead["company"] or None, domain, props=lead["account"])
    who = lead["name"] or lead["email"] or lead["company"] or lead["domain"]
    where = lead["company"] or lead["domain"] or "an unnamed company"
    channel = lead["channel"]
    props = {"origin": "inbound", "channel": channel, "create_date": lead["date"], "meeting": lead["meeting"],
             "outcome": lead["outcome"]}
    deal = ingest.upsert_object(con, "deal", f"inbound:{ident}", f"{who} at {where} (inbound{', ' + channel if channel else ''})",
                                props, src_id)
    # an import never clears a property, so an outcome or meeting the new reading no longer gives is cleared here
    ingest.clear_props(con, "deal", f"inbound:{ident}", [k for k in ("outcome", "meeting") if lead[k] is None])
    if account:
        ingest.add_link(con, "deal_account", deal, account, src_id)
    if lead["email"]:
        known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (lead["email"],)).fetchone()
        kept = known["name"] if known and known["name"] != lead["email"] else None  # an existing contact keeps its name
        contact = ingest.upsert_object(con, "contact", lead["email"], kept or lead["name"] or lead["email"],
                                       {"email": lead["email"], "title": lead["title"]}, src_id)
        ingest.add_link(con, "deal_contact", deal, contact, src_id)
        if account:
            ingest.add_link(con, "contact_account", contact, account, src_id)


def import_inbound(con, path: str | Path, outcomes: dict | None = None) -> dict:
    """Import one file of inbound leads: form fills, demo requests, signups. Each lead becomes a deal with origin
    inbound, known by its email (or domain, or company) and date. Safe to repeat. All or nothing.

    outcomes maps values Hunter could not read onto its fixed meanings, such as {"pending review": "nothing decided"}.
    """
    path = Path(path)
    mapping = _mapping(outcomes)
    headers, raws = _rows(path)
    cols = columns_of(INBOUND, {}, headers)
    missing = [what for what, fields in (("a date", ("date",)), ("an email, website or company", ("email", "domain", "company")))
               if not any(f in cols["fields"] for f in fields)]
    if missing:
        raise ValueError(f"{path.name} has no column for {' or '.join(missing)}, so nothing was imported. Its columns are: "
                         f"{', '.join(h for h in headers if h)}.")
    counts = {"rows": len(raws), "skipped": 0, "merged_rows": 0, "new_or_changed": 0}
    merged: dict[str, tuple[dict, dict]] = {}
    for raw in raws:
        lead = read_inbound(cols, raw, mapping)
        key = lead["email"] or lead["domain"] or ingest.norm_name(lead["company"])
        if not lead["date"] or not key:
            counts["skipped"] += 1
            continue
        ident = f"{key}:{lead['date']}"
        if ident in merged:
            counts["merged_rows"] += 1
            raw = {**merged[ident][0], **{k: v for k, v in raw.items() if str(v).strip()}}
            lead = read_inbound(cols, raw, mapping)
        merged[ident] = (raw, lead)
    elsewhere = set()
    with ingest.all_or_nothing(con):
        for ident, (raw, lead) in merged.items():
            src_id, new = ingest.put_source(con, "inbound", "inbound", ident, stored_payload(lead, cols), source_ts=lead["date"])
            if new:
                _inbound_deal(con, ident, src_id, lead)
            counts["new_or_changed"] += new
            other = con.execute(  # the lead's company already has a deal from another source
                "SELECT l.to_id FROM object i JOIN link l ON l.from_id=i.id AND l.type='deal_account' JOIN link m ON "
                "m.to_id=l.to_id AND m.type='deal_account' JOIN object d ON d.id=m.from_id WHERE i.type='deal' AND "
                "i.key=? AND d.key NOT LIKE 'inbound:%' LIMIT 1", (f"inbound:{ident}",)).fetchone()
            if other:
                elsewhere.add(other[0])
        leads = [lead for _, lead in merged.values()]
        channels: dict[str, int] = {}
        for lead in leads:
            channels[lead["channel"] or "none given"] = channels.get(lead["channel"] or "none given", 0) + 1
        counts.update(leads=len(leads), meetings=sum(l["meeting"] == YES for l in leads),
                      won=sum(l["outcome"] == "won" for l in leads), lost=sum(l["outcome"] == "lost" for l in leads),
                      also_deals_elsewhere=len(elsewhere))
        if counts["new_or_changed"]:
            log(con, "platform_import", "hunter", kind="inbound", layout="inbound", **counts)
    result = {"file": path.name, "kind": "inbound", "layout": "inbound", **counts, "channels": channels,
              "unreadable": _counted([u for _, lead in merged.values() for u in lead["unread"]]),
              "columns": {"read": list(cols["fields"].values()) + list(cols["extra"]), "ignored": cols["ignored"],
                          "unknown": cols["unknown"]}}
    if elsewhere:
        result["warning"] = DOUBLE_COUNT.format(n=len(elsewhere))
    if result["unreadable"].get("outcome"):
        result["next"] = ("Ask the owner what each unreadable outcome means, then import the file again with outcomes, "
                          f"for example {{\"pending review\": \"nothing decided\"}}. Meanings: {', '.join(MEANINGS)}.")
    return result


# --- stops, history and exports: what outreach and the other modules read ------------------


def _stops(con, source: str, reads: list[dict]) -> int:
    """Put each address that unsubscribed or opted out in an import on do-not-contact, for good. Logged once per
    address, ever, however often the file is imported. Hunter's own sends honour it at check 2. A cell holding
    several addresses, separated by commas or semicolons, stops each of them."""
    added = 0

    def each(flag: str) -> list[str]:  # a cell holding several addresses, split on , or ;, stops each one
        return sorted({part.strip() for r in reads if r[flag] for part in re.split(r"[,;]", r["email"]) if "@" in part})

    for email in each("unsubscribed"):
        if not con.execute("SELECT 1 FROM event WHERE type='do_not_contact_added' AND json_extract(payload, '$.value')=?",
                           (email,)).fetchone():
            log(con, "do_not_contact_added", "hunter", value=email, kind="address", source=source, reason="opted_out")
            added += 1
    for email in each("bounced"):  # a bounce stays a stop until the owner clears it
        if not con.execute("SELECT 1 FROM event WHERE type='address_bounced' AND json_extract(payload, '$.value')=?",
                           (email,)).fetchone():
            log(con, "address_bounced", "hunter", value=email, kind="address", source=source)
    return added


def blocked(con) -> dict[str, dict]:
    """Addresses other tools' exports stopped: {address: {"reason": "opted_out" or "bounced", "source": tool}}.

    An opt-out comes from a do_not_contact_added event; a bounce from an address_bounced event, logged the first
    time any import shows it. Neither lifts when a later import no longer shows it. An opt-out wins over a bounce.
    """
    out: dict[str, dict] = {}
    for r in con.execute("SELECT payload FROM event WHERE type='do_not_contact_added' ORDER BY id"):
        p = json.loads(r["payload"])
        out.setdefault(p["value"], {"reason": "opted_out", "source": p["source"]})
    for r in con.execute("SELECT payload FROM event WHERE type='address_bounced' ORDER BY id"):
        p = json.loads(r["payload"])
        out.setdefault(p["value"], {"reason": "bounced", "source": p["source"]})
    return out


def why(entry: dict) -> str:
    """A stop in words, for check 2 and the previews."""
    tool = TOOL_NAMES.get(entry["source"], entry["source"])
    return f"opted out in {tool}'s results" if entry["reason"] == "opted_out" else f"bounced in {tool}'s results"


def exported(con) -> dict[str, list[dict]]:
    """Every address Hunter exported to another tool: {email: [{tool, plan, version, arm, day}]}."""
    out: dict[str, list[dict]] = {}
    voided = {json.loads(r["payload"]).get("preview_id") for r in con.execute(
        "SELECT payload FROM event WHERE type='campaign_export_failed'")}  # the log is append-only: a failure voids
    for r in con.execute("SELECT ts, payload FROM event WHERE type='campaign_exported' ORDER BY id"):
        p = json.loads(r["payload"])
        if p.get("preview_id") in voided:
            continue
        for lead in p["leads"]:
            out.setdefault(str(lead["email"]).strip().lower(), []).append({"tool": p["layout"], "plan": p["plan"], "version": p["version"],
                                                      "arm": lead["arm"], "day": r["ts"][:10]})
    return out


def _day_before(day: str) -> str:
    """The export day is UTC, a results CSV's send dates are the owner's local day, and zones span about a day."""
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def history(con) -> list[dict]:
    """Imported touches, one row per person per campaign per tool. Never Hunter's own sends, which stay in the
    outreach_sent events. via_export names the plan and arm when Hunter exported the person to that tool and a
    send date in the results is on or after the day before the export's UTC day (send dates are the owner's local day); the send still counts as that tool's, not Hunter's."""
    sent_to = exported(con)
    groups: dict[tuple, list[dict]] = {}
    for r in con.execute("SELECT source, source_id, payload FROM source_record WHERE kind='outbound' ORDER BY id"):
        campaign, rest = r["source_id"].split(":", 1)
        groups.setdefault((r["source"], campaign, rest.rsplit(":", 1)[0]), []).append(json.loads(r["payload"])["read"])
    out = []
    for (source, campaign, email), reads in sorted(groups.items()):
        p = combine(reads)
        link = next((e for e in sent_to.get(email, []) if e["tool"] == source and p["last_sent"]
                     and p["last_sent"] >= _day_before(e["day"])), None)
        out.append({"source": source, "campaign": _latest(reads, "campaign") or UNNAMED, "email": email,
                    **{k: p[k] for k in ("sent", "replied", "interested", "meeting", "bounced", "unsubscribed",
                                         "steps_sent", "template", "first_sent", "last_sent")},
                    "via_export": {k: link[k] for k in ("tool", "plan", "version", "arm")} if link else None})
    return out


def contacted(con) -> dict[str, list[dict]]:
    """Who another tool emailed, by address: [{tool, campaign, first_sent, replied}], for 'also contacted by'."""
    out: dict[str, list[dict]] = {}
    for h in history(con):
        if h["sent"]:
            out.setdefault(h["email"], []).append({"tool": TOOL_NAMES[h["source"]], "campaign": h["campaign"],
                                                   "first_sent": h["first_sent"], "replied": h["replied"]})
    return out


def import_path(con, path: str | Path, kind: str | None = None, layout: str | None = None,
                outcomes: dict | None = None) -> dict:
    """One CSV of another tool's results (kind outbound, or recognised by its headers) or of inbound leads (kind
    inbound), in the shape ingest.import_path returns."""
    path = Path(path)
    if kind not in (None, *KINDS):
        raise ValueError("layout and outcomes go with kind outbound or inbound.")
    if not path.is_file() or path.suffix.lower() != ".csv":
        raise ValueError("Give one .csv file with kind outbound or inbound. In a folder, other tools' exports are "
                         "recognised by their columns.")
    if kind == "inbound" or (kind is None and outcomes):
        if layout:
            raise ValueError("layout goes with kind outbound. Inbound leads have one layout, Hunter's own.")
        result = import_inbound(con, path, outcomes)
    else:
        if outcomes:
            raise ValueError("outcomes go with kind inbound.")
        result = import_outbound(con, path, layout)
    return {"imported": [result], "not_imported": [], "conversations": None}
