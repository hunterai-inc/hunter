"""The GTM plan: who to look for, what to say, and how to split each batch between two or three ways of doing it.

A plan version is a `gtm_plan` event, saved only through a preview the owner approved. Claude
writes the words. This module checks them, and supplies every id, count, share and seed. Each
version changes one thing against its parent, the segments or the angles, so a result can be
traced to its cause. Every pain and proof quotes its source word for word.
"""

from __future__ import annotations

import hashlib
import json
import random
import secrets
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from hunter import actions, analyze, checks, facts

from . import allocate, drafts, keychain, owner, sb, target, wikidata
from hunter.store import log

STATUSES = ("live", "paused", "retired")
MAX_LIVE = 3
MAX_SEGMENTS = 3
MAX_ANGLES = 3
REPLY_WINDOW_DAYS = 14
MIN_BATCH, MAX_BATCH = 5, 50
MAX_SPEND = 20.0
SEQUENCE = {"steps": list(drafts.STEPS), "words": [drafts.WORDS[s] for s in drafts.STEPS],
            "days": [drafts.DAYS_AFTER_FIRST[s] for s in drafts.STEPS]}
INPUTS = {"new_plan", "segments", "check_set", "offer", "angles", "arms", "batch_size", "spend_cap", "seed", "based_on"}
FREE_SOURCES = ("wikidata", "osm", "owner_list")
EVIDENCE_KINDS = ("fact", "owner_page", "owner_description")
WHERE = {"fact": "buyer quote", "owner_page": "owner's page", "owner_description": "owner's description"}
CAVEAT = ("At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan "
          "beats another: telling a 3% reply rate from 6% takes about 750 emails per approach.")
RULES = (
    "A plan has 1 to 3 segments (who to look for) and 2 or 3 angles (what to say); later versions may have 1 to 3 "
    "angles. Arms are segment x angle pairs, at most 3 live.",
    "Every angle has a pain and a proof. Each cites one piece of evidence, copied word for word: "
    "{kind: fact, fact_id, quote} from a buyer quote on a won deal, or {kind: owner_page or owner_description, "
    "source_id, quote} from the owner's own site or description.",
    "Once 5 or more won deals have buyer quotes, every new angle's pain and proof cite won-deal facts.",
    "A new version changes the segments or the angles, not both. Changing the offer starts a new plan "
    "(new_plan: true).",
    "A segment's source is wikidata (filters: industries as Q-ids with labels, countries as two-letter codes, an "
    "optional employee band), osm or a paid provider with a saved key (filters: industries and cities), or "
    "owner_list (no filters).",
    "batch_size is 5 to 50 first emails; spend_cap is 0 to 20 dollars a batch. The daily limit, the floor of 20% "
    "per live arm and the 14-day reply window are not plan fields.",
)


def _digest(prefix: str, value) -> str:
    return prefix + hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:10]


