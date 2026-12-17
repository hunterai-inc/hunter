import base64
import json
from datetime import datetime, timedelta

import httpx
import pytest
from conftest import connect, domain_checked, save_settings

from hunter_outreach import keychain, sb, setup


def client_file(tmp_path, kind="installed"):
    path = tmp_path / "client.json"
    path.write_text(json.dumps({kind: {"client_id": "cid.apps.example", "client_secret": "cs-secret-value"}}))
    return str(path)


async def test_signing_in_keeps_the_token_in_the_keychain_and_never_in_hunter_s_folder(con, tmp_path):
    save_settings(con)
    seen = {}

    def fake_auth(client_id, client_secret, *, save, expected_address):
        seen.update(client_id=client_id, expected=expected_address)
        save({"refresh_token": "secret-token-123"})
        return True

    out = await setup.connect_gmail(con, client_file(tmp_path), auth=fake_auth)
    assert out["connected"] and seen == {"client_id": "cid.apps.example", "expected": "sam@owner.example"}
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "secret-token-123"}
    assert setup.connected(con, save_settings(con))
    home = tmp_path / "hunter"
    for file in home.rglob("*"):
        if file.is_file():
            data = file.read_bytes()
            assert b"secret-token-123" not in data and b"cs-secret-value" not in data, file


async def test_signing_in_as_another_google_account_connects_nothing(con, tmp_path):
    save_settings(con)

    def wrong_account(client_id, client_secret, *, save, expected_address):
        return False  # Sellbird refuses to save when the signed-in address is not the expected one

    out = await setup.connect_gmail(con, client_file(tmp_path), auth=wrong_account)
    assert not out["connected"] and "sam@owner.example" in out["next"]
    assert keychain.Tokens("sam@owner.example").load() is None
    assert not setup.connected(con, save_settings(con))
    assert setup.gmail(save_settings(con)) is None


async def test_a_client_file_that_is_not_a_desktop_app_client_is_refused(con, tmp_path):
    save_settings(con)
    with pytest.raises(ValueError, match="Desktop app"):
        await setup.connect_gmail(con, client_file(tmp_path, kind="web"), auth=lambda *a, **k: True)
    (tmp_path / "junk.json").write_text("not json")
    with pytest.raises(ValueError, match="JSON"):
        await setup.connect_gmail(con, str(tmp_path / "junk.json"), auth=lambda *a, **k: True)
    assert keychain.gmail_client() is None


async def test_signing_in_needs_the_sender_s_details_first(con, tmp_path):
    with pytest.raises(ValueError, match="sender's details"):
        await setup.connect_gmail(con, client_file(tmp_path), auth=lambda *a, **k: True)


def gmail_web(sent):
    def handle(request):
        url = str(request.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            return httpx.Response(200, json={"access_token": "at", "expires_in": 3600})
        if request.method == "POST" and url.endswith("/messages/send"):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "g1", "threadId": "t1"})
        if "/messages/g1" in url:
            return httpx.Response(200, json={"id": "g1", "payload": {"headers": [{"name": "Message-ID", "value": "<g1@mail.example>"}]}})
        return httpx.Response(404)

    return httpx.MockTransport(handle)


async def test_the_gmail_sender_sends_as_the_owner_with_the_token_from_the_keychain(con):
    s = save_settings(con)
    connect()
    sent = []
    gmail = setup.gmail(s, gmail_web(sent))
    result = await gmail.send_email("ana@lakeview.example", "Phone bookings", "Hi Ana",
                                    headers=[("List-Unsubscribe", "<mailto:sam@owner.example?subject=unsubscribe>")])
    assert result.ok and result.message_id == "<g1@mail.example>" and result.thread_ref == "t1"
    raw = base64.urlsafe_b64decode(sent[0]["raw"] + "==").decode()
    assert "Sam Rivera <sam@owner.example>" in raw and "To: ana@lakeview.example" in raw
    assert "List-Unsubscribe: <mailto:sam@owner.example?subject=unsubscribe>" in raw


def fake_checks(spf="ok", dmarc="ok"):
    c = sb.deliverability.Check
    return [c("MX", "ok", "mx.owner.example"), c("SPF", spf, "v=spf1 include:_spf.google.com ~all"),
            c("DMARC", dmarc, "p=quarantine"), c("DKIM", "warn", "no key at common selectors"),
            c("Domain age", "ok", "6 years")]


@pytest.mark.parametrize("spf, dmarc, ready", [("ok", "ok", True), ("warn", "ok", True), ("fail", "ok", False),
                                              ("ok", "fail", False), ("ok", "info", False)])
async def test_a_domain_without_spf_or_dmarc_cannot_send_until_fixed(con, monkeypatch, spf, dmarc, ready):
    s = save_settings(con)
    monkeypatch.setattr(setup, "_checks", lambda domain: fake_checks(spf, dmarc))
    out = await setup.check_domain(con)
    assert out["domain"] == "owner.example" and out["ready"] is ready
    assert setup.domain_ready(con, s)[0] is ready
    assert ("Make a plan next" in out["next"]) is ready and "target" not in out["next"]


def test_a_domain_check_older_than_thirty_days_must_be_run_again(con):
    s = save_settings(con)
    assert setup.domain_ready(con, s) == (False, "The sending domain owner.example has not been checked")
    domain_checked(con, ts="2026-11-01T10:00:00Z")
    assert setup.domain_ready(con, s, now=datetime(2026, 11, 20))[0]
    ok, why = setup.domain_ready(con, s, now=datetime(2026, 11, 1, 10) + timedelta(days=31))
    assert not ok and "more than 30 days" in why


def test_the_checklist_says_it_is_not_legal_advice():
    assert len(setup.CHECKLIST) >= 5 and "not legal advice" in setup.NOT_ADVICE


async def test_a_failed_re_sign_in_with_another_client_keeps_the_working_sign_in(con, tmp_path):
    s = save_settings(con)
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"installed": {"client_id": "client-a", "client_secret": "sa"}}))
    b.write_text(json.dumps({"installed": {"client_id": "client-b", "client_secret": "sb"}}))

    def good(client_id, client_secret, *, save, expected_address):
        save({"refresh_token": "r-a"})
        return True

    assert (await setup.connect_gmail(con, str(a), auth=good))["connected"]
    out = await setup.connect_gmail(con, str(b), auth=lambda *a, **k: False)
    assert not out["connected"]
    assert keychain.gmail_client()["client_id"] == "client-a"
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "r-a"}
    assert setup.connected(con, s)


async def test_the_sign_in_s_progress_lines_go_to_stderr_not_the_protocol_stream(con, tmp_path, capsys):
    save_settings(con)

    def chatty(client_id, client_secret, *, save, expected_address):
        print("progress line")
        return True

    await setup.connect_gmail(con, client_file(tmp_path), auth=chatty)
    captured = capsys.readouterr()
    assert "progress line" not in captured.out and "progress line" in captured.err
