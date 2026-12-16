"""Drafting in chat: what Claude writes one company's three emails from, and what a draft must pass to be saved.

Hunter saves a draft only when every quote it cites is where it says, Sellbird's style rules
pass, and Sellbird's pre-send check passes on the exact text that will be sent, footer included.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from hunter import analyze, checks, facts, ingest
from hunter.store import log

from . import owner, sb, settings

STEPS = (1, 2, 3)
DAYS_AFTER_FIRST = {1: 0, 2: 3, 3: 7}
WORDS = {1: 60, 2: 50, 3: 30}  # Sellbird's word caps for each step (its style rules enforce them)
BUYER_TYPES = ("buying_reason", "pain", "decision_criterion")
MAX_BUYER_QUOTES = 15
MAX_ANGLE = 120
RULES = (
    "Write three emails: step 1, then follow-ups 2 and 3. Step 1 has at most 60 words, step 2 at most 50, step 3 at most 30.",
    "A subject has at most 6 words. Do not open with I or We. At most one question mark. No dashes between words, "
    "no exclamation marks, no lists.",
    "Hunter adds the sign-off, the postal address and the opt-out line. Do not write them.",
    "Each email lists its sources: {kind: site, url, quote} copied word for word from a page above, or "
    "{kind: buyer, fact_id, quote} copied from a buyer quote above.",
    "The three emails together cite at least one site quote, and at least one buyer quote when there are any. "
    "Step 1 gives the angle, why this company, in up to 120 characters.",
)
PLAN_RULE = ("Under a plan, step 1's angle is the arm's angle name, exactly, and the emails cite the arm's pain or proof "
             "as a source: {kind: buyer, fact_id, quote} for a fact, or {kind: owner_page or owner_description, "
             "source_id, quote} for the owner's own words.")
NEED_RULE = ("Need evidence is quoted from this company's own site: cite it as a site source if you use it. Never "
             "mention a sign that was not seen, never say the company needs or will buy anything, and take a need "
             "caution as a reason for care, not a pitch.")


def _won_facts(con, limit: int | None = None, fact_id: int | None = None) -> list[dict]:
    """Facts of the buyer-quote kind on won deals. The one rule for what counts as a buyer quote."""
    marks = ",".join("?" * len(BUYER_TYPES))
    sql = ("SELECT f.id, f.object_id, f.predicate, f.value, f.quote FROM fact f JOIN object o ON o.id=f.object_id"
           " WHERE o.type='deal' AND json_extract(o.props, '$.outcome')='won'"
           f" AND f.status IN ('extracted', 'confirmed', 'observed') AND f.predicate IN ({marks})")
    args: list = list(BUYER_TYPES)
    if fact_id is not None:
        sql += " AND f.id=?"
        args.append(fact_id)
    sql += " ORDER BY f.status='confirmed' DESC, f.id DESC"
    if limit:
        sql += " LIMIT ?"
        args.append(limit)
    return [{"fact_id": r["id"], "deal": r["object_id"], "type": r["predicate"], "value": r["value"],
             "quote": r["quote"]} for r in con.execute(sql, args)]


def buyer_quotes(con) -> list[dict]:
    """What buyers of won deals said, word for word, for the draft to build on."""
    return _won_facts(con, limit=MAX_BUYER_QUOTES)


# deals imported from other tools (by their stored origin, not their source name) never feed drafting
IMPORTED = analyze.IMPORTED_ORIGINS


OTHER_COMPANY = "the address Hunter found belongs to a person Sellbird keeps at another company"


def _found(con, account_id: int) -> tuple[dict | None, dict | None]:
    """Hunter's latest find for this company, and the person it names when that person is Sellbird's person at this
    company. Sellbird keeps one person per address, so an address shared by two companies is the other company's
    person: then there is no person here (fail closed)."""
    row = con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.target')=?"
                      " ORDER BY id DESC LIMIT 1", (f"account:{account_id}",)).fetchone()
    found = json.loads(row["payload"]) if row else None
    if not found or not found["sendable"] or not found["prospect"]:
        return found, None
    people = sb.rows("SELECT id, first_name, last_name, email, title, company_id FROM prospects WHERE id=?",
                     (found["prospect"],))
    if not people or checks.account_for_company(con, people[0]["company_id"]) != account_id:
        return found, None
    return found, {k: v for k, v in people[0].items() if k != "company_id"}


def _person(con, account_id: int) -> dict | None:
    return _found(con, account_id)[1]


def footer(s: dict) -> str:
    sign = s["sender_name"] + (f"\n{s['signature']}" if s["signature"] else "")
    return f"{sign}\n\n{s['postal_address']}\n{s['opt_out_line']}"


def compose(body: str, s: dict) -> str:
    return f"{body.rstrip()}\n\n{footer(s)}"


def _ready(con, account_id: int) -> tuple[dict, dict, dict]:
    s = settings.current(con)
    if not s:
        raise ValueError("Save the outreach settings first.")
    detail = checks.lead_detail(con, account_id)
    person = _person(con, account_id)
    if not person:
        raise ValueError(f"{detail['name']} has no person with an address that can be emailed. "
                         + _why_no_person(con, account_id))
    return s, detail, person


def _why_no_person(con, account_id: int) -> str:
    """The reason from Hunter's latest find, and what would unblock it; or, when nobody was looked for, the step."""
    from . import people

    found, _ = _found(con, account_id)
    if not found:
        return "Use outreach_find_person first."
    if found["sendable"] and found["prospect"]:
        return f"{OTHER_COMPANY[0].upper()}{OTHER_COMPANY[1:]}. {people.unblock(con)}"
    reason = (found.get("reason") or "Hunter's last search found no address it may email").rstrip(".")
    return f"{reason}. {people.unblock(con)}"


