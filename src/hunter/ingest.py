"""Imports: CSV exports, CRM rows and conversation files become source records, then objects.

Every import is safe to repeat: a row that has not changed is skipped, and a changed
row updates its object in place. Nothing here calls a model.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import re
import sqlite3
import zipfile
import zlib
from contextlib import contextmanager
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from . import store
from .store import log, now, secret

# A CSV cell may be longer than Python's default 131,072 characters, such as a long note: read it rather than stop.
csv.field_size_limit(max(csv.field_size_limit(), 32 * 1024 * 1024))

# Column names seen in HubSpot, Salesforce and hand-made exports -> Hunter's property names.
SYNONYMS = {
    "deal": {
        "_id": ["record id", "deal id", "id", "hs_object_id", "opportunity id"],
        "name": ["deal name", "dealname", "name", "opportunity name", "opportunity"],
        "stage": ["deal stage", "dealstage", "stage", "status", "stagename"],
        "amount": ["amount", "deal amount", "value", "acv", "amount in company currency"],
        "close_date": ["close date", "closedate", "closed date"],
        "create_date": ["create date", "createdate", "created date", "created", "createddate"],
        "owner": ["deal owner", "owner", "hubspot_owner_id", "rep"],
        "lead_source": ["original source", "lead source", "source", "deal source", "original traffic source"],
        "lost_reason": ["closed lost reason", "closed_lost_reason", "lost reason", "loss reason"],
        "won_reason": ["closed won reason", "closed_won_reason", "won reason"],
        "account_name": ["associated company", "associated company (primary)", "company", "account", "company name", "account name"],
        "account_domain": ["company domain", "company domain name", "domain", "website"],
        "account_id": ["associated company id", "company id", "account id", "accountid"],
        "contact_email": ["associated contact email", "contact email", "email"],
        "is_closed_won": ["hs_is_closed_won", "is closed won", "iswon"],
        "is_closed": ["hs_is_closed", "is closed", "isclosed"],
        "product": ["product", "product name", "products"],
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
        "role": ["role", "contact role", "buying role"],
    },
    "feedback": {
        "_id": ["id", "ticket id", "response id", "review id"],
        "text": ["comment", "comments", "feedback", "review", "response", "message", "body", "description", "answer"],
        "subject": ["subject", "title", "summary"],
        "score": ["score", "nps", "nps score", "rating", "csat", "stars"],
        "feedback_type": ["type", "channel", "feedback type"],
        "date": ["date", "created", "created at", "submitted at", "response date"],
        "email": ["email", "email address", "requester email", "customer email"],
        "account_name": ["company", "company name", "organization", "account"],
        "account_domain": ["domain", "website", "company domain"],
        "product": ["product", "product name"],
    },
}
FEEDBACK_IDS = {"ticket id", "response id", "review id"}
COMMENT_HEADERS = {"comment", "comments", "feedback", "response", "answer", "review"}
# Strong deal signals: an amount, a stage or a close date. Owner, rep, value and a created date are weak: tickets,
# surveys and lead lists have them too, so they never make a file deals on their own.
DEAL_SIGNALS = {h for f in ("amount", "close_date") for h in SYNONYMS["deal"][f]} - {"value"}
CRM_SIGNALS = {"first name", "firstname", "last name", "lastname", "account name", "industry", "number of employees",
               "annual revenue", "lead source", "lead status"}
DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y", "%d/%m/%Y", "%m/%d/%y", "%b %d, %Y")
COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|corp|corporation|co|gmbh|plc|sa|bv|pty)\b\.?", re.I)
# Free-mail domains: an address at one says nothing about the person's company. A subdomain counts too.
FREE_MAIL = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "msn.com", "passport.com",
    "icloud.com", "me.com", "mac.com", "aol.com", "aim.com", "mail.com", "email.com", "usa.com",
    "yahoo.com", "ymail.com", "rocketmail.com", "proton.me", "protonmail.com", "protonmail.ch", "pm.me",
    "tutanota.com", "tutanota.de", "tuta.io", "hey.com", "fastmail.com", "fastmail.fm", "zoho.com", "zohomail.com",
    "hushmail.com", "mailbox.org", "posteo.de", "posteo.net", "gmx.com", "gmx.net", "gmx.de", "gmx.at", "gmx.ch",
    "web.de", "t-online.de", "freenet.de", "yandex.com", "yandex.ru", "ya.ru", "mail.ru", "bk.ru", "inbox.ru",
    "list.ru", "rambler.ru", "qq.com", "foxmail.com", "163.com", "126.com", "yeah.net", "sina.com", "sohu.com",
    "aliyun.com", "naver.com", "hanmail.net", "daum.net", "rediffmail.com", "seznam.cz", "wp.pl", "o2.pl",
    "interia.pl", "onet.pl", "laposte.net", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "libero.it",
    "virgilio.it", "tiscali.it", "btinternet.com", "sky.com", "comcast.net", "verizon.net", "att.net",
    "sbcglobal.net", "bellsouth.net", "cox.net", "charter.net", "earthlink.net", "rogers.com", "shaw.ca",
    "bigpond.com", "optusnet.com.au", "uol.com.br", "bol.com.br", "terra.com.br",
    # the same providers under a country's domain
    *(f"{name}.{tld}" for name in ("yahoo", "hotmail", "outlook", "live")
      for tld in ("co.uk", "fr", "de", "it", "es", "ca", "nl", "be", "ie", "se", "dk", "no", "com.au", "co.in",
                  "co.jp", "com.br", "com.mx", "com.ar", "co.za", "co.nz", "at", "ch", "pl", "pt", "gr", "in", "jp")),
}
# Hosts many companies share, free mail included: a page or an address on one does not identify a company. A
# subdomain counts too, so sites.google.com and m.facebook.com are shared. checks.own_site reads this list too.
SHARED_HOSTS = FREE_MAIL | {
    "facebook.com", "linkedin.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "tiktok.com",
    "linktr.ee", "yelp.com", "google.com", "sites.google.com",
}


def _on(host: str, hosts: set[str]) -> bool:
    """Whether a host is one of these or a subdomain of one."""
    parts = host.split(".")
    return any(".".join(parts[i:]) in hosts for i in range(len(parts) - 1))


def free_mail(domain: str | None) -> bool:
    """Whether an address at this domain is free mail, so it names no company."""
    return _on(str(domain or "").strip().lower().rstrip("."), FREE_MAIL)


def shared_host(host: str | None) -> bool:
    """Whether a host is one many companies share, or a subdomain of one."""
    return _on(str(host or "").strip().lower().rstrip("."), SHARED_HOSTS)
INTERNAL = {"account_name", "account_domain", "account_id", "contact_email", "product"}
DEMO_ON = (
    "The demo is on, and its company is invented. Turn the demo off (hunter_demo with action stop) "
    "before loading or sending real data."
)


def slug(text: str) -> str:
    return re.sub(r"[\W_]+", "_", str(text).lower()).strip("_")


def norm_domain(value: str | None) -> str:
    """A company's domain from a website, a URL or an address: no scheme, path, query, port or www, and empty for
    a shared host or free mail, or a subdomain of one."""
    if not value:
        return ""
    value = re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(value).strip().lower())
    value = re.split(r"[/?#]", value)[0].split("@")[-1].split(":")[0].rstrip(".")
    value = re.sub(r"^www\.", "", value) if "." in value else ""
    return "" if shared_host(value) else value


def norm_name(value: str | None) -> str:
    return slug(COMPANY_SUFFIX.sub("", str(value or "")))


def parse_date(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    if text.isdigit() and len(text) >= 12:  # HubSpot sends milliseconds since 1970
        return datetime.fromtimestamp(int(text) / 1000, timezone.utc).strftime("%Y-%m-%d")
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%Y-%m-%d")  # the date as written
    except ValueError:
        pass
    text = text.replace("Z", "").split(".")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_number(value) -> float | None:
    """A number written either way: 12,000.50 or 12.000,50. With one kind of separator, once, one or two digits after
    it are a decimal; exactly three are thousands (unless the whole part is 0). Several of the same mean thousands."""
    text = re.sub(r"[^0-9.,\-]", "", str(value or ""))
    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        text = text.replace("." if decimal == "," else ",", "").replace(",", ".")
    elif "," in text:
        whole, _, tail = text.rpartition(",")
        decimal = text.count(",") == 1 and (len(tail) in (1, 2) or (len(tail) == 3 and whole in ("0", "-0")))
        text = text.replace(",", ".") if decimal else text.replace(",", "")
    elif "." in text:
        whole, _, tail = text.rpartition(".")
        if text.count(".") > 1 or (len(tail) == 3 and whole not in ("0", "-0")):
            text = text.replace(".", "")  # a dot before exactly three digits is a thousands separator
    try:
        return float(text) if text not in ("", "-", ".") else None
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
    if re.search(r"(?<![a-z])(?:closed)?won\b(?!['’]t)", stage):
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


def alias_deal(con, alias: str, deal: int) -> None:
    """Point a record id or a name at a deal. One that two deals share is marked, so nothing links by it."""
    owner = find_alias(con, "deal", alias)
    if owner and owner != deal:
        add_alias(con, "deal", f"shared:{alias}", deal)
    add_alias(con, "deal", alias, deal)


def find_deal(con, source: str, ref: str) -> tuple[int | None, bool]:
    """The deal a conversation names, by record id or by name. Returns (deal, whether the name is ambiguous)."""
    exact = find_alias(con, "deal", f"id:{source}:{ref}")
    if exact:
        return exact, False
    for alias in (f"id:{ref}", f"n:{slug(ref)}"):
        if find_alias(con, "deal", f"shared:{alias}"):
            return None, True
        found = find_alias(con, "deal", alias)
        if found:
            return found, False
    return None, False


def clear_props(con, type_: str, key: str, names) -> None:
    """Remove properties that no longer apply. An import never clears a property on its own."""
    row = con.execute("SELECT id, props, prop_source FROM object WHERE type=? AND key=?", (type_, key)).fetchone()
    if not row:
        return
    props, sources = json.loads(row["props"]), json.loads(row["prop_source"])
    if not any(name in props for name in names):
        return
    for name in names:
        props.pop(name, None), sources.pop(name, None)
    con.execute("UPDATE object SET props=?, prop_source=?, updated_at=? WHERE id=?", (json.dumps(props), json.dumps(sources), now(), row["id"]))


def remove_object(con, type_: str, key: str) -> bool:
    """Take an object out, with its links, aliases and facts, and its source record so it can come back later."""
    row = con.execute("SELECT id, prop_source FROM object WHERE type=? AND key=?", (type_, key)).fetchone()
    if not row:
        return False
    con.execute("DELETE FROM link WHERE from_id=? OR to_id=?", (row["id"], row["id"]))
    con.execute("DELETE FROM alias WHERE object_id=?", (row["id"],))
    con.execute("DELETE FROM fact WHERE object_id=?", (row["id"],))
    con.execute("DELETE FROM object WHERE id=?", (row["id"],))
    for src_id in set(json.loads(row["prop_source"]).values()):
        con.execute(
            "DELETE FROM source_record WHERE id=? AND kind=? AND NOT EXISTS (SELECT 1 FROM link WHERE source_record_id=?)"
            " AND NOT EXISTS (SELECT 1 FROM fact WHERE source_record_id=?)",
            (src_id, type_, src_id, src_id),
        )
    log(con, "object_removed", "hunter", type=type_, key=key)
    return True


def find_product(con, name: str | None) -> int | None:
    """A product Hunter already holds, by normalised name."""
    row = con.execute("SELECT id FROM object WHERE type='product' AND key=?", (slug(name or ""),)).fetchone()
    return row["id"] if row else None


def resolve_product(con, name: str | None, src_id: int) -> int | None:
    """Find a product by normalised name, or create it. Only deal rows and product docs create products."""
    name = " ".join(str(name or "").split())
    if not slug(name):
        return None
    return find_product(con, name) or upsert_object(con, "product", slug(name), name, {}, src_id)


DEMO_KEY = "demo"  # a setting only sample.load writes: no import can set it, and hunter_sql cannot read settings


def mark_demo(con) -> None:
    """Mark this workspace as the invented company's. Only the demo's loader calls this."""
    con.execute("INSERT OR REPLACE INTO setting(key, value) VALUES (?, '1')", (DEMO_KEY,))


def is_demo(con) -> bool:
    """Whether this workspace holds the invented company.

    Marked by a setting, never by a source name, so records an owner imports under the name sample do not lock
    the workspace. A demo loaded before the setting existed is known by its conversations under source sample,
    which only the demo's loader stores: no import takes conversations under a name it is given.
    """
    if con.execute("SELECT 1 FROM setting WHERE key=?", (DEMO_KEY,)).fetchone():
        return True
    return bool(con.execute("SELECT 1 FROM source_record WHERE source='sample' AND kind='interaction' LIMIT 1").fetchone())


def refuse_in_demo(con) -> None:
    """Real data must not mix with the invented company."""
    if is_demo(con):
        raise ValueError(DEMO_ON)


def resolve_account(con, src_id, source, name=None, domain=None, ref=None, props=None) -> int | None:
    """Find the account a row refers to, or create it.

    Matched by the CRM's id, then website domain, then normalised name. Two companies
    that share a name but have different domains stay separate.
    """
    domain, name_key = norm_domain(domain), norm_name(name)
    if not (domain or name_key or ref):
        return None
    found = find_alias(con, "account", f"id:{source}:{ref}") if ref else None
    found = found or (find_alias(con, "account", f"d:{domain}") if domain else None)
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
        row = con.execute("SELECT key, name, props FROM object WHERE id=?", (found,)).fetchone()
        # a name is changed by a source that already holds the account, or when it is only a domain: a lead typing "acme" never
        # renames the CRM's Acme Corporation
        placeholder = not row["name"] or row["name"] in (row["key"], json.loads(row["props"]).get("domain"), domain)
        own = con.execute("SELECT 1 FROM alias WHERE type='account' AND object_id=? AND substr(alias, 1, ?)=? LIMIT 1",
                          (found, len(f"id:{source}:"), f"id:{source}:")).fetchone()  # this source already holds it
        upsert_object(con, "account", row["key"], (name or row["name"]) if own or placeholder else row["name"], values, src_id)
        if domain and row["key"].startswith("name:"):
            if con.execute("SELECT 1 FROM object WHERE type='account' AND key=?", (domain,)).fetchone():
                log(con, "possible_duplicate", "hunter", name=name or row["name"], domains=[domain])
            else:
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
    seen: dict[str, int] = {}
    for row in rows:
        row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
        counts["rows"] += 1
        ident = row.get("_id") or row.get("email") or row.get("domain") or (
            f"{slug(row.get('name', ''))}:{row.get('create_date', '')}" if row.get("name") else None
        )
        if not ident:
            counts["skipped_no_identity"] += 1
            continue
        if kind == "deal" and not row.get("_id"):  # two deals with one name and no id are two deals
            seen[ident] = seen.get(ident, 0) + 1
            ident = ident if seen[ident] == 1 else f"{ident}#{seen[ident]}"
        src_id, changed = put_source(con, source, kind, ident, row, source_ts=parse_date(row.get("close_date") or row.get("create_date")))
        if not changed:
            continue
        counts["new_or_changed"] += 1
        props = {k: v for k, v in row.items() if not k.startswith("_") and k not in INTERNAL}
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
            add_alias(con, "deal", f"id:{source}:{ident}", deal)
            alias_deal(con, f"id:{ident}", deal)
            if slug(row.get("name") or ""):
                alias_deal(con, f"n:{slug(row['name'])}", deal)
            if account:
                add_link(con, "deal_account", deal, account, src_id)
            products = {p for p in (resolve_product(con, name, src_id) for name in str(row.get("product") or "").split(";")) if p}
            con.execute(f"DELETE FROM link WHERE type='deal_product' AND from_id=? AND to_id NOT IN {IN_LIST}",
                        (deal, json.dumps(sorted(products))))  # a product taken out of the cell is no longer the deal's
            for product in sorted(products):
                add_link(con, "deal_product", deal, product, src_id)
            email = str(row.get("contact_email") or "").lower()
            if "@" in email:
                known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
                contact = upsert_object(con, "contact", email, known["name"] if known else email, {"email": email}, src_id)
                add_link(con, "deal_contact", deal, contact, src_id)
        elif kind == "contact":
            email = str(row.get("email") or "").lower()
            if "@" not in email:
                counts["skipped_no_identity"] += 1
                continue
            name = row.get("name") or " ".join(filter(None, [row.get("first_name"), row.get("last_name")])) or email
            contact = upsert_object(con, "contact", email, name, props, src_id)
            if not account and not free_mail(email.split("@")[1]):
                account = resolve_account(con, src_id, source, None, email.split("@")[1])
            if account:
                add_link(con, "contact_account", contact, account, src_id)
    log(con, "import", "hunter", source=source, kind=kind, **counts)
    con.commit()
    return counts


# --- CSV ---------------------------------------------------------------------------


def detect_kind(headers: list[str], named=()) -> str | None:
    """What a CSV holds, from its headers. named: Hunter names the owner gave columns for."""
    lowered = {h.strip().lower() for h in headers if h}
    has = lambda kind, field: bool(lowered & set(SYNONYMS[kind][field])) or field in named
    # A ticket export's Status column is not a deal stage, so only the other stage names rule feedback out.
    # An amount or close date column says deals, unless the file has a ticket or response id. Owner, rep, value and
    # create date are weak signals and never count here.
    deal_only = (has("deal", "close_date") or bool(lowered & (set(SYNONYMS["deal"]["stage"]) - {"status"}))
                 or bool(lowered & DEAL_SIGNALS and not lowered & FEEDBACK_IDS))
    # A lead or account export with a Rating and a Description is not feedback: people or account columns and no feedback id.
    # A survey (a comment-like text column, or questions as headers) with name columns is still feedback.
    survey = bool(lowered & COMMENT_HEADERS) or any(h.endswith("?") for h in lowered) or "text" in named
    crm_like = bool(lowered & CRM_SIGNALS) and not survey and not (lowered & FEEDBACK_IDS) and "_id" not in named
    if has("feedback", "text") and not deal_only and not crm_like and (
            has("feedback", "score") or has("feedback", "subject") or lowered & FEEDBACK_IDS or "_id" in named):
        return "feedback"
    if has("deal", "stage") or has("deal", "close_date"):
        return "deal"
    if any(h.strip().endswith("?") for h in headers if h):  # a survey's questions as headers: not a contact list
        return None
    if has("contact", "email"):
        return "contact"
    if has("account", "domain") or has("account", "industry") or has("account", "name"):
        return "account"
    return None


def _lookup(kind: str, columns: dict | None = None) -> dict:
    """Lower-cased header -> Hunter's name. A column the owner named wins over the synonyms for that name."""
    columns = columns or {}
    lookup = {syn: field for field, syns in SYNONYMS[kind].items() if field not in columns for syn in reversed(syns)}
    lookup.update({str(header).strip().lower(): field for field, header in columns.items()})
    return lookup


