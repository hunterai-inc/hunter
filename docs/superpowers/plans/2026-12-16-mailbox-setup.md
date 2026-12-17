# Mailbox setup in the dashboard: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner connects a Google, Microsoft or password (SMTP/IMAP) mailbox, saves prefilled sending details, gets an automatic domain check, and starts sending, all in the dashboard's Setup page.

**Architecture:**
- A new `hunter_outreach/mailbox.py` owns which mailbox is connected (an event record plus keychain secrets) and builds its Sellbird `MailProvider`.
- A new `hunter_outreach/imap.py` holds `HunterImap`, a non-marking IMAP reader.
- The sender, status and settings ask `mailbox` instead of assuming Gmail.
- The dashboard gets pane-only `/api/mailbox/*` and `/api/domain/check` routes, and a guided four-card flow in `web/setup.js`.

**Tech Stack:** Python 3.11+, Starlette, httpx, imaplib, aiosmtplib (through Sellbird), keyring, dnspython, vanilla JS. Tests use pytest, `httpx.MockTransport`, the conftest `MemoryKeyring`, and the jsdom-free render tests in `test_dashboard_render.py`.

**Spec:** `docs/superpowers/specs/2026-12-16-mailbox-setup-design.md`

## Global Constraints

- Run every command from the repo root `/Users/avibedi/Desktop/hunter/hunter`.
- The outreach tests run with `uv run --project outreach pytest -q outreach/tests/...`.
- Never run hunter against the real `~/.hunter`. The tests' conftest already isolates `HUNTER_HOME`.
- Commits:
  - start with `feat:`, `fix:` or `docs:`;
  - use `git commit -s`;
  - end the message with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Sellbird is imported only through `hunter_outreach/sb.py`. New Sellbird names are added there, and Sellbird is never patched.
- Secrets (tokens, passwords) live only in the keychain, under service `hunter-outreach`. A password never appears in:
  - an event;
  - a preview;
  - a log line;
  - an HTTP response;
  - an exception message returned to the page.
- Nothing fails open. When Hunter cannot tell, it does not send.
- Keychain names: `gmail-token:<address>`, `microsoft-token:<address>`, `smtp-password:<address>`, `gmail-client`.
- Event types: `mailbox_connected` and `mailbox_disconnected`. The payload keys are `kind` (`google`|`microsoft`|`smtp`), `address`, `display_name`, `client` (`builtin`|`own`), and for smtp `servers` (`smtp_host`, `smtp_port`, `imap_host`, `imap_port`, `username`).
- Hunter's app ID constants live in `mailbox.py`: `GOOGLE_CLIENT_ID = ""`, `GOOGLE_CLIENT_SECRET = ""`, `MICROSOFT_CLIENT_ID = ""`. They stay empty until the owner registers.
- The owner-facing next line for the mailbox step is exactly: `Next, connect your mailbox: open the dashboard (say “open the Hunter dashboard”) and use Setup → Connect your mailbox.`
- The cycle's pause sentence is exactly: `The mailbox is not connected, or its sign-in was lost. Connect it again in the dashboard's Setup.`
- The version moves 0.1.2 → 0.2.0 in all 7 places:
  - `pyproject.toml`;
  - `outreach/pyproject.toml`;
  - `manifest.json`;
  - `.claude-plugin/plugin.json`;
  - `outreach/hunter_outreach/mcp_server.py` (`version=`);
  - `src/hunter/__init__.py` (`__version__`);
  - both `uv.lock` files, through `uv lock` and `uv lock --project outreach`.
- Never claim "production ready" or "enterprise grade".
- Owner-facing words are plain: no tool names, file paths or jargon in dashboard text.

## Review Focus

1. **A password typed into Other email leaks.** Check every path:
   - the 400 error text when the login fails (Sellbird's `imap_problem` echoes the server's text, which can contain the user name but must not contain the password);
   - the event payload;
   - the keychain name.

   Test: `test_the_password_is_never_in_an_event_a_response_or_an_error` (Task 5).
2. **A 0.1.x owner with Gmail connected through their own client upgrades.** They must keep sending, with no `mailbox_connected` event. Test: `test_an_existing_gmail_setup_counts_as_connected_without_a_record` (Task 1).
3. **The owner signs in with a different mailbox from the address already saved in settings.** Settings no longer match, and sending must stop until the settings are saved again. Test: `test_a_mailbox_other_than_the_saved_address_is_not_connected` (Task 1).
4. **An IMAP server that rejects `BODY.PEEK[]` or `SEARCH SINCE`** raises, so the cycle records an inbox error and sends nothing. Test: `test_a_search_the_server_refuses_raises` (Task 2).
5. **Two sign-in clicks in a row** (a double click): the second is refused and the first goes on. Test: `test_a_second_sign_in_while_one_waits_is_refused` (Task 3).

---

### Task 1: The mailbox record, its sender, and settings and status that use it

**Files:**
- Create: `outreach/hunter_outreach/mailbox.py`
- Modify:
  - `outreach/hunter_outreach/keychain.py` (add `Secret`, generalise `Tokens`);
  - `outreach/hunter_outreach/sb.py` (export Microsoft and SMTP names);
  - `outreach/hunter_outreach/setup.py` (`connected` delegates; `connect_gmail` logs a record);
  - `outreach/hunter_outreach/settings.py` (address wording; refuse a mismatched address);
  - `outreach/hunter_outreach/report.py` (step `mailbox`, keep the `gmail` alias, new next lines);
  - `outreach/hunter_outreach/sendcheck.py` (`gmail_ok` from `mailbox.connected`);
  - `outreach/hunter_outreach/cli.py:55` (`mailbox.provider`).
- Test: `outreach/tests/test_mailbox.py` (new); update `outreach/tests/test_report.py` and `test_settings.py` where they assert the old Gmail wording.

**Interfaces:**
- Produces:
  - `mailbox.KINDS = ("google", "microsoft", "smtp")`
  - `mailbox.record(con) -> dict | None`: the latest connected record, or None (also None after a `mailbox_disconnected`). For a 0.1.x Gmail setup with no event, it returns `{"kind": "google", "address": s["address"], "display_name": "", "client": "own"}` when `keychain.gmail_client()` and `keychain.Tokens(s["address"]).load()` both exist.
  - `mailbox.connected(con, s: dict | None) -> bool`
  - `mailbox.provider(con, s: dict) -> sb.MailProvider-like | None`
  - `mailbox.secret(kind, address) -> keychain.Secret` (`.load() -> dict | None`, `.save(dict)`, `.forget()`)
  - `mailbox.log_connected(con, kind, address, display_name="", client="builtin", servers=None, actor="owner") -> dict`
  - `mailbox.google_available() -> bool` and `mailbox.microsoft_available() -> bool`
  - `mailbox.google_client(con) -> dict | None`: `{"client_id", "client_secret"}`, the owner's saved `gmail-client` when the record's `client == "own"`, else the built-in constants when set, else None.
- `report.status(con)["setup"]` has `"mailbox"` and `"gmail"` (the same value).

- [ ] **Step 1: Write the failing tests** in `outreach/tests/test_mailbox.py`:

```python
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
    connect(con, address="other@owner.example")
    s = save_settings(con)  # sam@owner.example, saved before the check was added, or from chat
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
```

Task 2 creates `HunterImap`. Until then, `test_each_kind_builds_its_own_sender` fails on the smtp half. That is expected: Task 1 stubs `mailbox.provider` for smtp by importing `imap.HunterImap` lazily, and Task 2's tests cover it. To keep Task 1 green on its own, Task 1 creates a minimal `imap.py` with the class definition from Task 2, Step 3 (constructor only, subclassing `sb.SmtpImapProvider`). Task 2 then adds its methods.

- [ ] **Step 2: Run the tests to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_mailbox.py`
Expected: an ERROR collecting, `ModuleNotFoundError: No module named 'hunter_outreach.mailbox'`.

- [ ] **Step 3: Write the code**

`keychain.py`: add a generic secret, and make `Tokens` one:

```python
class Secret:
    """One JSON secret in the keychain under a fixed name: a sign-in token or a mailbox password."""

    def __init__(self, name: str):
        self.name = name

    def load(self) -> dict | None:
        raw = get(self.name)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def save(self, data: dict) -> None:
        put(self.name, json.dumps(data))

    def forget(self) -> None:
        forget(self.name)


class Tokens(Secret):
    """Sellbird's token source for one Gmail address, kept in the keychain."""

    def __init__(self, address: str):
        super().__init__(f"gmail-token:{address.strip().lower()}")
```

`sb.py`: next to the Gmail import add:

```python
from sellbird.integrations.gmail import authorized_address as google_address  # noqa: E402
from sellbird.integrations.gmail import API_BASE as GMAIL_API, TOKEN_URL as GOOGLE_TOKEN_URL  # noqa: E402
from sellbird.integrations.microsoft import MicrosoftProvider  # noqa: E402
from sellbird.integrations.microsoft import GRAPH, authorized_address as microsoft_address  # noqa: E402
from sellbird.integrations.microsoft import _token_url as microsoft_token_url  # noqa: E402
from sellbird.integrations.microsoft import run_auth_flow as microsoft_auth_flow  # noqa: E402
from sellbird.integrations.smtp_mail import SmtpImapProvider, SmtpSettings, imap_problem  # noqa: E402
from sellbird.integrations.mail_provider import InboundMessage as _Inbound, looks_like_bounce  # noqa: E402,F401
```

`imap.py` (minimal for now; Task 2 completes it):

```python
"""A mailbox that speaks SMTP and IMAP, read without marking anything read (spec: HunterImap)."""

from __future__ import annotations

from . import sb


class HunterImap(sb.SmtpImapProvider):
    """Sellbird's SMTP+IMAP mailbox, sending as the owner. Reading is replaced in Task 2."""
```

`mailbox.py`:

