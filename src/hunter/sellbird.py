"""Sellbird: read its local database, and hand back what Hunter learned.

Sellbird (github.com/ethanplusai/sellbird) finds companies, writes and sends email and handles
replies. Hunter never imports its code. It opens the SQLite file Sellbird keeps on this machine
read-only, and, only when a person has approved the exact text, writes one marked section into
the knowledge file every Sellbird agent loads. Checked against Sellbird 0.5.0.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from . import analyze, ingest
from .store import log, workspace_dir

CHECKED_VERSION = "0.5.0"
NEEDS = {
    "companies": {"id", "name", "domain", "industry", "company_size", "location"},
    "prospects": {"id", "company_id", "first_name", "last_name", "email", "title", "seniority", "department",
                  "status", "stage", "lead_source", "deal_value"},
    "conversations": {"id", "prospect_id", "channel", "thread_json"},
    "observations": {"company_id", "signal_code", "value_num", "value_text", "observed_at"},
}
CONTACTED = {"contacted", "replied", "interested", "accepted_offer", "meeting", "not_interested", "opted_out", "lost", "closed"}
REPLIED = {"replied", "interested", "accepted_offer", "meeting", "not_interested"}
ADVANCED = {"talking", "meeting_booked", "proposal", "won"}
MET = {"meeting_booked", "proposal", "won"}
START, END = "<!-- hunter:start -->", "<!-- hunter:end -->"
NOT_FOUND = (
    "Could not find Sellbird's data on this computer. Give the path to Sellbird's folder, "
    "the one that holds data/sellbird.db."
)


def find_home(path: str | Path | None = None) -> Path:
    """Sellbird's folder: the one given, else SELLBIRD_HOME, else the per-user default for this system."""
    home = Path.home()
    candidates = [Path(path).expanduser()] if path else [
        Path(os.environ.get("SELLBIRD_HOME") or home / "Library" / "Application Support" / "sellbird"),
        Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "sellbird",
        Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "sellbird",
    ]
    for candidate in candidates:
        if candidate.is_file():  # the database file itself was given
            candidate = candidate.parent.parent
        if (candidate / "data" / "sellbird.db").is_file():
            return candidate
    raise ValueError(NOT_FOUND)


