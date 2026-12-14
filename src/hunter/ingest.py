"""Imports: CSV exports, CRM rows and conversation files become source records, then objects.

Every import is safe to repeat: a row that has not changed is skipped, and a changed
row updates its object in place. Nothing here calls a model.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .store import log, now

# Column names seen in HubSpot, Salesforce and hand-made exports -> Hunter's property names.
SYNONYMS = {
    "deal": {
        "_id": ["record id", "deal id", "id", "hs_object_id", "opportunity id"],
        "name": ["deal name", "dealname", "name", "opportunity name", "opportunity"],
        "stage": ["deal stage", "dealstage", "stage", "status"],
        "amount": ["amount", "deal amount", "value", "acv", "amount in company currency"],
        "close_date": ["close date", "closedate", "closed date"],
        "create_date": ["create date", "createdate", "created date", "created"],
        "owner": ["deal owner", "owner", "hubspot_owner_id", "rep"],
        "lead_source": ["original source", "lead source", "source", "deal source", "original traffic source"],
        "lost_reason": ["closed lost reason", "closed_lost_reason", "lost reason", "loss reason"],
        "won_reason": ["closed won reason", "closed_won_reason", "won reason"],
        "account_name": ["associated company", "associated company (primary)", "company", "account", "company name", "account name"],
        "account_domain": ["company domain", "company domain name", "domain", "website"],
        "account_id": ["associated company id", "company id", "account id"],
        "contact_email": ["associated contact email", "contact email", "email"],
        "is_closed_won": ["hs_is_closed_won", "is closed won"],
        "is_closed": ["hs_is_closed", "is closed"],
    },
    "account": {
        "_id": ["record id", "company id", "id", "hs_object_id", "account id"],
        "name": ["company name", "name", "account name", "company"],
        "domain": ["company domain name", "domain", "website", "website url"],
        "industry": ["industry"],
        "employees": ["number of employees", "numberofemployees", "employees", "size", "headcount"],
        "country": ["country", "country/region"],
        "revenue": ["annual revenue", "annualrevenue", "revenue"],
    },
    "contact": {
        "_id": ["record id", "contact id", "id", "hs_object_id"],
        "email": ["email", "email address"],
        "first_name": ["first name", "firstname"],
        "last_name": ["last name", "lastname"],
        "name": ["name", "full name"],
        "title": ["job title", "jobtitle", "title"],
        "account_name": ["company name", "company", "associated company"],
        "account_domain": ["company domain", "company domain name", "website"],
        "account_id": ["associated company id", "company id"],
    },
}
DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%d/%m/%Y", "%m/%d/%y", "%b %d, %Y")
COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|corp|corporation|co|gmbh|plc|sa|bv|pty)\b\.?", re.I)
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "proton.me", "aol.com"}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def norm_domain(value: str | None) -> str:
    if not value:
        return ""
    value = re.sub(r"^[a-z]+://", "", value.strip().lower())
    value = value.split("/")[0].split("@")[-1]
    return re.sub(r"^www\.", "", value) if "." in value else ""


def norm_name(value: str | None) -> str:
    return slug(COMPANY_SUFFIX.sub("", value or ""))


def parse_date(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    if text.isdigit() and len(text) >= 12:  # HubSpot sends milliseconds since 1970
        return datetime.fromtimestamp(int(text) / 1000, timezone.utc).strftime("%Y-%m-%d")
    text = text.replace("Z", "").split(".")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_number(value) -> float | None:
    cleaned = re.sub(r"[^0-9.\-]", "", str(value or ""))
    try:
        return float(cleaned) if cleaned not in ("", "-", ".") else None
    except ValueError:
        return None


def outcome_of(row: dict) -> str:
    """won, lost or open, from the CRM's own closed flags when it has them, else the stage name."""
    given = str(row.get("outcome", "")).lower()
    if given in ("won", "lost", "open", "none"):
        return given
    won, closed = str(row.get("is_closed_won", "")).lower(), str(row.get("is_closed", "")).lower()
    if won == "true":
        return "won"
    if closed == "true":
        return "lost"
    stage = str(row.get("stage", "")).lower()
    if "won" in stage:
        return "won"
    if "lost" in stage:
        return "lost"
    return "open"


# --- source records and objects -------------------------------------------------