def map_row(kind: str, raw: dict, columns: dict | None = None, keep_unknown: bool = True) -> dict:
    """Rename a row's columns to Hunter's property names; unknown columns are kept under a tidy name, or dropped."""
    lookup = _lookup(kind, columns)
    out: dict = {}
    for header, value in raw.items():
        if header is None or value in (None, ""):
            continue
        field = lookup.get(header.strip().lower())
        if field and field not in out:
            out[field] = value
        elif keep_unknown:
            out.setdefault(slug(header), value)
    return out


def check_columns(kind: str, columns: dict, headers: list[str], file: str) -> dict:
    """The owner's {Hunter name: header} map, checked against the file. "id" means the record's own id."""
    fields = sorted("id" if f == "_id" else f for f in SYNONYMS[kind])
    present = {h.strip().lower() for h in headers if h}
    for field, header in columns.items():
        if field not in fields:
            raise ValueError(f"'{field}' is not a column name Hunter uses for {kind}. Use one of: {', '.join(fields)}.")
        if str(header).strip().lower() not in present:
            raise ValueError(f"{file} has no column called '{header}'. Its columns are: {', '.join(h for h in headers if h)}.")
    return {("_id" if field == "id" else field): header for field, header in columns.items()}


def csv_headers(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        return next(csv.reader(handle, csv_dialect(path)), [])


def csv_dialect(path: Path):
    """The separator an export uses: comma, semicolon or tab."""
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        sample = handle.read(8192)
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
    except csv.Error:
        return csv.excel
    return type("Sniffed", (csv.excel,), {"delimiter": delimiter})  # only the separator; quoting stays standard


def import_csv(con, path: str | Path, kind: str | None = None, source: str | None = None, columns: dict | None = None) -> dict:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle, dialect=csv_dialect(path))
        headers = list(reader.fieldnames or [])
        kind = kind or detect_kind(headers, {"_id" if f == "id" else f for f in columns or {}})
        if kind not in SYNONYMS:
            raise ValueError(
                f"Could not tell whether {path.name} holds deals, accounts, contacts or feedback. "
                "Import it again with kind set to deal, account, contact or feedback, or name its columns."
            )
        columns = check_columns(kind, columns or {}, headers, path.name)
        rows = [map_row(kind, raw, columns, keep_unknown=kind != "feedback") for raw in reader]
    if kind == "feedback":
        return {"file": path.name, "kind": kind, **import_feedback_csv(con, rows, headers, columns, source or "feedback", path.name)}
    # The source does not depend on the file name, so next month's export updates the same deals.
    return {"file": path.name, "kind": kind, **import_rows(con, kind, rows, source or "csv")}


# --- conversations ------------------------------------------------------------------

HEADER_LINE = re.compile(r"^([A-Za-z_]+):\s*(.+)$")
HEADER_KEYS = {"deal", "account", "date", "type", "title"}


