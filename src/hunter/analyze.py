"""Counts and pattern finding. All arithmetic; no model is involved.

A goal names the outcome being explained: won, meeting or replied. Only deals where the goal
is decided are compared. Each pattern sets deals that have a value against other deals where
that field is known, using Fisher's exact test, then corrects for the number of comparisons
made (Benjamini-Hochberg). A pattern is a difference in counts, not a cause.
"""

from __future__ import annotations

import json
import re
from math import exp, lgamma

from .facts import kind_of, read_ids
from .store import ontology

MIN_N = 5
MAX_VALUES = 30
OUTCOME_LIKE = re.compile(r"(^|_)(outcome|won|lost|closed?|closed_?(won|lost)|probab\w*|forecast\w*|weighted|projected|lifecycle\w*)(_|$)")  # a column that restates the result is not a pattern
DEAL_SKIP = {"name", "stage", "outcome", "amount", "close_date", "create_date", "replied", "meeting",
             # an outreach result restated, kept on imported deals for the loop and the reports (platforms.py)
             "interested", "bounced", "unsubscribed", "reply_step", "steps_sent", "first_sent"}
ACCOUNT_SKIP = {"name", "domain", "employees", "revenue"}
# goal -> the deal property that decides it, and how to say each side.
GOALS = {
    "won": {"field": "outcome", "yes": "won", "no": "lost", "positive": "won", "negative": "lost"},
    "meeting": {"field": "meeting", "yes": "yes", "no": "no", "positive": "booked a meeting", "negative": "replied without booking"},
    "replied": {"field": "replied", "yes": "yes", "no": "no", "positive": "replied", "negative": "did not reply"},
}
DECIDED = ("won", "lost")
# The interaction kinds whose facts count as buyer evidence. Fixed here, not read from ontology.toml,
# so a user's own ontology file cannot move product docs across.
BUYER_EVIDENCE = frozenset({"conversation", "slack_thread", "feedback"})
# Feedback is buyer evidence, but it is not about a deal's result, so it never reaches won-versus-lost (spec section 9).
WON_LOSS_EVIDENCE = BUYER_EVIDENCE - {"feedback"}


def _goal(goal: str) -> dict:
    if goal not in GOALS:
        raise ValueError(f"'{goal}' is not a goal. Use one of: {', '.join(GOALS)}.")
    return GOALS[goal]


def _result(props: dict, goal: str) -> str | None:
    """won (the goal happened), lost (it did not), open (undecided) or None (the goal does not apply)."""
    spec = GOALS[goal]
    value = props.get(spec["field"])
    if value == spec["yes"]:
        return "won"
    if value == spec["no"]:
        return "lost"
    return "open" if goal == "won" and value in (None, "open") else None


def _band(value: float, edges: tuple, labels: tuple) -> str:
    for edge, label in zip(edges, labels):
        if value < edge:
            return label
    return labels[-1]


def size_band(employees: float) -> str:
    return _band(employees, (11, 51, 201, 1001), ("1-10", "11-50", "51-200", "201-1000", "1001+"))


def amount_band(amount: float) -> str:
    return _band(amount, (10_000, 50_000, 100_000), ("under 10k", "10k-50k", "50k-100k", "100k+"))


def evidence(con) -> tuple[set[int], set[int]]:
    """(interactions, source records) whose facts count in win/loss, patterns and tallies.

    An allow-list: a source record counts only when an interaction of a WON_LOSS_EVIDENCE kind stands behind it,
    or it is a web page (a check's answer). Seller text, an orphaned record and feedback are all out, however
    a fact got attached. Feedback is buyer evidence (BUYER_EVIDENCE) but is never counted against a deal's result.
    """
    interactions, sources = set(), {r["id"] for r in con.execute("SELECT id FROM source_record WHERE kind='web_page'")}
    for r in con.execute("SELECT * FROM object WHERE type='interaction'"):
        if kind_of(r) in WON_LOSS_EVIDENCE:
            interactions.add(r["id"])
            sources.add(json.loads(r["prop_source"]).get("file"))
    return interactions, sources


def deal_products(con) -> dict[int, set]:
    """Each deal's linked product names."""
    products: dict[int, set] = {}
    for r in con.execute("SELECT l.from_id, o.name FROM link l JOIN object o ON o.id=l.to_id WHERE l.type='deal_product'"):
        products.setdefault(r["from_id"], set()).add(r["name"])
    return products


