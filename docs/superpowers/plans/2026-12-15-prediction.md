# Prediction, checked against the company's own history — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hunter gives an estimated chance for each open deal (of being won) and each person emailed from Hunter (of replying interested), from the company's own history, with its interval, tier, label and counts, and checks itself by replaying that history month by month.

**Architecture:** One new pure-Python brain module, `src/hunter/predict.py`, in two layers. `units()` turns the store into plain `Unit` records whose `Feature`s each carry the day they became known; it is the only part that reads SQL. `fit_tiers`, `estimate` and `backtest_units` work on units alone, so `bench/predict/` feeds them invented and public data directly. Three tiers (a Jeffreys base rate, empirical-Bayes segment rates, a ridge logistic regression fitted by IRLS) are chosen by counts and labelled by a monthly rolling-origin backtest, stored as a `backtest` event. Two MCP tools, `hunter_predict` and `hunter_backtest`, expose it.

**Tech Stack:** Python 3.11 and 3.12, standard library only (`math`, `random`, `hashlib`, `json`, `dataclasses`, `datetime`, `functools`); the one runtime dependency `mcp>=2,<3` is unchanged; pytest; uv.

**Spec:** `docs/superpowers/specs/2026-12-15-prediction-design.md` (binding). Evidence: `docs/research/2026-12-15-prediction-evidence.md`.

## Global Constraints

- No model and no network in `src/hunter`. `predict.py` reads the local workspace only. It runs on Python 3.11 and 3.12. `pyproject.toml` keeps `dependencies = ["mcp>=2,<3"]`.
- Counting is code. Every number Claude gives comes from `predict.py`, `analyze` or `query`.
- The event log is append-only. `predict.py` adds `backtest` events and never changes one.
- Company data stays out of Git. Tests and the synthetic benchmark use invented data (`.example` domains, invented names). The downloaded dataset lives in `HUNTER_BENCH_CACHE` (default `~/.cache/hunter-bench`), outside the checkout, and is never committed. `bench/predict/RESULTS.md` holds numbers only.
- Words: every estimate is an "estimated chance", always with its label: `base rate`, `estimate`, `backtested` or `insufficient data`. No tool output matches `\bwill\b`, "going to close" or "going to reply" (case ignored). No "proven", "drives" or "because" about a field. A field that moves an estimate is not a cause.
- Thresholds, from the spec: under 20 decided is `insufficient data`; T1 needs 20 decided, 10 of the rarer outcome and a field that beats the base rate; T2 needs 100 decided and 25 of the rarer outcome; a segment under 5 decided gets no rate of its own; a field with more than 30 values after pooling is skipped; T2 uses at most `minority ÷ 10` columns, never more than 20, and at most the 2,000 most recently decided units; at most 24 monthly origins; at most 3 training rows per deal; 90% intervals; 1,000 bootstrap resamples from `random.Random(20261215)`; a calibration table only with 200 of each outcome; a tier with under 20 resolved predictions is not scored; a prospect is a no after the later of 21 days from the first email and 14 from the last.
- The tool list is a contract: the brain goes from twenty-one to twenty-three tools (`hunter_predict`, `hunter_backtest`), and `tests/test_mcp.py`, `docs/tools.md`, the README's tools tables and `skills/hunter-analyze/SKILL.md` follow.
- No terminal for users. Skills and tool results never tell a person to run a command.
- No "production ready", "enterprise grade" or "early". No claim that another product lacks a feature.
- AGENTS.md rule 1 gains one exception, and only one: `bench/predict/data.py` may download the pinned public dataset (UCI Bank Marketing, CC BY 4.0) with a fixed SHA-256, and only when a developer runs the benchmark by hand. Tests and CI never download.
- The marketing gate: until `bench/predict/RESULTS.md` is committed with measured numbers, the README (beyond the tools tables the contract requires) and the website keep prediction under "Not built yet" and "Coming next". Never fake or round numbers: copy them as printed.
- Commits use `git commit -s`, start with `feat:`, `fix:` or `docs:`, and end with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No task pushes.
- The build runs in the worktree `/Users/avibedi/Desktop/hunter/hunter-predict` on branch `predict`; every path below is relative to the repository root. An outreach build runs in parallel on the same base, so AGENTS.md, README and docs edits stay small and local. Leave `docs/superpowers/` as it is.

## Review Focus

