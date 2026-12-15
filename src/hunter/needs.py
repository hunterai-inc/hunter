"""Need signals: signs on a company's own website that it has the problem the owner's offer solves.

A need set is a short list of signals, each a question a website can answer: a sign of need worth 1 to 3
points, or a sign that the need may already be met. Claude answers them from the same saved pages as the
fit checks. A finding is kept only with a quote found on a saved page of that company's own site. Need
evidence orders the leads that fit; it never says a company will buy. Nothing here calls a model or the
network.
"""

from __future__ import annotations

import json

from . import analyze, checks, facts, ingest, predict
from .store import log, now

MIN_SIGNALS, MAX_SIGNALS = 3, 8
POLARITIES = ("need", "met")
NEED_POINTS = (1, 2, 3)
MIN_TIERS = ("any", "some", "strong")
LEVELS = {"some": "Some need evidence or Strong need evidence", "strong": "Strong need evidence"}
TEXT_LIMITS = {"observable": (10, 200), "why": (10, 200)}
GIVEN = ("evidenced", "met", "not_found")
TIERS = ("strong", "some", "none", "unchecked", "met")  # the order leads take within one fit
LABELS = {"strong": "Strong need evidence", "some": "Some need evidence", "none": "No need evidence found",
          "unchecked": "Not checked enough", "met": "Need may already be met"}
NO_SET = "There are no need signals yet. Save them first with hunter_preview_action save_needs."
NOT_ANSWERED = "not answered"
NO_STATE = "no usable state: give evidenced, met or not_found"
MET_FOR_NEED = "this signal is a sign of need: answer evidenced or not_found, not met"
NO_PAGES = "no page of this company's own site is saved"
OFF_SITE = "page not on this company's own site"
REJECTED = "its quote was rejected"
ALLOWED = {"any": TIERS, "some": ("strong", "some"), "strong": ("strong",)}
NOT_YET = "not checked against these signals yet"
RESULTS_NOTE = ("Each company emailed from Hunter counts once. It is yes as soon as anyone there replied and the "
                "reply was sorted interested. It is no only when everyone emailed there has a decided answer and none "
                "is yes; while anyone there is still open, the company is left out. A person's answer is no when "
                "their reply is sorted not now or no, when they opt out, or 14 days after the last email with no "
                "answer. People who are not linked to a company are left out. Tiers are today's, not those at the "
                "time of sending. A difference in reply rates is not a cause.")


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


# --- findings ------------------------------------------------------------------------


def _finding(con, account_id: int, signal: dict, item: dict | None, saved: dict, site: str, own: list[str],
             actor: str) -> dict:
    if item is None:
        return {"state": "not_checked", "reason": NOT_ANSWERED}
    state = str(item.get("state", "")).strip().lower()
    if state not in GIVEN:
        return {"state": "not_checked", "reason": NO_STATE}
    if state == "not_found":
        return {"state": "not_found", "pages_read": own} if own else {"state": "not_checked", "reason": NO_PAGES}
    if state == "met" and signal["polarity"] == "need":
        return {"state": "not_checked", "reason": MET_FOR_NEED}
    value = "met" if signal["polarity"] == "met" else "evidenced"  # evidence of a met signal says it is met
    quote, url = str(item.get("quote", "")).strip(), str(item.get("url", ""))
    page = saved.get(checks._url_key(url))
    if not page:
        return {"state": "not_checked", "reason": checks.PAGE_NOT_SAVED}
    if not checks.on_site(page["url"], site):
        return {"state": "not_checked", "reason": OFF_SITE}
    problem = facts.record_need(con, account_id, signal["slug"], value, quote, page["page_id"], actor)
    if problem:
        return {"state": "not_checked", "reason": checks._refusal(problem)}
    # a row the person reviewed on this page stays as it is, whatever the new quote: report what is stored
    stored = con.execute(
        "SELECT quote, status FROM fact WHERE object_id=? AND predicate=? AND value=? AND source_record_id=?",
        (account_id, f"need:{signal['slug']}", value, page["page_id"]),
    ).fetchone()
    if stored and stored["status"] == "rejected":
        return {"state": "not_checked", "reason": REJECTED}
    return {"state": value, "quote": stored["quote"] if stored else quote, "url": page["url"]}


def _log(con, account_id: int, current: dict, results: dict, actor: str) -> None:
    kept = {slug: {k: v for k, v in r.items() if k in ("state", "pages_read", "reason")} for slug, r in results.items()}
    log(con, "need_checked", actor, target=f"account:{account_id}", need_set=current["id"],
        domain=checks._domain(con, account_id), results=kept)