```python
"""Which mailbox sends: Google, Microsoft or a password mailbox (SMTP and IMAP), and the Sellbird sender for it.

The record is the latest mailbox_connected or mailbox_disconnected event. Secrets are in the keychain only.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from hunter.store import log

from . import keychain, sb

KINDS = ("google", "microsoft", "smtp")
# Hunter AI's own sign-in apps (spec: owner decisions 1 and 2). Empty until the owner registers them; Google says an
# installed app's client secret is not confidential, and Microsoft's app is a public client with no secret.
GOOGLE_CLIENT_ID = ""
GOOGLE_CLIENT_SECRET = ""
MICROSOFT_CLIENT_ID = ""
MICROSOFT_TENANT = "common"
SECRET_NAMES = {"google": "gmail-token", "microsoft": "microsoft-token", "smtp": "smtp-password"}


def google_available() -> bool:
    return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)


def microsoft_available() -> bool:
    return bool(MICROSOFT_CLIENT_ID)


def secret(kind: str, address: str) -> keychain.Secret:
    if kind == "google":
        return keychain.Tokens(address)
    return keychain.Secret(f"{SECRET_NAMES[kind]}:{address.strip().lower()}")


def log_connected(con, kind: str, address: str, display_name: str = "", client: str = "builtin",
                  servers: dict | None = None, actor: str = "owner") -> dict:
    if kind not in KINDS:
        raise ValueError(f"'{kind}' is not a kind of mailbox Hunter connects.")
    payload = {"kind": kind, "address": address.strip().lower(), "display_name": " ".join(str(display_name).split()),
               "client": client}
    if kind == "smtp":
        payload["servers"] = {k: (servers or {})[k] for k in ("smtp_host", "smtp_port", "imap_host", "imap_port",
                                                              "username")}
    log(con, "mailbox_connected", actor, **payload)
    return payload


def _settings_address(con) -> str:
    from . import settings  # settings imports this module for its address check
    return str((settings.current(con) or {}).get("address") or "").strip().lower()


def record(con) -> dict | None:
    row = con.execute("SELECT type, payload FROM event WHERE type IN ('mailbox_connected', 'mailbox_disconnected')"
                      " ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return json.loads(row["payload"]) if row["type"] == "mailbox_connected" else None
    address = _settings_address(con)  # 0.1.x: Gmail connected with the owner's own client, before records existed
    if address and keychain.gmail_client() and keychain.Tokens(address).load() is not None:
        return {"kind": "google", "address": address, "display_name": "", "client": "own"}
    return None


def connected(con, s: dict | None) -> bool:
    r = record(con)
    if not s or not r or r["address"] != str(s.get("address", "")).strip().lower():
        return False
    if r["kind"] == "google" and google_client(con) is None:
        return False
    if r["kind"] == "microsoft" and not microsoft_available():
        return False
    return secret(r["kind"], r["address"]).load() is not None


def google_client(con) -> dict | None:
    r = record(con) or {}
    if r.get("client") == "own":
        return keychain.gmail_client()
    if google_available():
        return {"client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET}
    return keychain.gmail_client()


def provider(con, s: dict, transport=None):
    """The Sellbird sender for the connected mailbox, as the owner, or None when it is not connected."""
    if not connected(con, s):
        return None
    r = record(con)
    identity = sb.MailIdentity(address=r["address"], display_name=s["sender_name"])
    if r["kind"] == "google":
        client = google_client(con)
        env = SimpleNamespace(gmail_client_id=client["client_id"], gmail_client_secret=client["client_secret"])
        return sb.GmailProvider(SimpleNamespace(), env, transport, identity=identity, tokens=secret("google", r["address"]))
    if r["kind"] == "microsoft":
        env = SimpleNamespace(m365_client_id=MICROSOFT_CLIENT_ID, m365_tenant_id=MICROSOFT_TENANT)
        return sb.MicrosoftProvider(SimpleNamespace(), env, transport, identity=identity,
                                    tokens=secret("microsoft", r["address"]))
    from .imap import HunterImap
    servers = r["servers"]
    password = (secret("smtp", r["address"]).load() or {}).get("password", "")
    smtp = sb.SmtpSettings(host=servers["smtp_host"], username=servers["username"], password=password,
                           port=int(servers["smtp_port"]), imap_host=servers["imap_host"],
                           imap_port=int(servers["imap_port"]))
    return HunterImap(SimpleNamespace(), SimpleNamespace(), identity=identity, smtp=smtp)
```

If `sb.MicrosoftProvider` raises at construction because `SimpleNamespace()` lacks a field (for example `load_signature(config)` reading `config.channels`), use the same config object that `setup.gmail` uses today. `GmailProvider(SimpleNamespace(), ...)` already works, so the same object should. Find and fix this in Step 4 by running the test, not by guessing.

`setup.py`:
- `connected(s)` becomes a wrapper that opens nothing. Its callers pass `con`, so change the signature to `connected(con, s)` and return `mailbox.connected(con, s)`. Update the callers in `report.py` and `sendcheck.py`.
- `gmail(s)` keeps working for the cli and the existing tests. It becomes `def gmail(s, transport=None, con=None)`, which opens `store.connect()` when `con` is None and returns `mailbox.provider(con, s, transport)`.
- `connect_gmail`: after `keychain.put("gmail-client", ...)`, add `mailbox.log_connected(con, "google", s["address"], client="own", actor="owner")` before `con.commit()`.

`settings.py` `validate`:
- Change the address message to `"Give the email address the emails are sent from."`
- After the `EMAIL.match` check, add:

```python
    from . import mailbox
    linked = mailbox.record(con)
    if linked and linked["address"] != address:
        raise ValueError(f"Hunter is connected to {linked['address']}, not {address}. Connect that mailbox first, in "
                         "the dashboard's Setup, or keep the connected address.")
```

`report.py`:
- In `status`, set `ready["mailbox"] = setup.connected(con, s)`, then `ready["gmail"] = ready["mailbox"]`.
- In `_steps`, replace the first two tuples, keeping the order settings → mailbox. The settings step is reachable in either order.

```python
        (ready["mailbox"], "Connect the mailbox: send the owner to the dashboard's Setup (outreach_dashboard), where "
                           "they sign in with Google or Microsoft, or connect another email with an app password. "
                           "Only if the owner asks to do it in chat: outreach_connect_gmail with their own Google "
                           "client file (docs/setup-outreach.md, Own Google client).",
         "Next, connect your mailbox: open the dashboard (say “open the Hunter dashboard”) and use Setup → Connect "
         "your mailbox."),
        (ready["settings"], "Save the sender's details: preview save_outreach_settings with their name, the connected "
                            "address, postal address, daily limit, sending hours and time zone.",
         "Next, fill in your sending details under Setup: most are filled in from your mailbox."),
        (ready["domain"], "Check the sending domain with outreach_check_domain.",
         "Next, check your sending domain under Setup → Sending domain."),
```

Also:
- The `checklist` line uses `ready["mailbox"]`.
- The `sender_started` owner line becomes `"Next, start sending under Setup → Start sending."`, or for stale, `"Next, start the sender again under Setup → Start sending: it is not running after an update."`

`sendcheck.py:66`: `gmail_ok=setup.connected(con, s)`. Use the `con` already in scope there; read the function first. Keep its refusal text, but say "the mailbox" instead of "Gmail" in the owner sentence at line ~302.

`cli.py:55`: `return setup.gmail(s), s["address"]` stays (gmail now delegates).

- [ ] **Step 4: Run the new tests and the suites they touch**

Run: `uv run --project outreach pytest -q outreach/tests/test_mailbox.py outreach/tests/test_setup.py outreach/tests/test_report.py outreach/tests/test_settings.py outreach/tests/test_sendcheck.py outreach/tests/test_sender.py`
Expected: all pass. Where an old test asserts the old Gmail wording ("Connect Gmail", "Gmail or Google Workspace address"), update it to the new sentence. Where an old test calls `setup.connected(s)`, update it to `setup.connected(con, s)`. Do not weaken any other assertion.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach outreach/tests
git commit -s -m "feat: Know which mailbox sends: Google, Microsoft or a password mailbox

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: HunterImap, which reads without marking mail read and checks a thread for replies

**Files:**
- Modify: `outreach/hunter_outreach/imap.py`
- Test: `outreach/tests/test_imap.py` (new)

**Interfaces:**
- Consumes: `sb.SmtpImapProvider` (attributes `imap_host`, `imap_port`, `imap_user`, `imap_pass`, `identity`) and `sb.SmtpImapProvider._parse_rfc822(raw: bytes) -> InboundMessage | None` (a staticmethod).
- Produces:
  - `HunterImap.get_replies(limit=200) -> list[InboundMessage]`. It reads INBOX messages from the last `READ_DAYS = 7` days, never sets `\Seen`, and sets each message's `provider_id` to `f"{uidvalidity}:{uid}"`.
  - `HunterImap.thread_senders(message_id: str, to_email: str, since: date) -> list[str]`: lower-cased From addresses, raising on any failure.
  - `HunterImap.connect = staticmethod(imaplib.IMAP4_SSL)`, which tests replace.

- [ ] **Step 1: Write the failing tests** in `outreach/tests/test_imap.py`:

```python
from datetime import date
from types import SimpleNamespace

import pytest

from hunter_outreach import imap, sb

REPLY = (b"From: Pat Lee <pat@buyer.example>\r\nTo: sam@owner.example\r\nSubject: Re: hello\r\n"
         b"Message-ID: <r1@buyer.example>\r\nIn-Reply-To: <m1@owner.example>\r\n\r\nYes, tell me more.\r\n")


class FakeImap:
    """An IMAP server in memory: records every command; FETCH answers with REPLY."""

    def __init__(self, *a, refuse=None):
        self.commands, self.refuse = [], refuse or set()

    def login(self, user, password):
        self.commands.append(("login", user))

    def select(self, box, readonly=False):
        self.commands.append(("select", box, readonly))
        return "OK", [b"1"]

    def response(self, code):
        return "OK", [b"777"] if code == "UIDVALIDITY" else [None]

    def uid(self, command, *args):
        self.commands.append(("uid", command, *args))
        if command.upper() in self.refuse:
            return "NO", [b"refused"]
        if command.upper() == "SEARCH":
            return "OK", [b"41 42"]
        return "OK", [(b"41 (UID 41 BODY[] {%d}" % len(REPLY), REPLY), b")"]

    def logout(self):
        self.commands.append(("logout",))


def mailbox_with(fake):
    smtp = sb.SmtpSettings(host="smtp.mail.example", username="sam@owner.example", password="pw",
                           imap_host="imap.mail.example")
    box = imap.HunterImap(SimpleNamespace(), SimpleNamespace(),
                          identity=sb.MailIdentity(address="sam@owner.example", display_name="Sam"), smtp=smtp)
    box.connect = lambda host, port: fake
    return box


async def test_reading_the_inbox_never_marks_mail_read():
    fake = FakeImap()
    got = await mailbox_with(fake).get_replies()
    assert got and got[0].from_email == "pat@buyer.example" and got[0].provider_id == "777:41"
    flat = " ".join(" ".join(map(str, c)) for c in fake.commands)
    assert "SINCE" in flat and "BODY.PEEK[]" in flat
    assert "UNSEEN" not in flat and "\\Seen" not in flat and "STORE" not in flat.upper()
    assert ("select", "INBOX", True) in fake.commands  # read-only: the server cannot set \Seen on a FETCH


async def test_a_search_the_server_refuses_raises():
    with pytest.raises(Exception):
        await mailbox_with(FakeImap(refuse={"SEARCH"})).get_replies()


async def test_the_thread_check_finds_a_reply_by_its_headers_or_its_sender():
    fake = FakeImap()
    senders = await mailbox_with(fake).thread_senders("<m1@owner.example>", "pat@buyer.example", date(2026, 12, 1))
    assert senders == ["pat@buyer.example"]
    flat = " ".join(" ".join(map(str, c)) for c in fake.commands)
    assert "m1@owner.example" in flat and "pat@buyer.example" in flat and "01-Dec-2026" in flat


async def test_a_thread_check_that_cannot_search_raises():
    with pytest.raises(Exception):
        await mailbox_with(FakeImap(refuse={"SEARCH"})).thread_senders("<m1@owner.example>", "pat@buyer.example",
                                                                       date(2026, 12, 1))
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_imap.py`
Expected: FAIL. `get_replies` is Sellbird's `UNSEEN` reader (the assertion on `UNSEEN` fails), and `thread_senders` is missing (AttributeError).

