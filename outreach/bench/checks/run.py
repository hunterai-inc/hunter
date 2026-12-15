"""Run the check benchmark against the real Claude Code CLI, the way the connector asks it.

Run by hand, not in CI: it needs Claude Code signed in and uses your plan's usage.
    uv run --project outreach python outreach/bench/checks/run.py

It reaches Sellbird's Claude Code runtime through hunter_outreach.sb, as every outreach module reaches Sellbird.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import judge  # noqa: E402  (the fixed prompt this benchmark grades)
import sites  # noqa: E402

from hunter.facts import quote_problem  # noqa: E402
from hunter_outreach import sb  # noqa: E402

CHECKS = [
    {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must"},
    {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must"},
    {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice"},
]
JSON_ONLY = "\n\nRespond ONLY with valid JSON. No markdown, no explanation."


def _flat(text: str) -> str:
    return " ".join(text.lower().split())


def _supported(answer: dict, pages: list[dict], evidence: dict) -> bool:
    """True when the quote sits on the evidence page and overlaps the line that proves the fact."""
    if answer.get("url") != evidence.get("url"):
        return False
    by_url = {p["url"]: p["text"] for p in pages}
    if evidence.get("url") not in by_url:
        return False
    quote = answer.get("quote", "")
    if quote_problem(quote, by_url[evidence["url"]], "page") is not None:
        return False
    line, flat_quote = _flat(evidence.get("line", "")), _flat(quote)
    return bool(line) and (flat_quote in line or line in flat_quote)


def _grade(expected: str, answer: dict | None, pages: list[dict], evidence: dict) -> str:
    """right: the true answer, supported by its line; wrong: a yes or no that contradicts the truth;
    unclear: no usable yes or no, or a true answer the page does not support."""
    if not answer or answer.get("answer") not in ("yes", "no"):
        return "unclear"
    if answer["answer"] != expected:
        return "wrong"
    return "right" if _supported(answer, pages, evidence) else "unclear"


def score(truth: dict, answers: list[dict] | None, pages: list[dict], evidence: dict) -> dict:
    given = {a["slug"]: a for a in answers or []}
    out = {"right": 0, "wrong": 0, "unclear": 0}
    for slug, expected in truth.items():
        out[_grade(expected, given.get(slug), pages, evidence.get(slug, {}))] += 1
    return out


def ask(prompt: str):
    """The model's reply as parsed JSON, or "failed" when the CLI could not be run or did not reply with JSON."""
    try:
        claude_runtime, extract_json = sb.claude_cli()
        command = claude_runtime.build_command(claude_runtime.check_cli())
        with claude_runtime.isolated_cwd() as cwd:
            done = subprocess.run(command, input=prompt + JSON_ONLY, capture_output=True, text=True, cwd=cwd,
                                  env=claude_runtime.runtime_env(cwd), timeout=120)
        if done.returncode:
            return "failed"
        return extract_json(json.loads(done.stdout).get("result", ""))
    except Exception:  # one bad reply must not end the run
        return "failed"


def main() -> None:
    totals = {"right": 0, "wrong": 0, "unclear": 0, "failed": 0}
    for site in sites.build():
        reply = ask(judge.prompt("AI receptionists for dental practices", CHECKS, site["pages"]))
        if reply == "failed":
            results = {slug: "failed" for slug in site["truth"]}
        else:
            answers = judge.parse(reply)
            given = {a["slug"]: a for a in answers or []}
            results = {slug: _grade(expected, given.get(slug), site["pages"], site["evidence"].get(slug, {}))
                       for slug, expected in site["truth"].items()}
        for result in results.values():
            totals[result] += 1
        print(site["name"] + ": " + ", ".join(f"{slug} {result}" for slug, result in results.items()), flush=True)
    print(f"{sum(totals.values())} answers: {totals['right']} right, {totals['wrong']} wrong, "
          f"{totals['unclear']} unclear, {totals['failed']} failed")


if __name__ == "__main__":
    main()
