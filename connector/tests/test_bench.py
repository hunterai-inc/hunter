import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench" / "checks"))

import run  # noqa: E402
import sites  # noqa: E402


def test_there_are_forty_sites_covering_every_combination_of_answers():
    built = sites.build()
    assert len(built) == 40
    assert len({tuple(sorted(s["truth"].items())) for s in built}) == 8


def test_an_answer_counts_as_right_only_with_its_quote_on_the_page():
    page = [{"url": "https://a.example/", "text": "We take appointments by phone only."}]
    truth = {"phone_only_booking": "yes", "several_dentists": "no", "evening_hours": "no"}
    answers = [
        {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://a.example/"},
        {"slug": "several_dentists", "answer": "no", "quote": "Something that is not there at all.", "url": "https://a.example/"},
        {"slug": "evening_hours", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://a.example/"},
    ]
    assert run.score(truth, answers, page) == {"right": 1, "wrong": 1, "unclear": 1}
    assert run.score(truth, None, page) == {"right": 0, "wrong": 0, "unclear": 3}
