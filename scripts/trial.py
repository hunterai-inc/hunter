"""Tools for the owner's real-data trial. For developers: nothing here is for a Hunter user.

  uv run python scripts/trial.py sheet [--out PATH]   write the review sheet (outside the repository)
  uv run python scripts/trial.py score PATH           count the owner's marks
  uv run python scripts/trial.py brain                recheck every quote and print the counts to compare with the CRM
  uv run python scripts/trial.py timings              heartbeat times

The sheet holds company names, quotes and links: it stays under HUNTER_HOME, never in Git.
Every command prints JSON with counts only.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from hunter import checks, facts, query, store

REPO = Path(__file__).resolve().parents[1]
FIELDS = ["account_id", "company", "website", "hunter_verdict", "reasons", "quotes", "pages", "owner_agrees", "owner_reason"]
# Reasons Hunter's checking has recorded. NO_TEXT is hunter_outreach/fit.py's (a test in outreach/tests keeps them equal); TOO_LONG came from the retired connector and still appears in older records.
NO_TEXT = "There was no readable text on the website"
TOO_LONG = "Hunter could not finish checking this company in time"
CANNOT_READ = "couldn't read the website"
CANNOT_CHECK = "Hunter could not check this company"
NO_ANSWER = "Claude found no answer on the website"
FIXED = {NO_TEXT, TOO_LONG, checks.QUOTE_NOT_FOUND, checks.QUOTE_TOO_SHORT, checks.PAGE_NOT_SAVED, "no usable answer"}


def bucket(reason: str) -> str:
    """A fixed category for an unclear reason, so no free text from Claude or a website reaches a count."""
    if reason == checks.NO_SITE:
        return "no website of its own"
    if reason.startswith(CANNOT_READ + ":"):
        return re.sub(r"\d+", "N", reason)
    if reason.startswith(CANNOT_CHECK):
        return CANNOT_CHECK
    return reason if reason in FIXED else NO_ANSWER


def safe(cell) -> str:
    """A cell a spreadsheet shows as text: one that starts like a formula gets a leading apostrophe."""
    text = str(cell)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def sheet(con, path: Path) -> int:
    """Write one row per lead: Hunter's verdict, why, the quotes and the pages, with empty columns for the owner."""
    leads = checks.rank(con, limit=10**9)["leads"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for lead in leads:
            detail = checks.lead_detail(con, lead["account_id"])
            writer.writerow({k: safe(v) for k, v in {
                "account_id": lead["account_id"], "company": lead["name"] or "", "website": lead["domain"] or "",
                "hunter_verdict": lead["fit"],
                "reasons": " | ".join(sorted({c["reason"] for c in detail["checks"] if c.get("reason")})),
                "quotes": " | ".join(f"{c['slug']}: {c['answer']}: {c['quote']}" for c in detail["checks"] if c.get("quote")),
                "pages": " ".join(p["url"] for p in detail["pages"]),
                "owner_agrees": "", "owner_reason": "",
            }.items()})
    return len(leads)


def _yes(mark: str) -> bool | None:
    mark = mark.strip().lower()
    return True if mark in ("yes", "y", "agree") else False if mark in ("no", "n", "disagree") else None


def score(path: Path) -> dict:
    """Count the owner's marks. A wrong 'fits' is a company Hunter would have let email go to and the owner says should not."""
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    marked = [r for r in rows if _yes(r.get("owner_agrees") or "") is not None]
    wrong = lambda verdict: sum(1 for r in marked if r["hunter_verdict"] == verdict and not _yes(r["owner_agrees"]))
    unclear = Counter(bucket(reason) for r in rows if r["hunter_verdict"] == "unclear"
                      for reason in (r.get("reasons") or "no reason").split(" | "))
    return {
        "companies": len(rows), "marked": len(marked),
        "verdicts": dict(Counter(r["hunter_verdict"] for r in rows)),
        "wrong_fits": wrong("fits"), "wrong_does_not_fit": wrong("does not fit"),
        "fits_unmarked": sum(1 for r in rows if r["hunter_verdict"] == "fits" and _yes(r.get("owner_agrees") or "") is None),
        "unclear_reasons": dict(unclear),
        "unreadable": sum(n for reason, n in unclear.items() if reason.startswith(CANNOT_READ) or reason == "no website of its own"),
    }


def brain(con) -> dict:
    """The counts to compare with the CRM, and every fact's quote checked again against its source."""
    status = query.status(con)
    missing, checked, skipped = [], 0, 0
    for row in con.execute("SELECT f.id, f.quote, s.text FROM fact f JOIN source_record s ON s.id=f.source_record_id"):
        if row["text"] is None:  # a web page whose text expired: nothing to check against
            skipped += 1
            continue
        checked += 1
        if facts.quote_problem(row["quote"], row["text"]):
            missing.append(row["id"])
    return {"deals": status["deals"], "objects": status["objects"], "facts": status["facts"],
            "facts_checked": checked, "facts_skipped": skipped, "quotes_not_found": missing}


def timings(con) -> dict:
    beats = [json.loads(r["payload"]) for r in con.execute("SELECT payload FROM event WHERE type='heartbeat' ORDER BY id")]
    seconds = sorted(b["seconds"] for b in beats)
    return {"heartbeats": len(beats), "companies_checked": sum(b["checked"] for b in beats),
            "claude_calls": sum(b.get("claude_calls", 0) for b in beats),
            "seconds_median": seconds[len(seconds) // 2] if seconds else None, "seconds_max": seconds[-1] if seconds else None}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sheet").add_argument("--out", type=Path)
    commands.add_parser("score").add_argument("path", type=Path)
    commands.add_parser("brain")
    commands.add_parser("timings")
    args = parser.parse_args(argv)
    if args.command == "score":
        print(json.dumps(score(args.path), indent=2))
        return
    if args.command == "sheet":  # refuse before opening anything
        out = (args.out or store.workspace_dir() / "trial" / "review-sheet.csv").resolve()
        if out.is_relative_to(REPO):
            sys.exit("The sheet holds company names and quotes. Write it outside the repository.")
    with closing(store.connect()) as con:
        if args.command == "sheet":
            print(json.dumps({"companies": sheet(con, out), "sheet": str(out)}, indent=2))
        elif args.command == "brain":
            print(json.dumps(brain(con), indent=2))
        else:
            print(json.dumps(timings(con), indent=2))


if __name__ == "__main__":
    main()