def _arm_out(arm: dict) -> dict:
    return {"id": arm["arm"], "plan_version": arm["plan_version"], "segment": arm["segment"]["name"],
            "angle": arm["angle"]["name"], "pain": arm["angle"]["pain"], "proof": arm["angle"]["proof"]}


def context(con, account_id: int, *, now: datetime | None = None) -> dict:
    from . import batch, plan, sendcheck  # here, not at the top: plan reads this module's constants

    s, detail, person = _ready(con, account_id)
    arm = plan.assign(con, account_id, now=now)  # None without a plan; refused when the company must wait
    angles = [{k: p[k] for k in ("dimension", "value", "won", "n", "label")}
              for p in analyze.patterns(con, goal="won", exclude_origins=IMPORTED)["patterns"] if p["direction"] == "wins more"][:5]
    out = {
        "account_id": account_id, "company": detail["name"], "person": person,
        "fit": [{k: c.get(k) for k in ("question", "answer", "quote")} for c in detail["checks"]],
        "pages": detail["pages"], "note": detail["note"], "buyer_quotes": buyer_quotes(con), "won_patterns": angles,
        "offer": (checks.active_set(con) or {}).get("offer", ""), "rules": RULES, "footer_added": footer(s),
        # who else emailed this person, from the results imported from other tools: say so, never repeat their pitch
        "also_contacted": batch.contacted_canonical(con).get(sendcheck.canonical(person["email"]), []),
    }
    if arm:
        out.update(arm=_arm_out(arm), offer=plan.current(con)["offer"], rules=(*RULES, PLAN_RULE))
    # only what was seen, with its quote: a sign not seen never reaches the drafter
    seen = [n for n in detail["needs"] if n["state"] in ("evidenced", "met")]
    out["need_evidence"] = [{"signal": n["question"], "quote": n["quote"], "url": n["url"]}
                            for n in seen if n["state"] == "evidenced"]
    out["need_caution"] = [{"signal": n["question"], "quote": n["quote"], "url": n["url"]}
                           for n in seen if n["state"] == "met"]
    if detail["needs"]:
        out["rules"] = (*out["rules"], NEED_RULE)
    return out


def _arm(con, account_id: int) -> dict | None:
    """The live arm this company was given by its draft context, or None without a plan. Refused when it has none."""
    from . import plan

    v = plan.current(con)
    if not v:
        return None
    mine = plan.assignments(con).get(account_id)
    live = {a["id"]: a for a in plan.live(con, v)}
    if mine and mine["arm"] not in live:
        raise ValueError("This company's arm is no longer live under the plan: its arm is no longer live; ask for its "
                         "draft context again (outreach_draft_context).")
    if not mine:
        raise ValueError("Ask for this company's draft context first (outreach_draft_context): it gives the company "
                         "its arm under the plan.")
    return _arm_out(plan._arm_view(v, live[mine["arm"]], mine["allocation"]))


def _cites(source: dict, evidence: dict) -> bool:
    """True when a draft's source is the arm's pain or proof evidence."""
    if evidence["kind"] == "fact":
        same = source.get("kind") == "buyer" and str(source.get("fact_id")) == str(evidence["fact_id"])
    else:
        same = source.get("kind") == evidence["kind"] and str(source.get("source_id")) == str(evidence["source_id"])
    cited, wanted = (" ".join(str(q or "").lower().split()) for q in (source.get("quote"), evidence.get("quote")))
    return same and bool(cited) and bool(wanted) and (cited in wanted or wanted in cited)


def _source_problem(con, account_id: int, domain: str, source: dict) -> str | None:
    kind, quote = source.get("kind"), str(source.get("quote", ""))
    if kind == "site":
        want = checks._url_key(str(source.get("url", "")))
        page = next((p for p in checks.pages(con, account_id)
                     if checks._url_key(p["url"]) == want and checks.on_site(p["url"], domain)), None)
        if not page:
            return f"No saved page of this company's own site has the url {source.get('url')}"
        return facts.quote_problem(quote, page["text"], "page")
    if kind == "buyer":
        try:
            found = _won_facts(con, fact_id=int(source.get("fact_id")))
        except (TypeError, ValueError):
            found = []
        if not found:
            return f"Fact {source.get('fact_id')} is not a quote from a deal you won."
        return facts.quote_problem(quote, found[0]["quote"], "buyer quote")
    if kind in ("owner_page", "owner_description"):
        text = owner.text(con, source.get("source_id"), kind)
        if text is None:
            return f"There is no saved {kind.replace('_', ' ')} with id {source.get('source_id')}."
        return facts.quote_problem(quote, text, "owner's own words")
    return ("Each source is kind site (url, quote), buyer (fact_id, quote), or owner_page or owner_description "
            "(source_id, quote)")


