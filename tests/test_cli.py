import json

import pytest

from hunter import cli, store


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)


def test_try_builds_the_sample_and_writes_the_report(capsys):
    assert cli.main(["try", "--no-open"]) == 0
    out = capsys.readouterr().out
    assert "300 deals" in out and "win-loss-" in out
    assert list((store.workspace_dir("try") / "reports").glob("*.html"))


def test_running_try_twice_does_not_duplicate_anything(capsys):
    cli.main(["try", "--no-open"])
    cli.main(["try", "--no-open"])
    con = store.connect("try")
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='deal'").fetchone()[0] == 300
    facts_once = con.execute("SELECT COUNT(*) FROM (SELECT DISTINCT object_id, predicate, value, source_record_id FROM fact)").fetchone()[0]
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == facts_once


def test_status_prints_json_for_the_chosen_workspace(capsys):
    cli.main(["try", "--no-open"])
    capsys.readouterr()
    assert cli.main(["--workspace", "try", "status"]) == 0
    assert json.loads(capsys.readouterr().out)["objects"]["deal"] == 300


def test_a_missing_path_is_an_error_not_a_traceback(capsys):
    assert cli.main(["import", "/no/such/place"]) == 1
    assert capsys.readouterr().err.startswith("hunter: Nothing found at")


def test_a_person_can_reject_a_fact(capsys):
    cli.main(["try", "--no-open"])
    assert cli.main(["--workspace", "try", "fact", "reject", "1"]) == 0
    assert store.connect("try").execute("SELECT status FROM fact WHERE id=1").fetchone()["status"] == "rejected"
    assert cli.main(["--workspace", "try", "fact", "reject", "999999"]) == 1
