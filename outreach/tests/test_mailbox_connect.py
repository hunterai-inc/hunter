import json
import threading
from urllib.parse import parse_qs

import httpx
import keyring
import keyring.backends.fail
import pytest

from hunter_outreach import keychain, mailbox, sb

OWN_GOOGLE_ID = "123456789-abc123def.apps.googleusercontent.com"
OWN_GOOGLE_SECRET = "GOCSPX-own-secret-value"
OWN_MS_ID = "1b2c3d4e-5f60-7182-93a4-b5c6d7e8f901"
OWN_MS_TENANT = "9a8b7c6d-5e4f-3a2b-1c0d-ffeeddccbbaa"


@pytest.fixture
def apps(monkeypatch):
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_ID", "builtin.apps.example")
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_SECRET", "builtin-secret")
    monkeypatch.setattr(mailbox, "MICROSOFT_CLIENT_ID", "11111111-2222-3333-4444-555555555555")


def wait_for(sign_in, want, tries=200):
    for _ in range(tries):
        if sign_in.state()["state"] == want:
            return sign_in.state()
        threading.Event().wait(0.01)
    raise AssertionError(sign_in.state())


def payloads(con):
    return [r["payload"] for r in con.execute("SELECT payload FROM event")]


# Signing in with Google or Microsoft


def test_signing_in_with_google_keeps_the_token_and_records_the_mailbox(con, apps, monkeypatch):
    def flow(client_id, client_secret, *, save, expected_address):
        assert client_id == "builtin.apps.example" and expected_address is None
        save({"refresh_token": "r-google"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow},
                             whoami=lambda kind, rec, client: ("Sam@Owner.example", "Sam Rivera"))
    assert sign_in.start("google")["state"] == "waiting"
    done = wait_for(sign_in, "connected")
    assert done["address"] == "sam@owner.example"
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "r-google"}
    record = mailbox.record(con)
    assert record["kind"] == "google" and record["client"] == "builtin" and record["display_name"] == "Sam Rivera"


def test_a_cancelled_sign_in_keeps_nothing(con, apps):
    sign_in = mailbox.SignIn(flows={"microsoft": lambda *a, **k: False},
                             whoami=lambda kind, rec, client: ("x@y.example", ""))
    sign_in.start("microsoft")
    assert "did not finish" in wait_for(sign_in, "failed")["message"]
    assert mailbox.record(con) is None


def test_a_second_sign_in_while_one_waits_is_refused(con, apps):
    release = threading.Event()

    def slow(*a, save, **k):
        release.wait(5)
        save({"refresh_token": "r"})
        return True

    sign_in = mailbox.SignIn(flows={"google": slow}, whoami=lambda kind, rec, client: ("sam@owner.example", ""))
    sign_in.start("google")
    with pytest.raises(ValueError, match="already waiting"):
        sign_in.start("google")
    release.set()
    wait_for(sign_in, "connected")


def test_a_sign_in_with_no_app_at_all_asks_for_the_app_first(con):
    with pytest.raises(ValueError, match="Set up your Google sign-in app first"):
        mailbox.SignIn().start("google")
    with pytest.raises(ValueError, match="Set up your Microsoft sign-in app first"):
        mailbox.SignIn(flows={"microsoft": lambda *a, **k: True}).start("microsoft")


def test_a_saved_own_google_app_is_used_and_kept(con, apps):
    mailbox.save_own_app("google", OWN_GOOGLE_ID, OWN_GOOGLE_SECRET)
    seen = {}

    def flow(client_id, client_secret, *, save, expected_address):
        seen.update(client_id=client_id, client_secret=client_secret)
        save({"refresh_token": "r-own"})
        return True

    def whoami(kind, rec, client):
        seen["whoami_client"] = client
        return "sam@owner.example", "Sam"

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=whoami)
    sign_in.start("google")
    wait_for(sign_in, "connected")
    assert seen["client_id"] == OWN_GOOGLE_ID and seen["client_secret"] == OWN_GOOGLE_SECRET
    assert seen["whoami_client"]["client_id"] == OWN_GOOGLE_ID
    assert mailbox.record(con)["client"] == "own"
    assert keychain.gmail_client() == {"client_id": OWN_GOOGLE_ID, "client_secret": OWN_GOOGLE_SECRET}
    assert all(OWN_GOOGLE_SECRET not in p for p in payloads(con))


