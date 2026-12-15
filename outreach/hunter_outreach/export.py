"""Exporting an approved plan's leads and emails as a file another outbound tool can upload.

Hunter sends nothing through that tool and nothing to the people it exports. The preview binds every lead
and every word; the run writes the files, then cancels those drafts in Hunter's own outbox, all of them or
none. Once the other tool sends, its own sending rules apply, not Hunter's six send checks. Every upload
column name and the variable syntax below are UNVERIFIED for each vendor: they are checked against a
real upload in the trial.
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

from hunter import checks, ingest, platforms, store

from . import batch, people, plan, sb, sendcheck, settings

LAYOUTS = ("instantly", "smartlead", "lemlist", "generic")
NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "generic": "the generic layout"}
STEPS = (1, 2, 3)
FORMULA = ("=", "+", "-", "@")  # a spreadsheet may run a cell that starts with one of these as a formula
VENDOR = {"subject": "hunter_subject_{}", "body": "hunter_body_{}", "day": None, "tracking": ("hunter_plan", "hunter_arm")}
UPLOAD = {  # UNVERIFIED for all three vendors
    "instantly": {"lead": ("email", "first_name", "last_name", "company_name", "website"), **VENDOR},
    "smartlead": {"lead": ("email", "first_name", "last_name", "company_name", "website"), **VENDOR},
    "lemlist": {"lead": ("email", "firstName", "lastName", "companyName", "companyDomain"), **VENDOR},
    "generic": {"lead": ("email", "first_name", "last_name", "company", "domain"), "subject": "step_{}_subject",
                "body": "step_{}_body", "day": "step_{}_day", "tracking": ("plan", "arm")},
}
CHANGED = "Something changed after this export was shown: a lead, an email, the plan or the folder. Preview it again."


# --- who goes in -------------------------------------------------------------------------


def _version(con, plan_id) -> dict:
    v = plan.current(con)
    if not v:
        raise ValueError("There is no approved plan to export. Approve one with save_plan first.")
    if str(plan_id).strip() != str(v["plan"]):
        raise ValueError(f"Plan {plan_id} is not the approved plan. The approved plan is plan {v['plan']}.")
    return v


def _cells(lead: dict) -> list[str]:
    return [lead["email"], lead["first_name"], lead["last_name"], lead["company"], lead["domain"],
            *[part for e in lead["emails"] for part in (e["subject"], e["body"])]]


def _address_ok(con, person: dict) -> str:
    """The same rule as check 2: Hunter's latest find of this person says the address may be emailed."""
    found = con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.prospect')=?"
                        " ORDER BY id DESC LIMIT 1", (person["id"],)).fetchone()
    if not found:
        return "Hunter has no record of finding this person"
    latest = json.loads(found["payload"])
    if not latest.get("sendable"):
        return latest.get("reason") or "the address is not safe to email"
    ok, why = people.address_ok(person["email"], person["email_status"], latest.get("source"))
    return "" if ok else why


def _why_not(con, s: dict, lead: dict, person: dict, stops: dict, include: set[str]) -> str:
    """Why a lead stays out of the file, or "" when it may go in. Nothing is changed to make it fit."""
    email = lead["email"]
    if sorted(e["step"] for e in lead["emails"]) != list(STEPS):
        return "it does not have all three drafts waiting"
    verdict, reason = checks.gate(con, person.get("company_id") or "")
    if verdict != "send":
        return f"its company does not pass the fit checks now ({reason})"
    if person.get("status") in sendcheck.STOPPED or person.get("status") == "accepted_offer":
        return f"the person's status in Hunter's records is {str(person['status']).replace('_', ' ')}"
    if person.get("email_status") == "invalid":
        return "the address bounced when Hunter emailed it"
    unsafe = _address_ok(con, person)
    if unsafe:
        return unsafe
    if sb.do_not_contact_match(email, s["do_not_contact"]):
        return "the address is on your do-not-contact list"
    if sb.do_not_contact_match(email, stops["suppressed"]):
        return "the address is on do-not-contact in the outreach records"
    stopped = sendcheck.stop_reason(con, email)
    if stopped:
        return stopped[0].lower() + stopped[1:]
    if person["id"] in stops["emailed"]:
        return "Hunter already emailed this person"
    replied = stops["replied"].get(email)
    if replied and email not in include:
        return (f"they replied in {platforms.TOOL_NAMES[replied['source']]}'s results ({replied['campaign']}); name them "
                "in include to export them anyway")
    if any(s["opt_out_line"] not in e["body"] or s["postal_address"] not in e["body"] for e in lead["emails"]):
        return "its emails lack the opt-out line or postal address now in your settings; draft them again"
    if any(str(c).lstrip().startswith(FORMULA) for c in _cells(lead)):
        return "a field starts with =, +, - or @, which a spreadsheet may run as a formula; Hunter does not change approved text"
    if any("{{" in str(c) or "}}" in str(c) for c in _cells(lead)):
        return "its text contains {{ or }}, which the other tool would read as a variable"
    return ""


