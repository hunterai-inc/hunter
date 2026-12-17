import json

import pytest
from conftest import SETTINGS, save_settings

from hunter.store import log
from hunter_outreach import keychain, mailbox, report, setup


def connect(con, kind="google", address="sam@owner.example", **extra):
    mailbox.log_connected(con, kind, address, **extra)
    mailbox.secret(kind, address).save({"refresh_token": "r1"} if kind != "smtp" else {"password": "pw"})
    con.commit()


def test_nothing_is_connected_at_first(con):
    assert mailbox.record(con) is None
    assert not mailbox.connected(con, None)


def test_a_connected_google_mailbox_with_its_token_is_connected(con, monkeypatch):
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_ID", "builtin.apps.example")
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_SECRET", "builtin-secret")
    connect(con)
    s = save_settings(con)
    assert mailbox.connected(con, s)
    assert mailbox.provider(con, s) is not None
    assert mailbox.google_client(con)["client_id"] == "builtin.apps.example"


def test_a_mailbox_other_than_the_saved_address_is_not_connected(con):
    s = save_settings(con)  # sam@owner.example, saved before the mailbox was connected
    connect(con, address="other@owner.example")
    assert not mailbox.connected(con, s)
    assert mailbox.provider(con, s) is None


def test_a_lost_secret_is_not_connected(con):
    connect(con, kind="microsoft")
    mailbox.secret("microsoft", "sam@owner.example").forget()
    assert not mailbox.connected(con, save_settings(con))


def test_disconnecting_forgets_the_record(con):
    connect(con)
    log(con, "mailbox_disconnected", "owner", kind="google", address="sam@owner.example")
    assert mailbox.record(con) is None


def test_an_existing_gmail_setup_counts_as_connected_without_a_record(con):
    s = save_settings(con)
    keychain.put("gmail-client", json.dumps({"client_id": "cid", "client_secret": "cs"}))
    keychain.Tokens(s["address"]).save({"refresh_token": "r1"})
    assert mailbox.record(con) == {"kind": "google", "address": "sam@owner.example", "display_name": "", "client": "own"}
    assert mailbox.connected(con, s)
    assert mailbox.google_client(con) == {"client_id": "cid", "client_secret": "cs"}


def test_each_kind_builds_its_own_sender(con, monkeypatch):
    monkeypatch.setattr(mailbox, "MICROSOFT_CLIENT_ID", "11111111-2222-3333-4444-555555555555")
    s = save_settings(con)
    connect(con, kind="microsoft")
    assert type(mailbox.provider(con, s)).__name__ == "MicrosoftProvider"
    connect(con, kind="smtp", servers={"smtp_host": "smtp.mail.example", "smtp_port": 587, "imap_host": "imap.mail.example",
                                       "imap_port": 993, "username": "sam@owner.example"})
    p = mailbox.provider(con, s)
    assert type(p).__name__ == "HunterImap" and p.smtp_host == "smtp.mail.example" and p.smtp_pass == "pw"


def test_settings_refuse_an_address_other_than_the_connected_mailbox(con):
    connect(con, address="sam@owner.example")
    with pytest.raises(ValueError, match="Connect that mailbox first"):
        save_settings(con, address="else@owner.example")
    assert save_settings(con)["address"] == "sam@owner.example"


async def test_the_status_names_the_mailbox_step_and_points_to_the_dashboard(con):
    save_settings(con)
    status = await report.status(con)
    assert status["setup"]["mailbox"] is False and status["setup"]["gmail"] is False
    assert report.owner_next(con, status) == ("Next, connect your mailbox: open the dashboard (say “open the Hunter "
                                              "dashboard”) and use Setup → Connect your mailbox.")
    assert "Google Cloud" not in status["next"]


async def test_connecting_gmail_with_the_owner_s_file_records_an_own_client(con, tmp_path):
    save_settings(con)
    path = tmp_path / "client.json"
    path.write_text(json.dumps({"installed": {"client_id": "cid.apps.example", "client_secret": "cs"}}))

    def fake_auth(client_id, client_secret, *, save, expected_address):
        save({"refresh_token": "r1"})
        return True

    await setup.connect_gmail(con, str(path), auth=fake_auth)
    assert mailbox.record(con)["client"] == "own"
    assert mailbox.connected(con, save_settings(con))


async def test_connecting_gmail_in_chat_forgets_the_previous_mailbox_s_secret(con, tmp_path):
    async def ok(box):
        return True, "fine"

    servers = {"smtp_host": "smtp.mail.example", "smtp_port": 587, "imap_host": "imap.mail.example", "imap_port": 993}
    mailbox.connect_password(con, "sam@owner.example", "app-pass-1", servers, test=ok)
    save_settings(con)
    path = tmp_path / "client.json"
    path.write_text(json.dumps({"installed": {"client_id": "cid.apps.example", "client_secret": "cs"}}))

    def fake_auth(client_id, client_secret, *, save, expected_address):
        save({"refresh_token": "r1"})
        return True

    await setup.connect_gmail(con, str(path), auth=fake_auth)
    assert mailbox.record(con)["kind"] == "google"
    assert mailbox.secret("smtp", "sam@owner.example").load() is None  # the password mailbox it replaced
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "r1"}