def current(con) -> dict | None:
    """The approved plan version, with the id of its event, or None when no plan is approved."""
    row = con.execute("SELECT id, payload FROM event WHERE type='gtm_plan' ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    payload = json.loads(row["payload"])
    return {**payload, "event": row["id"]} if payload.get("status") == "approved" else None


def approved_versions(con) -> list[dict]:
    """Every version ever approved, oldest first, each with the id of its event."""
    return [{**json.loads(r["payload"]), "event": r["id"]} for r in con.execute(
        "SELECT id, payload FROM event WHERE type='gtm_plan' AND json_extract(payload, '$.status')='approved' "
        "ORDER BY id")]


def _next_plan(con) -> int:
    row = con.execute("SELECT MAX(json_extract(payload, '$.plan')) FROM event WHERE type='gtm_plan'").fetchone()
    return int(row[0] or 0) + 1


def pauses(con, version: dict) -> dict[str, dict]:
    """Arms of this version that a guardrail paused after it was approved: arm id -> the pause."""
    out = {}
    for row in con.execute("SELECT payload FROM event WHERE type='gtm_arm_paused' AND id > ? ORDER BY id",
                           (version["event"],)):
        paused = json.loads(row["payload"])
        if (paused.get("plan"), paused.get("version")) == (version["plan"], version["version"]):
            out.setdefault(paused["arm"], paused)
    return out


def arms(con, version: dict) -> list[dict]:
    """The version's arms with their status now: a guardrail's pause turns a live arm paused."""
    paused = pauses(con, version)
    return [{**a, "status": "paused" if a["status"] == "live" and a["id"] in paused else a["status"]}
            for a in version["arms"]]


def live(con, version: dict) -> list[dict]:
    return [a for a in arms(con, version) if a["status"] == "live"]


def won_deals_with_quotes(con) -> int:
    """Won deals with at least one buyer quote, by the rule drafts use."""
    return len({f["deal"] for f in drafts._won_facts(con)})


def _providers() -> dict[str, dict]:
    return {p["key"]: p for p in sb.provider_menu(keychain.env().model_dump())}


def _words(value, most: int) -> str:
    text = " ".join(str(value or "").split())
    return text if 1 <= len(text) <= most else ""


def _segment(s, n: int, menu: dict, problems: list) -> dict | None:
    where = f"Segment {n}"
    if not isinstance(s, dict):
        problems.append(f"{where}: give name, source, filters, size_band and titles.")
        return None
    name, source = _words(s.get("name"), 60), str(s.get("source", ""))
    size = " ".join(str(s.get("size_band", "")).split())
    found = len(problems)
    if not name:
        problems.append(f"{where}: give a name of 1 to 60 characters.")
    if len(size) > 40:
        problems.append(f"{where}: describe the size in up to 40 characters, like 50 to 500 staff.")
    try:
        titles = target._items(s.get("titles"), "job titles to email")
    except ValueError as error:
        problems.append(f"{where}: {error}")
        titles = []
    filters = {}
    try:
        if source == "wikidata":
            filters = wikidata.validate_filters(s.get("filters"))
        elif source == "owner_list":
            filters = {}
        elif source in menu:
            if not menu[source]["configured"]:
                keys = ", ".join(menu[source]["env_keys"] or [])
                problems.append(f"{where}: {menu[source]['label']} needs a key ({keys}) saved with outreach_save_key.")
            given = s.get("filters") if isinstance(s.get("filters"), dict) else {}
            filters = {"industries": target._items(given.get("industries"), "kinds of company"),
                       "cities": target._items(given.get("cities"), "places, such as Leeds")}
        else:
            problems.append(f"{where}: '{source}' is not a source. Use wikidata, owner_list or one of: {', '.join(menu)}.")
    except ValueError as error:
        problems.append(f"{where}: {error}")
    if len(problems) > found:
        return None
    clean = {"name": name, "source": source, "filters": filters, "size_band": size, "titles": titles}
    return {"id": _digest("seg-", clean), **clean}


def _part(con, where: str, part, problems: list) -> dict | None:
    """One pain or proof: its words and one piece of evidence whose quote is in its source."""
    part = part if isinstance(part, dict) else {}
    words, evidence = _words(part.get("words"), 200), part.get("evidence")
    if not words:
        problems.append(f"{where}: write it in 1 to 200 characters.")
        return None
    if not isinstance(evidence, dict) or evidence.get("kind") not in EVIDENCE_KINDS:
        problems.append(f"{where}: cite one piece of evidence of kind fact, owner_page or owner_description.")
        return None
    kind, quote = evidence["kind"], " ".join(str(evidence.get("quote", "")).split())
    if kind == "fact":
        try:
            if isinstance(evidence.get("fact_id"), bool):
                raise ValueError("a boolean is not a fact id")
            ref = int(evidence.get("fact_id"))
            found = drafts._won_facts(con, fact_id=ref)
        except (TypeError, ValueError):
            ref, found = evidence.get("fact_id"), []
        if not found:
            problems.append(f"{where}: fact {ref} is not a buyer quote from a deal you won.")
            return None
        source, clean = found[0]["quote"], {"kind": "fact", "fact_id": ref, "quote": quote}
    else:
        source = owner.text(con, evidence.get("source_id"), kind)
        if source is None:
            problems.append(f"{where}: there is no saved {WHERE[kind]} with id {evidence.get('source_id')}.")
            return None
        clean = {"kind": kind, "source_id": int(evidence["source_id"]), "quote": quote}
    problem = facts.quote_problem(quote, source, WHERE[kind])
    if problem:
        problems.append(f"{where}: {problem}")
        return None
    return {"words": words, "evidence": clean}


def _angle(con, a, n: int, problems: list) -> dict | None:
    where = f"Angle {n}"
    if not isinstance(a, dict):
        problems.append(f"{where}: give name, pain and proof.")
        return None
    name = _words(a.get("name"), drafts.MAX_ANGLE)
    if not name:
        problems.append(f"{where}: give a name of 1 to {drafts.MAX_ANGLE} characters; it is the draft's angle line.")
    pain = _part(con, f"{where}, pain", a.get("pain"), problems)
    proof = _part(con, f"{where}, proof", a.get("proof"), problems)
    if not (name and pain and proof):
        return None
    clean = {"name": name, "pain": pain, "proof": proof}
    return {"id": _digest("ang-", clean), **clean}


def _number(value, low, high, whole: bool):
    if isinstance(value, bool):
        return None
    try:
        number = int(value) if whole else float(value)
    except (TypeError, ValueError):
        return None
    if whole and float(value) != number:
        return None
    return number if low <= number <= high else None


def _no_live_again(con, parent: dict, plan_arms: list[dict], by_name: dict, problems: list) -> None:
    """Refuse to set live an arm that is not live now while its counts still break a guardrail.

    The guardrail's counts are cumulative and cannot change while the arm sends nothing, so setting it
    live would only see it paused again at once. An arm paused by the owner with harmless counts may go live.
    """
    live_now = {a["id"] for a in live(con, parent)}
    coming = [a for a in plan_arms if a["status"] == "live" and a["id"] not in live_now]
    if not coming:
        return
    got = counts(con, {"arms": coming, "reply_window_days": REPLY_WINDOW_DAYS})
    segments = {s["id"]: s["name"] for s in by_name["segment"].values()}
    angles = {a["id"]: a["name"] for a in by_name["angle"].values()}
    for a in coming:
        c = got[a["id"]]
        rule = allocate.guardrail(c["sent"], c["opted_out"], c["bounced"])
        if rule:
            problems.append(f"{segments[a['segment']]} x {angles[a['angle']]} was paused because {rule}. Its counts "
                            "still break that rule, so it cannot go live again. To try again, change its segment or "
                            "angle, which makes a new arm, or start a new plan.")


def validate(con, inputs: dict) -> dict:
    """The plan version these inputs make, checked against §7.4 of the design. Every problem is listed."""
    inputs = inputs if isinstance(inputs, dict) else {}
    problems: list[str] = []
    unknown = sorted(set(inputs) - INPUTS)
    if unknown:
        problems.append(f"Hunter does not know {', '.join(unknown)}. The daily limit, the ramp, the floor, the reply "
                        "window and the sequence are not plan fields.")
    parent = None if inputs.get("new_plan") else current(con)
    plan_id = parent["plan"] if parent else _next_plan(con)
    menu = _providers()

    given = inputs.get("segments")
    if not isinstance(given, list) or not 1 <= len(given) <= MAX_SEGMENTS:
        problems.append(f"Give 1 to {MAX_SEGMENTS} segments.")
        given = []
    segments = [_segment(s, n, menu, problems) for n, s in enumerate(given, 1)]

    given = inputs.get("angles")
    fewest = 1 if parent else 2
    if not isinstance(given, list) or not fewest <= len(given) <= MAX_ANGLES:
        problems.append(f"Give {fewest} to {MAX_ANGLES} angles." + ("" if parent else " A first plan has 2 or 3."))
        given = []
    angles = [_angle(con, a, n, problems) for n, a in enumerate(given, 1)]

    offer = _words(inputs.get("offer"), 300)
    if len(offer) < 10:
        problems.append("Describe the offer in 10 to 300 characters.")
    active = checks.active_set(con)
    if not active:
        problems.append("There are no fit checks yet. Save them with hunter_preview_action save_checks first.")
    elif inputs.get("check_set") != active["id"]:
        problems.append(f"check_set must be the active check set, {active['id']}.")
    batch_size = _number(inputs.get("batch_size"), MIN_BATCH, MAX_BATCH, whole=True)
    if batch_size is None:
        problems.append(f"batch_size is a whole number of first emails from {MIN_BATCH} to {MAX_BATCH}.")
    spend_cap = _number(inputs.get("spend_cap"), 0, MAX_SPEND, whole=False)
    if spend_cap is None:
        problems.append(f"spend_cap is an amount from 0 to {MAX_SPEND:.0f} dollars.")

    by_name = {"segment": {s["name"]: s for s in segments if s}, "angle": {a["name"]: a for a in angles if a}}
    for kind, items in (("segment", segments), ("angle", angles)):
        names = [i["name"] for i in items if i]
        if len(names) != len(set(names)):
            problems.append(f"Two {kind}s have the same name.")
    plan_arms, pairs = [], set()
    given = inputs.get("arms") if isinstance(inputs.get("arms"), list) else []
    for n, a in enumerate(given, 1):
        a = a if isinstance(a, dict) else {}
        seg, ang = by_name["segment"].get(a.get("segment")), by_name["angle"].get(a.get("angle"))
        if not seg or not ang:
            problems.append(f"Arm {n} names a segment or angle that is not in the plan.")
            continue
        if a.get("status") not in STATUSES:
            problems.append(f"Arm {n}: status is live, paused or retired.")
            continue
        if (seg["id"], ang["id"]) in pairs:
            problems.append(f"Arm {n}: two arms are the same segment and angle.")
            continue
        pairs.add((seg["id"], ang["id"]))
        plan_arms.append({"id": _digest("arm-", [plan_id, seg["id"], ang["id"]]), "segment": seg["id"],
                          "angle": ang["id"], "status": a["status"]})
    live_arms = [a for a in plan_arms if a["status"] == "live"]
    if not live_arms or len(live_arms) > MAX_LIVE:
        problems.append(f"A plan has 1 to {MAX_LIVE} live arms; this one has {len(live_arms)}.")
    for kind, items in (("segment", segments), ("angle", angles)):
        for item in items:
            if item and not any(a[kind] == item["id"] for a in live_arms):
                problems.append(f"The {kind} '{item['name']}' is used by no live arm.")

    if parent:
        _no_live_again(con, parent, plan_arms, by_name, problems)
        segment_ids = {s["id"] for s in segments if s}
        angle_ids = {a["id"] for a in angles if a}
        segments_changed = (segment_ids != {s["id"] for s in parent["segments"]}
                            or inputs.get("check_set") != parent["check_set"])
        angles_changed = angle_ids != {a["id"] for a in parent["angles"]}
        if segments_changed and angles_changed:
            problems.append("This version changes both the segments (or the fit checks) and the angles. Change one at "
                            "a time, so a result can be traced to its cause.")
        if offer and offer != parent["offer"]:
            problems.append(f"The offer differs from plan {parent['plan']}'s. A new offer starts a new plan: preview "
                            "save_plan with new_plan true.")
        if parent["sequence"] != SEQUENCE:
            problems.append("The sequence changed since this plan was approved. Start a new plan with new_plan true.")
    if won_deals_with_quotes(con) >= analyze.MIN_N:
        kept = {a["id"] for a in (parent or {}).get("angles", [])}
        for angle in angles:
            if angle and angle["id"] not in kept and any(
                    angle[part]["evidence"]["kind"] != "fact" for part in ("pain", "proof")):
                problems.append(f"Angle '{angle['name']}': with buyer quotes from {analyze.MIN_N} or more won deals, "
                                "a new angle's pain and proof cite won-deal facts.")
    if problems:
        raise ValueError("The plan was refused:\n- " + "\n- ".join(problems))
    return {
        "plan": plan_id, "version": parent["version"] + 1 if parent else 1,
        "parent": parent["version"] if parent else None, "segments": segments, "check_set": active["id"],
        "offer": offer, "angles": angles, "sequence": SEQUENCE, "arms": plan_arms, "floor": allocate.FLOOR,
        "batch_size": batch_size, "spend_cap": spend_cap, "reply_window_days": REPLY_WINDOW_DAYS,
        "seed": inputs.get("seed"),
    }


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _when(text: str) -> datetime:
    """sendcheck._when, the one time parser for outreach (imported here: sendcheck's imports reach this module)."""
    from . import sendcheck

    return sendcheck._when(text)


def _who(con, type_: str) -> dict[str, list[dict]]:
    """Person id -> every payload of this event type about them (targets are 'prospect:<id>')."""
    out = defaultdict(list)
    for row in con.execute("SELECT payload FROM event WHERE type=? ORDER BY id", (type_,)):
        payload = json.loads(row["payload"])
        out[str(payload["target"]).split(":", 1)[1]].append(payload)
    return out


def drafted_arms(con) -> dict[str, dict]:
    """Outbox target -> its draft's arm and plan version, for drafts made under a plan."""
    out = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_draft' AND "
                           "json_extract(payload, '$.arm') IS NOT NULL ORDER BY id"):
        payload = json.loads(row["payload"])
        out[payload["target"]] = {"arm": payload["arm"], "plan_version": payload.get("plan_version")}
    return out