- [ ] **Step 3: Write the code** in `imap.py`:

```python
"""A mailbox that speaks SMTP and IMAP, read without marking anything read.

Sellbird's SMTP+IMAP reader asks for UNSEEN mail and marks it seen: replies would vanish from the owner's view, and an
opt-out read just before a crash would be lost. Hunter reads the last 7 days read-only, like its Gmail and Microsoft
readers, and its reply handling already skips a message it has seen before.
"""

from __future__ import annotations

import asyncio
import imaplib
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parseaddr

from . import sb

READ_DAYS = 7
MAX_READ = 200
_UID = re.compile(rb"UID (\d+)")


def _imap_day(day: date) -> str:
    return day.strftime("%d-%b-%Y")


def _quoted(text: str) -> str:
    return '"' + str(text).replace("\\", "").replace('"', "") + '"'


class HunterImap(sb.SmtpImapProvider):
    connect = staticmethod(imaplib.IMAP4_SSL)

    def _open(self):
        conn = self.connect(self.imap_host, self.imap_port)
        conn.login(self.imap_user, self.imap_pass)
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise RuntimeError("The inbox could not be opened.")
        return conn

    @staticmethod
    def _search(conn, *criteria) -> list[bytes]:
        status, data = conn.uid("SEARCH", *criteria)
        if status != "OK":
            raise RuntimeError(f"The mail server refused a search ({status}).")
        return (data[0] or b"").split() if data else []

    def _read(self, limit: int) -> list:
        conn = self._open()
        try:
            validity = (conn.response("UIDVALIDITY")[1] or [b"0"])[0] or b"0"
            since = _imap_day(datetime.now(timezone.utc).date() - timedelta(days=READ_DAYS))
            out = []
            for uid in self._search(conn, "SINCE", since)[-limit:]:
                status, parts = conn.uid("FETCH", uid, "(UID BODY.PEEK[])")
                if status != "OK":
                    raise RuntimeError(f"The mail server refused to read a message ({status}).")
                for part in parts or []:
                    if isinstance(part, tuple):
                        message = self._parse_rfc822(part[1])
                        if message:
                            found = _UID.search(part[0])
                            message.provider_id = f"{validity.decode()}:{(found.group(1) if found else uid).decode()}"
                            out.append(message)
            return out
        finally:
            try:
                conn.logout()
            except Exception:
                pass

    async def get_replies(self, limit: int = MAX_READ) -> list:
        return await asyncio.to_thread(self._read, limit)

    def confirm_read(self) -> None:
        """Nothing to move on from: every read covers the last 7 days."""

    def _senders(self, message_id: str, to_email: str, since: date) -> list[str]:
        conn = self._open()
        try:
            mid = _quoted(message_id.strip())
            uids = set(self._search(conn, "OR", "HEADER", "In-Reply-To", mid, "HEADER", "References", mid))
            uids |= set(self._search(conn, "FROM", _quoted(to_email), "SINCE", _imap_day(since)))
            senders = []
            for uid in sorted(uids):
                status, parts = conn.uid("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM)])")
                if status != "OK":
                    raise RuntimeError(f"The mail server refused to read a message ({status}).")
                for part in parts or []:
                    if isinstance(part, tuple):
                        text = part[1].decode("utf-8", "replace")
                        address = parseaddr(text.partition(":")[2].strip())[1].strip().lower()
                        if address:
                            senders.append(address)
            return sorted(set(senders))
        finally:
            try:
                conn.logout()
            except Exception:
                pass

    async def thread_senders(self, message_id: str, to_email: str, since: date) -> list[str]:
        return await asyncio.to_thread(self._senders, message_id, to_email, since)
```

In the thread test, the fake answers FETCH with the whole REPLY message for the header fetch too. `partition(":")` on `From: Pat Lee <pat@buyer.example>\r\nTo:...` yields text that `parseaddr` reads as `pat@buyer.example`. If it does not, make the fake return only `b"From: Pat Lee <pat@buyer.example>\r\n\r\n"` when the fetch asks for `HEADER.FIELDS`, and parse with `email.message_from_bytes(part[1])["From"]`. That is the more robust parse, so prefer it:

```python
import email as _email
...
                        address = parseaddr(str(_email.message_from_bytes(part[1]).get("From") or ""))[1].strip().lower()
```

- [ ] **Step 4: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_imap.py outreach/tests/test_mailbox.py`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/imap.py outreach/tests/test_imap.py
git commit -s -m "feat: Read a password mailbox without marking mail read, and check its threads for replies

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Connecting: sign in with Google or Microsoft, find a password mailbox's servers, test and keep its password

**Files:**
- Modify: `outreach/hunter_outreach/mailbox.py`
- Test: `outreach/tests/test_mailbox_connect.py` (new)

**Interfaces:**
- Consumes (from Task 1): `secret`, `log_connected`, `google_available`, `microsoft_available`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`, `MICROSOFT_TENANT`. From Task 2: `imap.HunterImap`.
- Produces:
  - `class SignIn` with `start(kind) -> dict`, `state() -> dict` and the module-level `SIGN_IN = SignIn()`. A state is `{"state": "idle"|"waiting"|"connected"|"failed", "kind": str|None, "address": str|None, "message": str}`.
  - `whoami(kind, record, transport=None) -> tuple[str, str]`: (address, display name).
  - `find_servers(address, *, http=None, mx=None) -> dict`: always a dict. On success it has `smtp_host`, `smtp_port`, `imap_host`, `imap_port`, `provider_name`, `app_password_url`, `use` (`"password"`). For Microsoft it is `{"use": "microsoft", "message": ...}`. When nothing is found it is `{"use": "manual", "message": ...}`.
  - `connect_password(con, address, password, servers: dict, *, test=None) -> dict`: `{"connected": True, "address"}`, or raises ValueError with plain words.
  - `disconnect(con) -> dict`.

- [ ] **Step 1: Write the failing tests** in `outreach/tests/test_mailbox_connect.py`:

```python
import asyncio
import json
import threading

import httpx
import pytest

from hunter_outreach import keychain, mailbox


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


def test_signing_in_with_google_keeps_the_token_and_records_the_mailbox(con, apps, monkeypatch):
    def flow(client_id, client_secret, *, save, expected_address):
        assert client_id == "builtin.apps.example" and expected_address is None
        save({"refresh_token": "r-google"})
        return True

    sign_in = mailbox.SignIn(flows={"google": flow}, whoami=lambda kind, rec: ("Sam@Owner.example", "Sam Rivera"))
    assert sign_in.start("google")["state"] == "waiting"
    done = wait_for(sign_in, "connected")
    assert done["address"] == "sam@owner.example"
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "r-google"}
    record = mailbox.record(con)
    assert record["kind"] == "google" and record["client"] == "builtin" and record["display_name"] == "Sam Rivera"


def test_a_cancelled_sign_in_keeps_nothing(con, apps):
    sign_in = mailbox.SignIn(flows={"microsoft": lambda *a, **k: False}, whoami=lambda kind, rec: ("x@y.example", ""))
    sign_in.start("microsoft")
    assert "did not finish" in wait_for(sign_in, "failed")["message"]
    assert mailbox.record(con) is None


def test_a_second_sign_in_while_one_waits_is_refused(con, apps):
    release = threading.Event()

    def slow(*a, save, **k):
        release.wait(5)
        save({"refresh_token": "r"})
        return True

    sign_in = mailbox.SignIn(flows={"google": slow}, whoami=lambda kind, rec: ("sam@owner.example", ""))
    sign_in.start("google")
    with pytest.raises(ValueError, match="already waiting"):
        sign_in.start("google")
    release.set()
    wait_for(sign_in, "connected")


def test_a_sign_in_is_refused_while_hunter_has_no_app_for_it(con):
    with pytest.raises(ValueError, match="not available in this version yet"):
        mailbox.SignIn().start("google")


def test_known_providers_need_no_lookup():
    found = mailbox.find_servers("sam@gmail.com", http=None, mx=lambda d: [])
    assert found["use"] == "password" and found["smtp_host"] == "smtp.gmail.com"
    assert found["app_password_url"].startswith("https://myaccount.google.com/apppasswords")
    assert mailbox.find_servers("sam@outlook.com", mx=lambda d: [])["use"] == "microsoft"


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


def test_mx_records_on_google_or_microsoft_are_recognised():
    none = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    assert mailbox.find_servers("sam@co.example", http=none, mx=lambda d: ["aspmx.l.google.com."])["smtp_host"] == "smtp.gmail.com"
    assert mailbox.find_servers("sam@co.example", http=none,
                                mx=lambda d: ["co-example.mail.protection.outlook.com."])["use"] == "microsoft"
    assert mailbox.find_servers("sam@co.example", http=none, mx=lambda d: [])["use"] == "manual"


SERVERS = {"smtp_host": "smtp.mail.example", "smtp_port": 587, "imap_host": "imap.mail.example", "imap_port": 993}


def test_a_password_that_works_is_kept_in_the_keychain_only(con):
    async def ok(box):
        return True, "fine"

    out = mailbox.connect_password(con, "Sam@owner.example", "app-pass-123", SERVERS, test=ok)
    assert out == {"connected": True, "address": "sam@owner.example"}
    assert mailbox.secret("smtp", "sam@owner.example").load() == {"password": "app-pass-123"}
    rows = [r["payload"] for r in con.execute("SELECT payload FROM event")]
    assert rows and all("app-pass-123" not in r for r in rows)


def test_a_password_that_fails_keeps_nothing_and_never_repeats_it(con):
    async def bad(box):
        return False, "SMTP OK but IMAP login failed: [AUTHENTICATIONFAILED] app-pass-123 rejected"

    with pytest.raises(ValueError) as said:
        mailbox.connect_password(con, "sam@owner.example", "app-pass-123", SERVERS, test=bad)
    assert "app-pass-123" not in str(said.value)
    assert mailbox.secret("smtp", "sam@owner.example").load() is None and mailbox.record(con) is None


def test_disconnecting_forgets_the_secret(con):
    async def ok(box):
        return True, "fine"

    mailbox.connect_password(con, "sam@owner.example", "pw-1", SERVERS, test=ok)
    mailbox.disconnect(con)
    assert mailbox.record(con) is None and mailbox.secret("smtp", "sam@owner.example").load() is None
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_mailbox_connect.py`
Expected: FAIL with `AttributeError: module 'hunter_outreach.mailbox' has no attribute 'SignIn'`.