def put_source(con, source, kind, source_id, payload, text=None, source_ts=None) -> tuple[int, bool]:
    """Store one raw record. Returns its id and whether it is new or changed."""
    body = json.dumps(payload, sort_keys=True, default=str)
    digest = hashlib.sha256((body + (text or "")).encode()).hexdigest()
    row = con.execute(
        "SELECT id, content_hash FROM source_record WHERE source=? AND kind=? AND source_id=?",
        (source, kind, str(source_id)),
    ).fetchone()
    if row and row["content_hash"] == digest:
        return row["id"], False
    if row:
        con.execute(
            "UPDATE source_record SET payload=?, text=?, source_ts=?, imported_at=?, content_hash=? WHERE id=?",
            (body, text, source_ts, now(), digest, row["id"]),
        )
        return row["id"], True
    cur = con.execute(
        "INSERT INTO source_record(source, kind, source_id, payload, text, source_ts, imported_at, content_hash)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (source, kind, str(source_id), body, text, source_ts, now(), digest),
    )
    return cur.lastrowid, True


def upsert_object(con, type_, key, name, props, src_id) -> int:
    """Create or update an object. Each property remembers the source record that set it."""
    props = {k: v for k, v in props.items() if v not in (None, "")}
    row = con.execute("SELECT * FROM object WHERE type=? AND key=?", (type_, key)).fetchone()
    if not row:
        cur = con.execute(
            "INSERT INTO object(type, key, name, props, prop_source, updated_at) VALUES (?,?,?,?,?,?)",
            (type_, key, name, json.dumps(props), json.dumps({k: src_id for k in props}), now()),
        )
        return cur.lastrowid
    merged, sources = json.loads(row["props"]), json.loads(row["prop_source"])
    for k, v in props.items():
        merged[k], sources[k] = v, src_id
    con.execute(
        "UPDATE object SET name=?, props=?, prop_source=?, updated_at=? WHERE id=?",
        (name or row["name"], json.dumps(merged), json.dumps(sources), now(), row["id"]),
    )
    return row["id"]


def add_alias(con, type_, alias, object_id) -> None:
    con.execute("INSERT OR IGNORE INTO alias(type, alias, object_id) VALUES (?,?,?)", (type_, alias, object_id))


def find_alias(con, type_, alias) -> int | None:
    row = con.execute("SELECT object_id FROM alias WHERE type=? AND alias=?", (type_, alias)).fetchone()
    return row["object_id"] if row else None


def add_link(con, type_, from_id, to_id, src_id) -> None:
    con.execute(
        "INSERT OR IGNORE INTO link(type, from_id, to_id, source_record_id) VALUES (?,?,?,?)",
        (type_, from_id, to_id, src_id),
    )


def resolve_account(con, src_id, source, name=None, domain=None, ref=None, props=None) -> int | None:
    """Find the account a row refers to, or create it.

    Matched by the CRM's id, then website domain, then normalised name. Two companies
    that share a name but have different domains stay separate.
    """
    domain, name_key = norm_domain(domain), norm_name(name)
    if not (domain or name_key or ref):
        return None
    found = None
    for alias in (f"id:{source}:{ref}" if ref else None, f"d:{domain}" if domain else None):
        found = found or (find_alias(con, "account", alias) if alias else None)
    if not found and name_key:
        candidate = find_alias(con, "account", f"n:{name_key}")
        if candidate:
            other = json.loads(con.execute("SELECT props FROM object WHERE id=?", (candidate,)).fetchone()["props"])
            if domain and other.get("domain") and other["domain"] != domain:
                log(con, "possible_duplicate", "hunter", name=name, domains=[other["domain"], domain])
            else:
                found = candidate
    values = dict(props or {})
    if domain:
        values["domain"] = domain
    if found:
        row = con.execute("SELECT key, name FROM object WHERE id=?", (found,)).fetchone()
        upsert_object(con, "account", row["key"], name or row["name"], values, src_id)
        if domain and row["key"].startswith("name:"):
            con.execute("UPDATE object SET key=? WHERE id=?", (domain, found))
    else:
        key = domain or (f"name:{name_key}" if name_key else f"id:{source}:{ref}")
        found = upsert_object(con, "account", key, name or domain or str(ref), values, src_id)
    for alias in (f"id:{source}:{ref}" if ref else None, f"d:{domain}" if domain else None, f"n:{name_key}" if name_key else None):
        if alias:
            add_alias(con, "account", alias, found)
    return found


