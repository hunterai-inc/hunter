"""Finding companies: Sellbird's discovery after the owner approves the spend, or the owner's own list."""

from __future__ import annotations

import csv
from pathlib import Path

from hunter import actions, analyze, checks, ingest
from hunter import sellbird as brain_sellbird
from hunter.store import log

from . import drafts, keychain, owner, plan, sb, target, wikidata

MAX_COMPANIES = 50
MAX_SPEND = 20.0
MAX_ROWS = 500
FREE_FIRST = ("osm", "wikidata")
MENU_FIELDS = ("key", "label", "kind", "cost_note", "free_tier", "configured", "needs_key", "env_keys", "caveat")
OSM_CREDIT = "Map data \u00a9 OpenStreetMap contributors (ODbL)."  # OpenStreetMap's licence asks for this credit
WIKIDATA = {"key": "wikidata", "label": "Wikidata", "kind": "companies", "cost_note": "free, no key", "free_tier": True,
            "configured": True, "needs_key": False, "env_keys": [], "caveat": wikidata.SKEW}


def sync(con) -> dict:
    """Bring the outreach records into the brain: companies become leads, people contacts, replies conversations."""
    return brain_sellbird.sync(con, sb.folder())


def _menu() -> dict[str, dict]:
    menu = {p["key"]: {k: p.get(k) for k in MENU_FIELDS} for p in sb.provider_menu(keychain.env().model_dump())}
    if "osm" in menu:
        menu["osm"]["credit"] = OSM_CREDIT
    return {**menu, "wikidata": dict(WIKIDATA)}


async def options(con, wikidata_search: str | None = None, *, http=None) -> dict:
    """What to plan from: sources, wins, patterns, buyer quotes, the owner's own words, the plan and its rules. Wins
    and patterns come from the CRM's and Hunter's own deals only, never from imported outbound or inbound history."""
    providers = sorted(_menu().values(), key=lambda p: (not p["configured"], p["key"] not in FREE_FIRST, p["key"]))
    wins = {}
    for dimension in ("industry", "company_size", "location"):
        try:
            wins[dimension] = analyze.win_loss(con, dimension, exclude_origins=drafts.IMPORTED)
        except (ValueError, KeyError):
            continue
    patterns = {goal: [{k: p[k] for k in ("dimension", "value", "direction", "label", "n")}
                       for p in analyze.patterns(con, goal=goal, exclude_origins=drafts.IMPORTED)["patterns"][:10]]
                for goal in ("won", "meeting", "replied")}
    out = {"plan": plan.current(con), "target": target.current(con), "providers": providers, "wins_by": wins,
           "patterns": patterns, "pattern_candidates": checks.pattern_candidates(con),
           "buyer_quotes": drafts.buyer_quotes(con), "won_deals_with_quotes": plan.won_deals_with_quotes(con),
           "owner_sources": owner.sources(con), "plan_rules": plan.RULES, "caveat": plan.CAVEAT,
           "next": "Propose a plan from these counts and quotes, then preview save_plan. For a Wikidata segment, look "
                   "up each industry with wikidata_search first. Without a plan, a single target still works."}
    if wikidata_search:
        try:
            found = await wikidata.search_labels(wikidata_search, http=http)
        except wikidata.WikidataError as error:
            out["wikidata"] = {"error": str(error)}
        else:
            out["wikidata"] = {"items": found} if found else {
                "items": [], "note": f"Wikidata found nothing for '{wikidata_search}'. Ask for other words; no id is guessed."}
    return out


def _target_event(con) -> int | None:
    row = con.execute("SELECT id FROM event WHERE type='outreach_target' ORDER BY id DESC LIMIT 1").fetchone()
    return row["id"] if row else None


def preview(con, inputs: dict) -> dict:
    """Preview a search, bound to the target as it is now: saving the target again voids the preview."""
    latest = _target_event(con)
    if latest is None:
        raise ValueError("Save a target first (outreach_preview with save_target).")
    return actions.preview(con, "find_companies", 0, {**(inputs or {}), "target_event": latest})


