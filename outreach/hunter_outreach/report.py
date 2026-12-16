"""What outreach has done: the check-in, reply rates by angle, source and check, and the trial's measures.

Every number is counted here, from the outreach records and the brain's event log.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime

from hunter import analyze, checks, platforms
from hunter.store import log

from . import allocate, keychain, login, plan, sb, settings, setup, target


def _count(con, type_: str) -> int:
    return con.execute("SELECT COUNT(*) FROM event WHERE type=?", (type_,)).fetchone()[0]


def _latest_decisions(con) -> dict[str, dict]:
    out = {}
    for row in con.execute("SELECT ts, payload FROM event WHERE type='action' AND json_extract(payload, '$.target') "
                           "LIKE 'outbox:%' AND json_extract(payload, '$.action') IN ('hold_email', 'cancel_email') "
                           "ORDER BY id"):
        payload = json.loads(row["payload"])
        out[payload["target"]] = {**payload, "ts": row["ts"]}
    return out


def held_emails(con, items: list[dict] | None = None) -> list[dict]:
    """Approved emails whose latest decision is the sender's hold: id, reason and since when, oldest first."""
    if items is None:
        items = sb.rows("SELECT id, status FROM outbox WHERE campaign_id LIKE 'hunter:%'")
    decisions = _latest_decisions(con)
    out = []
    for i in items:
        d = decisions.get(f"outbox:{i['id']}", {})
        if i["status"] == "approved" and d.get("action") == "hold_email":
            out.append({"id": i["id"], "reason": d["details"]["reason"], "since": d["ts"]})
    return sorted(out, key=lambda h: (h["since"], h["id"]))


def _steps(counts: Counter, ready: dict, has_leads: bool) -> list[tuple[bool, str, str]]:
    """Each step of getting outreach going: (done, what Claude does next, the same step in the owner's words for the
    dashboard: no tool names, no file paths)."""
    return [
        (ready["settings"], "Set up outreach: ask for the sender's name, Gmail address, postal address, daily limit, "
                            "sending hours and time zone, then preview save_outreach_settings.",
         "Next, fill in your sending settings: your name, Gmail address, postal address, daily limit, sending hours and "
         "time zone. You can do it here, under Setup."),
        (ready["gmail"], "Connect Gmail: walk the owner through making a Desktop app sign-in client in Google Cloud "
                         "(docs/setup-outreach.md step 2). Consent screen: Internal for a Workspace address; for "
                         "@gmail.com, External and Publish app, or Testing with a weekly sign-in, because in Testing "
                         "Google ends the sign-in after 7 days. Then outreach_connect_gmail with the downloaded file.",
         "Next, connect Gmail: in chat, say “connect Gmail”. Claude walks you through the sign-in file you download "
         "from Google Cloud."),
        (ready["domain"], "Check the sending domain with outreach_check_domain.",
         "Next, check your sending domain: in chat, say “check my sending domain”."),
        (ready["checks"], "Propose 3 to 8 fit checks and save them with hunter_preview_action save_checks.",
         "Next, set up your fit checks: in chat, say “set up my fit checks”."),
        (ready["target"], "Make a plan: with no wins yet, read the owner's site and description "
                          "(outreach_read_own_site), then outreach_find_options and preview save_plan. A single "
                          "target (save_target) still works.",
         "Next, make a plan of who to email and what to say: in chat, say “make a plan”."),
        (has_leads, "Find companies: preview find_companies, or import the owner's list.",
         "Next, find companies to email: in chat, say “find companies”, or give Claude your own list."),
        (counts["pending_review"] + counts["approved"] + counts["sent"] > 0,
         "Check fit with outreach_next_company, find people, then draft with outreach_save_drafts.",
         "Next, check which companies fit and draft their emails: in chat, say “draft the emails for the companies "
         "that fit”."),
        (counts["approved"] + counts["sent"] > 0, "Show the batch with outreach_preview approve_emails.",
         "Next, read and approve the emails waiting for you, under Sequences, Outgoing."),
        (ready["sender_started"], "Start the sender again: its login item points at an older copy of Hunter, so it "
                                  "is not running. Preview start_sender." if ready.get("sender_stale")
                                  else "Start the sender: preview start_sender.",
         "Next, start the sender again: it is not running after an update. In chat, say “start the sender”."
         if ready.get("sender_stale") else "Next, start the sender: in chat, say “start the sender”."),
    ]