def record(con, account_id: int, given: list[dict], actor: str) -> dict[str, dict]:
    """Store one reading of a company against the active need set, and commit.

    Each item names a signal's slug and a state: evidenced or met with a quote and the page's url, or not_found.
    A quote that is not on a saved page of the company's own site leaves the signal not checked, with the reason.
    A signal with no item is not checked. The previous reading's findings are cleared first.
    """
    current = active_set(con)
    if not current:
        raise ValueError(NO_SET)
    if not con.execute("SELECT 1 FROM object WHERE id=? AND type='account'", (account_id,)).fetchone():
        raise ValueError(f"No company has id {account_id}.")
    if not isinstance(given, list):
        raise ValueError("Give needs as a list of objects, each with slug and state.")
    site = ingest.norm_domain(checks._domain(con, account_id))
    saved = {checks._url_key(p["url"]): p for p in checks.pages(con, account_id)}
    own = [p["url"] for p in saved.values() if p["text"] and checks.on_site(p["url"], site)]
    by_slug = {str(item.get("slug")): item for item in given if isinstance(item, dict)}
    facts.clear_needs(con, account_id)
    out = {s["slug"]: _finding(con, account_id, s, by_slug.get(s["slug"]), saved, site, own, actor)
           for s in current["signals"]}
    _log(con, account_id, current, out, actor)
    con.commit()
    return out


def record_unread(con, account_id: int, reason: str, actor: str = "hunter") -> None:
    """A company whose site gave nothing to read: every signal not checked, with the reason. Commits."""
    current = active_set(con)
    if not current:
        return
    facts.clear_needs(con, account_id)
    _log(con, account_id, current, {s["slug"]: {"state": "not_checked", "reason": reason} for s in current["signals"]},
         actor)
    con.commit()


def _reading(con, account_id: int, current: dict) -> dict | None:
    """The latest reading against this need set, or None. A reading of another website does not count."""
    row = con.execute(
        "SELECT payload FROM event WHERE type='need_checked' AND json_extract(payload, '$.target')=?"
        " AND json_extract(payload, '$.need_set')=? ORDER BY id DESC LIMIT 1",
        (f"account:{account_id}", current["id"]),
    ).fetchone()
    if not row:
        return None
    reading = json.loads(row["payload"])
    return reading if reading.get("domain") == checks._domain(con, account_id) else None


def missing(con, account_id: int, current: dict | None) -> bool:
    """True when there is a need set and this company has no reading against it on its current website."""
    return bool(current) and _reading(con, account_id, current) is None


def _fact(con, account_id: int, slug: str, value: str, site: str, confirmed_only: bool) -> dict | None:
    """The newest usable fact for one signal on this company's own current site, a person's confirmed one first."""
    rows = con.execute(
        "SELECT f.id, f.quote, f.status, s.source_id url FROM fact f JOIN source_record s ON s.id=f.source_record_id"
        " WHERE f.object_id=? AND f.predicate=? AND f.value=? AND f.status != 'rejected'"
        " ORDER BY f.status = 'confirmed' DESC, f.id DESC",
        (account_id, f"need:{slug}", value),
    )
    return next((dict(f) for f in rows if checks.on_site(f["url"], site)
                 and (f["status"] == "confirmed" or not confirmed_only)), None)


def findings(con, account_id: int, current: dict | None) -> dict[str, dict] | None:
    """Each signal's finding for one company, or None when it has not been read against this need set.

    A person's confirmed finding beats a newer reading by the model, as a confirmed check answer does: a confirmed
    quote on a saved page of the company's own current site, of the signal's kind (met for a met signal, evidenced
    for a sign of need), stands whatever the latest reading says. It is kept by the signal's slug, so it also
    carries into a later need set that reuses the slug.
    """
    if not current:
        return None
    reading = _reading(con, account_id, current)
    if reading is None:
        return None
    site = ingest.norm_domain(checks._domain(con, account_id))
    out = {}
    for signal in current["signals"]:
        slug = signal["slug"]
        kind = "met" if signal["polarity"] == "met" else "evidenced"
        got = dict(reading["results"].get(slug) or {"state": "not_checked", "reason": NOT_ANSWERED})
        confirmed = _fact(con, account_id, slug, kind, site, confirmed_only=True)
        if confirmed or got["state"] in ("evidenced", "met"):
            fact = confirmed or _fact(con, account_id, slug, got["state"], site, confirmed_only=False)
            got = ({"state": kind if confirmed else got["state"], "quote": fact["quote"], "url": fact["url"],
                    "fact_id": fact["id"]} if fact else {"state": "not_checked", "reason": REJECTED})
        elif got["state"] == "not_found":
            n = len(got.get("pages_read") or [])
            got["shown"] = f"not seen on {n} page{'' if n == 1 else 's'}"
        out[slug] = got
    return out


