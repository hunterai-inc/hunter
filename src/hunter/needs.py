"""Need signals: signs on a company's own website that it has the problem the owner's offer solves.

A need set is a short list of signals, each a question a website can answer: a sign of need worth 1 to 3
points, or a sign that the need may already be met. Claude answers them from the same saved pages as the
fit checks. A finding is kept only with a quote found on a saved page of that company's own site. Need
evidence orders the leads that fit; it never says a company will buy. Nothing here calls a model or the
network.
"""

from __future__ import annotations

import json

from . import checks
from .store import now

MIN_SIGNALS, MAX_SIGNALS = 3, 8
POLARITIES = ("need", "met")
NEED_POINTS = (1, 2, 3)
MIN_TIERS = ("any", "some", "strong")
LEVELS = {"some": "Some need evidence or Strong need evidence", "strong": "Strong need evidence"}
TEXT_LIMITS = {"observable": (10, 200), "why": (10, 200)}


def _text(signal: dict, key: str) -> str:
    return " ".join(str(signal.get(key, "")).split())


def validate(signals: list[dict], min_tier: str = "any") -> dict:
    """A clean copy of a need set, {signals, min_tier}, or a ValueError that says what to fix."""
    if not isinstance(signals, list) or not all(isinstance(s, dict) for s in signals):
        raise ValueError("Give the need signals as a list of objects, each with slug, question, observable, "
                         "polarity, points and why.")
    if not MIN_SIGNALS <= len(signals) <= MAX_SIGNALS:
        raise ValueError(f"A need set has {MIN_SIGNALS} to {MAX_SIGNALS} need signals; this one has {len(signals)}.")
    if min_tier not in MIN_TIERS:
        raise ValueError(f"min_tier must be any, some or strong, not '{min_tier}'.")
    out, seen = [], set()
    for signal in signals:
        slug = str(signal.get("slug", "")).strip()
        question, polarity = _text(signal, "question"), signal.get("polarity")
        points = signal.get("points", 0 if polarity == "met" else None)
        if not checks.SLUG.match(slug):
            raise ValueError(f"'{slug}' is not a usable id: lower-case letters, digits and _, starting with a letter.")
        if slug in seen:
            raise ValueError(f"Two need signals use the id '{slug}'.")
        if len(question) < 10 or not question.endswith("?"):
            raise ValueError(f"Need signal '{slug}' needs a question a website can answer, ending with '?'.")
        if len(question) > checks.MAX_QUESTION:
            raise ValueError(f"Need signal '{slug}' has a question over {checks.MAX_QUESTION} characters.")
        for key, (low, high) in TEXT_LIMITS.items():
            if not low <= len(_text(signal, key)) <= high:
                raise ValueError(f"Need signal '{slug}' needs {key} of {low} to {high} characters.")
        if polarity not in POLARITIES:
            raise ValueError(f"Need signal '{slug}' must have polarity need or met.")
        if polarity == "need" and (type(points) is not int or points not in NEED_POINTS):
            raise ValueError(f"Need signal '{slug}' is a sign of need, so give it points 1, 2 or 3.")
        if polarity == "met" and (type(points) is not int or points != 0):
            raise ValueError(f"Need signal '{slug}' says the need may already be met, so it has 0 points.")
        seen.add(slug)
        out.append({"slug": slug, "question": question, "observable": _text(signal, "observable"),
                    "polarity": polarity, "points": points, "why": _text(signal, "why")})
    if not any(s["polarity"] == "need" for s in out):
        raise ValueError("At least one need signal must be a sign of need, not only a sign that it is met.")
    return {"signals": out, "min_tier": min_tier}


def save_set(con, signals: list[dict], offer: str, actor: str, min_tier: str = "any") -> int:
    """Store a new active need set and return its id. Does not commit."""
    clean = validate(signals, min_tier)
    cur = con.execute(
        "INSERT INTO proposal(kind, title, payload, status, created_at, created_by, decided_at, decided_by)"
        " VALUES ('need_set', ?, ?, 'approved', ?, ?, ?, ?)",
        ((offer or "Need signals")[:200], json.dumps({"offer": offer, **clean}), now(), actor, now(), actor),
    )
    return cur.lastrowid


def active_set(con) -> dict | None:
    row = con.execute(
        "SELECT id, payload FROM proposal WHERE kind='need_set' AND status='approved' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return {"id": row["id"], **json.loads(row["payload"])} if row else None