# The source record kind each interaction kind is stored under. Conversations keep their old kind.
RECORD_KIND = {"conversation": "interaction", "slack_thread": "slack_thread", "product_doc": "product_doc", "feedback": "feedback"}


def put_interaction(con, kind: str, source: str, source_id: str, title: str, text: str, payload: dict, props: dict) -> tuple[int, int, bool]:
    """Store one interaction's text and its object. Returns (interaction, source record, whether it is new or changed).

    The kind is set here, by the importer, never by a file's own header. A conversation keeps its old key;
    every other kind's key starts with its kind, so a source name used for two kinds never joins them.
    """
    src_id, changed = put_source(con, source, RECORD_KIND[kind], source_id, payload, text=text, source_ts=props.get("date"))
    key = f"{source}:{source_id}" if kind == "conversation" else f"{kind}:{source}:{source_id}"
    existing = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (key,)).fetchone()
    if changed or not existing:
        interaction = upsert_object(con, "interaction", key, title, {**props, "kind": kind, "file": source_id}, src_id)
        if existing:  # its text changed, so it is unread again
            log(con, "interaction_changed", "hunter", interaction_id=interaction)
    else:
        interaction = existing["id"]
    return interaction, src_id, changed


def fact_target(con, interaction_id: int) -> int:
    """The object a conversation's facts belong to: its deal, else its account, else its contact, else itself."""
    for link_type in ("interaction_deal", "interaction_account", "interaction_contact"):
        row = con.execute("SELECT to_id FROM link WHERE type=? AND from_id=? ORDER BY id", (link_type, interaction_id)).fetchone()
        if row:
            return row["to_id"]
    return interaction_id


def add_interaction(con, source: str, source_id: str, name: str, text: str, meta: dict) -> dict:
    """Store one conversation and link it to its deal or account.

    meta may name a deal (its name or record id), an account (its domain), a date, a type and a title.
    Linking is tried on every import, so a conversation imported before its deal links once the deal exists.
    """
    props = {"type": meta.get("type", "conversation"), "date": parse_date(meta.get("date"))}
    interaction, src_id, changed = put_interaction(con, "conversation", source, source_id, meta.get("title") or name, text, meta, props)
    deal, ambiguous = find_deal(con, source, str(meta["deal"])) if meta.get("deal") else (None, False)
    if deal:
        con.execute("DELETE FROM link WHERE type='interaction_deal' AND from_id=? AND to_id!=?", (interaction, deal))
        add_link(con, "interaction_deal", interaction, deal, src_id)
        con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE source_record_id=?", (deal, src_id))
    account = meta.get("account") and resolve_account(con, src_id, source, None, meta["account"])
    if account:
        add_link(con, "interaction_account", interaction, account, src_id)
    return {"changed": changed, "deal": bool(deal), "linked": bool(deal or account), "ambiguous": ambiguous}


TOO_BIG_CONVERSATION = "Over 2 MB, so it was not read. Split it, or keep the part with the conversation."


def file_ids(files: list[Path], root: Path) -> dict[Path, str]:
    """Each file's id: its folder's name and its own, as earlier versions gave it, or, when two files would share
    that id, its path inside the imported folder, so neither overwrites the other on every import."""
    short = {f: f"{f.parent.name}/{f.name}" for f in files}
    counts: dict[str, int] = {}
    for one in short.values():
        counts[one] = counts.get(one, 0) + 1
    return {f: short[f] if counts[short[f]] == 1 else f.relative_to(root).as_posix() for f in files}


def import_conversations(con, folder: str | Path, source: str = "files") -> dict:
    """Import .md and .txt files as interactions.

    Optional first lines link a file to a deal or account:
        deal: Acme renewal        (a deal name or record id)
        account: acme.example
        date: 2026-10-12
        type: call
    A file is known by its folder and name, so two files called notes.md in different folders stay apart; two
    with the same folder and file name deeper down are known by their path inside the imported folder. A link that
    resolves outside the folder, or a file over 2 MB, is not read, and is listed under not_imported. Hidden
    folders, such as .git or .obsidian, are not read.
    """
    counts = {"files": 0, "new_or_changed": 0, "linked_to_deal": 0, "unlinked": 0, "ambiguous_deal": 0}
    not_imported = []
    root = Path(folder).resolve()
    found = []
    for path in sorted(Path(folder).rglob("*")):
        if path.suffix.lower() not in (".md", ".txt"):
            continue
        if any(part.startswith(".") for part in path.relative_to(folder).parts):  # .git, .obsidian, hidden files
            continue
        if not path.resolve().is_relative_to(root):  # a link out of the chosen folder is never followed
            not_imported.append({"file": path.name, "reason": LINK_OUT})
            continue
        if not path.is_file():
            continue
        if path.stat().st_size > MAX_DOC_BYTES:
            not_imported.append({"file": path.name, "reason": TOO_BIG_CONVERSATION})
            continue
        found.append(path)
    ids = file_ids(found, Path(folder))
    for path in found:
        counts["files"] += 1
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta = header_lines(text, HEADER_KEYS)
        added = add_interaction(con, source, ids[path], path.stem, text, meta)
        counts["new_or_changed"] += int(added["changed"])
        counts["linked_to_deal"] += int(added["deal"])
        counts["unlinked"] += int(not added["linked"])
        counts["ambiguous_deal"] += int(added["ambiguous"])
    log(con, "import", "hunter", source=source, kind="interaction", **counts, not_imported=len(not_imported))
    con.commit()
    return {**counts, "not_imported": not_imported}


def header_lines(text: str, keys: set[str]) -> dict:
    """The optional `key: value` lines at the top of a file, up to the first line that is not one."""
    meta = {}
    for line in text.splitlines()[:8]:
        match = HEADER_LINE.match(line.strip())
        if not match or match.group(1).lower() not in keys:
            break
        meta[match.group(1).lower()] = match.group(2).strip()
    return meta


@contextmanager
def all_or_nothing(con):
    """A Slack, product doc or feedback import that fails part-way stores nothing from that call."""
    try:
        yield
    except BaseException:
        con.rollback()
        raise
    con.commit()


# --- product docs ---------------------------------------------------------------------

DOC_SUFFIXES = (".md", ".txt", ".html", ".htm")
DOC_HEADER_KEYS = {"product", "title", "date"}
MAX_DOC_BYTES = 2 * 1024 * 1024
NAME_THE_PRODUCT = "Name the product these docs are about."
NO_PDF = "Hunter does not read PDFs. Ask Claude to pass this file's text."
NOT_A_DOC = "Hunter reads product docs in .md, .txt and .html only. Ask Claude to pass this file's text."
TOO_BIG = "Over 2 MB. Ask Claude to pass the text that matters."
DROP_TAGS = {"script", "style", "nav", "noscript", "template", "svg"}
BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "main",
              "header", "footer", "table", "ul", "ol", "pre", "blockquote", "dd", "dt"}