def test_an_own_microsoft_app_s_tenant_reaches_the_flow(con):
    mailbox.save_own_app("microsoft", OWN_MS_ID.upper(), tenant_id=" contoso.onmicrosoft.com ")
    seen = []

    def flow(client_id, tenant, *, save, expected_address):
        seen.append((client_id, tenant))
        save({"refresh_token": "r-ms"})
        return True

    sign_in = mailbox.SignIn(flows={"microsoft": flow}, whoami=lambda kind, rec, client: ("sam@owner.example", ""))
    sign_in.start("microsoft")
    wait_for(sign_in, "connected")
    assert seen == [(OWN_MS_ID, "contoso.onmicrosoft.com")]
    assert mailbox.record(con)["client"] == "own" and mailbox.record(con)["kind"] == "microsoft"


def test_a_failed_sign_in_never_says_the_token(con, apps):
    def flow(*a, save, **k):
        save({"refresh_token": "r-very-secret"})
        return True

    def whoami(kind, rec, client):
        raise RuntimeError(f"boom {rec['refresh_token']}")

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=whoami)
    sign_in.start("google")
    failed = wait_for(sign_in, "failed")
    assert "r-very-secret" not in json.dumps(failed)
    assert mailbox.record(con) is None


def test_the_sign_in_needs_a_keychain(con, apps):
    keyring.set_keyring(keyring.backends.fail.Keyring())
    with pytest.raises(keychain.Unavailable):
        mailbox.SignIn(flows={"google": lambda *a, **k: True}).start("google")


# The pilot's own sign-in app


def test_bad_app_ids_are_refused_in_plain_words():
    with pytest.raises(ValueError, match="That is not a Google Client ID"):
        mailbox.save_own_app("google", "my-app", OWN_GOOGLE_SECRET)
    with pytest.raises(ValueError, match="Paste the Client secret"):
        mailbox.save_own_app("google", OWN_GOOGLE_ID, "")
    with pytest.raises(ValueError, match="Paste the Client secret"):
        mailbox.save_own_app("google", OWN_GOOGLE_ID, "two words")
    with pytest.raises(ValueError, match="That is not an Application \\(client\\) ID"):
        mailbox.save_own_app("microsoft", "1b2c3d4e-5f60-7182-93a4", tenant_id=OWN_MS_TENANT)
    with pytest.raises(ValueError, match="Paste the Directory \\(tenant\\) ID"):
        mailbox.save_own_app("microsoft", OWN_MS_ID, tenant_id="not a tenant")
    with pytest.raises(ValueError):
        mailbox.save_own_app("yahoo", OWN_MS_ID)
    assert keychain.gmail_client() is None and keychain.get("microsoft-client") is None


def test_sign_in_is_ready_once_the_own_app_is_saved(con):
    assert not mailbox.sign_in_ready(con, "google") and not mailbox.sign_in_ready(con, "microsoft")
    mailbox.save_own_app("google", f"  {OWN_GOOGLE_ID} ", f" {OWN_GOOGLE_SECRET} ")
    assert mailbox.sign_in_ready(con, "google") and not mailbox.sign_in_ready(con, "microsoft")
    mailbox.save_own_app("microsoft", OWN_MS_ID, tenant_id=OWN_MS_TENANT)
    assert mailbox.sign_in_ready(con, "microsoft")
    assert mailbox.microsoft_client(con) == {"client_id": OWN_MS_ID, "tenant_id": OWN_MS_TENANT}


def test_the_secret_is_never_echoed(con):
    out = mailbox.save_own_app("google", OWN_GOOGLE_ID, OWN_GOOGLE_SECRET)
    assert out == {"saved": "google"}
    assert OWN_GOOGLE_SECRET not in json.dumps(out)
    assert all(OWN_GOOGLE_SECRET not in p for p in payloads(con))


