"""Wikidata, a free CC0 list of companies with an official website, searched through its public SPARQL endpoint.

Polite by design: one query at a time across the process, the project's user agent (never the
owner's details), a 60 second timeout, at most 5 MB an answer, and one wait when Wikidata asks
for 60 seconds or less. Only checked Q-ids, country codes and whole numbers enter a query.
"""

from __future__ import annotations

import asyncio
import json
import re
import weakref
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx

from hunter import actions, checks

from . import pages, sb

ENDPOINT = "https://query.wikidata.org/sparql"
HEADERS = {"User-Agent": pages.USER_AGENT, "Accept": "application/sparql-results+json"}
TIMEOUT = 60.0
MAX_BYTES = 5_000_000
MAX_WAIT = 60
PAGE = 100
MAX_PAGES = 5
MAX_LABELS = 10
MAX_LABEL_TEXT = 80      # a label from Wikidata is outside text: one line, capped
MAX_DESCRIPTION = 200
MAX_EMPLOYEES = 10_000_000
QID = re.compile(r"^Q[1-9][0-9]*$")
# The label service gives the first of these an item has, else the bare Q-id, which is never shown as a name.
LABEL_LANGUAGES = "en,mul,de,fr,es,it,nl,pt,sv,da,nb,fi,pl,cs,tr,ru,uk,ja,zh,ko,ar,he"
CODE = re.compile(r"^[A-Z]{2}$")
LABEL_TEXT = re.compile(r"^[^\W_](?:[^\W_]| |-){0,59}$")
SKEW = ("Wikidata lists mostly larger, well-known companies. Small firms are often missing. Your own list and the "
        "other providers stay available.")
_locks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


class WikidataError(Exception):
    """Wikidata did not answer usefully. The message says why, in words the owner can read."""


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=HEADERS, timeout=TIMEOUT, follow_redirects=False)


def _lock() -> asyncio.Lock:
    """One query at a time across the process (one lock per event loop, which is the process in practice)."""
    loop = asyncio.get_running_loop()
    if loop not in _locks:
        _locks[loop] = asyncio.Lock()
    return _locks[loop]


