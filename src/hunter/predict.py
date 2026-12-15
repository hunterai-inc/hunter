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

METHOD = "predict-2"  # part of every backtest fingerprint: change it when the method changes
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


# --- units: plain records with as-of features ---------------------------------------------------

KINDS = ("deal", "prospect")
WORDS = {"deal": ("won", "lost"), "prospect": ("interested", "not interested")}
# used to build the unit itself, or a date that is never a feature: an imported send's first date
STRUCTURAL = {"name", "outcome", "amount", "close_date", "create_date", "first_sent"}
OUTCOME_NAMES = {"outcome", "stage", "close_date", "replied", "meeting", "is_closed", "is_closed_won",
                 "interested", "bounced", "unsubscribed", "reply_step", "steps_sent"}  # an imported outreach result
# values a CRM sets on an account when a deal is won or lost, such as HubSpot's lifecycle stage or Salesforce's Type
OUTCOME_VALUES = {"customer", "client", "former customer", "churned", "won", "lost", "closed won", "closed lost"}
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
    open_now: bool | None = None  # still open in today's record; None means "open as of the as-of day"
    close_known: bool = True  # False for a decided deal with no close date: decided_at is then the as-of day,
    # and the replay cannot place it in time
    account: int | None = None  # the company a prospect was found at; None for a deal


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
    products = analyze.deal_products(con)
    read = read_ids(con)
    buyer, counted = analyze.evidence(con)  # only buyer evidence is a conversation or a fact here
    conversations: dict[int, list[tuple[int, str]]] = {}  # deal -> (source record, date) of each dated conversation
    read_records: set[int] = set()
    for r in con.execute(
        "SELECT o.id, o.props, o.prop_source, l.to_id deal FROM object o JOIN link l ON l.from_id=o.id AND"
        " l.type='interaction_deal' WHERE o.type='interaction'"
    ):
        day, record = json.loads(r["props"]).get("date"), json.loads(r["prop_source"]).get("file")
        if day and record and r["id"] in buyer:
            conversations.setdefault(r["deal"], []).append((record, day))
            if r["id"] in read:
                read_records.add(record)
    said: dict[tuple[int, int], set[str]] = {}  # (deal, source record) -> fact types found there
    for r in con.execute("SELECT object_id, predicate, source_record_id FROM fact WHERE status != 'rejected'"):
        if r["predicate"] in fact_types and r["source_record_id"] in counted:
            said.setdefault((r["object_id"], r["source_record_id"]), set()).add(r["predicate"])
    deals = [dict(r) for r in con.execute("SELECT id, key, name, props FROM object WHERE type='deal' ORDER BY id")]
    for d in deals:
        d["props"] = json.loads(d["props"])
    numeric = _numeric_fields([{k: v for k, v in d["props"].items() if k not in STRUCTURAL} for d in deals])
    out, info = [], {"left_out_no_close_date": 0, "created_after_as_of": 0, "close_date_after_today": 0, "undated": 0}
    for d in deals:
        props = d["props"]
        result = props.get("outcome") or "open"
        if result not in ("won", "lost", "open"):
            continue  # a Sellbird person who never replied is not a deal
        start, closed = props.get("create_date"), props.get("close_date")
        if not start and not present_day:
            info["undated"] += 1
            continue  # with no create date there is no telling whether it existed as of a past day
        if start and start > as_of:
            info["created_after_as_of"] += 1
            continue
        outcome, decided_at, close_known = (1 if result == "won" else 0) if result != "open" else None, None, True
        if outcome is not None:
            if closed and closed <= as_of:
                decided_at = closed
            elif closed and present_day:
                decided_at = as_of  # the record says decided, with a close date still ahead
                info["close_date_after_today"] += 1
            elif closed:
                outcome = None  # decided after as_of, so open as of then
            elif present_day:
                decided_at, close_known = as_of, False  # decided before today, on a day Hunter does not know
            else:
                info["left_out_no_close_date"] += 1
                continue  # no telling whether it was decided by then
        # the source as patterns count it: another tool's sequences, inbound leads and a CRM named inbound kept apart
        features = [Feature("source", analyze._label(d["key"].split(":", 1)[0], props.get("origin")), None, "record_snapshot")]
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
        if d["id"] in products:  # the linked products, as one value: the product dimension analyze groups by
            features.append(Feature("product", "; ".join(sorted(products[d["id"]])), None, "record_snapshot"))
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
        out.append(Unit(str(d["id"]), d["name"] or str(d["id"]), start or None, decided_at, outcome, features,
                        result == "open", close_known))
    return out, info


