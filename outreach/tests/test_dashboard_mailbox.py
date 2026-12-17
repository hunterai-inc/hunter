"""The dashboard's mailbox routes (pane only) and the mailbox part of the Setup page's data."""

import pytest

from conftest import save_settings

from hunter_outreach import keychain, mailbox

PASSWORD = "hunter-pw-999"
SERVERS = {"smtp_host": "smtp.mail.example", "imap_host": "imap.mail.example"}
GOOGLE_ID = "123456789-abc123def.apps.googleusercontent.com"
GOOGLE_SECRET = "GOCSPX-dash-secret-777"


@pytest.fixture(autouse=True)
def fresh_sign_in(monkeypatch):
    monkeypatch.setattr(mailbox, "SIGN_IN", mailbox.SignIn())


async def test_mailbox_routes_are_for_the_signed_in_pane_only(con, dash):
    owner = {"Authorization": f"Bearer {dash.owner_token}"}
    for path in ("/api/mailbox/sign-in", "/api/mailbox/servers", "/api/mailbox/password", "/api/mailbox/disconnect",
                 "/api/mailbox/own-app", "/api/domain/check"):
        assert (await dash.post(path, json={}, headers=owner)).status_code == 403, path
    assert (await dash.get("/api/mailbox/sign-in", headers=owner)).status_code == 403


async def test_the_password_is_never_in_an_event_a_response_or_an_error(con, dash, monkeypatch):
    real = mailbox.connect_password

    async def bad(box):
        return False, f"IMAP login failed for sam@owner.example with {PASSWORD}"

    monkeypatch.setattr(mailbox, "connect_password", lambda c, a, p, s, test=None: real(c, a, p, s, test=bad))
    given = {"address": "sam@owner.example", "password": PASSWORD, **SERVERS}
    answer = await dash.post("/api/mailbox/password", json=given)
    assert answer.status_code == 400 and PASSWORD not in answer.text

    async def ok(box):
        return True, "fine"

    monkeypatch.setattr(mailbox, "connect_password", lambda c, a, p, s, test=None: real(c, a, p, s, test=ok))
    answer = await dash.post("/api/mailbox/password", json=given)
    assert answer.status_code == 200 and PASSWORD not in answer.text
    assert answer.json() == {"connected": True, "address": "sam@owner.example"}
    setup = await dash.get("/api/setup")
    assert setup.json()["mailbox"]["connected"] is False  # no settings saved yet
    assert setup.json()["mailbox"]["kind"] == "smtp" and PASSWORD not in setup.text
    assert all(PASSWORD not in r["payload"] for r in con.execute("SELECT payload FROM event"))


async def test_the_setup_page_lists_the_sending_steps_first_and_says_when_sign_in_is_not_ready(con, dash):
    d = (await dash.get("/api/setup")).json()
    assert [s["key"] for s in d["steps"]] == ["mailbox", "settings", "domain", "sender_started", "checks", "target"]
    m = d["mailbox"]
    assert m["google_available"] is False and m["microsoft_available"] is False
    assert m["google_ready"] is False and m["microsoft_ready"] is False
    assert m["kind"] is None and m["address"] is None and m["display_name"] is None and m["connected"] is False
    assert m["sign_in"]["state"] == "idle"
    refused = await dash.post("/api/mailbox/sign-in", json={"kind": "google"})
    assert refused.status_code == 400 and "Set up your Google sign-in app first" in refused.json()["message"]
    assert (await dash.get("/api/mailbox/sign-in")).json()["state"] == "idle"


async def test_saving_an_own_app_makes_sign_in_ready_and_never_echoes_the_secret(con, dash):
    answer = await dash.post("/api/mailbox/own-app", json={"kind": "google", "client_id": GOOGLE_ID,
                                                           "client_secret": GOOGLE_SECRET})
    assert answer.status_code == 200 and answer.json() == {"saved": "google"} and GOOGLE_SECRET not in answer.text
    setup = await dash.get("/api/setup")
    assert setup.json()["mailbox"]["google_ready"] is True and setup.json()["mailbox"]["google_available"] is False
    assert setup.json()["mailbox"]["microsoft_ready"] is False and GOOGLE_SECRET not in setup.text
    assert keychain.gmail_client()["client_secret"] == GOOGLE_SECRET
    assert all(GOOGLE_SECRET not in r["payload"] for r in con.execute("SELECT payload FROM event"))


async def test_a_bad_own_app_is_refused_without_the_secret(con, dash):
    bad = await dash.post("/api/mailbox/own-app", json={"kind": "google", "client_id": "nope",
                                                        "client_secret": GOOGLE_SECRET})
    assert bad.status_code == 400 and "not a Google Client ID" in bad.json()["message"] and GOOGLE_SECRET not in bad.text


async def test_start_sender_can_be_previewed_in_the_dashboard(con, dash):
    save_settings(con)
    answer = await dash.post("/api/preview", json={"action": "start_sender", "inputs": {}})
    assert answer.status_code == 200 and answer.json()["will_happen"]


async def test_finding_servers_for_a_known_provider(con, dash):
    found = (await dash.post("/api/mailbox/servers", json={"address": "sam@gmail.com"})).json()
    assert found["smtp_host"] == "smtp.gmail.com"


async def test_disconnecting_forgets_the_secret_and_resets_the_sign_in_words(con, dash):
    mailbox.secret("smtp", "sam@owner.example").save({"password": PASSWORD})
    mailbox.log_connected(con, "smtp", "sam@owner.example", servers={**SERVERS, "smtp_port": 587, "imap_port": 993,
                                                                    "username": "sam@owner.example"})
    con.commit()
    mailbox.SIGN_IN._set(state="connected", kind="google", address="sam@owner.example", message="Connected as x.")
    answer = await dash.post("/api/mailbox/disconnect", json={})
    assert answer.json() == {"disconnected": True, "address": "sam@owner.example"}
    assert mailbox.secret("smtp", "sam@owner.example").load() is None
    assert (await dash.get("/api/mailbox/sign-in")).json()["state"] == "idle"