def counts(con, version: dict, now: datetime | None = None) -> dict[str, dict]:
    """Each arm's counts, from the event log and the outreach records. See §8.1 of the design.

    sent: people whose first email went on the arm. counted: of those, people whose reply window closed
    (14 days after their last email, with none still waiting) and whose reply, if any, is sorted.
    interested: counted people with a reply sorted interested. failures: the other counted people,
    opt-outs included. Bounces are left out of alpha and beta and count only for the guardrail.
    """
    now = now or _utcnow()
    out = {a["id"]: {"sent": 0, "counted": 0, "interested": 0, "failures": 0, "replied": 0, "opted_out": 0,
                     "bounced": 0} for a in sorted(version["arms"], key=lambda a: a["id"])}
    drafted = drafted_arms(con)
    firsts: dict[str, str] = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_sent' AND "
                           "json_extract(payload, '$.step')=1 ORDER BY id"):
        payload = json.loads(row["payload"])
        arm = (drafted.get(payload["target"]) or {}).get("arm")
        if arm in out:
            firsts.setdefault(str(payload["prospect"]), arm)
    last = {str(r["prospect_id"]): r for r in sb.rows(
        "SELECT prospect_id, MAX(sent_at) AS last, SUM(status IN ('approved', 'sending')) AS waiting FROM outbox "
        "WHERE campaign_id LIKE 'hunter:%' GROUP BY prospect_id")}
    replies, opted, bounced = _who(con, "outreach_reply"), _who(con, "outreach_opt_out"), _who(con, "outreach_bounce")
    sorts = {p["conversation"]: p["sort"] for ps in _who(con, "reply_sorted").values() for p in ps}
    window = timedelta(days=version.get("reply_window_days", REPLY_WINDOW_DAYS))
    for person, arm in firsts.items():
        c = out[arm]
        c["sent"] += 1
        conversations = [r.get("conversation") or "" for r in replies.get(person, [])]
        if person in opted:
            c["opted_out"] += 1
        elif conversations:
            c["replied"] += 1
        if person in bounced:
            c["bounced"] += 1
            continue
        row = last.get(person) or {}
        if row.get("waiting") or not row.get("last") or _when(row["last"]) + window > now:
            continue  # still inside the reply window: left out, interested or not
        if person not in opted and any(conv and conv not in sorts for conv in conversations):
            continue  # a reply nobody has sorted yet keeps the person out
        c["counted"] += 1
        c["interested"] += person not in opted and any(sorts.get(conv) == "interested" for conv in conversations)
    for c in out.values():
        c["failures"] = c["counted"] - c["interested"]
        c["alpha"], c["beta"] = 1 + c["interested"], 1 + c["failures"]
    return out