def test_saving_an_app_needs_a_keychain():
    keyring.set_keyring(keyring.backends.fail.Keyring())
    with pytest.raises(keychain.Unavailable):
        mailbox.save_own_app("google", OWN_GOOGLE_ID, OWN_GOOGLE_SECRET)


def test_a_builtin_google_record_never_borrows_the_own_app(con):
    keychain.put("gmail-client", json.dumps({"client_id": "cid", "client_secret": "cs"}))
    mailbox.log_connected(con, "google", "sam@owner.example", client="builtin")
    con.commit()
    assert mailbox.google_client(con) is None  # Hunter's own app is not set in this version


def test_a_builtin_google_record_uses_the_constants_when_set(con, apps):
    keychain.put("gmail-client", json.dumps({"client_id": "cid", "client_secret": "cs"}))
    mailbox.log_connected(con, "google", "sam@owner.example", client="builtin")
    con.commit()
    assert mailbox.google_client(con) == {"client_id": "builtin.apps.example", "client_secret": "builtin-secret"}


def test_with_no_record_the_own_app_comes_first_then_the_constants(con, monkeypatch):
    assert mailbox.google_client(con) is None
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_ID", "builtin.apps.example")
    monkeypatch.setattr(mailbox, "GOOGLE_CLIENT_SECRET", "builtin-secret")
    assert mailbox.google_client(con)["client_id"] == "builtin.apps.example"
    mailbox.save_own_app("google", OWN_GOOGLE_ID, OWN_GOOGLE_SECRET)
    assert mailbox.google_client(con)["client_id"] == OWN_GOOGLE_ID


def test_an_own_microsoft_app_connects_and_builds_the_sender(con):
    from conftest import save_settings

    mailbox.save_own_app("microsoft", OWN_MS_ID, tenant_id=OWN_MS_TENANT)
    s = save_settings(con)
    mailbox.log_connected(con, "microsoft", "sam@owner.example", client="own")
    mailbox.secret("microsoft", "sam@owner.example").save({"refresh_token": "r"})
    con.commit()
    assert mailbox.connected(con, s)
    sender = mailbox.provider(con, s)
    assert sender.client_id == OWN_MS_ID and sender.tenant == OWN_MS_TENANT
    keychain.forget("microsoft-client")
    assert not mailbox.connected(con, s) and mailbox.provider(con, s) is None


# Whose mailbox signed in


def test_whoami_asks_google_with_the_app_that_signed_in():
    asked = []

    def answer(request):
        asked.append(request)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "a1"})
        if request.url.path.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": "Sam@Owner.example"})
        return httpx.Response(200, json={"sendAs": [{"isPrimary": True, "displayName": "Sam Rivera"}]})

    client = {"client_id": OWN_GOOGLE_ID, "client_secret": OWN_GOOGLE_SECRET}
    got = mailbox.whoami("google", {"refresh_token": "r1"}, client, transport=httpx.MockTransport(answer))
    assert got == ("sam@owner.example", "Sam Rivera")
    form = parse_qs(asked[0].content.decode())
    assert form["client_id"] == [OWN_GOOGLE_ID] and form["client_secret"] == [OWN_GOOGLE_SECRET]


def test_whoami_asks_microsoft_at_the_app_s_tenant_and_keeps_a_new_refresh_token():
    asked = []

    def answer(request):
        asked.append(request)
        if request.url.host == "login.microsoftonline.com":
            return httpx.Response(200, json={"access_token": "a1", "refresh_token": "r2"})
        return httpx.Response(200, json={"mail": "Sam@Owner.example", "displayName": "Sam Rivera"})

    held = {"refresh_token": "r1"}
    got = mailbox.whoami("microsoft", held, {"client_id": OWN_MS_ID, "tenant_id": OWN_MS_TENANT},
                         transport=httpx.MockTransport(answer))
    assert got == ("sam@owner.example", "Sam Rivera")
    assert str(asked[0].url) == sb.microsoft_token_url(OWN_MS_TENANT)
    assert parse_qs(asked[0].content.decode())["client_id"] == [OWN_MS_ID]
    assert held["refresh_token"] == "r2"