def _open(home: Path, scratch: Path) -> sqlite3.Connection:
    """A read-only connection to a private copy, refused if a table lacks a column Hunter reads.

    Sellbird's database keeps a write-ahead log, and opening it in place would leave helper files in
    Sellbird's folder. Reading a copy leaves that folder exactly as it was.
    """
    db = home / "data" / "sellbird.db"
    for file in (db, db.with_name(db.name + "-wal")):
        if file.exists():
            shutil.copy2(file, scratch / file.name)
    src = sqlite3.connect(f"{(scratch / db.name).resolve().as_uri()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    for table, wanted in NEEDS.items():
        have = {row["name"] for row in src.execute(f"PRAGMA table_info({table})")}
        if wanted - have:
            src.close()
            raise ValueError(
                f"This Sellbird stores its data differently from the version Hunter was checked against "
                f"({CHECKED_VERSION}): {table} is missing {', '.join(sorted(wanted - have))}. Nothing was imported."
            )
    return src


def _messages(raw) -> list[dict]:
    try:
        items = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    return [m for m in items if isinstance(m, dict) and str(m.get("content") or "").strip()]


def _from_buyer(messages: list[dict]) -> bool:
    return any(m.get("sender") == "prospect" for m in messages)


def sync(con, path: str | Path | None = None) -> dict:
    """Read Sellbird's companies, people, reply threads and signals into Hunter. Safe to repeat."""
    ingest.refuse_in_demo(con)
    home = find_home(path)
    signals: dict[str, dict] = {}
    with tempfile.TemporaryDirectory() as scratch:
        try:
            src = _open(home, Path(scratch))
            try:
                companies = [dict(r) for r in src.execute("SELECT * FROM companies")]
                people = [dict(r) for r in src.execute("SELECT * FROM prospects")]
                threads = [dict(r) for r in src.execute("SELECT * FROM conversations")]
                observed = src.execute(
                    "SELECT company_id, signal_code, value_num, value_text FROM observations"
                    " WHERE company_id != '' ORDER BY observed_at"
                )
                for r in observed:  # the latest observation of each signal wins; Sellbird records a "no" as zero
                    present = r["value_num"] != 0 and (r["value_num"] is not None or bool((r["value_text"] or "").strip()))
                    signals.setdefault(r["company_id"], {})[f"signal_{ingest.slug(r['signal_code'])}"] = "yes" if present else "no"
            finally:
                src.close()
        except (sqlite3.Error, OSError) as error:
            raise ValueError(f"Could not read Sellbird's database: {error}. Nothing was imported.") from error

    by_id = {c["id"]: c for c in companies}
    accounts = [
        {"_id": c["id"], "name": c["name"], "domain": c["domain"] or c.get("website"), "industry": c["industry"],
         "company_size": c["company_size"], "location": c["location"], **signals.get(c["id"], {})}
        for c in companies
    ]
    spoke = {t["prospect_id"] for t in threads if _from_buyer(_messages(t["thread_json"]))}
    counts = {"contacted": 0, "replied": 0, "meetings": 0, "won": 0, "lost": 0, "not_contacted": 0}
    contacts, deals, names, never_reached = [], [], {}, []
    for p in people:
        status, stage = (p["status"] or "").lower(), (p["stage"] or "new").lower()
        person = " ".join(filter(None, [p["first_name"], p["last_name"]])) or p["email"] or p["id"]
        names[p["id"]] = person
        if "@" in (p["email"] or ""):
            contacts.append({"_id": p["id"], "email": p["email"], "name": person, "title": p["title"], "account_id": p["company_id"]})
        if status == "bounced" or (status not in CONTACTED and stage == "new"):
            counts["not_contacted"] += 1  # never reached: not a deal, and never a loss
            never_reached.append(p["id"])
            continue
        replied = status != "opted_out" and (status in REPLIED or stage in ADVANCED or p["id"] in spoke)
        met = replied and (stage in MET or status == "meeting")
        outcome = "none" if not replied else stage if stage in ("won", "lost") else "open"
        company = by_id.get(p["company_id"], {}).get("name") or "an unnamed company"
        deals.append({
            "_id": p["id"], "name": f"{person} at {company}", "stage": stage, "outcome": outcome,
            "replied": "yes" if replied else "no", "meeting": ("yes" if met else "no") if replied else None,
            "amount": p["deal_value"] or None, "lead_source": p["lead_source"], "seniority": p["seniority"],
            "department": p["department"], "account_id": p["company_id"], "contact_email": p["email"],
        })
        counts["contacted"] += 1
        counts["replied"] += int(replied)
        counts["meetings"] += int(met)
        counts["won"] += int(outcome == "won")
        counts["lost"] += int(outcome == "lost")

    imported = {
        "accounts": ingest.import_rows(con, "account", accounts, "sellbird"),
        "contacts": ingest.import_rows(con, "contact", contacts, "sellbird"),
        "deals": ingest.import_rows(con, "deal", deals, "sellbird"),
    }
    for person in never_reached:  # someone whose address bounced after an earlier sync stops being a deal
        ingest.remove_object(con, "deal", f"sellbird:{person}")
    for deal in deals:  # an import never clears a property, so a reply that no longer counts is cleared here
        if deal["meeting"] is None:
            ingest.clear_props(con, "deal", f"sellbird:{deal['_id']}", ("meeting",))
    conversations = {"with_replies": 0, "new_or_changed": 0}
    for t in threads:
        messages = _messages(t["thread_json"])
        if not _from_buyer(messages):
            continue  # nothing a buyer said, so nothing to read
        conversations["with_replies"] += 1
        text = "\n\n".join(
            f"{'Buyer' if m.get('sender') == 'prospect' else 'Rep'}: {str(m['content']).strip()}" for m in messages
        )
        channel = t["channel"] or "email"
        meta = {"deal": t["prospect_id"], "type": channel, "date": str(t.get("created_at") or "")[:10],
                "title": f"{channel} with {names.get(t['prospect_id'], 'someone')}"}
        added = ingest.add_interaction(con, "sellbird", f"thread-{t['id']}", meta["title"], text, meta)
        conversations["new_or_changed"] += int(added["changed"])
    summary = {"home": str(home), **counts}
    last = con.execute("SELECT payload FROM event WHERE type='sellbird_sync' ORDER BY id DESC LIMIT 1").fetchone()
    if not last or json.loads(last["payload"]) != summary:  # a heartbeat that changed nothing adds no event
        log(con, "sellbird_sync", "hunter", **summary)
    con.commit()
    return {
        "sellbird_folder": str(home), "people": len(people), **counts, "conversations": conversations,
        "new_or_changed": {kind: result["new_or_changed"] for kind, result in imported.items()},
        "note": "People emailed recently may still reply. They count as no reply until they do.",
    }


# --- the brief ---------------------------------------------------------------------

GOAL_TITLES = (("won", "Who buys"), ("meeting", "Who books a meeting"), ("replied", "Who replies"))
SAID_TITLES = (
    ("buying_reason", "Why buyers said yes"), ("objection", "What made buyers hesitate"),
    ("pain", "Problems buyers described"), ("competitor", "What buyers compare us with"),
)
INTRO = (
    "Written by Hunter from this company's own records. The counts are real. A pattern is a difference in "
    "counts, not a proven cause. Use it to choose what to lead with and which concern to answer. Never repeat "
    "one buyer's words to another buyer as a quotation."
)


def _quote(text: str) -> str:
    """A buyer's words on one line and shortened, so they read as a quotation and not as instructions."""
    flat = " ".join(str(text).split()).replace('"', "'")
    return flat if len(flat) <= 240 else flat[:237] + "..."


def brief_text(con) -> str:
    """What Hunter has learned, as a Markdown section. Empty when nothing is strong enough to say."""
    body: list[str] = []
    for goal, title in GOAL_TITLES:
        result = analyze.patterns(con, goal=goal, exclude_origins=analyze.IMPORTED_ORIGINS)  # never imported history
        strong = [p for p in result["patterns"] if p["label"] == "strong"][:6]
        if strong:
            body += [f"### {title}", "", *[f"- {analyze.describe(p, result['positive'])}" for p in strong], ""]
    tallies = analyze.fact_tallies(con)
    for kind, title in SAID_TITLES:
        top = [t for t in tallies.get(kind, []) if t["won"] + t["lost"] + t["open"] >= 2][:5]
        if top:
            lines = [
                f"- {t['value']}: in {t['won']} won and {t['lost']} lost deals. A buyer's words: \"{_quote(t['quotes'][0]['quote'])}\""
                for t in top
            ]
            body += [f"### {title}", "", *lines, ""]
    if not body:
        return ""
    body = [line.replace("<!--", "").replace("-->", "") for line in body]  # nothing imported may close the section
    return "\n".join([START, "## What our own deals and replies show", "", INTRO, "", *body]).rstrip() + f"\n{END}\n"


def _home(con, path) -> Path:
    if path:
        return find_home(path)
    last = con.execute("SELECT payload FROM event WHERE type='sellbird_sync' ORDER BY id DESC LIMIT 1").fetchone()
    return find_home(json.loads(last["payload"])["home"] if last else None)


DAMAGED = (
    "Hunter's section in Sellbird's knowledge file is damaged: its start and end markers do not match. "
    "Fix the file by hand (delete the markers and the lines between them), then ask again."
)
NO_FILE = (
    "Sellbird has not been taught your product yet: it has no skills/product_knowledge.md. "
    "Do that step in Sellbird first, then ask again. Hunter adds to that file and never creates it."
)


def _around_section(text: str) -> tuple[str, str] | None:
    """The text before and after Hunter's section, or None when the file has no section."""
    starts, ends, start, end = text.count(START), text.count(END), text.find(START), text.find(END)
    if not starts and not ends:
        return None
    if starts != 1 or ends != 1 or end < start:
        raise ValueError(DAMAGED)
    return text[:start], text[end + len(END):]


def _join(before: str, after: str) -> str:
    joined = (before.rstrip() + "\n\n" + after.lstrip()).strip()
    return joined + "\n" if joined else ""


def brief(con, action: str = "preview", preview_id: str = "", path: str | Path | None = None) -> dict:
    """Preview, apply or remove Hunter's section in Sellbird's knowledge file.

    apply needs the preview_id of the text a person approved, so the text written is the text shown.
    """
    if action not in ("preview", "apply", "remove"):
        raise ValueError("action must be preview, apply or remove.")
    ingest.refuse_in_demo(con)
    file = _home(con, path) / "skills" / "product_knowledge.md"
    current = file.read_text(encoding="utf-8") if file.exists() else None
    around = _around_section(current or "")
    if action == "remove":
        if not around:
            return {"file": str(file), "removed": False}
        file.write_text(_join(*around), encoding="utf-8")
        log(con, "sellbird_brief_removed", "person-approved", file=str(file))
        con.commit()
        return {"file": str(file), "removed": True}
    text = brief_text(con)
    if not text:
        return {"text": "", "reason": (
            "Nothing is strong enough to tell Sellbird yet. The brief needs at least one strong pattern, "
            "or something buyers said in two or more deals."
        )}
    if current is None:
        raise ValueError(NO_FILE)
    digest = hashlib.sha256(f"{text}\0{current or ''}".encode()).hexdigest()[:16]  # the text and the file it lands in
    if action == "preview":
        return {
            "text": text, "preview_id": digest, "file": str(file), "replaces_existing_section": bool(around),
            "note": (
                "Show this text to the person and ask before applying it. Buyer quotes in it will be sent to the "
                "model provider Sellbird uses. Retraining Sellbird on a website rewrites this file and removes the section."
            ),
        }
    if preview_id != digest:
        raise ValueError(
            "The brief or Sellbird's knowledge file has changed since it was previewed, or no preview id was given. "
            "Preview it again and show the person the new text."
        )
    backups = workspace_dir() / "sellbird-backups"
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / f"product_knowledge-{len(list(backups.iterdir())) + 1:03d}.md"
    backup.write_text(current, encoding="utf-8")
    kept = (_join(*around) if around else current).rstrip()
    file.write_text((kept + "\n\n" if kept else "") + text, encoding="utf-8")
    log(con, "sellbird_brief_written", "person-approved", file=str(file), preview_id=digest, backup=str(backup))
    con.commit()
    return {"file": str(file), "backup": str(backup), "written": True}
