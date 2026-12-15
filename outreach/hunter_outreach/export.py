"""Exporting an approved plan's leads and emails as a file another outbound tool can upload.

Hunter sends nothing through that tool and nothing to the people it exports. The preview binds every lead
and every word; the run writes the files, then cancels those drafts in Hunter's own outbox, all of them or
none. Once the other tool sends, its own sending rules apply, not Hunter's six send checks. Every upload
column name and the variable syntax below are UNVERIFIED for each vendor: they are checked against a
real upload in the trial.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

from hunter import actions, checks, ingest, platforms, store
from hunter.store import log

from . import batch, people, plan, sb, sendcheck, settings

LAYOUTS = ("instantly", "smartlead", "lemlist", "generic")
NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "generic": "the generic layout"}
STEPS = (1, 2, 3)
FORMULA = ("=", "+", "-", "@", "\t", "\r")  # a spreadsheet may run a cell that starts with one of these as a formula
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


def _who(lead: dict) -> str:
    """A hash of the names, company, domain and arm name the file will hold, so a rename after the preview refuses the run."""
    text = json.dumps([lead[k] for k in ("first_name", "last_name", "company", "domain", "arm_name")])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _cells(lead: dict) -> list[str]:
    return [lead["email"], lead["first_name"], lead["last_name"], lead["company"], lead["domain"], lead["arm_name"],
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
    stopped = sendcheck.stop_reason(con, email, stops["read"])
    if stopped:
        return stopped[0].lower() + stopped[1:]
    if str(person.get("email") or "").strip().lower() != email:  # check 2's hold: the drafts' address is not the person's
        return "the address no longer matches the person's"
    if person["id"] in stops["emailed"]:
        return "Hunter already emailed this person"
    replied = sendcheck.replied_elsewhere(stops["read"], email, include)
    if replied:
        return (f"they replied in {platforms.TOOL_NAMES[replied['source']]}'s results ({replied['campaign']}); name them "
                "in include to export them anyway")
    if any(s["opt_out_line"] not in e["body"] or s["postal_address"] not in e["body"] for e in lead["emails"]):
        return "its emails lack the opt-out line or postal address now in your settings; draft them again"
    if any(str(c).startswith(FORMULA) or str(c).lstrip().startswith(FORMULA) for c in _cells(lead)):
        return "a field starts with =, +, -, @, a tab or a line break, which a spreadsheet may run as a formula; Hunter does not change approved text"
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
             "read": sendcheck.stops(con)}  # every stop, the one matcher's reading, read once for every lead
    named = {sendcheck.canonical(e) for e in include or ()}  # replies and names are compared in canonical form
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
    lines = [f"Hunter plan {v['plan']}.{v['version']}: {len(leads)} lead{'' if len(leads) == 1 else 's'} for {tool}, exported {day}.", ""]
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


def guarded(values: list[str]) -> tuple[str, list[str]]:
    """The do-not-contact CSV text. A value a spreadsheet could run as a formula gets a ' in front (a mailbox or
    domain never legitimately starts with one) and is reported."""
    quoted = [v for v in values if v.startswith(FORMULA)]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")  # a value holding a comma or quote is quoted, as CSV allows
    writer.writerow(["email_or_domain"])
    writer.writerows(["'" + v if v in quoted else v] for v in values)
    return out.getvalue(), quoted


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


# --- the action: preview, then run -------------------------------------------------------------

TOOL = {**NAMES, "generic": "the other tool"}
PERSONAL = ("The three files hold names, addresses and emails: personal data. They stay on this computer until you "
            "delete them; Hunter never deletes them.")


def bind(con, inputs: dict) -> tuple[dict, list[dict], list[dict], dict]:
    """What a preview binds: the plan version, the layout, the folder, the addresses named in include, and every
    lead's drafts with their fingerprints. Returns (bound inputs, leads, people left out, the plan version)."""
    ingest.refuse_in_demo(con)
    inputs = inputs if isinstance(inputs, dict) else {}
    if not settings.current(con):
        raise ValueError("Save the outreach settings first: every exported email carries the opt-out line and the "
                         "postal address from them.")
    layout = str(inputs.get("layout") or "")
    if layout not in LAYOUTS:
        raise ValueError(f"layout is one of: {', '.join(LAYOUTS)}. For Apollo or HubSpot sequences, use generic.")
    v = _version(con, inputs.get("plan_id"))
    folder = folder_for(inputs.get("folder") or None)
    include = sorted({str(e).strip().lower() for e in inputs.get("include") or ()})
    leads, left = select(con, v, include)
    if not leads:
        why = "".join(f"\n- {x['to']}: {x['reason']}" for x in left)
        raise ValueError(f"No lead of plan {v['plan']} is ready to export. A lead needs three saved drafts on a live arm, "
                         "not yet approved for Hunter's own sender." + (f" Left out:{why}" if why else ""))
    bound = {"plan_id": v["plan"], "version": v["version"], "event": v["event"], "layout": layout,
             "folder": str(folder), "include": include,
             "leads": [{**{k: lead[k] for k in ("prospect", "email", "arm", "items", "fingerprints")}, "who": _who(lead)}
                       for lead in leads]}
    return json.loads(json.dumps(bound)), leads, left, v


def _sentence(bound: dict, names: dict[str, Path]) -> str:
    n, tool = len(bound["leads"]), TOOL[bound["layout"]]
    where = "Hunter's generic layout" if bound["layout"] == "generic" else f"{tool}'s upload layout"
    return (f"This writes {n} lead{'' if n == 1 else 's'} from plan {bound['plan_id']} version {bound['version']} in {where} to "
            f"{bound['folder']}: {names['csv'].name}, {names['sequence'].name}, which shows how to set up the three "
            f"steps, and {names['do_not_contact'].name}, your do-not-contact list for {tool}'s own blocklist. Then it "
            f"cancels their {3 * n} drafts in Hunter's own outbox, so Hunter's sender never sends them. Hunter sends "
            f"nothing to these people and nothing through {tool}. Once {tool} sends them, its own sending rules apply, "
            f"not Hunter's six send checks, and an opt-out {tool} receives reaches Hunter only when you import its "
            f"results. {PERSONAL}")