def import_rows(con: sqlite3.Connection, kind: str, rows: list[dict], source: str) -> dict:
    """Import rows whose keys are already Hunter's property names (see SYNONYMS)."""
    counts = {"rows": 0, "new_or_changed": 0, "skipped_no_identity": 0}
    for row in rows:
        row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        counts["rows"] += 1
        ident = row.get("_id") or row.get("email") or row.get("domain") or (
            f"{slug(row.get('name', ''))}:{row.get('create_date', '')}" if row.get("name") else None
        )
        if not ident:
            counts["skipped_no_identity"] += 1
            continue
        src_id, changed = put_source(con, source, kind, ident, row, source_ts=parse_date(row.get("close_date") or row.get("create_date")))
        if not changed:
            continue
        counts["new_or_changed"] += 1
        props = {k: v for k, v in row.items() if not k.startswith("_") and not k.startswith("account_") and k != "contact_email"}
        if kind == "account":
            props["employees"] = parse_number(row.get("employees"))
            props["revenue"] = parse_number(row.get("revenue"))
            resolve_account(con, src_id, source, row.get("name"), row.get("domain"), row.get("_id"), props)
            continue
        account = resolve_account(con, src_id, source, row.get("account_name"), row.get("account_domain"), row.get("account_id"))
        if kind == "deal":
            props.update(
                outcome=outcome_of(row),
                amount=parse_number(row.get("amount")),
                close_date=parse_date(row.get("close_date")),
                create_date=parse_date(row.get("create_date")),
            )
            props.pop("is_closed", None), props.pop("is_closed_won", None)
            deal = upsert_object(con, "deal", f"{source}:{ident}", row.get("name") or str(ident), props, src_id)
            add_alias(con, "deal", f"id:{ident}", deal)
            if row.get("name"):
                add_alias(con, "deal", f"n:{slug(row['name'])}", deal)
            if account:
                add_link(con, "deal_account", deal, account, src_id)
            email = (row.get("contact_email") or "").lower()
            if "@" in email:
                known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
                contact = upsert_object(con, "contact", email, known["name"] if known else email, {"email": email}, src_id)
                add_link(con, "deal_contact", deal, contact, src_id)
        elif kind == "contact":
            email = (row.get("email") or "").lower()
            if "@" not in email:
                counts["skipped_no_identity"] += 1
                continue
            name = row.get("name") or " ".join(filter(None, [row.get("first_name"), row.get("last_name")])) or email
            contact = upsert_object(con, "contact", email, name, props, src_id)
            if not account and email.split("@")[1] not in FREE_MAIL:
                account = resolve_account(con, src_id, source, None, email.split("@")[1])
            if account:
                add_link(con, "contact_account", contact, account, src_id)
    log(con, "import", "hunter", source=source, kind=kind, **counts)
    con.commit()
    return counts


# --- CSV ---------------------------------------------------------------------------


def detect_kind(headers: list[str]) -> str | None:
    lowered = {h.strip().lower() for h in headers}
    has = lambda kind, field: bool(lowered & set(SYNONYMS[kind][field]))
    if has("deal", "stage") or has("deal", "close_date"):
        return "deal"
    if has("contact", "email"):
        return "contact"
    if has("account", "domain") or has("account", "industry") or has("account", "name"):
        return "account"
    return None


def map_row(kind: str, raw: dict) -> dict:
    """Rename a row's columns to Hunter's property names; unknown columns are kept under a tidy name."""
    lookup = {syn: field for field, syns in SYNONYMS[kind].items() for syn in reversed(syns)}
    out: dict = {}
    for header, value in raw.items():
        if header is None or value in (None, ""):
            continue
        field = lookup.get(header.strip().lower())
        if field and field not in out:
            out[field] = value
        else:
            out.setdefault(slug(header), value)
    return out


def import_csv(con, path: str | Path, kind: str | None = None, source: str | None = None) -> dict:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle)
        kind = kind or detect_kind(reader.fieldnames or [])
        if kind not in SYNONYMS:
            raise ValueError(
                f"Could not tell whether {path.name} holds deals, accounts or contacts. Pass --kind deal, account or contact."
            )
        rows = [map_row(kind, raw) for raw in reader]
    return {"file": path.name, "kind": kind, **import_rows(con, kind, rows, source or f"csv:{path.stem}")}


# --- conversations ------------------------------------------------------------------

HEADER_LINE = re.compile(r"^([A-Za-z_]+):\s*(.+)$")
HEADER_KEYS = {"deal", "account", "date", "type", "title"}