def _problems(con, account_id: int, s: dict, detail: dict, person: dict, by_step: dict,
              arm: dict | None = None) -> list[str]:
    lead = next(l for l in checks.leads(con) if l["account_id"] == account_id)
    domain = ingest.norm_domain(lead["domain"])
    names = tuple(n for n in (detail["name"], person["first_name"], person["last_name"]) if n)
    problems, kinds, cited = [], set(), []
    angle = " ".join(str(by_step[1].get("angle", "")).split())
    if not 1 <= len(angle) <= MAX_ANGLE:
        problems.append(f"Step 1 needs an angle of 1 to {MAX_ANGLE} characters.")
    if arm and angle != arm["angle"]:
        problems.append(f"Step 1's angle must be this company's arm's angle: {arm['angle']}")
    for step in STEPS:
        e = by_step[step]
        subject, body = " ".join(str(e.get("subject", "")).split()), str(e.get("body", "")).strip()
        problems += [f"Step {step}: {p}" for p in
                     sb.style_problems(subject, body, kind="cold", step=step, names=names, last=step == STEPS[-1])]
        verdict = sb.pre_send_check(person["email"], subject, compose(body, s), prospect=None, kind="sequence",
                                    postal_address=s["postal_address"], do_not_contact=s["do_not_contact"])
        problems += [f"Step {step}: {r}" for r in verdict.reasons]
        for source in e.get("sources") or []:
            problem = _source_problem(con, account_id, domain, source if isinstance(source, dict) else {})
            if problem:
                problems.append(f"Step {step}: {problem}")
            else:
                kinds.add(source["kind"])
                cited.append(source)
    if "site" not in kinds:
        problems.append("Cite at least one quote from this company's own site.")
    if buyer_quotes(con) and "buyer" not in kinds:
        problems.append("Cite at least one buyer quote from the brain.")
    if arm and not any(_cites(c, arm[part]["evidence"]) for c in cited for part in ("pain", "proof")):
        problems.append("Cite the arm's pain or proof, with its quote, in at least one email.")
    return problems


async def save(con, account_id: int, emails: list[dict], *, now: datetime | None = None) -> dict:
    s, detail, person = _ready(con, account_id)
    by_step = {int(e.get("step") or 0): e for e in (emails or []) if isinstance(e, dict)}
    if len(emails or []) != len(STEPS) or sorted(by_step) != list(STEPS):
        raise ValueError("Give exactly three emails, with steps 1, 2 and 3.")
    arm = _arm(con, account_id)
    problems = _problems(con, account_id, s, detail, person, by_step, arm)
    if problems:
        return {"saved": False, "problems": problems}
    existing = sb.rows("SELECT id, status FROM outbox WHERE prospect_id=? AND campaign_id LIKE 'hunter:%'",
                       (person["id"],))
    if any(r["status"] not in ("pending_review", "cancelled") for r in existing):
        raise ValueError(f"{person['email']} already has approved or sent emails. A new draft cannot replace them.")
    st = await sb.state()
    waiting = [r["id"] for r in existing if r["status"] == "pending_review"]
    # cancelled only while still waiting, all or none: an approval that landed since the read is never overwritten
    if waiting and not await sb.cancel_drafts(st, waiting, "replaced by a newer draft"):
        raise ValueError(f"The drafts to {person['email']} changed while this one was saved (approved or cancelled "
                         "meanwhile). Nothing was saved; check outreach_status before drafting again.")
    start = now or datetime.now(timezone.utc).replace(tzinfo=None)
    campaign = f"hunter:{account_id}:{len(existing) // len(STEPS) + 1}"
    angle = " ".join(str(by_step[1]["angle"]).split())
    items = []
    for step in STEPS:
        e = by_step[step]
        send_at = (start + timedelta(days=DAYS_AFTER_FIRST[step])).isoformat(timespec="seconds")
        item = await st.add_outbox_item(
            prospect_id=person["id"], to_email=person["email"], subject=" ".join(str(e["subject"]).split()),
            body=compose(str(e["body"]).strip(), s), send_at=send_at, status="pending_review",
            campaign_id=campaign, step=step, kind="sequence")
        if not item:
            raise ValueError("This draft was already saved. Show the batch with outreach_preview approve_emails.")
        log(con, "outreach_draft", "agent", target=f"outbox:{item}", account=account_id, prospect=person["id"],
            step=step, angle=angle, sources=e.get("sources") or [],
            **({"arm": arm["id"], "plan_version": arm["plan_version"]} if arm else {}))
        items.append({"id": item, "step": step, "send_from": send_at})
    con.commit()
    return {"saved": True, "items": items,
            "next": "Draft the next company, or show the batch with outreach_preview approve_emails."}