def deals(con, goal: str = "won") -> list[dict]:
    """Every deal with its result for the goal and the dimensions it can be grouped by."""
    _goal(goal)
    read = read_ids(con)
    buyer, counted = evidence(con)
    account_of = {r["from_id"]: r["to_id"] for r in con.execute("SELECT from_id, to_id FROM link WHERE type='deal_account'")}
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
    products = deal_products(con)
    calls_read = {
        r["to_id"] for r in con.execute("SELECT from_id, to_id FROM link WHERE type='interaction_deal'")
        if r["from_id"] in read and r["from_id"] in buyer
    }
    fact_dims: dict[int, dict[str, set]] = {}
    for r in con.execute("SELECT object_id, predicate, value, source_record_id FROM fact WHERE status != 'rejected'"):
        if r["source_record_id"] not in counted:
            continue
        fact_dims.setdefault(r["object_id"], {}).setdefault(r["predicate"], set()).add(r["value"])
    out = []
    for r in con.execute("SELECT id, key, name, props FROM object WHERE type='deal' ORDER BY id"):
        props = json.loads(r["props"])
        dims = {k: {str(v)} for k, v in props.items() if k not in DEAL_SKIP}
        if isinstance(props.get("amount"), (int, float)):
            dims["amount_band"] = {amount_band(props["amount"])}
        account = accounts.get(account_of.get(r["id"]), {})
        for k, v in account.items():
            if k not in ACCOUNT_SKIP:
                dims.setdefault(k, {str(v)})
        if isinstance(account.get("employees"), (int, float)):
            dims.setdefault("company_size", {size_band(account["employees"])})
        if r["id"] in products:
            dims["product"] = products[r["id"]]
        dims.update(fact_dims.get(r["id"], {}))
        out.append({
            "id": r["id"], "name": r["name"], "source": _label(r["key"].split(":", 1)[0], props.get("origin")), "origin": props.get("origin") or "",
            "outcome": _result(props, goal),
            "close_date": props.get("close_date"), "calls_read": r["id"] in calls_read, "dims": dims,
        })
    return out


IMPORTED_ORIGINS = ("outbound", "inbound")


def _label(source: str, origin) -> str:
    """The source a deal is counted under. An imported deal is told apart by its stored origin, never by its source
    name: another tool's sequences are "<tool> (sequences)", so a CRM imported under the same name stays "<name>"."""
    if origin == "outbound":
        return f"{source} (sequences)"
    if origin == "inbound":
        return "inbound"
    return "inbound (CRM)" if source == "inbound" else source


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher's exact test for the table [[a, b], [c, d]]."""
    row1, row2, col1, n = a + b, c + d, a + c, a + b + c + d
    log_comb = lambda total, k: lgamma(total + 1) - lgamma(k + 1) - lgamma(total - k + 1)
    all_tables = log_comb(n, col1)

    def prob(x: int) -> float:  # in logarithms, so thousands of deals stay fast
        return exp(log_comb(row1, x) + log_comb(row2, col1 - x) - all_tables)

    observed = prob(a)
    lo, hi = max(0, col1 - row2), min(row1, col1)
    return min(1.0, sum(p for x in range(lo, hi + 1) if (p := prob(x)) <= observed * (1 + 1e-7)))


