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
REJECTED = checks.QUOTE_REJECTED
QUOTE_GONE = "its quote is no longer on a saved page of the company's own site"
CHANGED = "the signal is new or changed since this company was last read"
MET_REJECTED = ("a finding that the need may already be met was rejected, so email waits until this signal is "
                "read again")
SAME = ("question", "observable", "polarity")  # a signal with these unchanged keeps each company's finding
ASKS = ("question", "polarity")  # a signal with these unchanged keeps the findings a person confirmed
CONFIRMED_KEPT = ("A person confirmed another quote for this signal, so that quote is the one kept and shown. Yours, "
                  "in not_used, was not used.")
ALLOWED = {"any": TIERS, "some": ("strong", "some"), "strong": ("strong",)}
NOT_YET = "not checked against these signals yet"
RESULTS_NOTE = ("Each company emailed from Hunter counts once. It is yes as soon as anyone there replied and the "
                "reply was sorted interested. It is no only when everyone emailed there has a decided answer and none "
                "is yes; while anyone there is still open, the company is left out. A person's answer is no when "
                "their reply is sorted not now or no, when they opt out, or 14 days after the last email with no "
                "answer. People who are not linked to a company are left out. By signal, seen is a company whose site "
                "showed it and not seen one whose pages were read for it without showing it; a company not checked "
                "against it is on neither side, and is counted as not checked. Tiers are today's, not those at the "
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
    """Store a new active need set and return its id. Each company's last reading carries over for every signal
    whose question, observable and polarity are unchanged (by slug); a new or changed signal is not checked until
    the company is read again. A signal that is new to this set or asks another question, or has the other polarity,
    also sets aside every finding made for its slug before, a person's confirmed ones too: they answered another
    question. Does not commit."""
    clean = validate(signals, min_tier)
    before = active_set(con)
    cur = con.execute(
        "INSERT INTO proposal(kind, title, payload, status, created_at, created_by, decided_at, decided_by)"
        " VALUES ('need_set', ?, ?, 'approved', ?, ?, ?, ?)",
        ((offer or "Need signals")[:200], json.dumps({"offer": offer, **clean}), now(), actor, now(), actor),
    )
    if before:
        old = {s["slug"] for s in before["signals"]}
        facts.retire_needs(con, [s["slug"] for s in clean["signals"] if s["slug"] not in old]
                           + [s["slug"] for s in asks_again(before, clean["signals"])], cur.lastrowid)
        _carry(con, before, {"id": cur.lastrowid, **clean})
    return cur.lastrowid


def changed(before: dict | None, signals: list[dict]) -> list[dict]:
    """The signals of a new set that each company must be read against again: new, or changed in what they ask."""
    old = {s["slug"]: s for s in (before or {}).get("signals", [])}
    return [s for s in signals if s["slug"] not in old or any(old[s["slug"]][k] != s[k] for k in SAME)]


def asks_again(before: dict | None, signals: list[dict]) -> list[dict]:
    """The signals of a new set that keep their slug but ask another question or have the other polarity: the
    findings made for them, a person's confirmed ones included, answered the old one."""
    old = {s["slug"]: s for s in (before or {}).get("signals", [])}
    return [s for s in signals if s["slug"] in old and any(old[s["slug"]][k] != s[k] for k in ASKS)]


def _carry(con, before: dict, after: dict) -> None:
    """Log each company's last reading against the old set again for the new one, unchanged signals only."""
    fresh = {s["slug"] for s in changed(before, after["signals"])}
    latest: dict[str, dict] = {}
    for row in con.execute("SELECT payload FROM event WHERE type='need_checked' AND json_extract(payload, '$.need_set')=?"
                           " ORDER BY id", (before["id"],)):
        reading = json.loads(row["payload"])
        latest[reading["target"]] = reading
    for target, reading in latest.items():
        results = {s["slug"]: ({"state": "not_checked", "reason": CHANGED} if s["slug"] in fresh else
                               reading["results"].get(s["slug"]) or {"state": "not_checked", "reason": NOT_ANSWERED})
                   for s in after["signals"]}
        log(con, "need_checked", "hunter", target=target, need_set=after["id"], domain=reading.get("domain"),
            results=results, carried_from=before["id"])


def active_set(con) -> dict | None:
    row = con.execute(
        "SELECT id, payload FROM proposal WHERE kind='need_set' AND status='approved' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return {"id": row["id"], **json.loads(row["payload"])} if row else None


# --- findings ------------------------------------------------------------------------


def _finding(con, account_id: int, signal: dict, item: dict, saved: dict, site: str, own: list[str],
             cut: list[str], actor: str) -> dict:
    state = str(item.get("state", "")).strip().lower()
    if state not in GIVEN:
        return {"state": "not_checked", "reason": NO_STATE}
    if state == "not_found":
        if not own:
            return {"state": "not_checked", "reason": NO_PAGES}
        return {"state": "not_found", "pages_read": own, **({"pages_cut": cut} if cut else {})}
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
    # a row the person confirmed on this page stays as it is while its quote is there: report what is stored
    stored = con.execute(
        "SELECT quote FROM fact WHERE object_id=? AND predicate=? AND value=? AND source_record_id=?",
        (account_id, f"need:{signal['slug']}", value, page["page_id"]),
    ).fetchone()
    return {"state": value, "quote": stored["quote"] if stored else quote, "url": page["url"]}


def _log(con, account_id: int, current: dict, results: dict, actor: str, answered: list[str] | None = None) -> None:
    """Log a reading against the need set. `answered` lists the signals this reading answered with a usable finding;
    the others carry their earlier finding, or are not checked."""
    keys = ("state", "pages_read", "pages_cut", "reason")
    kept = {slug: {k: v for k, v in r.items() if k in keys} for slug, r in results.items()}
    log(con, "need_checked", actor, target=f"account:{account_id}", need_set=current["id"],
        domain=checks._domain(con, account_id), results=kept, answered=answered or [])


def given(con, account_id: int, items: list[dict]) -> tuple[dict, dict[str, dict]]:
    """The active need set and the items of one call by slug, or a ValueError that says what to fix. Writes nothing,
    so a caller can check needs before it records anything else."""
    current = active_set(con)
    if not current:
        raise ValueError(NO_SET)
    if not con.execute("SELECT 1 FROM object WHERE id=? AND type='account'", (account_id,)).fetchone():
        raise ValueError(f"No company has id {account_id}.")
    if not isinstance(items, list):
        raise ValueError("Give needs as a list of objects, each with slug and state.")
    by_slug: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug"))
        if slug in by_slug:
            raise ValueError(f"The need signal '{slug}' is given twice. Give each signal once.")
        by_slug[slug] = item
    return current, by_slug


def record(con, account_id: int, items: list[dict], actor: str) -> dict[str, dict]:
    """Store one reading of a company against the active need set, and commit.

    Each item names a signal's slug and a state: evidenced or met with a quote and the page's url, or not_found.
    A quote that is not on a saved page of the company's own site leaves the signal not checked, with the reason.
    Only the signals named are recorded: every other signal keeps its earlier finding (marked kept), or stays not
    checked when it has none. A signal named twice refuses the whole call, before anything is written.
    """
    current, by_slug = given(con, account_id, items)
    site = ingest.norm_domain(checks._domain(con, account_id))
    saved = {checks._url_key(p["url"]): p for p in checks.pages(con, account_id)}
    read = [p for p in saved.values() if p["text"] and checks.on_site(p["url"], site)]
    own = [p["url"] for p in read]
    cut = [p["url"] for p in read if len(p["text"]) > checks.PAGE_TEXT_SHOWN]
    named = [s for s in current["signals"] if s["slug"] in by_slug]
    facts.clear_needs(con, account_id, [s["slug"] for s in named])
    before = (_reading(con, account_id, current) or {}).get("results", {})
    out = {s["slug"]: _finding(con, account_id, s, by_slug[s["slug"]], saved, site, own, cut, actor) for s in named}
    logged = {s["slug"]: out.get(s["slug"]) or before.get(s["slug"]) or {"state": "not_checked", "reason": NOT_ANSWERED}
              for s in current["signals"]}
    _log(con, account_id, current, logged, actor, [slug for slug, r in out.items() if r["state"] != "not_checked"])
    con.commit()
    now_found = findings(con, account_id, current) or {}
    for s in current["signals"]:
        slug = s["slug"]
        if slug not in out:
            out[slug] = {**now_found.get(slug, logged[slug]), "kept": True}
            continue
        yours, shown = str(by_slug[slug].get("quote", "")).strip(), now_found.get(slug) or {}
        mine, kept = facts._flat(yours), facts._flat(shown.get("quote") or "")
        if out[slug]["state"] in GIVEN[:2] and kept and mine not in kept and kept not in mine:
            # a person's confirmed quote is shown first: say so, never drop Claude's own quote without a word
            out[slug] = {"state": shown["state"], "quote": shown["quote"], "url": shown["url"], "not_used": yours,
                         "note": CONFIRMED_KEPT}
    return {s["slug"]: out[s["slug"]] for s in current["signals"]}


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
    """True when there is a need set and this company has no reading against it on its current website, or a
    finding of its reading lost its quote (the page changed or its text expired), or a signal is new or changed
    since it was read, or a "need may already be met" finding was rejected since: then it must be read again."""
    if not current:
        return False
    if _reading(con, account_id, current) is None:
        return True
    return any(f.get("reason") in (QUOTE_GONE, CHANGED, MET_REJECTED) for f in (findings(con, account_id, current) or {}).values())


def _facts(con, account_id: int, slug: str, value: str, site: str) -> tuple[list[dict], bool]:
    """The usable facts for one signal, a person's confirmed ones first, then newest first; and whether any was
    left out because its quote is no longer on its page of the company's own site as saved now."""
    rows = con.execute(
        "SELECT f.id, f.quote, f.status, s.source_id url, s.text FROM fact f JOIN source_record s"
        " ON s.id=f.source_record_id WHERE f.object_id=? AND f.predicate=? AND f.value=? AND f.status != 'rejected'"
        " ORDER BY f.status = 'confirmed' DESC, f.id DESC",
        (account_id, f"need:{slug}", value),
    )
    usable, gone = [], False
    for f in rows:
        if not checks.on_site(f["url"], site):
            continue
        if f["text"] and facts.quote_problem(f["quote"], f["text"]) is None:
            usable.append({k: f[k] for k in ("id", "quote", "status", "url")})
        else:
            gone = True
    return usable, gone


def _rejected_unread(con, account_id: int, slug: str) -> bool:
    """Whether a "need may already be met" finding for this signal was rejected after the company was last read for
    it. Rejecting such a finding never by itself lets email go: the signal must be read again first. A carried
    reading, one that did not name the signal, or one whose answer for it was refused is not a new reading of it."""
    rejected = [r["id"] for r in con.execute(
        "SELECT id FROM fact WHERE object_id=? AND predicate=? AND status='rejected' AND (value='met' OR value LIKE 'met (%')",
        (account_id, f"need:{slug}"))]
    if not rejected:
        return False
    when = con.execute(
        "SELECT MAX(id) n FROM event WHERE type='fact_reviewed' AND json_extract(payload, '$.verdict')='rejected'"
        f" AND json_extract(payload, '$.fact_id') IN ({','.join('?' * len(rejected))})", rejected).fetchone()["n"]
    if when is None:
        return False
    return con.execute(
        "SELECT 1 FROM event e WHERE e.type='need_checked' AND e.id>? AND json_extract(e.payload, '$.target')=?"
        " AND EXISTS (SELECT 1 FROM json_each(e.payload, '$.answered') j WHERE j.value=?) LIMIT 1",
        (when, f"account:{account_id}", slug)).fetchone() is None


def _not_seen(got: dict) -> str:
    """'not seen on N pages', counting only pages shown in full, and saying how many were shown only in part."""
    cut = len(got.get("pages_cut") or [])
    full = len(got.get("pages_read") or []) - cut
    text = f"not seen on {full} page{'' if full == 1 else 's'}"
    if cut:
        text += (f", nor in the first {checks.PAGE_TEXT_SHOWN:,} characters of {cut} longer "
                 f"page{'' if cut == 1 else 's'}")
    return text


def findings(con, account_id: int, current: dict | None) -> dict[str, dict] | None:
    """Each signal's finding for one company, or None when it has not been read against this need set.

    A finding counts only while its quote is still on its page of the company's own site as saved now; otherwise
    the signal is not checked, with the reason. When the latest reading saw a signal, a person's confirmed quote is
    shown first. A person's confirmed "need may already be met" also stands when a later reading misses it, so it
    keeps the company held; a confirmed sign of need never overrides a later reading. When a "need may already be
    met" finding is rejected, that signal is not checked (MET_REJECTED) until the company is read for it again, so
    rejecting never by itself lets email go. Either way it is kept by the
    signal's slug, so it also carries into a later need set that reuses the slug.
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
        if got["state"] in ("evidenced", "met") or kind == "met":
            usable, gone = _facts(con, account_id, slug, kind, site)
            confirmed = next((f for f in usable if f["status"] == "confirmed"), None)
            if got["state"] in ("evidenced", "met"):
                fact = usable[0] if usable else None
                got = ({"state": kind, "quote": fact["quote"], "url": fact["url"], "fact_id": fact["id"]} if fact
                       else {"state": "not_checked", "reason": QUOTE_GONE if gone else REJECTED})
            elif confirmed:  # it only ever holds email
                got = {"state": "met", "quote": confirmed["quote"], "url": confirmed["url"], "fact_id": confirmed["id"]}
        if kind == "met" and got["state"] != "met" and _rejected_unread(con, account_id, slug):
            got = {"state": "not_checked", "reason": MET_REJECTED}
        if got["state"] == "not_found":
            got["shown"] = _not_seen(got)
        out[slug] = got
    return out


# --- score and tier ------------------------------------------------------------------


def tier(evidenced: list[dict], met: bool, coverage: float, need_checked: bool = True) -> str:
    """The first rule that matches: met, strong, some, none, else not checked enough. `evidenced` holds one signal
    per distinct quote (see _distinct)."""
    if met:
        return "met"
    if len(evidenced) >= 2 and any(s["points"] == 3 for s in evidenced):
        return "strong"
    if evidenced:
        return "some"
    return "none" if coverage >= 0.5 and need_checked else "unchecked"


def _distinct(signals: list[dict], got: dict) -> list[dict]:
    """The evidenced signals with one per quote: signals whose quotes share their words count once, with the most
    points among them, so one quote given for two signals cannot make Strong."""
    groups: list[list[dict]] = []
    for s in sorted(signals, key=lambda s: -s["points"]):
        quote = (got.get(s["slug"]) or {}).get("quote")
        group = next((g for g in groups if quote and any(
            (got.get(o["slug"]) or {}).get("quote") and facts.overlaps(quote, got[o["slug"]]["quote"]) for o in g)), None)
        group.append(s) if group else groups.append([s])
    return [g[0] for g in groups]


def score(current: dict | None, got: dict | None) -> dict:
    """One company's need evidence against the active set: its tier, label, counts and coverage."""
    signals = (current or {}).get("signals", [])
    got = got or {}

    def state(signal: dict) -> str:
        return (got.get(signal["slug"]) or {}).get("state", "not_checked")

    evidenced = _distinct([s for s in signals if s["polarity"] == "need" and state(s) == "evidenced"], got)
    met = any(state(s) == "met" for s in signals)
    coverage = sum(state(s) != "not_checked" for s in signals) / len(signals) if signals else 0.0
    need_checked = any(s["polarity"] == "need" and state(s) != "not_checked" for s in signals)
    name = tier(evidenced, met, coverage, need_checked)
    if name != "met" and any((got.get(s["slug"]) or {}).get("reason") == MET_REJECTED for s in signals):
        name = "unchecked"  # a rejected "need may already be met" holds until that signal is read again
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


def held_now(con) -> int:
    """How many companies that fit wait only because of the need level: their email would go at the level any."""
    count = 0
    current = checks.active_set(con)
    if not current:
        return 0
    for lead in checks.leads(con):
        account = lead["account_id"]
        if checks.lead_state(con, account) or checks.fit(current, checks.answers(con, account, current)) != "fits":
            continue
        count += bool(hold_reason(con, account))
    return count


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
    """Interested-reply rates by need tier, and for each signal seen against not seen (only companies read against
    that signal; the others are counted as not checked), for emailed companies whose answer is decided (one outcome per company, see RESULTS_NOTE), with analyze's labels and minimums."""
    current = active_set(con)
    if not current:
        return {"decided": 0, "by_tier": [], "by_signal": [], "note": RESULTS_NOTE}
    units, _ = predict.prospect_units(con, predict.today())
    decided = decided_companies(units)
    got = {a: findings(con, a, current) for a, _ in decided}
    tiers = {a: score(current, got[a])["tier"] for a in got}

    def state(account: int, signal: dict) -> str:
        return ((got[account] or {}).get(signal["slug"]) or {}).get("state") or "not_checked"

    def side(signal: dict) -> dict[str, str]:  # each company's side for this signal
        wanted = "evidenced" if signal["polarity"] == "need" else "met"
        return {a: "seen" if state(a, signal) == wanted else "not seen" if state(a, signal) == "not_found"
                else "not checked" for a, _ in decided}

    by_tier = [_compare(t, LABELS[t], ("this", [r for a, r in decided if tiers[a] == t]),
                        ("the rest", [r for a, r in decided if tiers[a] != t])) for t in TIERS]
    by_signal = []
    for s in current["signals"]:  # not seen is only a company read against the signal that did not show it
        sides = side(s)
        row = _compare(s["slug"], s["question"], ("seen", [r for a, r in decided if sides[a] == "seen"]),
                       ("not seen", [r for a, r in decided if sides[a] == "not seen"]))
        row["not checked"] = sum(v == "not checked" for v in sides.values())
        by_signal.append(row)
    checks._label(by_tier)
    checks._label(by_signal)
    return {"decided": len(decided), "by_tier": by_tier, "by_signal": by_signal, "note": RESULTS_NOTE}