def allocations(con, version: dict) -> list[dict]:
    """Every allocation logged for this plan version, oldest first."""
    return [json.loads(r["payload"]) for r in con.execute(
        "SELECT payload FROM event WHERE type='gtm_allocation' AND json_extract(payload, '$.plan')=? AND "
        "json_extract(payload, '$.version')=? ORDER BY id", (version["plan"], version["version"]))]


def _closed(con) -> set[str]:
    """Allocations a batch preview was approved under."""
    return {r[0] for r in con.execute(
        "SELECT json_extract(payload, '$.inputs.allocation') FROM event WHERE type='action' AND "
        "json_extract(payload, '$.action')='approve_emails' AND json_extract(payload, '$.error') IS NULL") if r[0]}


def open_allocation(con, *, now: datetime | None = None, create: bool = True) -> dict | None:
    """The split for the batch being built: the open allocation, or a new one. None when no plan is approved.

    An allocation opens at the first batch step after the last approved batch and is reused until a
    batch preview under it is approved. A new plan version voids it. Refused, with the reason, when the
    fit checks changed, every arm is paused, or the counting fails: a batch never opens without a split.
    """
    v = current(con)
    if not v:
        return None
    active = checks.active_set(con)
    if not active or active["id"] != v["check_set"]:
        raise ValueError("The fit checks changed after the plan was approved. Preview a plan version naming the "
                         "new check set before the next batch.")
    logged = allocations(con, v)
    if logged and logged[-1]["allocation"] not in _closed(con):
        return logged[-1]
    if not create:
        return None
    live_arms = live(con, v)
    if not live_arms:
        raise ValueError("Every arm of the plan is paused, so no batch can open. outreach_plan shows which rules "
                         "fired; preview a version with a new segment or angle, or retire_plan.")
    try:
        got = counts(con, v, now)
        arms_in = [(a["id"], got[a["id"]]["alpha"], got[a["id"]]["beta"]) for a in live_arms]
        seed = int(v["seed"]) + len(logged)
        split = allocate.allocate(arms_in, seed, v["batch_size"], v["floor"])
    except Exception as error:  # no split, no batch
        raise ValueError(f"Hunter could not count the arms ({type(error).__name__}: {error}), so no batch opens.") from error
    number = len(logged) + 1
    payload = {"allocation": f"{v['plan']}.{v['version']}.{number}", "plan": v["plan"], "version": v["version"],
               "number": number, "seed": seed, "batch_size": v["batch_size"], "floor": v["floor"],
               "arms": [{"arm": arm, "alpha": alpha, "beta": beta} for arm, alpha, beta in arms_in], **split}
    log(con, "gtm_allocation", "hunter", **payload)
    con.commit()
    return payload