class _HTMLText(HTMLParser):
    """Plain text from HTML with the standard library. Script, style and navigation are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in DROP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in DROP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_text(html: str) -> tuple[str, str]:
    """(text, title) of an HTML page. The HTML itself is never stored."""
    parser = _HTMLText()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line), " ".join(parser.title.split())


def add_product_doc(con, source: str, source_id: str, title: str, text: str, product: str, date=None) -> bool:
    """Store one product doc, linked to its product and to nothing else. Returns whether it is new or changed."""
    product = " ".join(str(product).split())
    payload = {"title": title, "product": product, "date": parse_date(date)}
    interaction, src_id, changed = put_interaction(con, "product_doc", source, source_id, title, text, payload,
                                                   {"date": parse_date(date)})
    product_id = resolve_product(con, product, src_id)
    con.execute("DELETE FROM link WHERE type='interaction_product' AND from_id=? AND to_id!=?", (interaction, product_id))
    add_link(con, "interaction_product", interaction, product_id, src_id)
    return changed


LINK_OUT = "it is a link to a file outside the folder"


def _files(path: Path) -> list[Path]:
    """One file, or every file under a folder, hidden folders and files left out."""
    if path.is_file() or path.is_symlink():
        return [path]
    return sorted(p for p in path.rglob("*") if p.is_file() and not any(part.startswith(".") for part in p.relative_to(path).parts))


def import_product_docs(con, path: str | Path, product: str | None = None, source: str = "product_docs") -> dict:
    """Import the company's own docs (.md, .txt, .html) about a product.

    A doc is the seller's own text: it links only to its product, never enters the reading queue, and no
    fact is stored from it. A file's own `product:` line wins over the product named for the import.
    """
    docs, not_imported = [], []
    path = Path(path).expanduser()
    root = (path.parent if path.is_file() or path.is_symlink() else path).resolve()
    for file in _files(path):
        suffix = file.suffix.lower()
        real = file.resolve()
        if file.is_symlink() and not real.is_relative_to(root):
            not_imported.append({"file": file.name, "reason": LINK_OUT})
        elif not real.is_file():
            continue
        elif suffix not in DOC_SUFFIXES:
            not_imported.append({"file": file.name, "reason": NO_PDF if suffix == ".pdf" else NOT_A_DOC})
        elif real.stat().st_size > MAX_DOC_BYTES:
            not_imported.append({"file": file.name, "reason": TOO_BIG})
        else:
            raw = file.read_text(encoding="utf-8-sig", errors="replace")
            if suffix in (".html", ".htm"):
                text, title = html_text(raw)
                meta = {"title": title} if title else {}
            else:
                text, meta = raw, header_lines(raw, DOC_HEADER_KEYS)
            docs.append((file, text, meta))
    if any(not (meta.get("product") or (product or "").strip()) for _, _, meta in docs):
        raise ValueError(NAME_THE_PRODUCT)
    counts = {"files": len(docs), "new_or_changed": 0, "by_product": {}}
    ids = file_ids([file for file, _, _ in docs], path.parent if path.is_file() or path.is_symlink() else path)
    with all_or_nothing(con):
        for file, text, meta in docs:
            name = " ".join((meta.get("product") or product).split())
            counts["new_or_changed"] += add_product_doc(
                con, source, ids[file], meta.get("title") or file.stem, text, name, meta.get("date"))
            counts["by_product"][name] = counts["by_product"].get(name, 0) + 1
        log(con, "import", "hunter", source=source, kind="product_doc", files=counts["files"],
            new_or_changed=counts["new_or_changed"], not_imported=len(not_imported))
    return {**counts, "not_imported": not_imported}


def import_product_doc_records(con, records: list[dict], source: str) -> dict:
    """Product doc text Claude passes, such as a PDF it read: each record has id, title, text, product and maybe date."""
    if any(not str(r.get("product") or "").strip() for r in records):
        raise ValueError(NAME_THE_PRODUCT)
    counts = {"rows": 0, "new_or_changed": 0, "skipped_no_identity": 0, "skipped_no_text": 0}
    with all_or_nothing(con):
        for record in records:
            counts["rows"] += 1
            ident, text = str(record.get("id") or "").strip(), str(record.get("text") or "")
            if not ident:
                counts["skipped_no_identity"] += 1
            elif not text.strip():
                counts["skipped_no_text"] += 1
            else:
                counts["new_or_changed"] += add_product_doc(
                    con, source, ident, str(record.get("title") or ident), text, str(record["product"]), record.get("date"))
        log(con, "import", "hunter", source=source, kind="product_doc", **counts)
    return counts


# --- customer feedback -------------------------------------------------------------------


def _link_feedback(con, interaction: int, src_id: int, row: dict) -> bool:
    """Link one piece of feedback, exactly, to objects that already exist. Never creates one.

    1. the email, to a known contact and that contact's account; 2. the domain column, or the email's domain
    unless it is free mail, to a known account; 3. the company name, normalised, to a known account; 4. the
    product, to a known product, as well. Returns whether it reached an account or a contact.
    """
    email = str(row.get("email") or "").strip().lower()
    contact = con.execute("SELECT id FROM object WHERE type='contact' AND key=?", (email,)).fetchone() if "@" in email else None
    account = None
    if contact:
        add_link(con, "interaction_contact", interaction, contact["id"], src_id)
        found = con.execute("SELECT to_id FROM link WHERE type='contact_account' AND from_id=?", (contact["id"],)).fetchone()
        account = found["to_id"] if found else None
    domain = norm_domain(row.get("account_domain") or email.rpartition("@")[2])
    account = account or (find_alias(con, "account", f"d:{domain}") if domain else None)
    name = norm_name(row.get("account_name"))
    account = account or (find_alias(con, "account", f"n:{name}") if name else None)
    if account:
        con.execute("DELETE FROM link WHERE type='interaction_account' AND from_id=? AND to_id!=?", (interaction, account))
        add_link(con, "interaction_account", interaction, account, src_id)
    product = find_product(con, row.get("product"))
    if product:
        add_link(con, "interaction_product", interaction, product, src_id)
    if account or contact:  # feedback facts sit on the account, else the contact; never on a deal
        con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE source_record_id=?", (account or contact["id"], src_id))
    return bool(account or contact)


def import_feedback(con, rows: list[dict], source: str, prefix: str = "", need_id: bool = False) -> dict:
    """Store feedback rows (already mapped to Hunter's names) as interactions of kind feedback.

    Its text is the subject and the text, nothing else. The email is used to link and is never stored. A row
    with no text is kept for its score but never put in the reading queue. Without an id, a row is known by a
    hash of its date, email or company, and text.
    """
    counts = {"rows": 0, "new_or_changed": 0, "linked": 0, "unlinked": 0, "no_text": 0, "skipped_no_identity": 0}
    with all_or_nothing(con):
        for row in rows:
            row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
            counts["rows"] += 1
            subject, body = str(row.get("subject") or ""), str(row.get("text") or "")
            ident = str(row.get("_id") or "")
            if not ident and need_id:
                counts["skipped_no_identity"] += 1
                continue
            if not ident:
                who = row.get("email") or row.get("account_name") or ""
                ident = "h" + hashlib.sha256("\x1f".join(map(str, (row.get("date") or "", who, subject, body))).encode()).hexdigest()[:16]
            text = "\n\n".join(part for part in (subject, body) if part)
            date = parse_date(row.get("date"))
            payload = {"score": parse_number(row.get("score")), "feedback_type": row.get("feedback_type"), "date": date}
            title = subject[:80] or f"Feedback{' ' + date if date else ''}"
            interaction, src_id, changed = put_interaction(con, "feedback", source, f"{prefix}{ident}", title, text, payload,
                                                           {**payload, "score_only": None if text else True})
            counts["new_or_changed"] += changed
            counts["no_text"] += not text
            counts["linked" if _link_feedback(con, interaction, src_id, row) else "unlinked"] += 1
        log(con, "import", "hunter", source=source, kind="feedback", **counts)
    return counts


def import_feedback_csv(con, rows: list[dict], headers: list[str], columns: dict, source: str, file: str) -> dict:
    """A feedback CSV. Its rows are keyed under a short hash of its sorted headers, so next month's export from
    the same tool updates the same rows. Columns that do not map are dropped and named."""
    lookup = _lookup("feedback", columns)
    mapped = {lookup.get(h.strip().lower()) for h in headers if h}
    if not mapped & {"text", "score"}:
        raise ValueError(
            f"Hunter could not tell which column of {file} holds the feedback or the score. Its columns are: "
            f"{', '.join(h for h in headers if h)}. Ask which is which, then import it again with columns, "
            'for example {"text": "<header>", "score": "<header>"}.')
    prefix = hashlib.sha256("\n".join(sorted(h.strip().lower() for h in headers if h)).encode()).hexdigest()[:8]
    counts = import_feedback(con, rows, source, f"{prefix}:")
    return {**counts, "columns_not_kept": [h for h in headers if h and h.strip().lower() not in lookup]}


# --- Slack: the channel list --------------------------------------------------------

SLACK_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
NAME_CHANNELS_FIRST = "Name the Slack channels to import first."


def named_account(con, ref: str) -> int | None:
    """An account Hunter already holds whose domain or normalised name is exactly this."""
    domain, name = norm_domain(ref), norm_name(ref)
    return (find_alias(con, "account", f"d:{domain}") if domain else None) or (
        find_alias(con, "account", f"n:{name}") if name else None)


def clean_slack_channels(con, inputs: dict) -> dict:
    """The channel list the owner is asked to approve, checked. Only plain channel names; never a direct message."""
    channels = inputs.get("channels")
    if not isinstance(channels, list) or not channels:
        raise ValueError("Give channels: a list of the Slack channels to import, each with its name.")
    out, seen = [], set()
    for item in channels:
        item = {"name": item} if isinstance(item, str) else dict(item or {})
        name = str(item.get("name") or "").strip()
        if name.startswith("mpdm-"):
            raise ValueError(f"{name} is a group direct message. Hunter never imports direct messages.")
        if not SLACK_NAME.match(name):
            raise ValueError(f"'{name}' is not a plain Slack channel name: lower-case letters, digits, - and _, without #.")
        if name in seen:
            raise ValueError(f"{name} is listed twice.")
        seen.add(name)
        entry = {"name": name}
        if str(item.get("account") or "").strip():
            entry["account"] = str(item["account"]).strip()
            if not named_account(con, entry["account"]):
                raise ValueError(f"Hunter holds no account whose domain or name is exactly '{entry['account']}'.")
        if str(item.get("deal") or "").strip():
            entry["deal"] = str(item["deal"]).strip()
            deal, ambiguous = find_deal(con, "slack", entry["deal"])
            if not deal:
                raise ValueError(f"Two deals are called '{entry['deal']}'. Give the deal's record id." if ambiguous
                                 else f"Hunter holds no deal named or numbered '{entry['deal']}'.")
        if item.get("since"):
            entry["since"] = parse_date(item["since"])
            if not entry["since"]:
                raise ValueError(f"'{item['since']}' is not a date. Write it as 2026-01-01.")
        out.append(entry)
    team = sorted({d for d in (norm_domain(x) for x in inputs.get("team_domains") or []) if d})
    if not team:
        raise ValueError(NEED_TEAM)
    return {"channels": out, "team_domains": team}


def approved_slack(con) -> dict | None:
    """The newest approved channel list, less any channel forgotten since. None until the owner names channels.

    A channel leaves the list through its forget event, which commits with the deletion, so a failure after the
    deletion cannot bring the channel back.
    """
    approved = None
    rows = con.execute(
        "SELECT type, payload FROM event WHERE (type='action' AND json_extract(payload, '$.action')='set_slack_channels')"
        " OR type='forget' ORDER BY id"
    )
    for row in rows:
        payload = json.loads(row["payload"])
        if row["type"] == "action":
            if payload.get("result"):  # an action that failed changed nothing
                approved = payload["result"]["approved"]
        elif approved:
            gone = set(payload.get("channels") or ([payload["channel"]] if payload.get("channel") else []))
            approved = {**approved, "channels": [c for c in approved["channels"] if c["name"] not in gone]}
    return approved


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def slack_change(con, inputs: dict) -> tuple[dict, list[str], str]:
    """(the checked list, the channels it drops, the sentence the owner approves)."""
    clean = clean_slack_channels(con, inputs)
    before = {c["name"] for c in (approved_slack(con) or {}).get("channels", [])}
    dropped = sorted(before - {c["name"] for c in clean["channels"]})
    sinces = {c.get("since") for c in clean["channels"]}
    shared = next(iter(sinces)) if len(sinces) == 1 else None
    phrases = []
    for c in clean["channels"]:
        notes = [c.get("account"), f"deal {c['deal']}" if c.get("deal") else None,
                 None if shared or not c.get("since") else f"from {c['since']}"]
        notes = [n for n in notes if n]
        phrases.append(c["name"] + (f" ({', '.join(notes)})" if notes else ""))
    count = len(clean["channels"])
    sentence = f"Hunter will import {count} Slack {'channel' if count == 1 else 'channels'}: {_listed(phrases)}"
    sentence += f", from {shared}." if shared else "."
    if clean["team_domains"]:
        sentence += f" People at {_listed(clean['team_domains'])} are your team, never the buyer."
    if dropped:
        sentence += (f" {_listed(dropped)} {'is' if len(dropped) == 1 else 'are'} taken off the list; what was imported "
                     "stays until you forget it.")
    return clean, dropped, sentence + " Direct messages and group messages are never imported."


# --- Slack: threads -------------------------------------------------------------------

MAX_THREAD_MESSAGES = 300
MAX_THREAD_CHARS = 30_000
SLACK_TS = re.compile(r"^\d{9,11}(\.\d+)?$")
PERSON = re.compile(r"^person (\d+)$")
SLACK_FIELDS = ("channel", "channel_id", "ts", "thread_ts", "text", "author_email", "channel_type", "is_im", "is_mpim", "is_private")
NEED_TEAM = "Tell me your company's email domains first, so your own team is never counted as a buyer."
LINE_BREAKS = re.compile(r"\r\n|[\r\n\v\f\x85\u2028\u2029]")
MENTION = re.compile(r"<@([UW][A-Z0-9]+)(?:\|[^>]*)?>")
MAILTO = re.compile(r"<mailto:([^>|]*)(?:\|[^>]*)?>")
CHANNEL_REF = re.compile(r"<#[CG][A-Z0-9]+\|([^>]*)>")
# any characters but spaces, brackets and quotes before the @, so an address with a non-ASCII letter is matched too
EMAIL = re.compile(r"[^\s<>@()\[\]{}\"',;:|]+@((?:[\w-]+\.)+[\w-]+)")
# a Slack user id outside a mention, such as in a profile link: U or W, then capitals and digits with at least one digit
BARE_USER_ID = re.compile(r"(?<![A-Za-z0-9])[UW](?=[A-Z0-9]*[0-9])[A-Z0-9]{8,}(?![A-Za-z0-9])")


def _truthy(value) -> bool:
    return str(value or "").strip().lower() in ("true", "1", "yes")


def is_direct(channel_id: str, channel: str, channel_type: str = "", is_im=None, is_mpim=None) -> bool:
    """Whether a message or channel is a direct message or a group direct message, by any of the ways Slack marks one.

    A G id alone is not enough: old private channels have them. A G id with an mpim flag or an mpdm- name is.
    """
    return (channel_type.strip().lower() in ("im", "mpim") or _truthy(is_im) or _truthy(is_mpim)
            or channel_id.startswith("D") or channel.startswith("mpdm-"))


def slack_day(ts: str) -> str:
    """The UTC day of a Slack timestamp."""
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d")


def slack_counts() -> dict:
    return {"messages": 0, "threads": 0, "new_or_changed": 0, "linked": 0, "unlinked": 0, "ambiguous": 0, "threads_cut": 0,
            "buyer_messages": 0, "skipped_no_ts": 0, "skipped_other": 0, "before_since": 0, "refused_channel": {}}


def _author_hash(con, thread_id: str, key: str) -> str:
    """An author as this thread alone knows them: HMAC-SHA256 under the workspace's secret, with the thread id.

    Not the same in two threads and not reversible by guessing an email address or a Slack user id.
    """
    return hmac.new(secret(con, "slack_speaker_secret").encode(), f"{thread_id}\x1f{key}".encode(), hashlib.sha256).hexdigest()[:24]


def _next_person(numbers: dict, kept) -> int:
    labelled = (int(PERSON.match(m["speaker"]).group(1)) for m in kept if PERSON.match(m["speaker"]))
    return max([*numbers.values(), *labelled], default=0) + 1


def _contact_at(con, email: str):
    """(a CRM contact with this address, the domain of its account, else of its address), or (None, "")."""
    contact = con.execute("SELECT id, name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
    if not contact:
        return None, ""
    account = con.execute(
        "SELECT o.props FROM link l JOIN object o ON o.id=l.to_id WHERE l.type='contact_account' AND l.from_id=?",
        (contact["id"],)).fetchone()
    return contact, (json.loads(account["props"]).get("domain") if account else None) or email.rpartition("@")[2]


def _buyer_contact(con, email: str, team: set[str]):
    """The CRM contact with this address, unless they are on the owner's team by their address or their account."""
    contact, where = _contact_at(con, email)
    return contact if contact and email.rpartition("@")[2] not in team and where not in team else None


def _speaker(con, email: str | None, team: set[str], numbers: dict, key: str, thread_id: str = "", kept=()) -> tuple[str, str]:
    """(label, side) for one author, decided from the email address, which is then forgotten.

    A contact Hunter holds is named with their account's domain; someone at a known account's domain is
    "someone at <domain>"; anyone else, and anyone at the owner's own domains (by address or by the contact's
    account), is "person N" within the thread.
    """
    email = (email or "").strip().lower()
    domain = email.rpartition("@")[2] if "@" in email else ""
    if domain and domain not in team:
        contact, where = _contact_at(con, email)
        if contact and where not in team:
            named = contact["name"] and "@" not in contact["name"]
            return (f"{contact['name']}, {where}" if named else f"someone at {where}"), "buyer"
        if not contact and norm_domain(domain) and find_alias(con, "account", f"d:{norm_domain(domain)}"):
            return f"someone at {domain}", "buyer"
    hashed = _author_hash(con, thread_id, key)  # the author is remembered only as this hash, per thread
    if hashed not in numbers:
        numbers[hashed] = _next_person(numbers, kept)
    number = numbers[hashed]
    return f"person {number}", "unknown"


def _plain_text(text: str, labels: dict) -> str:
    """A message's text with no Slack user id or email address left in it.

    A mention becomes the mentioned author's label in this thread, or "@someone"; an email address, in a
    mailto link or bare, with any letters, becomes its domain; a channel reference becomes "#name"; and a user id
    anywhere else, such as in a profile link, becomes the label or "someone".
    """
    text = MENTION.sub(lambda m: f"@{labels.get(m.group(1), 'someone')}", text)
    text = MAILTO.sub(lambda m: m.group(1).rpartition("@")[2].lower() or "an address", text)
    text = CHANNEL_REF.sub(lambda m: f"#{m.group(1)}", text)
    text = EMAIL.sub(lambda m: m.group(1).lower(), text)
    return BARE_USER_ID.sub(lambda m: labels.get(m.group(), "someone"), text)


def _thread_text(messages: list[dict]) -> str:
    """One line per message. A message's own line breaks are indented, so no line inside it can look like a speaker's."""
    return "\n".join(f"[{m['speaker']}] {LINE_BREAKS.sub(chr(10) + '    ', m['text'])}" for m in messages)


def _put_thread(con, channel: dict, team: set[str], thread_id: str, batch: list[dict], moved: dict | None = None) -> dict:
    """Merge a batch of messages into one stored thread: by ts, a newer text replaces an older one (an edit)."""
    row = con.execute("SELECT payload FROM source_record WHERE source='slack' AND kind='slack_thread' AND source_id=?",
                      (thread_id,)).fetchone()
    before = json.loads(row["payload"]) if row else {}
    incoming = {m["ts"]: m for m in sorted(batch, key=lambda m: float(m["ts"]))}
    kept = {m["ts"]: m for m in before.get("messages", []) if m["ts"] not in incoming}
    numbers: dict = dict(before.get("speakers") or {})
    labels: dict = {}  # a Slack user id -> the author's label in this thread, for mentions
    for ts, m in incoming.items():
        speaker, side = _speaker(con, m.get("author_email"), team, numbers, m.get("author_key") or f"ts:{ts}",
                                 thread_id, kept.values())
        kept[ts] = {"ts": ts, "speaker": speaker, "side": side, "text": m["text"]}
        if m.get("author_key"):
            labels[m["author_key"]] = speaker
    for ts in incoming:
        text = kept[ts]["text"]
        for user in set(MENTION.findall(text)) - set(labels):  # an earlier batch's author, known only by number
            number = numbers.get(_author_hash(con, thread_id, user))
            if number:
                labels[user] = f"person {number}"
        kept[ts]["text"] = _plain_text(text, labels)
    if moved and moved["ts"] not in kept:  # a parent that was stored alone, now joining its thread
        if PERSON.match(moved["speaker"]):
            number = _next_person(numbers, kept.values())
            numbers[_author_hash(con, thread_id, f"moved:{moved['ts']}")] = number
            moved = {**moved, "speaker": f"person {number}"}
        kept[moved["ts"]] = moved
    messages, total, cut = [], 0, False
    for ts in sorted(kept, key=float):
        text = kept[ts]["text"]
        text = text if len(text) <= MAX_THREAD_CHARS else f"{text[:MAX_THREAD_CHARS]} [cut]"
        if len(messages) == MAX_THREAD_MESSAGES or (messages and total + len(text) > MAX_THREAD_CHARS):
            cut = True
            break
        messages.append({**kept[ts], "text": text})
        total += len(text)
    date = slack_day(messages[0]["ts"])
    payload = {"channel": channel["name"], "channel_id": thread_id.split("/")[0], "messages": messages, "speakers": numbers}
    props = {"date": date, "channel": channel["name"], "cut_at": len(messages) if cut else None}
    text = _thread_text(messages)
    interaction, src_id, changed = put_interaction(con, "slack_thread", "slack", thread_id, f"#{channel['name']}, {date}",
                                                   text, payload, props)
    return {"interaction": interaction, "src_id": src_id, "changed": changed, "cut": cut, "messages": messages}


def _whole_word(needle: str, haystack: str, inner: str = "a-z0-9") -> bool:
    """Whether needle stands alone in haystack. With a dot among the inner characters, a dot that ends a sentence is allowed."""
    plain = inner.replace(".", "")
    after = rf"(?![{plain}]|\.[{plain}])" if "." in inner else rf"(?![{inner}])"
    return bool(needle) and re.search(rf"(?<![{inner}]){re.escape(needle)}{after}", haystack) is not None


def _one(found: set) -> tuple[int | None, bool]:
    """(the match, whether the step found more than one). A step with no match lets the next one try."""
    return (next(iter(found)), False) if len(found) == 1 else (None, len(found) > 1)


def _link_thread(con, channel: dict, team: set[str], thread: dict, batch: list[dict]) -> str:
    """Link a thread to an account or deal Hunter already holds, by the four rules in order.

    1. the channel's own account and deal, as the owner approved them; 2. the buyer-side authors' domains, if
    they all belong to one account; 3. an account's domain without its last part, or its normalised name, as
    whole words in the channel name; 4. an account's domain written in full in the text. The first step that
    finds exactly one wins; one that finds more stops the search. Never creates an account, contact or deal.
    Returns linked, unlinked or ambiguous.
    """
    interaction, src_id, messages = thread["interaction"], thread["src_id"], thread["messages"]
    for r in con.execute("SELECT l.id, o.key FROM link l JOIN object o ON o.id=l.to_id"
                         " WHERE l.type='interaction_contact' AND l.from_id=?", (interaction,)).fetchall():
        if not _buyer_contact(con, r["key"], team):  # a contact now known to be on the owner's team
            con.execute("DELETE FROM link WHERE id=?", (r["id"],))
    for email in {(m.get("author_email") or "").strip().lower() for m in batch} - {""}:
        contact = _buyer_contact(con, email, team)
        if contact:
            add_link(con, "interaction_contact", interaction, contact["id"], src_id)
    accounts = []
    for r in con.execute("SELECT id, name, props FROM object WHERE type='account' ORDER BY id"):
        domain = json.loads(r["props"]).get("domain") or ""
        if domain not in team:
            accounts.append((r["id"], r["name"], domain))
    deal = find_deal(con, "slack", channel["deal"])[0] if channel.get("deal") else None
    account = named_account(con, channel["account"]) if channel.get("account") else None
    if deal and not account:
        row = con.execute("SELECT to_id FROM link WHERE type='deal_account' AND from_id=?", (deal,)).fetchone()
        account = row["to_id"] if row else None
    ambiguous = False
    if not (deal or account):
        domains = {m["speaker"].split()[-1] for m in messages if m["side"] == "buyer"}
        account, ambiguous = _one({a for a, _, d in accounts if d and d in domains})
    if not (deal or account or ambiguous):
        words = re.sub(r"[-_.]+", "_", channel["name"].lower())
        found, short = set(), False
        for a, name, d in accounts:
            for needle in (re.sub(r"[-_.]+", "_", d.rpartition(".")[0]), norm_name(name)):
                if _whole_word(needle, words):
                    found.add(a)
                    short = short or len(needle) < 4  # too short to trust: a common word could match
        account, ambiguous = _one(found) if not short else (None, True)
    if not (deal or account or ambiguous):
        text = "\n".join(m["text"] for m in messages).lower()
        account, ambiguous = _one({a for a, _, d in accounts if d and _whole_word(d, text, "a-z0-9.-")})
    # links nothing in the current config supports are dropped, and the facts follow the links that are left
    con.execute("DELETE FROM link WHERE type IN ('interaction_deal', 'interaction_account') AND from_id=?", (interaction,))
    for link_type, target in (("interaction_deal", deal), ("interaction_account", account)):
        if target:
            add_link(con, link_type, interaction, target, src_id)
    con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE source_record_id=?", (fact_target(con, interaction), src_id))
    return "linked" if deal or account else "ambiguous" if ambiguous else "unlinked"


def _take_parent_from_day(con, channel: dict, thread_id: str) -> dict | None:
    """Take a thread's parent message out of that channel's day record for its date, and return it to join the thread.

    A day record left with nothing in it is deleted, so it never sits in the reading queue.
    """
    channel_id, _, ts = thread_id.partition("/")
    if ts.startswith("day/"):
        return None
    day_id = f"{channel_id}/day/{slack_day(ts)}"
    row = con.execute("SELECT id, payload FROM source_record WHERE source='slack' AND kind='slack_thread' AND source_id=?", (day_id,)).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload"])
    taken = [m for m in payload["messages"] if m["ts"] == ts]
    if not taken:
        return None
    left = [m for m in payload["messages"] if m["ts"] != ts]
    if not left:
        interaction = [r["id"] for r in con.execute("SELECT id FROM object WHERE type='interaction' AND json_extract(prop_source, '$.file')=?", (row["id"],))]
        for i in interaction:
            con.execute("DELETE FROM link WHERE from_id=? OR to_id=?", (i, i))
            con.execute("DELETE FROM fact WHERE object_id=?", (i,))
            con.execute("DELETE FROM object WHERE id=?", (i,))
            log(con, "interaction_changed", "hunter", interaction_id=i)
        con.execute("DELETE FROM fact WHERE source_record_id=?", (row["id"],))
        con.execute("DELETE FROM link WHERE source_record_id=?", (row["id"],))
        con.execute("DELETE FROM source_record WHERE id=?", (row["id"],))
        return taken[0]
    payload["messages"] = left
    date = slack_day(left[0]["ts"])
    put_interaction(con, "slack_thread", "slack", day_id, f"#{channel['name']}, {date}", _thread_text(left), payload,
                    {"date": date, "channel": channel["name"], "cut_at": None})
    return taken[0]


def store_slack(con, approved: dict, messages: list[dict], counts: dict) -> None:
    """Group checked messages into threads (a thread with its replies; else one channel's day) and store them."""
    channels = {c["name"]: c for c in approved["channels"]}
    threads: dict[str, list] = {}
    for m in messages:
        since = channels[m["channel"]].get("since")
        if since and slack_day(m["ts"]) < since:
            counts["before_since"] += 1
            continue
        thread = m.get("thread_ts") if SLACK_TS.match(m.get("thread_ts") or "") else None
        if not thread and con.execute("SELECT 1 FROM source_record WHERE source='slack' AND kind='slack_thread' AND source_id=?",
                                      (f"{m['channel_id']}/{m['ts']}",)).fetchone():
            thread = m["ts"]  # the parent of a thread already stored: it belongs there, not in the day's record
        threads.setdefault(f"{m['channel_id']}/{thread}" if thread else f"{m['channel_id']}/day/{slack_day(m['ts'])}", []).append(m)
    team = set(approved["team_domains"])
    for thread_id, batch in threads.items():
        channel = channels[batch[0]["channel"]]
        parent = _take_parent_from_day(con, channel, thread_id)
        stored = _put_thread(con, channel, team, thread_id, batch, parent)
        counts[_link_thread(con, channel, team, stored, batch)] += 1
        counts["messages"] += len(batch)
        counts["threads"] += 1
        counts["new_or_changed"] += stored["changed"]
        counts["threads_cut"] += stored["cut"]
        counts["buyer_messages"] += sum(m["side"] == "buyer" for m in stored["messages"])


def _log_slack(con, counts: dict) -> None:
    """The import event holds counts only: never a message's text or a person's name."""
    log(con, "import", "hunter", source="slack", kind="slack_thread", **{k: v for k, v in counts.items() if isinstance(v, int)})


def import_slack_records(con, records: list[dict]) -> dict:
    """Slack messages Claude pulled with the owner's own Slack connector, from approved channels only.

    Every field but those in SLACK_FIELDS is dropped before anything is stored. A direct message, a group
    direct message, or a channel not on the approved list is refused and counted.
    """
    approved = approved_slack(con)
    if not approved or not approved["channels"]:
        raise ValueError(NAME_CHANNELS_FIRST)
    if not approved["team_domains"]:
        raise ValueError(NEED_TEAM)
    names = {c["name"] for c in approved["channels"]}
    counts, messages = slack_counts(), []
    for record in records:
        r = {k: str(record[k]).strip() for k in SLACK_FIELDS if record.get(k) not in (None, "")}
        channel = r.get("channel", "").lstrip("#")
        direct = is_direct(r.get("channel_id", ""), channel, r.get("channel_type", ""), r.get("is_im"), r.get("is_mpim"))
        if direct or channel not in names:
            where = "direct messages" if direct else channel or "no channel"
            counts["refused_channel"][where] = counts["refused_channel"].get(where, 0) + 1
        elif not SLACK_TS.match(r.get("ts", "")) or not r.get("channel_id"):
            counts["skipped_no_ts"] += 1
        elif not r.get("text"):
            counts["skipped_other"] += 1
        else:
            messages.append({"channel": channel, "channel_id": r["channel_id"], "ts": r["ts"], "thread_ts": r.get("thread_ts"),
                             "text": r["text"], "author_email": r.get("author_email"), "author_key": r.get("author_email")})
    with all_or_nothing(con):
        store_slack(con, approved, messages, counts)
        _log_slack(con, counts)
    return counts


# --- Slack: the workspace export ---------------------------------------------------------

MAX_EXPORT_MEMBER = 20 * 1024 * 1024
MAX_EXPORT_TOTAL = 500 * 1024 * 1024
SKIP_SUBTYPES = {"channel_join", "channel_leave", "channel_topic", "channel_purpose", "channel_name", "channel_archive",
                 "channel_unarchive", "group_join", "group_leave", "group_topic", "group_purpose", "group_name",
                 "bot_message", "bot_add", "bot_remove"}
DM_FOLDER = re.compile(r"^D[A-Z0-9]{6,}$")
NOT_SLACK_ZIP = "This zip is not a Slack export: it has no channels.json."
NOT_SLACK_FOLDER = "This folder is not a Slack export: it has no channels.json."
OUT_OF_EXPORT = "its name points outside the export, so it was not read"
IS_A_LINK = "it is a link, and an export folder is read without following links, so it was not read"
UNREADABLE_MEMBER = "It could not be read from the export (damaged, encrypted or an unknown format)."
READ_ERRORS = (RecursionError, zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError, EOFError)
OVER_MEMBER = "Over 20 MB uncompressed, so it was not read."
UNSAFE_ZIP_NAME = re.compile(r"(^|[/\\])\.\.([/\\]|$)|^[/\\]|^[A-Za-z]:")
SAFE_CHANNEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class SlackExport:
    """A Slack export, as the .zip Slack gives or its unzipped folder. A zip is read in place, never extracted.

    Nothing outside the export is read. A zip member named with `..`, an absolute path or a drive is never opened.
    A folder is read without following links: an entry that is a link, or sits under a linked directory, is
    refused whether it points inside or outside the folder. Refusals are listed in `refused`. Each read is cut at
    MAX_EXPORT_MEMBER bytes however large the member claims to be, and all reads together at MAX_EXPORT_TOTAL,
    a read cut at the member cap included.
    """

    def __init__(self, path: Path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if path.is_file() else None
        self.total = 0
        self.refused: list[dict] = []
        if self.zip:
            self.refused = [{"file": n, "reason": OUT_OF_EXPORT} for n in self.zip.namelist() if UNSAFE_ZIP_NAME.search(n)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.zip:
            self.zip.close()

    def _inside(self, name: str) -> Path | None:
        """A folder export's file, or None when it is not a plain file: a link anywhere on its path is refused."""
        entry, here = self.path / name, self.path
        for part in Path(name).parts:
            here = here / part
            if here.is_symlink():
                if not any(r["file"] == name for r in self.refused):
                    self.refused.append({"file": name, "reason": IS_A_LINK})
                return None
        return entry if entry.is_file() else None

    def has(self, name: str) -> bool:
        if self.zip:
            return name in self.zip.NameToInfo and not UNSAFE_ZIP_NAME.search(name)
        return self._inside(name) is not None

    def size(self, name: str) -> int:
        return self.zip.getinfo(name).file_size if self.zip else self._inside(name).stat().st_size

    def read(self, name: str) -> bytes:
        """The member's bytes; a member over MAX_EXPORT_MEMBER is not read past that, whatever its header says."""
        if self.zip:
            with self.zip.open(name) as handle:
                data = handle.read(MAX_EXPORT_MEMBER + 1)
        else:
            with self._inside(name).open("rb") as handle:
                data = handle.read(MAX_EXPORT_MEMBER + 1)
        self.total += len(data)
        if self.total > MAX_EXPORT_TOTAL:
            raise ValueError(f"The export is over {MAX_EXPORT_TOTAL // (1024 * 1024)} MB uncompressed in all, so it was not read.")
        if len(data) > MAX_EXPORT_MEMBER:
            raise ValueError(OVER_MEMBER)
        return data

    def day_files(self, folder: str) -> list[str]:
        """The day files of one channel folder, <folder>/<YYYY-MM-DD>.json, oldest first."""
        if not SAFE_CHANNEL.match(folder):
            return []
        day = re.compile(rf"^{re.escape(folder)}/\d{{4}}-\d{{2}}-\d{{2}}\.json$")
        if self.zip:
            return sorted(n for n in self.zip.NameToInfo if day.match(n))
        folder_path = self.path / folder
        names = [f"{folder}/{p.name}" for p in folder_path.glob("*.json")] if folder_path.is_dir() else []
        return sorted(n for n in names if day.match(n) and self._inside(n) is not None)


def is_slack_export(path: Path) -> bool:
    """A folder or zip with channels.json at its top. A .zip that cannot be opened is refused, with its name."""
    if path.is_dir():
        return (path / "channels.json").is_file() and not (path / "channels.json").is_symlink()
    try:
        with zipfile.ZipFile(path) as z:
            return "channels.json" in z.NameToInfo
    except (zipfile.BadZipFile, *READ_ERRORS) as error:
        if path.suffix.lower() == ".zip":
            raise ValueError(f"The export's {path.name} could not be read. Export it from Slack again.") from error
        return False


def _read_member(export: SlackExport, name: str, over: str, damaged: str) -> bytes:
    """A member's bytes. One over the member cap raises `over`, one that cannot be read `damaged`; the whole
    export over its cap raises its own error."""
    try:
        return export.read(name)
    except ValueError as error:
        raise ValueError(over if str(error) == OVER_MEMBER else str(error)) from error
    except READ_ERRORS as error:
        raise ValueError(damaged) from error


def _export_list(export: SlackExport, name: str, required: bool = False) -> list:
    """One of the export's top-level lists. A missing optional file is an empty list; an unreadable one stops the import."""
    if not export.has(name):
        if required:
            raise ValueError(NOT_SLACK_ZIP if export.zip else NOT_SLACK_FOLDER)
        return []
    unreadable = f"The export's {name} could not be read. Export it from Slack again."
    raw = _read_member(export, name, unreadable, unreadable)
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError) as error:
        raise ValueError(unreadable) from error
    if not isinstance(data, list):
        raise ValueError(unreadable)
    return [item for item in data if isinstance(item, dict)]


def import_slack_export(con, path: str | Path) -> dict:
    """Import the approved channels from a Slack workspace export, and nothing else.

    Direct messages and group direct messages are never opened, even if named. users.json is read in memory
    only, to turn an author's id into an email address for linking; nothing from it is stored.
    """
    approved = approved_slack(con)
    if not approved or not approved["channels"]:
        raise ValueError(NAME_CHANNELS_FIRST)
    if not approved["team_domains"]:
        raise ValueError(NEED_TEAM)
    counts = {**slack_counts(), "channels": 0, "channels_not_named": 0, "direct_message_folders_skipped": 0,
              "channels_not_found": [], "not_imported": []}
    messages = []
    with SlackExport(Path(path)) as export:
        listed = _export_list(export, "channels.json", True) + _export_list(export, "groups.json")
        known = {str(c["name"]): str(c["id"]) for c in listed if c.get("name") and c.get("id")}
        never = {str(d.get("id")) for d in _export_list(export, "dms.json")}
        for c in listed:  # a group direct message listed among the channels, by a flag or an mpdm- name
            if is_direct(str(c.get("id") or ""), str(c.get("name") or ""), "", c.get("is_im"), c.get("is_mpim")):
                never |= {str(c.get("id")), str(c.get("name"))}
        never |= {str(m.get(k)) for m in _export_list(export, "mpims.json") for k in ("id", "name")}
        emails = {}
        for u in _export_list(export, "users.json"):
            profile = u.get("profile")
            email = profile.get("email") if isinstance(profile, dict) else None
            if u.get("id") and isinstance(email, str):
                emails[str(u["id"])] = email
        counts["channels_not_named"] = len(set(known) - {c["name"] for c in approved["channels"]})
        for channel in approved["channels"]:
            name, channel_id = channel["name"], known.get(channel["name"])
            if name in never or name.startswith("mpdm-") or DM_FOLDER.match(name) or (channel_id or "").startswith("D") or channel_id in never:
                counts["direct_message_folders_skipped"] += 1
                continue
            if not channel_id:
                counts["channels_not_found"].append(name)
                continue
            counts["channels"] += 1
            for day_file in export.day_files(name):
                try:
                    raw = _read_member(export, day_file, OVER_MEMBER, UNREADABLE_MEMBER)
                except ValueError as error:
                    if " in all" in str(error):
                        raise
                    counts["not_imported"].append({"file": day_file, "reason": str(error)})
                    continue
                try:
                    day = json.loads(raw)
                except (ValueError, UnicodeDecodeError, RecursionError):
                    day = None
                if not isinstance(day, list):
                    counts["not_imported"].append({"file": day_file, "reason": "Not a list of Slack messages in JSON."})
                    continue
                for m in day:
                    if not isinstance(m, dict) or m.get("subtype") in SKIP_SUBTYPES or m.get("bot_id") or not str(m.get("text") or "").strip():
                        counts["skipped_other"] += 1
                    elif not SLACK_TS.match(str(m.get("ts") or "")):
                        counts["skipped_no_ts"] += 1
                    else:
                        user = str(m.get("user") or "")
                        messages.append({"channel": name, "channel_id": channel_id, "ts": str(m["ts"]),
                                         "thread_ts": str(m.get("thread_ts") or "") or None, "text": str(m["text"]),
                                         "author_email": emails.get(user), "author_key": user or None})
        counts["not_imported"] += export.refused
    with all_or_nothing(con):
        store_slack(con, approved, messages, counts)
        _log_slack(con, counts)
    return counts


# --- forgetting a source -------------------------------------------------------------------

FORGET_KINDS = {"slack_thread": "Slack threads", "feedback": "feedback records", "product_doc": "product docs",
                "outbound": "outbound rows", "inbound": "inbound leads"}
IMPORTED_KINDS = ("outbound", "inbound")  # rows that build deals, people and companies, not interactions
IN_LIST = "(SELECT value FROM json_each(?))"
KEEPS_STOPS = " The opt-outs and bounces it showed stay on the do-not-contact list, so Hunter never emails those addresses."


def copies_elsewhere(con) -> dict:
    """Files Hunter wrote earlier that may quote what is forgotten, and that forgetting does not change.

    The win/loss reports in the workspace's reports folder, and Sellbird's knowledge file wherever a brief was
    applied and not removed since, with the backups Hunter kept of it. Empty when none exist.
    """
    out: dict = {}
    reports = store.workspace_dir() / "reports"
    if reports.is_dir() and any(reports.glob("win-loss-*")):
        out["reports"] = str(reports)
    written: dict[str, bool] = {}
    for r in con.execute("SELECT type, payload FROM event WHERE type IN ('sellbird_brief_written', 'sellbird_brief_removed') "
                         "ORDER BY id"):
        written[json.loads(r["payload"]).get("file", "")] = r["type"] == "sellbird_brief_written"
    files = sorted(f for f, on in written.items() if f and on)
    if files:
        out["sellbird_knowledge"] = files
    backups = store.workspace_dir() / "sellbird-backups"
    if backups.is_dir() and any(backups.iterdir()):
        out["sellbird_backups"] = str(backups)
    return out


def copies_sentence(copies: dict) -> str:
    if not copies:
        return ""
    places = []
    if "reports" in copies:
        places.append(f"the win/loss reports in {copies['reports']}")
    if "sellbird_knowledge" in copies:
        places.append(f"Sellbird's knowledge file ({', '.join(copies['sellbird_knowledge'])})")
    if "sellbird_backups" in copies:
        places.append(f"the backups of it in {copies['sellbird_backups']}")
    return (f" Quotes already written into {_listed(places)} are not changed: write the report again, and preview "
            "the Sellbird brief again or remove it, to drop them.")


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}" if n != 1 else f"1 {noun[:-1] if noun.endswith('s') else noun}"


def forget_target(con, inputs: dict) -> dict:
    """What forget_source would delete: a Slack channel by name, or every record of one kind from one source."""
    channel = str(inputs.get("channel") or "").strip().lstrip("#")
    if channel:
        ids = [r["id"] for r in con.execute(
            "SELECT id FROM source_record WHERE source='slack' AND kind='slack_thread' AND json_extract(payload, '$.channel')=?",
            (channel,))]
        listed = channel in {c["name"] for c in (approved_slack(con) or {}).get("channels", [])}
        if not ids and not listed:
            raise ValueError(f"Hunter holds nothing from #{channel}, and it is not on the channel list.")
        what, channels = {"channel": channel}, [channel]
    else:
        source, kind = str(inputs.get("source") or "").strip(), str(inputs.get("kind") or "").strip()
        if kind not in FORGET_KINDS:
            raise ValueError("Give a Slack channel, or a source with kind slack_thread, feedback, product_doc, "
                             "outbound or inbound.")
        ids = [r["id"] for r in con.execute("SELECT id FROM source_record WHERE source=? AND kind=?", (source, kind))]
        if not ids:
            raise ValueError(f"Hunter holds no {FORGET_KINDS[kind]} from {source}.")
        what, listed = {"source": source, "kind": kind}, False
        names = {json.loads(r["payload"]).get("channel") for r in con.execute(
            f"SELECT payload FROM source_record WHERE kind='slack_thread' AND id IN {IN_LIST}", (json.dumps(ids),))}
        on_list = {c["name"] for c in (approved_slack(con) or {}).get("channels", [])}
        channels = sorted(n for n in names if n and n in on_list)  # the listed channels these threads came from
    fact_ids = [r["id"] for r in con.execute(f"SELECT id FROM fact WHERE source_record_id IN {IN_LIST} ORDER BY id", (json.dumps(ids),))]
    # what each record holds is bound too, so a message merged into a thread after the preview needs a new one
    hashes = [r["content_hash"] for r in con.execute(
        f"SELECT content_hash FROM source_record WHERE id IN {IN_LIST} ORDER BY id", (json.dumps(ids),))]
    # whether the channel is on the list changes the sentence and what the run does, so it is bound too
    digest = hashlib.sha256(json.dumps([sorted(ids), fact_ids, channels, listed, hashes]).encode()).hexdigest()[:16]
    return {**what, "ids": ids, "facts": len(fact_ids), "listed": listed, "channels": channels, "digest": digest}


def forget_sentence(con, inputs: dict) -> tuple[str, str]:
    """(the action's target, the sentence the owner approves)."""
    t = forget_target(con, inputs)
    quoted = f"and the {_plural(t['facts'], 'facts')} quoted from them"
    if "channel" in t:
        target, sentence = f"slack:{t['channel']}", f"Hunter will delete {_plural(len(t['ids']), 'threads')} from #{t['channel']} {quoted}"
        sentence += f", and take #{t['channel']} off the channel list." if t["listed"] else "."
    else:
        target = f"source:{t['source']}:{t['kind']}"
        sentence = f"Hunter will delete {_plural(len(t['ids']), FORGET_KINDS[t['kind']])} from {t['source']} {quoted}"
        if t["kind"] in IMPORTED_KINDS:
            sentence += ", with the deals built from them and any person or company known only from them"
        if t["channels"]:
            sentence += f", and take {_listed(['#' + c for c in t['channels']])} off the channel list"
        sentence += "." + (KEEPS_STOPS if t["kind"] == "outbound" else "")
    sentence += copies_sentence(copies_elsewhere(con))
    return target, sentence + " This cannot be undone. The log keeps one line saying it happened, with these counts."


def _forget_built(con, ids: set[int]) -> dict:
    """Delete what imported outbound or inbound rows built: each deal whose every property came from them, and each
    person or company left with no link and no property from anywhere else. A property they set on a person or
    company that stays is cleared, except a company's domain, which is also its key. Facts a conversation gave
    about a deleted deal go back to that conversation."""
    gone = {"deals": 0, "contacts": 0, "accounts": 0}
    for row in con.execute("SELECT id, prop_source FROM object WHERE type='deal'").fetchall():
        sources = set(json.loads(row["prop_source"]).values())
        if sources and sources <= ids:
            for fact in con.execute("SELECT id, source_record_id FROM fact WHERE object_id=?", (row["id"],)).fetchall():
                home = con.execute("SELECT id FROM object WHERE type='interaction' AND json_extract(prop_source, '$.file')=?",
                                   (fact["source_record_id"],)).fetchone()
                if home and fact["source_record_id"] not in ids:
                    con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE id=?", (home["id"], fact["id"]))
                con.execute("DELETE FROM fact WHERE id=? AND object_id=?", (fact["id"], row["id"]))
            con.execute("DELETE FROM link WHERE from_id=? OR to_id=?", (row["id"], row["id"]))
            con.execute("DELETE FROM alias WHERE object_id=?", (row["id"],))
            con.execute("DELETE FROM object WHERE id=?", (row["id"],))
            gone["deals"] += 1
    con.execute(f"DELETE FROM link WHERE source_record_id IN {IN_LIST}", (json.dumps(sorted(ids)),))
    for type_, plural in (("contact", "contacts"), ("account", "accounts")):
        for row in con.execute("SELECT id, props, prop_source FROM object WHERE type=?", (type_,)).fetchall():
            props, sources = json.loads(row["props"]), json.loads(row["prop_source"])
            mine = [k for k, src in sources.items() if src in ids]
            if not mine:
                continue
            linked = con.execute("SELECT 1 FROM link WHERE from_id=? OR to_id=? LIMIT 1", (row["id"], row["id"])).fetchone()
            if not linked and all(sources.get(k) in ids for k in props):
                con.execute("DELETE FROM alias WHERE object_id=?", (row["id"],))
                con.execute("DELETE FROM fact WHERE object_id=?", (row["id"],))
                con.execute("DELETE FROM object WHERE id=?", (row["id"],))
                gone[plural] += 1
                continue
            for k in mine:
                if not (type_ == "account" and k == "domain"):
                    props.pop(k, None), sources.pop(k, None)
            con.execute("UPDATE object SET props=?, prop_source=?, updated_at=? WHERE id=?",
                        (json.dumps(props), json.dumps(sources), now(), row["id"]))
    return gone


def forget(con, inputs: dict) -> dict:
    """Delete a source's records, the interactions built from them, their links, every fact quoting them, and any
    contact role they set; log one forget event with the counts; then rewrite the file so the text is gone from it.

    Commits. A Slack channel also leaves the approved list, through the action event that ran this.
    """
    t = forget_target(con, inputs)
    ids = json.dumps(t["ids"])
    secure = con.execute("PRAGMA secure_delete").fetchone()[0]
    con.execute("PRAGMA secure_delete=ON")
    try:
        interactions = [r["id"] for r in con.execute(
            f"SELECT id FROM object WHERE type='interaction' AND json_extract(prop_source, '$.file') IN {IN_LIST}", (ids,))]
        roles = 0
        for row in con.execute("SELECT key, prop_source FROM object WHERE type='contact'").fetchall():
            if json.loads(row["prop_source"]).get("role") in t["ids"]:
                clear_props(con, "contact", row["key"], ["role"])
                roles += 1
        counts = {"records": len(t["ids"]), "interactions": len(interactions), "roles_cleared": roles}
        if t.get("kind") in IMPORTED_KINDS:
            counts.update(_forget_built(con, set(t["ids"])))
        counts["facts"] = con.execute(f"DELETE FROM fact WHERE source_record_id IN {IN_LIST}", (ids,)).rowcount
        con.execute(f"DELETE FROM link WHERE source_record_id IN {IN_LIST} OR from_id IN {IN_LIST} OR to_id IN {IN_LIST}",
                    (ids, json.dumps(interactions), json.dumps(interactions)))
        con.execute(f"DELETE FROM object WHERE id IN {IN_LIST}", (json.dumps(interactions),))
        con.execute(f"DELETE FROM source_record WHERE id IN {IN_LIST}", (ids,))
        for interaction in interactions:  # a later object that reuses the id starts unread
            log(con, "interaction_changed", "hunter", interaction_id=interaction)
        what = {k: t[k] for k in ("channel", "source", "kind") if k in t}
        log(con, "forget", "hunter", **what, channels=t["channels"], **counts)  # the channels leave the list with this event
        forget_id = con.execute("SELECT MAX(id) FROM event WHERE type='forget'").fetchone()[0]
        con.commit()
        done = store.try_rewrite(con)  # no deleted text left in the file's free pages
        if done:
            log(con, "forget_cleared", "hunter", forget_id=forget_id)
            con.commit()
    finally:
        con.execute(f"PRAGMA secure_delete={int(secure)}")
    result = {**what, **counts, "file_rewritten": done}
    copies = copies_elsewhere(con)
    if copies:
        result["not_changed"] = copies
        result["note_on_copies"] = copies_sentence(copies).strip()
    if not done:
        result["note"] = ("The data is deleted. Hunter could not finish clearing it from the file yet; "
                          "it will try again next time it opens.")
    return result


# --- folders and records from an agent ---------------------------------------------

KIND_ORDER = {"account": 0, "deal": 1, "contact": 2, "feedback": 3}  # feedback last, so it links to the rest
UNKNOWN_CSV = ("Could not tell what it holds. Import it alone with kind set to deal, account, contact or feedback, "
               "or ask which column is which and import it again with columns.")
MAX_RECORDS = 200


def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None, columns: dict | None = None,
                layout: str | None = None, outcomes: dict | None = None) -> dict:
    """Import one CSV, a folder of CSV exports and conversation files, a Slack export, or product docs (kind product_doc).

    columns names the header for each of Hunter's names in one CSV, and wins over the synonyms. Another outbound
    tool's export is recognised by its headers, or read with kind outbound (and layout); a file of inbound leads is
    read with kind inbound (and outcomes). See platforms.py.
    """
    from . import platforms  # here, not at the top: platforms imports this module
    refuse_in_demo(con)
    path = Path(path).expanduser()
    if not path.exists():
        raise ValueError(f"Nothing found at {path}.")
    if kind == "product_doc":
        docs = import_product_docs(con, path, product)
        return {"imported": [], "not_imported": docs.pop("not_imported"), "conversations": None, "product_docs": docs}
    if product:
        raise ValueError("product goes with kind product_doc, for the company's own docs.")
    if not kind and ((path.is_file() and path.suffix.lower() == ".zip") or (path.is_dir() and is_slack_export(path))):
        if not is_slack_export(path):
            raise ValueError(NOT_SLACK_ZIP)
        slack = import_slack_export(con, path)
        return {"imported": [], "not_imported": slack.pop("not_imported"), "conversations": None, "slack": slack}
    if kind in platforms.KINDS or layout or outcomes or (not kind and not columns and platforms.claims(path)):
        return platforms.import_path(con, path, kind, layout, outcomes)
    if path.is_file():
        if path.suffix.lower() != ".csv":
            raise ValueError("Give a .csv export, or a folder holding exports and conversation files.")
        headers = csv_headers(path)
        if not kind and not columns and not detect_kind(headers):
            return {"imported": [], "not_imported": [{"file": path.name, "reason": UNKNOWN_CSV, "headers": headers}],
                    "conversations": None}
        return {"imported": [import_csv(con, path, kind, columns=columns)], "not_imported": [], "conversations": None}
    if columns:
        raise ValueError("Give columns with one CSV file, not a folder.")
    found, not_imported, later = [], [], []
    for file in sorted(p for p in path.rglob("*.csv") if not any(part.startswith(".") for part in p.relative_to(path).parts)):
        if platforms.claims(file):  # another tool's export: read after the CRM's files, so its companies match theirs
            later.append(file)
            continue
        headers = csv_headers(file)
        detected = detect_kind(headers)
        if detected:
            found.append((KIND_ORDER[detected], file, detected))
        else:
            not_imported.append({"file": file.name, "reason": UNKNOWN_CSV, "headers": headers})
    imported = [import_csv(con, file, detected) for _, file, detected in sorted(found)]
    for file in later:
        try:
            imported.append(platforms.import_outbound(con, file))
        except ValueError as error:  # two layouts match: that file waits for the owner to name its tool
            not_imported.append({"file": file.name, "reason": str(error)})
    has_text = any(p.suffix.lower() in (".md", ".txt") for p in path.rglob("*") if p.is_file() or p.is_symlink())
    conversations = import_conversations(con, path) if has_text else None
    if conversations:
        not_imported += conversations.pop("not_imported")
    return {"imported": imported, "not_imported": not_imported, "conversations": conversations}


