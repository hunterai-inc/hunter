"""Checks: what a company's own website must show before Hunter lets cold email go to it.

A check set is a short list of questions a website can answer, each a must-have or a
nice-to-have. An answer is yes or no only with a quote found on a saved page of that company;
anything else is unclear. Nothing here calls a model or the network: the agent in chat, or the
Sellbird connector, reads the pages and hands answers back.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from . import analyze, facts, ingest
from .store import log, now

ROLES = ("must", "nice")
SOURCES = ("offer", "pattern")
MIN_CHECKS, MAX_CHECKS = 3, 8
ANSWERS = ("yes", "no", "unclear")
FITS = ("fits", "unclear", "does not fit", "not checked")
PAGE_DAYS = 90
SLUG = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def validate(checks: list[dict]) -> list[dict]:
    """A clean copy of a check set, or a ValueError that says what to fix."""
    if not MIN_CHECKS <= len(checks) <= MAX_CHECKS:
        raise ValueError(f"A check set has {MIN_CHECKS} to {MAX_CHECKS} checks; this one has {len(checks)}.")
    out, seen = [], set()
    for check in checks:
        slug = str(check.get("slug", "")).strip()
        question = " ".join(str(check.get("question", "")).split())
        role, source = check.get("role"), check.get("source", "offer")
        if not SLUG.match(slug):
            raise ValueError(f"'{slug}' is not a usable id: lower-case letters, digits and _, starting with a letter.")
        if slug in seen:
            raise ValueError(f"Two checks use the id '{slug}'.")
        if len(question) < 10 or not question.endswith("?"):
            raise ValueError(f"Check '{slug}' needs a question a website can answer, ending with '?'.")
        if role not in ROLES:
            raise ValueError(f"Check '{slug}' must have role must or nice.")
        if source not in SOURCES:
            raise ValueError(f"Check '{slug}' must have source offer or pattern.")
        item = {"slug": slug, "question": question, "role": role, "source": source}
        if source == "pattern":
            item["pattern"] = dict(check.get("pattern") or {})  # the pattern's counts, shown beside the check
        seen.add(slug)
        out.append(item)
    if not any(c["role"] == "must" for c in out):
        raise ValueError("At least one check must be a must-have.")
    return out


def save_set(con, checks: list[dict], offer: str, actor: str) -> int:
    """Store a new active check set and return its id. Does not commit."""
    clean = validate(checks)
    cur = con.execute(
        "INSERT INTO proposal(kind, title, payload, status, created_at, created_by, decided_at, decided_by)"
        " VALUES ('check_set', ?, ?, 'approved', ?, ?, ?, ?)",
        ((offer or "Checks")[:200], json.dumps({"offer": offer, "checks": clean}), now(), actor, now(), actor),
    )
    return cur.lastrowid


def active_set(con) -> dict | None:
    row = con.execute(
        "SELECT id, payload FROM proposal WHERE kind='check_set' AND status='approved' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return {"id": row["id"], **json.loads(row["payload"])} if row else None


# --- pages ---------------------------------------------------------------------------

def save_page(con, account_id: int, url: str, text: str, fetched_at: str | None = None) -> int:
    """Store the readable text of one page of a company's website and return its id. Does not commit."""
    page_id, _ = ingest.put_source(
        con, "web", "web_page", url, {"account_id": account_id, "url": url}, text, fetched_at or now()
    )
    return page_id


def pages(con, account_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT id, source_id, text, source_ts FROM source_record WHERE source='web' AND kind='web_page'"
        " AND json_extract(payload, '$.account_id')=? ORDER BY id",
        (account_id,),
    )
    return [{"page_id": r["id"], "url": r["source_id"], "text": r["text"] or "", "fetched_at": r["source_ts"]} for r in rows]