def _sellbird_ids(con, account_id: int) -> set[str]:
    return {r[0][len("id:sellbird:"):] for r in con.execute(
        "SELECT alias FROM alias WHERE object_id=? AND type='account' AND alias LIKE 'id:sellbird:%'", (account_id,))}


def segment_of(con, account_id: int) -> str | None:
    """The segment the company was last found under (gtm_found), or None."""
    mine = _sellbird_ids(con, account_id)
    for row in con.execute("SELECT payload FROM event WHERE type='gtm_found' ORDER BY id DESC"):
        payload = json.loads(row["payload"])
        if mine & set(payload.get("companies") or []):
            return payload["segment"]
    return None


def assignments(con) -> dict[int, dict]:
    """Account id -> its latest gtm_assigned payload."""
    out = {}
    for row in con.execute("SELECT payload FROM event WHERE type='gtm_assigned' ORDER BY id"):
        payload = json.loads(row["payload"])
        out[payload["account"]] = payload
    return out


def _arm_view(v: dict, arm: dict, allocation: str) -> dict:
    segments, angles = names(v)
    return {"arm": arm["id"], "plan_version": f"{v['plan']}.{v['version']}", "allocation": allocation,
            "segment": segments[arm["segment"]], "angle": angles[arm["angle"]]}


def assign(con, account_id: int, *, now: datetime | None = None) -> dict | None:
    """The arm a company's emails go out on, chosen once and logged. None when no plan is approved.

    Among the live arms of the company's segment, the one with the most slots left in the open
    allocation; a tie is drawn from the allocation's seed and the company's id. With no slot left,
    the company waits for the next batch. A company that keeps its arm opens the next batch when its
    own has closed, so its drafts can go in that one.
    """
    v = current(con)
    if not v:
        return None
    live_arms = {a["id"]: a for a in live(con, v)}
    mine = assignments(con).get(account_id)
    if mine and mine["arm"] in live_arms:
        open_allocation(con, now=now)  # a draft context is a batch step: if its batch closed, the next one opens
        return _arm_view(v, live_arms[mine["arm"]], mine["allocation"])
    name = con.execute("SELECT name FROM object WHERE id=?", (account_id,)).fetchone()
    name = name["name"] if name else f"Company {account_id}"
    segment = segment_of(con, account_id)
    if segment not in {s["id"] for s in v["segments"]}:
        raise ValueError(f"{name} was found before this plan, or under a segment it no longer has, so it has no arm. "
                         "Bring it in again as a list under a current segment (outreach_import_list with segment).")
    candidates = [a for a in live_arms.values() if a["segment"] == segment]
    if not candidates:
        raise ValueError(f"{name}'s segment has no live arm, so it waits.")
    allocation = open_allocation(con, now=now)
    used = defaultdict(int)
    for row in con.execute("SELECT json_extract(payload, '$.arm') FROM event WHERE type='gtm_assigned' AND "
                           "json_extract(payload, '$.allocation')=?", (allocation["allocation"],)):
        used[row[0]] += 1
    left = {a["id"]: allocation["slots"].get(a["id"], 0) - used[a["id"]] for a in candidates}
    most = max(left.values())
    if most <= 0:
        raise ValueError(f"{name} waits for the next batch: every arm of its segment has used its slots in this one.")
    tied = sorted(arm for arm, n in left.items() if n == most)
    chosen = tied[0] if len(tied) == 1 else random.Random(f"{allocation['seed']}:{account_id}").choice(tied)
    log(con, "gtm_assigned", "hunter", target=f"account:{account_id}", account=account_id, arm=chosen,
        allocation=allocation["allocation"], plan=v["plan"], version=v["version"],
        **({"replaces": mine["arm"]} if mine else {}))  # a company moves only when its arm is no longer live
    con.commit()
    return _arm_view(v, live_arms[chosen], allocation["allocation"])


async def guard(con, st=None, now: datetime | None = None) -> dict:
    """The guardrails. An arm that broke one is paused; approved emails on any arm not live are cancelled.

    Runs in every sender cycle after the inbox is read and before any send, and after a plan is saved or
    retired. With no plan approved, every approved email drafted on an arm is cancelled. Emails drafted
    without a plan are left alone.
    """
    st = st or await sb.state()
    v = current(con)
    keep, paused = set(), []
    if v:
        got = counts(con, v, now)
        for arm in live(con, v):
            c = got[arm["id"]]
            rule = allocate.guardrail(c["sent"], c["opted_out"], c["bounced"])
            if rule:
                paused.append((arm, rule, c))
            else:
                keep.add(arm["id"])
    drafted = drafted_arms(con)
    waiting = [r for r in sb.rows("SELECT id FROM outbox WHERE status='approved' AND campaign_id LIKE 'hunter:%'")
               if f"outbox:{r['id']}" in drafted and drafted[f"outbox:{r['id']}"]["arm"] not in keep]
    stopping = {arm["id"] for arm, _, _ in paused}
    for arm, rule, c in paused:  # logged before the cancels, so a failure part way still leaves the arm paused
        log(con, "gtm_arm_paused", "hunter", plan=v["plan"], version=v["version"], arm=arm["id"], rule=rule,
            sent=c["sent"], opted_out=c["opted_out"], bounced=c["bounced"],
            cancelled=sum(drafted[f"outbox:{r['id']}"]["arm"] == arm["id"] for r in waiting))
    con.commit()
    cancelled = 0
    for row in waiting:
        arm = drafted[f"outbox:{row['id']}"]["arm"]
        reason = ("Its arm was paused by a guardrail" if arm in stopping or (v and arm in pauses(con, v))
                  else "Its arm is no longer live in the plan")
        if await sb.cancel_approved(st, row["id"], reason):  # not one the sender has claimed since
            actions.record_decision(con, "cancel_email", f"outbox:{row['id']}", reason=reason)
            cancelled += 1
    return {"paused": [{"arm": arm["id"], "rule": rule} for arm, rule, _ in paused], "cancelled": cancelled}