1. **A decided deal whose close date is still in the future** (a CRM's expected close date left as it was when the deal was marked won or lost): it counts as decided today, never as open, and is counted in `left_out.close_date_after_today`. Test in Task 3.
2. **A prospect emailed again in a later campaign**, after the first went quiet: one unit whose answer waits for the last email, so a "no" by silence reopens until 14 days after the new email. Test in Task 4.
3. **A free-text or ID-like field with more than 30 values** (notes, owner emails): skipped and listed with its reason, never a segment or a model column. Test in Task 5.
4. **A deal whose close date is before its create date** (a data-entry slip): trained on, never scored in the backtest, counted as undated. Test in Task 6 (the code for it is in Task 6's `backtest_units`).
5. **Ids passed with spaces** (Claude copying `" 412 "` from a table): the deal is found. Test in Task 7.

## Rulings this plan makes (spec silent or in tension)

- **Benchmark part 2 is UCI Bank Marketing only.** The owner ruled that `bench/predict/` may download one pinned dataset. Maven CRM (the spec's part 3) is not built; the synthetic part's planted leak (`final_value`, equal to the outcome and filled in only at close, run with the guard on and with the leak let through) stands in for its `close_value` leakage test.
- **The demo's lost reason is `lost_reason`.** `ingest.SYNONYMS` maps "Closed Lost Reason" to `lost_reason`, so the demo's `excluded` list names `lost_reason` (rule 1), where the spec wrote `closed_lost_reason`.
- **Guard rules 2 and 3 apply to undated (`record_snapshot`) fields only.** Dated values (fact types, conversation counts) are guarded value by value by rule 4.
- **A prospect's event-time features** (the first email's angle, how the person was found, fit at send time) are taken only from events logged before the first send and count as known from the first send, so a same-day draft is not lost to the calendar-day rule. Their `known_from` stays `event_time`.
- **A decided deal with a close date after today** counts as decided today when `as_of` is today; with a past `as_of`, a deal decided after that day is open as of then.
- **A close date before the create date** cannot be placed in time: such a unit is trained on but never scored, and is counted as undated.
- **T2's columns come only from fields whose leave-one-out gain over the base rate is above 0**, best first. Standardising is done by giving each column the penalty `λ × its weighted variance`, which is the same fit as standardised columns while rows stay sparse.
- **A tier's backtest predictions are what the owner would have seen**: T1's prediction for a unit whose segment value is unknown is the base rate.
- **The backtest fingerprint also covers the kind, `as_of` and the excluded fields.**
- **Docs in `docs/` describe the feature as built** (docs follow the code). The gate binds README copy beyond the tools tables, and the website.
- **If the UCI download fails, no `RESULTS.md` is committed.** `docs/benchmark.md` and `docs/known-issues.md` record that the benchmark was not run, and the gate stays closed.
- **The planted-signal test uses seed 0.** The benchmark reports the rate over 20 seeds.
- **The "Not enough data" sentence for prospects also counts the people still waiting** for an answer.
- **`hunter_predict`'s deal ids are object ids written as text**, as `hunter_get` shows them.

## File structure

```
src/hunter/predict.py           new: maths, units, guard, tiers, backtest, the two tool functions
src/hunter/mcp_server.py        two tools and one sentence of instructions
tests/test_predict.py           new: known answers, leakage, thresholds, backtest, tools, words
tests/test_mcp.py               twenty-three names; one call to each new tool
tests/test_bench_predict.py     new: the benchmark offline, with downloads made impossible
tests/test_no_network.py        new: rule 1 and its one exception
bench/predict/README.md         new: what each part measures, the download, licence and attribution
bench/predict/synthetic.py      new: invented deals with known chances
bench/predict/run.py            new: runs the parts, prints JSON
bench/predict/data.py           new: the pinned download of UCI Bank Marketing, read in memory
bench/predict/RESULTS.md        new in Task 13, only if the download works
docs/prediction.md              new: what the tools answer and what they do not
AGENTS.md, README.md, CHANGELOG.md, skills/hunter-analyze/SKILL.md, docs/tools.md,
docs/patterns-and-statistics.md, docs/benchmark.md, docs/privacy-and-data.md,
docs/how-it-works.md, docs/roadmap.md, docs/known-issues.md        edited (Tasks 8 to 13)
/Users/avibedi/Desktop/hunter/website/index.html                   Task 14, only if RESULTS.md was committed
```

`predict.py` is built up in seven sections, one per task, each appended to the end of the file after
two blank lines: the Beta maths and segment rates (Task 1), the model (Task 2), deal units and the
guard (Task 3), prospect units (Task 4), the tiers (Task 5), scores and the backtest (Task 6), and the
two tools (Task 7). `tests/test_predict.py` grows the same way.

---

### Task 1: The Beta maths, the base rate (T0) and segment rates (T1)

**Files:**
- Create: `src/hunter/predict.py`
- Create: `tests/test_predict.py`

**Interfaces:**
- Consumes: `analyze.MIN_N` (5) and `analyze.MAX_VALUES` (30). The import block also names `checks`, `query`, `facts.read_ids`, `ingest.parse_number`, `store.log` and `store.ontology`, which later sections use.
- Produces: constants `METHOD`, `Z90`, `MIN_DECIDED`, `MIN_MINORITY_T1`, `MIN_DECIDED_T2`, `MIN_MINORITY_T2`, `MIN_SEGMENT`, `MAX_VALUES`, `MAX_COLUMNS`, `MAX_T2_UNITS`, `MAX_ORIGINS`, `ROWS_PER_DEAL`, `MIN_RESOLVED`, `CALIBRATION_EACH`, `BOOTSTRAP`, `SEED`, `LAMBDAS`, `CLIP`; `incbeta(x, a, b) -> float`; `beta_quantile(q, a, b) -> float`; `beta_interval(a, b) -> tuple[float, float]` (cached); `jeffreys(k, n) -> tuple[float, float, float]` (estimate, low, high); `shown(p, lo, hi, approximate=False) -> str`; `moments(segments: list[tuple[int, int]]) -> tuple[float, float] | None` (each segment `(yes, decided)`); `segment_rate(alpha, beta, k, n) -> tuple[float, float, float]`; `_log_loss_one(p, y) -> float`; dataclass `Segments(dimension, counts: dict[str, tuple[int, int]], alpha, beta, gain)`; `fit_segments(dimension, values: list[str | None], ys: list[int]) -> Segments | None`; `choose_segments(table: dict[str, list[str | None]], ys) -> tuple[Segments | None, dict[str, float]]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_predict.py`:

```python
import json
import math
import random
import re
from datetime import date, timedelta

import pytest

from hunter import facts, ingest, predict, store

# --- the Beta maths, the base rate and segment rates ---------------------------------------------


def test_the_incomplete_beta_function_matches_closed_forms():
    for x in (0.05, 0.3, 0.5, 0.8, 0.97):
        assert predict.incbeta(x, 1, 1) == pytest.approx(x, abs=1e-12)
        assert predict.incbeta(x, 2.5, 1) == pytest.approx(x ** 2.5, abs=1e-12)
        assert predict.incbeta(x, 1, 3.5) == pytest.approx(1 - (1 - x) ** 3.5, abs=1e-12)
        assert predict.incbeta(x, 0.5, 0.5) == pytest.approx(2 / math.pi * math.asin(math.sqrt(x)), abs=1e-12)
        closed = 2 / math.pi * (math.asin(math.sqrt(x)) - math.sqrt(x * (1 - x)))
        assert predict.incbeta(x, 1.5, 0.5) == pytest.approx(closed, abs=1e-12)
    assert predict.incbeta(0.3, 1.5, 0.5) == pytest.approx(0.0772743, abs=1e-7)
    assert (predict.incbeta(0, 2, 3), predict.incbeta(1, 2, 3)) == (0.0, 1.0)


def test_the_incomplete_beta_function_is_symmetric():
    for x in (0.1, 0.25, 0.5, 0.75, 0.9):
        for a, b in ((0.5, 3.5), (2, 7), (23.5, 51.5), (1.2, 0.8)):
            assert predict.incbeta(x, a, b) == pytest.approx(1 - predict.incbeta(1 - x, b, a), abs=1e-12)


def test_beta_quantiles_of_the_jeffreys_prior():
    assert predict.beta_quantile(0.05, 0.5, 0.5) == pytest.approx(0.0061558, abs=1e-7)
    assert predict.beta_quantile(0.95, 0.5, 0.5) == pytest.approx(0.9938442, abs=1e-7)
    for q in (0.1, 0.5, 0.9):
        assert predict.beta_quantile(q, 0.5, 0.5) == pytest.approx(math.sin(math.pi * q / 2) ** 2, abs=1e-9)


def test_the_base_rate_is_jeffreys():
    estimate, lo, hi = predict.jeffreys(23, 74)
    assert estimate == pytest.approx(23.5 / 75)
    assert lo < estimate < hi
    assert predict.jeffreys(0, 30)[1] == 0.0 and predict.jeffreys(30, 30)[2] == 1.0


def test_an_estimate_is_shown_in_steps_of_five_points():
    assert predict.shown(0.539, 0.387, 0.687) == "estimated chance about 55% (90% interval 39% to 69%)"
    assert predict.shown(0.03, 0.0, 0.11).startswith("estimated chance under 5% (")
    assert predict.shown(0.97, 0.9, 1.0).startswith("estimated chance over 95% (")
    assert "approximate 90% interval" in predict.shown(0.6, 0.44, 0.75, approximate=True)


def test_the_method_of_moments_matches_a_worked_example():
    alpha, beta = predict.moments([(2, 10), (5, 10), (8, 10)])  # mu 0.5, S 1.8, rho 13/45, m 32/13
    assert alpha == pytest.approx(16 / 13) and beta == pytest.approx(16 / 13)
    assert predict.segment_rate(alpha, beta, 2, 10)[0] == pytest.approx(7 / 27)


def test_segments_with_the_same_rate_are_not_used():
    assert predict.moments([(5, 10), (5, 10)]) is None
    assert predict.moments([(0, 10), (0, 10)]) is None  # the pooled rate is 0


def test_a_segment_of_four_gets_no_rate_of_its_own():
    values = ["a"] * 12 + ["b"] * 12 + ["c"] * 4
    ys = [1] * 10 + [0] * 2 + [0] * 10 + [1] * 2 + [1, 1, 1, 1]
    fitted = predict.fit_segments("industry", values, ys)
    assert set(fitted.counts) == {"a", "b"} and fitted.counts["a"] == (10, 12)


def test_the_segment_field_is_the_one_that_predicts_past_outcomes():
    rng = random.Random(3)
    ys = [int(i < 30) for i in range(60)]
    table = {"industry": ["a" if (y and rng.random() < 0.85) or (not y and rng.random() < 0.15) else "b" for y in ys],
             "colour": [rng.choice(["red", "blue"]) for _ in ys]}
    best, gains = predict.choose_segments(table, ys)
    assert best.dimension == "industry" and best.gain > 0
    even = ["red" if i % 2 else "blue" for i in range(60)]  # 15 of 30 won in each colour: no difference
    assert predict.choose_segments({"colour": even}, ys) == (None, {})
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: FAIL at collection with `ImportError: cannot import name 'predict' from 'hunter'`.

- [ ] **Step 3: Write the implementation**

Create `src/hunter/predict.py`:

```python
"""Estimated chances from the company's own history, checked by replaying that history. Arithmetic only.

Two layers. `units` reads the store and turns deals or outreach prospects into plain Unit records;
it is the only part that reads SQL. `estimate` and `backtest_units` take units and return results,
and never touch the store, so the benchmark can build units from CSV files.

An estimate is a chance with its interval, its tier and its label. It is not a forecast, and a
field that moves an estimate is not a cause.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from . import analyze, checks, query
from .facts import read_ids
from .ingest import parse_number
from .store import log, ontology

METHOD = "predict-1"  # part of every backtest fingerprint: change it when the method changes
Z90 = 1.6448536269514722  # the 95th percentile of the standard normal: a two-sided 90% interval
MIN_DECIDED = 20  # under this, "insufficient data"
MIN_MINORITY_T1 = 10
MIN_DECIDED_T2 = 100
MIN_MINORITY_T2 = 25
MIN_SEGMENT = analyze.MIN_N  # a segment under five decided units gets no rate of its own
MAX_VALUES = analyze.MAX_VALUES
MAX_COLUMNS = 20
MAX_T2_UNITS = 2000
MAX_ORIGINS = 24
ROWS_PER_DEAL = 3
MIN_RESOLVED = 20
CALIBRATION_EACH = 200
BOOTSTRAP = 1000
SEED = 20261215
LAMBDAS = (0.3, 1.0, 3.0, 10.0, 30.0, 100.0)
CLIP = 1e-6


# --- the Beta distribution and the base rate (T0) ---------------------------------------------


def _continued_fraction(a: float, b: float, x: float) -> float:
    """The continued fraction for the incomplete beta function, by the modified Lentz method."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 10_000):
        for numerator in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-15:
            break
    return h


def incbeta(x: float, a: float, b: float) -> float:
    """The regularised incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if x > (a + 1.0) / (a + b + 2.0):
        return 1.0 - incbeta(1.0 - x, b, a)
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    return front * _continued_fraction(a, b, x) / a


def beta_quantile(q: float, a: float, b: float) -> float:
    """The x where I_x(a, b) = q, by bisection to within 1e-10."""
    lo, hi = 0.0, 1.0
    while hi - lo > 1e-10:
        mid = (lo + hi) / 2.0
        lo, hi = (mid, hi) if incbeta(mid, a, b) < q else (lo, mid)
    return (lo + hi) / 2.0


@functools.lru_cache(maxsize=4096)
def beta_interval(a: float, b: float) -> tuple[float, float]:
    """The 90% interval of Beta(a, b). Cached: a backtest asks for the same segment many times."""
    return beta_quantile(0.05, a, b), beta_quantile(0.95, a, b)


def jeffreys(k: int, n: int) -> tuple[float, float, float]:
    """T0: the estimate and 90% interval for k yes of n, from a Beta(1/2, 1/2) prior."""
    lo, hi = beta_interval(k + 0.5, n - k + 0.5)
    return (k + 0.5) / (n + 1.0), 0.0 if k == 0 else lo, 1.0 if k == n else hi


def _percent(p: float) -> int:
    return math.floor(p * 100.0 + 0.5)


def shown(p: float, lo: float, hi: float, approximate: bool = False) -> str:
    """An estimate in words: steps of 5 points, the interval in whole percents."""
    if p < 0.05:
        core = "under 5%"
    elif p > 0.95:
        core = "over 95%"
    else:
        core = f"about {5 * math.floor(p * 20.0 + 0.5)}%"
    kind = "approximate 90% interval" if approximate else "90% interval"
    return f"estimated chance {core} ({kind} {_percent(lo)}% to {_percent(hi)}%)"


# --- segment rates (T1): empirical Bayes by the method of moments -------------------------------


def moments(segments: list[tuple[int, int]]) -> tuple[float, float] | None:
    """(alpha, beta) from (yes, decided) per segment, or None when the segments differ no more than chance."""
    segments = [(k, n) for k, n in segments if n]
    big_n, big_k, j = sum(n for _, n in segments), sum(k for k, _ in segments), len(segments)
    if j < 2:
        return None
    mu = big_k / big_n
    if mu in (0.0, 1.0):
        return None
    spread = sum(n * (k / n - mu) ** 2 for k, n in segments)
    room = big_n - sum(n * n for _, n in segments) / big_n - (j - 1)
    if room <= 0:
        return None
    rho = (spread / (mu * (1.0 - mu)) - (j - 1)) / room
    if rho <= 0:
        return None
    m = max(1.0 / rho - 1.0, 2.0)
    return mu * m, (1.0 - mu) * m


def segment_rate(alpha: float, beta: float, k: int, n: int) -> tuple[float, float, float]:
    """A segment's estimate, pulled toward the pooled rate, with its 90% interval."""
    lo, hi = beta_interval(alpha + k, beta + n - k)
    return (alpha + k) / (alpha + beta + n), lo, hi


def _log_loss_one(p: float, y: int) -> float:
    p = min(max(p, CLIP), 1.0 - CLIP)
    return -math.log(p if y else 1.0 - p)


@dataclass
class Segments:
    """One field's segment fit: its counts per value, alpha and beta, and how much it beat the base rate."""

    dimension: str
    counts: dict[str, tuple[int, int]]  # value -> (yes, decided), segments of MIN_SEGMENT or more only
    alpha: float
    beta: float
    gain: float  # T0's leave-one-out log loss minus this field's; above 0 means it predicted better


def fit_segments(dimension: str, values: list[str | None], ys: list[int]) -> Segments | None:
    """Fit one field over the decided units: values[i] is unit i's value, None or "unknown" when unknown.

    Returns None when the field has fewer than 2 segments of 5 or more, or its segments differ no
    more than chance.
    """
    counts: dict[str, list[int]] = {}
    for value, y in zip(values, ys):
        if value not in (None, "unknown"):
            counts.setdefault(value, [0, 0])
            counts[value][0] += y
            counts[value][1] += 1
    big = {v: (k, n) for v, (k, n) in counts.items() if n >= MIN_SEGMENT}
    if len(big) < 2:
        return None
    fitted = moments(list(big.values()))
    if not fitted:
        return None
    alpha, beta = fitted
    m, k_all, n_all = alpha + beta, sum(ys), len(ys)
    t0 = t1 = 0.0
    for value, y in zip(values, ys):
        base = (k_all - y + 0.5) / n_all
        t0 += _log_loss_one(base, y)
        if value in big:
            k, n = big[value]
            t1 += _log_loss_one((alpha + k - y) / (m + n - 1), y)
        else:
            t1 += _log_loss_one(base, y)
    return Segments(dimension, big, alpha, beta, (t0 - t1) / n_all)


def choose_segments(table: dict[str, list[str | None]], ys: list[int]) -> tuple[Segments | None, dict[str, float]]:
    """The field that predicted past outcomes best, one unit left out at a time, and every field's gain.

    Returns (None, gains) when no field beats the base rate.
    """
    best, gains = None, {}
    for dimension in sorted(table):
        fitted = fit_segments(dimension, table[dimension], ys)
        if fitted is None:
            continue
        gains[dimension] = fitted.gain
        if fitted.gain > 0 and (best is None or fitted.gain > best.gain):
            best = fitted
    return best, gains
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `9 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Add the base rate and segment rates for estimated chances" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: The model (T2): ridge logistic regression by IRLS

**Files:**
- Modify: `src/hunter/predict.py` (append the section below)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: `Z90`, `CLIP` from Task 1.
- Produces: `Row = list[tuple[int, float]]` (a sparse row; column 0 is the intercept, always 1); `cholesky(matrix) -> list[list[float]] | None`; `solve(lower, vector) -> list[float]`; `_sigmoid(t)`; `_eta(row, b)`; `penalised_log_lik(rows, ys, ws, penalty, b) -> float`; `gradient_and_curvature(rows, ys, ws, penalty, b) -> tuple[list[float], list[list[float]]]`; dataclass `Fit(coef: list[float], lower: list[list[float]])`; `fit_logistic(rows, ys, ws, penalty: list[float], start=None) -> Fit | None` (`penalty[j]` is column j's ridge weight, 0 for the intercept; `None` when it does not settle); `model_interval(fit, row) -> tuple[float, float, float]` (estimate and approximate 90% interval).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- the model: ridge logistic regression by IRLS ------------------------------------------------

ONE = [(0, 1.0)]


def two_groups():
    """6 of 10 won with the column at 1, 3 of 10 with it at 0."""
    rows = [[(0, 1.0), (1, 1.0)]] * 10 + [[(0, 1.0), (1, 0.0)]] * 10
    return rows, [1.0] * 6 + [0.0] * 4 + [1.0] * 3 + [0.0] * 7, [1.0] * 20


@pytest.mark.parametrize("lam", [1e-9, 1.0, 100.0])
def test_an_intercept_alone_gives_the_log_odds_whatever_the_penalty(lam):
    fit = predict.fit_logistic([ONE] * 10, [1.0] * 3 + [0.0] * 7, [1.0] * 10, [0.0])
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-9)


def test_one_column_with_almost_no_penalty_gives_the_log_odds_ratio():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1e-9])
    assert fit.coef[1] == pytest.approx(math.log(3.5), abs=1e-6)
    assert fit.coef[0] == pytest.approx(math.log(3 / 7), abs=1e-6)


@pytest.mark.parametrize("lam", [0.3, 3.0, 30.0])
def test_the_gradient_is_zero_at_the_answer(lam):
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, lam])
    grad, _ = predict.gradient_and_curvature(rows, ys, ws, [0.0, lam], fit.coef)
    assert max(abs(g) for g in grad) < 1e-8


def test_a_penalty_pulls_the_weight_toward_zero():
    rows, ys, ws = two_groups()
    weights = [predict.fit_logistic(rows, ys, ws, [0.0, lam]).coef[1] for lam in (0.3, 3.0, 30.0)]
    assert weights[0] > weights[1] > weights[2] > 0


def test_cholesky_refuses_a_matrix_that_is_not_positive_definite():
    assert predict.cholesky([[1.0, 2.0], [2.0, 1.0]]) is None
    lower = predict.cholesky([[4.0, 2.0], [2.0, 3.0]])
    assert predict.solve(lower, [6.0, 5.0]) == pytest.approx([1.0, 1.0])


def test_the_model_interval_holds_its_estimate():
    rows, ys, ws = two_groups()
    fit = predict.fit_logistic(rows, ys, ws, [0.0, 1.0])
    p, lo, hi = predict.model_interval(fit, rows[0])
    assert lo < p < hi and 0 < lo and hi < 1
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'fit_logistic'` (and `'cholesky'`); the 9 from Task 1 pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
# --- the model (T2): ridge logistic regression by IRLS ------------------------------------------

Row = list[tuple[int, float]]  # a sparse row: (column, value) pairs; column 0 is the intercept, always 1


def cholesky(matrix: list[list[float]]) -> list[list[float]] | None:
    """The lower-triangular L with L Lᵀ = matrix, or None when the matrix is not positive definite."""
    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            total = matrix[i][j] - sum(lower[i][k] * lower[j][k] for k in range(j))
            if i == j:
                if total <= 1e-12:
                    return None
                lower[i][i] = math.sqrt(total)
            else:
                lower[i][j] = total / lower[j][j]
    return lower


def solve(lower: list[list[float]], vector: list[float]) -> list[float]:
    """x with L Lᵀ x = vector."""
    size = len(vector)
    z = [0.0] * size
    for i in range(size):
        z[i] = (vector[i] - sum(lower[i][k] * z[k] for k in range(i))) / lower[i][i]
    x = [0.0] * size
    for i in reversed(range(size)):
        x[i] = (z[i] - sum(lower[k][i] * x[k] for k in range(i + 1, size))) / lower[i][i]
    return x


def _sigmoid(t: float) -> float:
    return 1.0 / (1.0 + math.exp(-t)) if t >= 0 else math.exp(t) / (1.0 + math.exp(t))


def _eta(row: Row, b: list[float]) -> float:
    return sum(b[j] * v for j, v in row)


def penalised_log_lik(rows: list[Row], ys: list[float], ws: list[float], penalty: list[float], b: list[float]) -> float:
    total = 0.0
    for row, y, w in zip(rows, ys, ws):
        eta = _eta(row, b)
        # log p = -(max(-eta, 0) + log(1 + e^-|eta|)) and log(1 - p) = -(max(eta, 0) + log(1 + e^-|eta|))
        total -= w * (y * max(-eta, 0.0) + (1.0 - y) * max(eta, 0.0) + math.log1p(math.exp(-abs(eta))))
    return total - 0.5 * sum(lam * bj * bj for lam, bj in zip(penalty, b))


def gradient_and_curvature(rows, ys, ws, penalty, b) -> tuple[list[float], list[list[float]]]:
    size = len(b)
    grad = [-lam * bj for lam, bj in zip(penalty, b)]
    curv = [[0.0] * size for _ in range(size)]
    for i in range(size):
        curv[i][i] = penalty[i]
    for row, y, w in zip(rows, ys, ws):
        p = _sigmoid(_eta(row, b))
        resid, weight = w * (y - p), w * p * (1.0 - p)
        for j, v in row:
            grad[j] += resid * v
            wv = weight * v
            for k, u in row:
                if k <= j:
                    curv[j][k] += wv * u
    for j in range(size):
        for k in range(j):
            curv[k][j] = curv[j][k]
    return grad, curv


@dataclass
class Fit:
    coef: list[float]
    lower: list[list[float]]  # Cholesky factor of the curvature at the answer, for intervals


def fit_logistic(rows: list[Row], ys: list[float], ws: list[float], penalty: list[float],
                 start: list[float] | None = None) -> Fit | None:
    """Maximise the penalised log likelihood by Newton's method (IRLS). None when it does not settle.

    penalty[j] is column j's ridge weight; the intercept's is 0. Starts from `start`, else from
    zero with the intercept at the log odds of the weighted base rate.
    """
    size = len(penalty)
    if start is None:
        total = sum(ws)
        rate = min(max(sum(w * y for w, y in zip(ws, ys)) / total, 1e-6), 1 - 1e-6)
        start = [math.log(rate / (1 - rate))] + [0.0] * (size - 1)
    b = list(start)
    current = penalised_log_lik(rows, ys, ws, penalty, b)
    for _ in range(50):
        grad, curv = gradient_and_curvature(rows, ys, ws, penalty, b)
        lower = cholesky(curv)
        if lower is None:
            return None
        step = solve(lower, grad)
        for _ in range(21):
            trial = [bj + sj for bj, sj in zip(b, step)]
            value = penalised_log_lik(rows, ys, ws, penalty, trial)
            if value >= current - 1e-12:
                break
            step = [s / 2.0 for s in step]
        else:
            return None
        b, current = trial, value
        if max(abs(s) for s in step) < 1e-8:
            grad, curv = gradient_and_curvature(rows, ys, ws, penalty, b)
            lower = cholesky(curv)
            return Fit(b, lower) if lower else None
    return None


def model_interval(fit: Fit, row: Row) -> tuple[float, float, float]:
    """The model's estimate for one row and its approximate 90% interval."""
    eta = _eta(row, fit.coef)
    x = [0.0] * len(fit.coef)
    for j, v in row:
        x[j] += v
    v = sum(a * c for a, c in zip(x, solve(fit.lower, x)))
    half = Z90 * math.sqrt(max(v, 0.0))
    return _sigmoid(eta), _sigmoid(eta - half), _sigmoid(eta + half)
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `19 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Add ridge logistic regression by IRLS for estimated chances" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Deal units with as-of features, and the leakage guard

**Files:**
- Modify: `src/hunter/predict.py` (append)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: `analyze.amount_band`, `analyze.size_band`, `analyze.ACCOUNT_SKIP`, `analyze.OUTCOME_LIKE`, `facts.read_ids(con) -> set[int]`, `ingest.parse_number`, `store.ontology()["facts"]`; the conftest fixture `con`; `ingest.import_rows`, `ingest.import_conversations`, `facts.record` in the tests. A fact's conversation is found through the interaction object's `prop_source["file"]` (its source record), and its day is the interaction's `props["date"]`.
- Produces: `KINDS = ("deal", "prospect")`; `WORDS = {"deal": ("won", "lost"), "prospect": ("interested", "not interested")}`; `STRUCTURAL`, `OUTCOME_NAMES`, `RECENT = "conversations_last_30_days"`, `DAYS_OPEN = "days_open"`; frozen dataclass `Feature(name, value: str | float, known_at: str | None, known_from: str, kind: str = "category")` with kinds `category`, `band`, `fact`, `days_open`, `recent`; dataclass `Unit(id: str, name: str, start: str | None, decided_at: str | None, outcome: int | None, features: list[Feature])`; `_days(earlier, later) -> int`; `next_day(day) -> str`; `today() -> str` (UTC, `YYYY-MM-DD`); `row_at(unit, t) -> dict[str, str | float]`; `deal_units(con, as_of) -> tuple[list[Unit], dict]` (info keys `left_out_no_close_date`, `created_after_as_of`, `close_date_after_today`); `guard(units, kind="deal") -> tuple[list[dict], list[str]]` (each excluded item `{"dimension", "rule", "reason"}`). Test helpers later tasks use: `OBJECTION`, `add_deals(con, rows, source="crm")`, `deal(i, stage, created, closed="", **extra)`, `add_call(con, tmp_path, deal_name, day, said=None) -> int`, `by_name(found)`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- deal units and the leakage guard ------------------------------------------------------------

OBJECTION = "Honestly, the implementation looks complex for a team our size."


def add_deals(con, rows, source="crm"):
    ingest.import_rows(con, "deal", rows, source)


def deal(i, stage, created, closed="", **extra):
    return {"_id": f"D{i}", "name": f"Deal {i}", "stage": stage, "create_date": created, "close_date": closed, **extra}


def add_call(con, tmp_path, deal_name, day, said=None):
    """One conversation about a deal, dated `day`; read, with an objection when said is given."""
    folder = tmp_path / f"call-{deal_name.replace(' ', '-')}-{day}"
    folder.mkdir()
    (folder / "c.md").write_text(f"deal: {deal_name}\ndate: {day}\ntype: call\n\nBuyer: {said or 'We spoke about timing.'}\n")
    ingest.import_conversations(con, folder)
    interaction = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (f"files:{folder.name}/c.md",)).fetchone()["id"]
    facts.record(con, interaction, [{"type": "objection", "value": "complexity", "quote": said}] if said else [])
    return interaction


def by_name(found):
    return {u.name: u for u in found}


def test_deal_units_follow_the_as_of_day(con):
    add_deals(con, [
        deal(0, "Closed Won", "2025-01-10", "2025-03-05", industry="retail"),
        deal(1, "Closed Lost", "2025-02-01", "2025-06-01"),
        deal(2, "Proposal", "2025-04-01"),
        deal(3, "Proposal", "2025-08-01"),
        deal(4, "Closed Won", "2025-02-01"),
    ])
    found, info = predict.deal_units(con, "2025-05-01")
    units = by_name(found)
    assert (units["Deal 0"].outcome, units["Deal 0"].decided_at, units["Deal 0"].start) == (1, "2025-03-05", "2025-01-10")
    assert units["Deal 1"].outcome is None and units["Deal 2"].outcome is None  # Deal 1 was decided after that day
    assert "Deal 3" not in units and "Deal 4" not in units
    assert info["created_after_as_of"] == 1 and info["left_out_no_close_date"] == 1
    now = by_name(predict.deal_units(con, predict.today())[0])
    assert (now["Deal 4"].outcome, now["Deal 4"].decided_at) == (1, None)  # decided, date unknown
    assert now["Deal 1"].outcome == 0


def test_a_value_counts_only_from_the_day_after_it_is_dated():
    unit = predict.Unit("1", "Deal 1", "2025-01-10", None, None, [
        predict.Feature("industry", "retail", None, "record_snapshot"),
        predict.Feature("objection", "absent", "2025-02-01", "conversation_date", "fact"),
        predict.Feature("objection", "present", "2025-03-01", "conversation_date", "fact"),
        predict.Feature("objection", "absent", "2025-04-01", "conversation_date", "fact"),
        predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN),
        predict.Feature(predict.RECENT, 0.0, None, "conversation_date", "recent"),
        predict.Feature(predict.RECENT, 1.0, "2025-03-01", "conversation_date", "recent"),
    ])
    assert predict.row_at(unit, "2025-01-09") == {}  # not started yet
    assert predict.row_at(unit, "2025-01-10") == {"industry": "retail", "days_open": 0.0, predict.RECENT: 0.0}
    assert predict.row_at(unit, "2025-03-01")["objection"] == "absent"  # the present fact is dated that day
    later = predict.row_at(unit, "2025-04-15")
    assert later["objection"] == "present" and later["days_open"] == 95.0 and later[predict.RECENT] == 0.0
    assert predict.row_at(unit, "2025-03-20")[predict.RECENT] == 1.0


def test_fact_types_are_present_absent_or_unknown(con, tmp_path):
    add_deals(con, [deal(0, "Proposal", "2025-01-10"), deal(1, "Proposal", "2025-01-10")])
    add_call(con, tmp_path, "Deal 0", "2025-02-01", OBJECTION)
    add_call(con, tmp_path, "Deal 1", "2025-02-01")
    units = by_name(predict.deal_units(con, "2025-06-01")[0])
    assert predict.row_at(units["Deal 0"], "2025-02-01").get("objection") is None
    assert predict.row_at(units["Deal 0"], "2025-02-02")["objection"] == "present"
    assert predict.row_at(units["Deal 1"], "2025-02-02")["objection"] == "absent"
    assert predict.row_at(units["Deal 1"], "2025-02-02")["pain"] == "absent"


def test_a_fact_said_on_the_close_date_is_not_in_the_values_used_for_segments(con, tmp_path):
    add_deals(con, [deal(0, "Closed Lost", "2025-01-10", "2025-03-01")])
    add_call(con, tmp_path, "Deal 0", "2025-03-01", OBJECTION)
    unit = by_name(predict.deal_units(con, "2025-06-01")[0])["Deal 0"]
    assert predict.row_at(unit, unit.decided_at).get("objection") is None


def test_the_guard_excludes_fields_that_restate_the_outcome(con):
    rows = [deal(i, "Closed Won" if i % 2 else "Closed Lost", "2025-01-10", "2025-03-01", region="north") for i in range(12)]
    for i, row in enumerate(rows):
        row["final_value"] = str(1000 + i)  # filled in only once a deal is decided
        if not i % 2:
            row["lost_reason"] = "budget"
    rows += [deal(20, "Proposal", "2025-02-01", region="south")]
    for i in (30, 31, 32, 33, 34, 35):
        rows.append(deal(i, "Closed Lost", "2025-01-10", "2025-03-01", region="north", trial_offer="yes"))
    rows.append(deal(36, "Proposal", "2025-02-01", trial_offer="yes"))
    add_deals(con, rows)
    excluded, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    rules = {e["dimension"]: e["rule"] for e in excluded}
    assert rules == {"stage": 1, "lost_reason": 1, "final_value": 2, "trial_offer": 3}
    assert "region" not in rules and notes == []


def test_stage_is_never_a_feature_whatever_its_values(con):
    add_deals(con, [deal(i, "Discovery", "2025-01-10") for i in range(3)])
    excluded, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    assert [e["dimension"] for e in excluded] == ["stage"]


def test_with_no_open_deals_the_guard_says_rule_two_could_not_run(con):
    add_deals(con, [deal(i, "Closed Won", "2025-01-10", "2025-03-01") for i in range(3)])
    _, notes = predict.guard(predict.deal_units(con, "2025-06-01")[0])
    assert "no open deals" in notes[0]


def test_the_demo_company_s_lost_reason_is_excluded(con, tmp_path):
    from hunter import sample

    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    excluded, _ = predict.guard(predict.deal_units(con, "2026-12-15")[0])
    assert {"dimension": "lost_reason", "rule": 1, "reason": "it restates whether the deal was won or lost"} in excluded


def test_units_as_of_a_quiet_past_day_match_units_as_of_today(con, tmp_path):
    add_deals(con, [deal(0, "Closed Won", "2025-01-10", "2025-03-05", industry="retail"), deal(1, "Proposal", "2025-04-01")])
    add_call(con, tmp_path, "Deal 0", "2025-02-01", OBJECTION)
    past, now = predict.deal_units(con, "2025-12-31")[0], predict.deal_units(con, predict.today())[0]
    assert [(u.id, u.outcome, u.decided_at, sorted(map(repr, u.features))) for u in past] == \
           [(u.id, u.outcome, u.decided_at, sorted(map(repr, u.features))) for u in now]


def test_a_decided_deal_with_a_close_date_after_today_counts_as_decided_today(con):
    add_deals(con, [deal(0, "Closed Won", "2025-01-10", "2999-01-01")])
    found, info = predict.deal_units(con, predict.today())
    assert (found[0].outcome, found[0].decided_at) == (1, predict.today()) and info["close_date_after_today"] == 1
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'deal_units'` (and `'Unit'`); the 19 earlier tests pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
# --- units: plain records with as-of features ---------------------------------------------------

KINDS = ("deal", "prospect")
WORDS = {"deal": ("won", "lost"), "prospect": ("interested", "not interested")}
STRUCTURAL = {"name", "outcome", "amount", "close_date", "create_date"}  # used to build the unit itself
OUTCOME_NAMES = {"outcome", "stage", "close_date", "replied", "meeting", "is_closed", "is_closed_won"}
RECENT = "conversations_last_30_days"
DAYS_OPEN = "days_open"


@dataclass(frozen=True)
class Feature:
    """One value a unit had, and when it became known.

    known_at is a day, YYYY-MM-DD, or None when the value has no date of its own: it then counts as
    known from the unit's start. kind says how values combine as of a day: category (the latest value),
    band (a number, cut at the training data's quartiles), fact (present beats absent), days_open
    (the days from the unit's start) or recent (the sum of values dated in the 30 days before).
    """

    name: str
    value: str | float
    known_at: str | None
    known_from: str  # conversation_date, event_time, create_date or record_snapshot
    kind: str = "category"


@dataclass
class Unit:
    """A deal or a prospect. outcome is 1 (won, or replied interested), 0, or None while open."""

    id: str
    name: str
    start: str | None
    decided_at: str | None
    outcome: int | None
    features: list[Feature] = field(default_factory=list)


def _days(earlier: str, later: str) -> int:
    return (date.fromisoformat(later[:10]) - date.fromisoformat(earlier[:10])).days


def next_day(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def row_at(unit: Unit, t: str) -> dict[str, str | float]:
    """The unit's feature values as of day t. A dated value counts only if dated before t (guard rule 4);
    an undated one counts once the unit has started. A missing feature is unknown."""
    row: dict[str, str | float] = {}
    started = unit.start is None or unit.start <= t
    for f in sorted(unit.features, key=lambda f: f.known_at or ""):
        if (f.known_at is None and not started) or (f.known_at is not None and f.known_at >= t):
            continue
        if f.kind == "fact":
            if row.get(f.name) != "present":
                row[f.name] = f.value
        elif f.kind == DAYS_OPEN:
            if unit.start:
                row[f.name] = float(max(_days(unit.start, t), 0))
        elif f.kind == "recent":
            recent = f.known_at is None or _days(f.known_at, t) <= 30
            row[f.name] = row.get(f.name, 0.0) + (float(f.value) if recent else 0.0)
        else:
            row[f.name] = f.value
    return row


def _numeric_fields(rows: list[dict]) -> set[str]:
    """Fields whose every non-empty value is a number."""
    seen: dict[str, bool] = {}
    for props in rows:
        for k, v in props.items():
            number = isinstance(v, (int, float)) or (any(ch.isdigit() for ch in str(v)) and parse_number(v) is not None
                                                      and not any(ch.isalpha() for ch in str(v)))
            seen[k] = seen.get(k, True) and number
    return {k for k, ok in seen.items() if ok}


def deal_units(con, as_of: str) -> tuple[list[Unit], dict]:
    """Every deal as of a day, and the counts of deals left out.

    The count of people on a deal (deal_contact links) has no date and only grows, so it is never a
    feature (guard rule 5).
    """
    present_day = as_of >= today()
    fact_types = set(ontology()["facts"])
    account_of = {r["from_id"]: r["to_id"] for r in con.execute("SELECT from_id, to_id FROM link WHERE type='deal_account'")}
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
    read = read_ids(con)
    conversations: dict[int, list[tuple[int, str]]] = {}  # deal -> (source record, date) of each dated conversation
    read_records: set[int] = set()
    for r in con.execute(
        "SELECT o.id, o.props, o.prop_source, l.to_id deal FROM object o JOIN link l ON l.from_id=o.id AND"
        " l.type='interaction_deal' WHERE o.type='interaction'"
    ):
        day, record = json.loads(r["props"]).get("date"), json.loads(r["prop_source"]).get("file")
        if day and record:
            conversations.setdefault(r["deal"], []).append((record, day))
            if r["id"] in read:
                read_records.add(record)
    said: dict[tuple[int, int], set[str]] = {}  # (deal, source record) -> fact types found there
    for r in con.execute("SELECT object_id, predicate, source_record_id FROM fact WHERE status != 'rejected'"):
        if r["predicate"] in fact_types:
            said.setdefault((r["object_id"], r["source_record_id"]), set()).add(r["predicate"])
    deals = [dict(r) for r in con.execute("SELECT id, key, name, props FROM object WHERE type='deal' ORDER BY id")]
    for d in deals:
        d["props"] = json.loads(d["props"])
    numeric = _numeric_fields([{k: v for k, v in d["props"].items() if k not in STRUCTURAL} for d in deals])
    out, info = [], {"left_out_no_close_date": 0, "created_after_as_of": 0, "close_date_after_today": 0}
    for d in deals:
        props = d["props"]
        result = props.get("outcome") or "open"
        if result not in ("won", "lost", "open"):
            continue  # a Sellbird person who never replied is not a deal
        start, closed = props.get("create_date"), props.get("close_date")
        if start and start > as_of:
            info["created_after_as_of"] += 1
            continue
        outcome, decided_at = (1 if result == "won" else 0) if result != "open" else None, None
        if outcome is not None:
            if closed and closed <= as_of:
                decided_at = closed
            elif closed and present_day:
                decided_at = as_of  # the record says decided, with a close date still ahead
                info["close_date_after_today"] += 1
            elif closed:
                outcome = None  # decided after as_of, so open as of then
            elif not present_day:
                info["left_out_no_close_date"] += 1
                continue  # no telling whether it was decided by then
        features = [Feature("source", d["key"].split(":", 1)[0], None, "record_snapshot")]
        for k, v in props.items():
            if k in STRUCTURAL or v in (None, ""):
                continue
            if k in numeric:
                features.append(Feature(k, float(v) if isinstance(v, (int, float)) else parse_number(v), None,
                                        "record_snapshot", "band"))
            else:
                features.append(Feature(k, str(v), None, "record_snapshot"))
        if isinstance(props.get("amount"), (int, float)):
            features.append(Feature("amount_band", analyze.amount_band(props["amount"]), None, "record_snapshot"))
        account = accounts.get(account_of.get(d["id"]), {})
        own = {f.name for f in features}
        for k, v in account.items():
            if k not in analyze.ACCOUNT_SKIP and k not in own and v not in (None, ""):
                features.append(Feature(k, str(v), None, "record_snapshot"))
        if isinstance(account.get("employees"), (int, float)) and "company_size" not in own:
            features.append(Feature("company_size", analyze.size_band(account["employees"]), None, "record_snapshot"))
        if start:
            features.append(Feature(DAYS_OPEN, 0.0, None, "create_date", DAYS_OPEN))
        features.append(Feature(RECENT, 0.0, None, "conversation_date", "recent"))
        for record, day in conversations.get(d["id"], []):
            features.append(Feature(RECENT, 1.0, day, "conversation_date", "recent"))
            found = said.get((d["id"], record), set())
            for kind in sorted(fact_types):
                if kind in found:
                    features.append(Feature(kind, "present", day, "conversation_date", "fact"))
                elif record in read_records:
                    features.append(Feature(kind, "absent", day, "conversation_date", "fact"))
        out.append(Unit(str(d["id"]), d["name"] or str(d["id"]), start, decided_at, outcome, features))
    return out, info


def guard(units: list[Unit], kind: str = "deal") -> tuple[list[dict], list[str]]:
    """The fields the leakage guard excludes, each with its reason (rules 1 to 3), and notes.

    Rule 4 (values dated at or after the as-of day) is applied per value by row_at. Rule 5 is applied
    by never building the feature.
    """
    yes, no = WORDS[kind]
    decided = [u for u in units if u.outcome is not None]
    still_open = [u for u in units if u.outcome is None]
    names: dict[str, Feature] = {}
    for u in units:
        for f in u.features:
            names.setdefault(f.name, f)
    excluded, notes = [], []
    if not still_open:
        notes.append(f"There are no open {kind}s, so Hunter could not check for fields filled in only once a {kind} "
                     "is decided (guard rule 2).")
    for name in sorted(names):
        f = names[name]
        if f.kind == "fact" or f.kind in (DAYS_OPEN, "recent"):
            continue  # dated values: rule 4 guards them one value at a time
        if name == "stage":
            excluded.append({"dimension": name, "rule": 1, "reason": f"Hunter keeps only a {kind}'s final stage, which "
                                                                     f"restates whether it was {yes} or {no}"})
            continue
        if name in OUTCOME_NAMES or analyze.OUTCOME_LIKE.search(name):
            excluded.append({"dimension": name, "rule": 1, "reason": f"it restates whether the {kind} was {yes} or {no}"})
            continue
        if f.known_at is not None:
            continue
        having = [u for u in decided if any(g.name == name for g in u.features)]
        if still_open and len(having) >= MIN_SEGMENT and not any(any(g.name == name for g in u.features) for u in still_open):
            excluded.append({"dimension": name, "rule": 2, "reason": f"it is filled in on {len(having)} decided {kind}s "
                                                                     f"and on no open {kind}, so it is likely recorded at the end"})
            continue
        sides = {u.outcome for u in having}
        if len(having) >= 3 and len(sides) == 1:
            side = yes if sides.pop() == 1 else no
            excluded.append({"dimension": name, "rule": 3,
                             "reason": f"it is filled in only on {side} {kind}s ({len(having)} of them)"})
    return excluded, notes
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `29 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Build deal units with as-of features and a leakage guard" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Prospect units from the outreach events

**Files:**
- Modify: `src/hunter/predict.py` (append)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: from Task 3, `Feature`, `Unit`, `next_day`, `row_at`, `deal_units`; `checks.fit(current, got) -> str` and `checks.save_set`. The outreach events as `hunter-outreach` logs them in the brain's `event` table: `outreach_sent` (`prospect`, `step`), `outreach_reply` and `outreach_opt_out` (`target="prospect:<id>"`, `conversation`, which is `""` for a reply found only in the Gmail thread), `outreach_bounce` (`target="prospect:<id>"`), `reply_sorted` (`conversation`, `sort` in `interested`, `not now`, `no`, `out of office`), `outreach_draft` (`account`, `prospect`, `step`, `angle`), `person_found` (`target="account:<id>"`, `prospect`, `source`). Check answers are `check:<slug>` facts on the account; a reading is a `lead_checked` event with `check_set`; the check set is the latest approved `proposal` of kind `check_set`.
- Produces: `FIRST_WAIT = 21`, `LAST_WAIT = 14`, `OUTREACH`; `fit_at(con, account_id, at) -> str | None`; `prospect_units(con, as_of) -> tuple[list[Unit], dict]` (info keys `bounced`, `waiting`, `out_of_office`, `not_sorted`, `found_in_thread`); `_add_days(day, days) -> str`; `units(con, kind, as_of) -> tuple[list[Unit], dict]`. Test helpers: `event(con, ts, type_, **payload)`, `sent(con, pid, *days)`, `replied(con, pid, day, conversation, sort=None, kind="outreach_reply")`, fixture `outreach` (prospects `p-quiet`, `p-recent`, `p-yes`, `p-later`, `p-out`, `p-bounce`, `p-away`, `p-unsorted`, `p-thread`).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- prospect units, from the outreach events ------------------------------------------------------


def event(con, ts, type_, **payload):
    """An event at a given time, as hunter-outreach logs it."""
    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?,?,?,?)", (ts, type_, "test", json.dumps(payload)))


def sent(con, pid, *days):
    for step, day in enumerate(days, start=1):
        event(con, f"{day}T10:00:00Z", "outreach_sent", target=f"outbox:{pid}-{step}", step=step, prospect=pid)


def replied(con, pid, day, conversation, sort=None, kind="outreach_reply"):
    event(con, f"{day}T11:00:00Z", kind, target=f"prospect:{pid}", conversation=conversation)
    if sort:
        event(con, f"{day}T12:00:00Z", "reply_sorted", target=f"prospect:{pid}", conversation=conversation, sort=sort,
              quote="a quote from the reply")


@pytest.fixture
def outreach(con):
    sent(con, "p-quiet", "2026-01-05", "2026-01-08", "2026-01-12")
    sent(con, "p-recent", "2026-03-20")
    sent(con, "p-yes", "2026-01-05")
    replied(con, "p-yes", "2026-01-07", "c-yes", "interested")
    sent(con, "p-later", "2026-01-05")
    replied(con, "p-later", "2026-01-07", "c-later", "not now")
    sent(con, "p-out", "2026-01-05")
    replied(con, "p-out", "2026-01-09", "c-out", kind="outreach_opt_out")
    sent(con, "p-bounce", "2026-01-05")
    event(con, "2026-01-05T10:05:00Z", "outreach_bounce", target="prospect:p-bounce", cancelled=2)
    sent(con, "p-away", "2026-01-05")
    replied(con, "p-away", "2026-01-06", "c-away", "out of office")
    sent(con, "p-unsorted", "2026-01-05")
    replied(con, "p-unsorted", "2026-01-06", "c-unsorted")
    sent(con, "p-thread", "2026-01-05")
    event(con, "2026-01-06T11:00:00Z", "outreach_reply", target="prospect:p-thread", conversation="", found="thread")
    con.commit()
    return con


def test_prospects_are_decided_by_the_reply_rules(outreach):
    found, info = predict.prospect_units(outreach, "2026-03-31")
    units = {u.id: u for u in found}
    assert (units["p-quiet"].outcome, units["p-quiet"].decided_at) == (0, "2026-01-26")  # 21 after the first, 14 after the last
    assert units["p-recent"].outcome is None
    assert (units["p-yes"].outcome, units["p-yes"].decided_at) == (1, "2026-01-07")
    assert (units["p-later"].outcome, units["p-out"].outcome) == (0, 0)
    assert "p-bounce" not in units
    assert all(units[p].outcome is None for p in ("p-away", "p-unsorted", "p-thread"))
    assert info == {"bounced": 1, "waiting": 1, "out_of_office": 1, "not_sorted": 1, "found_in_thread": 1}
    assert units["p-yes"].start == "2026-01-05"


def test_the_later_of_the_two_waits_decides_a_no(con):
    sent(con, "p-1", "2026-01-01", "2026-01-15")  # 21 days after the first is 01-22; 14 after the last is 01-29
    con.commit()
    assert predict.prospect_units(con, "2026-01-28")[0][0].outcome is None
    assert predict.prospect_units(con, "2026-01-29")[0][0].decided_at == "2026-01-29"


def test_a_reply_sorted_after_the_as_of_day_is_still_open_then(outreach):
    event(outreach, "2026-02-10T10:00:00Z", "reply_sorted", target="prospect:p-unsorted", conversation="c-unsorted",
          sort="interested", quote="a quote from the reply")
    assert {u.id: u.outcome for u in predict.prospect_units(outreach, "2026-02-01")[0]}["p-unsorted"] is None
    assert {u.id: u.outcome for u in predict.prospect_units(outreach, "2026-02-10")[0]}["p-unsorted"] == 1


def test_prospect_features_come_from_before_the_first_send(con):
    from hunter import checks

    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview.example",
                                         "industry": "dental", "company_size": "11-50"}], "sellbird")
    account = ingest.find_alias(con, "account", "id:sellbird:c1")
    set_id = checks.save_set(con, [
        {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must", "source": "offer"},
        {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must", "source": "offer"},
        {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice", "source": "offer"},
    ], "Booking software", "chat")
    con.execute("UPDATE proposal SET created_at='2026-01-01T09:00:00Z', decided_at='2026-01-01T09:00:00Z' WHERE id=?", (set_id,))
    page = ingest.put_source(con, "web", "web_page", "https://lakeview.example/", {"account_id": account, "url": "x"},
                             "Booking by phone only. Dr. Avery and Dr. Brooks.")[0]
    for slug in ("phone_only_booking", "several_dentists"):
        con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                    " VALUES (?,?,?,?,?,?,?,?)", (account, f"check:{slug}", "yes", "extracted", page, "Booking by phone only.",
                                                  "2026-01-02T09:00:00Z", "agent"))
    event(con, "2026-01-02T09:00:00Z", "lead_checked", target=f"account:{account}", check_set=set_id, domain="lakeview.example")
    event(con, "2026-01-03T09:00:00Z", "person_found", target=f"account:{account}", prospect="p-1", status="verified",
          source="published", sendable=True, reason="")
    event(con, "2026-01-04T09:00:00Z", "outreach_draft", target="outbox:1", account=account, prospect="p-1", step=1,
          angle="phone bookings", sources=[])
    sent(con, "p-1", "2026-01-05")
    con.commit()
    unit = predict.prospect_units(con, "2026-03-01")[0][0]
    row = predict.row_at(unit, unit.start)
    assert row == {"industry": "dental", "company_size": "11-50", "angle": "phone bookings", "source": "published", "fit": "fits"}
    assert {f.name: f.known_from for f in unit.features}["angle"] == "event_time"
    event(con, "2026-02-01T09:00:00Z", "lead_checked", target=f"account:{account}", check_set=set_id, domain="lakeview.example")
    con.commit()
    assert "fit" not in predict.row_at(predict.prospect_units(con, "2026-03-01")[0][0], "2026-01-05")  # checked again since


def test_a_prospect_emailed_again_later_waits_for_the_last_email(con):
    sent(con, "p-1", "2026-01-01")
    sent(con, "p-1", "2026-03-01")
    con.commit()
    assert predict.prospect_units(con, "2026-02-01")[0][0].outcome == 0
    assert predict.prospect_units(con, "2026-03-10")[0][0].outcome is None
    assert predict.prospect_units(con, "2026-03-15")[0][0].decided_at == "2026-03-15"
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'prospect_units'`; the 29 earlier tests pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
FIRST_WAIT, LAST_WAIT = 21, 14  # days without a reply, after the first and after the last email, before a no
OUTREACH = ("outreach_sent", "outreach_reply", "outreach_opt_out", "outreach_bounce", "reply_sorted", "outreach_draft",
            "person_found")


def fit_at(con, account_id: int, at: str) -> str | None:
    """A company's fit as it stood at a time: the check set approved before it and the answers stored before it.

    None when the company was checked again at or after that time, since its earlier answers may be gone.
    """
    target = f"account:{account_id}"
    if con.execute("SELECT 1 FROM event WHERE type='lead_checked' AND json_extract(payload, '$.target')=? AND ts >= ?",
                   (target, at)).fetchone():
        return None
    row = con.execute("SELECT id, payload FROM proposal WHERE kind='check_set' AND status='approved' AND decided_at < ?"
                      " ORDER BY id DESC LIMIT 1", (at,)).fetchone()
    if not row:
        return "not checked"
    current = {"id": row["id"], **json.loads(row["payload"])}
    if not con.execute("SELECT 1 FROM event WHERE type='lead_checked' AND json_extract(payload, '$.target')=?"
                       " AND json_extract(payload, '$.check_set')=? AND ts < ?", (target, current["id"], at)).fetchone():
        return "not checked"
    got = {}
    for check in current["checks"]:
        answer = con.execute(
            "SELECT value FROM fact WHERE object_id=? AND predicate=? AND status != 'rejected' AND created_at < ?"
            " ORDER BY status = 'confirmed' DESC, id DESC LIMIT 1", (account_id, f"check:{check['slug']}", at)).fetchone()
        if answer:
            got[check["slug"]] = {"answer": answer["value"]}
    return checks.fit(current, got)


def prospect_units(con, as_of: str) -> tuple[list[Unit], dict]:
    """Each person emailed from Hunter, as of a day. Yes is a reply sorted interested; no is a reply sorted
    not now or no, an opt-out, or no reply by the later of 21 days after the first email and 14 after the last.
    A bounced address was never reached and is left out."""
    cut = next_day(as_of)
    people: dict[str, dict] = {}
    sorts: dict[str, str] = {}
    for r in con.execute(f"SELECT id, ts, type, payload FROM event WHERE type IN ({','.join('?' * len(OUTREACH))})"
                         " AND ts < ? ORDER BY id", (*OUTREACH, cut)):
        payload = json.loads(r["payload"])
        if r["type"] == "reply_sorted":
            sorts[payload["conversation"]] = payload["sort"]
            continue
        target = str(payload.get("target", ""))
        pid = str(payload.get("prospect") or (target.split(":", 1)[1] if target.startswith("prospect:") else ""))
        if not pid:
            continue
        p = people.setdefault(pid, {"sends": [], "replies": [], "opt_outs": [], "bounced": False, "draft": None, "found": None})
        if r["type"] == "outreach_sent":
            p["sends"].append((r["id"], r["ts"]))
        elif r["type"] == "outreach_reply":
            p["replies"].append((r["ts"], payload.get("conversation") or ""))
        elif r["type"] == "outreach_opt_out":
            p["opt_outs"].append(r["ts"])
        elif r["type"] == "outreach_bounce":
            p["bounced"] = True
        elif r["type"] == "outreach_draft" and int(payload.get("step") or 0) == 1 and not p["sends"]:
            p["draft"] = payload
        elif r["type"] == "person_found" and not p["sends"]:
            p["found"] = {**payload, "account": target.split(":", 1)[1] if target.startswith("account:") else None}
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
    deals = {r["key"]: (r["name"], json.loads(r["props"])) for r in con.execute("SELECT key, name, props FROM object WHERE type='deal'")}
    info = {"bounced": 0, "waiting": 0, "out_of_office": 0, "not_sorted": 0, "found_in_thread": 0}
    out = []
    for pid, p in sorted(people.items()):
        if not p["sends"]:
            continue
        if p["bounced"]:
            info["bounced"] += 1
            continue
        first, last = p["sends"][0][1], p["sends"][-1][1]
        decisive = [(ts, 0) for ts in p["opt_outs"]]
        pending = []
        for ts, conversation in p["replies"]:
            sort = sorts.get(conversation) if conversation else None
            if sort == "interested":
                decisive.append((ts, 1))
            elif sort in ("not now", "no"):
                decisive.append((ts, 0))
            else:
                pending.append("found_in_thread" if not conversation else "out_of_office" if sort == "out of office" else "not_sorted")
        outcome = decided_at = None
        if decisive:
            ts, outcome = min(decisive)
            decided_at = ts[:10]
        elif pending:
            for kind in pending:
                info[kind] += 1
        else:
            no_by = max(_add_days(first[:10], FIRST_WAIT), _add_days(last[:10], LAST_WAIT))
            if no_by <= as_of:
                outcome, decided_at = 0, no_by
            else:
                info["waiting"] += 1
        found, draft = p["found"] or {}, p["draft"] or {}
        account_id = found.get("account") or draft.get("account")
        account = accounts.get(int(account_id), {}) if str(account_id or "").isdigit() else {}
        name, person = deals.get(f"sellbird:{pid}", (None, {}))
        features = []
        for key in ("industry",):
            if account.get(key):
                features.append(Feature(key, str(account[key]), None, "record_snapshot"))
        size = account.get("company_size") or (analyze.size_band(account["employees"])
                                                if isinstance(account.get("employees"), (int, float)) else None)
        if size:
            features.append(Feature("company_size", str(size), None, "record_snapshot"))
        for key in ("seniority", "department"):
            if person.get(key):
                features.append(Feature(key, str(person[key]), None, "record_snapshot"))
        if draft.get("angle"):
            features.append(Feature("angle", str(draft["angle"]), None, "event_time"))
        if found.get("source"):
            features.append(Feature("source", str(found["source"]), None, "event_time"))
        fit = fit_at(con, int(account_id), first) if str(account_id or "").isdigit() else None
        if fit:
            features.append(Feature("fit", fit, None, "event_time"))
        out.append(Unit(pid, name or f"prospect {pid}", first[:10], decided_at, outcome, features))
    return out, info


def _add_days(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def units(con, kind: str, as_of: str) -> tuple[list[Unit], dict]:
    """Deals or outreach prospects as of a day, and the counts of those left out."""
    return deal_units(con, as_of) if kind == "deal" else prospect_units(con, as_of)
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `34 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Build prospect units from the outreach events" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Choosing the tier and estimating

**Files:**
- Modify: `src/hunter/predict.py` (append)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: Tasks 1 to 3: `jeffreys`, `segment_rate`, `fit_segments`, `choose_segments`, `Segments`, `fit_logistic`, `Fit`, `model_interval`, `_sigmoid`, `_eta`, `_log_loss_one`, `Row`, `Unit`, `Feature`, `row_at`, `WORDS`, `DAYS_OPEN`, and the constants.
- Produces: `TIER_NAMES = {"T0": "base rate", "T1": "segment rate", "T2": "model"}`; `UNKNOWN = "unknown"`, `OTHER = "other"`; `_edges(values) -> list[float]`; `_band_label(value, edges) -> str`; dataclass `Model(fit: Fit, columns: list[tuple[str, str]], fields: list[str], lam: float, decided: int)`; dataclass `Fitted(kind, decided, yes, allowed, base, segments=None, model=None, bands={}, kept={}, numbers=[], notes=[], skipped=[], known_from={})` with property `minority`, where `allowed` is `none`, `T0`, `T1` or `T2`; `_categories(row, fitted) -> dict[str, str]`; `_row_times(unit, kind, at) -> list[str]`; `_month_after(day) -> str` (the first day of the next month); `_encode(row, model, fitted) -> Row`; `_columns(fitted, rows_of, gains)`; `_fit_model(fitted, train, at, kind, gains) -> Model | None`; `fit_tiers(train: list[Unit], at: str, kind="deal", excluded=frozenset()) -> Fitted` (every unit in `train` decided before `at`); `predict_unit(fitted, unit, when) -> dict` with keys `T0`, `T1` and `T2` (each `(estimate, low, high)`, present when that tier ran), `segment` (`{"dimension", "value", "yes", "of"}`, with `yes` and `of` `None` when the unit's value has no segment) and `row`; `estimate(train, targets, at, kind="deal", excluded=frozenset()) -> tuple[Fitted, list[tuple[Unit, dict]]]`. Test helpers: `unit(i, y, start="2025-01-01", decided="2025-06-01", **values)`, `history(n, yes, **fields)`, `leaning(i, y)`, `AT = "2025-07-01"`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- choosing the tier and estimating -------------------------------------------------------------


def unit(i, y, start="2025-01-01", decided="2025-06-01", **values):
    features = [predict.Feature(k, v, None, "record_snapshot") for k, v in values.items()]
    return predict.Unit(str(i), f"Deal {i}", start, decided if y is not None else None, y, features)


def history(n, yes, **fields):
    """n decided units, the first `yes` of them won. Each field maps to a function of (index, outcome)."""
    return [unit(i, int(i < yes), **{k: f(i, int(i < yes)) for k, f in fields.items()}) for i in range(n)]


def leaning(i, y):
    """Won units mostly in a, lost units mostly in b, without separating them completely."""
    return "a" if (y and i % 5) or (not y and i % 3 == 0) else "b"


AT = "2025-07-01"


def test_under_twenty_decided_is_not_enough_data():
    assert predict.fit_tiers(history(19, 9), AT).allowed == "none"
    assert predict.fit_tiers(history(20, 9), AT).allowed == "T0"


def test_segment_rates_need_ten_of_the_rarer_outcome():
    assert predict.fit_tiers(history(30, 9, industry=leaning), AT).allowed == "T0"
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    assert fitted.allowed == "T1" and fitted.segments.dimension == "industry"


@pytest.mark.parametrize("n, yes, allowed", [(99, 30, "T1"), (100, 24, "T1"), (100, 25, "T2")])
def test_the_model_needs_a_hundred_decided_and_twenty_five_of_the_rarer(n, yes, allowed):
    assert predict.fit_tiers(history(n, yes, industry=leaning), AT).allowed == allowed


def test_the_model_keeps_within_its_column_cap():
    region = lambda i, y: ("north" if i % 4 else "east") if y else ("south" if i % 2 else "west")  # 3 columns
    fitted = predict.fit_tiers(history(100, 25, region=region, plan=leaning), AT)  # 25 of the rarer: a cap of 2
    assert fitted.allowed == "T2" and fitted.model.fields == ["plan"] and len(fitted.model.columns) <= 2
    assert predict.MAX_COLUMNS == 20


def test_a_rare_value_is_pooled_into_other():
    rare = lambda i, y: "tiny" if i in (0, 50, 51, 52) else leaning(i, y)
    fitted = predict.fit_tiers(history(60, 25, industry=rare), AT)
    assert "tiny" not in fitted.kept["industry"]
    preds = predict.predict_unit(fitted, unit(99, None, industry="tiny"), AT)
    assert preds["segment"]["value"] == "other"


def test_a_unit_with_no_value_for_the_segment_field_gets_the_base_rate():
    fitted = predict.fit_tiers(history(30, 10, industry=leaning), AT)
    preds = predict.predict_unit(fitted, unit(99, None), AT)
    assert preds["T1"] == fitted.base and preds["segment"] == {"dimension": "industry", "value": "unknown", "yes": None, "of": None}


def test_one_outcome_only_gives_the_base_rate_and_says_why():
    fitted = predict.fit_tiers(history(30, 30, industry=leaning), AT)
    assert fitted.allowed == "T0" and fitted.base[2] == 1.0
    assert "Every decided deal was won" in fitted.notes[0]


def test_a_model_that_does_not_settle_falls_back_and_says_so(monkeypatch):
    monkeypatch.setattr(predict, "fit_logistic", lambda *args, **kwargs: None)
    fitted = predict.fit_tiers(history(100, 25, industry=leaning), AT)
    assert fitted.allowed == "T1" and "The model fit did not settle." in fitted.notes


def test_estimate_gives_every_target_each_tier_it_can():
    fitted, preds = predict.estimate(history(100, 25, industry=leaning), [unit(99, None, industry="a")], AT)
    (target, pred), = preds
    assert set(pred) >= {"T0", "T1", "T2"} and pred["segment"]["value"] == "a"
    assert pred["T1"][0] > fitted.base[0]


def test_a_field_with_more_than_thirty_values_is_skipped():
    fitted = predict.fit_tiers(history(200, 60, industry=leaning, note=lambda i, y: f"note {i % 40}"), AT)
    assert {"dimension": "note", "reason": "40 distinct values, more than 30"} in fitted.skipped
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'fit_tiers'`; the 34 earlier tests pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
# --- choosing the tier and estimating ------------------------------------------------------------

TIER_NAMES = {"T0": "base rate", "T1": "segment rate", "T2": "model"}
UNKNOWN, OTHER = "unknown", "other"


def _edges(values: list[float]) -> list[float]:
    """The quartile cut points of some numbers, without repeats."""
    ordered = sorted(values)
    if not ordered:
        return []
    return sorted({ordered[min(int(len(ordered) * q), len(ordered) - 1)] for q in (0.25, 0.5, 0.75)})


def _band_label(value: float, edges: list[float]) -> str:
    for i, edge in enumerate(edges):
        if value < edge:
            return f"under {edge:g}" if i == 0 else f"{edges[i - 1]:g} to under {edge:g}"
    return f"{edges[-1]:g} and over" if edges else "any"


@dataclass
class Model:
    fit: Fit
    columns: list[tuple[str, str]]  # (field, value) for a category; (field, "log") and (field, "unknown") for a number
    fields: list[str]
    lam: float
    decided: int


@dataclass
class Fitted:
    """Everything fitted on one training set: the counts, the tier the counts allow, and each tier's fit."""

    kind: str
    decided: int
    yes: int
    allowed: str  # none, T0, T1 or T2
    base: tuple[float, float, float]
    segments: Segments | None = None
    model: Model | None = None
    bands: dict[str, list[float]] = field(default_factory=dict)
    kept: dict[str, set[str]] = field(default_factory=dict)
    numbers: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    known_from: dict[str, str] = field(default_factory=dict)

    @property
    def minority(self) -> int:
        return min(self.yes, self.decided - self.yes)


def _categories(row: dict, fitted: Fitted) -> dict[str, str]:
    """A row's category values after banding and pooling: a value too rare in training reads other."""
    out = {}
    for name, keep in fitted.kept.items():
        value = row.get(name)
        if value is None:
            out[name] = UNKNOWN
            continue
        if name in fitted.bands:
            value = _band_label(float(value), fitted.bands[name])
        out[name] = value if value in keep or value == UNKNOWN else OTHER
    return out


def _row_times(unit: Unit, kind: str, at: str) -> list[str]:
    """When a decided unit is seen in training: a deal at its start and each month start before its
    decision (the latest three), a prospect once, at its first send."""
    end = unit.decided_at or at
    if kind == "prospect" or not unit.start:
        return [unit.start or end]
    times, month = [unit.start], _month_after(unit.start)
    while month < end:
        times.append(month)
        month = _month_after(month)
    return times[-ROWS_PER_DEAL:]


def _month_after(day: str) -> str:
    d = date.fromisoformat(day)
    return date(d.year + d.month // 12, d.month % 12 + 1, 1).isoformat()


def _encode(row: dict, model: Model, fitted: Fitted) -> Row:
    cats = _categories(row, fitted)
    out: Row = [(0, 1.0)]
    for j, (name, value) in enumerate(model.columns, start=1):
        if name in fitted.numbers:
            number = row.get(name)
            if value == "log" and number is not None:
                out.append((j, math.log1p(max(float(number), 0.0))))
            elif value == UNKNOWN and number is None:
                out.append((j, 1.0))
        elif cats.get(name) == value:
            out.append((j, 1.0))
    return out


def _columns(fitted: Fitted, rows_of: list[list[dict]], gains: dict[str, float]) -> list[tuple[str, str]]:
    """Columns for the fields that beat the base rate, best first, while the count stays within the cap.

    A category gives one column per value but its most common; a number gives log(1 + x), and a 0/1
    column when it is sometimes unknown. A field that would pass the cap is skipped.
    """
    cap = min(fitted.minority // 10, MAX_COLUMNS)
    columns: list[tuple[str, str]] = []
    for name in sorted((n for n, g in gains.items() if g > 0), key=lambda n: (-gains[n], n)):
        if name in fitted.numbers:
            unknown = any(name not in r for rows in rows_of for r in rows)
            extra = [(name, "log")] + ([(name, UNKNOWN)] if unknown else [])
        else:
            weight: dict[str, float] = {}
            for rows in rows_of:
                for r in rows:
                    value = _categories(r, fitted)[name]
                    weight[value] = weight.get(value, 0.0) + 1.0 / len(rows)
            common = max(sorted(weight), key=lambda v: weight[v])
            extra = [(name, v) for v in sorted(weight) if v != common]
        if extra and len(columns) + len(extra) <= cap:
            columns += extra
    return columns


def _fit_model(fitted: Fitted, train: list[Unit], at: str, kind: str, gains: dict[str, float]) -> Model | None:
    """T2: ridge logistic regression on the fields that beat the base rate.

    Columns are standardised by giving each one the penalty lam times its weighted variance, which is
    the same fit as standardising the columns, while the rows stay sparse. The penalty is chosen by
    log loss on the latest 25% of the training units, then the model is refitted on all of them.
    """
    recent = sorted(train, key=lambda u: u.decided_at or at)[-MAX_T2_UNITS:]
    rows_of = [[row_at(u, t) for t in _row_times(u, kind, at)] for u in recent]
    model = Model(Fit([], []), _columns(fitted, rows_of, gains), [], 0.0, len(recent))
    data: list[tuple[Row, float, float, int]] = []
    spread: list[float] = []
    while True:  # encode again after dropping a column that never varies
        data = [(_encode(r, model, fitted), float(u.outcome), 1.0 / len(rows), i)
                for i, (u, rows) in enumerate(zip(recent, rows_of)) for r in rows]
        size, total = len(model.columns) + 1, sum(d[2] for d in data)
        sums, squares = [0.0] * size, [0.0] * size
        for row, _, w, _ in data:
            for j, v in row:
                sums[j] += w * v
                squares[j] += w * v * v
        spread = [max(squares[j] / total - (sums[j] / total) ** 2, 0.0) for j in range(size)]
        flat = [j for j in range(1, size) if spread[j] <= 1e-12]
        if not flat:
            break
        model.columns = [c for j, c in enumerate(model.columns, start=1) if j not in flat]
    model.fields = list(dict.fromkeys(name for name, _ in model.columns))
    if not model.columns:
        fitted.notes.append("No field predicted past outcomes better than the overall rate, so the model was not fitted.")
        return None
    split = int(len(recent) * 0.75)
    early, late = [d for d in data if d[3] < split], [d for d in data if d[3] >= split]
    best, best_loss, start = None, math.inf, None
    for lam in LAMBDAS:
        penalty = [0.0] + [lam * s for s in spread[1:]]
        fit = fit_logistic([d[0] for d in early], [d[1] for d in early], [d[2] for d in early], penalty, start)
        if fit is None:
            continue
        start = fit.coef
        weight = sum(d[2] for d in late)
        loss = sum(d[2] * _log_loss_one(_sigmoid(_eta(d[0], fit.coef)), int(d[1])) for d in late) / weight if weight else 0.0
        if loss < best_loss:
            best, best_loss = (lam, fit.coef), loss
    fit = None
    if best is not None:
        penalty = [0.0] + [best[0] * s for s in spread[1:]]
        fit = fit_logistic([d[0] for d in data], [d[1] for d in data], [d[2] for d in data], penalty, best[1])
    if fit is None:
        fitted.notes.append("The model fit did not settle.")
        return None
    model.fit, model.lam = fit, best[0]
    return model


def fit_tiers(train: list[Unit], at: str, kind: str = "deal", excluded: frozenset[str] | set[str] = frozenset()) -> Fitted:
    """Fit every tier the counts allow on decided units. Units must all be decided before `at`."""
    yes_word, no_word = WORDS[kind]
    k, n = sum(u.outcome for u in train), len(train)
    fitted = Fitted(kind, n, k, "none", jeffreys(k, n))
    if n < MIN_DECIDED:
        fitted.notes.append(f"Not enough data: {n} decided, and Hunter needs {MIN_DECIDED} before it gives an estimated chance.")
        return fitted
    fitted.allowed = "T0"
    if fitted.minority == 0:
        fitted.notes.append(f"Every decided {kind} was {yes_word if k else no_word}, so only the overall rate can be given.")
        return fitted
    if fitted.minority < MIN_MINORITY_T1:
        fitted.notes.append(f"Only {fitted.minority} {kind}s were {yes_word if k < n - k else no_word}; segment rates "
                            f"need {MIN_MINORITY_T1}.")
        return fitted
    rows = [row_at(u, u.decided_at or at) for u in train]
    ys = [u.outcome for u in train]
    kinds: dict[str, str] = {}
    for u in train:
        for f in u.features:
            if f.name not in excluded:
                kinds.setdefault(f.name, f.kind)
                fitted.known_from.setdefault(f.name, f.known_from)
    fitted.numbers = sorted(nm for nm, kd in kinds.items() if kd in (DAYS_OPEN, "recent"))
    for name, kd in sorted(kinds.items()):
        if kd == "band" or kd in (DAYS_OPEN, "recent"):
            fitted.bands[name] = _edges([float(r[name]) for r in rows if r.get(name) is not None])
    for name, kd in sorted(kinds.items()):
        counts: dict[str, int] = {}
        for r in rows:
            value = r.get(name)
            if value is not None:
                label = _band_label(float(value), fitted.bands[name]) if name in fitted.bands else value
                counts[label] = counts.get(label, 0) + 1
        keep = {v for v, c in counts.items() if c >= MIN_SEGMENT and v != UNKNOWN}
        pooled = len(keep) + (1 if len(keep) < len(counts) else 0)
        if pooled > MAX_VALUES:
            fitted.skipped.append({"dimension": name, "reason": f"{pooled} distinct values, more than {MAX_VALUES}"})
            continue
        fitted.kept[name] = keep
    table = {}
    for name in fitted.kept:
        values = [_categories(r, fitted)[name] for r in rows]
        table[name] = [None if v == UNKNOWN else v for v in values]
    t1_table = {nm: vs for nm, vs in table.items() if nm not in fitted.numbers}
    fitted.segments, gains = choose_segments(t1_table, ys)
    for name in fitted.numbers:
        number_fit = fit_segments(name, table[name], ys)
        if number_fit:
            gains[name] = number_fit.gain
    if fitted.segments:
        fitted.allowed = "T1"
    else:
        fitted.notes.append(f"No field predicted past {kind}s better than the overall rate.")
    if n >= MIN_DECIDED_T2 and fitted.minority >= MIN_MINORITY_T2:
        fitted.model = _fit_model(fitted, train, at, kind, gains)
        if fitted.model:
            fitted.allowed = "T2"
    return fitted


def predict_unit(fitted: Fitted, unit: Unit, when: str) -> dict:
    """Each tier's estimate for one unit as of a day: {tier: (estimate, low, high)}, and its T1 segment."""
    out: dict = {"T0": fitted.base, "segment": None}
    if fitted.allowed == "none":
        return out
    row = row_at(unit, when)
    seg = fitted.segments
    if seg:
        value = _categories(row, fitted).get(seg.dimension)
        if value in seg.counts:
            k, n = seg.counts[value]
            out["T1"] = segment_rate(seg.alpha, seg.beta, k, n)
            out["segment"] = {"dimension": seg.dimension, "value": value, "yes": k, "of": n}
        else:
            out["T1"] = fitted.base
            out["segment"] = {"dimension": seg.dimension, "value": value, "yes": None, "of": None}
    if fitted.model:
        out["T2"] = model_interval(fitted.model.fit, _encode(row, fitted.model, fitted))
    out["row"] = row
    return out


def estimate(train: list[Unit], targets: list[Unit], at: str, kind: str = "deal",
             excluded: frozenset[str] | set[str] = frozenset()) -> tuple[Fitted, list[tuple[Unit, dict]]]:
    """Fit on the decided units in `train` and estimate each target as of day `at`."""
    fitted = fit_tiers(train, at, kind, excluded)
    return fitted, [(u, predict_unit(fitted, u, at)) for u in targets]
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `46 passed`.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Choose the tier from the counts and estimate each open unit" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Scores and the backtest

**Files:**
- Modify: `src/hunter/predict.py` (append)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: Task 5's `fit_tiers`, `predict_unit`, `Fitted`, `TIER_NAMES`, `_month_after`; Task 3's `next_day`, `Unit`, `Feature`, `WORDS`.
- Produces: `brier(ps, ys, ws)`, `log_loss(ps, ys, ws)`, `skill(tier_brier, base_brier) -> float | None`; `scores(groups) -> dict` (keys `brier`, `brier_interval`, `log_loss`, `log_loss_interval`, `skill`, `skill_interval`; `groups` holds, per unit, `(estimate, base estimate, outcome, weight)` tuples); `verdict(skill_interval) -> str`; `calibration(predictions, kind="deal") -> dict` (`{"shown": False, "reason"}` or `{"shown": True, "rows"}`; predictions are `(estimate, outcome, weight, unit id)`); `_month_start(day)`; `origins_for(units, as_of) -> list[str]`; `backtest_units(units, kind, as_of, excluded=frozenset()) -> dict` (keys `kind`, `as_of`, `origins` (rows of `origin`, `decided`, `yes`, `tier_allowed`, `scored`), `tiers` (per tier `resolved`, the `scores` keys, `verdict`, `calibration`), `scored_units`, `resolved`, `unresolved`, `undated`, `notes`); `tier_and_label(fitted, bt) -> tuple[str, str, list[str]]` (the tier used, its label, and notes). Test helpers: `INDUSTRIES`, `synthetic(seed, decided=600, signal=True, months=24, first="2024-01-01") -> tuple[list[Unit], str]`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- scores and the backtest ----------------------------------------------------------------------


def test_scores_match_values_worked_out_by_hand():
    ps, ys, ws = [0.8, 0.3, 0.6], [1, 0, 0], [1.0, 1.0, 1.0]
    assert predict.brier(ps, ys, ws) == pytest.approx(0.163333, abs=1e-6)
    assert predict.log_loss(ps, ys, ws) == pytest.approx(0.498703, abs=1e-6)
    assert predict.brier([1 / 3] * 3, ys, ws) == pytest.approx(2 / 9)
    assert predict.skill(predict.brier(ps, ys, ws), 2 / 9) == pytest.approx(0.265, abs=1e-6)
    assert predict.skill(0.1, 0.0) is None


def test_the_bootstrap_gives_the_same_interval_twice():
    rng = random.Random(1)
    groups = [[(rng.random(), 0.4, rng.randrange(2), 1.0)] for _ in range(50)]
    first, second = predict.scores(groups), predict.scores(groups)
    assert first == second and first["skill_interval"][0] <= first["skill"] <= first["skill_interval"][1]


def test_a_calibration_table_needs_two_hundred_of_each():
    def predictions(yes, no):
        return [(0.3 + 0.4 * (i % 10) / 10, int(i < yes), 1.0, str(i)) for i in range(yes + no)]

    absent = predict.calibration(predictions(199, 200))
    assert absent == {"shown": False, "reason": "A calibration table needs 200 won and 200 lost among the scored deals. "
                                                "This history has 199 won and 200 lost."}
    table = predict.calibration(predictions(200, 200))
    assert table["shown"] and len(table["rows"]) == 10 and sum(r["units"] for r in table["rows"]) == 400


def test_origins_start_once_twenty_are_decided_and_keep_the_latest_24():
    found = [unit(i, i % 2, start="2020-01-01", decided=f"20{20 + i // 12}-{i % 12 + 1:02d}-15") for i in range(72)]
    origins = predict.origins_for(found, "2025-12-31")
    assert len(origins) == 24 and origins[-1] == "2025-12-01" and origins[0] == "2024-01-01"
    assert predict.origins_for(found[:30], "2022-06-30")[0] == "2021-09-01"  # the 20th was decided 2021-08-15


INDUSTRIES = ["logistics", "retail", "healthcare", "software"]


def synthetic(seed, decided=600, signal=True, months=24, first="2024-01-01"):
    """Deals over 24 months whose true chance is σ(−1 + 1.2·[logistics] + 0.8·[competitor named]), or σ(−1)."""
    rng = random.Random(seed)
    begin = date.fromisoformat(first)
    as_of = begin + timedelta(days=months * 30)
    out = []
    while sum(u.outcome is not None for u in out) < decided:
        i = len(out)
        industry, competitor = rng.choice(INDUSTRIES), rng.random() < 0.4
        logit = -1 + (1.2 * (industry == "logistics") + 0.8 * competitor if signal else 0)
        y = int(rng.random() < 1 / (1 + math.exp(-logit)))
        created = begin + timedelta(days=rng.randrange(months * 30 - 10))
        closed = created + timedelta(days=rng.randrange(10, 90))
        features = [predict.Feature("industry", industry, None, "record_snapshot"),
                    predict.Feature(predict.DAYS_OPEN, 0.0, None, "create_date", predict.DAYS_OPEN),
                    predict.Feature("competitor", "present" if competitor else "absent",
                                    (created + timedelta(days=5)).isoformat(), "conversation_date", "fact")]
        done = closed <= as_of
        out.append(predict.Unit(str(i), f"Deal {i}", created.isoformat(), closed.isoformat() if done else None,
                                y if done else None, features))
    return out, as_of.isoformat()


def test_the_backtest_finds_a_planted_signal():
    found, as_of = synthetic(seed=0)
    bt = predict.backtest_units(found, "deal", as_of)
    fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of))
    assert fitted.segments.dimension == "industry"
    assert bt["tiers"]["T2"]["skill_interval"][0] > 0
    assert predict.tier_and_label(fitted, bt)[:2] == ("T2", "backtested")
    assert bt["unresolved"] > 0 and len(bt["origins"]) <= 24


def test_with_no_signal_nothing_is_labelled_backtested():
    for seed in range(10):
        found, as_of = synthetic(seed=seed, signal=False)
        bt = predict.backtest_units(found, "deal", as_of)
        fitted = predict.fit_tiers([u for u in found if u.outcome is not None], predict.next_day(as_of))
        assert predict.tier_and_label(fitted, bt)[1] != "backtested", seed


def test_a_tier_with_under_twenty_resolved_predictions_is_not_scored():
    found, as_of = synthetic(seed=2, decided=40, months=4)
    bt = predict.backtest_units(found, "deal", as_of)
    assert any(t.get("verdict") == "too few resolved predictions to check" for t in bt["tiers"].values()) or not bt["tiers"]


def test_with_no_create_dates_the_history_cannot_be_replayed():
    found = [predict.Unit(str(i), f"Deal {i}", None, "2025-05-01", i % 2) for i in range(30)]
    bt = predict.backtest_units(found, "deal", "2025-12-31")
    assert bt["notes"] == ["No deal has a create date, so the history cannot be replayed."] and bt["undated"] == 30


def test_a_deal_closed_before_it_was_created_is_never_scored():
    found, as_of = synthetic(seed=3, decided=200)
    found.append(predict.Unit("odd", "Odd deal", "2025-06-01", "2025-03-01", 1))
    bt = predict.backtest_units(found, "deal", as_of)
    assert bt["undated"] >= 1 and bt["resolved"] == predict.backtest_units(found[:-1], "deal", as_of)["resolved"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'brier'` (and `'backtest_units'`, `'tier_and_label'`); the 46 earlier tests pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
# --- scores and the backtest ---------------------------------------------------------------------


def brier(ps: list[float], ys: list[int], ws: list[float]) -> float:
    return sum(w * (p - y) ** 2 for p, y, w in zip(ps, ys, ws)) / sum(ws)


def log_loss(ps: list[float], ys: list[int], ws: list[float]) -> float:
    return sum(w * _log_loss_one(p, y) for p, y, w in zip(ps, ys, ws)) / sum(ws)


def skill(tier_brier: float, base_brier: float) -> float | None:
    """Brier skill against the base rate: above 0 is better, 0 the same, below 0 worse. None when the base is perfect."""
    return None if base_brier == 0 else 1.0 - tier_brier / base_brier


def _metrics(sums: list[tuple[float, float, float, float]]) -> tuple[float, float, float | None]:
    w = sum(s[0] for s in sums)
    b, ll, b0 = (sum(s[i] for s in sums) / w for i in (1, 2, 3))
    return b, ll, skill(b, b0)


def scores(groups: list[list[tuple[float, float, int, float]]]) -> dict:
    """Brier, log loss and Brier skill, each with a 90% bootstrap interval that resamples units.

    groups holds, per unit, its predictions as (estimate, base-rate estimate, outcome, weight).
    """
    sums = [(sum(w for *_, w in g), sum(w * (p - y) ** 2 for p, _, y, w in g),
             sum(w * _log_loss_one(p, y) for p, _, y, w in g), sum(w * (b - y) ** 2 for _, b, y, w in g)) for g in groups]
    point = _metrics(sums)
    rng = random.Random(SEED)
    draws = [_metrics(rng.choices(sums, k=len(sums))) for _ in range(BOOTSTRAP)]

    def interval(i: int) -> list[float] | None:
        values = sorted(d[i] for d in draws if d[i] is not None)
        if not values:
            return None
        return [round(values[round(0.05 * (len(values) - 1))], 4), round(values[round(0.95 * (len(values) - 1))], 4)]

    return {"brier": round(point[0], 4), "brier_interval": interval(0), "log_loss": round(point[1], 4),
            "log_loss_interval": interval(1), "skill": None if point[2] is None else round(point[2], 4),
            "skill_interval": interval(2) if point[2] is not None else None}


def verdict(skill_interval: list[float] | None) -> str:
    if not skill_interval:
        return "not scored: the overall rate made no error to improve on"
    if skill_interval[0] > 0:
        return "better than your overall rate"
    if skill_interval[1] < 0:
        return "worse than your overall rate"
    return "not clearly better than your overall rate"


def calibration(predictions: list[tuple[float, int, float, str]], kind: str = "deal") -> dict:
    """Ten groups of equal weight by estimated chance, or the reason there is no table.

    predictions are (estimate, outcome, weight, unit id).
    """
    yes_word, no_word = WORDS[kind]
    outcome_of = {u: y for _, y, _, u in predictions}
    yes = sum(outcome_of.values())
    no = len(outcome_of) - yes
    if yes < CALIBRATION_EACH or no < CALIBRATION_EACH:
        return {"shown": False, "reason": f"A calibration table needs {CALIBRATION_EACH} {yes_word} and {CALIBRATION_EACH} "
                                          f"{no_word} among the scored {kind}s. This history has {yes} {yes_word} and {no} {no_word}."}
    ordered = sorted(predictions)
    total, before = sum(w for _, _, w, _ in ordered), 0.0
    groups: list[list[tuple[float, int, float, str]]] = [[] for _ in range(10)]
    for p in ordered:
        groups[min(9, int(10 * before / total))].append(p)
        before += p[2]
    rows = []
    for g in groups:
        if not g:
            continue
        weight = sum(w for _, _, w, _ in g)
        units = {u: y for _, y, _, u in g}
        rows.append({"mean_estimate": round(sum(p * w for p, _, w, _ in g) / weight, 3),
                     "observed_rate": round(sum(y * w for _, y, w, _ in g) / weight, 3),
                     "units": len(units), "yes": sum(units.values()), "no": len(units) - sum(units.values())})
    return {"shown": True, "rows": rows}


def _month_start(day: str) -> str:
    return day[:8] + "01"


def origins_for(units: list[Unit], as_of: str) -> list[str]:
    """Month starts from the first with 20 decided units before it to the last on or before as_of; the latest 24."""
    decided = sorted(u.decided_at for u in units if u.outcome is not None and u.decided_at)
    if len(decided) < MIN_DECIDED:
        return []
    month, last, out = _month_after(decided[MIN_DECIDED - 1]), _month_start(as_of), []
    while month <= last:
        out.append(month)
        month = _month_after(month)
    return out[-MAX_ORIGINS:]


def backtest_units(units: list[Unit], kind: str, as_of: str, excluded: frozenset[str] | set[str] = frozenset()) -> dict:
    """Replay the history month by month: train on what was decided before each origin, estimate what
    was live that month, and score every tier against what happened."""
    yes_word, no_word = WORDS[kind]
    undated = {u.id for u in units if not u.start or (u.outcome is not None and not u.decided_at)
               or (u.decided_at and u.decided_at < u.start)}  # a close date before the create date cannot be placed
    result: dict = {"kind": kind, "as_of": as_of, "origins": [], "tiers": {}, "scored_units": 0, "resolved": 0,
                    "unresolved": 0, "undated": len(undated), "notes": []}
    if kind == "deal" and units and not any(u.start for u in units):
        result["notes"].append("No deal has a create date, so the history cannot be replayed.")
        return result
    origins = origins_for(units, as_of)
    if not origins:
        result["notes"].append(f"Fewer than {MIN_DECIDED} {kind}s have a decided date before {as_of}, so there is "
                               "no month to replay yet.")
        return result
    end_of = dict(zip(origins, origins[1:] + [next_day(as_of)]))
    scored: dict[str, list[tuple[int, dict]]] = {}
    still_open: set[str] = set()
    outcome = {u.id: u.outcome for u in units}
    for i, t in enumerate(origins):
        end = end_of[t]
        train = [u for u in units if u.outcome is not None and u.decided_at and u.decided_at < t]
        fitted = fit_tiers(train, t, kind, excluded)
        live = 0
        for u in units:
            if u.id in undated:
                continue
            if kind == "prospect":
                if not (t <= u.start < end):
                    continue
                when = u.start
            else:
                if not (u.start < end and (u.decided_at is None or u.decided_at > t)):
                    continue
                when = max(u.start, t)
            if u.outcome is None:
                still_open.add(u.id)
                continue
            if fitted.allowed == "none":
                continue
            live += 1
            scored.setdefault(u.id, []).append((i, predict_unit(fitted, u, when)))
        result["origins"].append({"origin": t, "decided": fitted.decided, "yes": fitted.yes, "tier_allowed": fitted.allowed,
                                  "scored": live})
    result.update(scored_units=len(scored) + len(still_open), resolved=len(scored), unresolved=len(still_open))
    for tier in ("T0", "T1", "T2"):
        groups, flat = [], []
        for unit_id, preds in scored.items():
            ran = [p for _, p in preds if tier in p]
            if not ran:
                continue
            y = outcome[unit_id]
            groups.append([(p[tier][0], p["T0"][0], y, 1.0 / len(ran)) for p in ran])
            flat += [(p[tier][0], y, 1.0 / len(ran), unit_id) for p in ran]
        if not groups:
            continue
        entry: dict = {"resolved": len(groups)}
        if len(groups) < MIN_RESOLVED:
            entry["verdict"] = "too few resolved predictions to check"
        else:
            entry.update(scores(groups))
            if tier == "T0":
                entry["skill"] = entry["skill_interval"] = None
                entry["verdict"] = "the overall rate, which the other tiers are compared with"
            else:
                entry["verdict"] = verdict(entry["skill_interval"])
            entry["calibration"] = calibration(flat, kind)
        result["tiers"][tier] = entry
    return result


def tier_and_label(fitted: Fitted, bt: dict) -> tuple[str, str, list[str]]:
    """Counts choose the tier; the backtest chooses its label. A tier that did clearly worse drops to the one below."""
    tier, notes = fitted.allowed, []
    while tier in ("T2", "T1"):
        entry = bt["tiers"].get(tier, {})
        interval = entry.get("skill_interval")
        if interval and interval[1] < 0:
            lower = "T1" if tier == "T2" and fitted.segments else "T0"
            notes.append(f"When the history was replayed, {TIER_NAMES[tier]}s did worse than your overall rate (Brier skill "
                         f"{entry['skill']}, 90% interval {interval[0]} to {interval[1]}), so Hunter uses {lower}.")
            tier = lower
            continue
        if not interval:
            notes.append(f"{tier}: too few resolved predictions to check.")
        return tier, "backtested" if interval and interval[0] > 0 else "estimate", notes
    return (tier, "base rate", notes) if tier == "T0" else ("none", "insufficient data", notes)
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `55 passed`, in under about 10 seconds (the planted-signal and no-signal tests replay 600 decided deals eleven times).

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Replay the history month by month and score every tier" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: The two tool functions

**Files:**
- Modify: `src/hunter/predict.py` (append)
- Test: `tests/test_predict.py` (append)

**Interfaces:**
- Consumes: every earlier section; `store.log(con, type_, actor, **payload)`; `query.status(con)["next"]`.
- Produces: `QUESTION`, `ESTIMATE_WORDS`, `SNAPSHOT_NOTE`; `_check(kind, as_of) -> str` (raises `ValueError("kind must be deal or prospect.")` or `ValueError("as_of must be a past date written YYYY-MM-DD.")`); `fingerprint(units, kind, as_of, origins, excluded) -> str`; `stored_backtest(con, units, kind, as_of, excluded) -> tuple[dict, int]` (the result and its `backtest` event id); `predict(con, kind="deal", ids=None, as_of="", limit=50, offset=0) -> dict`; `backtest(con, kind="deal", as_of="") -> dict`. Result keys as in the spec §9, plus `tier_used`, `label`, `total`, `already_decided`, `notes`, `left_out`, `skipped` and, when there is nothing to estimate, `said`. Test helpers: `AS_OF = "2026-01-01"`, `WILL`, `crm(con, decided=60, open_=6, seed=1, extra=None)`, `strings(value)`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_predict.py`:

```python
# --- the two tools -------------------------------------------------------------------------------

AS_OF = "2026-01-01"
WILL = re.compile(r"\bwill\b|going to close|going to reply", re.I)


def crm(con, decided=60, open_=6, seed=1, extra=None):
    """A company's deals over 20 months: logistics wins more. extra(i, won) adds fields to decided deal i."""
    rng = random.Random(seed)
    rows = []
    for i in range(decided + open_):
        industry = rng.choice(INDUSTRIES)
        created = date(2024, 1, 1) + timedelta(days=rng.randrange(600))
        row = deal(i, "Proposal", created.isoformat(), industry=industry)
        if i < decided:
            won = rng.random() < (0.6 if industry == "logistics" else 0.2)
            row.update(stage="Closed Won" if won else "Closed Lost",
                       close_date=(created + timedelta(days=rng.randrange(10, 60))).isoformat(), **(extra(i, won) if extra else {}))
        rows.append(row)
    add_deals(con, rows)
    return con


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def test_every_open_deal_gets_an_estimate_with_its_counts(con):
    result = predict.predict(crm(con), "deal", as_of=AS_OF)
    assert result["open"] == 6 and result["total"] == 6 and len(result["estimates"]) == 6
    assert result["decided"]["total"] == 60 and result["tier_allowed"] in ("T0", "T1")
    for e in result["estimates"]:
        assert e["shown"].startswith("estimated chance") and e["label"] in ("estimate", "backtested", "base rate")
        assert e["tier"] in ("T0", "T1") and len(e["interval"]) == 2
    assert [e["estimate"] for e in result["estimates"]] == sorted((e["estimate"] for e in result["estimates"]), reverse=True)
    assert result["base_rate"]["of"] == 60 and result["backtest"]["stored_as_event"]


def test_the_demo_company_gets_estimates_and_its_lost_reason_is_excluded(con, tmp_path):
    from hunter import sample

    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    result = predict.predict(con, "deal", as_of="2026-12-15", limit=500)
    assert len(result["estimates"]) == result["open"] > 0
    assert "lost_reason" in {e["dimension"] for e in result["excluded"]}
    assert all(e["tier"] and e["label"] and e["interval"] for e in result["estimates"])


def test_a_second_call_reuses_the_stored_backtest_until_the_data_changes(con):
    crm(con)
    first = predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"]
    assert predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"] == first
    assert predict.backtest(con, "deal", as_of=AS_OF)["stored_as_event"] == first
    add_deals(con, [deal(500, "Closed Won", "2025-03-01", "2025-04-01", industry="retail")])
    assert predict.predict(con, "deal", as_of=AS_OF)["backtest"]["stored_as_event"] > first


def test_a_backtest_event_holds_counts_and_no_names_or_quotes(con, tmp_path):
    crm(con)
    add_call(con, tmp_path, "Deal 1", "2025-01-15", OBJECTION)
    predict.backtest(con, "deal", as_of=AS_OF)
    payload = con.execute("SELECT payload FROM event WHERE type='backtest'").fetchone()["payload"]
    assert "Deal " not in payload and "@" not in payload and "complex" not in payload and "logistics" not in payload


def test_a_planted_leak_changes_no_estimate():
    plain, leaky = store.connect("plain"), store.connect("leaky")
    crm(plain)
    crm(leaky, extra=lambda i, won: {"final_value": "1" if won else "0"})  # equal to the outcome, filled in only at close
    a, b = predict.predict(plain, "deal", as_of=AS_OF), predict.predict(leaky, "deal", as_of=AS_OF)
    assert "final_value" in {e["dimension"] for e in b["excluded"]}
    assert [(e["id"], e["estimate"]) for e in a["estimates"]] == [(e["id"], e["estimate"]) for e in b["estimates"]]
    assert a["backtest"]["tiers"] == b["backtest"]["tiers"]
    plain.close(), leaky.close()


def test_a_conversation_after_the_as_of_day_changes_no_estimate(con, tmp_path):
    crm(con)
    before = predict.predict(con, "deal", as_of=AS_OF)
    open_deal = before["estimates"][0]["name"]
    add_call(con, tmp_path, open_deal, "2026-01-05", OBJECTION)
    after = predict.predict(con, "deal", as_of=AS_OF)
    assert [(e["id"], e["estimate"]) for e in before["estimates"]] == [(e["id"], e["estimate"]) for e in after["estimates"]]


def test_a_deal_with_no_value_in_the_segment_field_gets_the_base_rate(con):
    crm(con)
    add_deals(con, [deal(900, "Proposal", "2025-10-01")])  # no industry
    result = predict.predict(con, "deal", as_of=AS_OF, limit=100)
    lone = next(e for e in result["estimates"] if e["name"] == "Deal 900")
    assert result["tier_used"] == "T1" and result["segment_field"]["dimension"] == "industry"
    assert lone["tier"] == "T0" and lone["label"] == "base rate" and "no industry is recorded" in lone["why_this_tier"]
    assert lone["estimate"] == result["base_rate"]["estimate"]


def test_errors_are_one_plain_sentence(con):
    with pytest.raises(ValueError, match="kind must be deal or prospect."):
        predict.predict(con, "lead")
    with pytest.raises(ValueError, match="as_of must be a past date written YYYY-MM-DD."):
        predict.predict(con, "deal", as_of="yesterday")
    with pytest.raises(ValueError, match="as_of must be a past date written YYYY-MM-DD."):
        predict.predict(con, "deal", as_of="2999-01-01")
    empty = predict.predict(con, "deal")
    assert empty["label"] == "insufficient data" and empty["said"] == "No deals are loaded." and "hunter_import" in empty["next"]
    assert predict.predict(con, "prospect")["said"].startswith("No outreach has been sent from Hunter yet")
    crm(con)
    with pytest.raises(ValueError, match="No deal has id 999999."):
        predict.predict(con, "deal", ids=["999999"], as_of=AS_OF)


def test_an_id_already_decided_comes_back_with_its_outcome(con):
    crm(con)
    decided = next(u for u in predict.deal_units(con, AS_OF)[0] if u.outcome is not None)
    result = predict.predict(con, "deal", ids=[decided.id], as_of=AS_OF)
    word = "won" if decided.outcome else "lost"
    assert result["already_decided"] == [{"id": decided.id, "name": decided.name, "outcome": word,
                                          "said": f"Already decided: {word} on {decided.decided_at}."}]
    assert result["estimates"] == []


def test_no_open_deals_still_gives_the_counts_and_the_backtest(con):
    crm(con, open_=0)
    result = predict.predict(con, "deal", as_of=AS_OF)
    assert result["said"] == "No open deals to estimate." and result["decided"]["total"] == 60 and "backtest" in result


def test_too_few_decided_prospects_is_not_enough_data(outreach):
    result = predict.predict(outreach, "prospect", as_of="2026-03-31")
    assert result["label"] == "insufficient data" and result["said"].startswith("Not enough data yet. 4 prospects")
    assert "1 more were emailed too recently" in result["said"]


def test_no_tool_result_says_will(con, tmp_path, outreach):
    from hunter import sample

    results = [predict.predict(outreach, "prospect", as_of="2026-03-31"), predict.backtest(outreach, "prospect", as_of="2026-03-31")]
    results.append(predict.predict(con, "deal"))
    crm(con)
    add_deals(con, [deal(900, "Proposal", "2025-10-01")])
    decided = next(u.id for u in predict.deal_units(con, AS_OF)[0] if u.outcome is not None)
    results += [predict.predict(con, "deal", as_of=AS_OF, limit=100), predict.backtest(con, "deal", as_of=AS_OF),
                predict.predict(con, "deal", ids=[decided], as_of=AS_OF)]
    sample.generate(tmp_path / "s")
    demo = store.connect("demo-words")
    sample.load(demo, tmp_path / "s")
    results += [predict.predict(demo, "deal", as_of="2026-12-15", limit=500), predict.backtest(demo, "deal", as_of="2026-12-15")]
    for kind, as_of in (("lead", ""), ("deal", "2999-01-01"), ("deal", "soon")):
        with pytest.raises(ValueError) as error:
            predict.predict(con, kind, as_of=as_of)
        results.append({"error": str(error.value)})
    demo.close()
    for result in results:
        for text in strings(result):
            assert not WILL.search(text), text
    for result in results:
        for e in result.get("estimates", []):
            assert e["label"] and e["shown"].startswith("estimated chance")
        if not result.get("estimates") and "error" not in result and "origins" not in result:
            assert result["label"] in ("insufficient data", "base rate", "estimate", "backtested")


def test_ids_may_carry_spaces(con):
    crm(con)
    open_id = next(u.id for u in predict.deal_units(con, AS_OF)[0] if u.outcome is None)
    result = predict.predict(con, "deal", ids=[f" {open_id} "], as_of=AS_OF)
    assert [e["id"] for e in result["estimates"]] == [open_id]
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_predict.py`
Expected: the new tests FAIL with `AttributeError: module 'hunter.predict' has no attribute 'predict'` (and `'backtest'`); the 55 earlier tests pass.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/predict.py`, after two blank lines:

```python
# --- the two tools -------------------------------------------------------------------------------

QUESTION = {"deal": "estimated chance of being won", "prospect": "estimated chance of replying interested"}
ESTIMATE_WORDS = "An estimated chance from this company's own history. It is not a forecast."
SNAPSHOT_NOTE = "Fields marked record_snapshot have no date. Hunter treats them as known when the {kind} opened."


def _check(kind: str, as_of: str) -> str:
    if kind not in KINDS:
        raise ValueError("kind must be deal or prospect.")
    if not str(as_of or "").strip():
        return today()
    try:
        day = date.fromisoformat(str(as_of).strip()).isoformat()
    except ValueError:
        raise ValueError("as_of must be a past date written YYYY-MM-DD.") from None
    if day > today():
        raise ValueError("as_of must be a past date written YYYY-MM-DD.")
    return day


def fingerprint(units: list[Unit], kind: str, as_of: str, origins: list[str], excluded: set[str]) -> str:
    """SHA-256 of the method, the origins and every unit's dated data: the same data gives the same fingerprint."""
    body = [METHOD, kind, as_of, origins, sorted(excluded), [
        [u.id, u.outcome, u.start, u.decided_at, sorted(json.dumps([f.name, f.value, f.known_at, f.kind]) for f in u.features)]
        for u in sorted(units, key=lambda u: u.id)]]
    return hashlib.sha256(json.dumps(body, default=str).encode()).hexdigest()


def stored_backtest(con, units: list[Unit], kind: str, as_of: str, excluded: set[str]) -> tuple[dict, int]:
    """The latest stored backtest for exactly this data, or a new one, run and stored as a backtest event."""
    fp = fingerprint(units, kind, as_of, origins_for(units, as_of), excluded)
    row = con.execute("SELECT id, payload FROM event WHERE type='backtest' AND json_extract(payload, '$.fingerprint')=?"
                      " ORDER BY id DESC LIMIT 1", (fp,)).fetchone()
    if row:
        return json.loads(row["payload"]), row["id"]
    result = {**backtest_units(units, kind, as_of, excluded), "fingerprint": fp}
    log(con, "backtest", "hunter", **result)
    con.commit()
    return result, con.execute("SELECT MAX(id) FROM event WHERE type='backtest'").fetchone()[0]


def _features_used(fitted: Fitted, row: dict, names: list[str]) -> list[dict]:
    return [{"name": n, "value": row.get(n, UNKNOWN), "known_from": fitted.known_from.get(n, "record_snapshot")} for n in names]


def _one(fitted: Fitted, unit: Unit, preds: dict, tier: str, label: str, kind: str) -> dict:
    """One open unit's estimate, in numbers and in words, with the counts behind it."""
    segment = preds.get("segment")
    why = {"T0": "T0: " + (fitted.notes[-1] if fitted.notes else "the overall rate.")}
    used = tier
    if tier == "T1" and segment and segment["of"] is None:
        used, label = "T0", "base rate"
        why["T0"] = (f"T0: no {segment['dimension']} is recorded for this {kind}, so Hunter gives your overall rate."
                     if segment["value"] == UNKNOWN else
                     f"T0: its {segment['dimension']} group has fewer than {MIN_SEGMENT} decided {kind}s, so Hunter "
                     "gives your overall rate.")
    why["T1"] = f"T1: {segment['dimension'] if segment else ''} predicted past {kind}s better than the overall rate."
    if fitted.model:
        why["T2"] = (f"T2: ridge logistic regression on {len(fitted.model.fields)} fields "
                     f"({', '.join(fitted.model.fields)}), fitted on {fitted.model.decided} decided {kind}s.")
    p, lo, hi = preds[used]
    names = fitted.model.fields if used == "T2" else [segment["dimension"]] if used == "T1" else []
    return {"id": unit.id, "name": unit.name, "estimate": round(p, 3), "interval": [round(lo, 3), round(hi, 3)],
            "shown": shown(p, lo, hi, approximate=used == "T2"), "tier": used, "tier_name": TIER_NAMES[used],
            "label": label if used != "T0" else "base rate",
            "segment": segment if segment and segment["of"] is not None else None, "why_this_tier": why[used],
            "features": _features_used(fitted, preds.get("row", {}), names)}


def _summary(bt: dict, event_id: int, tier: str) -> dict:
    keep = ("brier", "brier_interval", "log_loss", "log_loss_interval", "skill", "skill_interval", "verdict", "resolved")
    return {"origins": len(bt["origins"]), "scored_units": bt["scored_units"], "resolved": bt["resolved"],
            "unresolved": bt["unresolved"], "undated": bt["undated"],
            "tiers": {t: {k: v for k, v in e.items() if k in keep} for t, e in bt["tiers"].items()},
            "calibration": bt["tiers"].get(tier, {}).get("calibration"), "notes": bt["notes"], "stored_as_event": event_id}


def _start(con, kind: str, as_of: str) -> tuple[list[Unit], dict, dict | None]:
    """Units as of a day, and a finished result when there is nothing to estimate from."""
    found, info = units(con, kind, as_of)
    empty = None
    if kind == "deal" and not con.execute("SELECT 1 FROM object WHERE type='deal' AND COALESCE(json_extract(props,"
                                          " '$.outcome'), 'open') != 'none' LIMIT 1").fetchone():
        empty = {"said": "No deals are loaded.", "next": query.status(con)["next"]}
    if kind == "prospect" and not con.execute("SELECT 1 FROM event WHERE type='outreach_sent' LIMIT 1").fetchone():
        empty = {"said": "No outreach has been sent from Hunter yet, so there is nothing to estimate from."}
    if empty:
        empty = {"kind": kind, "as_of": as_of, "question": QUESTION[kind], "label": "insufficient data", **empty,
                 "words": ESTIMATE_WORDS}
    return found, info, empty


def _decided(found: list[Unit], kind: str) -> dict:
    yes_word, no_word = WORDS[kind]
    decided = [u for u in found if u.outcome is not None]
    k = sum(u.outcome for u in decided)
    return {"yes": k, "no": len(decided) - k, "total": len(decided), "yes_word": yes_word, "no_word": no_word}


def predict(con, kind: str = "deal", ids: list[str] | None = None, as_of: str = "", limit: int = 50, offset: int = 0) -> dict:
    """The estimated chance for each open deal or prospect, with its interval, tier, label and counts."""
    as_of = _check(kind, as_of)
    found, info, empty = _start(con, kind, as_of)
    if empty:
        return empty
    yes_word, no_word = WORDS[kind]
    excluded, guard_notes = guard(found, kind)
    names = {e["dimension"] for e in excluded}
    bt, event_id = stored_backtest(con, found, kind, as_of, names)
    by_id = {u.id: u for u in found}
    wanted = [str(i).strip() for i in ids or [] if str(i).strip()]
    for i in wanted:
        if i not in by_id:
            raise ValueError(f"No {kind} has id {i}.")
    already = [{"id": u.id, "name": u.name, "outcome": yes_word if u.outcome else no_word,
                "said": f"Already decided: {yes_word if u.outcome else no_word}"
                        + (f" on {u.decided_at}." if u.decided_at else ".")}
               for u in (by_id[i] for i in wanted) if u.outcome is not None]
    targets = [by_id[i] for i in wanted if by_id[i].outcome is None] if wanted else [u for u in found if u.outcome is None]
    train = [u for u in found if u.outcome is not None]
    fitted, preds = estimate(train, targets, next_day(as_of), kind, names)
    tier, label, tier_notes = tier_and_label(fitted, bt)
    decided = _decided(found, kind)
    result: dict = {
        "kind": kind, "as_of": as_of, "question": QUESTION[kind], "decided": decided,
        "open": sum(u.outcome is None for u in found), "tier_allowed": fitted.allowed, "tier_used": tier, "label": label,
        "excluded": excluded, "skipped": fitted.skipped, "notes": guard_notes + fitted.notes + tier_notes,
        "left_out": info, "already_decided": already, "words": ESTIMATE_WORDS,
    }
    if tier == "none":
        result["said"] = (f"Not enough data yet. {decided['total']} {kind}s have a decided answer: {decided['yes']} "
                          f"{yes_word} and {decided['no']} {no_word}. Hunter needs {MIN_DECIDED} decided before it gives "
                          "an estimated chance.")
        if info.get("waiting"):
            result["said"] += (f" {info['waiting']} more were emailed too recently to count as no reply, so their answer "
                               "is still open.")
        result["estimates"] = []
        result["backtest"] = _summary(bt, event_id, tier)
        return result
    p, lo, hi = fitted.base
    result["base_rate"] = {"estimate": round(p, 3), "interval": [round(lo, 3), round(hi, 3)], "yes": fitted.yes,
                           "of": fitted.decided, "shown": shown(p, lo, hi)}
    if fitted.segments:
        seg = fitted.segments
        result["segment_field"] = {"dimension": seg.dimension, "alpha": round(seg.alpha, 3), "beta": round(seg.beta, 3),
                                   "segments": len(seg.counts), "decided": sum(n for _, n in seg.counts.values()),
                                   "yes": sum(k for k, _ in seg.counts.values())}
    if fitted.model:
        result["model"] = {"fields": fitted.model.fields, "columns": len(fitted.model.columns),
                           "penalty": fitted.model.lam, "decided": fitted.model.decided}
    rows = sorted((_one(fitted, u, pr, tier, label, kind) for u, pr in preds), key=lambda e: (-e["estimate"], e["id"]))
    result["total"] = len(rows)
    result["estimates"] = rows[max(offset, 0):max(offset, 0) + max(limit, 1)]
    if not targets and not wanted:
        result["said"] = f"No open {kind}s to estimate."
    if any(f["known_from"] == "record_snapshot" for e in result["estimates"] for f in e["features"]):
        result["snapshot_note"] = SNAPSHOT_NOTE.format(kind=kind)
    result["backtest"] = _summary(bt, event_id, tier)
    return result


def backtest(con, kind: str = "deal", as_of: str = "") -> dict:
    """The full replay of the history: every tier's scores with intervals, per origin, and the calibration table."""
    as_of = _check(kind, as_of)
    found, info, empty = _start(con, kind, as_of)
    if empty:
        return empty
    excluded, guard_notes = guard(found, kind)
    bt, event_id = stored_backtest(con, found, kind, as_of, {e["dimension"] for e in excluded})
    return {**{k: v for k, v in bt.items() if k != "fingerprint"}, "question": QUESTION[kind],
            "decided": _decided(found, kind), "excluded": excluded, "notes": guard_notes + bt["notes"], "left_out": info,
            "stored_as_event": event_id, "words": ESTIMATE_WORDS}
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_predict.py`
Expected: `68 passed`.

Then run the whole suite on both Pythons CI uses:

Run: `uv run pytest -q && uv run --python 3.11 --isolated --with pytest pytest -q tests/test_predict.py`
Expected: everything passes on both.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/predict.py tests/test_predict.py
git commit -s -m "feat: Estimated chances with their counts, labels and a stored backtest" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: The MCP tools `hunter_predict` and `hunter_backtest`

**Files:**
- Modify: `src/hunter/mcp_server.py` (the import line, the `instructions`, two tools before `hunter_next_conversation`)
- Modify: `tests/test_mcp.py` (`TOOLS`, the scenario, the assertions)
- Modify: `AGENTS.md` (the tool count only)

**Interfaces:**
- Consumes: `predict.predict(con, kind, ids, as_of, limit, offset)` and `predict.backtest(con, kind, as_of)` from Task 7; `tool` and `plain_errors` in `mcp_server.py` (a `ValueError` becomes a `ToolError` with its sentence).
- Produces: MCP tools `hunter_predict(kind: str = "deal", ids: list[str] | None = None, as_of: str = "", limit: int = 50, offset: int = 0) -> dict` and `hunter_backtest(kind: str = "deal", as_of: str = "") -> dict`. The brain's tool list holds twenty-three names.

- [ ] **Step 1: Write the failing test**

In `tests/test_mcp.py`, add the two names to `TOOLS`:

```python
    "hunter_leads", "hunter_lead", "hunter_record_checks", "hunter_preview_action", "hunter_run_action",
    "hunter_predict", "hunter_backtest",
}
```

In `scenario()`, after the line `out["review"] = await call("hunter_review_fact", {"fact_id": 999999, "verdict": "rejected"})`, add:

```python
                out["predict"] = await call("hunter_predict", {"kind": "deal", "as_of": "2026-12-15"})
                out["backtest"] = await call("hunter_backtest", {"kind": "deal", "as_of": "2026-12-15"})
                out["bad_kind"] = await call("hunter_predict", {"kind": "lead"})
```

After the assertion `assert out["review"].is_error and "No fact has id 999999" in out["review"].content[0].text`, add:

```python
    assert body(out["predict"])["question"] == "estimated chance of being won" and body(out["predict"])["decided"]["total"] > 0
    assert "origins" in body(out["backtest"]) and body(out["backtest"])["stored_as_event"]
    assert out["bad_kind"].is_error and "kind must be deal or prospect." in out["bad_kind"].content[0].text
```

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest -q tests/test_mcp.py`
Expected: FAIL on `assert out["names"] == TOOLS` (the two names are missing).

- [ ] **Step 3: Add the tools**

In `src/hunter/mcp_server.py`, add `predict` to the import:

```python
from . import __version__, actions, analyze, checks, ingest, predict, query, report, sample, sellbird, store
```

At the end of the `instructions` string, after `"until every company is checked again; say so before saving."`, add:

```python
        " Give an estimated chance with its interval, tier and label in the same sentence; never say a deal will close "
        "or a person will reply."
```

Directly before `@tool\ndef hunter_next_conversation() -> dict:`, add:

```python
@tool
def hunter_predict(kind: str = "deal", ids: list[str] | None = None, as_of: str = "", limit: int = 50, offset: int = 0) -> dict:
    """The estimated chance for each open deal (of being won) or outreach prospect (of replying interested).

    kind is deal or prospect. ids are deal ids as hunter_get shows them, or prospect ids; empty means every
    open one. as_of is a past date, YYYY-MM-DD, to see what Hunter would have estimated then; empty means
    today. Each estimate carries its interval, tier (T0 base rate, T1 segment rate, T2 model), label and the
    counts behind it, highest first. An estimate is not a forecast, and a field is not a cause.
    """
    with closing(store.connect()) as con:
        return predict.predict(con, kind, ids, as_of, limit, offset)


@tool
def hunter_backtest(kind: str = "deal", as_of: str = "") -> dict:
    """How good the estimates have been: the history replayed month by month, scored against what happened.

    Returns each tier's Brier score, log loss and Brier skill against the overall rate, each with a 90%
    interval and a verdict, the per-month counts, and the calibration table or why it is absent.
    """
    with closing(store.connect()) as con:
        return predict.backtest(con, kind, as_of)
```

- [ ] **Step 4: Run it to see it pass**

Run: `uv run pytest -q tests/test_mcp.py && uv run pytest -q`
Expected: `2 passed`, then the whole suite passes.

- [ ] **Step 5: Update the tool count in AGENTS.md**

In `AGENTS.md`, in the bullet **The tool list is a contract.**, change `holds the twenty-one tool names` to `holds the twenty-three tool names`. Change nothing else in AGENTS.md here; the outreach build edits the same file.

- [ ] **Step 6: Commit**

```bash
git add src/hunter/mcp_server.py tests/test_mcp.py AGENTS.md
git commit -s -m "feat: Add the hunter_predict and hunter_backtest tools" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: The synthetic benchmark, run offline

**Files:**
- Create: `bench/predict/synthetic.py`, `bench/predict/run.py`, `bench/predict/README.md`
- Create: `tests/test_bench_predict.py`
- Modify: `AGENTS.md` (the layout line, the build-and-checks block, "Before you finish a change")

**Interfaces:**
- Consumes: `predict.Unit`, `Feature`, `DAYS_OPEN`, `guard`, `backtest_units`, `fit_tiers`, `tier_and_label`, `predict_unit`, `next_day`, `Fitted`, `backtest` (Tasks 3 to 7); `store.connect`, `ingest.import_rows`, `ingest.import_conversations`, `facts.record`.
- Produces (`bench/predict/synthetic.py`): `INDUSTRIES`, `chance_at_creation(industry, competitor, signal) -> float`, `true_chance(p, days_open, signal) -> float`, `deals(seed, decided, signal=True) -> tuple[list[dict], str]` (each deal dict has `id`, `name`, `industry`, `competitor`, `chance`, `created`, `called`, `closed`, `won`; the str is the last day), `units(rows, leak=False) -> list[predict.Unit]`, `fresh(seed, n, signal, after, age=30) -> list[tuple[Unit, str, float]]`, `load(con, rows, folder)`.
- Produces (`bench/predict/run.py`): `SIZES`, `TIMED`, `judged(found, kind, as_of, excluded) -> tuple[dict, Fitted, str, str]`, `one_run(seed, size, signal)`, `summarise(runs)`, `timed_run()`, `leak_run()`, `part_one(seeds, sizes=SIZES, timed=True) -> dict`; `--quick` and `--seeds` flags. Test fixture `bench` in `tests/test_bench_predict.py` (Task 11 adds `data` to it).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_bench_predict.py`:

```python
import importlib
from pathlib import Path

import pytest

from hunter import predict, store

BENCH = Path(__file__).resolve().parents[1] / "bench" / "predict"


@pytest.fixture
def bench(monkeypatch, tmp_path):
    """bench/predict's modules, with downloads made impossible and the cache in a temporary folder."""
    monkeypatch.syspath_prepend(str(BENCH))
    monkeypatch.setenv("HUNTER_BENCH_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))

    def no_network(*args, **kwargs):
        raise AssertionError("a test tried to download")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    return {name: importlib.import_module(name) for name in ("synthetic", "run")}


def test_the_synthetic_part_runs_offline(bench):
    out = bench["run"].part_one(seeds=1, sizes=(30, 120), timed=False)
    assert set(out["worlds"]) == {"planted_signal", "no_signal"}
    assert out["worlds"]["planted_signal"]["30"]["runs"] == 1 and set(out["false_alarms"]) == {"30", "120"}
    assert out["leak"]["guard_excluded_final_value"] is True


def test_the_true_chance_accounts_for_days_open(bench):
    synthetic = bench["synthetic"]
    assert synthetic.true_chance(0.4, 0, True) == pytest.approx(0.4)
    assert synthetic.true_chance(0.4, 45, True) < 0.4  # won deals close sooner, so a deal still open is less likely won
    assert synthetic.true_chance(0.4, 70, True) == 0.0
    assert synthetic.true_chance(0.27, 50, False) == pytest.approx(0.27)


def test_synthetic_deals_load_into_a_store_as_the_same_units(bench, tmp_path):
    synthetic = bench["synthetic"]
    rows, end = synthetic.deals(0, 40)
    con = store.connect("bench-test")
    synthetic.load(con, rows, tmp_path / "data")
    stored = {u.name: u for u in predict.deal_units(con, end)[0]}
    for unit in synthetic.units(rows):
        twin = stored[unit.name]
        assert (twin.outcome, twin.start, twin.decided_at) == (unit.outcome, unit.start, unit.decided_at)
        assert predict.row_at(twin, end).get("competitor") == predict.row_at(unit, end).get("competitor")
    con.close()
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_bench_predict.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'synthetic'`.

- [ ] **Step 3: Write the generator**

Create `bench/predict/synthetic.py`:

```python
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
```

- [ ] **Step 4: Write the runner**

Create `bench/predict/run.py`:

```python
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

import synthetic  # noqa: E402

from hunter import predict, store  # noqa: E402

SIZES = (15, 30, 60, 120, 300, 600)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="part 1 only, with no download")
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    result = {"part_one_synthetic": part_one(args.seeds)}
    print(json.dumps(result, indent=2))
```

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_bench_predict.py`
Expected: `3 passed`.

Run: `uv run python bench/predict/run.py --quick --seeds 2`
Expected: JSON with `part_one_synthetic.worlds`, `false_alarms`, `leak` and `timed`, and `"under_60_seconds": true`. These two-seed numbers are a smoke check, not results: do not record them.

- [ ] **Step 6: Write the README**

Create `bench/predict/README.md`:

````markdown
# Prediction benchmark

Grades Hunter's estimated chances (`src/hunter/predict.py`, described in `docs/prediction.md`). It is
run by hand, not in CI.

```bash
uv run python bench/predict/run.py --quick    # part 1 only: invented deals, no download
uv run python bench/predict/run.py            # also part 2: a public dataset, downloaded once
```

It prints JSON: counts, scores and timings only, never a row, a name or a value from any dataset.

## Part 1: invented deals with known chances

`synthetic.py` invents deals over 24 months. In the world with a signal, a deal's chance when it
opens is σ(−1 + 1.2·[industry is logistics] + 0.8·[a competitor was named]), and won deals close
in 10 to 60 days against 20 to 120 for lost ones, so days open carries a signal too. In the world
with none, every chance is σ(−1) and every deal closes in 10 to 120 days. Because the truth is
known, the gap between Hunter's estimate and the true chance can be measured: on 200 new deals,
each estimated 30 days after it opened.

For 15, 30, 60, 120, 300 and 600 decided deals, 20 seeds each, it reports per world and size:

| Field | Meaning |
|---|---|
| `tier_used` | How often each tier was used after the backtest: `none` (insufficient data), T0, T1, T2 |
| `labelled_backtested` | How often the label was `backtested`. In the world with no signal, each one is a false alarm |
| `mean_gap_to_true_chance` | The mean absolute gap between the estimate and the true chance |
| `brier_skill_of_tier_used` | The Brier skill of the tier used, against the overall rate: median, lowest and highest |

`false_alarms` repeats the no-signal world's `labelled_backtested` for each size. `leak` plants
`final_value`, equal to the outcome and filled in only at close, and reports each tier's Brier
skill with the guard on and with the leak let through. `timed` runs 2,000 decided deals through a
Hunter store and the function behind `hunter_backtest`, then calls it again to check that the
stored result is reused.
````

- [ ] **Step 7: Name the benchmark in AGENTS.md**

In `AGENTS.md`:
- In **Layout**, after the bullet `` - `bench/run.py` measures the pattern finder against planted patterns. ``, add:
  `` - `bench/predict/` measures estimated chances on invented deals with known chances and, by hand, on one public dataset. ``
- In **Before you finish a change**, after the sentence ending "and report the numbers as printed.", add the sentence: If you touched `predict`, run `uv run python bench/predict/run.py --quick` and report the numbers as printed.
- In the **Build and checks** block, after the line `uv run python bench/run.py --seeds 20    # only after touching analyze or sample`, add:
  `uv run python bench/predict/run.py --quick   # only after touching predict; no download`

- [ ] **Step 8: Commit**

```bash
git add bench/predict/synthetic.py bench/predict/run.py bench/predict/README.md tests/test_bench_predict.py AGENTS.md
git commit -s -m "feat: Benchmark estimated chances on invented deals with known chances" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: AGENTS.md rule 1 gains its one exception

**Files:**
- Create: `tests/test_no_network.py`
- Modify: `AGENTS.md` (rule 1 only)

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces: `tests/test_no_network.py` with `NETWORK` (a pattern for imports of `urllib.request`, `urllib3`, `http.client`, `http.server`, `socket`, `ssl`, `httpx`, `requests`, `aiohttp`, `ftplib`, `smtplib`; `urllib.parse` is not network) and `importers(folder) -> set[str]`. Task 11 tightens the bench assertion from `<=` to `==`.

- [ ] **Step 1: Write the test that pins the rule**

Create `tests/test_no_network.py`:

```python
"""AGENTS.md rule 1: no network in src/hunter. The one exception is bench/predict/data.py, run by a developer by hand."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NETWORK = re.compile(
    r"^\s*(?:import|from)\s+(?:urllib\.request|urllib3|http\.client|http\.server|socket|ssl|httpx|requests|aiohttp|"
    r"ftplib|smtplib)\b", re.M)


def importers(folder: str) -> set[str]:
    return {str(p.relative_to(ROOT)) for p in (ROOT / folder).rglob("*.py") if NETWORK.search(p.read_text())}


def test_the_brain_imports_no_network_module():
    assert importers("src/hunter") == set()


def test_only_the_prediction_bench_s_data_file_downloads():
    assert importers("bench") <= {"bench/predict/data.py"}
    assert importers("scripts") == set()
```

- [ ] **Step 2: Run it**

Run: `uv run pytest -q tests/test_no_network.py`
Expected: `2 passed`. The test pins a rule the code already keeps, so it passes now; it fails the day a network import lands in `src/hunter`, or anywhere in `bench/` other than `bench/predict/data.py`. Check that it can fail: add the line `import socket` at the top of `src/hunter/predict.py`, run it again (Expected: FAIL in `test_the_brain_imports_no_network_module`), then remove the line.

- [ ] **Step 3: Write the exception into rule 1**

In `AGENTS.md`, rule 1:
- Change the words "Only `outreach/` touches the network:" to "Apart from the one exception below, only `outreach/` touches the network:".
- After the sentence `Nothing in this repository calls a model.`, add, indented like the rule:

```markdown
   The one exception: `bench/predict/data.py` downloads one public dataset, UCI Bank Marketing
   (CC BY 4.0), checked against a pinned SHA-256 and cached outside the checkout, and only when a
   developer runs the benchmark by hand. Tests and CI never download, and `src/hunter` never
   touches the network (`tests/test_no_network.py`).
```

Change nothing else in AGENTS.md here.

- [ ] **Step 4: Run the suite**

Run: `uv run pytest -q`
Expected: everything passes.

- [ ] **Step 5: Commit**

```bash
git add tests/test_no_network.py AGENTS.md
git commit -s -m "docs: Allow the prediction benchmark's one pinned download in rule 1" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: The UCI Bank Marketing part, downloaded by hand with a pinned checksum

**Files:**
- Create: `bench/predict/data.py`
- Modify: `bench/predict/run.py` (an import, `BANK_SIZES`, `part_two`, the main block)
- Modify: `bench/predict/README.md` (append part 2, the download, the licence)
- Modify: `tests/test_bench_predict.py` (the fixture's module list; four tests appended)
- Modify: `tests/test_no_network.py` (`<=` becomes `==`)

**Interfaces:**
- Consumes: `predict.Unit`, `predict.Feature` (kinds `category` and `band`), `judged` and `summarise` from `run.py`.
- Produces (`bench/predict/data.py`): `BANK_URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"`, `BANK_FILE = "bank+marketing.zip"`, `BANK_SHA256 = ""` (pinned in Task 13), `USER_AGENT`, `CATEGORIES`, `NUMBERS`, `MONTHS`, `FIRST_YEAR = 2008`, exception `Refused`, `cache() -> Path`, `sha256(path) -> str`, `fetch(url, name, pinned, opener=urllib.request.urlopen) -> Path`, `fetch_bank() -> Path`, `_find(archive, name) -> bytes | None`, `bank_rows(path) -> list[dict]`, `bank_units(rows) -> list[predict.Unit]`. `run.py` gains `BANK_SIZES = (100, 200, 400, 1000)` and `part_two(seeds) -> dict`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_bench_predict.py`, add these imports at the top, beside the others:

```python
import hashlib
import io
import zipfile
```

and change the fixture's last line to:

```python
    return {name: importlib.import_module(name) for name in ("data", "synthetic", "run")}
```

Then append:

```python
def test_nothing_is_downloaded_without_a_pinned_checksum(bench):
    with pytest.raises(bench["data"].Refused, match="No SHA-256 is pinned"):
        bench["data"].fetch("https://example.invalid/x.zip", "x.zip", "")


def test_a_download_that_does_not_match_is_refused_and_not_saved(bench):
    data = bench["data"]
    served = io.BytesIO(b"not the dataset")
    opener = lambda request, timeout: served
    with pytest.raises(data.Refused, match="does not match its pinned SHA-256"):
        data.fetch("https://example.invalid/x.zip", "x.zip", hashlib.sha256(b"the dataset").hexdigest(), opener)
    assert not (data.cache() / "x.zip").exists()


def test_a_matching_download_is_cached_and_checked_again_on_each_use(bench):
    data = bench["data"]
    body, calls = b"the dataset", []
    opener = lambda request, timeout: calls.append(request.full_url) or io.BytesIO(body)
    pinned = hashlib.sha256(body).hexdigest()
    path = data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener)
    assert data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener) == path and len(calls) == 1
    path.write_bytes(b"changed on disk")
    with pytest.raises(data.Refused, match="Delete it to download it again"):
        data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener)


def test_bank_rows_are_read_from_the_nested_zip_and_duration_is_dropped(bench, tmp_path):
    data = bench["data"]
    csv_text = (
        '"age";"job";"marital";"education";"default";"balance";"housing";"loan";"contact";"day";"month";"duration";'
        '"campaign";"pdays";"previous";"poutcome";"y"\n'
        '58;"management";"married";"tertiary";"no";2143;"yes";"no";"unknown";5;"may";261;1;-1;0;"unknown";"no"\n'
        '44;"technician";"single";"secondary";"no";29;"yes";"no";"unknown";30;"dec";151;1;-1;0;"unknown";"yes"\n'
        '33;"entrepreneur";"married";"secondary";"no";2;"yes";"yes";"unknown";4;"jan";76;1;-1;0;"unknown";"no"\n'
    )
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("bank-full.csv", csv_text)
    outer = tmp_path / "bank+marketing.zip"
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("bank.zip", inner.getvalue())
    found = data.bank_units(data.bank_rows(outer))
    assert [(u.start, u.decided_at, u.outcome) for u in found] == [
        ("2008-05-05", "2008-05-05", 0), ("2008-12-30", "2008-12-30", 1), ("2009-01-04", "2009-01-04", 0)]
    assert "duration" not in {f.name for f in found[0].features}
    assert {f.name: f.kind for f in found[0].features}["balance"] == "band"
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest -q tests/test_bench_predict.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'data'`.

- [ ] **Step 3: Write the download and the reader**

Create `bench/predict/data.py`:

```python
"""The public dataset the prediction benchmark uses: downloaded once, checked, cached outside the checkout.

A developer runs this by hand through run.py. Tests and CI never download. The file's SHA-256 is
pinned below: a file whose checksum differs is refused, and nothing falls back to an unchecked file.
The download is read in memory and never unpacked to disk.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

from hunter import predict

BANK_URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
BANK_FILE = "bank+marketing.zip"
BANK_SHA256 = ""  # pinned by hand from the first download: see README.md
USER_AGENT = "hunter-bench/0.1 (+https://github.com/hunterai-inc/hunter/tree/main/bench/predict)"
CATEGORIES = ("job", "marital", "education", "default", "housing", "loan", "contact", "poutcome")
NUMBERS = ("age", "balance", "campaign", "pdays", "previous")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
FIRST_YEAR = 2008  # the calls run from May 2008 to November 2010


class Refused(Exception):
    """The dataset cannot be used: no pinned checksum, a failed download, or a checksum that differs."""


def cache() -> Path:
    return Path(os.environ.get("HUNTER_BENCH_CACHE") or Path.home() / ".cache" / "hunter-bench")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url: str, name: str, pinned: str, opener=urllib.request.urlopen) -> Path:
    """The cached file, downloaded first if it is missing. Refused unless its SHA-256 equals the pinned value."""
    if not pinned:
        raise Refused(f"No SHA-256 is pinned for {name}, so it is not downloaded. See bench/predict/README.md.")
    path = cache() / name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with opener(request, timeout=60) as response:
                body = response.read()
        except OSError as error:
            raise Refused(f"Could not download {url}: {error}.") from error
        if hashlib.sha256(body).hexdigest() != pinned:
            raise Refused(f"{name} from {url} does not match its pinned SHA-256. Nothing was saved or used.")
        path.write_bytes(body)
    if sha256(path) != pinned:
        raise Refused(f"The cached {path} does not match its pinned SHA-256. Delete it to download it again.")
    return path


def fetch_bank() -> Path:
    return fetch(BANK_URL, BANK_FILE, BANK_SHA256)


def _find(archive: zipfile.ZipFile, name: str) -> bytes | None:
    """A member called `name`, here or inside a zip within the zip."""
    for member in archive.namelist():
        if member.rsplit("/", 1)[-1] == name:
            return archive.read(member)
    for member in archive.namelist():
        if member.endswith(".zip"):
            found = _find(zipfile.ZipFile(io.BytesIO(archive.read(member))), name)
            if found is not None:
                return found
    return None


def bank_rows(path: Path) -> list[dict]:
    """The rows of bank-full.csv, read from the downloaded zip in memory."""
    body = _find(zipfile.ZipFile(path), "bank-full.csv")
    if body is None:
        raise Refused(f"{path.name} holds no bank-full.csv.")
    return list(csv.DictReader(io.StringIO(body.decode("utf-8")), delimiter=";"))


def bank_units(rows: list[dict]) -> list[predict.Unit]:
    """Each call as a prospect, decided on the day of the call. duration is dropped: it is known only afterwards.

    The file has no year: it starts in 2008, and the year goes up by one each time the month goes backwards.
    """
    year, last_month, out = FIRST_YEAR, 0, []
    for i, row in enumerate(rows):
        month = MONTHS.index(row["month"].strip().lower()) + 1
        if month < last_month:
            year += 1
        last_month = month
        day = date(year, month, int(row["day"])).isoformat()
        features = [predict.Feature(k, row[k], None, "record_snapshot") for k in CATEGORIES]
        features += [predict.Feature(k, float(row[k]), None, "record_snapshot", "band") for k in NUMBERS]
        out.append(predict.Unit(str(i), f"call {i}", day, day, int(row["y"].strip().lower() == "yes"), features))
    return out
```

The download is untrusted data: `data.py` only checks its hash, opens it with `zipfile` in memory and parses `bank-full.csv` with `csv`. Nothing in it is executed or unpacked to disk.

- [ ] **Step 4: Add part 2 to the runner**

In `bench/predict/run.py`:
- Before `import synthetic  # noqa: E402`, add `import data  # noqa: E402`.
- After `SIZES = (15, 30, 60, 120, 300, 600)`, add `BANK_SIZES = (100, 200, 400, 1000)`.
- Directly before `if __name__ == "__main__":`, add:

```python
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

```

- In the main block, replace `result = {"part_one_synthetic": part_one(args.seeds)}` and the line after it with:

```python
    result = {"part_one_synthetic": part_one(args.seeds)}
    if not args.quick:
        result["part_two_bank_marketing"] = part_two(args.seeds)
    print(json.dumps(result, indent=2))
```

- [ ] **Step 5: Tighten the network test**

In `tests/test_no_network.py`, change `assert importers("bench") <= {"bench/predict/data.py"}` to `assert importers("bench") == {"bench/predict/data.py"}`.

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest -q tests/test_bench_predict.py tests/test_no_network.py && uv run pytest -q`
Expected: `9 passed`, then the whole suite passes. No test downloads: the fixture replaces `urllib.request.urlopen` with one that fails the test.

- [ ] **Step 7: Describe part 2 in the README**

Append to `bench/predict/README.md`:

```markdown

## Part 2: UCI Bank Marketing

Real outbound phone calls from May 2008 to November 2010 (`bank-full.csv`, 45,211 rows), each
used as an outreach prospect and decided on the day of the call. `duration` is dropped: it is the
length of the call, known only afterwards. The file has no year, so the year starts at 2008 and
goes up by one each time the month goes backwards in row order. Categories: job, marital,
education, default, housing, loan, contact, poutcome. Numbers cut into quartile bands: age,
balance, campaign, pdays, previous.

It reports, for 100, 200, 400 and 1,000 decided calls, 20 random subsets each kept in date order,
the tier used and its Brier skill; then the whole file once, with each tier's Brier score, log
loss and Brier skill with their intervals, and the calibration table.

Neither part is a real B2B pipeline. Bank calls are not B2B email, and invented deals are
invented. The numbers show the method works on data shaped like Hunter's. They do not show how
well it does on a company's own deals.

### The download

`data.py` downloads `bank+marketing.zip` from the UCI Machine Learning Repository once, into
`HUNTER_BENCH_CACHE` (default `~/.cache/hunter-bench`), outside the checkout. It refuses the file
unless its SHA-256 equals `BANK_SHA256`, reads it in memory and never unpacks it to disk. Nothing
falls back to an unchecked file. With no checksum pinned, it downloads nothing. Tests and CI never
download.

To pin the checksum, a developer downloads the file once by hand into the cache, checks that it
holds `bank-full.csv`, and sets `BANK_SHA256` to its SHA-256. A changed file then fails its
checksum and the benchmark stops.

### Licence and attribution

Moro, S., Rita, P., and Cortez, P. (2014). *Bank Marketing* [Dataset]. UCI Machine Learning
Repository. https://doi.org/10.24432/C5K306. Licensed under CC BY 4.0. Hunter drops the
`duration` column and derives dates from row order. The dataset is not stored in this repository.

Not used: Bohanec et al.'s B2B sales set (no licence stated, and its link serves a placeholder),
IBM Watson Sales Win Loss (no licence found, and the original link no longer works), and Maven CRM
Sales Opportunities (left out of this build; the planted leak in part 1 stands in for its leakage
test).
```

- [ ] **Step 8: Commit**

```bash
git add bench/predict/data.py bench/predict/run.py bench/predict/README.md tests/test_bench_predict.py tests/test_no_network.py
git commit -s -m "feat: Add UCI Bank Marketing to the prediction benchmark, downloaded by hand with a pinned checksum" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: The docs follow the code

**Files:**
- Create: `docs/prediction.md`
- Modify: `docs/tools.md`, `README.md` (the tools tables and the tool count only), `skills/hunter-analyze/SKILL.md`, `docs/patterns-and-statistics.md`, `docs/benchmark.md`, `docs/privacy-and-data.md`, `docs/how-it-works.md`, `docs/roadmap.md`, `docs/known-issues.md`, `AGENTS.md` (the module list only), `CHANGELOG.md`

**Interfaces:**
- Consumes: the tool signatures and result keys from Tasks 7 and 8; the benchmark from Tasks 9 and 11.
- Produces: `docs/prediction.md`, linked as `prediction.md` from `docs/tools.md`, `docs/patterns-and-statistics.md`, `docs/benchmark.md` and `docs/roadmap.md`. `docs/benchmark.md` gains a `## Prediction` section whose `### Results` line Task 13 replaces.

The marketing gate holds in this task: the README gains only the tools rows and the count, which the tool-list contract requires. Its "Not built yet" line "Predictions checked against your own history." stays. Task 13 changes it only if the benchmark results are committed.

- [ ] **Step 1: Write `docs/prediction.md`**

````markdown
# Estimated chances

Hunter can give an **estimated chance** for each open deal (of being won) and for each person
emailed from Hunter (of replying interested). Every estimate comes from your own history and
carries the counts behind it. Every estimate is checked by replaying that history month by
month. It is an estimate, not a forecast.

Claude does this with two tools, `hunter_predict` and `hunter_backtest`, when you ask a question
such as "which of my open deals have the best chance?", "who in my outreach is most likely to say
yes?" or "how good are these estimates?". The tools are listed in [Tools](tools.md#estimate).

## What it answers, and what it does not

| It answers | It does not answer |
|---|---|
| The chance an open deal is won | When a deal closes, or how much it brings in |
| The chance a person emailed from Hunter replies interested | Whether they book a meeting |
| How these estimates would have done on your past deals | Which field made one deal's estimate high or low |

A field that moves an estimate is not a cause. Hunter never says a deal's chance is high because
of a field, and never says a deal will close.

## Decided, open and left out

- **A deal** is decided when it is won or lost. Its date is the close date.
- **A person emailed from Hunter** is decided yes when their reply is sorted interested, and
  decided no when it is sorted not now or no, when they opt out, or when there is no reply by the
  later of 21 days after the first email and 14 days after the last. A reply that is out of
  office, not sorted yet, or seen only in the Gmail thread is still open. Someone whose address
  bounced was never reached and is left out. People synced from Sellbird without send dates are
  not used.

## Three tiers

Hunter picks the highest tier your counts allow, and always says which one it used.

| Tier | What it is | When it can be used |
|---|---|---|
| Not enough data | Counts, and no estimate | Fewer than 20 decided |
| T0, base rate | Your overall rate, with a 90% interval | 20 or more decided |
| T1, segment rate | The rate of comparable deals, pulled toward your overall rate | 20 or more decided, at least 10 of the rarer outcome, and a field that would have predicted your past outcomes better than the overall rate |
| T2, model | A ridge logistic regression on several fields at once | 100 or more decided and at least 25 of the rarer outcome |

In plain words:

- **T0** is your overall rate, nudged half a deal toward 50%, with the range of rates that fit
  your counts (a Jeffreys interval).
- **T1** pulls each segment's rate toward your overall rate. A small segment is pulled hard; a
  large one keeps close to its own counts. How hard depends on how much your segments differ
  beyond chance (empirical Bayes, by the method of moments). Hunter tries one field at a time,
  such as industry or lead source, and keeps the one that would have predicted your past deals
  best, one deal left out at a time. A segment with fewer than five decided deals gets no rate
  of its own: a deal in it, or with no value for that field, gets your overall rate, and says so.
- **T2** weighs several fields at once and holds each weight close to zero unless your data
  pushes it away. The strength of that hold is chosen by how well it would have predicted the
  most recent quarter of your history. It uses at most one column for every ten of the rarer
  outcome, never more than 20, and the 2,000 most recently decided deals. Its interval is
  approximate.

T1 and T2 answers also show the comparable segment and your overall rate, so all three can be
compared.

## Only what was known at the time

Every value has a date: the date of the conversation it was read from, the time of an outreach
event, or the deal's create date. A value counts for an estimate made on a day only if it is dated
before that day. Fields exported from a CRM have no date: Hunter treats them as known from the day
the deal opened, and every result that uses one says so (`record_snapshot`).

A guard leaves out fields that give the answer away, and lists each with its reason:

1. A field that names the outcome, such as the stage, the close date or a lost reason. Hunter
   keeps only a deal's final stage, so the stage restates the outcome.
2. A field filled in on at least five decided deals and on no open one, as a field filled in at
   close would be.
3. A field filled in only on won deals, or only on lost ones (at least three).
4. Any value dated on or after the day of the estimate.
5. The number of people on a deal. It has no date and grows as a deal goes on, so it is never
   used.

## The replay

Hunter pretends it is the first day of each past month, trains only on what was decided before
then, estimates the deals that were open that month, and scores itself against what happened. It
replays at most the last 24 months, starting from the first month with 20 decided before it. For
each tier it reports:

- the **Brier score**, the mean squared gap between estimate and outcome (lower is better);
- the **log loss**, which punishes confident misses hard;
- the **Brier skill** against your overall rate: above 0 is better, 0 the same, below 0 worse;
- a 90% interval for each, from 1,000 resamples of your deals;
- a verdict: better than your overall rate, not clearly better, or worse;
- a calibration table, only when the scored deals include at least 200 of each outcome, and
  otherwise the reason it is absent.

The replay is stored in Hunter's log as a `backtest` event, with counts and scores only, and is
reused until your data changes.

## The labels

| Label | Meaning |
|---|---|
| `insufficient data` | Fewer than 20 decided. Counts, and no estimate |
| `base rate` | Your overall rate |
| `estimate` | A segment rate or model whose replay was not clearly better than your overall rate, or had too few resolved deals to check |
| `backtested` | A segment rate or model whose replay was better than your overall rate: the lower end of its Brier skill interval is above 0 |

A tier that did clearly worse than your overall rate in the replay is not used. Hunter drops to
the tier below and says why.

## How to read an estimate

> Oakridge Dental: estimated chance about 55% (90% interval 39% to 69%). Comparable deals: 14 won
> of 24 decided dental clinic deals. Label: estimate.

- The number is shown in steps of five points, "under 5%" and "over 95%" at the ends. The raw
  value, to three decimals, is in the result.
- The interval matters more than the number. Two deals at 50% and 60% with wide intervals are not
  clearly different.
- The label says whether the replay backed the tier.
- With dozens of deals, most answers are your overall rate, or "not clearly better than your
  overall rate". At that size, that is the honest answer.

## What it cannot tell you

- **Fields filled in during a deal**, on open deals too, pass every guard rule. The replay shows
  their effect only as a tier that fails, not as a named field. Each result lists the undated
  fields it used.
- **Fact types gather over a deal's life.** For segment rates, a decided deal's fact types are
  taken as of its close, and an open deal's as of today.
- **A segment rate's interval is a little too narrow**, because it treats the fitted pull toward
  your overall rate as exact.
- **History drifts.** If your market or offer changed, old deals are a poor guide, and the replay
  sees that only after it has happened.
- **Reply estimates need volume.** At a 3% reply rate, 1,000 emails give about 30 replies. Until
  20 people have a decided answer, Hunter says "Not enough data".

A pattern and an estimate are different things: see [Patterns and statistics](patterns-and-statistics.md).
How the method was graded: [Benchmark](benchmark.md#prediction).
````

- [ ] **Step 2: Add the tools to `docs/tools.md`**

- In the first paragraph, change `the brain's, with twenty-one tools` to `the brain's, with twenty-three tools`.
- In the groups table, after the `[Ask](#ask)` row, add:

```markdown
| [Estimate](#estimate) | `hunter_predict`, `hunter_backtest` |
```

- After the paragraph about the standing instructions (it ends "...before applying a Sellbird brief."), add the sentence: "They also say to give an estimated chance with its interval, tier and label in the same sentence, and never to say a deal will close or a person will reply."
- Directly before the heading `## Hand over`, add:

````markdown
## Estimate

Estimated chances from your own history. How they are worked out: [Estimated chances](prediction.md).

### `hunter_predict`

The estimated chance for each open deal (of being won) or person emailed from Hunter (of replying
interested).

| Parameter | Default | Meaning |
|---|---|---|
| `kind` | `deal` | `deal` or `prospect` |
| `ids` | empty | Deal ids as `hunter_get` shows them, or prospect ids as the outreach tools show them. Empty means every open one |
| `as_of` | empty | A past date, `YYYY-MM-DD`, to see what Hunter would have estimated then. Empty means today |
| `limit`, `offset` | 50, 0 | A page of the estimates, highest first |

Returns:

| Field | What it holds |
|---|---|
| `kind`, `as_of`, `question` | What was estimated, and as of which day |
| `decided`, `open` | The decided counts (`yes`, `no`, `total`, and the words for each), and how many are open |
| `tier_allowed`, `tier_used`, `label` | The highest tier the counts allow, the tier used after the replay, and its label |
| `base_rate` | Your overall rate: `estimate`, `interval`, `yes`, `of` and `shown` |
| `segment_field` | With T1 or T2: the field used for comparable deals, its `alpha` and `beta`, and its counts |
| `model` | With T2: its fields, its column count, its penalty and how many decided units it was fitted on |
| `estimates` | For each open unit: `id`, `name`, `estimate`, `interval`, `shown`, `tier`, `tier_name`, `label`, `segment` (its value and counts), `why_this_tier`, and the `features` used, each with `known_from` |
| `total`, `already_decided` | How many open units were estimated, and any requested id that is already decided, with its outcome and date |
| `backtest` | The stored replay: months, scored, resolved, unresolved and undated counts, each tier's scores with intervals and verdict, the calibration table or why it is absent, and `stored_as_event` |
| `excluded`, `skipped` | Fields the leakage guard left out, and fields with more than 30 values, each with its reason |
| `notes`, `left_out` | Why a tier could not run, and counts of units left out |
| `said` | A plain sentence when there is nothing to estimate, such as "No deals are loaded." or "Not enough data yet." |
| `snapshot_note`, `words` | That undated fields count from the day a deal opened, and that an estimate is not a forecast |

### `hunter_backtest`

How good the estimates have been: the history replayed month by month and scored against what
happened.

| Parameter | Default | Meaning |
|---|---|---|
| `kind` | `deal` | `deal` or `prospect` |
| `as_of` | empty | A past date, `YYYY-MM-DD`. Empty means today |

Returns `origins` (for each month: `decided`, `yes`, `tier_allowed`, `scored`), `tiers` (for each
tier: `resolved`, `brier`, `log_loss` and `skill`, each with its 90% interval, a `verdict` and a
`calibration` table or its reason), `scored_units`, `resolved`, `unresolved`, `undated`,
`decided`, `excluded`, `notes`, `left_out` and `stored_as_event`.

````

- [ ] **Step 3: Add the tools to the README's tools tables**

In `README.md`:
- Change `Claude talks to the brain through twenty-one tools.` to `Claude talks to the brain through twenty-three tools.`
- Directly before the heading `### Hand over`, add:

```markdown
### Estimate

| Tool | What it does |
|---|---|
| `hunter_predict` | The estimated chance for each open deal or person emailed, from your own history, with its interval, tier and label. |
| `hunter_backtest` | How those estimates would have done on your past deals, replayed month by month. |

```

- In the documentation table, the Tools row says `All <N> tools`. Set N to 23 plus the number of outreach tools, in words. Count the outreach tools with:
  `uv run python -c "import ast; s=open('outreach/tests/test_mcp.py').read(); t=s[s.index('TOOLS = {'):]; print(23 + len(ast.literal_eval(t[t.index('{'):t.index('}') + 1])))"`
  (19 outreach tools gives "All forty-two tools".)

Change nothing else in the README in this task.

- [ ] **Step 4: Teach the skill**

In `skills/hunter-analyze/SKILL.md`:
- In the front matter's `description`, after `or wants a win/loss report`, add `, or asks which open deals or people emailed have the best chance`.
- After step 7, add:

```markdown
8. For "which of my open deals have the best chance?", call `hunter_predict`. For "who in my
   outreach is most likely to say yes?", call it with `kind` set to `prospect`. For "how good
   are these estimates?", call `hunter_backtest`.
```

- After the "How to report a pattern" list, add:

```markdown
How to report an estimated chance:

- Give the estimate, its interval, its tier and its label in one sentence, using the result's
  `shown` and `label`: "Oakridge Dental: estimated chance about 55% (90% interval 39% to 69%),
  segment rate, label estimate."
- Name the comparable segment and its counts: "14 won of 24 decided dental clinic deals."
- Say what the label means. `backtested`: replaying their history, this tier did better than
  their overall rate. `estimate`: it was not clearly better. `base rate`: their overall rate.
- If the label is `insufficient data`, say "Not enough data" plainly, give the counts, and give
  no number.
- Say "estimated chance". Never say a deal will close or a person will reply.
- A field that moves an estimate is not a cause. Never say a chance is high because of a field.
- If `snapshot_note` is present, say which fields have no date of their own.
```

- [ ] **Step 5: Link patterns and estimates**

Append to `docs/patterns-and-statistics.md`:

```markdown

## Patterns and estimated chances

A pattern says which values separate won deals from lost ones, in counts. An estimated chance
says what your history suggests for one open deal, with an interval, and is checked by replaying
that history. They are different things: a value can be a strong pattern and still move an
estimate very little, and neither says why. See [Estimated chances](prediction.md).
```

- [ ] **Step 6: Describe the prediction benchmark**

Append to `docs/benchmark.md`:

````markdown

## Prediction

`bench/predict/` grades the [estimated chances](prediction.md). It is run by hand, not in CI. Its
[README](../bench/predict/README.md) says what each part measures.

- **Part 1, invented deals with known chances.** Two worlds, one with a planted signal (industry,
  whether a competitor was named, and days open) and one with none, at 15 to 600 decided deals,
  20 seeds each. It reports how often each tier was used, how often the answer was insufficient
  data, the mean gap between Hunter's estimate and the true chance, and the Brier skill. In the
  world with no signal, a run labelled `backtested` is a false alarm. It also times 2,000 decided
  deals through `hunter_backtest`, and plants a leak to compare the guard on and off.
- **Part 2, UCI Bank Marketing.** Real outbound phone calls from 2008 to 2010, used as people
  emailed, with the call length dropped because it is known only afterwards.

Neither is a real B2B pipeline. Bank calls are not B2B email, and invented deals are invented.
The numbers show the method works on data shaped like Hunter's. They do not show how well it does
on your deals.

```bash
uv run python bench/predict/run.py --quick   # part 1 only, no download
uv run python bench/predict/run.py           # also part 2, downloaded once and checked
```

### Results

Not run yet, so there is no result to report.
````

- [ ] **Step 7: Privacy, how it works, roadmap, known issues**

In `docs/privacy-and-data.md`:
- After the paragraph that starts `**From the brain: nothing.**`, add:

```markdown
**From the prediction benchmark, for developers only.** `bench/predict/data.py` downloads one
public dataset, UCI Bank Marketing, when a developer runs that benchmark by hand. It is checked
against a pinned SHA-256 and kept outside the checkout. It is not part of the brain, and nothing
you install runs it.
```

- At the end of the `## The event log` section, add the sentence: "Each estimate on new data adds one `backtest` event, holding counts and scores only: no names, values or quotes."

In `docs/how-it-works.md`, in the `## What is in the repository` block:
- After the line for `analyze.py`, add `  predict.py      estimated chances: as-of features, the leakage guard, three tiers, the replay`.
- Change `mcp_server.py   the twenty-one tools` to `mcp_server.py   the twenty-three tools`.
- After the line `bench/checks/     the benchmark for check answers`, add `bench/predict/    the benchmark for estimated chances`.
- Further down, change `server and its twenty-one tools.` to `server and its twenty-three tools.`

In `docs/roadmap.md`:
- Under `## Built, not yet tried by anyone`, add as the first bullet:

```markdown
- **Estimated chances** for open deals and for people emailed from Hunter, each with its interval,
  tier and label, checked by replaying your history (`hunter_predict`, `hunter_backtest`). Tested
  on invented data; the benchmark is described in [benchmark.md](benchmark.md#prediction).
```

- Under `## Not built`, replace the line `- Predictions checked against your own history.` with:

```markdown
- When a deal closes, money-weighted or quarterly forecasts, and meetings as an estimated outcome.
- Saying which field made one deal's estimate high or low.
```

In `docs/known-issues.md`, directly before `## The benchmark`, add:

```markdown
## Estimated chances

- **Fields with no date are taken as known from the day a deal opened.** A CRM field filled in
  during a deal, on open deals too, passes every guard rule; the replay shows it only as a tier
  that fails. Each result lists the undated fields it used. Cold email: no.
- **For segment rates, a decided deal's fact types are taken as of its close, and an open deal's
  as of today.** Long, lost deals hold more facts, so a fact type can look worse than it is. The
  model's training rows at several ages reduce this, and the replay measures it. Cold email: no.
- **A segment rate's interval is a little too narrow**, because it treats the fitted pull toward
  the overall rate as exact. Cold email: no.
- **Reply estimates need volume.** Until 20 people emailed from Hunter have a decided answer,
  `hunter_predict` with kind `prospect` says "Not enough data". Cold email: no.
```

- [ ] **Step 8: AGENTS.md module list and the changelog**

In `AGENTS.md`, **Layout**, in the bullet for `src/hunter/`, add `` `predict` `` after `` `analyze` `` in the list of modules. Change nothing else.

In `CHANGELOG.md`, under `## [Unreleased]`, at the top of the first `### Added` list, add:

```markdown
- Estimated chances (`src/hunter/predict.py`): for each open deal and each person emailed from
  Hunter, from the company's own history, in three tiers (a base rate, segment rates and a ridge
  logistic regression) chosen by counts and labelled by a monthly replay of that history. Every
  estimate carries its interval, tier, label and counts. Pure Python, no new dependency.
- Two MCP tools, `hunter_predict` and `hunter_backtest`, and the guide `docs/prediction.md`.
- `bench/predict/`: invented deals with known chances, and UCI Bank Marketing, downloaded by hand
  with a pinned checksum.
```

- [ ] **Step 9: Check the links and the suite**

Run:

```bash
uv run python - <<'EOF'
import re
from pathlib import Path
files = ["README.md", "docs/prediction.md", "docs/tools.md", "docs/benchmark.md", "docs/roadmap.md",
         "docs/patterns-and-statistics.md", "docs/privacy-and-data.md", "bench/predict/README.md"]
for name in files:
    page = Path(name)
    for link in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", page.read_text()):
        if not link.startswith(("http://", "https://", "mailto:")) and not (page.parent / link).exists():
            print("broken:", name, link)
EOF
uv run pytest -q
```

Expected: no "broken:" line, and the suite passes.

- [ ] **Step 10: Commit**

```bash
git add docs/prediction.md docs/tools.md README.md skills/hunter-analyze/SKILL.md docs/patterns-and-statistics.md docs/benchmark.md docs/privacy-and-data.md docs/how-it-works.md docs/roadmap.md docs/known-issues.md AGENTS.md CHANGELOG.md
git commit -s -m "docs: Explain estimated chances, the two tools and the prediction benchmark" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Run the benchmark once, and record what happened

**Files:**
- Modify: `bench/predict/data.py` (`BANK_SHA256`, only if the download works)
- Create: `bench/predict/RESULTS.md` (only if the download works)
- Modify: `docs/benchmark.md` (the `### Results` line)
- Modify, only if `RESULTS.md` is committed: `README.md`
- Modify, only if the download fails: `docs/known-issues.md`

**Interfaces:**
- Consumes: `bench/predict/run.py` and `bench/predict/data.py` from Tasks 9 and 11.
- Produces: either a committed `bench/predict/RESULTS.md` (the marketing gate opens; Task 14 runs), or a written record that the benchmark was not run (the gate stays closed; Task 14 is skipped).

Numbers are never invented, estimated, rounded or carried over from another run. Every number that
leaves this task is copied from the JSON the run printed.

- [ ] **Step 1: Check the branch is green**

Run: `uv run pytest -q`
Expected: the whole suite passes.

- [ ] **Step 2: Download the file once, by hand, into its own folder**

```bash
mkdir -p ~/.cache/hunter-bench
curl -sSfL --max-time 300 -o ~/.cache/hunter-bench/bank+marketing.zip \
  "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"; echo "exit $?"
```

Expected: `exit 0`. On any other exit code, or no network, go to Step 8.

- [ ] **Step 3: Check what was downloaded, without unpacking or running anything**

```bash
uv run python -I - ~/.cache/hunter-bench/bank+marketing.zip <<'EOF'
import io, sys, zipfile
outer = zipfile.ZipFile(sys.argv[1])
print(outer.namelist())
for member in outer.namelist():
    if member.endswith(".zip"):
        print(member, zipfile.ZipFile(io.BytesIO(outer.read(member))).namelist())
EOF
shasum -a 256 ~/.cache/hunter-bench/bank+marketing.zip
```

Expected: a member list in which `bank-full.csv` appears (inside `bank.zip`), and one SHA-256 line.
If `bank-full.csv` is not there, delete the file and go to Step 8.

- [ ] **Step 4: Pin the checksum**

In `bench/predict/data.py`, set `BANK_SHA256` to the 64 hexadecimal characters `shasum` printed, as a
string. Leave its comment as it is. Then:

Run: `uv run pytest -q tests/test_bench_predict.py`
Expected: `7 passed`.

- [ ] **Step 5: Run the whole benchmark once**

```bash
uv run python bench/predict/run.py > "$TMPDIR/predict-bench.json"; echo "exit $?"
```

Expected: `exit 0`, after a few minutes. Then check, in that JSON:
`part_two_bank_marketing.rows` is `45211`, and `part_one_synthetic.timed.under_60_seconds` is `true`.
If `rows` differs, the file is not the one the spec describes: stop, do not commit, and report it.
If the timing is false, do not change the caps to pass: record the measured seconds as printed and
list it in the report to the owner.

If the run fails with `data.Refused` or any other error, go to Step 8 with its message.

- [ ] **Step 6: Write `RESULTS.md` from the printed output**

```bash
uv run python - "$TMPDIR/predict-bench.json" <<'EOF'
import datetime, json, sys
from pathlib import Path
printed = Path(sys.argv[1]).read_text()
json.loads(printed)  # it must be the JSON the run printed, whole
Path("bench/predict/RESULTS.md").write_text(
    "# Prediction benchmark results\n\n"
    "Command: `uv run python bench/predict/run.py`\n"
    f"Date: {datetime.date.today().isoformat()}\n\n"
    "```json\n" + printed.rstrip("\n") + "\n```\n\n"
    "Numbers only: no row, name or value from any dataset. Part 1 is invented deals with known\n"
    "chances. Part 2 is UCI Bank Marketing (CC BY 4.0), real phone calls from 2008 to 2010, with\n"
    "`duration` dropped. Neither is a real B2B pipeline: the numbers show the method works on data\n"
    "shaped like Hunter's, not how well it does on a company's own deals.\n")
EOF
```

Open `bench/predict/RESULTS.md` and check it holds only counts, scores, timings and the words above.

- [ ] **Step 7: Open the gate in the README and the benchmark guide, then commit**

In `docs/benchmark.md`, under `## Prediction` → `### Results`, replace `Not run yet, so there is no
result to report.` with a short paragraph built only from `RESULTS.md`, copying each number as
printed: the no-signal world's `false_alarms` for each size; the planted-signal world's
`labelled_backtested` and `mean_gap_to_true_chance` at 600; `timed.seconds`; and the whole bank file's
`tier_used`, with that tier's `skill`, `skill_interval` and `verdict`. End it with: "Full output:
[bench/predict/RESULTS.md](../bench/predict/RESULTS.md)."

In `README.md`:
- Under `## Not built yet`, remove the line `- Predictions checked against your own history.`
- In `## What Hunter will and will not claim`, after the bullet **A pattern is not a cause.**, add:
  `- **Estimated chances, never "will close".** Every estimate carries its interval, tier and label, and is checked by replaying your own history.`
- At the end of `## Benchmark`, add a paragraph that starts "`bench/predict/` grades the estimated
  chances." and gives the same numbers as `docs/benchmark.md`, copied as printed, naming the dataset
  each comes from, followed by the sentence "Neither is a real B2B pipeline: bank calls are not B2B
  email, and the invented deals are invented." and a link to
  [bench/predict/RESULTS.md](bench/predict/RESULTS.md).
- In the documentation table, after the row for Patterns and statistics, add:
  `| [Estimated chances](docs/prediction.md) | What the estimates answer, the three tiers, the guard, the replay, and how to read a label |`

If the bank file's verdict is "not clearly better than your overall rate" or "worse than your overall
rate", say exactly that in both places. Do not describe the result in stronger words than its verdict.

Run the link check from Task 12 Step 9, and `uv run pytest -q`. Then:

```bash
git add bench/predict/data.py bench/predict/RESULTS.md docs/benchmark.md README.md
git commit -s -m "feat: Pin the Bank Marketing checksum and record the prediction benchmark" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Then go to Task 14.

- [ ] **Step 8: If the download or the run failed: record that it was not run**

Leave `BANK_SHA256` as `""` and create no `RESULTS.md`. Delete any partial file in
`~/.cache/hunter-bench`. In `docs/benchmark.md`, under `### Results`, replace `Not run yet, so there is
no result to report.` with:

```markdown
Not run. The download of UCI Bank Marketing failed on YYYY-MM-DD (the error, as printed), so no
results are recorded. Part 1 runs without a download: `uv run python bench/predict/run.py --quick`.
```

using the real date and the real error sentence. In `docs/known-issues.md`, under `## The benchmark`,
add the bullet: `- **The prediction benchmark has not been run.** Its public dataset could not be
downloaded, so no prediction numbers are published, and the README and website say nothing about
prediction yet. Cold email: no.`

The README and the website stay as they are: prediction stays under "Not built yet" and "Coming next".

```bash
git add docs/benchmark.md docs/known-issues.md
git commit -s -m "docs: Record that the prediction benchmark could not be run" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Skip Task 14.

---

### Task 14: The website moves prediction out of "Coming next" (only if Task 13 committed `RESULTS.md`)

**Files:**
- Modify: `/Users/avibedi/Desktop/hunter/website/index.html` (the Layer 2 row; the "Coming next" list and its lede)
- Modify: `/Users/avibedi/Desktop/hunter/website/src/styles/sections.css` (one comment)

**Interfaces:**
- Consumes: `bench/predict/RESULTS.md` as committed in Task 13, read from the `predict` worktree.
- Produces: one commit on the website repository's branch `revenue-engine`. No push.

Skip this task entirely if `bench/predict/RESULTS.md` does not exist on branch `predict`.

- [ ] **Step 1: Switch to the website's branch**

```bash
cd /Users/avibedi/Desktop/hunter/website
git status --short
git switch revenue-engine 2>/dev/null || git switch -c revenue-engine
```

Expected: `git status --short` prints nothing before the switch. If it prints anything, stop: someone
else's work is in progress there.

- [ ] **Step 2: Take prediction out of "Coming next"**

In `index.html`, in the section `id="next"`:
- Delete the list item whose name is `Predictions` (`<li class="loop__step" data-blade="2">…Predictions…Checked against your own history…</li>`).
- Renumber the items after it so `data-blade` runs 1, 2, 3 with no gap.
- In the lede above the list, change `These four come next.` to `These three come next.`

In `src/styles/sections.css`, change the comment `Coming next: the heading and the list of four` to
`Coming next: the heading and the list of three`.

- [ ] **Step 3: Add prediction to Layer 2, with the measured numbers**

In `index.html`, in the Layer 2 row (the one whose title starts `Intelligence.`), extend the
`row__meta` text after `a fit check on new companies from their own websites` with:
`, and estimated chances for open deals, checked against your own history`, followed by one clause
that quotes the whole bank file's Brier skill and its 90% interval from `RESULTS.md`, as printed,
naming the dataset: for example the pattern "(Brier skill S, 90% interval L to H, against the overall
rate on UCI Bank Marketing's 45,211 calls)" with S, L and H copied from
`part_two_bank_marketing.whole_file.tiers.<tier used>`. If that tier's verdict is not "better than your
overall rate", the clause says "not clearly better than the overall rate on UCI Bank Marketing's
45,211 calls" instead, with no number that reads as a win.

No copy says "will close", "accurate" without a number, or that another product lacks prediction.

- [ ] **Step 4: Build the site**

Run: `npm run build`
Expected: it finishes without a TypeScript or Vite error.

- [ ] **Step 5: Commit, without pushing**

```bash
git add index.html src/styles/sections.css
git commit -s -m "docs: Move prediction into the Intelligence layer, with the benchmark's numbers" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Pushing the website needs the owner's go-ahead at that moment.
