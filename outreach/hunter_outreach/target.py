"""Who to look for: kinds of company, size, places and job titles, with the offer. Saved through a preview."""

from __future__ import annotations

import json

from hunter import checks
from hunter.store import log

from . import sb, settings


def _items(value, what: str, most: int = 5) -> list[str]:
    items = [" ".join(str(v).split()) for v in (value or []) if str(v).strip()]
    if not 1 <= len(items) <= most or any(len(i) > 60 for i in items):
        raise ValueError(f"Give 1 to {most} {what}, each up to 60 characters.")
    return items


def validate(inputs: dict) -> dict:
    inputs = inputs or {}
    offer = " ".join(str(inputs.get("offer", "")).split())
    if not 10 <= len(offer) <= 300:
        raise ValueError("Describe the offer in 10 to 300 characters.")
    size = " ".join(str(inputs.get("company_size", "")).split())
    if len(size) > 40:
        raise ValueError("Describe the company size in up to 40 characters, like 2 to 20 staff.")
    return {"industries": _items(inputs.get("industries"), "kinds of company"),
            "cities": _items(inputs.get("cities"), "places, such as Denver, CO"),
            "company_size": size, "titles": _items(inputs.get("titles"), "job titles to email"), "offer": offer}


def current(con) -> dict | None:
    row = con.execute("SELECT payload FROM event WHERE type='outreach_target' ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row["payload"]) if row else None


def _describe(con, target_id, inputs):
    from . import plan  # here, not at the top: plan uses this module's helpers

    if plan.current(con):
        raise ValueError("A plan is approved, so the target is not used: change the plan instead "
                         "(outreach_preview save_plan), or retire it (outreach_preview retire_plan).")
    t = validate(inputs)
    active = checks.active_set(con)
    fit = (f"Fit is judged by the {len(active['checks'])} active checks." if active
           else "There are no fit checks yet: save them before checking fit.")
    size = f", {t['company_size']}" if t["company_size"] else ""
    return "outreach:target", (
        f"This saves the target: {', '.join(t['industries'])} in {'; '.join(t['cities'])}{size}. Hunter emails the "
        f"{', '.join(t['titles'])}, offering: {t['offer']} {fit} Nothing is searched or sent."
    )


def _apply(con, target_id, inputs, actor):
    t = validate(inputs)
    log(con, "outreach_target", actor, **t)
    return {"target": t}


ACTIONS = {"save_target": (_describe, _apply)}


def config(con, t: dict | None = None) -> sb.SellbirdConfig:
    """Sellbird's settings object, built in code from the target (or a plan segment's) and the outreach settings."""
    t = t or current(con)
    if not t:
        raise ValueError("Save a target first (outreach_preview with save_target).")
    s = settings.current(con) or {}
    return sb.SellbirdConfig(
        persona=sb.PersonaConfig(name=s.get("sender_name", ""), company="", role="", email=s.get("address", ""),
                                 linkedin="", tone=""),
        product=sb.ProductConfig(name=t["industries"][0], description=t["offer"], pricing="", key_benefits=[],
                                 objection_responses={}),
        icp=sb.ICPConfig(industries=t["industries"], company_size=t["company_size"], titles=t["titles"],
                         geography=t["cities"]),
        compliance=sb.ComplianceConfig(postal_address=s.get("postal_address", ""),
                                       do_not_contact=s.get("do_not_contact", [])),
    )