def guard(units: list[Unit], kind: str = "deal") -> tuple[list[dict], list[str]]:
    """The fields the leakage guard excludes, each with its reason (rules 1 to 3), and notes.

    Rule 4 (values dated at or after the as-of day) is applied per value by row_at. Rule 5 is applied
    by never building the feature.
    """
    yes, no = WORDS[kind]
    decided = [u for u in units if u.outcome is not None]
    # rule 2 looks at today's record: a deal decided after the as-of day looks open then but already carries
    # its close-time fields
    still_open = [u for u in units if (u.outcome is None if u.open_now is None else u.open_now)]
    closed_now = [u for u in units if u not in still_open]
    names: dict[str, Feature] = {}
    values: dict[str, set[str]] = {}
    for u in units:
        for f in u.features:
            names.setdefault(f.name, f)
            if f.kind == "category":
                values.setdefault(f.name, set()).add(str(f.value).strip().lower())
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
        said = sorted(values.get(name, set()) & OUTCOME_VALUES)
        if f.kind == "category" and said:
            excluded.append({"dimension": name, "rule": 1, "reason": f"it has the value {said[0]}, which a CRM sets once a "
                                                                     f"{kind} is {yes} or {no}"})
            continue
        if f.known_at is not None:
            continue
        closed_with = [u for u in closed_now if any(g.name == name for g in u.features)]
        if still_open and len(closed_with) >= MIN_SEGMENT and not any(any(g.name == name for g in u.features) for u in still_open):
            excluded.append({"dimension": name, "rule": 2, "reason": f"it is filled in on {len(closed_with)} decided {kind}s "
                                                                     f"and on no open {kind}, so it is likely recorded at the end"})
            continue
        having = [u for u in decided if any(g.name == name for g in u.features)]
        sides = {u.outcome for u in having}
        if len(having) >= 3 and len(sides) == 1:
            side = yes if sides.pop() == 1 else no
            excluded.append({"dimension": name, "rule": 3,
                             "reason": f"it is filled in only on {side} {kind}s ({len(having)} of them)"})
    return excluded, notes


LAST_WAIT = 14  # days without a reply after the last email sent before a no
OUTREACH = ("outreach_sent", "outreach_reply", "outreach_opt_out", "outreach_bounce", "reply_sorted", "outreach_draft",
            "person_found")


# A check's answer comes only from a web page, never from any other kind of source record.
CHECK_ANSWER_SQL = (
    "SELECT value FROM fact WHERE object_id=? AND predicate=? AND status != 'rejected' AND created_at < ?"
    " AND source_record_id IN (SELECT id FROM source_record WHERE kind='web_page')"
    " ORDER BY status = 'confirmed' DESC, id DESC LIMIT 1")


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
        answer = con.execute(CHECK_ANSWER_SQL, (account_id, f"check:{check['slug']}", at)).fetchone()
        if answer:
            got[check["slug"]] = {"answer": answer["value"]}
    return checks.fit(current, got)