def benjamini_hochberg(pvalues: list[float]) -> list[float]:
    """Adjust p-values for the number of comparisons made."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * m, 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, pvalues[i] * m / rank)
        adjusted[i] = running
    return adjusted


def _rate(won: int, lost: int) -> float | None:
    return round(won / (won + lost), 3) if won + lost else None


def _overall(all_deals: list[dict], goal: str) -> dict:
    won = sum(d["outcome"] == "won" for d in all_deals)
    lost = sum(d["outcome"] == "lost" for d in all_deals)
    spec = GOALS[goal]
    return {
        "goal": goal, "positive": spec["positive"], "negative": spec["negative"],
        "won": won, "lost": lost, "open": sum(d["outcome"] == "open" for d in all_deals),
        "closed": won + lost, "win_rate": _rate(won, lost),
        "counted_by_source": counted_by_source(all_deals),
    }


def counted_by_source(all_deals: list[dict]) -> dict[str, int]:
    """How many of the compared deals came from each source, such as hubspot, sellbird, instantly or inbound."""
    out: dict[str, int] = {}
    for deal in all_deals:
        if deal["outcome"] in DECIDED:
            out[deal["source"]] = out.get(deal["source"], 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def from_source(all_deals: list[dict], source: str | None, exclude_origins=()) -> list[dict]:
    """Only the deals from one source, when one is named, and never those whose stored origin is excluded (outbound
    or inbound, the origins of imported history). Imported history is never mixed in silently."""
    if exclude_origins:
        all_deals = [d for d in all_deals if d["origin"] not in set(exclude_origins)]
    if not source:
        return all_deals
    known = sorted({d["source"] for d in all_deals})
    if source not in known:
        raise ValueError(f"No deal came from '{source}'. Sources: {', '.join(known) or 'none yet'}.")
    return [d for d in all_deals if d["source"] == source]


def describe(p: dict, positive: str = "won") -> str:
    """One pattern as a sentence, with both denominators."""
    rest = p["rest_won"] + p["rest_lost"]
    return (
        f"{p['value']} ({p['dimension'].replace('_', ' ')}): {p['won']} of {p['n']} {positive} "
        f"({round(p['win_rate'] * 100)}%), against {p['rest_won']} of {rest} elsewhere ({round(p['rest_win_rate'] * 100)}%)."
    )


def win_loss(con, dimension: str | None = None, min_n: int = MIN_N, goal: str = "won", source: str | None = None,
             exclude_origins=()) -> dict:
    """Counts for a goal, overall or grouped by one dimension. 'won' counts deals where the goal happened."""
    min_n = max(int(min_n), MIN_N)  # it can be raised, never lowered (AGENTS rule 7)
    all_deals = from_source(deals(con, goal), source, exclude_origins)
    result = _overall(all_deals, goal)
    result["dimensions"] = sorted({k for d in all_deals for k in d["dims"]})
    if not dimension:
        return result
    groups: dict[str, dict] = {}
    for deal in all_deals:
        if deal["outcome"] not in DECIDED:
            continue
        for value in deal["dims"].get(dimension, ()):
            group = groups.setdefault(value, {"value": value, "won": 0, "lost": 0, "deals": []})
            group[deal["outcome"]] += 1
            group["deals"].append(deal["name"])
    rows = []
    for group in sorted(groups.values(), key=lambda g: -(g["won"] + g["lost"])):
        n = group["won"] + group["lost"]
        enough = n >= min_n
        rows.append({
            **group, "n": n, "deals": group["deals"][:25],
            "win_rate": _rate(group["won"], group["lost"]) if enough else None,
            "label": "counted" if enough else "insufficient data",
        })
    result.update(dimension=dimension, groups=rows)
    return result


def patterns(con, min_n: int = MIN_N, goal: str = "won", source: str | None = None, exclude_origins=()) -> dict:
    """Every value that separates deals where the goal happened from deals where it did not."""
    min_n = max(int(min_n), MIN_N)  # it can be raised, never lowered: a group under five gets no rate (AGENTS rule 7)
    all_deals = from_source(deals(con, goal), source, exclude_origins)
    spec = GOALS[goal]
    result = _overall(all_deals, goal)
    result.update(tested=0, patterns=[], no_clear_difference=0, insufficient=[], one_sided=[], skipped=[])
    closed = [d for d in all_deals if d["outcome"] in DECIDED]
    if not closed:
        result["note"] = (
            "No closed deals yet, so there is nothing to compare. Import deals that were won or lost."
            if goal == "won"
            else f"Nothing is recorded yet for the goal '{goal}'. It needs outreach results, such as a connected Sellbird."
        )
        return result
    more, less = ("wins more", "wins less") if goal == "won" else ("more often", "less often")
    fact_types = set(ontology()["facts"])
    candidates = []
    for dim in sorted({k for d in closed for k in d["dims"]}):
        having = [d for d in closed if dim in d["dims"]]
        known = [d for d in closed if d["calls_read"] or dim in d["dims"]] if dim in fact_types else having
        values: dict[str, list] = {}
        for deal in having:
            for value in deal["dims"][dim]:
                values.setdefault(value, []).append(deal)
        outcomes = {d["outcome"] for d in having}
        if dim not in fact_types and len(outcomes) == 1 and len(having) >= 3:
            top = sorted(values.items(), key=lambda kv: -len(kv[1]))[:15]
            side = spec["positive"] if outcomes.pop() == "won" else spec["negative"]
            result["one_sided"].append({"dimension": dim, "only_recorded_for": side, "counts": {v: len(ds) for v, ds in top}})
            continue
        if dim not in fact_types and OUTCOME_LIKE.search(dim):
            result["skipped"].append({"dimension": dim, "reason": "it restates whether the deal was won or lost"})
            continue
        if len(values) > MAX_VALUES:
            result["skipped"].append({"dimension": dim, "reason": f"{len(values)} distinct values, more than {MAX_VALUES}"})
            continue
        known_won = sum(d["outcome"] == "won" for d in known)
        known_lost = len(known) - known_won
        for value, with_value in values.items():
            a = sum(d["outcome"] == "won" for d in with_value)
            b = len(with_value) - a
            if a + b < min_n:
                result["insufficient"].append({"dimension": dim, "value": value, "n": a + b})
                continue
            c, d = max(0, known_won - a), max(0, known_lost - b)
            if c + d == 0:
                continue  # every known deal has this value, so there is nothing to compare it with
            candidates.append({
                "dimension": dim, "value": value, "won": a, "lost": b, "n": a + b, "win_rate": _rate(a, b),
                "rest_won": c, "rest_lost": d, "rest_win_rate": _rate(c, d),
                "p_value": fisher_exact(a, b, c, d), "deals": [x["name"] for x in with_value][:25],
            })
    adjusted = benjamini_hochberg([c["p_value"] for c in candidates])
    for candidate, q in zip(candidates, adjusted):
        candidate["q_value"] = round(q, 6)
        candidate["p_value"] = round(candidate["p_value"], 6)
        candidate["direction"] = more if candidate["win_rate"] > candidate["rest_win_rate"] else less
        candidate["label"] = "strong" if q < 0.05 else "preliminary" if candidate["p_value"] < 0.05 else "no clear difference"
    result["tested"] = len(candidates)
    result["patterns"] = sorted((c for c in candidates if c["label"] != "no clear difference"), key=lambda c: c["p_value"])
    result["no_clear_difference"] = len(candidates) - len(result["patterns"])
    result["insufficient"] = sorted(result["insufficient"], key=lambda i: -i["n"])[:40]
    return result


def fact_tallies(con) -> dict[str, list[dict]]:
    """For each fact type: how many won, lost and open deals each value appears in, with the quotes."""
    by_id = {d["id"]: d for d in deals(con)}
    counted = evidence(con)[1] | {r["id"] for r in con.execute("SELECT id FROM source_record WHERE kind='feedback'")}
    out: dict[str, dict[str, dict]] = {}
    seen = set()
    rows = con.execute(
        "SELECT f.predicate, f.value, f.quote, f.object_id, f.source_record_id, s.source_id, s.kind FROM fact f"
        " JOIN source_record s ON s.id = f.source_record_id WHERE f.status != 'rejected' ORDER BY f.id"
    )
    for r in rows:
        if r["source_record_id"] not in counted:
            continue
        deal = None if r["kind"] == "feedback" else by_id.get(r["object_id"])  # feedback never sits under a deal
        outcome = (deal["outcome"] or "open") if deal else "not a deal"
        tally = out.setdefault(r["predicate"], {}).setdefault(
            r["value"], {"value": r["value"], "won": 0, "lost": 0, "open": 0, "not a deal": 0, "quotes": []}
        )
        if (r["predicate"], r["value"], r["object_id"]) not in seen:
            seen.add((r["predicate"], r["value"], r["object_id"]))
            tally[outcome] += 1
        tally["quotes"].append({"quote": r["quote"], "deal": deal["name"] if deal else None, "file": r["source_id"], "outcome": outcome})
    total = lambda t: t["won"] + t["lost"] + t["open"] + t["not a deal"]
    return {kind: sorted(values.values(), key=lambda t: -total(t)) for kind, values in out.items()}
