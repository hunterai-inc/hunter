"""Invented deals whose true chances are known, for the prediction benchmark. Nothing here is real.

In the world with a signal, a deal's chance at creation is σ(−1 + 1.2·[industry is logistics] +
0.8·[a competitor was named]), and won deals close sooner than lost ones (10 to 60 days against
20 to 120), so days open carries a signal too. In the world with none, every deal's chance is σ(−1)
and every deal closes in 10 to 120 days.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta
from pathlib import Path

from hunter import facts, ingest, predict

INDUSTRIES = ["logistics", "retail", "healthcare", "software"]
COMPETITOR = "We are also looking at another vendor for this."
CALM = "We talked through the rollout plan and the timing."
WON_DAYS, LOST_DAYS, ANY_DAYS = (10, 60), (20, 120), (10, 120)
FIRST = date(2024, 1, 1)
MONTHS = 24


def _cycles(signal: bool) -> tuple[tuple[int, int], tuple[int, int]]:
    return (WON_DAYS, LOST_DAYS) if signal else (ANY_DAYS, ANY_DAYS)


def chance_at_creation(industry: str, competitor: bool, signal: bool) -> float:
    logit = -1.0 + ((1.2 * (industry == "logistics") + 0.8 * competitor) if signal else 0.0)
    return 1.0 / (1.0 + math.exp(-logit))


def true_chance(p: float, days_open: int, signal: bool) -> float:
    """The chance a deal is won given it is still open after days_open: Bayes over how long each side takes."""
    (wl, wh), (ll, lh) = _cycles(signal)
    still = lambda lo, hi: min(max((hi - days_open) / (hi - lo), 0.0), 1.0)
    won, lost = p * still(wl, wh), (1.0 - p) * still(ll, lh)
    return won / (won + lost) if won + lost else p


def deals(seed: int, decided: int, signal: bool = True) -> tuple[list[dict], str]:
    """Deals created over 24 months until `decided` of them are decided by the end. Returns them and the end day."""
    rng = random.Random(seed)
    end = FIRST + timedelta(days=MONTHS * 30)
    out: list[dict] = []
    while sum(d["closed"] is not None for d in out) < decided:
        i = len(out)
        industry, competitor = rng.choice(INDUSTRIES), rng.random() < 0.4
        p = chance_at_creation(industry, competitor, signal)
        won = int(rng.random() < p)
        lo, hi = _cycles(signal)[0 if won else 1]
        created = FIRST + timedelta(days=rng.randrange(MONTHS * 30 - 10))
        closed = created + timedelta(days=rng.randrange(lo, hi))
        out.append({"id": f"S{i}", "name": f"Synthetic deal {i}", "industry": industry, "competitor": competitor,
                    "chance": p, "created": created, "called": created + timedelta(days=5),
                    "closed": closed if closed <= end else None, "won": won if closed <= end else None})
    return out, end.isoformat()


def units(rows: list[dict], leak: bool = False) -> list[predict.Unit]:
    """The deals as units. With leak, decided deals carry final_value, equal to the outcome and filled in only at close."""
    out = []
    for d in rows:
        features = [
            predict.Feature("industry", d["industry"], None, "record_snapshot"),
            predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN),
            predict.Feature("competitor", "present" if d["competitor"] else "absent", d["called"].isoformat(),
                            "conversation_date", "fact"),
        ]
        if leak and d["won"] is not None:
            features.append(predict.Feature("final_value", float(d["won"]), None, "record_snapshot", "band"))
        out.append(predict.Unit(d["id"], d["name"], d["created"].isoformat(),
                                d["closed"].isoformat() if d["closed"] else None, d["won"], features))
    return out


def fresh(seed: int, n: int, signal: bool, after: str, age: int = 30) -> list[tuple[predict.Unit, str, float]]:
    """New deals created after `after`, each with the day it is estimated (age days open) and its true chance then."""
    rng = random.Random(seed + 10_000)
    start = date.fromisoformat(after)
    out = []
    for i in range(n):
        industry, competitor = rng.choice(INDUSTRIES), rng.random() < 0.4
        created = start + timedelta(days=rng.randrange(1, 60))
        row = {"id": f"F{i}", "name": f"Fresh deal {i}", "industry": industry, "competitor": competitor,
               "created": created, "called": created + timedelta(days=5), "closed": None, "won": None}
        p = chance_at_creation(industry, competitor, signal)
        out.append((units([row])[0], (created + timedelta(days=age)).isoformat(), true_chance(p, age, signal)))
    return out


def load(con, rows: list[dict], folder: Path) -> None:
    """Put the deals into a Hunter store the way a person's would arrive: an export, then calls read with quotes."""
    ingest.import_rows(con, "deal", [{
        "_id": d["id"], "name": d["name"], "industry": d["industry"], "create_date": d["created"].isoformat(),
        "close_date": d["closed"].isoformat() if d["closed"] else "",
        "stage": ("Closed Won" if d["won"] else "Closed Lost") if d["won"] is not None else "Proposal",
    } for d in rows], "synthetic")
    calls = Path(folder) / "calls"
    calls.mkdir(parents=True, exist_ok=True)
    for d in rows:
        line = COMPETITOR if d["competitor"] else CALM
        (calls / f"{d['id']}.md").write_text(f"deal: {d['id']}\ndate: {d['called'].isoformat()}\ntype: call\n\nBuyer: {line}\n")
    ingest.import_conversations(con, calls, source="synthetic")
    for d in rows:
        row = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (f"synthetic:calls/{d['id']}.md",)).fetchone()
        found = [{"type": "competitor", "value": "another vendor", "quote": COMPETITOR}] if d["competitor"] else []
        facts.record(con, row["id"], found, actor="bench")
