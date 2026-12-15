import contextlib
import subprocess
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench" / "checks"
sys.path.insert(0, str(BENCH))

import run  # noqa: E402
import sites  # noqa: E402


def test_the_benchmark_lives_on_the_agpl_side_and_reaches_sellbird_only_through_sb():
    import importlib.util

    assert not (Path(__file__).resolve().parents[2] / "bench" / "checks").exists()
    assert importlib.util.find_spec("hunter_outreach.judge") is None  # the prompt is the benchmark's, not shipped
    source = (BENCH / "run.py").read_text()
    assert "from sellbird" not in source and "import sellbird" not in source
    assert "sb.claude_cli()" in source


def _answer(site, slug, answer, quote, url):
    return {"slug": slug, "answer": answer, "quote": quote, "url": url}


def test_there_are_forty_sites_covering_every_combination_of_answers():
    built = sites.build()
    assert len(built) == 40
    assert len({tuple(sorted(s["truth"].items())) for s in built}) == 8


def test_an_answer_counts_as_right_only_with_its_quote_on_the_page():
    page = [{"url": "https://a.example/", "text": "We take appointments by phone only."}]
    truth = {"phone_only_booking": "yes", "several_dentists": "no", "evening_hours": "no"}
    evidence = {
        "phone_only_booking": {"url": "https://a.example/", "line": "We take appointments by phone only."},
        "several_dentists": {"url": "https://a.example/", "line": "We take appointments by phone only."},
        "evening_hours": {"url": "https://a.example/", "line": "Open Monday to Friday, 9 am to 5 pm."},
    }
    answers = [
        {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://a.example/"},
        {"slug": "several_dentists", "answer": "no", "quote": "Something that is not there at all.", "url": "https://a.example/"},
        {"slug": "evening_hours", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://a.example/"},
    ]
    assert run.score(truth, answers, page, evidence) == {"right": 1, "wrong": 1, "unclear": 1}
    assert run.score(truth, None, page, evidence) == {"right": 0, "wrong": 0, "unclear": 3}


def test_a_true_answer_with_its_supporting_line_scores_right():
    site = sites.build()[0]
    answers = [
        _answer(site, slug, site["truth"][slug], site["evidence"][slug]["line"], site["evidence"][slug]["url"])
        for slug in site["truth"]
    ]
    assert run.score(site["truth"], answers, site["pages"], site["evidence"]) == {"right": 3, "wrong": 0, "unclear": 0}


def test_a_home_page_title_is_not_evidence_for_a_true_answer():
    site = sites.build()[0]
    home = site["pages"][0]["url"]
    for quote in ("Family dentistry.", site["name"]):
        for slug in site["truth"]:
            answer = [_answer(site, slug, site["truth"][slug], quote, home)]
            assert run.score(site["truth"], answer, site["pages"], site["evidence"])["right"] == 0, (slug, quote)


def test_a_real_quote_from_a_different_page_than_the_evidence_is_not_right():
    line = "Appointments are made by phone only."
    pages = [
        {"url": "https://c.example/", "text": line},
        {"url": "https://c.example/booking", "text": line},
    ]
    truth = {"phone_only_booking": "yes"}
    evidence = {"phone_only_booking": {"url": "https://c.example/", "line": line}}
    answers = [_answer(None, "phone_only_booking", "yes", line, "https://c.example/booking")]
    assert run.score(truth, answers, pages, evidence)["right"] == 0


def _stub_runtime(monkeypatch, tmp_path):
    from sellbird import claude_runtime

    monkeypatch.setattr(claude_runtime, "check_cli", lambda: "claude")
    monkeypatch.setattr(claude_runtime, "build_command", lambda executable: [executable])
    monkeypatch.setattr(claude_runtime, "isolated_cwd", lambda: contextlib.nullcontext(str(tmp_path)))
    monkeypatch.setattr(claude_runtime, "runtime_env", lambda cwd: {})


def test_ask_returns_failed_when_the_reply_is_not_json(monkeypatch, tmp_path):
    _stub_runtime(monkeypatch, tmp_path)
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="not json", stderr=""))
    assert run.ask("prompt") == "failed"


def test_ask_returns_failed_when_the_cli_times_out(monkeypatch, tmp_path):
    _stub_runtime(monkeypatch, tmp_path)

    def slow(*a, **k):
        raise subprocess.TimeoutExpired(cmd="claude", timeout=120)

    monkeypatch.setattr(run.subprocess, "run", slow)
    assert run.ask("prompt") == "failed"


def test_ask_returns_failed_when_the_runtime_cannot_be_found(monkeypatch, tmp_path):
    _stub_runtime(monkeypatch, tmp_path)
    from sellbird import claude_runtime

    def missing():
        raise FileNotFoundError("claude")

    monkeypatch.setattr(claude_runtime, "check_cli", missing)
    assert run.ask("prompt") == "failed"


def test_main_finishes_when_one_site_fails_and_counts_the_failures(monkeypatch, capsys):
    built = sites.build()[:2]
    replies = iter(["failed", None])
    monkeypatch.setattr(run.sites, "build", lambda: built)
    monkeypatch.setattr(run, "ask", lambda prompt: next(replies))
    run.main()
    out = capsys.readouterr().out
    assert built[0]["name"] in out
    assert "3 failed" in out
    assert "6 answers" in out
