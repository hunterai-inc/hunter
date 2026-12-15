import importlib
from pathlib import Path

import pytest

from hunter import predict, store

BENCH = Path(__file__).resolve().parents[1] / "bench" / "predict"


@pytest.fixture
def bench(monkeypatch, tmp_path):
    """bench/predict's modules, with downloads made impossible and the cache in a temporary folder."""
    monkeypatch.syspath_prepend(str(BENCH))
    monkeypatch.setenv("HUNTER_BENCH_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))

    def no_network(*args, **kwargs):
        raise AssertionError("a test tried to download")

    monkeypatch.setattr("urllib.request.urlopen", no_network)
    return {name: importlib.import_module(name) for name in ("synthetic", "run")}


def test_the_synthetic_part_runs_offline(bench):
    out = bench["run"].part_one(seeds=1, sizes=(30, 120), timed=False)
    assert set(out["worlds"]) == {"planted_signal", "no_signal"}
    assert out["worlds"]["planted_signal"]["30"]["runs"] == 1 and set(out["false_alarms"]) == {"30", "120"}
    assert out["leak"]["guard_excluded_final_value"] is True


def test_the_true_chance_accounts_for_days_open(bench):
    synthetic = bench["synthetic"]
    assert synthetic.true_chance(0.4, 0, True) == pytest.approx(0.4)
    assert synthetic.true_chance(0.4, 45, True) < 0.4  # won deals close sooner, so a deal still open is less likely won
    assert synthetic.true_chance(0.4, 70, True) == 0.0
    assert synthetic.true_chance(0.27, 50, False) == pytest.approx(0.27)


def test_synthetic_deals_load_into_a_store_as_the_same_units(bench, tmp_path):
    synthetic = bench["synthetic"]
    rows, end = synthetic.deals(0, 40)
    con = store.connect("bench-test")
    synthetic.load(con, rows, tmp_path / "data")
    stored = {u.name: u for u in predict.deal_units(con, end)[0]}
    for unit in synthetic.units(rows):
        twin = stored[unit.name]
        assert (twin.outcome, twin.start, twin.decided_at) == (unit.outcome, unit.start, unit.decided_at)
        assert predict.row_at(twin, end).get("competitor") == predict.row_at(unit, end).get("competitor")
    con.close()