def _whole(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def validate_filters(filters) -> dict:
    """A clean copy of a Wikidata segment's filters, or a ValueError naming every problem."""
    filters = filters if isinstance(filters, dict) else {}
    problems = []
    industries = filters.get("industries") if isinstance(filters.get("industries"), list) else []
    clean_industries = []
    for item in industries:
        qid = str((item or {}).get("qid", "")).strip() if isinstance(item, dict) else ""
        label = " ".join(str((item or {}).get("label", "")).split())[:120] if isinstance(item, dict) else ""
        if not QID.match(qid):
            problems.append(f"'{qid}' is not a Wikidata id (Q followed by digits).")
        else:
            clean_industries.append({"qid": qid, "label": label or qid})
    if not 1 <= len(industries) <= 5:
        problems.append("Give 1 to 5 industries, each a Wikidata id found by label search.")
    countries = filters.get("countries") if isinstance(filters.get("countries"), list) else []
    clean_countries = [str(c).strip().upper() for c in countries]
    if not 1 <= len(countries) <= 5 or not all(CODE.match(c) for c in clean_countries):
        problems.append("Give 1 to 5 countries as two-letter ISO codes, like GB or US.")
    band = filters.get("employees")
    clean_band = None
    if band is not None:
        low, high = (_whole(band.get("min")), _whole(band.get("max"))) if isinstance(band, dict) else (None, None)
        if low is None or high is None or not 0 <= low <= high <= MAX_EMPLOYEES:
            problems.append("The employee band is two whole numbers, min and max, the first no larger than the second.")
        else:
            clean_band = {"min": low, "max": high}
    if problems:
        raise ValueError(" ".join(problems))
    return {"industries": clean_industries, "countries": sorted(set(clean_countries)), "employees": clean_band}


def describe(filters: dict) -> str:
    industries = ", ".join(f"{actions.data(i['label'])} ({i['qid']})" for i in filters["industries"])
    band = filters.get("employees")
    size = (f"{band['min']} to {band['max']} employees (companies with no employee count are left out)" if band
            else "any size")
    return f"Wikidata companies in {industries}, in {', '.join(filters['countries'])}, {size}, with an official website"


def _body(f: dict) -> str:
    lines = [
        "VALUES ?industry { " + " ".join(f"wd:{i['qid']}" for i in f["industries"]) + " }",
        "VALUES ?code { " + " ".join(f'"{c}"' for c in f["countries"]) + " }",
        "?item wdt:P452 ?industry ; wdt:P17 ?country ; wdt:P856 ?website .",
        "?country wdt:P297 ?code .",
    ]
    band = f.get("employees")
    if band:
        lines += ["?item wdt:P1128 ?employees .", f"FILTER(?employees >= {band['min']} && ?employees <= {band['max']})"]
    else:
        lines.append("OPTIONAL { ?item wdt:P1128 ?employees }")
    lines.append("FILTER NOT EXISTS { ?item wdt:P576 ?dissolved }")
    return "\n  ".join(lines)


def company_query(filters: dict, offset: int = 0) -> str:
    f = validate_filters(filters)
    return (f"SELECT ?item ?itemLabel ?website ?employees WHERE {{\n  {_body(f)}\n"
            f'  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{LABEL_LANGUAGES}". }}\n'
            f"}} ORDER BY ?item LIMIT {PAGE} OFFSET {int(offset)}")


def count_query(filters: dict) -> str:
    f = validate_filters(filters)
    return f"SELECT (COUNT(DISTINCT ?item) AS ?count) WHERE {{\n  {_body(f)}\n}}"


def label_query(text: str) -> str:
    words = " ".join(str(text or "").split())
    if not LABEL_TEXT.match(words):
        raise ValueError("Search Wikidata with up to 60 letters, digits, spaces and hyphens.")
    return ("SELECT ?item ?itemLabel ?itemDescription WHERE {\n"
            "  SERVICE wikibase:mwapi {\n"
            '    bd:serviceParam wikibase:endpoint "www.wikidata.org"; wikibase:api "EntitySearch";\n'
            f'      mwapi:search "{words}"; mwapi:language "en"; mwapi:limit "{MAX_LABELS}".\n'
            "    ?item wikibase:apiOutputItem mwapi:item.\n"
            "  }\n"
            f'  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{LABEL_LANGUAGES}". }}\n'
            "}")


def _retry_after(value: str | None) -> int | None:
    if not value:
        return None
    if value.strip().isdigit():
        return int(value.strip())
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0, int((when - datetime.now(timezone.utc)).total_seconds()))


async def _once(query: str, web: httpx.AsyncClient) -> tuple[dict | None, int | None, int]:
    """One request: (answer, None, 200), or (None, seconds asked to wait or None, status) when refused."""
    async with web.stream("GET", ENDPOINT, params={"query": query, "format": "json"}, headers=HEADERS) as response:
        if response.status_code in (429, 503):
            return None, _retry_after(response.headers.get("retry-after")), response.status_code
        if response.status_code != 200:
            raise WikidataError(f"Wikidata answered with status {response.status_code}.")
        body = bytearray()
        async for chunk in response.aiter_bytes():
            body += chunk
            if len(body) > MAX_BYTES:
                raise WikidataError("Wikidata's answer was larger than 5 MB, so Hunter stopped reading it.")
    try:
        return json.loads(bytes(body)), None, 200
    except ValueError:
        raise WikidataError("Wikidata's answer could not be read.") from None


async def ask(query: str, web: httpx.AsyncClient, sleep=asyncio.sleep) -> dict:
    """Run one query, alone, with one wait if Wikidata asks for 60 seconds or less. Raises WikidataError."""
    async with _lock():
        for attempt in (1, 2):
            try:
                async with asyncio.timeout(TIMEOUT):
                    answer, wait, status = await _once(query, web)
            except TimeoutError:
                raise WikidataError("Wikidata did not answer within 60 seconds.") from None
            except httpx.HTTPError as error:
                raise WikidataError(f"Wikidata could not be reached ({type(error).__name__}).") from None
            if answer is not None:
                return answer
            if attempt == 1 and wait is not None and wait <= MAX_WAIT:
                await sleep(wait)
                continue
            if wait is None:
                raise WikidataError(f"Wikidata refused the search (status {status}). Try again later.")
            after = (datetime.now(timezone.utc) + timedelta(seconds=wait)).strftime("%H:%M UTC")
            raise WikidataError(f"Wikidata asked Hunter to wait {wait} seconds. Try again after {after}.")
    raise WikidataError("Wikidata refused the search twice. Try again later.")