# --- score and tier ------------------------------------------------------------------


def tier(evidenced: list[dict], met: bool, coverage: float) -> str:
    """The first rule that matches: met, strong, some, none, else not checked enough."""
    if met:
        return "met"
    if len(evidenced) >= 2 and any(s["points"] == 3 for s in evidenced):
        return "strong"
    if evidenced:
        return "some"
    return "none" if coverage >= 0.5 else "unchecked"


def score(current: dict | None, got: dict | None) -> dict:
    """One company's need evidence against the active set: its tier, label, counts and coverage."""
    signals = (current or {}).get("signals", [])

    def state(signal: dict) -> str:
        return ((got or {}).get(signal["slug"]) or {}).get("state", "not_checked")

    evidenced = [s for s in signals if s["polarity"] == "need" and state(s) == "evidenced"]
    met = any(state(s) == "met" for s in signals)
    coverage = sum(state(s) != "not_checked" for s in signals) / len(signals) if signals else 0.0
    name = tier(evidenced, met, coverage)
    return {"tier": name, "label": LABELS[name], "evidenced_count": len(evidenced),
            "need_points": sum(s["points"] for s in evidenced), "coverage": round(coverage, 2), "met": met}


def for_account(con, account_id: int, current: dict | None) -> dict:
    return score(current, findings(con, account_id, current))


def detail(current: dict | None, got: dict | None) -> list[dict]:
    """Each signal of the active set with its finding, for one company's page."""
    return [{**s, **((got or {}).get(s["slug"]) or {"state": "not_checked", "reason": NOT_YET})}
            for s in (current or {}).get("signals", [])]


def hold_reason(con, account_id: int) -> str:
    """Why a company that fits waits for need evidence, or '' when the owner's level lets its email go."""
    current = active_set(con)
    level = (current or {}).get("min_tier", "any")
    if level == "any":
        return ""
    got = for_account(con, account_id, current)
    return "" if got["tier"] in ALLOWED[level] else f"Need evidence below the level you chose ({got['label']})"


# --- results -------------------------------------------------------------------------


def _side(group: list[bool]) -> dict:
    n = len(group)
    return {"decided": n, "interested": sum(group), "rate": round(sum(group) / n, 3) if n >= analyze.MIN_N else None}


def _compare(key: str, title: str, first: tuple, second: tuple) -> dict:
    (a_name, a), (b_name, b) = first, second
    out = {"key": key, "title": title, a_name: _side(a), b_name: _side(b), "p_value": None,
           "label": "insufficient data"}
    if len(a) >= analyze.MIN_N and len(b) >= analyze.MIN_N:
        x, y = sum(a), sum(b)
        out["p_value"] = round(analyze.fisher_exact(x, len(a) - x, y, len(b) - y), 6)
    return out


def decided_companies(units) -> list[tuple[int, bool]]:
    """One outcome per company from its people's answers (checks.by_company): yes as soon as anyone there replied
    interested; no only when everyone emailed there is decided and none said yes. A company with an answer still
    open and no yes is not decided yet and is left out, as are people with no company."""
    return checks.by_company((u.account, None if u.outcome is None else u.outcome == 1) for u in units
                             if u.account is not None)


def results(con) -> dict:
    """Interested-reply rates by need tier, and for each signal seen against not seen, for emailed companies whose
    answer is decided (one outcome per company, see RESULTS_NOTE), with analyze's labels and minimums."""
    current = active_set(con)
    if not current:
        return {"decided": 0, "by_tier": [], "by_signal": [], "note": RESULTS_NOTE}
    units, _ = predict.prospect_units(con, predict.today())
    decided = decided_companies(units)
    got = {a: findings(con, a, current) for a, _ in decided}
    tiers = {a: score(current, got[a])["tier"] for a in got}

    def seen(account: int, signal: dict) -> bool:
        wanted = "evidenced" if signal["polarity"] == "need" else "met"
        return ((got[account] or {}).get(signal["slug"]) or {}).get("state") == wanted

    by_tier = [_compare(t, LABELS[t], ("this", [r for a, r in decided if tiers[a] == t]),
                        ("the rest", [r for a, r in decided if tiers[a] != t])) for t in TIERS]
    by_signal = [_compare(s["slug"], s["question"], ("seen", [r for a, r in decided if seen(a, s)]),
                          ("not seen", [r for a, r in decided if not seen(a, s)])) for s in current["signals"]]
    checks._label(by_tier)
    checks._label(by_signal)
    return {"decided": len(decided), "by_tier": by_tier, "by_signal": by_signal, "note": RESULTS_NOTE}