def select(con, v: dict, include=()) -> tuple[list[dict], list[dict]]:
    """(leads ready to export, people left out with the reason). A lead is one person's three drafts, waiting for
    approval, on a live arm of this plan version."""
    s = settings.current(con)
    version = f"{v['plan']}.{v['version']}"
    drafted, live = plan.drafted_arms(con), {a["id"]: a for a in plan.live(con, v)}
    rows = sb.rows("SELECT * FROM outbox WHERE campaign_id LIKE 'hunter:%' ORDER BY campaign_id, step")
    waiting: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        mark = drafted.get(f"outbox:{r['id']}") or {}
        if r["status"] == "pending_review" and mark.get("plan_version") == version and mark.get("arm") in live:
            waiting[r["campaign_id"]].append({**r, "arm": mark["arm"]})
    persons = {p["id"]: p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, p.email, p.email_status, p.status, p.company_id, c.name AS company, "
        "c.domain FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    stops = {"suppressed": [r["value"] for r in sb.rows("SELECT value FROM suppressions")],
             "emailed": {r["prospect_id"] for r in rows if r["status"] in ("approved", "sending", "sent", "failed")},
             "replied": {h["email"]: h for h in platforms.history(con) if h["replied"]}}
    named = {str(e).strip().lower() for e in include or ()}
    leads, left = [], []
    for campaign, items in sorted(waiting.items()):
        person = persons.get(items[0]["prospect_id"], {"id": items[0]["prospect_id"]})
        email = str(items[0]["to_email"]).strip().lower()
        lead = {"prospect": person["id"], "email": email, "first_name": person.get("first_name") or "",
                "last_name": person.get("last_name") or "", "company": person.get("company") or "",
                "domain": ingest.norm_domain(person.get("domain")) or "", "arm": items[0]["arm"],
                "arm_name": plan.arm_name(v, live[items[0]["arm"]]), "items": [r["id"] for r in items],
                "fingerprints": [batch.fingerprint(r) for r in items],
                "emails": [{"step": r["step"], "subject": r["subject"], "body": r["body"]} for r in items]}
        why = _why_not(con, s, lead, person, stops, named)
        if why:
            left.append({"to": email, "company": lead["company"], "reason": why})
        else:
            leads.append(lead)
    return leads, left


# --- the files ----------------------------------------------------------------------------


def headers(layout: str) -> list[str]:
    u = UPLOAD[layout]
    if u["day"]:
        steps = [u[part].format(n) for n in STEPS for part in ("subject", "body", "day")]
    else:
        steps = [u["subject"].format(n) for n in STEPS] + [u["body"].format(n) for n in STEPS]
    return [*u["lead"], *steps, *u["tracking"]]


def table(layout: str, v: dict, leads: list[dict]) -> str:
    """The upload CSV. Bodies keep their line breaks inside quoted cells, as standard CSV allows."""
    days = dict(zip(v["sequence"]["steps"], v["sequence"]["days"]))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(headers(layout))
    for lead in leads:
        by = {e["step"]: e for e in lead["emails"]}
        if UPLOAD[layout]["day"]:
            steps = [x for n in STEPS for x in (by[n]["subject"], by[n]["body"], days[n])]
        else:
            steps = [by[n]["subject"] for n in STEPS] + [by[n]["body"] for n in STEPS]
        writer.writerow([lead["email"], lead["first_name"], lead["last_name"], lead["company"], lead["domain"], *steps,
                         f"{v['plan']}.{v['version']}", lead["arm_name"]])
    return out.getvalue()


