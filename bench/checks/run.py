"""Run the check benchmark against the real Claude Code CLI, the way the connector asks it.

Run by hand, not in CI: it needs Claude Code signed in and uses your plan's usage.
    uv run --project connector python bench/checks/run.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sites  # noqa: E402

from hunter.facts import quote_problem  # noqa: E402
from hunter_sellbird import judge  # noqa: E402

CHECKS = [
    {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?", "role": "must"},
    {"slug": "several_dentists", "question": "Does the practice have more than one dentist?", "role": "must"},
    {"slug": "evening_hours", "question": "Is the practice open in the evening or at weekends?", "role": "nice"},
]
JSON_ONLY = "\n\nRespond ONLY with valid JSON. No markdown, no explanation."


def score(truth: dict, answers: list[dict] | None, pages: list[dict]) -> dict:
    """right: the true answer with its quote on the named page; wrong: the other answer; unclear: anything else."""
    by_url = {p["url"]: p["text"] for p in pages}
    given = {a["slug"]: a for a in answers or []}
    out = {"right": 0, "wrong": 0, "unclear": 0}
    for slug, expected in truth.items():
        a = given.get(slug) or {}
        quoted = a.get("url") in by_url and quote_problem(a.get("quote", ""), by_url[a["url"]], "page") is None
        if a.get("answer") in ("yes", "no") and quoted:
            out["right" if a["answer"] == expected else "wrong"] += 1
        else:
            out["unclear"] += 1
    return out


def ask(prompt: str):
    from sellbird import claude_runtime
    from sellbird.brain import Brain

    command = claude_runtime.build_command(claude_runtime.check_cli())
    with claude_runtime.isolated_cwd() as cwd:
        done = subprocess.run(command, input=prompt + JSON_ONLY, capture_output=True, text=True, cwd=cwd,
                              env=claude_runtime.runtime_env(cwd), timeout=120)
    if done.returncode:
        return None
    return Brain._extract_json(json.loads(done.stdout).get("result", ""))


def main() -> None:
    totals = {"right": 0, "wrong": 0, "unclear": 0}
    for site in sites.build():
        answers = judge.parse(ask(judge.prompt("AI receptionists for dental practices", CHECKS, site["pages"])))
        for key, n in score(site["truth"], answers, site["pages"]).items():
            totals[key] += n
    asked = sum(totals.values())
    print(f"{asked} answers: {totals['right']} right, {totals['wrong']} wrong, {totals['unclear']} unclear")


if __name__ == "__main__":
    main()