- [ ] **Step 3: Write the code.** Append to `mailbox.py`:

```python
import asyncio
import contextlib
import sys
import threading
import xml.etree.ElementTree as ET

import httpx

from hunter import store

USER_AGENT = "Hunter-outreach (mail settings lookup)"
AUTOCONFIG = "https://autoconfig.thunderbird.net/v1.1/{domain}"
NOT_YET = "Signing in with {name} is not available in this version yet. Use Other email, with an app password."
WAITING = "Waiting for you to sign in in your browser…"
NAMES = {"google": "Google", "microsoft": "Microsoft"}
MICROSOFT_ONLY = ("This address is on Microsoft, which no longer accepts passwords for other apps. Use Sign in with "
                  "Microsoft.")
MANUAL = "Hunter could not find this provider's mail servers. Enter them below: your provider's help pages list them."
# Common providers: (smtp_host, smtp_port, imap_host, imap_port, name, where to make an app password).
KNOWN = {
    "gmail.com": ("smtp.gmail.com", 587, "imap.gmail.com", 993, "Gmail", "https://myaccount.google.com/apppasswords"),
    "icloud.com": ("smtp.mail.me.com", 587, "imap.mail.me.com", 993, "iCloud Mail", "https://account.apple.com"),
    "yahoo.com": ("smtp.mail.yahoo.com", 587, "imap.mail.yahoo.com", 993, "Yahoo Mail",
                  "https://login.yahoo.com/account/security"),
    "fastmail.com": ("smtp.fastmail.com", 587, "imap.fastmail.com", 993, "Fastmail",
                     "https://app.fastmail.com/settings/security/apps"),
    "zoho.com": ("smtp.zoho.com", 587, "imap.zoho.com", 993, "Zoho Mail", "https://accounts.zoho.com/home#security"),
    "aol.com": ("smtp.aol.com", 587, "imap.aol.com", 993, "AOL Mail", "https://login.aol.com/account/security"),
}
KNOWN["googlemail.com"] = KNOWN["gmail.com"]
KNOWN["me.com"] = KNOWN["mac.com"] = KNOWN["icloud.com"]
MICROSOFT_DOMAINS = ("outlook.com", "hotmail.com", "live.com", "msn.com")
MX_KNOWN = {"google.com": "gmail.com", "googlemail.com": "gmail.com", "zoho.com": "zoho.com",
            "messagingengine.com": "fastmail.com", "icloud.com": "icloud.com", "yahoodns.net": "yahoo.com"}


def _token_now(kind: str, refresh: dict, transport=None) -> str:
    """One fresh access token from the refresh token just kept, to ask whose mailbox it is."""
    if kind == "google":
        url, data = sb.GOOGLE_TOKEN_URL, {"client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET}
    else:
        url, data = sb.microsoft_token_url(MICROSOFT_TENANT), {"client_id": MICROSOFT_CLIENT_ID}
    with httpx.Client(timeout=30, transport=transport) as client:
        answer = client.post(url, data={**data, "grant_type": "refresh_token", "refresh_token": refresh["refresh_token"]})
    answer.raise_for_status()
    return answer.json()["access_token"]


def whoami(kind: str, refresh: dict, transport=None) -> tuple[str, str]:
    """(address, display name) of the account that just signed in. The name is '' when the provider will not say."""
    token = _token_now(kind, refresh, transport)
    headers = {"Authorization": f"Bearer {token}"}
    if kind == "google":
        address = sb.google_address(token, transport)
        name = ""
        with contextlib.suppress(Exception), httpx.Client(timeout=30, transport=transport) as client:
            for alias in client.get(f"{sb.GMAIL_API}/settings/sendAs", headers=headers).json().get("sendAs") or []:
                if alias.get("isPrimary"):
                    name = str(alias.get("displayName") or "")
        return address, name
    with httpx.Client(timeout=30, transport=transport) as client:
        me = client.get(f"{sb.GRAPH}/me", params={"$select": "mail,userPrincipalName,displayName"}, headers=headers)
    me.raise_for_status()
    data = me.json()
    return (str(data.get("mail") or data.get("userPrincipalName") or "").strip().lower(),
            str(data.get("displayName") or ""))


def _google_flow(*, save):
    return sb.run_auth_flow(GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, save=save, expected_address=None)


def _microsoft_flow(*, save):
    return sb.microsoft_auth_flow(MICROSOFT_CLIENT_ID, MICROSOFT_TENANT, save=save, expected_address=None)


class SignIn:
    """One Google or Microsoft sign-in at a time, run in a thread; the dashboard asks for its state."""

    def __init__(self, flows=None, whoami=whoami):
        self._flows = flows
        self._whoami = whoami
        self._lock = threading.Lock()
        self._state = {"state": "idle", "kind": None, "address": None, "message": ""}

    def state(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _set(self, **changes) -> None:
        with self._lock:
            self._state = {**self._state, **changes}

    def start(self, kind: str) -> dict:
        if kind not in NAMES:
            raise ValueError("Sign in with Google or Microsoft; other mail connects with a password.")
        if self._flows is None and not (google_available() if kind == "google" else microsoft_available()):
            raise ValueError(NOT_YET.format(name=NAMES[kind]))
        if not keychain.available():
            raise keychain.Unavailable()
        with self._lock:
            if self._state["state"] == "waiting":
                raise ValueError("A sign-in is already waiting in your browser. Finish it there, or wait a few minutes.")
            self._state = {"state": "waiting", "kind": kind, "address": None, "message": WAITING}
        threading.Thread(target=self._run, args=(kind,), daemon=True).start()
        return self.state()

    def _run(self, kind: str) -> None:
        held: dict = {}
        try:
            flows = self._flows or {"google": lambda *a, save, **k: _google_flow(save=save),
                                    "microsoft": lambda *a, save, **k: _microsoft_flow(save=save)}
            with contextlib.redirect_stdout(sys.stderr):  # Sellbird prints progress
                if kind == "google":
                    ok = flows[kind](GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, save=held.update, expected_address=None)
                else:
                    ok = flows[kind](MICROSOFT_CLIENT_ID, MICROSOFT_TENANT, save=held.update, expected_address=None)
            if not ok or not held.get("refresh_token"):
                self._set(state="failed", message=f"The {NAMES[kind]} sign-in did not finish. Try again.")
                return
            address, name = self._whoami(kind, held)
            address = address.strip().lower()
            if not address:
                self._set(state="failed", message=f"{NAMES[kind]} did not say which mailbox signed in. Try again.")
                return
            secret(kind, address).save(held)
            with contextlib.closing(store.connect()) as con:
                if kind == "google":
                    keychain.forget("gmail-client")  # Hunter's own app from now on
                log_connected(con, kind, address, display_name=name, client="builtin")
                con.commit()
            self._set(state="connected", address=address, message=f"Connected as {address}.")
        except Exception as error:  # noqa: BLE001  (said as a sentence; never a token)
            self._set(state="failed", message=f"The {NAMES[kind]} sign-in failed ({type(error).__name__}). Try again.")


SIGN_IN = SignIn()


def _mx_hosts(domain: str) -> list[str]:
    import dns.resolver
    try:
        return [str(r.exchange).lower() for r in dns.resolver.resolve(domain, "MX")]
    except Exception:  # noqa: BLE001  (no MX answer: the lookup goes on without it)
        return []


def _known(domain: str) -> dict | None:
    if domain in MICROSOFT_DOMAINS:
        return {"use": "microsoft", "message": MICROSOFT_ONLY}
    if domain in KNOWN:
        smtp_host, smtp_port, imap_host, imap_port, name, url = KNOWN[domain]
        return {"use": "password", "smtp_host": smtp_host, "smtp_port": smtp_port, "imap_host": imap_host,
                "imap_port": imap_port, "provider_name": name, "app_password_url": url}
    return None


def _autoconfig(domain: str, http) -> dict | None:
    try:
        answer = http.get(AUTOCONFIG.format(domain=domain), headers={"User-Agent": USER_AGENT}, timeout=10)
        if answer.status_code != 200:
            return None
        root = ET.fromstring(answer.text)
    except Exception:  # noqa: BLE001  (unreachable or not XML: the owner types the servers)
        return None
    imap = root.find(".//incomingServer[@type='imap']")
    smtp = root.find(".//outgoingServer[@type='smtp']")
    if imap is None or smtp is None:
        return None
    name = root.findtext(".//displayName") or domain
    return {"use": "password", "smtp_host": smtp.findtext("hostname"), "smtp_port": int(smtp.findtext("port") or 587),
            "imap_host": imap.findtext("hostname"), "imap_port": int(imap.findtext("port") or 993),
            "provider_name": name, "app_password_url": ""}


def find_servers(address: str, *, http=None, mx=_mx_hosts) -> dict:
    """The mail servers for an address. Only its domain is sent anywhere."""
    domain = str(address).strip().lower().rpartition("@")[2]
    if not domain or "." not in domain:
        raise ValueError("Enter the whole email address, like you@company.com.")
    if found := _known(domain):
        return found
    for host in mx(domain):
        base = ".".join(host.rstrip(".").split(".")[-2:])
        if host.rstrip(".").endswith("mail.protection.outlook.com"):
            return {"use": "microsoft", "message": MICROSOFT_ONLY}
        if base in MX_KNOWN:
            return {**_known(MX_KNOWN[base]), "provider_name": f"{_known(MX_KNOWN[base])['provider_name']} ({domain})"}
    own = http is None
    http = http or httpx.Client(follow_redirects=True)
    try:
        return _autoconfig(domain, http) or {"use": "manual", "message": MANUAL}
    finally:
        if own:
            http.close()


def _port(value, default: int) -> int:
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise ValueError("A port is a number, such as 587 or 993.") from None
    if not 1 <= port <= 65535:
        raise ValueError("A port is a number from 1 to 65535.")
    return port or default


def connect_password(con, address: str, password: str, servers: dict, *, test=None) -> dict:
    """Test sending and reading, then keep the password in the keychain. Nothing is kept when the test fails."""
    from .imap import HunterImap

    address = str(address).strip().lower()
    if "@" not in address:
        raise ValueError("Enter the whole email address, like you@company.com.")
    if not password:
        raise ValueError("Enter the app password.")
    host, imap_host = str(servers.get("smtp_host") or "").strip(), str(servers.get("imap_host") or "").strip()
    if not host or not imap_host:
        raise ValueError("Enter the sending (SMTP) and reading (IMAP) servers.")
    if not keychain.available():
        raise keychain.Unavailable()
    public = {"smtp_host": host, "smtp_port": _port(servers.get("smtp_port") or 587, 587), "imap_host": imap_host,
              "imap_port": _port(servers.get("imap_port") or 993, 993), "username": address}
    box = HunterImap(SimpleNamespace(), SimpleNamespace(), identity=sb.MailIdentity(address=address, display_name=""),
                     smtp=sb.SmtpSettings(host=host, username=address, password=password, port=public["smtp_port"],
                                          imap_host=imap_host, imap_port=public["imap_port"]))
    ok, detail = asyncio.run((test or (lambda b: b.test_connection()))(box))
    if not ok:
        said = str(detail).replace(password, "•••") if password else str(detail)
        raise ValueError(f"Hunter could not sign in to {address}. {said[:300]}")
    secret("smtp", address).save({"password": password})
    log_connected(con, "smtp", address, servers=public)
    con.commit()
    return {"connected": True, "address": address}


def disconnect(con) -> dict:
    r = record(con)
    if not r:
        return {"disconnected": False}
    secret(r["kind"], r["address"]).forget()
    log(con, "mailbox_disconnected", "owner", kind=r["kind"], address=r["address"])
    con.commit()
    return {"disconnected": True, "address": r["address"]}
```