def expire_pages(con, days: int = PAGE_DAYS) -> int:
    """Clear the text of pages read more than `days` ago. The URL and hash stay, so old quotes still show their page."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cur = con.execute(
        "UPDATE source_record SET text=NULL WHERE source='web' AND kind='web_page' AND text IS NOT NULL AND source_ts < ?",
        (cutoff,),
    )
    return cur.rowcount


# --- leads ---------------------------------------------------------------------------

def leads(con) -> list[dict]:
    """Companies Sellbird found, newest first."""
    rows = con.execute(
        "SELECT o.id, o.name, o.props, a.alias FROM alias a JOIN object o ON o.id=a.object_id"
        " WHERE a.type='account' AND o.type='account' AND a.alias LIKE 'id:sellbird:%' ORDER BY o.id DESC"
    )
    out = []
    for r in rows:
        props = json.loads(r["props"])
        out.append({
            "account_id": r["id"], "name": r["name"], "domain": props.get("domain"),
            "sellbird_company_id": r["alias"][len("id:sellbird:"):], "props": props,
        })
    return out


def account_for_company(con, company_id: str) -> int | None:
    return ingest.find_alias(con, "account", f"id:sellbird:{company_id}") if company_id else None


def _last_action(con, account_id: int, names: tuple[str, ...]) -> tuple[int, str] | None:
    marks = ",".join("?" * len(names))
    row = con.execute(
        f"SELECT id, json_extract(payload, '$.action') action FROM event WHERE type='action'"
        f" AND json_extract(payload, '$.target')=? AND json_extract(payload, '$.action') IN ({marks})"
        f" AND json_extract(payload, '$.error') IS NULL ORDER BY id DESC LIMIT 1",
        (f"account:{account_id}", *names),
    ).fetchone()
    return (row["id"], row["action"]) if row else None


def lead_state(con, account_id: int) -> str:
    """The owner's latest decision about this company's cold email: released, cancelled or ''."""
    last = _last_action(con, account_id, ("release_lead", "cancel_lead"))
    return {"release_lead": "released", "cancel_lead": "cancelled"}[last[1]] if last else ""


def recheck_pending(con, account_id: int) -> bool:
    asked = _last_action(con, account_id, ("recheck_lead",))
    if not asked:
        return False
    done = con.execute(
        "SELECT MAX(id) FROM event WHERE type='lead_checked' AND json_extract(payload, '$.target')=?",
        (f"account:{account_id}",),
    ).fetchone()[0]
    return not done or asked[0] > done


# --- answers -------------------------------------------------------------------------

def record_answers(con, account_id: int, answers: list[dict], actor: str) -> dict[str, dict]:
    """Store one full reading of a company against the active check set, and commit.

    Each answer names a check slug, yes, no or unclear, a quote and the page url. A yes or no
    whose quote is not on that saved page is kept as unclear. A check with no answer is unclear.
    """
    current = active_set(con)
    if not current:
        raise ValueError("There are no checks yet. Save a check set first.")
    if not con.execute("SELECT 1 FROM object WHERE id=? AND type='account'", (account_id,)).fetchone():
        raise ValueError(f"No company has id {account_id}.")
    by_url = {p["url"]: p for p in pages(con, account_id)}
    given = {str(a.get("slug")): a for a in answers if isinstance(a, dict)}
    slugs = [c["slug"] for c in current["checks"]]
    facts.clear_checks(con, account_id, slugs)
    target, out = f"account:{account_id}", {}
    for slug in slugs:
        item = given.get(slug) or {}
        answer = str(item.get("answer", "")).strip().lower()
        quote, url = str(item.get("quote", "")).strip(), str(item.get("url", ""))
        if answer not in ANSWERS:
            reason = "no usable answer"
        elif answer == "unclear":
            reason = " ".join(str(item.get("reason") or "not enough on the website").split())[:200]
        elif url not in by_url or facts.record_check(con, account_id, slug, answer, quote, by_url[url]["page_id"], actor):
            reason = "quote not found on page"
        else:
            reason = None
        if reason:
            log(con, "check_unclear", actor, target=target, check_set=current["id"], slug=slug, reason=reason)
            out[slug] = {"answer": "unclear", "reason": reason}
        else:
            out[slug] = {"answer": answer, "quote": quote, "url": url}
    log(con, "lead_checked", actor, target=target, check_set=current["id"])
    con.commit()
    return out


def answers(con, account_id: int, current: dict) -> dict[str, dict] | None:
    """Each check's current answer for one company, or None when it has not been read against this set."""
    target = f"account:{account_id}"
    checked = con.execute(
        "SELECT 1 FROM event WHERE type='lead_checked' AND json_extract(payload, '$.target')=?"
        " AND json_extract(payload, '$.check_set')=? LIMIT 1",
        (target, current["id"]),
    ).fetchone()
    if not checked or recheck_pending(con, account_id):
        return None
    out = {}
    for check in current["checks"]:
        fact = con.execute(
            "SELECT f.value, f.quote, s.source_id url FROM fact f JOIN source_record s ON s.id=f.source_record_id"
            " WHERE f.object_id=? AND f.predicate=? AND f.status != 'rejected' ORDER BY f.id DESC LIMIT 1",
            (account_id, f"check:{check['slug']}"),
        ).fetchone()
        if fact:
            out[check["slug"]] = {"answer": fact["value"], "quote": fact["quote"], "url": fact["url"]}
            continue
        why = con.execute(
            "SELECT payload FROM event WHERE type='check_unclear' AND json_extract(payload, '$.target')=?"
            " AND json_extract(payload, '$.slug')=? ORDER BY id DESC LIMIT 1",
            (target, check["slug"]),
        ).fetchone()
        out[check["slug"]] = {"answer": "unclear", "reason": json.loads(why["payload"])["reason"] if why else "not answered"}
    return out


def fit(current: dict | None, got: dict | None) -> str:
    if not current or got is None:
        return "not checked"
    must = [got[c["slug"]]["answer"] for c in current["checks"] if c["role"] == "must"]
    if "no" in must:
        return "does not fit"
    return "fits" if all(a == "yes" for a in must) else "unclear"


