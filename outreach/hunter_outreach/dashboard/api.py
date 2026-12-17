"""What each dashboard page shows, and the changes it may ask for.

One function per page. Each reads through the same functions the outreach tools call, so the chat and the dashboard
agree. Text from websites, replies, imports and Wikidata is returned as data; the page sets it as text, never markup.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timezone

from hunter import actions, analyze, checks, ingest, needs, predict, store

from .. import batch, login, mailbox, plan, registry, replies, report, sb, sender, sendcheck, settings, setup, target

DEMO_LABEL = "Demo — invented data"
YOUR_WORKSPACE = "Your workspace"
PAGE_SIZE = 50
MAX_PAGE = 200
PREVIEW_CHARS = 160  # an email's first words in the Outgoing list; the whole email is the email page
REPLIES_SHOWN = 200
PEOPLE_FILTERS = ("all", "emailed", "replied", "not_graded")
EMAIL_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
TIERS = ("strong", "some", "none", "unchecked", "met")
TIER_LABELS = {"strong": "Strong need evidence", "some": "Some need evidence", "none": "No need evidence found",
               "unchecked": "Not checked enough", "met": "Need may already be met"}
MIN_TIERS = (("any", "Any tier"), ("some", "Some or strong need evidence"), ("strong", "Strong need evidence only"))
ASK_CLAUDE = (
    "Find 10 more companies for the plan.",
    "Check the next companies' fit.",
    "Find the person to email at each company that fits.",
    "Draft the emails for the companies that fit.",
    "How is the plan doing?",
)
SETUP_STEPS = (
    ("mailbox", "Connect your mailbox", "Here, under Connect your mailbox."),
    ("settings", "Your sending details", "Here, under Your sending details."),
    ("domain", "Sending domain", "Here: it is checked on its own once your details are saved."),
    ("sender_started", "Start sending", "Here, under Start sending."),
    ("checks", "Fit checks", "In chat: say “set up my fit checks”."),
    ("target", "A plan or a target", "In chat: say “make a plan”."),
)
# The old Setup page still shows this until Task 6 replaces it with the mailbox card.
OLD_GMAIL_HOW = ("Connecting Gmail stays in chat: it needs the sign-in file you download from Google Cloud and a Google "
                 "sign-in in your browser. Say “connect Gmail” to Claude.")
REPLIES_NOTE = "Sorting replies stays in chat in this version. Ask Claude to sort replies."
PATTERN_KEYS = ("dimension", "value", "won", "lost", "n", "win_rate", "rest_win_rate", "label")
SEARCH_KEYS = ("provider", "segment", "found", "new_companies", "known_companies", "added", "known", "skipped", "file",
               "error")
ESTIMATE_KEYS = ("estimate", "interval", "shown", "tier", "tier_name", "label")
VIEW_PAGES = ("home", "outbound", "outgoing", "held", "replies", "reports", "accounts", "account", "email", "people",
              "opportunities", "setup")
# Claude takes at most 100,000 characters from a view's tool call; keep a margin for the envelope.
APP_RESULT_CHARS = 90_000
TOO_LARGE = ("That is too large to show inside Claude. Ask Claude to open the dashboard in your browser pane, where "
             "it fits.")
TOO_LARGE_BATCH = ("That batch is too large to show inside Claude in one dialog. Select fewer emails and approve them "
                   "in parts.")


def workspace(con) -> dict:
    name = store.active_workspace()
    demo = name == "demo" or ingest.is_demo(con)
    return {"name": name, "demo": demo, "label": DEMO_LABEL if demo else ""}


def framing(con) -> dict:
    """What every page answer carries besides its own data: the workspace, its label for the sidebar (the demo's own
    label, else the owner's sending name, else "Your workspace"), the owner's currency ("" for plain numbers, never
    assumed) and the note that outside text is information."""
    ws, s = workspace(con), settings.current(con) or {}
    label = ws["label"] or " ".join(str(s.get("sender_name") or "").split())[:60] or YOUR_WORKSPACE
    return {"workspace": ws, "workspace_label": label, "currency": s.get("currency") or "",
            "data_note": actions.DATA_NOTE}


def whole(value, default: int = 0) -> int:
    if value in (None, ""):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("offset and limit are whole numbers.") from None


def _account_id(value) -> int:
    text = str(value if value is not None else "").strip()
    if not re.fullmatch(r"[0-9]{1,12}", text):
        raise ValueError("An account id is a whole number.")
    return int(text)


# --- shared reads ---------------------------------------------------------------------------------------------


def _number(value) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return 0.0


def _deals(con) -> list[dict]:
    """Every sales deal: open, won or lost. A contact that never replied (outcome none) is not one (query.status)."""
    out = []
    for r in con.execute("SELECT id, name, props FROM object WHERE type='deal' ORDER BY id"):
        props = json.loads(r["props"])
        outcome = props.get("outcome") or "open"
        if outcome in ("open", "won", "lost"):
            out.append({"id": r["id"], "name": r["name"], "outcome": outcome, "stage": props.get("stage"),
                        "amount": _number(props.get("amount")), "close_date": props.get("close_date")})
    return out


def _deal_accounts(con) -> dict[int, int]:
    """The account each deal belongs to (its first deal_account link), so a deal row can open its company: only an
    account the account page can show (checks.lead_accounts). A deal only imported from a CRM opens nothing."""
    shown = checks.lead_accounts(con)
    return {r[0]: r[1] for r in con.execute("SELECT from_id, MIN(to_id) FROM link WHERE type='deal_account' "
                                            "GROUP BY from_id") if r[1] in shown}


def _company_accounts(con) -> dict[str, int]:
    """The account of each outreach company, by its Sellbird id, so a person's row can open their company: only an
    account the account page can show (checks.lead_accounts)."""
    shown = checks.lead_accounts(con)
    return {r[0][len("id:sellbird:"):]: r[1] for r in con.execute(
        "SELECT alias, object_id FROM alias WHERE type='account' AND alias LIKE 'id:sellbird:%'") if r[1] in shown}


def _overdue(deal: dict, today: str) -> bool:
    return deal["outcome"] == "open" and bool(deal["close_date"]) and str(deal["close_date"])[:10] < today


def _people() -> dict[str, dict]:
    return {str(p["id"]): p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, p.title, p.email, p.company_id, c.name AS company "
        "FROM prospects p LEFT JOIN companies c ON c.id=p.company_id ORDER BY p.created_at DESC, p.id")}


def _name(person: dict) -> str | None:
    return " ".join(filter(None, [person.get("first_name"), person.get("last_name")])) or None


def _person_found(con) -> dict[str, dict]:
    """The latest grade of each person's address, from person_found."""
    out = {}
    for r in con.execute("SELECT payload FROM event WHERE type='person_found' ORDER BY id"):
        p = json.loads(r["payload"])
        out[str(p.get("prospect"))] = {"email_status": p.get("status"), "sendable": p.get("sendable"),
                                       "reason": p.get("reason")}
    return out


def _drafted(con) -> dict[str, dict]:
    out = {}
    for r in con.execute("SELECT payload FROM event WHERE type='outreach_draft' ORDER BY id"):
        p = json.loads(r["payload"])
        out[p["target"]] = p
    return out


def _need_by_account(con) -> dict[int, dict | None]:
    return {r["account_id"]: r.get("need") for r in checks.rank(con, "", 1_000_000, 0)["leads"]}


def _arm_names(con) -> dict[str, str]:
    v = plan.current(con)
    return {a["id"]: plan.arm_name(v, a) for a in v["arms"]} if v else {}


def _share(part: int, whole: int) -> dict:
    return {"count": part, "of": whole, "rate": round(part / whole, 3) if whole >= analyze.MIN_N else None}


# --- Home ----------------------------------------------------------------------------------------------------


def tiles(con) -> dict:
    deals, today = _deals(con), date.today().isoformat()
    group = lambda outcome: [d for d in deals if d["outcome"] == outcome]
    still, won, lost = group("open"), group("won"), group("lost")
    late = [d for d in still if _overdue(d, today)]
    decided = len(won) + len(lost)
    return {"pipeline": {"value": sum(d["amount"] for d in still), "count": len(still)},
            "win_rate": {"won": len(won), "decided": decided,
                         "rate": round(len(won) / decided, 3) if decided >= analyze.MIN_N else None},
            "won": {"value": sum(d["amount"] for d in won), "count": len(won)},
            "overdue": {"count": len(late), "value": sum(d["amount"] for d in late)}}


def _missing_step(ready: dict) -> dict | None:
    for key, label, where in SETUP_STEPS:
        if not ready.get(key):
            return {"key": key, "label": label, "where": where}
    return None


async def _today(con, status: dict) -> dict:
    """Sent today and today's limit on the ramp, counted as the sender counts them, in the owner's time zone."""
    s = settings.current(con)
    out = {"sent": None, "limit": None, "daily_limit": None, "paused": status["paused"], "sender": login.state()}
    if s:
        st = await sb.state()
        ctx = await sendcheck.context(con, st, s, datetime.now(timezone.utc).replace(tzinfo=None))
        out.update(sent=ctx.sent_today, limit=ctx.cap, daily_limit=s["daily_limit"])
    return out


# The quote that goes with each need tier: a need sign seen for Strong and Some, the words that say the need may be
# met for that tier, and none for No need evidence found or Not checked enough. A fit-check quote is never shown here.
QUOTE_STATE = {"strong": "evidenced", "some": "evidenced", "met": "met"}
QUOTE_KIND = {"evidenced": "need", "met": "met"}


def _quote(con, account_id: int, need: dict | None) -> tuple[str | None, str | None, str | None]:
    """(quote, url, kind) matching the lead's need tier: kind 'need' or 'met', or all None."""
    state = QUOTE_STATE.get((need or {}).get("tier") or "unchecked")
    if not state:
        return None, None, None
    for finding in checks.lead_detail(con, account_id).get("needs") or []:
        if finding.get("state") == state and finding.get("quote"):
            return finding["quote"], finding.get("url"), QUOTE_KIND[state]
    return None, None, None


def top_leads(con, n: int = 5) -> list[dict]:
    out = []
    for row in checks.rank(con, "fits", n, 0)["leads"]:
        quote, url, kind = _quote(con, row["account_id"], row.get("need"))
        out.append({"account_id": row["account_id"], "name": row["name"], "domain": row["domain"],
                    "need": row.get("need"), "quote": quote, "url": url, "quote_kind": kind})
    return out


def insights(con) -> dict:
    found = analyze.patterns(con, goal="won")
    keep = lambda p: {k: p.get(k) for k in PATTERN_KEYS}
    return {"wins": [keep(p) for p in found["patterns"] if p.get("direction") == "wins more"][:3],
            "losses": [keep(p) for p in found["patterns"] if p.get("direction") == "wins less"][:3],
            "closed": found.get("closed", 0), "note": found.get("note")}


def needs_you_count(n: dict) -> int:
    """How many things need the owner: each email to approve, each reply to sort, each held email, and a missing
    setup step. The bell and the Needs you badge both show this one number."""
    return (n["approve"] + n["replies"] + sum(int(x.get("emails") or 0) for x in n["held"] or [])
            + (1 if n["setup"] else 0))


async def home(con) -> dict:
    status = await report.status(con)
    n = {"approve": status["emails"]["drafted"], "replies": replies.waiting(con),
         "held": status["held"], "setup": _missing_step(status["setup"]), "next": report.owner_next(con, status)}
    return {"tiles": tiles(con),
            "needs_you": {**n, "count": needs_you_count(n)},
            "today": await _today(con, status), "top_leads": top_leads(con), "insights": insights(con),
            "data_note": actions.DATA_NOTE}


# --- Outbound and Sequences ----------------------------------------------------------------------------------


def searches(con, limit: int = 50) -> list[dict]:
    """Company searches and list imports, newest first."""
    segments = {s["id"]: s["name"] for v in plan.approved_versions(con) for s in v["segments"]}
    out = []
    for r in con.execute("SELECT ts, type, payload FROM event WHERE type IN ('companies_found', 'list_imported') "
                         "ORDER BY id DESC LIMIT ?", (limit,)):
        p = json.loads(r["payload"])
        row = {"ts": r["ts"], "kind": "search" if r["type"] == "companies_found" else "list",
               **{k: p[k] for k in SEARCH_KEYS if k in p}}
        if p.get("segment"):
            row["segment_name"] = segments.get(p["segment"], p["segment"])
        out.append(row)
    return out


def outbound(con) -> dict:
    """The plan, with Hunter's suggestions in the owner's words (chat's suggestions name the tools Claude uses)."""
    snap = plan.snapshot(con)
    if snap.get("plan"):
        snap["suggestions"] = snap.pop("owner_suggestions")
    return {"plan": snap, "target": target.current(con), "searches": searches(con),
            "ask_claude": list(ASK_CLAUDE), "data_note": actions.DATA_NOTE}


def _first_words(text, limit: int = PREVIEW_CHARS) -> str:
    words = " ".join(str(text or "").split())
    return words if len(words) <= limit else words[:limit].rstrip() + "…"


def outgoing(con) -> dict:
    """Emails waiting for approval, grouped by company, each with its arm, and the company's need tier. Each email is
    a summary (its first words, not its body): the email page gives one whole email, so the list fits inside Claude."""
    rows = batch.drafts()
    people, drafted, need, arms = _people(), _drafted(con), _need_by_account(con), _arm_names(con)
    groups: dict = {}
    for r in rows:
        why, who = drafted.get(f"outbox:{r['id']}", {}), people.get(str(r["prospect_id"]), {})
        account = why.get("account")
        key = account if account is not None else f"company:{who.get('company_id')}"
        group = groups.setdefault(key, {"account_id": account, "company": who.get("company"),
                                        "need": need.get(account), "emails": []})
        group["emails"].append({"id": r["id"], "step": r["step"], "to": r["to_email"], "person": _name(who),
                                "subject": r["subject"], "preview": _first_words(r["body"]), "send_at": r["send_at"],
                                "arm_name": arms.get(why.get("arm"))})
    return {"groups": list(groups.values()), "total": len(rows), "data_note": actions.DATA_NOTE}


def email(con, email_id) -> dict:
    """One of Hunter's emails, whole: what the Outgoing drawer shows when it opens."""
    text = str(email_id if email_id is not None else "").strip()
    if not EMAIL_ID.fullmatch(text):
        raise ValueError("That is not an email id.")
    found = sb.rows("SELECT id, prospect_id, step, status, to_email, subject, body, send_at, sent_at FROM outbox "
                    "WHERE id=? AND campaign_id LIKE 'hunter:%'", (text,))
    if not found:
        raise ValueError("No email has that id. It may have been cancelled or drafted again.")
    r = found[0]
    who, why = _people().get(str(r["prospect_id"]), {}), _drafted(con).get(f"outbox:{r['id']}", {})
    return {"email": {"id": r["id"], "step": r["step"], "status": r["status"], "to": r["to_email"],
                      "person": _name(who), "company": who.get("company"), "account_id": why.get("account"),
                      "subject": r["subject"], "body": r["body"], "send_at": r["send_at"], "sent_at": r["sent_at"],
                      "arm_name": _arm_names(con).get(why.get("arm")), "angle": why.get("angle")},
            "data_note": actions.DATA_NOTE}


def held(con) -> dict:
    """Approved emails the sender is holding, each with its company and the sender's reason (report.held_emails)."""
    people, drafted = _people(), _drafted(con)
    rows = {r["id"]: r for r in sb.rows("SELECT id, prospect_id, step, to_email, subject, send_at FROM outbox WHERE "
                                        "status='approved' AND campaign_id LIKE 'hunter:%'")}
    out = []
    for h in report.held_emails(con):
        r = rows.get(h["id"])
        if not r:
            continue
        who = people.get(str(r["prospect_id"]), {})
        out.append({"id": r["id"], "step": r["step"], "to": r["to_email"], "person": _name(who),
                    "company": who.get("company"), "account_id": drafted.get(f"outbox:{r['id']}", {}).get("account"),
                    "subject": r["subject"], "send_at": r["send_at"], "reason": h["reason"], "since": h["since"]})
    return {"held": out, "total": len(out), "data_note": actions.DATA_NOTE}


def replies_tab(con) -> dict:
    people, done = _people(), []
    for r in con.execute("SELECT ts, payload FROM event WHERE type='reply_sorted' ORDER BY id DESC LIMIT 200"):
        p = json.loads(r["payload"])
        who = people.get(str(p["target"]).split(":", 1)[-1], {})
        done.append({"ts": r["ts"], "conversation_id": p.get("conversation"), "sort": p.get("sort"),
                     "quote": p.get("quote"), "person": _name(who), "company": who.get("company")})
    waiting, total = replies.pending(con, limit=REPLIES_SHOWN), replies.waiting(con)
    return {"waiting": waiting, "waiting_total": total, "cut": total > len(waiting), "sorted": done,
            "note": REPLIES_NOTE, "data_note": actions.DATA_NOTE}


def reports(con) -> dict:
    m = report.measures(con)
    n = m["contacted"]
    return {"contacted": n,
            "rates": [{"name": "Replied", **_share(m["replied"], n)}, {"name": "Interested", **_share(m["interested"], n)},
                      {"name": "Opted out", **_share(m["opted_out"], n)}, {"name": "Bounced", **_share(m["bounced"], n)}],
            "by_arm": m["plans"], "by_angle": m["by_angle"], "caveat": plan.CAVEAT, "need_results": needs.results(con),
            "rate_note": f"A rate is shown once at least {analyze.MIN_N} people were sent a first email."}


# --- Accounts, People, Opportunities -------------------------------------------------------------------------


def _last_checked(con) -> dict[int, str]:
    out = {}
    for r in con.execute(
        "SELECT ts, COALESCE(json_extract(payload, '$.target'), 'account:' || json_extract(payload, '$.account')) AS t "
        "FROM event WHERE type IN ('lead_checked', 'need_checked') ORDER BY id"
    ):
        target_ = str(r["t"] or "")
        if target_.startswith("account:") and target_[8:].isdigit():
            out[int(target_[8:])] = r["ts"]
    return out


def accounts(con, fit: str = "", tier: str = "", q: str = "", offset: int = 0, limit: int = PAGE_SIZE) -> dict:
    """The ranked leads (checks.rank), filtered by fit, need tier and a search of name or domain, one page at a time."""
    if tier and tier not in TIERS:
        raise ValueError(f"'{tier}' is not a need tier. Use one of: {', '.join(TIERS)}.")
    words = " ".join(str(q or "").split())[:100].lower()
    offset, limit = max(int(offset), 0), min(max(int(limit), 1), 200)
    ranked = checks.rank(con, fit, 1_000_000, 0)
    rows = ranked["leads"]
    tier_of = lambda r: (r.get("need") or {}).get("tier") or "unchecked"
    counted = Counter(tier_of(r) for r in rows)
    if tier:
        rows = [r for r in rows if tier_of(r) == tier]
    if words:
        rows = [r for r in rows if words in (r["name"] or "").lower() or words in (r["domain"] or "").lower()]
    checked = _last_checked(con)
    need_set = needs.active_set(con)
    return {"leads": [{**r, "last_checked": checked.get(r["account_id"])} for r in rows[offset:offset + limit]],
            "counts": ranked["counts"], "tier_counts": {t: counted.get(t, 0) for t in TIERS}, "total": len(rows),
            "offset": offset, "limit": limit, "need_set": need_set is not None,
            "need_signals": _need_signals(con),
            "need_met_signals": sum(s["polarity"] == "met" for s in (need_set or {}).get("signals") or []),
            "fits": list(checks.FITS), "tiers": [{"key": t, "label": TIER_LABELS[t]} for t in TIERS]}


NO_PAGE = ("Hunter has no page for this company. A company gets one once outreach finds it; a deal imported from "
           "your CRM alone does not make one.")


def _companies_of(con, account_id: int) -> set[str]:
    return {r[0][len("id:sellbird:"):] for r in con.execute(
        "SELECT alias FROM alias WHERE object_id=? AND type='account' AND alias LIKE 'id:sellbird:%'", (account_id,))}


def account(con, account_id: int) -> dict:
    """One lead: checks.lead_detail, with its need tier, its people, its emails and its replies. An account outreach
    never found (one only imported from a CRM) has no page: the owner reads that, not Sellbird's name or an id."""
    if account_id not in checks.lead_accounts(con):
        raise ValueError(NO_PAGE)
    detail = checks.lead_detail(con, account_id)
    companies = _companies_of(con, account_id)
    people = [p for p in _people().values() if p["company_id"] in companies]
    ids = [p["id"] for p in people]
    emails = sb.rows(
        "SELECT id, prospect_id, step, status, to_email, subject, send_at, sent_at FROM outbox WHERE campaign_id LIKE "
        f"'hunter:%' AND prospect_id IN ({','.join('?' * len(ids))}) ORDER BY prospect_id, step", tuple(ids)) if ids else []
    names = {str(p["id"]): _name(p) for p in people}
    sorts = {}
    for r in con.execute("SELECT payload FROM event WHERE type='reply_sorted'"):
        p = json.loads(r["payload"])
        sorts[p.get("conversation")] = p.get("sort")
    got = []
    for r in con.execute("SELECT ts, payload FROM event WHERE type='outreach_reply' ORDER BY id"):
        p = json.loads(r["payload"])
        person = str(p.get("target", "")).split(":", 1)[-1]
        if person in names:
            got.append({"received": r["ts"], "person": names[person], "conversation_id": p.get("conversation"),
                        "sort": sorts.get(p.get("conversation"))})
    found = _person_found(con)
    blank = {"email_status": None, "sendable": None, "reason": None}
    row = next((r for r in checks.rank(con, "", 1_000_000, 0)["leads"] if r["account_id"] == account_id), {})
    return {**detail, "need": row.get("need"), "need_signals": _need_signals(con), "must_met": row.get("must_met"),
            "nice_met": row.get("nice_met"), "last_checked": _last_checked(con).get(account_id),
            "people": [{"id": p["id"], "name": _name(p), "title": p["title"], "email": p["email"],
                        **blank, **found.get(str(p["id"]), {})} for p in people],
            "emails": emails, "replies": got, "data_note": actions.DATA_NOTE}


def _need_signals(con) -> int:
    """The denominator of "N of M need signs seen": the active set's need signs; a met sign is counted on its own."""
    return sum(s["polarity"] == "need" for s in (needs.active_set(con) or {}).get("signals") or [])


def people_list(con, q: str = "", only: str = "", offset: int = 0, limit: int = PAGE_SIZE) -> dict:
    """People, newest first, filtered (all, emailed, replied, not_graded) and searched by name, company or address
    here, one page at a time; each filter's count is over everyone, not only over the people shown."""
    only = str(only or "all")
    if only not in PEOPLE_FILTERS:
        raise ValueError(f"'{only}' is not a people filter. Use one of: {', '.join(PEOPLE_FILTERS)}.")
    words = " ".join(str(q or "").split())[:100].lower()
    offset, limit = max(int(offset), 0), min(max(int(limit), 1), MAX_PAGE)
    rows = list(_people().values())
    found = _person_found(con)
    emailed = {str(json.loads(r[0]).get("prospect")) for r in con.execute("SELECT payload FROM event WHERE "
                                                                          "type='outreach_sent'")}
    replied = {str(json.loads(r[0]).get("target", "")).split(":", 1)[-1] for r in con.execute(
        "SELECT payload FROM event WHERE type='outreach_reply'")}
    blank = {"email_status": None, "sendable": None, "reason": None}
    account_of = _company_accounts(con)
    everyone = [{"id": p["id"], "name": _name(p), "company": p["company"],
                 "account_id": account_of.get(str(p["company_id"])) if p["company_id"] else None,
                 "title": p["title"], "email": p["email"],
                 **blank, **found.get(str(p["id"]), {}), "emailed": str(p["id"]) in emailed,
                 "replied": str(p["id"]) in replied} for p in rows]
    kept = {"all": lambda p: True, "emailed": lambda p: p["emailed"], "replied": lambda p: p["replied"],
            "not_graded": lambda p: not p["email_status"]}[only]
    matched = [p for p in everyone if kept(p) and (not words or any(
        words in str(p[k] or "").lower() for k in ("name", "company", "email")))]
    shown = matched[offset:offset + limit]
    ungraded = sum(not p["email_status"] for p in everyone)
    counts = {"all": len(everyone), "emailed": sum(p["emailed"] for p in everyone),
              "replied": sum(p["replied"] for p in everyone), "not_graded": ungraded,
              "ungraded": ungraded}  # the old name, kept until the page reads not_graded
    return {"people": shown, "total": len(matched), "shown": len(shown), "offset": offset, "limit": limit,
            "filter": only, "q": words, "counts": counts}


def opportunities(con) -> dict:
    """Open deals with Hunter's estimate where predict gives one (chance, interval, tier and label), else none.
    predict stores its backtest as an event the first time it sees this data, as hunter_predict does."""
    today = date.today().isoformat()
    est = predict.predict(con, "deal", limit=10_000)
    by_id = {str(e["id"]): {k: e.get(k) for k in ESTIMATE_KEYS} for e in est.get("estimates") or []}
    linked = _deal_accounts(con)
    deals = [{**{k: d[k] for k in ("id", "name", "stage", "amount", "close_date")}, "account_id": linked.get(d["id"]),
              "overdue": _overdue(d, today),
              "estimate": by_id.get(str(d["id"]))} for d in _deals(con) if d["outcome"] == "open"]
    # counted here over every open deal, so the page never counts the rows it was sent
    return {"deals": deals, "open": len(deals), "overdue": sum(d["overdue"] for d in deals), "label": est.get("label"),
            "said": est.get("said"), "words": est.get("words") or predict.ESTIMATE_WORDS, "question": est.get("question")}


# --- Setup ---------------------------------------------------------------------------------------------------


def _domain(con, s: dict | None) -> dict | None:
    if not s:
        return None
    domain = s["address"].split("@", 1)[1]
    ready, why = setup.domain_ready(con, s)
    row = con.execute("SELECT ts, payload FROM event WHERE type='domain_checked' AND json_extract(payload, "
                      "'$.domain')=? ORDER BY id DESC LIMIT 1", (domain,)).fetchone()
    return {"domain": domain, "checked_at": row["ts"] if row else None, "ready": ready, "why": why,
            "results": (json.loads(row["payload"]).get("results") or []) if row else []}


def _mailbox(con, status: dict) -> dict:
    r = mailbox.record(con) or {}
    return {"kind": r.get("kind"), "address": r.get("address"), "display_name": r.get("display_name") or None,
            "connected": bool(status["setup"]["mailbox"]), "google_available": mailbox.google_available(),
            "microsoft_available": mailbox.microsoft_available(),
            "google_ready": mailbox.sign_in_ready(con, "google"),
            "microsoft_ready": mailbox.sign_in_ready(con, "microsoft"), "sign_in": mailbox.SIGN_IN.state()}


async def setup_page(con) -> dict:
    status = await report.status(con)
    s = settings.current(con)
    return {"steps": [{"key": key, "label": label, "done": bool(status["setup"].get(key)), "where": where}
                      for key, label, where in SETUP_STEPS],
            "next": report.owner_next(con, status), "checklist": status["checklist"], "settings": s, "defaults": settings.DEFAULTS,
            "max_daily": settings.MAX_DAILY,
            "mailbox": _mailbox(con, status),
            # The old key, kept until the Setup page (Task 6) reads `mailbox`.
            "gmail": {"connected": bool(status["setup"]["mailbox"]), "address": (s or {}).get("address"), "how": OLD_GMAIL_HOW},
            "domain": _domain(con, s), "needs": needs.active_set(con),
            "tiers": [{"key": t, "label": TIER_LABELS[t]} for t in TIERS],
            "min_tiers": [{"key": k, "label": label} for k, label in MIN_TIERS],
            "checks": checks.active_set(con), "paused": status["paused"], "sender": login.state()}


# --- Changes: preview, Confirm, run, and pause ---------------------------------------------------------------

ALLOWED = ("approve_emails", "save_outreach_settings", "save_needs", "resume_outreach", "start_sender")
# Whoever drives the signed-in pane: the owner, or Claude if it ignored its instructions. Hunter cannot tell which, so
# it never records the click as the owner's ('you'); batch.after_run marks approved emails with this too.
ACTOR = batch.PANE_ACTOR
# Where a dashboard preview was made, bound into the preview (actions.preview's origin), and who its Confirm is
# recorded as. A preview runs only where it was made: the pane's in the pane, the view's in the view, chat's in chat.
ORIGINS = {"pane": batch.PANE_ACTOR, "view": batch.APP_ACTOR}
# One approval in the dashboard covers at most a GTM batch's worth of emails, so the Confirm dialog can show each
# one in full inside Claude. More waiting are approved in steps.
MAX_APPROVE = plan.MAX_BATCH
MADE_IN_CHAT = "That preview was made in chat. Confirm it in chat, or preview it again here."
MADE_ELSEWHERE = "That preview was made in another dashboard window. Preview it again here."
MADE_IN_DASHBOARD = ("That preview was made in the dashboard, so only its Confirm there runs it. To run it from chat, "
                     "preview it again in chat.")
STEP_FAILED = "The step after it did not finish."
STEP_FAILED_NOTE = "Do not do it again. Check Sequences to see where things stand."


def _same_workspace() -> None:
    pinned = login.elsewhere()
    if pinned:
        raise ValueError(login.refusal(pinned))


async def preview(con, action: str, inputs, *, origin: str) -> dict:
    """The same preview chat makes. The dashboard shows its will_happen sentence; nothing changes until Confirm. The
    only thing written is the preview itself, which binds what Confirm runs. The plan's guardrails are not run here:
    they run in the sender's cycle, which pauses an arm and cancels its approved emails whatever was approved."""
    _same_workspace()
    if action not in ALLOWED:
        raise ValueError(f"The dashboard previews only {', '.join(ALLOWED)}. Ask Claude in chat for '{action}'.")
    if inputs is None:
        inputs = {}
    if not isinstance(inputs, dict):
        raise ValueError("The inputs must be an object.")
    if origin not in ORIGINS:
        raise ValueError(f"'{origin}' is not a dashboard.")
    if action == "approve_emails":
        ids = inputs.get("item_ids") or None
        if len(ids or batch.drafts()) > MAX_APPROVE:
            raise ValueError(f"Approve at most {MAX_APPROVE} emails at once. Select fewer and approve them in steps.")
        return batch.preview(con, ids, inputs.get("include") or (), origin=origin)
    return actions.preview(con, action, 0, inputs, origin=origin)


def previewed(con, preview_id: str) -> dict | None:
    """The stored preview's payload (its action, and its origin when a dashboard made it), or None."""
    number = str(preview_id).partition("-")[0]
    row = con.execute("SELECT payload FROM proposal WHERE id=? AND kind='action_preview'",
                      (int(number) if number.isdigit() else -1,)).fetchone()
    return json.loads(row["payload"]) if row else None


def previewed_action(con, preview_id: str) -> str | None:
    return (previewed(con, preview_id) or {}).get("action")


def _owner_words(then):
    """The step after a dashboard change, in the owner's words: no tool or action names, no error type."""
    if not isinstance(then, dict):
        return then
    if then.get("error"):
        return {**then, "error": STEP_FAILED, "note": STEP_FAILED_NOTE}
    if then.get("skipped"):
        return {**then, "next": batch.owner_skipped(len(then["skipped"]))}
    return then


async def run(con, preview_id: str, action: str | None = None, *, origin: str) -> dict:
    """Run a preview the owner confirmed, recorded as the dashboard that showed it. Only previews of the four
    dashboard actions that this same dashboard made; and when the page names the action it previewed, the preview
    must be for that action."""
    _same_workspace()
    if origin not in ORIGINS:
        raise ValueError(f"'{origin}' is not a dashboard.")
    found = previewed(con, preview_id)
    if found is None:
        raise ValueError("No preview has that id. Preview the action again.")
    if found.get("action") not in ALLOWED:
        raise ValueError(f"The dashboard runs only previews of {', '.join(ALLOWED)}. Ask Claude to run that one in chat.")
    if action is not None and action != found.get("action"):
        raise ValueError("That preview was made for another action. Preview it again here.")
    if not found.get("origin"):
        raise ValueError(MADE_IN_CHAT)
    if found["origin"] != origin:
        raise ValueError(MADE_ELSEWHERE)
    done = await registry.run(con, preview_id, ORIGINS[origin])
    return {**done, "then": _owner_words(done["then"])} if "then" in done else done


async def pause(reason: str = "", actor: str = ACTOR) -> dict:
    """Stop every send at once, on the workspace the sender sends from, as outreach_pause does."""
    workspace_ = login.sender_workspace() or store.active_workspace()
    with closing(store.connect(workspace_)) as con:
        st = await sb.state(workspace_)
        await sender.pause(con, st, " ".join(str(reason or "").split())[:200] or "Paused from the dashboard", actor=actor)
    return {"paused": True, "workspace": workspace_}


# --- The view inside Claude: one entry for every page, under the host's size limit -------------------------------

_READS = {"outbound": outbound, "outgoing": outgoing, "held": held, "replies": replies_tab, "reports": reports,
          "opportunities": opportunities}


async def page(con, name: str, params=None) -> dict:
    """What GET /api/<page> answers, by page name, with the workspace it describes: the same functions, so the view
    inside Claude and the browser pane show the same thing."""
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ValueError("The params must be an object.")
    if name == "home":
        out = await home(con)
    elif name == "setup":
        out = await setup_page(con)
    elif name == "accounts":
        out = accounts(con, str(params.get("fit") or ""), str(params.get("tier") or ""), str(params.get("q") or ""),
                       whole(params.get("offset")), whole(params.get("limit"), PAGE_SIZE))
    elif name == "account":
        out = account(con, _account_id(params.get("id")))
    elif name == "email":
        out = email(con, params.get("id"))
    elif name == "people":
        out = people_list(con, str(params.get("q") or ""), str(params.get("filter") or ""), whole(params.get("offset")),
                          whole(params.get("limit"), PAGE_SIZE))
    elif name in _READS:
        out = _READS[name](con)
    else:
        raise ValueError(f"'{name}' is not a dashboard page. Use one of: {', '.join(VIEW_PAGES)}.")
    return {**out, **framing(con)}


def _size(data) -> int:
    return len(json.dumps(data, ensure_ascii=False, default=str))


def _fit(plain: dict, items: list[dict], key: str, limit: int, mark: str | None = None) -> bool:
    """Cut every item's text under `key` to one same length, the longest that keeps the whole answer under the
    limit. With `mark`, each item cut says at which character. True when it then fits."""
    texts = [str(i.get(key) or "") for i in items]
    marks = [i.get(mark) for i in items] if mark else []

    def cut(n: int) -> None:
        for k, (item, text) in enumerate(zip(items, texts)):
            item[key] = text if len(text) <= n else (text[:n] if mark else text[:n].rstrip() + "…")
            if mark:
                item[mark] = n if len(text) > n else marks[k]

    low, high = 0, max((len(t) for t in texts), default=0)
    while low < high:
        mid = (low + high + 1) // 2
        cut(mid)
        if _size(plain) <= limit:
            low = mid
        else:
            high = mid - 1
    cut(low)
    return _size(plain) <= limit


def for_view(data: dict, limit: int = APP_RESULT_CHARS, too_large: str = TOO_LARGE) -> dict:
    """Data as plain JSON for the view inside Claude, under the host's limit. A company's saved pages, or the first
    words of each email in Outgoing, are cut, all to the same length (a page says where), before anything is refused."""
    plain = json.loads(json.dumps(data, ensure_ascii=False, default=str))
    if _size(plain) <= limit:
        return plain
    found = plain.get("pages") if isinstance(plain, dict) else None
    if isinstance(found, list) and found and _fit(plain, found, "text", limit, mark="text_cut_at"):
        return plain
    groups = plain.get("groups") if isinstance(plain, dict) else None
    emails = [e for g in groups or [] if isinstance(g, dict) for e in g.get("emails") or [] if "preview" in e]
    if emails and _fit(plain, emails, "preview", limit):
        return plain
    raise ValueError(too_large)