def _numbers(inputs: dict, most_spend: float) -> tuple[int, float]:
    try:
        count, spend = int(inputs.get("count", 30)), float(inputs.get("max_spend", 0))
    except (TypeError, ValueError):
        raise ValueError("count is a whole number and max_spend an amount in dollars.") from None
    if not 1 <= count <= MAX_COMPANIES:
        raise ValueError(f"Search for 1 to {MAX_COMPANIES} companies at a time.")
    if not 0 <= spend <= most_spend:
        raise ValueError(f"max_spend must be between 0 and {most_spend:.0f} dollars"
                         + (", the plan's spend cap." if most_spend < MAX_SPEND else "."))
    return count, spend


async def preview_segment(con, inputs: dict, *, now=None, http=None) -> dict:
    """Preview a search for one of the plan's segments. It opens the batch's split and shows it."""
    v = plan.current(con)
    seg = plan.segment(v, (inputs or {}).get("segment"))
    if seg["source"] == "owner_list":
        raise ValueError("This segment is the owner's own list: bring it in with outreach_import_list and the segment.")
    allocation = plan.open_allocation(con, now=now)
    extra = {"segment": seg["id"], "provider": seg["source"], "plan_event": v["event"],
             "allocation": allocation["allocation"]}
    if seg["source"] == "wikidata":
        extra["estimate_companies"] = await wikidata.estimate(seg["filters"], http=http)
    shown = actions.preview(con, "find_companies", 0, {**(inputs or {}), **extra})
    return {**shown, "split": plan.split_view(con, v, allocation)}


def _segment_search(con, inputs: dict) -> dict:
    v = plan.current(con)
    if not v or inputs.get("plan_event") != v["event"]:
        raise ValueError("The plan changed after this search was shown. Preview it again.")
    seg = plan.segment(v, inputs.get("segment"))
    if not any(a["segment"] == seg["id"] for a in plan.live(con, v)):
        raise ValueError(f"The segment '{seg['name']}' has no live arm, so it is not searched.")
    still = plan.open_allocation(con, create=False)
    if not still or still["allocation"] != inputs.get("allocation"):
        raise ValueError("The batch's split changed after this search was shown. Preview it again.")
    count, spend = _numbers(inputs, float(v["spend_cap"]))
    slots = sum(n for arm, n in still["slots"].items()
                if any(a["id"] == arm and a["segment"] == seg["id"] for a in v["arms"]))
    out = {"provider": seg["source"], "count": count, "max_spend": spend, "segment": seg["id"],
           "segment_name": seg["name"], "allocation": still["allocation"], "split": plan.split_view(con, v, still),
           "segment_slots": slots}
    if seg["source"] == "wikidata":
        return {**out, "label": "Wikidata", "estimate": 0.0, "filters": seg["filters"],
                "estimate_companies": inputs.get("estimate_companies")}
    menu = _menu()
    if not menu.get(seg["source"], {}).get("configured"):
        raise ValueError(f"{seg['source']} needs a key. Save it with outreach_save_key first.")
    wanted = plan.as_target(v, seg)
    queries = sb.build_queries(target.config(con, wanted), cities=wanted["cities"], limit=count)
    estimate = float(sb.estimate_cost(seg["source"], queries))
    if estimate > spend:
        raise ValueError(f"The estimated cost is ${estimate:.2f}, more than the ${spend:.2f} allowed. "
                         "Allow more, or pick a free source.")
    return {**out, "label": menu[seg["source"]]["label"], "estimate": estimate, "searches": len(queries),
            "industries": wanted["industries"], "cities": wanted["cities"]}


def _search(con, inputs: dict) -> dict:
    if "plan_event" in inputs:
        return _segment_search(con, inputs)
    if plan.current(con):
        raise ValueError("A plan is approved: search one of its segments (outreach_preview find_companies with segment).")
    provider = str(inputs.get("provider") or "osm")
    if provider == "wikidata":
        raise ValueError("A Wikidata search needs a plan segment with industry ids. Make a plan first.")
    count, spend = _numbers(inputs, MAX_SPEND)
    menu = _menu()
    if provider not in menu:
        raise ValueError(f"'{provider}' is not a search provider. Use one of: {', '.join(menu)}.")
    if not menu[provider]["configured"]:
        keys = ", ".join(menu[provider]["env_keys"] or [])
        raise ValueError(f"{menu[provider]['label']} needs a key ({keys}). Save it with outreach_save_key first.")
    t = target.current(con)
    if not t:
        raise ValueError("Save a target first (outreach_preview with save_target).")
    if inputs.get("target_event") is None:
        raise ValueError("Preview the search with outreach_preview find_companies.")
    if inputs["target_event"] != _target_event(con):
        raise ValueError("The target changed after this search was shown. Preview it again.")
    queries = sb.build_queries(target.config(con), cities=t["cities"], limit=count)
    estimate = float(sb.estimate_cost(provider, queries))
    if estimate > spend:
        raise ValueError(f"The estimated cost is ${estimate:.2f}, more than the ${spend:.2f} allowed. "
                         "Allow more, or pick a free source.")
    return {"provider": provider, "label": menu[provider]["label"], "count": count, "max_spend": spend,
            "estimate": estimate, "searches": len(queries),
            "industries": t["industries"], "cities": t["cities"]}


