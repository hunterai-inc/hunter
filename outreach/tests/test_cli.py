import json

import pytest

from hunter_outreach import cli


def test_a_second_sender_cannot_start_while_one_runs(con):
    first = cli.lock()
    assert first is not None
    assert cli.lock() is None
    first.close()
    again = cli.lock()
    assert again is not None
    again.close()


def test_a_second_sender_exits_without_running_a_cycle(con, monkeypatch, capsys):
    held = cli.lock()
    ran = []

    async def cycle(**kwargs):
        ran.append(1)
        return {}

    monkeypatch.setattr("hunter_outreach.sender.cycle", cycle)
    assert cli.send(once=True) == 0
    assert ran == [] and "already running" in capsys.readouterr().err
    held.close()


def test_one_cycle_runs_and_prints_its_counts(con, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["send", "--once"])
    assert stopped.value.code == 0
    assert json.loads(capsys.readouterr().out.strip()) == {"skipped": "Outreach is not set up"}