def sequence_text(layout: str, v: dict, leads: list[dict], day: str) -> str:
    """How to set the three steps up in the tool. Each vendor step holds only the variables, so every lead gets
    the text approved for it; the generic layout writes each lead's steps out."""
    days = dict(zip(v["sequence"]["steps"], v["sequence"]["days"]))
    tool = NAMES[layout]
    lines = [f"Hunter plan {v['plan']}.{v['version']}: {len(leads)} leads for {tool}, exported {day}.", ""]
    if layout != "generic":
        lines += ["Make one campaign with three email steps. In each step put only the two variables shown, so every",
                  "lead gets the subject and text approved for them. Each text already ends with your postal address",
                  "and opt-out line.", ""]
        for n in STEPS:
            lines += [f"Step {n}, on day {days[n]}", "Subject: {{" + UPLOAD[layout]["subject"].format(n) + "}}",
                      "Body: {{" + UPLOAD[layout]["body"].format(n) + "}}", ""]
        lines += [f"These column names and the {{{{variable}}}} syntax are Hunter's reading of {tool}'s upload format.",
                  f"They are not confirmed. If {tool} refuses a column, tell Claude which one."]
    else:
        lines += ["Each lead's three emails are written out below and in the CSV's step columns.", ""]
        for lead in leads:
            lines.append(f"{lead['email']} ({lead['company'] or lead['domain']}), {lead['arm_name']}")
            for e in sorted(lead["emails"], key=lambda e: e["step"]):
                lines += [f"Step {e['step']}, on day {days[e['step']]}", f"Subject: {e['subject']}", e["body"], ""]
    lines += ["", f"Once {tool} sends these emails, its own sending rules apply, not Hunter's send checks. An opt-out it",
              f"receives reaches Hunter only when you import {tool}'s results."]
    return "\n".join(lines) + "\n"


def do_not_contact(con) -> list[str]:
    """Every address and domain Hunter will not email, for the tool's own blocklist."""
    s = settings.current(con) or {}
    values = {*s.get("do_not_contact", []), *(r["value"] for r in sb.rows("SELECT value FROM suppressions")),
              *platforms.blocked(con)}
    return sorted(str(v).strip().lower() for v in values if str(v).strip())


def folder_for(given: str | None) -> Path:
    """The export folder: the workspace's exports/, or one the owner names. Never inside a Git working tree."""
    path = Path(given).expanduser() if given else store.workspace_dir() / "exports"
    if not given:
        path.mkdir(parents=True, exist_ok=True)
    path = path.resolve()
    if not path.is_dir():
        raise ValueError(f"There is no folder at {path}. Name a folder that exists, such as your Desktop.")
    for place in (path, *path.parents):
        if (place / ".git").exists():
            raise ValueError(f"{path} is inside a Git working tree ({place}), so the file could end up in a repository. "
                             "Name another folder, such as your Desktop.")
    if not os.access(path, os.W_OK):
        raise ValueError(f"Hunter cannot write to {path}. Name another folder.")
    return path


def file_names(folder: Path, layout: str, plan_id: int, day: str) -> dict[str, Path]:
    """The three files' names. An existing file is never overwritten: the next free -2, -3 and so on is used."""
    for n in range(1, 1000):
        base = f"{layout}-plan{plan_id}-{day}" + (f"-{n}" if n > 1 else "")
        names = {"csv": folder / f"{base}.csv", "sequence": folder / f"{base}-sequence.txt",
                 "do_not_contact": folder / f"{base}-do-not-contact.csv"}
        if not any(os.path.lexists(p) for p in names.values()):  # a dangling symlink counts as taken
            return names
    raise ValueError(f"{folder} already holds 999 exports of this plan today. Name another folder.")


def today() -> str:
    return date.today().isoformat()