def _split_text(s: dict) -> str:
    split = "; ".join(f"{a['name']}: {a['share']:.0%}, {a['slots']} first emails" for a in s["split"])
    return f" This batch's split: {split}. The segment {s['segment_name']} has {s['segment_slots']} of them."


def _describe(con, target_id, inputs):
    s = _search(con, inputs)
    if s["provider"] == "wikidata":
        known = (f"Wikidata estimates {s['estimate_companies']} matching companies."
                 if s["estimate_companies"] is not None else "Wikidata did not give a count in time.")
        return "outreach:find", (
            f"Hunter will search {wikidata.describe(s['filters'])}, for up to {s['count']} companies, at a cost of "
            f"$0. {known} {wikidata.SKEW}{_split_text(s)} The companies found are saved to be checked for fit. "
            "Nothing is sent.")
    place = (" Hunter also looks up where each place is, through OpenStreetMap's free place search. " + OSM_CREDIT
             if s["provider"] == "osm" else "")
    return "outreach:find", (
        f"Hunter will search {s['label']} for {', '.join(s['industries'])} in {'; '.join(s['cities'])}, "
        f"up to {s['count']} companies a search, in {s['searches']} searches, "
        f"at an estimated cost of ${s['estimate']:.2f}, stopping at ${s['max_spend']:.2f}.{place} The companies found "
        "are saved to be checked for fit." + (_split_text(s) if "segment" in s else "") + " Nothing is sent."
    )


def _apply(con, target_id, inputs, actor):
    return {"search": _search(con, inputs)}


def _found_under(con, search: dict, provider: str, companies: list[str]) -> None:
    """Tie the companies a plan search or list found to its segment, so each can be given an arm."""
    v = plan.current(con)
    log(con, "gtm_found", "hunter", segment=search["segment"], provider=provider, companies=sorted(set(companies)),
        plan=v["plan"] if v else None, version=v["version"] if v else None)


async def _wikidata_run(con, search: dict, http=None) -> dict:
    try:
        found = await wikidata.search(search["filters"], search["count"], http=http)
    except Exception as error:  # search keeps the pages it read; anything it did not catch finds nothing
        found = {"companies": [], "pages": 0, "skipped": 0,
                 "stopped": f"The search did not finish ({type(error).__name__}: {error})."}
    st = await sb.state()
    ids, added, known = [], 0, 0
    for company in found["companies"]:
        before = await st.get_company_by_domain(company["domain"])
        ids.append(await st.add_company(sb.Company(
            name=company["name"], domain=company["domain"], website=f"https://{company['domain']}", source="wikidata",
            external_id=f"wikidata:{company['qid']}", company_size=str(company["employees"] or ""))))
        known += before is not None
        added += before is None
    summary = {"found": len(ids), "new_companies": added, "known_companies": known,
               "skipped_without_own_site": found["skipped"], "pages": found["pages"], "actual_cost": 0.0,
               "stopped": found["stopped"]}
    log(con, "companies_found", "hunter", provider="wikidata", segment=search["segment"],
        **({"error": found["stopped"]} if found["stopped"] else {}), **summary)
    _found_under(con, search, "wikidata", ids)
    con.commit()
    sync(con)
    out = {**summary, "next": "Check fit one company at a time with outreach_next_company."}
    if found["stopped"]:
        out["note"] = (f"Found {len(ids)} of the {search['count']} asked for, then stopped: {found['stopped']} Offer to "
                       "try later, or OpenStreetMap, or the owner's list.")
    return out


