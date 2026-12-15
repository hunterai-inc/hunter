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
