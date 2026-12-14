"""Measure the pattern finder against planted patterns.

Usage: uv run python bench/run.py --seeds 50

For each seed it builds a sample company with four planted patterns and many fields with no
effect, runs the analysis, and counts how often each planted pattern is found and how often
an unplanted one is labelled strong. It tests the counting and statistics only. It does not
test how well an agent reads conversations: the sample's facts are pre-extracted.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path


def run(seeds: int) -> dict:
    from hunter import analyze, sample, store

    planted = {(t["dimension"], t["value"]): t["direction"] for t in sample.TRUTH}
    found = {key: {"strong": 0, "strong_or_preliminary": 0} for key in planted}
    planted_fields = {dimension for dimension, _ in planted}
    unplanted_tested = unplanted_strong = unplanted_flagged = unrelated_strong = 0
    for seed in range(seeds):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["HUNTER_HOME"] = str(Path(tmp) / "home")
            sample.generate(Path(tmp) / "data", seed=seed)
            con = store.connect("bench")
            sample.load(con, Path(tmp) / "data")
            result = analyze.patterns(con)
            con.close()
        flagged = {(p["dimension"], p["value"]): p for p in result["patterns"]}
        for key, direction in planted.items():
            pattern = flagged.get(key)
            if pattern and pattern["direction"] == direction:
                found[key]["strong_or_preliminary"] += 1
                found[key]["strong"] += pattern["label"] == "strong"
        others = [p for key, p in flagged.items() if key not in planted]
        unplanted_flagged += len(others)
        unplanted_strong += sum(p["label"] == "strong" for p in others)
        unrelated_strong += sum(p["label"] == "strong" and p["dimension"] not in planted_fields for p in others)
        unplanted_tested += result["tested"] - len(planted)
    return {
        "seeds": seeds,
        "planted": [
            {"dimension": d, "value": v, "found_strong": c["strong"], "found_strong_or_preliminary": c["strong_or_preliminary"]}
            for (d, v), c in found.items()
        ],
        "unplanted_comparisons": unplanted_tested,
        "unplanted_labelled_strong": unplanted_strong,
        "unplanted_labelled_strong_or_preliminary": unplanted_flagged,
        "labelled_strong_on_fields_with_no_planted_pattern": unrelated_strong,
        "note": "Values that share a field with a planted value (other industries, other company sizes) "
                "differ slightly from the rest by construction, and are counted here as unplanted.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=50)
    print(json.dumps(run(parser.parse_args().seeds), indent=2))