def _value(row: dict, name: str) -> str:
    binding = row.get(name)
    return str(binding.get("value") or "") if isinstance(binding, dict) else ""


def _rows(answer) -> list[dict]:
    """The answer's rows. Raises WikidataError when the answer is not the shape Wikidata's JSON results have."""
    results = answer.get("results") if isinstance(answer, dict) else None
    rows = results.get("bindings") if isinstance(results, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise WikidataError("Wikidata's answer could not be read.")
    return rows


def _capped(text, limit: int) -> str:
    clean = " ".join("".join(ch if ch.isprintable() else " " for ch in str(text or "")).split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


async def search_labels(text: str, *, http=None, sleep=asyncio.sleep) -> list[dict]:
    """Up to 10 Wikidata items whose label matches, with Q-id, label and description, for the owner to pick from."""
    query = label_query(text)  # refused before any request
    async with (http or client()) as web:
        answer = await ask(query, web, sleep)
    out = []
    for row in _rows(answer)[:MAX_LABELS]:
        qid = _value(row, "item").rsplit("/", 1)[-1]
        if QID.match(qid):
            out.append({"qid": qid, "label": _capped(_value(row, "itemLabel"), MAX_LABEL_TEXT),
                        "description": _capped(_value(row, "itemDescription"), MAX_DESCRIPTION)})
    return out


async def estimate(filters: dict, *, http=None, sleep=asyncio.sleep) -> int | None:
    """Wikidata's own count of matching companies, or None when it gave none in time."""
    query = count_query(filters)
    try:
        async with (http or client()) as web:
            rows = _rows(await ask(query, web, sleep))
        return int(_value(rows[0], "count")) if rows else None
    except (WikidataError, ValueError):
        return None


def _companies(items: dict[str, dict]) -> tuple[list[dict], int]:
    """One company per item, on its first website of its own in sorted order; items with none are skipped."""
    out, skipped = [], 0
    for qid, item in items.items():
        domain = next((d for d in (sb.normalize_domain(w) for w in sorted(item["websites"]))
                       if d and checks.own_site(d)), "")
        if not domain:
            skipped += 1
            continue
        label = _capped(item["label"], 120)
        name = "" if QID.match(label) else label  # no label in any language asked for: the label service gives the id
        out.append({"qid": qid, "name": name or domain, "domain": domain, "employees": item["employees"]})
    return out, skipped


async def search(filters: dict, want: int, *, http=None, sleep=asyncio.sleep) -> dict:
    """Up to `want` companies, 100 rows a page and at most 5 pages. A refusal keeps the pages already read."""
    f = validate_filters(filters)
    items: dict[str, dict] = {}
    read, stopped = 0, ""
    async with (http or client()) as web:
        for page in range(MAX_PAGES):
            try:
                rows = _rows(await ask(company_query(f, page * PAGE), web, sleep))
            except WikidataError as error:
                stopped = str(error)
                break
            except Exception as error:  # anything else also keeps the pages already read
                stopped = f"Hunter could not read Wikidata's answer ({type(error).__name__}: {error})."
                break
            read += 1
            for row in rows:
                qid = _value(row, "item").rsplit("/", 1)[-1]
                if not QID.match(qid):
                    continue
                item = items.setdefault(qid, {"label": _value(row, "itemLabel"), "websites": set(), "employees": None})
                item["websites"].add(_value(row, "website"))
                if _value(row, "employees") and item["employees"] is None:
                    try:
                        item["employees"] = int(float(_value(row, "employees")))
                    except (OverflowError, ValueError):  # "inf", "nan" or not a number: no count
                        pass
            if len(_companies(items)[0]) >= want or len(rows) < PAGE:
                break
    companies, skipped = _companies(items)
    return {"companies": companies[:want], "pages": read, "skipped": skipped, "stopped": stopped}
