import csv
import importlib.util
from pathlib import Path

import pytest
from conftest import BOOKING, CHECKS, TEAM, save_page

from hunter import checks, store

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("trial", ROOT / "scripts" / "trial.py")
trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trial)


def _checked(con, lead):
    checks.save_set(con, CHECKS, "offer", "t")
    con.commit()
    save_page(con, lead, "https://lakeview.example/", BOOKING + " " + TEAM)
    checks.record_answers(con, lead, [
        {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://lakeview.example/"},
        {"slug": "several_dentists", "answer": "yes", "quote": "Dr. Avery and Dr. Brooks see patients", "url": "https://lakeview.example/"},
    ], "t")


@pytest.mark.parametrize("cell, want", [("=HYPERLINK(1)", "'=HYPERLINK(1)"), ("+1", "'+1"), ("-2", "'-2"),
                                         ("@x", "'@x"), ("Lakeview", "Lakeview"), (3, "3")])
def test_a_cell_never_opens_as_a_formula(cell, want):
    assert trial.safe(cell) == want


def test_the_sheet_lists_each_company_with_its_verdict_and_quotes(con, lead, tmp_path):
    _checked(con, lead)
    path = tmp_path / "sheet.csv"
    assert trial.sheet(con, path) == 1
    row = next(csv.DictReader(path.open()))
    assert row["company"] == "Lakeview Dental" and row["hunter_verdict"] == "fits"
    assert "We take appointments by phone only." in row["quotes"] and row["owner_agrees"] == ""


def test_score_counts_wrong_fits_and_unclear_reasons(tmp_path):
    path = tmp_path / "sheet.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=trial.FIELDS)
        writer.writeheader()
        writer.writerow({"hunter_verdict": "fits", "owner_agrees": "no", "reasons": ""})
        writer.writerow({"hunter_verdict": "does not fit", "owner_agrees": "yes", "reasons": ""})
        writer.writerow({"hunter_verdict": "unclear", "owner_agrees": "", "reasons": "couldn't read the website: x"})
    got = trial.score(path)
    assert got["wrong_fits"] == 1 and got["wrong_does_not_fit"] == 0 and got["marked"] == 2
    assert got["unclear_reasons"] == {"couldn't read the website: x": 1} and got["unreadable"] == 1


def test_brain_rechecks_every_quote(con, lead):
    _checked(con, lead)
    got = trial.brain(con)
    assert got["facts_checked"] == 2 and got["quotes_not_found"] == []


def test_the_sheet_is_never_written_inside_the_repository(con, lead):
    with pytest.raises(SystemExit):
        trial.main(["sheet", "--out", str(ROOT / "sheet.csv")])


def test_reasons_are_bucketed_so_free_text_never_reaches_a_count(tmp_path):
    assert trial.bucket(checks.NO_SITE) == "no website of its own"
    assert trial.bucket("couldn't read the website: the site answered status 404") == "couldn't read the website: the site answered status N"
    assert trial.bucket("Hunter could not check this company (KeyError)") == "Hunter could not check this company"
    assert trial.bucket("quote not found on page") == "quote not found on page"
    assert trial.bucket(checks.QUOTE_TOO_SHORT) == checks.QUOTE_TOO_SHORT
    assert trial.bucket(checks.PAGE_NOT_SAVED) == checks.PAGE_NOT_SAVED
    assert trial.bucket("They only mention acme-dental.example in passing") == "Claude found no answer on the website"
    path = tmp_path / "sheet.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=trial.FIELDS)
        writer.writeheader()
        writer.writerow({"hunter_verdict": "unclear", "reasons": "Jo at acme-dental.example said no"})
    assert trial.score(path)["unclear_reasons"] == {"Claude found no answer on the website": 1}


def test_score_reports_fits_nobody_has_marked(tmp_path):
    path = tmp_path / "sheet.csv"
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=trial.FIELDS)
        writer.writeheader()
        writer.writerow({"hunter_verdict": "fits", "owner_agrees": "yes"})
        writer.writerow({"hunter_verdict": "fits", "owner_agrees": ""})
        writer.writerow({"hunter_verdict": "fits", "owner_agrees": "maybe"})
    got = trial.score(path)
    assert got["wrong_fits"] == 0 and got["fits_unmarked"] == 2


def test_timings_sum_claude_calls(con):
    store.log(con, "heartbeat", "hunter", checked=2, claude_calls=3, seconds=4.0)
    store.log(con, "heartbeat", "hunter", checked=1, claude_calls=1, seconds=2.0)
    con.commit()
    assert trial.timings(con)["claude_calls"] == 4


def test_brain_counts_facts_whose_text_expired(con, lead):
    _checked(con, lead)
    con.execute("UPDATE source_record SET text=NULL WHERE kind='web_page'")
    got = trial.brain(con)
    assert got["facts_skipped"] == 2 and got["facts_checked"] == 0