Notes the implementer must respect:
- `connect_password` uses `asyncio.run`, so it must be called from a thread with no running loop. The dashboard route (Task 5) calls it through `asyncio.to_thread`. Tests call it directly.
- `SignIn._run`'s fake flows in the tests take `(client_id, client_secret_or_tenant, *, save, expected_address)`. The default flows wrap Sellbird's two different signatures. Keep both shapes.
- `find_servers`' `mx` default is the real resolver. The conftest `no_real_dns` fixture fails any test that reaches it, so every test passes `mx=`.

- [ ] **Step 4: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_mailbox_connect.py outreach/tests/test_mailbox.py outreach/tests/test_imap.py`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/mailbox.py outreach/tests/test_mailbox_connect.py
git commit -s -m "feat: Sign in with Google or Microsoft, or connect any email with an app password

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: The sender sends from and checks threads in any kind of mailbox

**Files:**
- Modify: `outreach/hunter_outreach/sender.py`, `outreach/hunter_outreach/mailbox.py` (add `thread_senders`)
- Test: `outreach/tests/test_sender_mailboxes.py` (new). `outreach/tests/test_sender.py` stays green.

**Interfaces:**
- Consumes: `mailbox.provider(con, s)` and `mailbox.record(con)` from Task 1; `HunterImap.thread_senders(message_id, to_email, since)` from Task 2; `sb.thread_senders(gmail, ref)`.
- Produces: `async mailbox.thread_senders(box, first: dict, to_email: str) -> list[str]`, where `first` has `message_id`, `thread_ref` and `sent_at`. It raises when it cannot tell.

- [ ] **Step 1: Write the failing tests** in `outreach/tests/test_sender_mailboxes.py`:

```python
from datetime import date

import httpx
import pytest

from hunter_outreach import imap, mailbox, sb


class FakeGraph:
    def __init__(self, senders):
        self.senders = senders

    def __call__(self, request: httpx.Request):
        assert "conversationId eq 'conv-1'" in request.url.params.get("$filter", "")
        return httpx.Response(200, json={"value": [{"from": {"emailAddress": {"address": a}}} for a in self.senders]})


async def test_microsoft_threads_are_read_by_conversation(monkeypatch):
    box = sb.MicrosoftProvider(None, type("E", (), {"m365_client_id": "id", "m365_tenant_id": "common"})(),
                               httpx.MockTransport(FakeGraph(["Sam@owner.example", "pat@buyer.example"])))

    async def token():
        return "t"

    monkeypatch.setattr(box, "_token", token)
    got = await mailbox.thread_senders(box, {"thread_ref": "conv-1"}, "pat@buyer.example")
    assert got == ["pat@buyer.example", "sam@owner.example"]


async def test_password_mailbox_threads_use_the_first_email_s_message_id_and_day():
    asked = {}

    class Box(imap.HunterImap):
        def __init__(self):
            pass

        async def thread_senders(self, message_id, to_email, since):
            asked.update(mid=message_id, to=to_email, since=since)
            return ["pat@buyer.example"]

    got = await mailbox.thread_senders(Box(), {"message_id": "<m1@owner.example>", "thread_ref": "<m1@owner.example>",
                                               "sent_at": "2026-12-01T15:00:00"}, "pat@buyer.example")
    assert got == ["pat@buyer.example"]
    assert asked == {"mid": "<m1@owner.example>", "to": "pat@buyer.example", "since": date(2026, 12, 1)}


async def test_a_password_mailbox_thread_with_no_sent_day_cannot_be_checked():
    class Box(imap.HunterImap):
        def __init__(self):
            pass

    with pytest.raises(ValueError):
        await mailbox.thread_senders(Box(), {"message_id": "<m1@owner.example>"}, "pat@buyer.example")


async def test_the_cycle_pauses_in_plain_words_when_no_mailbox_is_connected(con):
    from conftest import save_settings
    from hunter_outreach import sender

    save_settings(con)
    con.commit()
    out = await sender.cycle()
    assert out["paused"]
    st = await sb.state()
    assert await st.get_setting("sending_paused") == ("The mailbox is not connected, or its sign-in was lost. Connect "
                                                     "it again in the dashboard's Setup.")
```

Also add, in this file, one end-to-end send through a fake password mailbox. Look in `outreach/tests/test_sender.py` for the helper that seeds one approved first email and runs `sender.cycle(gmail=fake, ...)`, and reuse it with a fake object that has `is_configured()`, `send_email`, `get_replies` and `confirm_read`. Assert that the `email_sent` action records `"provider": "smtp"` when the record's kind is smtp. Name the test `test_an_email_sent_from_a_password_mailbox_is_logged_as_smtp`.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_sender_mailboxes.py`
Expected: FAIL with `AttributeError: ... no attribute 'thread_senders'`, and the pause sentence still says Gmail.

- [ ] **Step 3: Write the code**

`mailbox.py`:

```python
async def thread_senders(box, first: dict, to_email: str) -> list[str]:
    """Who has written in the first email's thread, lower-cased, or raise when it cannot be read in full."""
    from datetime import date as _date

    from .imap import HunterImap

    if isinstance(box, HunterImap):
        mid = str(first.get("message_id") or first.get("thread_ref") or "")
        sent = str(first.get("sent_at") or "")[:10]
        if not mid or not sent:
            raise ValueError("The first email's message id or day is missing")
        return await box.thread_senders(mid, to_email, _date.fromisoformat(sent))
    if isinstance(box, sb.MicrosoftProvider):
        ref = str(first.get("thread_ref") or "")
        if not ref:
            raise ValueError("The first email has no conversation id")
        quoted = ref.replace("'", "''")
        url = f"{sb.GRAPH}/me/messages"
        params = {"$filter": f"conversationId eq '{quoted}'", "$select": "from", "$top": "50"}
        senders, pages = set(), 0
        token = await box._token()
        async with httpx.AsyncClient(timeout=30, transport=box._transport) as client:
            while url and pages < 10:
                answer = await client.get(url, params=params, headers={"Authorization": f"Bearer {token}"})
                answer.raise_for_status()
                data = answer.json()
                for message in data.get("value") or []:
                    address = (((message or {}).get("from") or {}).get("emailAddress") or {}).get("address") or ""
                    if address:
                        senders.add(str(address).strip().lower())
                url, params, pages = data.get("@odata.nextLink"), None, pages + 1
        if url:
            raise RuntimeError("The conversation is longer than Hunter reads")
        return sorted(senders)
    return await sb.thread_senders(box, str(first.get("thread_ref") or ""))
```

`sender.py`:
- `cycle(*, gmail=None, ...)`: keep the parameter name `gmail` (existing tests pass it). Use `gmail = gmail or mailbox.provider(con, s)`. Replace the pause sentence and the return with:

```python
NOT_CONNECTED = "The mailbox is not connected, or its sign-in was lost. Connect it again in the dashboard's Setup."
...
            if not paused:
                await pause(con, st, NOT_CONNECTED)
            return {"paused": paused or "The mailbox is not connected"}
```

- `send_due`: the first-email query adds `sent_at`, as `SELECT message_id, thread_ref, sent_at FROM outbox ...`.
- `_thread_hold`:
  - the missing-ref sentence becomes `"Hunter has no thread for the first email, so it cannot check for a reply"`;
  - the ref check is `if not (first.get("thread_ref") or first.get("message_id")):`;
  - the call becomes `senders = await mailbox.thread_senders(gmail, first, item["to_email"])`;
  - the error sentence becomes `f"The thread could not be read ({type(error).__name__}), so the follow-up waits"`.
- The `email_sent` log: `"provider": PROVIDER_NAMES.get(getattr(gmail, "name", ""), "gmail")`, with `PROVIDER_NAMES = {"gmail": "gmail", "microsoft": "microsoft", "smtp": "smtp"}`. Sellbird's providers set `name` to those strings; check `GmailProvider.name` and adjust the map if it differs.
- Update the module docstring's first lines from "Gmail" to "the mailbox".

- [ ] **Step 4: Run the sender suites**