def arm_is_live(con, target: str) -> bool:
    """False when the email was drafted on an arm that is not live now. True for one drafted without a plan."""
    drafted = drafted_arms(con).get(target)
    if not drafted:
        return True
    v = current(con)
    return bool(v) and drafted["arm"] in {a["id"] for a in live(con, v)}


async def after_change(con, done: dict) -> dict:
    """After a plan is saved or retired: cancel at once the approved emails on arms that are no longer live."""
    return await guard(con)


def segment(version: dict, given) -> dict:
    """A segment of this version, named by its name or id, that has a live arm."""
    found = next((s for s in version["segments"] if given in (s["id"], s["name"])), None)
    if not found:
        raise ValueError(f"The plan has no segment '{given}'. Use one of: "
                         f"{', '.join(s['name'] for s in version['segments'])}.")
    return found


def split_view(con, version: dict, allocation: dict) -> list[dict]:
    """The batch's split, arm by arm: its share and slots, with the names the owner reads."""
    out = []
    for a in arms(con, version):
        if a["id"] not in allocation["slots"]:
            continue
        stopped = a["status"] != "live"  # paused after the allocation opened: no slots, and not in the shares shown
        out.append({"arm": a["id"], "name": arm_name(version, a), "status": a["status"],
                    "share": 0.0 if stopped else allocation["shares"].get(a["id"], 0.0),
                    "slots": 0 if stopped else allocation["slots"].get(a["id"], 0)})
    return out


def as_target(version: dict, seg: dict) -> dict:
    """A segment searched through Sellbird's discovery, in the shape of a saved target."""
    return {"industries": seg["filters"]["industries"], "cities": seg["filters"]["cities"],
            "company_size": seg["size_band"], "titles": seg["titles"], "offer": version["offer"]}


def next_split(con, version: dict, now: datetime | None = None) -> dict:
    """The split the next allocation would give, from the counts now and its seed. Nothing is logged."""
    got = counts(con, version, now)
    arms_in = [(a["id"], got[a["id"]]["alpha"], got[a["id"]]["beta"]) for a in live(con, version)]
    if not arms_in:
        return {"chance": {}, "shares": {}, "slots": {}}
    seed = int(version["seed"]) + len(allocations(con, version))
    return allocate.allocate(arms_in, seed, version["batch_size"], version["floor"])


TOO_FEW = "too few to tell"  # the chance of being best below LABEL_MIN, in the owner's words
LABEL_MIN = 30  # counted first emails on each side before an arm's label may be strong, or its chance a percentage
LABELS_NOTE = (f"The split was adaptive: more first emails went to the approach doing better, and these counts are "
               f"read every time the plan is opened. So a label is at most preliminary, and the chance of being best "
               f"reads \"{TOO_FEW}\", until each approach compared has {LABEL_MIN} counted first emails.")


def labels(got: dict[str, dict]) -> dict[str, str]:
    """Each arm against the rest, on interested of counted, with Hunter's usual test, floor (5 a side) and correction
    (Benjamini-Hochberg), as analyze labels a pattern. The allocation steered these counts and they are read at every
    look, so strong also needs LABEL_MIN counted on each side; below it, strong reads preliminary."""
    groups = {arm: [True] * c["interested"] + [False] * c["failures"] for arm, c in got.items()}
    if len(groups) < 2:
        return dict.fromkeys(groups, "insufficient data")
    rest = {arm: [x for other, g in groups.items() if other != arm for x in g] for arm in groups}
    tests = [checks._compare(arm, arm, ("this", group, ""), ("the rest", rest[arm], ""))
             for arm, group in groups.items()]
    checks._label(tests)
    out = {}
    for t in tests:
        enough = min(len(groups[t["key"]]), len(rest[t["key"]])) >= LABEL_MIN
        out[t["key"]] = "preliminary" if t["label"] == "strong" and not enough else t["label"]
    return out


async def view(con, *, now: datetime | None = None) -> dict:
    """What outreach_plan shows: the guardrails run first, so an arm that broke one is paused, then the snapshot."""
    await guard(con, now=now)
    out = snapshot(con, now=now)
    out.pop("owner_suggestions", None)  # the dashboard's words; chat has the suggestions Claude acts on
    return out


def _guardrail_word(arm: dict, c: dict, paused: dict) -> str:
    """The rule that paused the arm; for a live arm breaking one now, that the next guardrail run pauses it."""
    if arm["id"] in paused:
        return paused[arm["id"]]["rule"]
    rule = allocate.guardrail(c["sent"], c["opted_out"], c["bounced"]) if arm["status"] == "live" else None
    return f"breaks a rule, paused at the sender's next cycle: {rule}" if rule else "ok"


