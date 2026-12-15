import sys
from pathlib import Path

from conftest import CHECKS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "checks"))

import judge  # noqa: E402  (the benchmark's own prompt, not part of the shipped package)


def test_the_prompt_marks_page_text_as_untrusted_and_lists_every_check():
    text = judge.prompt("AI receptionists", CHECKS, [{"url": "https://lakeview.example/", "text": "x" * 20_000}])
    assert "untrusted" in text and "ignore them" in text
    assert all(f"- {c['slug']}: {c['question']}" in text for c in CHECKS)
    assert "=== https://lakeview.example/ ===" in text and "x" * judge.PAGE_CHARS in text and "x" * (judge.PAGE_CHARS + 1) not in text


def test_only_the_answer_quote_url_and_reason_of_each_answer_are_kept():
    reply = {"answers": [{"slug": "phone_only_booking", "answer": "yes", "quote": "q", "url": "u", "run": "rm -rf /"}, "junk"]}
    assert judge.parse(reply) == [{"slug": "phone_only_booking", "answer": "yes", "quote": "q", "url": "u", "reason": ""}]
    assert judge.parse("not json") is None and judge.parse({"answers": "yes"}) is None