RUNNING = "Outreach is running. Read new replies with outreach_replies."
OWNER_RUNNING = "Outreach is running. To sort new replies, say “read my replies” in chat."


def _next(con, s, ready: dict, counts: Counter) -> str:
    return next((text for done, text, _ in _steps(counts, ready, bool(checks.leads(con))) if not done), RUNNING)


def owner_next(con, status_: dict) -> str:
    """The next step from status(), in the owner's words, for the dashboard. Chat keeps status()['next']."""
    e = status_["emails"]
    counts = Counter(pending_review=e["drafted"], approved=e["approved_waiting"], sent=e["sent"])
    return next((owner for done, _, owner in _steps(counts, status_["setup"], bool(checks.leads(con))) if not done),
                OWNER_RUNNING)


async def status(con) -> dict:
    s = settings.current(con)
    st = await sb.state()
    items = sb.rows("SELECT id, status FROM outbox WHERE campaign_id LIKE 'hunter:%'")
    counts = Counter(i["status"] for i in items)
    held = Counter(h["reason"] for h in held_emails(con, items))
    ready = {"settings": bool(s), "gmail": setup.connected(s), "domain": bool(s) and setup.domain_ready(con, s)[0],
             "target": target.current(con) is not None or plan.current(con) is not None,
             "checks": checks.active_set(con) is not None,
             "sender_started": (sender_state := login.state()) == "current", "sender_stale": sender_state == "stale"}
    no_keychain = bool(s) and not keychain.available()  # settings come first; then Gmail needs a keychain
    return {
        "setup": ready, "keychain": keychain.UNAVAILABLE if no_keychain else None,
        "paused": await st.get_setting("sending_paused") or None,
        "emails": {"drafted": counts["pending_review"], "approved_waiting": counts["approved"], "sent": counts["sent"],
                   "cancelled": counts["cancelled"], "failed": counts["failed"], "outcome_unknown": counts["sending"]},
        "held": [{"reason": reason, "emails": n} for reason, n in held.most_common()],
        "people": {"replied": _count(con, "outreach_reply"), "opted_out": _count(con, "outreach_opt_out"),
                   "bounced": _count(con, "outreach_bounce")},
        "unsubscribes_unmatched": [json.loads(r["payload"]) for r in con.execute(
            "SELECT payload FROM event WHERE type='outreach_unsubscribe_unmatched' ORDER BY id DESC LIMIT 20")],
        # shown until Gmail is connected, so it is still there when Claude reads the status after saving settings
        "checklist": None if ready["gmail"] else {"items": list(setup.CHECKLIST), "note": setup.NOT_ADVICE},
        "next": keychain.UNAVAILABLE if no_keychain else _next(con, s, ready, counts),
    }


def _drafts(con) -> dict[str, dict]:
    out = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_draft'"):
        payload = json.loads(row["payload"])
        out[payload["target"]] = payload
    return out


def _firsts(con) -> list[dict]:
    drafts = _drafts(con)
    out = []
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_sent' AND json_extract(payload, '$.step')=1 ORDER BY id"):
        payload = json.loads(row["payload"])
        out.append({**payload, **{k: drafts.get(payload["target"], {}).get(k) for k in ("account", "angle")}})
    return out


def _people(con, type_: str, **where) -> set[str]:
    out = set()
    for row in con.execute("SELECT payload FROM event WHERE type=?", (type_,)):
        payload = json.loads(row["payload"])
        if all(payload.get(k) == v for k, v in where.items()):
            out.add(payload["target"].split(":", 1)[1])
    return out


def _by(groups: dict[str, list[bool]]) -> list[dict]:
    if len(groups) < 2:
        return []
    tests = [checks._compare(key, key, ("this", group, ""),
                             ("the rest", [r for other, g in groups.items() if other != key for r in g], ""))
             for key, group in groups.items()]
    checks._label(tests)
    return tests