# Finding a password mailbox's servers


def test_known_providers_need_no_lookup():
    found = mailbox.find_servers("sam@gmail.com", http=None, mx=lambda d: [])
    assert found["use"] == "password" and found["smtp_host"] == "smtp.gmail.com"
    assert found["app_password_url"].startswith("https://myaccount.google.com/apppasswords")


def test_personal_microsoft_addresses_are_told_plainly_they_cannot_connect_yet():
    for domain in ("outlook.com", "hotmail.com", "live.com", "msn.com"):
        found = mailbox.find_servers(f"sam@{domain}", mx=lambda d: [])
        assert found == {"use": "unsupported", "message": (
            "Personal Outlook, Hotmail and Live addresses can't connect to Hunter yet. Use a work address on "
            "Microsoft 365 or Google Workspace, or another email.")}, domain


def test_other_domains_ask_thunderbird_s_list_with_the_domain_only():
    seen = []
    xml = ("<clientConfig><emailProvider id='mail.example'><displayName>Example Mail</displayName>"
           "<incomingServer type='imap'><hostname>imap.mail.example</hostname><port>993</port></incomingServer>"
           "<outgoingServer type='smtp'><hostname>smtp.mail.example</hostname><port>587</port></outgoingServer>"
           "</emailProvider></clientConfig>")

    def answer(request):
        seen.append(str(request.url))
        return httpx.Response(200, text=xml)

    http = httpx.Client(transport=httpx.MockTransport(answer))
    found = mailbox.find_servers("sam@owner.example", http=http, mx=lambda d: [])
    assert found["imap_host"] == "imap.mail.example" and found["smtp_port"] == 587
    assert seen == ["https://autoconfig.thunderbird.net/v1.1/owner.example"]
    assert all("sam" not in url for url in seen)


def test_the_list_s_domain_placeholder_and_encrypted_servers_are_used():
    xml = ("<clientConfig><emailProvider id='x'><displayName>X Mail</displayName>"
           "<incomingServer type='imap'><hostname>imap.%EMAILDOMAIN%</hostname><port>143</port>"
           "<socketType>STARTTLS</socketType></incomingServer>"
           "<incomingServer type='imap'><hostname>imap.%EMAILDOMAIN%</hostname><port>993</port>"
           "<socketType>SSL</socketType></incomingServer>"
           "<outgoingServer type='smtp'><hostname>smtp.%EMAILDOMAIN%</hostname><port>25</port>"
           "<socketType>plain</socketType></outgoingServer>"
           "<outgoingServer type='smtp'><hostname>smtp.%EMAILDOMAIN%</hostname><port>465</port>"
           "<socketType>SSL</socketType></outgoingServer>"
           "</emailProvider></clientConfig>")
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=xml)))
    found = mailbox.find_servers("sam@owner.example", http=http, mx=lambda d: [])
    assert (found["imap_host"], found["imap_port"]) == ("imap.owner.example", 993)
    assert (found["smtp_host"], found["smtp_port"]) == ("smtp.owner.example", 465)


def test_mx_records_on_google_or_microsoft_are_recognised():
    none = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    assert mailbox.find_servers("sam@co.example", http=none, mx=lambda d: ["aspmx.l.google.com."])["smtp_host"] == "smtp.gmail.com"
    on_365 = mailbox.find_servers("sam@co.example", http=none, mx=lambda d: ["co-example.mail.protection.outlook.com."])
    assert on_365 == {"use": "microsoft", "message": (
        "This address is on Microsoft 365, which no longer accepts app passwords. Use the Microsoft button above to "
        "set up its sign-in.")}
    assert mailbox.find_servers("sam@co.example", http=none, mx=lambda d: [])["use"] == "manual"