Run: `uv run --project outreach pytest -q outreach/tests/test_sender_mailboxes.py outreach/tests/test_sender.py outreach/tests/test_replies.py`
Expected: all pass. Where an existing test asserts the old Gmail pause or thread sentences, update only that string.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach outreach/tests
git commit -s -m "feat: Send and check follow-up threads from a Google, Microsoft or password mailbox

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Dashboard routes and the Setup page's data

**Files:**
- Modify: `outreach/hunter_outreach/dashboard/app.py` (routes), `outreach/hunter_outreach/dashboard/api.py` (`SETUP_STEPS`, `setup_page`, `ALLOWED`, words)
- Test: `outreach/tests/test_dashboard_mailbox.py` (new). Update `test_dashboard_api.py` and `test_dashboard_write.py` where they assert the old steps or `ALLOWED`.

**Interfaces:**
- Consumes: `mailbox.SIGN_IN`, `find_servers`, `connect_password`, `disconnect`, `record`, `google_available`, `microsoft_available` (Tasks 1 and 3); `setup.check_domain(con)`.
- Produces:
  - HTTP routes, all POST/GET JSON, pane only:
    - `POST /api/mailbox/sign-in {kind}` → the state dict
    - `GET /api/mailbox/sign-in` → the state dict
    - `POST /api/mailbox/servers {address}` → the `find_servers` dict
    - `POST /api/mailbox/password {address, password, smtp_host, smtp_port, imap_host, imap_port}` → `{connected, address}`
    - `POST /api/mailbox/disconnect` → `{disconnected, address?}`
    - `POST /api/domain/check` → the `check_domain` dict
  - `api.setup_page(con)["mailbox"] = {"kind", "address", "display_name", "connected", "google_available", "microsoft_available", "sign_in"}`, with `kind`, `address` and `display_name` None when nothing is connected.
  - `api.SETUP_STEPS` keys, in order: `mailbox`, `settings`, `domain`, `sender_started`, `checks`, `target`.
  - `api.ALLOWED` includes `start_sender`.

- [ ] **Step 1: Write the failing tests.** Open `outreach/tests/test_dashboard_write.py` and copy how it builds a signed-in pane client (a Starlette `TestClient` with a pane session) and a client with only the owner token. Then write `outreach/tests/test_dashboard_mailbox.py` with these tests, using those same helpers:

```python
# (imports and the pane()/owner_token() helpers copied from test_dashboard_write.py)
from hunter_outreach import mailbox


def test_mailbox_routes_are_for_the_signed_in_pane_only(app_clients):
    pane, token_only = app_clients
    for path in ("/api/mailbox/sign-in", "/api/mailbox/servers", "/api/mailbox/password", "/api/mailbox/disconnect",
                 "/api/domain/check"):
        assert token_only.post(path, json={}).status_code == 403


def test_the_password_is_never_in_an_event_a_response_or_an_error(app_clients, con, monkeypatch):
    pane, _ = app_clients

    async def bad(box):
        return False, "IMAP login failed for sam@owner.example with hunter-pw-999"

    real = mailbox.connect_password
    monkeypatch.setattr(mailbox, "connect_password", lambda c, a, p, s, test=None: real(c, a, p, s, test=bad))
    answer = pane.post("/api/mailbox/password", json={"address": "sam@owner.example", "password": "hunter-pw-999",
                                                      "smtp_host": "smtp.mail.example", "imap_host": "imap.mail.example"})
    assert answer.status_code == 400 and "hunter-pw-999" not in answer.text

    async def ok(box):
        return True, "fine"

    monkeypatch.setattr(mailbox, "connect_password", lambda c, a, p, s, test=None: real(c, a, p, s, test=ok))
    answer = pane.post("/api/mailbox/password", json={"address": "sam@owner.example", "password": "hunter-pw-999",
                                                      "smtp_host": "smtp.mail.example", "imap_host": "imap.mail.example"})
    assert answer.status_code == 200 and "hunter-pw-999" not in answer.text
    setup = pane.get("/api/setup")
    assert setup.json()["mailbox"]["connected"] is False  # no settings saved yet
    assert setup.json()["mailbox"]["kind"] == "smtp" and "hunter-pw-999" not in setup.text
    assert all("hunter-pw-999" not in r["payload"] for r in con.execute("SELECT payload FROM event"))


def test_the_setup_page_lists_the_four_sending_steps_first_and_says_when_sign_in_is_not_available(app_clients):
    pane, _ = app_clients
    d = pane.get("/api/setup").json()
    assert [s["key"] for s in d["steps"]] == ["mailbox", "settings", "domain", "sender_started", "checks", "target"]
    assert d["mailbox"]["google_available"] is False and d["mailbox"]["microsoft_available"] is False
    assert d["mailbox"]["sign_in"]["state"] == "idle"
    refused = pane.post("/api/mailbox/sign-in", json={"kind": "google"})
    assert refused.status_code == 400 and "not available in this version yet" in refused.json()["message"]


def test_start_sender_can_be_previewed_in_the_dashboard(app_clients):
    pane, _ = app_clients
    answer = pane.post("/api/preview", json={"action": "start_sender", "inputs": {}})
    assert answer.status_code == 200 and answer.json()["will_happen"]


def test_finding_servers_for_a_known_provider(app_clients):
    pane, _ = app_clients
    found = pane.post("/api/mailbox/servers", json={"address": "sam@gmail.com"}).json()
    assert found["smtp_host"] == "smtp.gmail.com"
```

The fixture `app_clients` is whatever `test_dashboard_write.py` uses. If it has a different name, use that name, and make the `con` fixture share the same `HUNTER_HOME` as the app, as that file does.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_mailbox.py`
Expected: FAIL. The routes 404 and the steps list is the old one.

- [ ] **Step 3: Write the code**

`api.py`:

```python
SETUP_STEPS = (
    ("mailbox", "Connect your mailbox", "Here, under Connect your mailbox."),
    ("settings", "Your sending details", "Here, under Your sending details."),
    ("domain", "Sending domain", "Here: it is checked on its own once your details are saved."),
    ("sender_started", "Start sending", "Here, under Start sending."),
    ("checks", "Fit checks", "In chat: say “set up my fit checks”."),
    ("target", "A plan or a target", "In chat: say “make a plan”."),
)
ALLOWED = ("approve_emails", "save_outreach_settings", "save_needs", "resume_outreach", "start_sender")
```

Delete `GMAIL_HOW`. In `setup_page`, replace the `"gmail": {...}` entry with:

```python
            "mailbox": _mailbox(con, status),
```

and add:

```python
def _mailbox(con, status: dict) -> dict:
    r = mailbox.record(con) or {}
    return {"kind": r.get("kind"), "address": r.get("address"), "display_name": r.get("display_name") or None,
            "connected": bool(status["setup"]["mailbox"]), "google_available": mailbox.google_available(),
            "microsoft_available": mailbox.microsoft_available(), "sign_in": mailbox.SIGN_IN.state()}
```

Import `mailbox` in the `from .. import ...` line. Check `_missing_step` and `home()`, which read `status["setup"]` keys: they must use `mailbox` where they used `gmail`.

`app.py`, next to `preview_action`:

```python
@answer
async def mailbox_sign_in(request: Request):
    if refused := _pane_only(request):
        return refused
    if request.method == "GET":
        return mailbox.SIGN_IN.state()
    return mailbox.SIGN_IN.start(str((await body(request)).get("kind") or ""))


@answer
async def mailbox_servers(request: Request):
    if refused := _pane_only(request):
        return refused
    address = str((await body(request)).get("address") or "")
    return await asyncio.to_thread(mailbox.find_servers, address)


@answer
async def mailbox_password(request: Request):
    if refused := _pane_only(request):
        return refused
    given = await body(request)
    servers = {k: given.get(k) for k in ("smtp_host", "smtp_port", "imap_host", "imap_port")}

    def job():
        with closing(store.connect()) as con:
            return mailbox.connect_password(con, str(given.get("address") or ""), str(given.get("password") or ""),
                                            servers)

    return await asyncio.to_thread(job)


@answer
async def mailbox_disconnect(request: Request):
    if refused := _pane_only(request):
        return refused
    with closing(store.connect()) as con:
        return mailbox.disconnect(con)


@answer
async def domain_check(request: Request):
    if refused := _pane_only(request):
        return refused
    with closing(store.connect()) as con:
        return await setup.check_domain(con)
```

Add these routes to `API_ROUTES`:

```python
    Route("/api/mailbox/sign-in", mailbox_sign_in, methods=["GET", "POST"]),
    Route("/api/mailbox/servers", mailbox_servers, methods=["POST"]),
    Route("/api/mailbox/password", mailbox_password, methods=["POST"]),
    Route("/api/mailbox/disconnect", mailbox_disconnect, methods=["POST"]),
    Route("/api/domain/check", domain_check, methods=["POST"]),
```

Import `mailbox` and `setup` from `..`. `asyncio` is already imported. `answer` turns a ValueError into a 400 with its message, and `connect_password` has already removed the password from that message.

- [ ] **Step 4: Run the dashboard suites**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_mailbox.py outreach/tests/test_dashboard_api.py outreach/tests/test_dashboard_write.py outreach/tests/test_dashboard_app.py`
Expected: all pass. Update old assertions only where they name the old steps, the `gmail` key or the four-action `ALLOWED`.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/dashboard outreach/tests
git commit -s -m "feat: Dashboard routes to connect a mailbox, check the domain and start sending

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: The guided Setup flow in the dashboard page

