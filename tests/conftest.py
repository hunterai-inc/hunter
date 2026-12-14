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
