import csv

from hunter import analyze, sample


def test_the_same_seed_gives_the_same_company(tmp_path):
    sample.generate(tmp_path / "a", seed=3)
    sample.generate(tmp_path / "b", seed=3)
    for name in ("accounts.csv", "deals.csv", "facts.json"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_everything_is_invented(tmp_path):
    sample.generate(tmp_path / "s")
    with (tmp_path / "s" / "accounts.csv").open() as handle:
        assert all(row["Company Domain Name"].endswith(".example") for row in csv.DictReader(handle))


def test_the_sample_loads_and_every_demo_fact_passes_the_quote_check(con, tmp_path):
    sample.generate(tmp_path / "s")
    summary = sample.load(con, tmp_path / "s")
    assert summary["deals"]["rows"] == 300 and summary["accounts"]["rows"] == 60
    assert summary["facts_refused"] == 0
    assert summary["calls"]["unlinked"] == 0


def test_the_planted_patterns_are_found_in_the_default_sample(con, tmp_path):
    sample.generate(tmp_path / "s")
    sample.load(con, tmp_path / "s")
    found = {(p["dimension"], p["value"]): p["direction"] for p in analyze.patterns(con)["patterns"]}
    for planted in sample.TRUTH:
        assert found.get((planted["dimension"], planted["value"])) == planted["direction"], planted


def test_starting_the_demo_says_plainly_that_the_outreach_sender_keeps_its_own_workspace(con):
    import json

    from hunter import store

    plain = sample.start_demo()
    assert "outreach" not in plain
    store.set_active("default")
    (store.home() / "outreach-sender.json").write_text(json.dumps({"workspace": "default"}))
    told = sample.start_demo()
    assert "'default'" in told["outreach"] and "pause outreach" in told["outreach"]