RECORD_KINDS = ("deal", "account", "contact", "slack_message", "product_doc", "feedback")
STORED_AS = {"slack_message": "slack_thread"}  # the source record kind a record kind is kept under
NO_TRANSCRIPTS = ("Hunter does not take conversations or transcripts as records. Ask the person to download them "
                  "as .md or .txt files into one folder, then import that folder with hunter_import.")


# Source names Hunter itself uses: the demo, Sellbird's sync, Slack threads and inbound leads. A connector's records
# under one of them would be read as that source's (a deal from "sellbird" as Hunter's own outreach).
RESERVED_SOURCES = {"sample", "sellbird", "slack", "inbound"}
SOURCE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")  # no colon: a record's key is source:id


def check_source(source: str) -> str:
    """A connector's source name, or ValueError: a plain name such as hubspot, and not one Hunter uses itself."""
    name = str(source or "").strip()
    if not SOURCE_NAME.match(name):
        raise ValueError("source must be a plain name such as hubspot: letters, digits, spaces, dots, - or _, "
                         "at most 64 characters, starting with a letter or digit.")
    if name.lower() in RESERVED_SOURCES:
        raise ValueError(f"The source name {name} is one Hunter uses itself. Name the connector the records came "
                         "from, such as hubspot or salesforce.")
    return name