def prospect_units(con, as_of: str) -> tuple[list[Unit], dict]:
    """Each person emailed from Hunter, as of a day. Yes is a reply sorted interested; no is a reply sorted
    not now or no, an opt-out, or no answer 14 days after the last email sent. A reply sorted out of office,
    or seen only in the thread, is no answer, as outreach's plan.counts takes it; a reply not sorted yet keeps
    the answer open. A bounced address was never reached and is left out."""
    cut = next_day(as_of)
    people: dict[str, dict] = {}
    sorts: dict[str, str] = {}
    for r in con.execute(f"SELECT id, ts, type, payload FROM event WHERE type IN ({','.join('?' * len(OUTREACH))})"
                         " AND ts < ? ORDER BY ts, id", (*OUTREACH, cut)):
        payload = json.loads(r["payload"])
        if r["type"] == "reply_sorted":
            sorts[payload["conversation"]] = payload["sort"]
            continue
        target = str(payload.get("target", ""))
        pid = str(payload.get("prospect") or (target.split(":", 1)[1] if target.startswith("prospect:") else ""))
        if not pid:
            continue
        p = people.setdefault(pid, {"sends": [], "replies": [], "opt_outs": [], "bounced": False, "drafts": [], "founds": []})
        if r["type"] == "outreach_sent":
            p["sends"].append((r["id"], r["ts"]))
        elif r["type"] == "outreach_reply":
            p["replies"].append((r["ts"], payload.get("conversation") or ""))
        elif r["type"] == "outreach_opt_out":
            p["opt_outs"].append(r["ts"])
        elif r["type"] == "outreach_bounce":
            p["bounced"] = True
        elif r["type"] == "outreach_draft" and int(payload.get("step") or 0) == 1:
            p["drafts"].append((r["ts"], payload))
        elif r["type"] == "person_found":
            p["founds"].append((r["ts"], {**payload, "account": target.split(":", 1)[1] if target.startswith("account:") else None}))
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
    info = {"bounced": 0, "waiting": 0, "not_sorted": 0}
    out = []
    for pid, p in sorted(people.items()):
        if not p["sends"]:
            continue
        if p["bounced"]:
            info["bounced"] += 1
            continue
        first, last = p["sends"][0][1], p["sends"][-1][1]
        decisive = []
        unsorted = False
        for ts, conversation in p["replies"]:
            sort = sorts.get(conversation) if conversation else None
            if sort == "interested":
                decisive.append((ts, 1))
            elif sort in ("not now", "no"):
                decisive.append((ts, 0))
            elif conversation and sort is None:
                unsorted = True  # out of office, or seen only in the thread (no conversation), is no answer
        outcome = decided_at = None
        if p["opt_outs"]:  # an opt-out anywhere in the window is a no, whatever came before it
            outcome, decided_at = 0, min(p["opt_outs"])[:10]
        elif decisive:
            ts, outcome = min(decisive)
            decided_at = ts[:10]
        elif unsorted:
            info["not_sorted"] += 1
        else:
            no_by = _add_days(last[:10], LAST_WAIT)
            if no_by <= as_of:
                outcome, decided_at = 0, no_by
            else:
                info["waiting"] += 1
        # only what was logged, by time, before the first email counts
        before = [x for ts, x in p["founds"] if ts <= first]
        found = before[-1] if before else {}
        before = [x for ts, x in p["drafts"] if ts <= first]
        draft = before[-1] if before else {}
        account_id = found.get("account") or draft.get("account")
        account = accounts.get(int(account_id), {}) if str(account_id or "").isdigit() else {}
        # The brain holds no person record for a prospect (outreach logs people only as events), so
        # seniority and department are not features.
        features = []
        for key in ("industry",):
            if account.get(key):
                features.append(Feature(key, str(account[key]), None, "record_snapshot"))
        size = account.get("company_size") or (analyze.size_band(account["employees"])
                                                if isinstance(account.get("employees"), (int, float)) else None)
        if size:
            features.append(Feature("company_size", str(size), None, "record_snapshot"))
        if draft.get("angle"):
            features.append(Feature("angle", str(draft["angle"]), None, "event_time"))
        if found.get("source"):
            features.append(Feature("source", str(found["source"]), None, "event_time"))
        fit = fit_at(con, int(account_id), first) if str(account_id or "").isdigit() else None
        if fit:
            features.append(Feature("fit", fit, None, "event_time"))
        out.append(Unit(pid, f"prospect {pid}", first[:10], decided_at, outcome, features,
                        account=int(account_id) if str(account_id or "").isdigit() else None))
    return out, info