def _outcomes(con) -> tuple[set[str], set[str], set[str]]:
    """(replied, opted out, interested) people. A person who opted out is counted as neither replied nor interested,
    as in plan.counts."""
    opted = _people(con, "outreach_opt_out")
    return (_people(con, "outreach_reply") - opted, opted,
            _people(con, "reply_sorted", sort="interested") - opted)


def measures(con) -> dict:
    firsts = _firsts(con)
    replied, opted, interested = _outcomes(con)
    bounced = _people(con, "outreach_bounce")
    sources = {r["id"]: r["source"] or "unknown" for r in
               sb.rows("SELECT p.id, c.source FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    by_angle, by_source = defaultdict(list), defaultdict(list)
    for f in firsts:
        by_angle[f.get("angle") or "unknown"].append(f["prospect"] in replied)
        by_source[sources.get(f["prospect"], "unknown")].append(f["prospect"] in replied)
    return {"contacted": len(firsts), "replied": sum(f["prospect"] in replied for f in firsts),
            "opted_out": sum(f["prospect"] in opted for f in firsts),
            "interested": sum(f["prospect"] in interested for f in firsts),
            "bounced": sum(f["prospect"] in bounced for f in firsts),
            "by_angle": _by(by_angle), "by_source": _by(by_source), "by_check": checks.results(con)["checks"],
            "plans": plans(con), "sent_by_another_tool": other_tools(con)}


OTHER_TOOLS = ("Sent by another tool, from the results you imported, not by Hunter. These counts are never added to "
               "Hunter's own above, nor to a plan arm's counts or its split.")


def other_tools(con) -> dict:
    """Imported history, kept apart from Hunter's own sends: by tool, and by plan arm for the people Hunter exported."""
    by_tool, by_arm = {}, {}
    for h in platforms.history(con):
        if not h["sent"]:
            continue
        rows = [by_tool.setdefault(platforms.TOOL_NAMES[h["source"]], Counter())]
        if h["via_export"]:
            x = h["via_export"]
            rows.append(by_arm.setdefault((x["tool"], x["plan"], x["version"], x["arm"]), Counter()))
        for counted in rows:
            counted.update(sent=1, replied=h["replied"], interested=h["interested"], meetings=h["meeting"],
                           bounced=h["bounced"], opted_out=h["unsubscribed"])
    keys = ("sent", "replied", "interested", "meetings", "bounced", "opted_out")
    return {"by_tool": {tool: {k: c[k] for k in keys} for tool, c in sorted(by_tool.items())},
            "exported_plans": [{"tool": platforms.TOOL_NAMES.get(t, t), "plan_version": f"{p}.{v}", "arm": arm,
                                **{k: c[k] for k in keys}} for (t, p, v, arm), c in sorted(by_arm.items())],
            "note": OTHER_TOOLS}


def _reply_rate(c: dict) -> float | None:
    """Replied of counted, shown only from analyze.MIN_N counted people."""
    return round(c["replied"] / c["counted"], 3) if c["counted"] >= analyze.MIN_N else None


def plans(con) -> dict:
    """Plan versions and arms tried, and each arm of the latest version with its counts and label."""
    versions = plan.approved_versions(con)
    tried = {a["id"] for v in versions for a in v["arms"]}
    if not versions:
        return {"versions": 0, "arms": 0, "by_arm": [], "caveat": plan.CAVEAT}
    latest = plan.current(con) or versions[-1]
    got = plan.counts(con, latest)
    marks = plan.labels(got)
    return {"versions": len(versions), "arms": len(tried), "plan_version": f"{latest['plan']}.{latest['version']}",
            "by_arm": [{"arm": a["id"], "name": plan.arm_name(latest, a), "status": a["status"], **got[a["id"]],
                        "reply_rate": _reply_rate(got[a["id"]]), "label": marks[a["id"]]} for a in plan.arms(con, latest)],
            "caveat": plan.CAVEAT}


def _plan_counts(con) -> dict:
    """For the trial, counts only: plan versions, arms, allocations re-run from their seeds, quotes checked again."""
    versions = plan.approved_versions(con)
    logged = [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type='gtm_allocation' ORDER BY id")]
    matched = sum(allocate.allocate([(a["arm"], a["alpha"], a["beta"]) for a in x["arms"]], x["seed"], x["batch_size"],
                                    x["floor"]) == {k: x[k] for k in ("chance", "shares", "slots")} for x in logged)
    checked = found = 0
    for v in versions:
        for angle in v["angles"]:
            for part in ("pain", "proof"):
                checked += 1
                found += plan._part(con, "", angle[part], []) is not None
    return {"plan_versions": len(versions), "arms": len({a["id"] for v in versions for a in v["arms"]}),
            "allocations": len(logged), "allocations_matched_on_rerun": matched,
            "plan_quotes": checked, "plan_quotes_found_word_for_word": found}


def _wikidata_counts(con) -> dict:
    current = checks.active_set(con)
    found = readable = fitting = 0
    for row in sb.rows("SELECT id FROM companies WHERE source='wikidata'"):
        found += 1
        account = checks.account_for_company(con, row["id"])
        if account and checks.pages(con, account):  # a page record counts even after its text expired
            readable += 1
            fitting += bool(current) and checks.fit(current, checks.answers(con, account, current)) == "fits"
    return {"wikidata_companies_found": found, "wikidata_companies_readable": readable,
            "wikidata_companies_fitting": fitting}


def _ts(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole >= analyze.MIN_N else None


def trial(con) -> dict:
    """The trial's measures: counts and timings only. Nothing here names a person, address, company or quote."""
    firsts = _firsts(con)
    people = {f["prospect"] for f in firsts}
    companies = {f["account"] for f in firsts if f.get("account") is not None}
    replied, opted, interested = (group & people for group in _outcomes(con))
    marks = {}
    for row in con.execute("SELECT payload FROM event WHERE type='outreach_fit_marked' ORDER BY id"):
        payload = json.loads(row["payload"])
        marks[payload["target"]] = payload["real_fit"]
    marked = {t: v for t, v in marks.items() if int(t.split(":")[1]) in companies}
    real = sum(marked.values())
    starts = [r["ts"] for r in con.execute("SELECT ts FROM event WHERE type IN ('companies_found', 'list_imported') ORDER BY id")]
    approvals = [r["ts"] for r in con.execute("SELECT ts FROM event WHERE type='action' AND "
                                              "json_extract(payload, '$.action')='approve_emails' AND "
                                              "json_extract(payload, '$.error') IS NULL ORDER BY id")]
    batches, before = [], ""
    for approved in approvals:
        began = [s for s in starts if before < s <= approved]
        if began:
            batches.append(round((_ts(approved) - _ts(began[0])).total_seconds() / 60, 1))
        before = approved
    received = {json.loads(r["payload"])["conversation"]: r["ts"]
                for r in con.execute("SELECT ts, payload FROM event WHERE type='outreach_reply'")}
    handled = [round((_ts(r["ts"]) - _ts(received[json.loads(r["payload"])["conversation"]])).total_seconds() / 60, 1)
               for r in con.execute("SELECT ts, payload FROM event WHERE type='reply_sorted'")
               if json.loads(r["payload"])["conversation"] in received]
    return {
        "companies_contacted": len(companies), "marked_real_fit": real, "marked_not_fit": len(marked) - real,
        "fit_share": _rate(real, len(marked)),
        "people_emailed": len(people), "replied": len(replied), "reply_rate": _rate(len(replied), len(people)),
        "opted_out": len(opted), "opt_out_rate": _rate(len(opted), len(people)),
        "interested": len(interested), "interested_rate": _rate(len(interested), len(people)),
        "minutes_per_batch": batches, "minutes_per_reply": handled, **_plan_counts(con), **_wikidata_counts(con),
    }


def mark_fit(con, account_id: int, real_fit: bool) -> dict:
    """The owner's own judgment of whether a contacted company was a real fit, for the trial's fit share."""
    if not any(lead["account_id"] == account_id for lead in checks.leads(con)):
        raise ValueError(f"No company found by outreach has id {account_id}.")
    log(con, "outreach_fit_marked", "chat", target=f"account:{account_id}", real_fit=bool(real_fit))
    con.commit()
    return {"account_id": account_id, "real_fit": bool(real_fit)}
