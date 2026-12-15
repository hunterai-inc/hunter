import hashlib
import importlib
import io
import zipfile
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
    return {name: importlib.import_module(name) for name in ("data", "synthetic", "run")}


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


def test_nothing_is_downloaded_without_a_pinned_checksum(bench):
    with pytest.raises(bench["data"].Refused, match="No SHA-256 is pinned"):
        bench["data"].fetch("https://example.invalid/x.zip", "x.zip", "")


def test_a_download_that_does_not_match_is_refused_and_not_saved(bench):
    data = bench["data"]
    served = io.BytesIO(b"not the dataset")
    opener = lambda request, timeout: served
    with pytest.raises(data.Refused, match="does not match its pinned SHA-256"):
        data.fetch("https://example.invalid/x.zip", "x.zip", hashlib.sha256(b"the dataset").hexdigest(), opener)
    assert not (data.cache() / "x.zip").exists()


def test_a_matching_download_is_cached_and_checked_again_on_each_use(bench):
    data = bench["data"]
    body, calls = b"the dataset", []
    opener = lambda request, timeout: calls.append(request.full_url) or io.BytesIO(body)
    pinned = hashlib.sha256(body).hexdigest()
    path = data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener)
    assert data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener) == path and len(calls) == 1
    path.write_bytes(b"changed on disk")
    with pytest.raises(data.Refused, match="Delete it to download it again"):
        data.fetch("https://example.invalid/x.zip", "x.zip", pinned, opener)


def test_bank_rows_are_read_from_the_nested_zip_and_duration_is_dropped(bench, tmp_path):
    data = bench["data"]
    csv_text = (
        '"age";"job";"marital";"education";"default";"balance";"housing";"loan";"contact";"day";"month";"duration";'
        '"campaign";"pdays";"previous";"poutcome";"y"\n'
        '58;"management";"married";"tertiary";"no";2143;"yes";"no";"unknown";5;"may";261;1;-1;0;"unknown";"no"\n'
        '44;"technician";"single";"secondary";"no";29;"yes";"no";"unknown";30;"dec";151;1;-1;0;"unknown";"yes"\n'
        '33;"entrepreneur";"married";"secondary";"no";2;"yes";"yes";"unknown";4;"jan";76;1;-1;0;"unknown";"no"\n'
    )
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        z.writestr("bank-full.csv", csv_text)
    outer = tmp_path / "bank+marketing.zip"
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("bank.zip", inner.getvalue())
    found = data.bank_units(data.bank_rows(outer))
    assert [(u.start, u.decided_at, u.outcome) for u in found] == [
        ("2008-05-05", "2008-05-05", 0), ("2008-12-30", "2008-12-30", 1), ("2009-01-04", "2009-01-04", 0)]
    assert "duration" not in {f.name for f in found[0].features}
    assert {f.name: f.kind for f in found[0].features}["balance"] == "band"