def import_records(con, kind: str, records: list[dict], source: str = "agent") -> dict:
    """Import records an agent pulled from a connector. Field names are mapped as a CSV's columns are."""
    if kind in ("conversation", "transcript", "interaction", "call", "email"):
        raise ValueError(NO_TRANSCRIPTS)
    if kind not in RECORD_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(RECORD_KINDS)}.")
    if kind != "slack_message":  # Slack messages are always kept under slack, whatever source says
        source = check_source(source)
    if len(records) > MAX_RECORDS:
        raise ValueError(f"Send at most {MAX_RECORDS} records per call, and the rest in further calls.")
    refuse_in_demo(con)
    plain = lambda v: v if v is None or isinstance(v, str) else json.dumps(v, default=str) if isinstance(v, (list, dict)) else str(v)
    # HubSpot's API nests a record's fields under "properties".
    flat = [{**r, **r["properties"]} if isinstance(r.get("properties"), dict) else r for r in records]
    flat = [{str(key): plain(value) for key, value in record.items() if key != "properties"} for record in flat]
    rows = []
    if kind == "slack_message":
        source, counts = "slack", import_slack_records(con, flat)  # export and connector fill the same threads
    elif kind == "product_doc":
        counts = import_product_doc_records(con, flat, source)
    elif kind == "feedback":  # a help desk or survey connector; each record needs its own id
        counts = import_feedback(con, [map_row(kind, record, keep_unknown=False) for record in flat], source, need_id=True)
    else:
        rows = [map_row(kind, record) for record in flat]
        counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?",
                        (source, STORED_AS.get(kind, kind))).fetchone()[0]
    result = {"kind": kind, "source": source, **counts, "total_from_this_source": total}
    if kind == "deal" and rows and not any(k in row for row in rows for k in ("stage", "is_closed", "is_closed_won", "outcome")):
        result["warning"] = (
            "No record had a stage or a closed flag, so every deal counts as open. "
            "Check the field names the connector returned."
        )
    return result