async def after_run(con, done: dict, *, http=None) -> dict:
    """Run the approved search, then bring the companies into the brain and tie them to the plan's segment."""
    search = done["search"]
    if search["provider"] == "wikidata":
        return await _wikidata_run(con, search, http)
    keychain.export_keys()
    st = await sb.state()
    await sb.seed_signal_catalog(st)
    await st.set_signal_status("FOUND_IN_SERP", "confirmed")  # Sellbird's discovery records nothing until one is confirmed
    wanted = plan.as_target(plan.current(con), plan.segment(plan.current(con), search["segment"])) \
        if "segment" in search else None
    config = target.config(con, wanted)
    before = {r["id"] for r in sb.rows("SELECT id FROM companies")}
    ours = f"discover:{search['provider']}"
    try:
        report = await sb.run_discovery(st, config, search["provider"],
                                        sb.build_queries(config, cities=search["cities"], limit=search["count"]),
                                        max_spend=search["max_spend"])
    except Exception as error:  # a failed search changes nothing in the brain
        log(con, "companies_found", "hunter", provider=search["provider"], segment=search.get("segment"),
            error=f"{type(error).__name__}: {error}")
        con.commit()
        return {"error": f"The search did not finish ({type(error).__name__}: {error})."}
    summary = {"found": report.found, "new_companies": report.new_companies, "known_companies": report.known_companies,
               "excluded": report.excluded, "junk": report.junk, "actual_cost": report.actual_cost,
               "stopped": report.stopped or ""}
    log(con, "companies_found", "hunter", provider=search["provider"], segment=search.get("segment"),
        errors=len(report.errors), **summary)
    if "segment" in search:
        run = getattr(report, "run_id", "") or ""
        seen = {r["company_id"] for r in sb.rows(  # (a) companies this run observed
            "SELECT DISTINCT company_id FROM observations WHERE run_id=? AND signal_code='FOUND_IN_SERP' AND "
            "company_id != ''", (run,))} if run else set()
        fresh = {r["id"] for r in sb.rows("SELECT id, source FROM companies")  # (b) new ones this provider added
                 if r["id"] not in before and r["source"] == ours}
        _found_under(con, search, search["provider"], list(seen | fresh))
    con.commit()
    sync(con)
    credit = {"credit": OSM_CREDIT} if search["provider"] == "osm" else {}
    return {**summary, "problems": list(report.errors)[:5], **credit,
            "next": "Check fit one company at a time with outreach_next_company."}


ACTIONS = {"find_companies": (_describe, _apply)}
HOOKS = {"find_companies": after_run}


async def import_list(con, path: str, segment: str | None = None) -> dict:
    """The owner's own list (a CSV or CRM export) as companies to check. Rows with no website of their own are skipped.

    With a plan approved, give the segment the list belongs to: its companies can then be given an arm.
    """
    v = plan.current(con)
    seg = plan.segment(v, segment) if v and segment else None
    if segment and not v:
        raise ValueError("There is no approved plan, so a list has no segment. Import it without one.")
    if seg:
        plan.open_allocation(con)
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError(f"There is no file at {file}.")
    with file.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        rows = [ingest.map_row("account", raw) for raw in csv.DictReader(handle, dialect=ingest.csv_dialect(file))]
    if len(rows) > MAX_ROWS:
        raise ValueError(f"The list has {len(rows)} rows. Hand over at most {MAX_ROWS} at a time.")
    st = await sb.state()
    added = known = 0
    skipped, ids = [], []
    for row in rows:
        name = " ".join(str(row.get("name") or "").split())
        domain = sb.normalize_domain(str(row.get("domain") or row.get("website") or ""))
        if not domain or not checks.own_site(domain):
            skipped.append({"name": name or "(no name)", "reason": "it has no website of its own to check"})
            continue
        before = await st.get_company_by_domain(domain)
        ids.append(await st.add_company(sb.Company(
            name=name or domain, domain=domain, website=f"https://{domain}",
            location=str(row.get("location") or row.get("city") or ""), source="import")))
        known += before is not None
        added += before is None
    log(con, "list_imported", "chat", file=file.name, added=added, known=known, skipped=len(skipped),
        segment=seg["id"] if seg else None)
    if seg:
        _found_under(con, {"segment": seg["id"]}, "owner_list", ids)
    con.commit()
    sync(con)
    out = {"added": added, "known": known, "skipped": skipped[:20],
           "next": "Check fit one company at a time with outreach_next_company."}
    if v and not seg:
        out["note"] = "These companies have no segment, so they get no arm. Import the list again with a segment."
    return out