def _add_days(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def units(con, kind: str, as_of: str) -> tuple[list[Unit], dict]:
    """Deals or outreach prospects as of a day, and the counts of those left out."""
    return deal_units(con, as_of) if kind == "deal" else prospect_units(con, as_of)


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
    decision (the latest three), a prospect once, at its first send. A decided deal with no close date
    is seen once, on the day Hunter learned it was decided: how long it was open is not known."""
    end = unit.decided_at or at
    if not unit.close_known:
        return [end]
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
    recent = sorted(train, key=lambda u: (u.decided_at or at, u.id))[-MAX_T2_UNITS:]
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


def trainable(found: list[Unit], at: str) -> list[Unit]:
    """The units decided before `at`: the set every tier is fitted on, and the decided count shown."""
    return [u for u in found if u.outcome is not None and u.decided_at and u.decided_at < at]


def fit_tiers(train: list[Unit], at: str, kind: str = "deal", excluded: frozenset[str] | set[str] = frozenset()) -> Fitted:
    """Fit every tier the counts allow on the units in `train` decided before `at`; any other is left out."""
    train = trainable(train, at)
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
    undated = sum(not u.close_known for u in train)
    if undated:
        # a decided deal with no close date would read as open until today, so it would look old and teach the
        # model that age means its outcome: leave the dated numbers out for every deal rather than invent one
        excluded = set(excluded) | {DAYS_OPEN, RECENT}
        fitted.notes.append(f"{undated} decided {kind}s have no close date, so Hunter cannot tell how long they were "
                            f"open. Days open and the count of recent conversations were left out of every estimate.")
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
    unit_word = fitted.kind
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
            reason = (f"no {seg.dimension} is recorded for this {unit_word}" if value == UNKNOWN else
                      f"its {value} {seg.dimension} group has fewer than {MIN_SEGMENT} decided {fitted.kind}s"
                      if value == OTHER else f"its {seg.dimension} value has fewer than {MIN_SEGMENT} decided {fitted.kind}s")
            out["segment"] = {"dimension": seg.dimension, "value": value, "yes": None, "of": None, "reason": reason}
    if fitted.model:
        out["T2"] = model_interval(fitted.model.fit, _encode(row, fitted.model, fitted))
    out["row"] = row
    return out


def estimate(train: list[Unit], targets: list[Unit], at: str, kind: str = "deal",
             excluded: frozenset[str] | set[str] = frozenset()) -> tuple[Fitted, list[tuple[Unit, dict]]]:
    """Fit on the decided units in `train` and estimate each target as of day `at`."""
    fitted = fit_tiers(train, at, kind, excluded)
    return fitted, [(u, predict_unit(fitted, u, at)) for u in targets]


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
    """Up to ten groups of about equal weight by estimated chance, or the reason there is no table.

    Equal estimates always share a group, so a model that gives few distinct estimates has fewer rows.

    predictions are (estimate, outcome, weight, unit id).
    """
    yes_word, no_word = WORDS[kind]
    outcome_of = {u: y for _, y, _, u in predictions}
    yes = sum(outcome_of.values())
    no = len(outcome_of) - yes
    if yes < CALIBRATION_EACH or no < CALIBRATION_EACH:
        return {"shown": False, "reason": f"A calibration table needs {CALIBRATION_EACH} {yes_word} and {CALIBRATION_EACH} "
                                          f"{no_word} among the scored {kind}s. This history has {yes} {yes_word} and {no} {no_word}."}
    # by estimate, then unit id: sorting whole tuples would put every "no" before every "yes" of one estimate
    ordered = sorted(predictions, key=lambda p: (p[0], p[3]))
    total, before = sum(w for _, _, w, _ in ordered), 0.0
    groups: list[list[tuple[float, int, float, str]]] = [[] for _ in range(10)]
    group, last = 0, None
    for p in ordered:
        if p[0] != last:  # a run of equal estimates stays in one group, so a row never splits a tie by outcome
            group, last = min(9, max(group, int(10 * before / total))), p[0]
        groups[group].append(p)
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
    undated = {u.id for u in units if not u.start or (u.outcome is not None and not (u.decided_at and u.close_known))
               or (u.decided_at and u.decided_at < u.start)}  # a close date before the create date cannot be placed
    result: dict = {"kind": kind, "as_of": as_of, "origins": [], "tiers": {}, "scored_units": 0, "resolved": 0,
                    "unresolved": 0, "undated": len(undated), "notes": []}
    if kind == "deal" and units and not any(u.start for u in units):
        result["notes"].append("No deal has a create date, so the history cannot be replayed.")
        return result
    origins = origins_for([u for u in units if u.id not in undated], as_of)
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
        train = [u for u in units if u.outcome is not None and u.decided_at and u.decided_at < t and u.id not in undated]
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
        for unit_id, preds in sorted(scored.items()):  # by id, so the bootstrap does not depend on query order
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


DROPPED = "When the history was replayed,"  # how the note for a tier that did worse begins


def tier_and_label(fitted: Fitted, bt: dict) -> tuple[str, str, list[str]]:
    """Counts choose the tier; the backtest chooses its label. A tier that did clearly worse drops to the one below."""
    tier, notes = fitted.allowed, []
    while tier in ("T2", "T1"):
        entry = bt["tiers"].get(tier, {})
        interval = entry.get("skill_interval")
        if interval and interval[1] < 0:
            lower = "T1" if tier == "T2" and fitted.segments else "T0"
            notes.append(f"{DROPPED} {TIER_NAMES[tier]}s did worse than your overall rate (Brier skill "
                         f"{entry['skill']}, 90% interval {interval[0]} to {interval[1]}), so Hunter uses {lower}.")
            tier = lower
            continue
        if not interval:
            notes.append(f"{tier}: too few resolved predictions to check." if tier in bt["tiers"] else
                         f"{tier}: this tier did not run at any month of the replay, so it could not be checked.")
        return tier, "backtested" if interval and interval[0] > 0 else "estimate", notes
    return (tier, "base rate", notes) if tier == "T0" else ("none", "insufficient data", notes)


# --- the two tools -------------------------------------------------------------------------------

QUESTION = {"deal": "estimated chance of being won", "prospect": "estimated chance of replying interested"}
ESTIMATE_WORDS = "An estimated chance from this company's own history. It is not a forecast."
SNAPSHOT_NOTE = ("Fields marked record_snapshot have no date. Hunter treats them as known when the {kind} opened, so if "
                 "one is filled in during a {kind}, the replay can look better than live estimates: past months are "
                 "scored with its final value from today's record.")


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
        [u.id, u.outcome, u.start, u.decided_at, u.close_known, sorted(json.dumps([f.name, f.value, f.known_at, f.kind]) for f in u.features)]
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


def _one(fitted: Fitted, unit: Unit, preds: dict, tier: str, label: str, kind: str, tier_notes: list[str] = ()) -> dict:
    """One open unit's estimate, in numbers and in words, with the counts behind it.

    tier_notes are tier_and_label's notes: when a tier dropped to T0 for doing worse, that note is the reason.
    """
    segment = preds.get("segment")
    dropped = [n for n in tier_notes if n.startswith(DROPPED)]
    why = {"T0": "T0: " + (dropped[-1] if dropped else fitted.notes[-1] if fitted.notes else "the overall rate.")}
    used = tier
    if tier == "T1" and segment and segment["of"] is None:
        used, label = "T0", "base rate"
        why["T0"] = f"T0: {segment['reason']}, so Hunter gives your overall rate."
    dimension = segment["dimension"] if segment else ""
    why["T1"] = (f"T1: {dimension} predicted past {kind}s better than the overall rate." if label == "backtested" else
                 f"T1: comparable {kind}s by {dimension}. The replay did not show segment rates clearly better than "
                 "your overall rate.")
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


def _decided(found: list[Unit], kind: str, as_of: str) -> dict:
    """The decided counts, from the same units the tiers are fitted on."""
    yes_word, no_word = WORDS[kind]
    decided = trainable(found, next_day(as_of))
    k = sum(u.outcome for u in decided)
    return {"yes": k, "no": len(decided) - k, "total": len(decided), "yes_word": yes_word, "no_word": no_word}


def _left_out_words(info: dict, kind: str, as_of: str) -> str:
    """The units left out of the counts, and those still open for a reason, in words; empty when there are none."""
    parts = {"deal": [("undated", "with no create date"), ("left_out_no_close_date", "decided with no close date"),
                      ("created_after_as_of", f"created after {as_of}")],
             "prospect": [("bounced", "whose address bounced")]}[kind]
    out = ""
    left = [f"{info[key]} {words}" for key, words in parts if info.get(key)]
    if left:
        out += f" Left out: {', '.join(left[:-1]) + ' and ' + left[-1] if len(left) > 1 else left[0]}."
    if info.get("waiting"):
        out += f" {info['waiting']} more were emailed too recently to count as no reply, so their answer is still open."
    if info.get("not_sorted"):
        out += f" {info['not_sorted']} more have a reply not sorted yet, so their answer is still open."
    return out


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
    decided = _decided(found, kind, as_of)
    result: dict = {
        "kind": kind, "as_of": as_of, "question": QUESTION[kind], "decided": decided,
        "open": sum(u.outcome is None for u in found), "tier_allowed": fitted.allowed, "tier_used": tier, "label": label,
        "excluded": excluded, "skipped": fitted.skipped, "notes": guard_notes + fitted.notes + tier_notes,
        "left_out": info, "already_decided": already, "words": ESTIMATE_WORDS,
    }
    if tier == "none":
        result["said"] = (f"Not enough data yet. {decided['total']} {kind}s have a decided answer: {decided['yes']} "
                          f"{yes_word} and {decided['no']} {no_word}. Hunter needs {MIN_DECIDED} decided before it gives "
                          "an estimated chance.") + _left_out_words(info, kind, as_of)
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
    rows = sorted((_one(fitted, u, pr, tier, label, kind, tier_notes) for u, pr in preds), key=lambda e: (-e["estimate"], e["id"]))
    result["total"] = len(rows)
    result["estimates"] = rows[max(offset, 0):max(offset, 0) + max(limit, 1)]
    if not targets and not wanted:
        result["said"] = f"No open {kind}s to estimate." + _left_out_words(info, kind, as_of)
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
            "decided": _decided(found, kind, as_of), "excluded": excluded, "notes": guard_notes + bt["notes"], "left_out": info,
            "stored_as_event": event_id, "words": ESTIMATE_WORDS}