def test_a_domain_that_is_not_one_is_refused_before_any_lookup():
    asked = []
    http = httpx.Client(transport=httpx.MockTransport(lambda r: asked.append(r) or httpx.Response(404)))
    for bad in ("sam", "sam@localhost", "sam@owner.example/../x", "sam@owner .example"):
        with pytest.raises(ValueError, match="whole email address"):
            mailbox.find_servers(bad, http=http, mx=lambda d: asked.append(d) or [])
    assert asked == []


# Connecting a password mailbox


SERVERS = {"smtp_host": "smtp.mail.example", "smtp_port": 587, "imap_host": "imap.mail.example", "imap_port": 993}


def test_a_password_that_works_is_kept_in_the_keychain_only(con):
    async def ok(box):
        return True, "fine"

    out = mailbox.connect_password(con, "Sam@owner.example", "app-pass-123", SERVERS, test=ok)
    assert out == {"connected": True, "address": "sam@owner.example"}
    assert mailbox.secret("smtp", "sam@owner.example").load() == {"password": "app-pass-123"}
    rows = payloads(con)
    assert rows and all("app-pass-123" not in r for r in rows)
    record = mailbox.record(con)
    assert record["kind"] == "smtp" and record["servers"]["username"] == "sam@owner.example"


def test_the_box_tested_is_the_one_typed_in(con):
    tested = []

    async def look(box):
        tested.append((box.smtp_host, box.smtp_port, box.imap_host, box.imap_port, box.smtp_user, box.smtp_pass))
        return True, "fine"

    mailbox.connect_password(con, "sam@owner.example", "pw-1", SERVERS, test=look)
    assert tested == [("smtp.mail.example", 587, "imap.mail.example", 993, "sam@owner.example", "pw-1")]


def test_a_password_that_fails_keeps_nothing_and_never_repeats_it(con):
    async def bad(box):
        return False, "SMTP OK but IMAP login failed: [AUTHENTICATIONFAILED] app-pass-123 rejected"

    with pytest.raises(ValueError) as said:
        mailbox.connect_password(con, "sam@owner.example", "app-pass-123", SERVERS, test=bad)
    assert "app-pass-123" not in str(said.value)
    assert mailbox.secret("smtp", "sam@owner.example").load() is None and mailbox.record(con) is None


def test_a_cut_off_password_in_the_server_s_words_is_hidden_too(con):
    async def bad(box):
        return False, "SMTP login failed: 535 bad credentials for long-pass-wo"  # cut off at 200 characters

    with pytest.raises(ValueError) as said:
        mailbox.connect_password(con, "sam@owner.example", "long-pass-word-9876", SERVERS, test=bad)
    assert "long-pass" not in str(said.value)


def test_a_test_that_raises_keeps_nothing_and_never_repeats_it(con):
    async def boom(box):
        raise OSError("connection reset while sending app-pass-123")

    with pytest.raises(ValueError) as said:
        mailbox.connect_password(con, "sam@owner.example", "app-pass-123", SERVERS, test=boom)
    assert "app-pass-123" not in str(said.value)
    assert mailbox.secret("smtp", "sam@owner.example").load() is None and mailbox.record(con) is None


def test_missing_or_unencrypted_settings_are_refused_before_any_login(con):
    tried = []

    async def ok(box):
        tried.append(box)
        return True, "fine"

    with pytest.raises(ValueError, match="app password"):
        mailbox.connect_password(con, "sam@owner.example", "", SERVERS, test=ok)
    with pytest.raises(ValueError, match="SMTP"):
        mailbox.connect_password(con, "sam@owner.example", "pw", {**SERVERS, "imap_host": ""}, test=ok)
    with pytest.raises(ValueError, match="587 or 465"):
        mailbox.connect_password(con, "sam@owner.example", "pw", {**SERVERS, "smtp_port": 25}, test=ok)
    with pytest.raises(ValueError, match="port is a number"):
        mailbox.connect_password(con, "sam@owner.example", "pw", {**SERVERS, "imap_port": "abc"}, test=ok)
    with pytest.raises(ValueError, match="whole email address"):
        mailbox.connect_password(con, "sam", "pw", SERVERS, test=ok)
    assert tried == [] and mailbox.record(con) is None


