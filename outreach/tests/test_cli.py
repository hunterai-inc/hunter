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


def test_the_sender_rebuilds_its_mailbox_when_the_mailbox_record_or_sign_in_app_changes(con):
    import json as _json

    from conftest import save_settings

    from hunter_outreach import mailbox

    servers = {"smtp_host": "smtp.mail.example", "smtp_port": 587, "imap_host": "imap.mail.example", "imap_port": 993}

    async def ok(box):
        return True, "fine"

    mailbox.connect_password(con, "sam@owner.example", "pw-1", servers, test=ok)
    save_settings(con)
    first, key = cli._gmail(None, None)
    assert first.smtp_pass == "pw-1"
    assert cli._gmail(first, key)[0] is first  # nothing changed: the same sender, with its place in the inbox
    mailbox.connect_password(con, "sam@owner.example", "pw-2", servers, test=ok)  # the app password was changed
    second, key = cli._gmail(first, key)
    assert second is not first and second.smtp_pass == "pw-2"
    mailbox.save_own_app("google", "123456789-abc123def.apps.googleusercontent.com", "GOCSPX-own-secret", con=con)
    saved = con.execute("SELECT payload FROM event WHERE type='mailbox_app_saved'").fetchall()
    assert [_json.loads(r["payload"]) for r in saved] == [
        {"kind": "google", "client_id": "123456789-abc123def.apps.googleusercontent.com"}]
    third, key = cli._gmail(second, key)
    assert third is not second
    mailbox.disconnect(con)
    assert cli._gmail(third, key)[0] is None
