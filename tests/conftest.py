import csv

import pytest

from hunter import store


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    connection = store.connect()
    yield connection
    connection.close()


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


from hunter import ingest

DEALS = [
    {"Record ID": "1", "Deal Name": "Acme expansion", "Deal Stage": "Closed Won", "Amount": "$12,000.00",
     "Close Date": "10/12/2026", "Associated Company": "Acme Inc.", "Company Domain": "https://www.acme.example/pricing", "Segment": "mid"},
    {"Record ID": "2", "Deal Name": "Bolt pilot", "Deal Stage": "Closed Lost", "Amount": "8000",
     "Close Date": "2026-09-01", "Associated Company": "Bolt", "Company Domain": "", "Segment": "small"},
    {"Record ID": "3", "Deal Name": "Cedar new", "Deal Stage": "Proposal", "Amount": "",
     "Close Date": "", "Associated Company": "Cedar LLC", "Company Domain": "cedar.example", "Segment": "mid"},
]
COMPLEX = "Honestly, the implementation looks complex for a team our size."


@pytest.fixture
def world(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "a.md").write_text(
        f"deal: Acme expansion\ndate: 2026-10-01\ntype: call\n\nRep: What worries you?\nBuyer: {COMPLEX}\n"
        "Buyer: We want quotes out the same day.\n"
    )
    (calls / "b.txt").write_text("Buyer: we only spoke briefly about timing.\n")
    ingest.import_conversations(con, calls)
    return con