def test_disconnecting_forgets_the_secret(con):
    async def ok(box):
        return True, "fine"

    mailbox.connect_password(con, "sam@owner.example", "pw-1", SERVERS, test=ok)
    assert mailbox.disconnect(con) == {"disconnected": True, "address": "sam@owner.example"}
    assert mailbox.record(con) is None and mailbox.secret("smtp", "sam@owner.example").load() is None
    assert mailbox.disconnect(con) == {"disconnected": False}


def test_disconnecting_google_keeps_the_own_app(con):
    mailbox.save_own_app("google", OWN_GOOGLE_ID, OWN_GOOGLE_SECRET)
    mailbox.log_connected(con, "google", "sam@owner.example", client="own")
    keychain.Tokens("sam@owner.example").save({"refresh_token": "r"})
    con.commit()
    mailbox.disconnect(con)
    assert keychain.Tokens("sam@owner.example").load() is None
    assert keychain.gmail_client()["client_id"] == OWN_GOOGLE_ID


# A new mailbox replaces the old one's secret; disconnecting resets the sign-in's words


def test_a_sign_in_to_another_mailbox_forgets_the_previous_one_s_secret(con, apps):
    mailbox.secret("smtp", "old@owner.example").save({"password": "old-pw"})
    mailbox.log_connected(con, "smtp", "old@owner.example", servers={**SERVERS, "username": "old@owner.example"})
    con.commit()

    def flow(*a, save, **k):
        save({"refresh_token": "r-new"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=lambda kind, rec, client: ("new@owner.example", ""))
    sign_in.start("google")
    wait_for(sign_in, "connected")
    assert mailbox.secret("smtp", "old@owner.example").load() is None
    assert mailbox.secret("google", "new@owner.example").load() == {"refresh_token": "r-new"}


def test_a_sign_in_to_the_same_mailbox_keeps_its_new_secret(con, apps):
    mailbox.secret("google", "sam@owner.example").save({"refresh_token": "r-old"})
    mailbox.log_connected(con, "google", "sam@owner.example", client="builtin")
    con.commit()

    def flow(*a, save, **k):
        save({"refresh_token": "r-fresh"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=lambda kind, rec, client: ("Sam@owner.example", ""))
    sign_in.start("google")
    wait_for(sign_in, "connected")
    assert mailbox.secret("google", "sam@owner.example").load() == {"refresh_token": "r-fresh"}


def _ok(box):
    async def fine(b):
        return True, "fine"
    return fine


def test_connecting_a_password_mailbox_forgets_the_previous_mailbox_s_secret(con):
    mailbox.secret("google", "old@owner.example").save({"refresh_token": "r-old"})
    mailbox.log_connected(con, "google", "old@owner.example", client="builtin")
    con.commit()
    mailbox.connect_password(con, "new@owner.example", "pw-new", SERVERS, test=_ok(None))
    assert mailbox.secret("google", "old@owner.example").load() is None
    assert mailbox.secret("smtp", "new@owner.example").load() == {"password": "pw-new"}


def test_connecting_the_same_password_mailbox_again_keeps_the_new_password(con):
    mailbox.connect_password(con, "sam@owner.example", "pw-1", SERVERS, test=_ok(None))
    mailbox.connect_password(con, "sam@owner.example", "pw-2", SERVERS, test=_ok(None))
    assert mailbox.secret("smtp", "sam@owner.example").load() == {"password": "pw-2"}


def test_a_failed_connection_keeps_the_previous_mailbox_s_secret(con):
    mailbox.secret("google", "old@owner.example").save({"refresh_token": "r-old"})
    mailbox.log_connected(con, "google", "old@owner.example", client="builtin")
    con.commit()

    async def bad(box):
        return False, "no"

    with pytest.raises(ValueError):
        mailbox.connect_password(con, "new@owner.example", "pw-new", SERVERS, test=bad)
    assert mailbox.secret("google", "old@owner.example").load() == {"refresh_token": "r-old"}


def test_disconnecting_resets_the_sign_in_s_state(con, apps):
    def flow(*a, save, **k):
        save({"refresh_token": "r-1"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=lambda kind, rec, client: ("sam@owner.example", ""))
    sign_in.start("google")
    wait_for(sign_in, "connected")
    sign_in.reset()
    assert sign_in.state() == {"state": "idle", "kind": None, "address": None, "message": ""}


def test_a_reset_never_cuts_off_a_waiting_sign_in(con, apps):
    gate = threading.Event()

    def slow(*a, save, **k):
        gate.wait(5)
        save({"refresh_token": "r"})
        return True

    sign_in = mailbox.SignIn(flows={"google": slow}, whoami=lambda kind, rec, client: ("sam@owner.example", ""))
    sign_in.start("google")
    sign_in.reset()
    assert sign_in.state()["state"] == "waiting"
    gate.set()
    wait_for(sign_in, "connected")


def test_connecting_a_password_mailbox_clears_an_old_sign_in_message(con, apps, monkeypatch):
    def flow(*a, save, **k):
        save({"refresh_token": "r-1"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=lambda kind, rec, client: ("old@owner.example", ""))
    monkeypatch.setattr(mailbox, "SIGN_IN", sign_in)
    sign_in.start("google")
    wait_for(sign_in, "connected")
    mailbox.connect_password(con, "new@owner.example", "pw-new", SERVERS, test=_ok(None))
    assert sign_in.state() == {"state": "idle", "kind": None, "address": None, "message": ""}


def test_a_connection_test_that_hangs_gives_up_at_its_deadline(con, monkeypatch):
    """Sellbird's IMAP check opens its connection with no timeout, in a thread: a deadline on the coroutine alone
    would still wait for that thread when the event loop closes."""
    import asyncio
    import time

    monkeypatch.setattr(mailbox, "TEST_SECONDS", 0.2)
    stuck = threading.Event()
    threading.Timer(6, stuck.set).start()  # frees the stuck thread in the end, whatever happens

    async def hangs(box):
        await asyncio.get_running_loop().run_in_executor(None, stuck.wait)
        return True, "fine"

    began = time.monotonic()
    with pytest.raises(ValueError, match="could not reach the mail servers"):
        mailbox.connect_password(con, "sam@owner.example", "pw-1", SERVERS, test=hangs)
    took = time.monotonic() - began
    stuck.set()
    assert took < 3, took
    assert mailbox.record(con) is None and mailbox.secret("smtp", "sam@owner.example").load() is None


@pytest.mark.parametrize("detail, said, never", [
    ("SMTP login failed: (535, '5.7.8 Username and Password not accepted. For more information, go to x')",
     "The mail server refused the login. Use an app password, not your usual password.", "(535"),
    ("SMTP login failed: (534, b'5.7.9 Application-specific password required.')",
     "The mail server refused the login. Use an app password, not your usual password.", "534"),
    ("SMTP OK but IMAP login failed: b'[AUTHENTICATIONFAILED] Invalid credentials (Failure)'",
     "IMAP login for sam@owner.example was refused (invalid credentials).", "AUTHENTICATIONFAILED"),
    ("SMTP OK but IMAP login failed: b'[ALERT] Application-specific password required: https://x'",
     "IMAP login for sam@owner.example needs an app password", "[ALERT]"),
])
def test_a_refused_login_is_said_in_plain_words(con, detail, said, never):
    async def bad(box):
        return False, detail

    with pytest.raises(ValueError) as refused:
        mailbox.connect_password(con, "sam@owner.example", "pw-secret-1", SERVERS, test=bad)
    assert said in str(refused.value) and never not in str(refused.value)
    assert "SMTP login failed" not in str(refused.value) and "pw-secret-1" not in str(refused.value)


def test_the_mx_lookup_s_library_is_a_declared_dependency():
    """mailbox imports dns.resolver itself, so outreach declares dnspython rather than borrowing Sellbird's."""
    import tomllib
    from pathlib import Path

    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    declared = [d.replace(" ", "") for d in project["project"]["dependencies"]]
    assert "dnspython>=2.4.2,<3" in declared