def add_interaction(con, source: str, source_id: str, name: str, text: str, meta: dict) -> dict:
    """Store one conversation and link it to its deal or account.

    meta may name a deal (its name or record id), an account (its domain), a date, a type and a title.
    """
    src_id, changed = put_source(con, source, "interaction", source_id, meta, text=text, source_ts=parse_date(meta.get("date")))
    if not changed:
        return {"changed": False, "deal": False, "linked": False}
    props = {"type": meta.get("type", "conversation"), "date": parse_date(meta.get("date")), "file": source_id}
    interaction = upsert_object(con, "interaction", f"{source}:{source_id}", meta.get("title") or name, props, src_id)
    deal = meta.get("deal") and (find_alias(con, "deal", f"id:{meta['deal']}") or find_alias(con, "deal", f"n:{slug(meta['deal'])}"))
    if deal:
        add_link(con, "interaction_deal", interaction, deal, src_id)
    account = meta.get("account") and resolve_account(con, src_id, source, None, meta["account"])
    if account:
        add_link(con, "interaction_account", interaction, account, src_id)
    return {"changed": True, "deal": bool(deal), "linked": bool(deal or account)}


def import_conversations(con, folder: str | Path, source: str = "files") -> dict:
    """Import .md and .txt files as interactions.

    Optional first lines link a file to a deal or account:
        deal: Acme renewal        (a deal name or record id)
        account: acme.example
        date: 2026-10-12
        type: call
    """
    counts = {"files": 0, "new_or_changed": 0, "linked_to_deal": 0, "unlinked": 0}
    for path in sorted(Path(folder).rglob("*")):
        if path.suffix.lower() not in (".md", ".txt") or not path.is_file():
            continue
        counts["files"] += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        meta = {}
        for line in text.splitlines()[:8]:
            match = HEADER_LINE.match(line.strip())
            if not match or match.group(1).lower() not in HEADER_KEYS:
                break
            meta[match.group(1).lower()] = match.group(2).strip()
        added = add_interaction(con, source, path.name, path.stem, text, meta)
        counts["new_or_changed"] += int(added["changed"])
        counts["linked_to_deal"] += int(added["deal"])
        counts["unlinked"] += int(added["changed"] and not added["linked"])
    log(con, "import", "hunter", source=source, kind="interaction", **counts)
    con.commit()
    return counts


# --- folders and records from an agent ---------------------------------------------

KIND_ORDER = {"account": 0, "deal": 1, "contact": 2}
MAX_RECORDS = 200


def import_path(con, path: str | Path, kind: str | None = None) -> dict:
    """Import one CSV, or a folder of CSV exports and conversation files."""
    path = Path(path).expanduser()
    if not path.exists():
        raise ValueError(f"Nothing found at {path}.")
    if path.is_file():
        if path.suffix.lower() != ".csv":
            raise ValueError("Give a .csv export, or a folder holding exports and conversation files.")
        return {"imported": [import_csv(con, path, kind)], "not_imported": [], "conversations": None}
    found, not_imported = [], []
    for file in sorted(path.glob("*.csv")):
        with file.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
            detected = detect_kind(next(csv.reader(handle), []))
        if detected:
            found.append((KIND_ORDER[detected], file, detected))
        else:
            not_imported.append(
                {"file": file.name, "reason": "Could not tell what it holds. Import it alone with --kind deal, account or contact."}
            )
    imported = [import_csv(con, file, detected) for _, file, detected in sorted(found)]
    has_text = any(p.suffix.lower() in (".md", ".txt") for p in path.rglob("*") if p.is_file())
    return {
        "imported": imported,
        "not_imported": not_imported,
        "conversations": import_conversations(con, path) if has_text else None,
    }


def import_records(con, kind: str, records: list[dict], source: str = "agent") -> dict:
    """Import records an agent pulled from a connector. Field names are mapped as a CSV's columns are."""
    if kind not in SYNONYMS:
        raise ValueError("kind must be deal, account or contact.")
    if len(records) > MAX_RECORDS:
        raise ValueError(f"Send at most {MAX_RECORDS} records per call, and the rest in further calls.")
    plain = lambda value: value if isinstance(value, (str, int, float)) or value is None else json.dumps(value, default=str)
    rows = [map_row(kind, {str(key): plain(value) for key, value in record.items()}) for record in records]
    counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?", (source, kind)).fetchone()[0]
    return {"kind": kind, "source": source, **counts, "total_from_this_source": total}