**Files:**
- Modify:
  - `outreach/hunter_outreach/dashboard/web/setup.js` (checklist tab becomes the four cards; sending tab's Gmail card becomes a Mailbox card);
  - `outreach/hunter_outreach/dashboard/web/bridge.js` (`viaFetch` gains the new calls);
  - `outreach/hunter_outreach/dashboard/web/app.css` (a few classes);
  - `outreach/hunter_outreach/dashboard/web/pages.js` if `canSend` reads `d.gmail`.
- Test: `outreach/tests/test_dashboard_render.py` (new tests, using that file's existing render helper).

**Interfaces:**
- Consumes: Task 5's routes and the `setup_page` data shape.
- Produces (JS):
  - `mailboxCall(path, data)`, which in pane mode posts through `postJson`/`fetchJson`. In app mode it throws `new Error('Connect your mailbox in the dashboard window.')`.
  - Card functions `mailboxCard(d)`, `detailsCard(d)`, `domainCard(d)`, `startCard(d)`.
  - `getReadyFlow(d)` returns the list of cards.

- [ ] **Step 1: Write the failing render tests.** Read `outreach/tests/test_dashboard_render.py` first: it renders a page with given `/api/setup` data in a fake DOM and gives back text, buttons and fields. Add:

```python
SETUP_BASE = {  # the smallest /api/setup answer the page draws; copy the rest of the keys from an existing setup test
    "steps": [{"key": k, "label": l, "done": False, "where": ""} for k, l in (
        ("mailbox", "Connect your mailbox"), ("settings", "Your sending details"), ("domain", "Sending domain"),
        ("sender_started", "Start sending"), ("checks", "Fit checks"), ("target", "A plan or a target"))],
    "mailbox": {"kind": None, "address": None, "display_name": None, "connected": False, "google_available": False,
                "microsoft_available": False, "sign_in": {"state": "idle", "kind": None, "address": None, "message": ""}},
}


def test_the_first_card_offers_google_microsoft_and_other_email_with_sign_in_disabled_until_available(render_setup):
    page = render_setup(SETUP_BASE)
    assert "Connect your mailbox" in page.text
    assert page.button("Sign in with Google").disabled and page.button("Sign in with Microsoft").disabled
    assert "Not available in this version yet" in page.text
    assert not page.button("Other email").disabled


def test_once_connected_the_details_card_is_prefilled_and_the_address_is_fixed(render_setup):
    d = {**SETUP_BASE, "mailbox": {**SETUP_BASE["mailbox"], "kind": "microsoft", "address": "sam@owner.example",
                                   "display_name": "Sam Rivera", "connected": False}}
    d["steps"][0]["done"] = True
    page = render_setup(d)
    assert page.field("f-address").value == "sam@owner.example" and page.field("f-address").readonly
    assert page.field("f-sender_name").value == "Sam Rivera"
    assert page.field("f-daily_limit").value == "20"


def test_inside_claude_the_mailbox_card_sends_the_owner_to_the_dashboard_window(render_setup_in_app):
    page = render_setup_in_app(SETUP_BASE)
    assert "Connect your mailbox in the dashboard window" in page.text
    assert not page.has_field("password")
```

`render_setup` and `render_setup_in_app` are whatever helpers that file uses to draw `#setup` with given data in pane mode and app mode. If they do not exist under these names, add them to the file in the same style as its existing render helpers.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py -k "first_card or details_card or dashboard_window"`
Expected: FAIL. There are no such buttons yet.

- [ ] **Step 3: Write the code** in `setup.js`:
- Replace `checklistTab` with a flow that draws, in order, `mailboxCard`, `detailsCard`, `domainCard` and `startCard`. The first card not done is open. Done cards are one line, with a `chip('Done', 'green')` and a ghost "Change" button that reopens them. Below them come the `checks` and `target` rows with "Ask Claude" buttons, then the existing legal checklist card unchanged.
- The step `done` flags come from `d.steps`.

`mailboxCard(d)`:
- In app mode (`HUNTER.mode === 'app'`), the body is `p('Connect your mailbox in the dashboard window.')` and a button "Open the dashboard window" that calls `askClaude('Open the Hunter dashboard.')`.
- In pane mode, with `m = d.mailbox`:
  - If `m.connected`, or `m.address` exists and the step is done: show `"Connected as " + m.address`, plus a ghost "Use a different mailbox" button. It posts `/api/mailbox/disconnect`, then re-renders through `route()`.
  - Else: three buttons.
    - `Sign in with Google` and `Sign in with Microsoft` are disabled when `!m.google_available` or `!m.microsoft_available`. A muted line under them reads "Not available in this version yet: use Other email." when either is missing.
    - Clicking a sign-in button calls `postJson('/api/mailbox/sign-in', {kind})`, shows its `message`, then polls `fetchJson('/api/mailbox/sign-in')` every 2000 ms until the state is not `waiting`. On `connected` it calls `route()`; on `failed` it shows the message beside the buttons, in a `role="alert"` paragraph.
    - `Other email` opens an inline form with these fields:
      - `id="f-mail-address"` (type email);
      - `id="f-mail-password"` (type password, `autocomplete="new-password"`);
      - hidden server fields `f-smtp_host`, `f-smtp_port`, `f-imap_host`, `f-imap_port`.
    - On the address field's `change`, post `/api/mailbox/servers`:
      - `use === 'password'`: fill the hidden server fields, and show "Make an app password at <provider>" as a link when `app_password_url` is set (opened with `openLink` in app mode, or `target="_blank" rel="noopener"` in pane mode).
      - `use === 'microsoft'`: show its message and disable Connect.
      - `use === 'manual'`: show the four server fields.
    - Connect posts `/api/mailbox/password` with the address, password and server fields, then clears the password field whatever the answer. On success it calls `route()`; on error it shows the message in the form's alert line.

`detailsCard(d)`:
- Reuse `settingsCard(d)`, with these changes:
  - The address field is prefilled from `d.mailbox.address` and gets `readonly`. Its label is "Sending address".
  - When `d.settings` is null, `sender_name` is prefilled from `d.mailbox.display_name`.
  - After a successful `previewAndRun('save_outreach_settings', ...)`, call `postJson('/api/domain/check')`, then `route()`.
- Keep every existing field and behaviour of `settingsCard`. Only the prefill, the readonly address, the label and the after-save step change.

`domainCard(d)`:
- `domainBody(d)`, plus a button "Check again" that posts `/api/domain/check` and re-routes. In app mode the button keeps today's `askClaude(STEP_ASK.domain)`.

`startCard(d)`:
- When `d.sender === 'current'`, show "Sending is on".
- Else, show a primary button "Start sending" that calls `previewAndRun('start_sender', {})` and then `route()`.

Also:
- Update `sendingStatus` and `sendingTab` so they read `d.mailbox` instead of `d.gmail`. The Gmail widget becomes "Mailbox", with the address, the kind in words (Google, Microsoft, Other email) and the connected chip.
- `SETUP_PROMPTS` drops 'Connect Gmail'. `STEP_ASK` drops `gmail` and `domain`.
- In `pages.js`, `canSend(home, setup)`: if it reads `setup.gmail`, read `setup.mailbox`.

In `bridge.js`, `viaFetch` needs nothing new: the cards call `postJson` and `fetchJson` directly in pane mode, and app mode never calls these routes.

In `app.css`, add:

```css
.mail-choices { display: flex; flex-wrap: wrap; gap: 8px; }
.mail-form { display: grid; gap: 8px; max-width: 420px; margin-top: 12px; }
.step-done { display: flex; align-items: center; gap: 8px; }
```

- [ ] **Step 4: Run the render tests and the whole dashboard UI suites**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py outreach/tests/test_dashboard_web.py`
Expected: all pass. Where an old test looks for "Connect Gmail" or the old checklist rows, update it to the new card text.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web outreach/tests
git commit -s -m "feat: A guided Get ready to send flow on the dashboard's Setup page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Words for Claude, the docs, the changelog and version 0.2.0

**Files:**
- Modify:
  - `skills/hunter-outreach/SKILL.md` ("Set up once");
  - `docs/setup-outreach.md`;
  - `docs/dashboard.md` (Setup section);
  - `docs/tools.md` (`outreach_connect_gmail`: now the advanced path);
  - `README.md` (outreach setup lines);
  - `CHANGELOG.md`;
  - the 7 version places and both `uv.lock` files.
- Test: `outreach/tests/test_mcp.py`. Add `test_the_outreach_skill_sends_the_owner_to_the_dashboard_to_connect_a_mailbox`, which reads `skills/hunter-outreach/SKILL.md` and asserts it contains `Setup → Connect your mailbox` and does not tell the owner to make a Google Cloud client as the first step.

- [ ] **Step 1: Write the failing test** in `outreach/tests/test_mcp.py`:

```python
def test_the_outreach_skill_sends_the_owner_to_the_dashboard_to_connect_a_mailbox():
    text = (Path(__file__).resolve().parents[2] / "skills/hunter-outreach/SKILL.md").read_text()
    setup = text.split("## Set up once", 1)[1].split("## Each batch", 1)[0]
    assert "Setup → Connect your mailbox" in setup
    assert setup.index("Setup → Connect your mailbox") < setup.find("console.cloud.google.com") or \
        "console.cloud.google.com" not in setup
```

`Path` is already imported there; if not, add `from pathlib import Path`.

- [ ] **Step 2: Run it to see it fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_mcp.py -k skill_sends`
Expected: FAIL.

- [ ] **Step 3: Write the words**

`SKILL.md`, "Set up once": replace steps 1 to 3 with:

```markdown
1. Show the checklist from `outreach_status` and say it is not legal advice. Then open the dashboard
   (`outreach_dashboard`, page setup) and tell the owner: "Use Setup → Connect your mailbox. Sign in
   with Google or Microsoft, or choose Other email and use an app password. Then check your sending
   details, which are mostly filled in, and save them. The domain is checked on its own." Do not
   ask for the settings in chat unless the owner asks to do it here; then ask for the name, the
   connected address, a postal address, a daily limit (1 to 50, default 20; the ramp starts at 5 a
   day and adds 2 each day up to the limit), sending hours and time zone, and preview
   `save_outreach_settings`. Read out what the preview says about the SMTP check and ask whether to
   keep it on (`smtp_check`). `do_not_contact` only adds; to take an entry off, name it in
   `remove_from_do_not_contact` and show the preview's list. Never pass a shorter list to remove
   entries.
2. Only if the owner asks to connect Gmail with their own Google client: follow
   [Setting up outreach](../../docs/setup-outreach.md), "Own Google client (advanced)", and call
   `outreach_connect_gmail` with the downloaded file's path.
3. If the domain check shows a fail, explain each in plain words with its fix. Nothing sends until
   MX, SPF and DMARC pass. `outreach_check_domain` runs it again from chat.
```

The rest:
- `docs/setup-outreach.md`: rewrite steps 1 to 3 around the dashboard: connect the mailbox (Google, Microsoft, Other email with an app password, with how to make one for Gmail, iCloud and Yahoo); the prefilled details; the automatic domain check; Start sending. Move today's Google Cloud steps under a heading "Own Google client (advanced)".
- `docs/dashboard.md`: the Setup section describes the four cards, and that passwords are typed only in the dashboard window.
- `docs/tools.md`: the `outreach_connect_gmail` section says it is the advanced path; the dashboard's Setup is the usual one.
- `README.md`: the setup lines say "connect your mailbox (Google, Microsoft or any email) in the dashboard".
- `CHANGELOG.md`: add `## [0.2.0] - 2026-12-16` under `## [Unreleased]`, with:

```markdown
### Added
- Connect your mailbox in the dashboard's Setup: sign in with Google or Microsoft, or connect any other email with an
  app password. Hunter finds the mail servers and keeps the password in the keychain.
- Setup is a guided flow: mailbox, sending details (mostly filled in), an automatic domain check, and Start sending.
- Sending, reading replies and follow-up thread checks work with Google, Microsoft and password mailboxes.

### Changed
- Reading a password mailbox never marks mail read.
- Connecting Gmail with your own Google Cloud client is now the advanced path.
```

Versions:
- 0.1.2 → 0.2.0 in `pyproject.toml`, `outreach/pyproject.toml`, `manifest.json`, `.claude-plugin/plugin.json`, `outreach/hunter_outreach/mcp_server.py` (`version="0.2.0"`) and `src/hunter/__init__.py`.
- Then run `uv lock` and `uv lock --project outreach`.

- [ ] **Step 4: Run everything**

Run:
- `uv run pytest -q`
- `uv run --project outreach pytest -q outreach/tests`
- `claude plugin validate .`

Expected: both suites pass with no failures, and validate passes. If a version-consistency test exists, it passes with 0.2.0.

- [ ] **Step 5: Commit**

```bash
git add -A skills docs README.md CHANGELOG.md pyproject.toml outreach/pyproject.toml manifest.json .claude-plugin/plugin.json outreach/hunter_outreach/mcp_server.py src/hunter/__init__.py uv.lock outreach/uv.lock outreach/tests/test_mcp.py
git commit -s -m "docs: Send owners to the dashboard to connect a mailbox; version 0.2.0

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

## Amendment (2026-12-16, mid-build): pilots' own sign-in apps, the Sellbird way, guided

The owner chose "Sellbird way, guided". Each pilot makes their own Google or Microsoft sign-in app; nobody applies to Google or Microsoft for anything. Hunter's built-in app constants (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`) stay empty and dormant. Turning them on later is two IDs and a version bump. This amendment overrides the spec and plan wherever they disagree.

### A. mailbox.py (Task 3 adds these and changes Task 1's code to match)

**Keychain**
- `gmail-client` already exists and holds `{"client_id", "client_secret"}`.
- New: `microsoft-client` holds `{"client_id", "tenant_id"}`.

**`save_own_app(kind, client_id, client_secret="", tenant_id="") -> dict`** saves the pilot's own app to the keychain and returns `{"saved": kind}`. It never echoes the secret.
- Google:
  - The ID must match `^\d+-[0-9a-z]+\.apps\.googleusercontent\.com$`. Otherwise it refuses with: "That is not a Google Client ID. It looks like 123456789-abc123.apps.googleusercontent.com."
  - The secret must be 1 to 200 characters with no spaces. Otherwise it refuses with: "Paste the Client secret shown next to the Client ID."
- Microsoft:
  - The client ID must be a GUID (`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`, case-insensitive). Otherwise it refuses with: "That is not an Application (client) ID. It looks like 1b2c3d4e-5f60-7182-93a4-b5c6d7e8f901."
  - The tenant must be a GUID or a domain (`^[a-z0-9-]+(\.[a-z0-9-]+)+$`). Otherwise it refuses with: "Paste the Directory (tenant) ID from the app's Overview page."
- Values are stripped of surrounding spaces first.
- With no keychain it raises `keychain.Unavailable`.

**`microsoft_client(con) -> dict | None`**: the pilot's own `microsoft-client` when saved. Otherwise the built-in `{"client_id": MICROSOFT_CLIENT_ID, "tenant_id": MICROSOFT_TENANT}` when `microsoft_available()`. Otherwise None.

**`google_client(con)`** follows the record:
- record `client == "own"`: the keychain's `gmail-client`;
- record `client == "builtin"`: the constants, when available;
- no record: the pilot's own `gmail-client` when saved, else the constants when available, else None.

**`sign_in_ready(con, kind) -> bool`**: `google_client(con) is not None` or `microsoft_client(con) is not None`. While no record exists, this reflects the app that a new sign-in would use.

**`connected()`** for microsoft checks `microsoft_client(con) is not None`, replacing `microsoft_available()`.

**`provider()`** for microsoft builds `env = SimpleNamespace(m365_client_id=c["client_id"], m365_tenant_id=c["tenant_id"])` from `microsoft_client(con)`.

**`SignIn.start(kind)`** opens `store.connect()` to work out which app to use:
- the pilot's own app when saved, giving the record `client="own"`;
- else the built-in app when available, giving `client="builtin"`;
- else it refuses with: "Set up your {Google|Microsoft} sign-in app first. Setup shows how, in about 5 minutes."

It runs the flow with that app's `(client_id, client_secret)` for Google, or `(client_id, tenant_id)` for Microsoft. It never forgets `gmail-client`; the plan's `keychain.forget("gmail-client")` line is removed.

**`whoami(kind, refresh, client: dict, transport=None)`** refreshes the token with the same app that signed in:
- Google: `client_id` and `client_secret`.
- Microsoft: `client_id`, with the token URL for `client["tenant_id"]`.

In SignIn, the injected test `whoami` is called as `whoami(kind, held, client)`. Change the tests' lambdas to `lambda kind, rec, client: (...)`.

**New tests** (in `test_mailbox_connect.py`):
- A saved own Google app is used by sign-in. The record says `client="own"`, and `gmail-client` is still in the keychain afterwards.
- A bad Google client ID is refused, and so is a bad Microsoft GUID.
- An own Microsoft app's tenant reaches the flow; the fake flow records its second argument.
- With no app at all, the refusal says "Set up your Google sign-in app first".
- `sign_in_ready` is False, then True after `save_own_app`.
- The secret is never in `save_own_app`'s return value or in any event.

### B. Dashboard routes (Task 5 adds)

- **`POST /api/mailbox/own-app`** `{kind, client_id, client_secret, tenant_id}` calls `mailbox.save_own_app`. It is pane only, and the response never holds the secret.
- **`setup_page()["mailbox"]`** also has `google_ready` and `microsoft_ready`, both from `sign_in_ready`. It keeps `google_available` and `microsoft_available`, which only describe the built-in apps.
- **Test:** the route saves, its response does not contain the secret, and `/api/setup` then shows `google_ready: true`. A token-only client gets 403.

### C. The Setup page (Task 6)

**The mailbox card's Google button**
- When `google_ready`, it reads **Sign in with Google** and starts the sign-in.
- Otherwise it reads **Set up Google sign-in** and opens a guided panel. Microsoft works the same way.
- Other email is unchanged.
- A muted line under the buttons reads: "Tip: send cold email from a second domain (like getacme.com), not your main one, so a complaint never touches your main email."

**The Google panel**
- A two-choice toggle:
  - "Company email on Google Workspace": Internal.
  - "An @gmail.com address": External, then Publish.
- Numbered steps. Every link opens in a new tab in pane mode, or through `openLink` in app mode. The URLs are kept in one JS constant, `OWN_APP_LINKS`.
  1. Create a Google Cloud project named Hunter: https://console.cloud.google.com/projectcreate
  2. Turn on the Gmail API (click Enable): https://console.cloud.google.com/apis/library/gmail.googleapis.com
  3. Set up the sign-in screen: https://console.cloud.google.com/auth/overview (Get started). App name Hunter, your email, then the audience:
     - Workspace: **Internal**.
     - Gmail: **External**, then on https://console.cloud.google.com/auth/audience click **Publish app**, because an app left in Testing signs you out every 7 days.
  4. Create the sign-in client: https://console.cloud.google.com/auth/clients/create. Choose **Desktop app**, then Create, then copy the Client ID and Client secret.
  5. Paste the **Client ID** and **Client secret** fields, then click **Save**. The card then shows **Sign in with Google**.
- For @gmail.com, a muted note: "Google will warn that the app isn't verified: it is your own app, so choose Advanced → Go to Hunter."
- A ghost button **Have Claude walk me through it**. It calls `askClaude('Help me set up my Google sign-in app for Hunter, step by step, in the browser pane.')`. Microsoft's version names Microsoft.

**The Microsoft panel**
1. Register an app named Hunter at https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/CreateApplicationBlade:
   - choose "Accounts in this organizational directory only";
   - set the Redirect URI platform to "Public client/native (mobile & desktop)" with the value `http://localhost:8766`;
   - click Register.
2. On the app's **Authentication** page, set "Allow public client flows" to **Yes**, then Save.
3. Under **API permissions**, add Microsoft Graph delegated permissions: Mail.ReadWrite, Mail.Send, User.Read and offline_access. If your company needs an admin to approve them, ask IT.
4. On the **Overview** page, copy the **Application (client) ID** and the **Directory (tenant) ID**, paste them into the fields, and click **Save**.

**Fields**
- Google: `id="f-google-client-id"` and `id="f-google-client-secret"` (`type=password`, `autocomplete=off`).
- Microsoft: `id="f-ms-client-id"` and `id="f-ms-tenant-id"`.
- Save posts `/api/mailbox/own-app`, clears the secret field whatever the answer, and then calls `route()`.

**Render tests**
- Not ready: the button reads "Set up Google sign-in", and the panel shows the five steps with the `auth/clients/create` link.
- Ready: the button reads "Sign in with Google".
- App mode is unchanged: the card says to connect in the dashboard window.

### D. Words (Task 7)

**`SKILL.md`**
- Setup → Connect your mailbox is still the path.
- When the owner's Google or Microsoft sign-in app is not set up, Claude can walk them through the card's steps in the browser pane. The owner signs in and accepts each terms screen themselves. Claude never types a password, and Claude pastes nothing secret into chat.

**`docs/setup-outreach.md`**
- It describes the guided card: Workspace Internal versus @gmail.com External + Publish, the Microsoft steps, and Other email.
- It says that no application to Google or Microsoft is needed, because the app is the pilot's own.

**`CHANGELOG`**
- "Set up your own Google or Microsoft sign-in app from a guided card in Setup (about 5 minutes, no approval from Google or Microsoft needed)" replaces the one-click wording.

### E. Spec rulings added

- **R8. Pilots' own apps are the main path; Hunter's built-in apps stay dormant.**
  - Why: the owner's choice. No verification, cap or warning applies on Workspace Internal.
  - Cost if wrong: about 5 minutes per pilot. The built-in path is two IDs away.
- **R9. Pasting the Client ID and secret replaces downloading the JSON file.**
  - Why: fewer steps, and no file is left in Downloads.
  - Cost if wrong: none. `outreach_connect_gmail` still takes a file.
