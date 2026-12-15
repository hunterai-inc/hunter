"""Measure Hunter's estimated chances against known truth and against public data.

Usage:
  uv run python bench/predict/run.py --quick    # part 1 only: invented deals, no download
  uv run python bench/predict/run.py            # parts 1 and 2: also UCI Bank Marketing, downloaded once

Part 1 builds invented deals whose true chances are known, in a world with a planted signal and a
world with none, and reports per size how often each tier was used, how often the answer was
insufficient data, the mean gap between Hunter's estimate and the true chance, and the Brier skill.
In the world with no signal, a run labelled backtested is a false alarm. Part 2 replays UCI Bank
Marketing's real phone calls as outreach prospects. Prints JSON: numbers only, no rows or values.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import data  # noqa: E402
import synthetic  # noqa: E402

from hunter import predict, store  # noqa: E402

SIZES = (15, 30, 60, 120, 300, 600)
BANK_SIZES = (100, 200, 400, 1000)
TIMED = 2000


def judged(found: list[predict.Unit], kind: str, as_of: str, excluded: set[str]) -> tuple[dict, predict.Fitted, str, str]:
    """The backtest, the fit on everything decided by as_of, and the tier and label Hunter would show."""
    bt = predict.backtest_units(found, kind, as_of, excluded)
    fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of), kind, excluded)
    tier, label, _ = predict.tier_and_label(fitted, bt)
    return bt, fitted, tier, label


def one_run(seed: int, size: int, signal: bool) -> dict:
    rows, as_of = synthetic.deals(seed, size, signal)
    found = synthetic.units(rows)
    excluded = {e["dimension"] for e in predict.guard(found)[0]}
    bt, fitted, tier, label = judged(found, "deal", as_of, excluded)
    gap = None
    if tier != "none":
        gaps = []
        for unit, when, truth in synthetic.fresh(seed, 200, signal, as_of):
            preds = predict.predict_unit(fitted, unit, when)
            gaps.append(abs(preds.get(tier, preds["T0"])[0] - truth))
        gap = statistics.fmean(gaps)
    return {"tier": tier, "label": label, "gap": gap, "skill": bt["tiers"].get(tier, {}).get("skill")}


def summarise(runs: list[dict]) -> dict:
    gaps = [r["gap"] for r in runs if r["gap"] is not None]
    skills = [r["skill"] for r in runs if r["skill"] is not None]
    return {
        "runs": len(runs),
        "tier_used": {t: sum(r["tier"] == t for r in runs) for t in ("none", "T0", "T1", "T2")},
        "insufficient_data": sum(r["label"] == "insufficient data" for r in runs),
        "labelled_backtested": sum(r["label"] == "backtested" for r in runs),
        "mean_gap_to_true_chance": round(statistics.fmean(gaps), 4) if gaps else None,
        "brier_skill_of_tier_used": {"median": round(statistics.median(skills), 4), "min": round(min(skills), 4),
                                     "max": round(max(skills), 4), "runs_scored": len(skills)} if skills else None,
    }


def timed_run() -> dict:
    """2,000 decided deals through the store and hunter_backtest's own function, timed, then called again."""
    rows, as_of = synthetic.deals(0, TIMED)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["HUNTER_HOME"] = str(Path(tmp) / "home")
        con = store.connect("bench")
        synthetic.load(con, rows, Path(tmp) / "data")
        started = time.perf_counter()
        first = predict.backtest(con, "deal", as_of)
        seconds = time.perf_counter() - started
        started = time.perf_counter()
        second = predict.backtest(con, "deal", as_of)
        again = time.perf_counter() - started
        con.close()
    return {"decided": TIMED, "seconds": round(seconds, 1), "under_60_seconds": seconds < 60,
            "second_call_seconds": round(again, 2), "second_call_reused_the_stored_result":
                first["stored_as_event"] == second["stored_as_event"]}


def leak_run() -> dict:
    """A field equal to the outcome, filled in only at close: once excluded by the guard, once let through."""
    rows, as_of = synthetic.deals(0, 300)
    found = synthetic.units(rows, leak=True)
    excluded = {e["dimension"] for e in predict.guard(found)[0]}
    out = {"guard_excluded_final_value": "final_value" in excluded}
    for name, names in (("with_the_guard", excluded), ("with_the_leak_let_through", excluded - {"final_value"})):
        bt = predict.backtest_units(found, "deal", as_of, names)
        out[name] = {t: {"skill": e.get("skill"), "skill_interval": e.get("skill_interval")} for t, e in bt["tiers"].items()}
    return out


def part_one(seeds: int, sizes: tuple[int, ...] = SIZES, timed: bool = True) -> dict:
    out: dict = {"seeds": seeds, "worlds": {}}
    for world, signal in (("planted_signal", True), ("no_signal", False)):
        out["worlds"][world] = {str(size): summarise([one_run(seed, size, signal) for seed in range(seeds)]) for size in sizes}
    out["false_alarms"] = {size: out["worlds"]["no_signal"][size]["labelled_backtested"] for size in out["worlds"]["no_signal"]}
    out["leak"] = leak_run()
    if timed:
        out["timed"] = timed_run()
    return out


def part_two(seeds: int) -> dict:
    rows = data.bank_rows(data.fetch_bank())
    every = data.bank_units(rows)
    out: dict = {"dataset": "UCI Bank Marketing (bank-full.csv), duration dropped", "rows": len(every), "sizes": {}}
    for size in BANK_SIZES:
        runs = []
        for seed in range(seeds):
            picked = sorted(random.Random(seed).sample(range(len(every)), size))
            found = [every[i] for i in picked]
            bt, _, tier, label = judged(found, "prospect", found[-1].start, set())
            runs.append({"tier": tier, "label": label, "gap": None, "skill": bt["tiers"].get(tier, {}).get("skill")})
        out["sizes"][str(size)] = summarise(runs)
    started = time.perf_counter()
    bt, _, tier, label = judged(every, "prospect", every[-1].start, set())
    out["whole_file"] = {"tier_used": tier, "label": label, "origins": len(bt["origins"]), "resolved": bt["resolved"],
                         "seconds": round(time.perf_counter() - started, 1),
                         "tiers": {t: {k: e.get(k) for k in ("brier", "brier_interval", "log_loss", "log_loss_interval",
                                                             "skill", "skill_interval", "verdict", "calibration")}
                                   for t, e in bt["tiers"].items()}}
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="part 1 only, with no download")
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    result = {"part_one_synthetic": part_one(args.seeds)}
    if not args.quick:
        result["part_two_bank_marketing"] = part_two(args.seeds)
    print(json.dumps(result, indent=2))