def snapshot(con, *, now: datetime | None = None) -> dict:
    """The plan and how each arm is doing, the open or next split, Hunter's suggestions and the caveat. It only
    reads: it never runs the guardrails (the dashboard shows this; outreach_plan shows view)."""
    v = current(con)
    if not v:
        return {"plan": None, "versions_tried": len(approved_versions(con)), "caveat": CAVEAT,
                "next": "There is no approved plan. Ask for the owner's website and two or three sentences on who they "
                        "sell to, save them with outreach_read_own_site, then use outreach_find_options and preview "
                        "save_plan."}
    got = counts(con, v, now)
    notes, owner_notes = [], []  # what Claude acts on, and the same in the owner's words (no tool or action names)
    try:
        is_open = open_allocation(con, create=False)
    except ValueError:  # the fit checks changed: the view is read-only, so it falls back to the next split
        is_open = None
        notes.append("The check set changed after this plan was approved, so no batch opens until a new plan version "
                     "names the new check set. Preview save_plan with it.")
        owner_notes.append("Your fit checks changed after this plan was approved, so no new batch starts until the "
                           "plan is updated to use them. Ask Claude to update the plan.")
    today = next_split(con, v, now)  # the chance is always from today's counts
    slots = (is_open or today)["slots"]  # the slots are the open batch's, once one is open
    marks, paused = labels({a["id"]: got[a["id"]] for a in live(con, v)}), pauses(con, v)
    enough = min((got[a["id"]]["counted"] for a in live(con, v)), default=0) >= LABEL_MIN
    rows, suggestions, owner_suggestions = [], notes, owner_notes
    for a in arms(con, v):
        c, chance = got[a["id"]], today["chance"].get(a["id"])
        shown = chance if chance is None or enough else TOO_FEW  # never a percentage from a handful
        rows.append({"arm": a["id"], "name": arm_name(v, a), "status": a["status"], **c,
                     "chance_of_being_best_from_these_counts": shown, "label": marks.get(a["id"], "insufficient data"),
                     "guardrail": _guardrail_word(a, c, paused),
                     "next_slots": slots.get(a["id"], 0)})
        if a["id"] in paused:
            suggestions.append(f"The guardrail paused {arm_name(v, a)} ({paused[a['id']]['rule']}). Preview a version "
                               "with a new segment or angle to replace it, or retire_plan.")
            owner_suggestions.append(f"Hunter paused {arm_name(v, a)} because of {paused[a['id']]['rule']}. Ask Claude "
                                     "to replace it with a new group of companies or a new angle, or to end the plan.")
        elif chance is not None and allocate.retire_suggested(c["counted"], chance):
            suggestions.append(f"Hunter suggests retiring {arm_name(v, a)}: {c['counted']} counted first emails and a "
                               f"{chance:.0%} chance of being best, from these counts. Preview a version without it.")
            owner_suggestions.append(f"Hunter suggests dropping {arm_name(v, a)}: {c['counted']} counted first emails "
                                     f"and a {chance:.0%} chance of being best, from these counts. Ask Claude for a "
                                     "plan without it.")
    everything_paused = not live(con, v)
    return {"plan": {k: v[k] for k in ("plan", "version", "parent", "segments", "offer", "angles", "batch_size",
                                       "spend_cap", "check_set")},
            "arms": rows, "split": "open" if is_open else "next", "suggestions": suggestions,
            "owner_suggestions": owner_suggestions,
            "versions_tried": len(approved_versions(con)), "caveat": CAVEAT, "labels_note": LABELS_NOTE,
            "next": ("Every arm is paused: preview a version with a new segment or angle, or retire_plan."
                     if everything_paused else
                     "Read each arm's counts with the owner, with the label and the caveat. To change one thing, "
                     "preview save_plan; to run the next batch, preview find_companies with a segment.")}


def _kept_counts(con, version: dict, parent: dict | None) -> dict[str, dict]:
    if not parent:
        return {}
    before = counts(con, parent)
    return {a["id"]: before[a["id"]] for a in version["arms"] if a["id"] in before}


def basis(con, version: dict, parent: dict | None) -> dict:
    """The counts that justified the plan: wins, buyer quotes, labelled patterns, and each kept arm's counts. Patterns
    come from the CRM's and Hunter's own deals only, never from imported outbound or inbound history."""
    found = drafts._won_facts(con)
    patterns = []
    for goal in ("won", "meeting", "replied"):
        patterns += [{"goal": goal, **{k: p[k] for k in ("dimension", "value", "direction", "label", "n")}}
                     for p in analyze.patterns(con, goal=goal, exclude_origins=drafts.IMPORTED)["patterns"][:5]]
    return {"won_deals_with_quotes": len({f["deal"] for f in found}), "buyer_quotes": len(found),
            "patterns": patterns, "arms": _kept_counts(con, version, parent)}


def _source_text(version: dict, evidence: dict) -> str:
    if evidence["kind"] == "fact":
        return f"a buyer on a won deal (fact {evidence['fact_id']})"
    return "your description" if evidence["kind"] == "owner_description" else f"your page (source {evidence['source_id']})"


def names(version: dict) -> tuple[dict, dict]:
    return {s["id"]: s for s in version["segments"]}, {a["id"]: a for a in version["angles"]}


def arm_name(version: dict, arm: dict) -> str:
    segments, angles = names(version)
    return f"{segments[arm['segment']]['name']} x {angles[arm['angle']]['name']}"


def _segment_text(s: dict) -> str:
    if s["source"] == "wikidata":
        where = wikidata.describe(s["filters"])
    elif s["source"] == "owner_list":
        where = "companies from your own list"
    else:
        where = f"{', '.join(s['filters']['industries'])} in {'; '.join(s['filters']['cities'])}, from {s['source']}"
    size = f", {s['size_band']}" if s["size_band"] else ""
    return f"{s['name']}: {where}{size}; Hunter emails the {', '.join(s['titles'])}"


