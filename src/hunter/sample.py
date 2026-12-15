"""An invented company with known patterns planted in it, for the demo and the benchmark.

Nothing here is real. Names are made up and every domain ends in .example.
"""

from __future__ import annotations

import csv
import json
import os
import random
from contextlib import closing
from math import exp
from pathlib import Path

from . import facts, ingest, report, store

INDUSTRIES = ["logistics", "retail", "healthcare", "software", "manufacturing", "education"]
SIZES = [6, 30, 120, 600, 2400]
SOURCES = ["inbound", "outbound", "referral", "event"]
OWNERS = ["Dana", "Marcus", "Priya", "Jo", "Sam"]
COUNTRIES = ["US", "UK", "Canada", "Germany"]
AMOUNTS = [4000, 9000, 18000, 42000, 75000, 120000]
FIRST = ["Harbor", "Cedar", "Bright", "North", "Summit", "Lumen", "Atlas", "Copper", "Willow", "Granite", "Maple", "Beacon"]
SECOND = ["Freight", "Supply", "Health", "Labs", "Works", "Systems", "Retail", "Learning", "Foods", "Robotics"]

# (fact type, value, what the buyer says, chance in a won deal's call, chance in a lost deal's call)
LINES = [
    ("objection", "implementation complexity", "Honestly, the implementation looks complex for a team our size.", 0.10, 0.55),
    ("buying_reason", "faster quoting", "What we really want is to get quotes out the same day.", 0.60, 0.15),
    ("objection", "pricing", "The price is higher than we had budgeted for this year.", 0.30, 0.30),
    ("competitor", "spreadsheets", "Right now we do all of this in spreadsheets.", 0.35, 0.35),
    ("pain", "manual data entry", "My team loses hours every week to manual data entry.", 0.40, 0.40),
]

# The patterns planted on purpose. Everything else is noise.
TRUTH = [
    {"dimension": "industry", "value": "logistics", "direction": "wins more"},
    {"dimension": "company_size", "value": "1-10", "direction": "wins less"},
    {"dimension": "objection", "value": "implementation complexity", "direction": "wins less"},
    {"dimension": "buying_reason", "value": "faster quoting", "direction": "wins more"},
]


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate(folder: str | Path, seed: int = 7, deals: int = 300, accounts: int = 60) -> list[dict]:
    """Write the sample company's exports and calls into a folder. Returns the planted patterns."""
    rng = random.Random(seed)
    folder = Path(folder)
    (folder / "calls").mkdir(parents=True, exist_ok=True)
    companies = []
    for i in range(accounts):
        name = f"{rng.choice(FIRST)} {rng.choice(SECOND)} {i + 1}"
        companies.append({
            "Company name": name, "Company Domain Name": f"{ingest.slug(name).replace('_', '-')}.example",
            "Industry": rng.choice(INDUSTRIES), "Number of Employees": rng.choice(SIZES), "Country": rng.choice(COUNTRIES),
        })
    _write(folder / "accounts.csv", companies)
    rows, extracted = [], []
    for i in range(deals):
        company = rng.choice(companies)
        logit = -0.75 + 1.4 * (company["Industry"] == "logistics") - 1.6 * (company["Number of Employees"] < 11)
        closed = rng.random() < 0.8
        won = rng.random() < 1 / (1 + exp(-logit))
        stage = ("Closed Won" if won else "Closed Lost") if closed else rng.choice(["Discovery", "Proposal", "Negotiation"])
        month = rng.randint(1, 11)
        created = f"2026-{month:02d}-{rng.randint(1, 28):02d}"
        name = f"{company['Company name']} deal {i + 1}"
        rows.append({
            "Record ID": 1000 + i, "Deal Name": name, "Deal Stage": stage, "Amount": rng.choice(AMOUNTS),
            "Create Date": created, "Close Date": f"2026-{month + 1:02d}-{rng.randint(1, 28):02d}" if closed else "",
            "Deal Owner": rng.choice(OWNERS), "Lead Source": rng.choice(SOURCES),
            "Associated Company": company["Company name"], "Company Domain": company["Company Domain Name"],
            "Closed Lost Reason": rng.choice(["no decision", "chose competitor", "budget"]) if closed and not won else "",
        })
        if closed and rng.random() < 0.5:
            file = f"call-{1000 + i}.md"
            said = [(kind, value, line) for kind, value, line, if_won, if_lost in LINES if rng.random() < (if_won if won else if_lost)]
            body = "\n\n".join([
                "Rep: Thanks for making the time today. What prompted the conversation?",
                *[f"Buyer: {line}" for _, _, line in said],
                "Rep: Understood. I will send a summary and next steps.",
            ])
            (folder / "calls" / file).write_text(f"deal: {name}\ndate: {created}\ntype: call\n\n{body}\n")
            extracted.append({"file": file, "facts": [{"type": k, "value": v, "quote": line} for k, v, line in said]})
    _write(folder / "deals.csv", rows)
    (folder / "facts.json").write_text(json.dumps(extracted, indent=1))
    return TRUTH


def load(con, folder: str | Path) -> dict:
    """Import a generated sample, then record its pre-extracted facts through the normal quote check."""
    folder = Path(folder)
    summary = {
        "accounts": ingest.import_csv(con, folder / "accounts.csv", source="sample"),
        "deals": ingest.import_csv(con, folder / "deals.csv", source="sample"),
        "calls": ingest.import_conversations(con, folder / "calls", source="sample"),
    }
    refused = 0
    for entry in json.loads((folder / "facts.json").read_text()):
        row = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (f"sample:calls/{entry['file']}",)).fetchone()
        refused += len(facts.record(con, row["id"], entry["facts"], actor="demo")["refused"])
    summary["facts_refused"] = refused
    ingest.mark_demo(con)  # fix-brain (audit I7): the demo is marked by a setting, not by the source name sample
    con.commit()
    return summary


def start_demo() -> dict:
    """Switch to the demo workspace and fill it with the invented company."""
    if os.environ.get("HUNTER_WORKSPACE"):
        raise ValueError(
            "The demo cannot start while HUNTER_WORKSPACE is set, because the invented company would be loaded "
            "into that workspace."
        )
    store.set_active("demo")
    folder = store.workspace_dir() / "sample"
    generate(folder)
    with closing(store.connect()) as con:
        summary = load(con, folder)
        paths = report.write(con)
    out = {
        "workspace": "demo", "deals": summary["deals"]["rows"], "accounts": summary["accounts"]["rows"],
        "calls": summary["calls"]["files"], "report": paths["html"], "summary": paths["summary"],
        "note": "This company is invented; nothing in it is real. Call hunter_demo with action stop before loading real data.",
    }
    sender = store.home() / "outreach-sender.json"  # written by hunter-outreach's sender; read as text, never imported
    try:
        pinned = json.loads(sender.read_text()).get("workspace") if sender.exists() else None
    except (OSError, ValueError, AttributeError):
        pinned = "unknown"
    if pinned and pinned != "demo":
        out["outreach"] = (f"Hunter's outreach sender keeps sending approved emails from the '{pinned}' workspace while "
                           "the demo is on. The outreach tools refuse to work on the demo; \"pause outreach\" still "
                           "pauses that sender.")
    return out


def stop_demo() -> dict:
    """Return to the person's own data. The demo workspace is kept, apart from theirs."""
    store.set_active("default")
    return {"workspace": "default", "note": "The demo is off. Hunter is back on the person's own data."}
