"""Finding companies: Sellbird's discovery after the owner approves the spend, or the owner's own list."""

from __future__ import annotations

import csv
from pathlib import Path

from hunter import actions, analyze, checks, ingest
from hunter import sellbird as brain_sellbird
from hunter.store import log

from . import keychain, sb, target

MAX_COMPANIES = 50
MAX_SPEND = 20.0
MAX_ROWS = 500
FREE_FIRST = ("osm",)
MENU_FIELDS = ("key", "label", "kind", "cost_note", "free_tier", "configured", "needs_key", "env_keys", "caveat")


def sync(con) -> dict:
    """Bring the outreach records into the brain: companies become leads, people contacts, replies conversations."""
    return brain_sellbird.sync(con, sb.folder())


def _menu() -> dict[str, dict]:
    return {p["key"]: {k: p.get(k) for k in MENU_FIELDS} for p in sb.provider_menu(keychain.env().model_dump())}


def options(con) -> dict:
    """Where companies can come from, and what the owner's wins have in common, for proposing a target."""
    providers = sorted(_menu().values(), key=lambda p: (not p["configured"], p["key"] not in FREE_FIRST, p["key"]))
    wins = {}
    for dimension in ("industry", "company_size", "location"):
        try:
            wins[dimension] = analyze.win_loss(con, dimension)
        except (ValueError, KeyError):
            continue
    return {"target": target.current(con), "providers": providers, "wins_by": wins,
            "pattern_candidates": checks.pattern_candidates(con),
            "next": "Propose a target from what the wins have in common, then preview save_target. To search, preview "
                    "find_companies with a provider, a count and the most the owner allows to spend."}


def _target_event(con) -> int | None:
    row = con.execute("SELECT id FROM event WHERE type='outreach_target' ORDER BY id DESC LIMIT 1").fetchone()
    return row["id"] if row else None


def preview(con, inputs: dict) -> dict:
    """Preview a search, bound to the target as it is now: saving the target again voids the preview."""
    latest = _target_event(con)
    if latest is None:
        raise ValueError("Save a target first (outreach_preview with save_target).")
    return actions.preview(con, "find_companies", 0, {**(inputs or {}), "target_event": latest})


def _search(con, inputs: dict) -> dict:
    provider = str(inputs.get("provider") or "osm")
    try:
        count, spend = int(inputs.get("count", 30)), float(inputs.get("max_spend", 0))
    except (TypeError, ValueError):
        raise ValueError("count is a whole number and max_spend an amount in dollars.") from None
    if not 1 <= count <= MAX_COMPANIES:
        raise ValueError(f"Search for 1 to {MAX_COMPANIES} companies at a time.")
    if not 0 <= spend <= MAX_SPEND:
        raise ValueError(f"max_spend must be between 0 and {MAX_SPEND:.0f} dollars.")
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


def _describe(con, target_id, inputs):
    s = _search(con, inputs)
    place = (" Hunter also looks up where each place is, through OpenStreetMap's free place search."
             if s["provider"] == "osm" else "")
    return "outreach:find", (
        f"Hunter will search {s['label']} for {', '.join(s['industries'])} in {'; '.join(s['cities'])}, "
        f"up to {s['count']} companies a search, in {s['searches']} searches, "
        f"at an estimated cost of ${s['estimate']:.2f}, stopping at ${s['max_spend']:.2f}.{place} The companies found "
        "are saved to be checked for fit. Nothing is sent."
    )


def _apply(con, target_id, inputs, actor):
    return {"search": _search(con, inputs)}


async def after_run(con, done: dict) -> dict:
    """Run the approved search with Sellbird's discovery, then bring the companies into the brain."""
    search = done["search"]
    keychain.export_keys()
    st = await sb.state()
    await sb.seed_signal_catalog(st)
    await st.set_signal_status("FOUND_IN_SERP", "confirmed")  # Sellbird's discovery records nothing until one is confirmed
    try:
        report = await sb.run_discovery(st, target.config(con), search["provider"],
                                        sb.build_queries(target.config(con), cities=search["cities"], limit=search["count"]),
                                        max_spend=search["max_spend"])
    except Exception as error:  # a failed search changes nothing in the brain
        log(con, "companies_found", "hunter", provider=search["provider"], error=f"{type(error).__name__}: {error}")
        con.commit()
        return {"error": f"The search did not finish ({type(error).__name__}: {error})."}
    summary = {"found": report.found, "new_companies": report.new_companies, "known_companies": report.known_companies,
               "excluded": report.excluded, "junk": report.junk, "actual_cost": report.actual_cost,
               "stopped": report.stopped or ""}
    log(con, "companies_found", "hunter", provider=search["provider"], errors=len(report.errors), **summary)
    con.commit()
    sync(con)
    return {**summary, "problems": list(report.errors)[:5],
            "next": "Check fit one company at a time with outreach_next_company."}


ACTIONS = {"find_companies": (_describe, _apply)}
HOOKS = {"find_companies": after_run}


async def import_list(con, path: str) -> dict:
    """The owner's own list (a CSV or CRM export) as companies to check. Rows with no website of their own are skipped."""
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError(f"There is no file at {file}.")
    with file.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        rows = [ingest.map_row("account", raw) for raw in csv.DictReader(handle, dialect=ingest.csv_dialect(file))]
    if len(rows) > MAX_ROWS:
        raise ValueError(f"The list has {len(rows)} rows. Hand over at most {MAX_ROWS} at a time.")
    st = await sb.state()
    added = known = 0
    skipped = []
    for row in rows:
        name = " ".join(str(row.get("name") or "").split())
        domain = sb.normalize_domain(str(row.get("domain") or row.get("website") or ""))
        if not domain or not checks.own_site(domain):
            skipped.append({"name": name or "(no name)", "reason": "it has no website of its own to check"})
            continue
        before = await st.get_company_by_domain(domain)
        await st.add_company(sb.Company(name=name or domain, domain=domain, website=f"https://{domain}",
                                        location=str(row.get("location") or row.get("city") or ""), source="import"))
        known += before is not None
        added += before is None
    log(con, "list_imported", "chat", file=file.name, added=added, known=known, skipped=len(skipped))
    con.commit()
    sync(con)
    return {"added": added, "known": known, "skipped": skipped[:20],
            "next": "Check fit one company at a time with outreach_next_company."}