# --- small shared pieces -------------------------------------------------------------

def ref(metric: str, **filters) -> str:
    """The reference that opens the rows behind a number (see query.rows)."""
    clean = {k: v for k, v in filters.items() if v not in (None, "")}
    return metric + ("?" + urlencode(sorted(clean.items())) if clean else "")


def checking_status(con) -> dict:
    row = con.execute("SELECT payload FROM event WHERE type='checking_status' ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else {"state": "running", "reason": ""}


def set_checking_status(con, state: str, reason: str = "") -> None:
    """Note whether background checking is running or paused, once per change, and commit."""
    if checking_status(con) == {"state": state, "reason": reason}:
        return
    log(con, "checking_status", "hunter", state=state, reason=reason)
    con.commit()

# --- the gate and the ranking --------------------------------------------------------

QUOTE_SHOWN = 120


def showing_sample(con) -> bool:
    return bool(con.execute("SELECT 1 FROM source_record WHERE source='sample' LIMIT 1").fetchone())


def gate(con, company_id: str) -> tuple[str, str]:
    """May a cold email to this Sellbird company go? ('send', ''), ('hold', reason) or ('cancel', reason).

    Whenever Hunter is not sure, the email waits.
    """
    if showing_sample(con):
        return "hold", "Hunter is showing sample data"
    current = active_set(con)
    if not current:
        return "hold", "Hunter has no checks yet"
    account = account_for_company(con, company_id)
    if account is None:
        return "hold", "Waiting to be checked"
    state = lead_state(con, account)
    if state == "released":
        return "send", ""
    if state == "cancelled":
        return "cancel", "Cancelled in Hunter"
    got = answers(con, account, current)
    verdict = fit(current, got)
    if verdict == "fits":
        return "send", ""
    if verdict == "not checked":
        props = json.loads(con.execute("SELECT props FROM object WHERE id=?", (account,)).fetchone()["props"])
        return ("hold", "Waiting to be checked") if props.get("domain") else (
            "hold", "Couldn't confirm: there is no website to check")
    musts = [c for c in current["checks"] if c["role"] == "must"]
    if verdict == "does not fit":
        check = next(c for c in musts if got[c["slug"]]["answer"] == "no")
        quote = got[check["slug"]]["quote"][:QUOTE_SHOWN]
        return "hold", f"Doesn't fit: {check['question']} The site says: \"{quote}\""
    check = next(c for c in musts if got[c["slug"]]["answer"] == "unclear")
    return "hold", f"Couldn't confirm: {check['question']}"


def matched_patterns(props: dict, wins: list[dict]) -> list[str]:
    """The winning patterns about a property this company has, described with their counts."""
    out = []
    for pattern in wins:
        dimension, value = pattern["dimension"], pattern["value"]
        have = props.get(dimension)
        if dimension == "company_size" and isinstance(props.get("employees"), (int, float)):
            have = analyze.size_band(props["employees"])
        if have is not None and str(have) == value:
            out.append(f"{dimension} = {value}: {pattern['won']} of {pattern['n']} won")
    return out


def rank(con, fit_filter: str = "", limit: int = 50, offset: int = 0) -> dict:
    """Every lead with its fit, ordered: fits first, then by nice-to-haves met, then by winning patterns matched."""
    if fit_filter and fit_filter not in FITS:
        raise ValueError(f"'{fit_filter}' is not a fit. Use one of: {', '.join(FITS)}.")
    current = active_set(con)
    wins = [p for p in analyze.patterns(con, goal="won")["patterns"] if p["direction"] == "wins more"]
    musts = [c for c in (current or {}).get("checks", []) if c["role"] == "must"]
    nices = [c for c in (current or {}).get("checks", []) if c["role"] == "nice"]
    rows = []
    for lead in leads(con):
        got = answers(con, lead["account_id"], current) if current else None
        met = lambda group: sum(1 for c in group if got and got[c["slug"]]["answer"] == "yes")
        rows.append({
            "account_id": lead["account_id"], "name": lead["name"], "domain": lead["domain"],
            "fit": fit(current, got), "must_met": f"{met(musts)} of {len(musts)}", "nice_met": f"{met(nices)} of {len(nices)}",
            "patterns": matched_patterns(lead["props"], wins), "state": lead_state(con, lead["account_id"]) or None,
            "_nice": met(nices),
        })
    rows.sort(key=lambda r: (FITS.index(r["fit"]), -r["_nice"], -len(r["patterns"]), r["name"] or ""))
    counts = {f: sum(r["fit"] == f for r in rows) for f in FITS}
    if fit_filter:
        rows = [r for r in rows if r["fit"] == fit_filter]
    for row in rows:
        row.pop("_nice")
    return {"check_set": current, "counts": counts, "total": len(rows), "leads": rows[offset:offset + limit]}