def _sentence(con, v: dict, parent: dict | None) -> str:
    replacing = (f", replacing version {parent['version']}" if parent and parent["plan"] == v["plan"] else
                 f", a new plan replacing plan {parent['plan']}" if parent else "")
    parts = [f"This approves plan {v['plan']} version {v['version']}{replacing}."]
    parts.append("Segments: " + "; ".join(_segment_text(s) for s in v["segments"]) + ".")
    parts.append(f"Fit checks: set {v['check_set']}. Offer: {v['offer']}")
    for a in v["angles"]:
        pain, proof = a["pain"], a["proof"]
        parts.append(f"Angle \"{a['name']}\": pain \"{pain['words']}\", quoting \"{pain['evidence']['quote']}\" from "
                     f"{_source_text(v, pain['evidence'])}; proof \"{proof['words']}\", quoting "
                     f"\"{proof['evidence']['quote']}\" from {_source_text(v, proof['evidence'])}.")
    parts.append("Arms: " + "; ".join(f"{arm_name(v, a)} ({a['status']})" for a in v["arms"]) + ".")
    if parent:
        was = pauses(con, parent)
        for a in v["arms"]:
            if a["status"] == "live" and a["id"] in was:
                p = was[a["id"]]
                parts.append(f"The guardrail paused {arm_name(v, a)} ({p['rule']}). Its counts no longer break "
                             "that rule, so this version sets it live again.")
        gone = [a for a in live(con, parent) if a["id"] not in {x["id"] for x in v["arms"] if x["status"] == "live"}]
        if gone:
            parts.append("Approved emails on arms that are no longer live are cancelled before anything else is sent.")
            got, chance = counts(con, parent), next_split(con, parent)["chance"]
            for a in gone:
                c, p = got[a["id"]], chance.get(a["id"], 0.0)
                if not allocate.retire_suggested(c["counted"], p):
                    parts.append(f"The counts do not show {arm_name(parent, a)} doing worse: {c['counted']} counted "
                                 f"first emails and a {p:.0%} chance of being best, from these counts.")
    parts.append(f"Each batch has {v['batch_size']} first emails, and its searches may spend up to "
                 f"${v['spend_cap']:.2f}. Every live arm gets at least {allocate.FLOOR:.0%} of each batch; the split "
                 f"follows interested replies once each person's {REPLY_WINDOW_DAYS}-day reply window closes.")
    parts.append(CAVEAT + " Nothing is searched or sent.")
    return " ".join(parts)


def _latest(con) -> int:
    """The id of the newest gtm_plan event whatever its status, or 0 when there is none."""
    return con.execute("SELECT COALESCE(MAX(id), 0) FROM event WHERE type='gtm_plan'").fetchone()[0]


def _bound(con, inputs: dict) -> None:
    if "seed" not in inputs or "based_on" not in inputs:
        raise ValueError("Preview the plan with outreach_preview save_plan.")
    if inputs["based_on"] != _latest(con):
        raise ValueError("The plan changed after this was shown. Preview it again.")


def preview(con, inputs: dict) -> dict:
    """Preview a plan version, bound to the plan approved now. Code adds the seed; the preview shows the whole plan."""
    inputs = {**(inputs or {}), "seed": secrets.randbelow(2**31)}
    inputs["based_on"] = _latest(con)
    shown = actions.preview(con, "save_plan", 0, inputs)
    return {**shown, "plan": validate(con, inputs), "caveat": CAVEAT}


def _describe(con, target_id, inputs):
    _bound(con, inputs)
    v = validate(con, inputs)
    return "outreach:plan", _sentence(con, v, current(con))


def _preview_id(con, inputs: dict) -> str | None:
    """The id of the preview being run now: its proposal was marked used a moment ago, in this transaction."""
    row = con.execute("SELECT id, created_at, payload FROM proposal WHERE kind='action_preview' AND title='save_plan'"
                      " AND status='used' AND json_extract(payload, '$.inputs.seed')=? ORDER BY id DESC LIMIT 1",
                      (inputs["seed"],)).fetchone()
    if not row:
        return None
    return f"{row['id']}-{actions._digest(row['id'], row['created_at'], json.loads(row['payload']))}"


def _apply(con, target_id, inputs, actor):
    _bound(con, inputs)
    v = validate(con, inputs)
    before = current(con)
    v["basis"] = basis(con, v, before)
    if before:  # logged first, so the newest gtm_plan event is always the approved version
        log(con, "gtm_plan", actor, plan=before["plan"], version=before["version"], status="retired",
            replaced_by={"plan": v["plan"], "version": v["version"]})
    log(con, "gtm_plan", actor, **v, status="approved", preview_id=_preview_id(con, inputs))
    return {"plan": v["plan"], "version": v["version"]}


def retire_preview(con) -> dict:
    now = current(con)
    if not now:
        raise ValueError("There is no approved plan to retire.")
    return actions.preview(con, "retire_plan", 0, {"event": now["event"]})


def _retire_describe(con, target_id, inputs):
    now = current(con)
    if not now:
        raise ValueError("There is no approved plan to retire.")
    if inputs.get("event") != now["event"]:
        raise ValueError("The plan changed after this was shown. Preview it again.")
    return "outreach:plan", (
        f"This retires plan {now['plan']} version {now['version']} and stops planning. Approved emails on its arms that "
        "have not gone are cancelled before anything else is sent. Outreach goes back to one target, saved with "
        "save_target. Past plans stay in the reports. Nothing is sent.")


def _retire_apply(con, target_id, inputs, actor):
    now = current(con)
    log(con, "gtm_plan", actor, plan=now["plan"], version=now["version"], status="retired", replaced_by=None)
    return {"retired": {"plan": now["plan"], "version": now["version"]}}


ACTIONS = {"save_plan": (_describe, _apply), "retire_plan": (_retire_describe, _retire_apply)}


HOOKS = {"save_plan": after_change, "retire_plan": after_change}
