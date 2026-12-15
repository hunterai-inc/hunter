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


class Stop(Exception):
    pass


def test_the_sender_builds_one_gmail_sender_and_rebuilds_it_only_for_a_new_address(con, monkeypatch):
    from conftest import save_settings

    from hunter_outreach import setup

    save_settings(con)
    built, given = [], []

    class Provider:
        def __init__(self, address):
            self.address = address

        def is_configured(self):
            return True

    def build(s, transport=None):
        built.append(s["address"])
        return Provider(s["address"])

    async def cycle(*, gmail=None, **kwargs):
        given.append(gmail)
        return {}

    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            save_settings(con, address="sam@other.example")
        if len(sleeps) == 3:
            raise Stop

    monkeypatch.setattr(setup, "gmail", build)
    monkeypatch.setattr("hunter_outreach.sender.cycle", cycle)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    with pytest.raises(Stop):
        cli.send()
    assert built == ["sam@owner.example", "sam@other.example"]
    assert given[0] is given[1] and given[2] is not given[1] and given[2].address == "sam@other.example"