def preview(con, inputs: dict) -> dict:
    """The export preview: every lead with its arm, address and three emails word for word, who was left out and
    why, the file names and the will_happen sentence. Its id covers all of it."""
    bound, leads, left, v = bind(con, inputs)
    shown = actions.preview(con, "export_campaign", 0, bound)
    names = file_names(Path(bound["folder"]), bound["layout"], v["plan"], today())
    return {**shown, "leads": [{"to": lead["email"], "person": " ".join(filter(None, [lead["first_name"], lead["last_name"]])),
                                "company": lead["company"], "arm": lead["arm_name"],
                                "emails": sorted(lead["emails"], key=lambda e: e["step"])} for lead in leads],
            "left_out": left, "files": {k: str(p) for k, p in names.items()}, "personal_data": PERSONAL}


def _describe(con, target_id, inputs):
    bound, _, _, v = bind(con, inputs)
    if bound != inputs:
        raise ValueError(CHANGED)
    return "outreach:export", _sentence(bound, file_names(Path(bound["folder"]), bound["layout"], v["plan"], today()))


def _apply(con, target_id, inputs, actor):
    return {"export": {"plan": inputs["plan_id"], "version": inputs["version"], "layout": inputs["layout"],
                       "leads": len(inputs["leads"])}, "bound": inputs}


async def write(con, inputs: dict, preview_id: str) -> dict:
    """Write the three files, then cancel the drafts, all of them or none. If anything fails before the drafts are
    cancelled, the files just written are deleted, the failure is logged and the drafts stay as they were: Hunter
    never leaves a file whose leads it might still send."""
    layout, written = inputs["layout"], []
    try:
        bound, leads, _, v = bind(con, inputs)
        if bound != inputs:
            raise ValueError(CHANGED)
        day = today()
        names = file_names(Path(bound["folder"]), layout, v["plan"], day)
        texts = {"csv": table(layout, v, leads), "sequence": sequence_text(layout, v, leads, day),
                 "do_not_contact": (guard := guarded(do_not_contact(con)))[0]}
        for key, path in names.items():
            # O_EXCL: never over a file that appeared meanwhile; 0600: personal data, readable by the owner only
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            written.append(path)
            with open(descriptor, "w", encoding="utf-8", newline="") as handle:
                handle.write(texts[key])
        # the stop is recorded before the drafts are cancelled, so a cancel that succeeds can never lose it
        log(con, "campaign_exported", "chat", plan=v["plan"], version=v["version"], layout=layout,
            files=[str(p) for p in names.values()], preview_id=preview_id,
            leads=[{"email": lead["email"], "arm": lead["arm"]} for lead in leads])
        con.commit()
        st = await sb.state()
        if not await sb.cancel_drafts(st, [i for lead in leads for i in lead["items"]], f"exported to {TOOL[layout]}"):
            raise ValueError("A draft was approved, edited or cancelled while the files were written.")
    except Exception as error:
        problems = []
        for path in written:
            try:
                path.unlink(missing_ok=True)
            except OSError as gone:
                problems.append(f"{path}: {gone}")
        con.rollback()
        # the log is append-only: this event voids the export logged above, so its addresses stop nothing
        log(con, "campaign_export_failed", "hunter", plan=inputs["plan_id"], version=inputs["version"], layout=layout,
            preview_id=preview_id, error=f"{type(error).__name__}: {error}", not_removed=problems)
        con.commit()
        return {"written": False, "error": str(error),
                "next": "Nothing was exported, and the drafts are as they were. Preview the export again."
                        + (f" These files could not be removed; delete them yourself: {'; '.join(problems)}." if problems else "")}
    tool = TOOL[layout]
    return {"written": True, "files": {k: str(p) for k, p in names.items()}, "leads": len(leads),
            "drafts_cancelled": sum(len(lead["items"]) for lead in leads),
            "do_not_contact_quoted": guard[1],
            "next": (f"Upload {names['csv'].name} in {tool} as a new lead list, set up the three steps from "
                     f"{names['sequence'].name}, and load {names['do_not_contact'].name} into its blocklist. When "
                     f"replies come in, export the campaign from {tool} and import it here with hunter_import, so the "
                     "results count for this plan.")}


def _preview_id(con, bound: dict) -> str:
    """The preview whose inputs these are: the oldest one that ran and has not been written or failed yet. Never the
    latest action, which another process may have run meanwhile."""
    used = {json.loads(r["payload"]).get("preview_id") for r in con.execute(
        "SELECT payload FROM event WHERE type IN ('campaign_exported', 'campaign_export_failed')")}
    for r in con.execute("SELECT payload FROM event WHERE type='action' AND json_extract(payload, '$.action')="
                         "'export_campaign' AND json_extract(payload, '$.error') IS NULL ORDER BY id"):
        ran = json.loads(r["payload"])
        if ran["inputs"] == bound and ran["preview_id"] not in used:
            return ran["preview_id"]
    raise ValueError("No run of this export is waiting to be written. Preview it again.")


async def after_run(con, done: dict) -> dict:
    """After the owner's yes: write what that run bound, found by its inputs and never as the latest."""
    bound = done["bound"]
    return await write(con, bound, _preview_id(con, bound))


ACTIONS = {"export_campaign": (_describe, _apply)}
HOOKS = {"export_campaign": after_run}
