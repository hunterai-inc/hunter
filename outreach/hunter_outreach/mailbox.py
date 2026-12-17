"""Which mailbox sends: Google, Microsoft or a password mailbox (SMTP and IMAP), and the Sellbird sender for it.

The record is the latest mailbox_connected or mailbox_disconnected event. Secrets are in the keychain only.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import sys
import threading
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import httpx

from hunter import store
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
# The pilot's own sign-in apps, in the keychain: gmail-client is {"client_id", "client_secret"}, microsoft-client is
# {"client_id", "tenant_id"}.
MICROSOFT_CLIENT = "microsoft-client"
GOOGLE_ID = re.compile(r"^\d+-[0-9a-z]+\.apps\.googleusercontent\.com$")
GOOGLE_SECRET = re.compile(r"^\S{1,200}$")
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
TENANT_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", re.I)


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


def forget_previous(con, kind: str, address: str) -> None:
    """A new mailbox replaces the recorded one: its secret leaves the keychain. The same kind and address keeps the
    secret, which was just saved. Call before the new record is logged."""
    old = record(con)
    if old and (old["kind"], old["address"]) != (kind, str(address).strip().lower()):
        secret(old["kind"], old["address"]).forget()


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
    if r["kind"] == "microsoft" and microsoft_client(con) is None:
        return False
    return secret(r["kind"], r["address"]).load() is not None


def _own_google() -> dict | None:
    c = keychain.gmail_client() or {}
    return c if c.get("client_id") and c.get("client_secret") else None


def _own_microsoft() -> dict | None:
    c = keychain.Secret(MICROSOFT_CLIENT).load() or {}
    return c if c.get("client_id") and c.get("tenant_id") else None


def _builtin_google() -> dict | None:
    return {"client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET} if google_available() else None


def _builtin_microsoft() -> dict | None:
    return {"client_id": MICROSOFT_CLIENT_ID, "tenant_id": MICROSOFT_TENANT} if microsoft_available() else None


def google_client(con) -> dict | None:
    """The Google app the mailbox signed in with. A Google record names it: its own app, or Hunter's. With no Google
    record, the app a new sign-in would use: the pilot's own when saved, else Hunter's when it is set."""
    r = record(con)
    if r and r["kind"] == "google":
        if r.get("client") == "own":
            return _own_google()
        if r.get("client") == "builtin":
            return _builtin_google()  # never the pilot's own app: its tokens belong to Hunter's app
        return None
    return _own_google() or _builtin_google()


def microsoft_client(con) -> dict | None:
    """The pilot's own Microsoft app when saved, else Hunter's when it is set, else None."""
    return _own_microsoft() or _builtin_microsoft()


def sign_in_ready(con, kind: str) -> bool:
    if kind == "google":
        return google_client(con) is not None
    if kind == "microsoft":
        return microsoft_client(con) is not None
    return False


def save_own_app(kind: str, client_id: str, client_secret: str = "", tenant_id: str = "", *, con=None) -> dict:
    """Keep the pilot's own Google or Microsoft sign-in app in the keychain, and log mailbox_app_saved with only its
    kind and client id, so a running sender builds its mailbox again. The secret is never echoed."""
    client_id, client_secret, tenant_id = (str(v or "").strip() for v in (client_id, client_secret, tenant_id))
    if kind == "google":
        if not GOOGLE_ID.match(client_id):
            raise ValueError("That is not a Google Client ID. It looks like "
                             "123456789-abc123.apps.googleusercontent.com.")
        if not GOOGLE_SECRET.match(client_secret):
            raise ValueError("Paste the Client secret shown next to the Client ID.")
        name, value = "gmail-client", {"client_id": client_id, "client_secret": client_secret}
    elif kind == "microsoft":
        if not GUID.match(client_id):
            raise ValueError("That is not an Application (client) ID. It looks like "
                             "1b2c3d4e-5f60-7182-93a4-b5c6d7e8f901.")
        if not (GUID.match(tenant_id) or TENANT_DOMAIN.match(tenant_id)):
            raise ValueError("Paste the Directory (tenant) ID from the app's Overview page.")
        name, value = MICROSOFT_CLIENT, {"client_id": client_id.lower(), "tenant_id": tenant_id.lower()}
    else:
        raise ValueError("Set up a Google or Microsoft sign-in app; other mail connects with a password.")
    if not keychain.available():
        raise keychain.Unavailable()
    keychain.Secret(name).save(value)
    if con is None:
        with contextlib.closing(store.connect()) as own:
            log(own, "mailbox_app_saved", "owner", kind=kind, client_id=value["client_id"])
            own.commit()
    else:
        log(con, "mailbox_app_saved", "owner", kind=kind, client_id=value["client_id"])
        con.commit()
    return {"saved": kind}


def version(con) -> tuple:
    """What a sender built for the mailbox depends on: the id of the latest mailbox record (connected or
    disconnected) and of the latest own sign-in app saved. When either changes, the sender is built again."""
    row = con.execute("SELECT MAX(CASE WHEN type IN ('mailbox_connected', 'mailbox_disconnected') THEN id END),"
                      " MAX(CASE WHEN type='mailbox_app_saved' THEN id END) FROM event"
                      " WHERE type IN ('mailbox_connected', 'mailbox_disconnected', 'mailbox_app_saved')").fetchone()
    return (row[0], row[1])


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
        client = microsoft_client(con)
        env = SimpleNamespace(m365_client_id=client["client_id"], m365_tenant_id=client["tenant_id"])
        return sb.MicrosoftProvider(SimpleNamespace(), env, transport, identity=identity,
                                    tokens=secret("microsoft", r["address"]))
    from .imap import HunterImap
    servers = r["servers"]
    password = (secret("smtp", r["address"]).load() or {}).get("password", "")
    smtp = sb.SmtpSettings(host=servers["smtp_host"], username=servers["username"], password=password,
                           port=int(servers["smtp_port"]), imap_host=servers["imap_host"],
                           imap_port=int(servers["imap_port"]))
    return HunterImap(SimpleNamespace(), SimpleNamespace(), identity=identity, smtp=smtp)


# Connecting: sign in with Google or Microsoft, or a password mailbox's servers found, tested and kept.

USER_AGENT = "Hunter-outreach (mail settings lookup)"
AUTOCONFIG = "https://autoconfig.thunderbird.net/v1.1/{domain}"
MAX_AUTOCONFIG = 1_000_000
SET_UP_FIRST = "Set up your {name} sign-in app first. Setup shows how, in about 5 minutes."
WAITING = "Waiting for you to sign in in your browser…"
NAMES = {"google": "Google", "microsoft": "Microsoft"}
MICROSOFT_ONLY = ("This address is on Microsoft 365, which no longer accepts app passwords. Use the Microsoft button "
                  "above to set up its sign-in.")
# The guide registers a single-tenant app, which personal Microsoft accounts cannot sign in to.
PERSONAL_MICROSOFT = ("Personal Outlook, Hotmail and Live addresses can't connect to Hunter yet. Use a work address on "
                      "Microsoft 365 or Google Workspace, or another email.")
MANUAL = "Hunter could not find this provider's mail servers. Enter them below: your provider's help pages list them."
WHOLE_ADDRESS = "Enter the whole email address, like you@company.com."
SMTP_PORTS = (587, 465)  # Sellbird encrypts on these two only (STARTTLS on 587, TLS on 465); any other sends in clear
TEST_SECONDS = 90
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


def _token_now(kind: str, refresh: dict, client: dict, transport=None) -> str:
    """One fresh access token from the refresh token just kept, from the app that signed in. Microsoft may hand back
    a new refresh token: it replaces the old one in `refresh`, so the one kept is the newest."""
    if kind == "google":
        url = sb.GOOGLE_TOKEN_URL
        data = {"client_id": client["client_id"], "client_secret": client["client_secret"]}
    else:
        url = sb.microsoft_token_url(client["tenant_id"])
        data = {"client_id": client["client_id"], "scope": sb.MICROSOFT_SCOPE}
    with httpx.Client(timeout=30, transport=transport) as http:
        answer = http.post(url, data={**data, "grant_type": "refresh_token", "refresh_token": refresh["refresh_token"]})
    answer.raise_for_status()
    body = answer.json()
    if kind == "microsoft" and body.get("refresh_token"):
        refresh["refresh_token"] = body["refresh_token"]
    return body["access_token"]


def whoami(kind: str, refresh: dict, client: dict, transport=None) -> tuple[str, str]:
    """(address, display name) of the account that just signed in. The name is '' when the provider will not say."""
    token = _token_now(kind, refresh, client, transport)
    headers = {"Authorization": f"Bearer {token}"}
    if kind == "google":
        address = sb.google_address(token, transport)
        name = ""
        with contextlib.suppress(Exception), httpx.Client(timeout=30, transport=transport) as http:
            for alias in http.get(f"{sb.GMAIL_API}/settings/sendAs", headers=headers).json().get("sendAs") or []:
                if alias.get("isPrimary"):
                    name = str(alias.get("displayName") or "")
        return address, name
    with httpx.Client(timeout=30, transport=transport) as http:
        me = http.get(f"{sb.GRAPH}/me", params={"$select": "mail,userPrincipalName,displayName"}, headers=headers)
    me.raise_for_status()
    data = me.json()
    return (str(data.get("mail") or data.get("userPrincipalName") or "").strip().lower(),
            str(data.get("displayName") or ""))


def _google_flow(client_id, client_secret, *, save, expected_address):
    return sb.run_auth_flow(client_id, client_secret, save=save, expected_address=expected_address)


def _microsoft_flow(client_id, tenant_id, *, save, expected_address):
    return sb.microsoft_auth_flow(client_id, tenant_id, save=save, expected_address=expected_address)


FLOWS = {"google": _google_flow, "microsoft": _microsoft_flow}


def _sign_in_app(kind: str) -> tuple[dict, str] | None:
    """The app a new sign-in uses, and how the record names it: the pilot's own when saved, else Hunter's."""
    own = _own_google() if kind == "google" else _own_microsoft()
    if own:
        return own, "own"
    builtin = _builtin_google() if kind == "google" else _builtin_microsoft()
    return (builtin, "builtin") if builtin else None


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

    def reset(self) -> None:
        """Back to idle, unless a sign-in is waiting in the browser."""
        with self._lock:
            if self._state["state"] != "waiting":
                self._state = {"state": "idle", "kind": None, "address": None, "message": ""}

    def start(self, kind: str) -> dict:
        if kind not in NAMES:
            raise ValueError("Sign in with Google or Microsoft; other mail connects with a password.")
        if not keychain.available():
            raise keychain.Unavailable()
        app = _sign_in_app(kind)
        if app is None:
            raise ValueError(SET_UP_FIRST.format(name=NAMES[kind]))
        with self._lock:
            if self._state["state"] == "waiting":
                raise ValueError("A sign-in is already waiting in your browser. Finish it there, or wait a few minutes.")
            self._state = {"state": "waiting", "kind": kind, "address": None, "message": WAITING}
        threading.Thread(target=self._run, args=(kind, *app), daemon=True).start()
        return self.state()

    def _run(self, kind: str, client: dict, which: str) -> None:
        held: dict = {}
        try:
            flow = (FLOWS if self._flows is None else self._flows)[kind]
            second = client["client_secret"] if kind == "google" else client["tenant_id"]
            with contextlib.redirect_stdout(sys.stderr):  # Sellbird prints progress; stdout may be the MCP channel
                ok = flow(client["client_id"], second, save=held.update, expected_address=None)
            if not ok or not held.get("refresh_token"):
                self._set(state="failed", message=f"The {NAMES[kind]} sign-in did not finish. Try again.")
                return
            address, name = self._whoami(kind, held, client)
            address = str(address or "").strip().lower()
            if "@" not in address:
                self._set(state="failed", message=f"{NAMES[kind]} did not say which mailbox signed in. Try again.")
                return
            secret(kind, address).save(held)
            with contextlib.closing(store.connect()) as con:
                forget_previous(con, kind, address)
                log_connected(con, kind, address, display_name=name, client=which)
                con.commit()
            self._set(state="connected", address=address, message=f"Connected as {address}.")
        except Exception as error:  # noqa: BLE001  (said as a sentence; never a token)
            self._set(state="failed", message=f"The {NAMES[kind]} sign-in failed ({type(error).__name__}). Try again.")


SIGN_IN = SignIn()


def _mx_hosts(domain: str) -> list[str]:
    import dns.resolver
    try:
        return [str(r.exchange).lower() for r in dns.resolver.resolve(domain, "MX", lifetime=5)]
    except Exception:  # noqa: BLE001  (no MX answer: the lookup goes on without it)
        return []


def _domain(address: str) -> str:
    local, at, domain = str(address or "").strip().lower().rpartition("@")
    try:
        domain = domain.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        raise ValueError(WHOLE_ADDRESS) from None
    if not local or not at or not TENANT_DOMAIN.match(domain):
        raise ValueError(WHOLE_ADDRESS)
    return domain


def _known(domain: str) -> dict | None:
    if domain in MICROSOFT_DOMAINS:
        return {"use": "unsupported", "message": PERSONAL_MICROSOFT}
    if domain in KNOWN:
        smtp_host, smtp_port, imap_host, imap_port, name, url = KNOWN[domain]
        return {"use": "password", "smtp_host": smtp_host, "smtp_port": smtp_port, "imap_host": imap_host,
                "imap_port": imap_port, "provider_name": name, "app_password_url": url}
    return None


def _server(found: list, domain: str, good) -> tuple[str, int] | None:
    """The first server Hunter can use encrypted, else the first listed: (hostname, port)."""
    servers = []
    for el in found:
        host = (el.findtext("hostname") or "").replace("%EMAILDOMAIN%", domain).strip().lower()
        try:
            port = int(el.findtext("port") or 0)
        except ValueError:
            continue
        if host and port:
            servers.append((host, port, (el.findtext("socketType") or "").strip().upper()))
    pick = next((s for s in servers if good(s)), servers[0] if servers else None)
    return pick[:2] if pick else None


def _autoconfig(domain: str, http) -> dict | None:
    try:
        answer = http.get(AUTOCONFIG.format(domain=domain), headers={"User-Agent": USER_AGENT}, timeout=10)
        if answer.status_code != 200 or len(answer.content) > MAX_AUTOCONFIG:
            return None
        root = ET.fromstring(answer.text)
    except Exception:  # noqa: BLE001  (unreachable or not XML: the owner types the servers)
        return None
    imap = _server(root.findall(".//incomingServer[@type='imap']"), domain, lambda s: s[2] == "SSL" or s[1] == 993)
    smtp = _server(root.findall(".//outgoingServer[@type='smtp']"), domain, lambda s: s[1] in SMTP_PORTS)
    if imap is None or smtp is None:
        return None
    name = (root.findtext(".//displayName") or "").strip() or domain
    return {"use": "password", "smtp_host": smtp[0], "smtp_port": smtp[1], "imap_host": imap[0], "imap_port": imap[1],
            "provider_name": name, "app_password_url": ""}


def find_servers(address: str, *, http=None, mx=_mx_hosts) -> dict:
    """The mail servers for an address. Only its domain is sent anywhere. Raises ValueError for a malformed address."""
    domain = _domain(address)
    if found := _known(domain):
        return found
    for host in mx(domain):
        host = host.rstrip(".").lower()
        if host.endswith(".mail.protection.outlook.com"):
            return {"use": "microsoft", "message": MICROSOFT_ONLY}
        base = ".".join(host.split(".")[-2:])
        if base in MX_KNOWN:
            known = _known(MX_KNOWN[base])
            return {**known, "provider_name": f"{known['provider_name']} ({domain})"}
    own = http is None
    http = http or httpx.Client(follow_redirects=True)
    try:
        return _autoconfig(domain, http) or {"use": "manual", "message": MANUAL}
    finally:
        if own:
            http.close()


def _port(value, default: int) -> int:
    if value in (None, ""):
        return default
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise ValueError("A port is a number, such as 587 or 993.") from None
    if not 1 <= port <= 65535:
        raise ValueError("A port is a number from 1 to 65535.")
    return port


def _hide(text: str, password: str) -> str:
    """The server's words without the password, whole or cut off (Sellbird cuts the server's text at 200 letters)."""
    text = str(text)
    if not password:
        return text
    text = text.replace(password, "•••")
    for size in range(len(password) - 1, min(4, len(password)) - 1, -1):
        text = text.replace(password[:size], "•••").replace(password[-size:], "•••")
    return text


SMTP_REFUSED = "The mail server refused the login. Use an app password, not your usual password."
_SMTP_AUTH = re.compile(r"\b53[45]\b|authentication|username and password|credentials|password", re.I)
_SMTP_FAILED, _IMAP_FAILED = "SMTP login failed:", "SMTP OK but IMAP login failed:"


def _login_problem(address: str, detail: str) -> str:
    """Sellbird's test result in plain words: a refused sending login asks for an app password, and a failed reading
    login goes through Sellbird's own reasons (imap_problem). The password is hidden by the caller."""
    detail = str(detail or "").strip()
    if detail.startswith(_IMAP_FAILED):
        return sb.imap_problem(address, RuntimeError(detail[len(_IMAP_FAILED):].strip()))
    if detail.startswith(_SMTP_FAILED):
        words = detail[len(_SMTP_FAILED):].strip()
        if _SMTP_AUTH.search(words):
            return SMTP_REFUSED
        return f"The sending server did not accept the connection: {words}"
    return detail


def _within(seconds: float, work):
    """Run the coroutine `work()` in a thread of its own and give up after `seconds`, even when a thread inside it is
    stuck: Sellbird's IMAP check opens its connection with no timeout, and closing an event loop waits for such a
    thread. The stuck thread is left to end on its own."""
    done: dict = {}

    def run():
        try:
            done["value"] = asyncio.run(asyncio.wait_for(work(), seconds))
        except BaseException as error:  # noqa: BLE001  (handed to the caller below)
            done["error"] = error

    thread = threading.Thread(target=run, name="hunter-mail-test", daemon=True)
    thread.start()
    thread.join(seconds + 1)
    if thread.is_alive():
        raise TimeoutError
    if "error" in done:
        raise done["error"]
    return done["value"]


def connect_password(con, address: str, password: str, servers: dict, *, test=None) -> dict:
    """Test sending and reading, then keep the password in the keychain. Nothing is kept when the test fails."""
    from .imap import HunterImap

    address = str(address or "").strip().lower()
    _domain(address)
    if not password:
        raise ValueError("Enter the app password.")
    host, imap_host = (str(servers.get(k) or "").strip().lower() for k in ("smtp_host", "imap_host"))
    if not host or not imap_host:
        raise ValueError("Enter the sending (SMTP) and reading (IMAP) servers.")
    smtp_port, imap_port = _port(servers.get("smtp_port"), 587), _port(servers.get("imap_port"), 993)
    if smtp_port not in SMTP_PORTS:
        raise ValueError("Hunter sends only over an encrypted connection. Use sending port 587 or 465.")
    if not keychain.available():
        raise keychain.Unavailable()
    public = {"smtp_host": host, "smtp_port": smtp_port, "imap_host": imap_host, "imap_port": imap_port,
              "username": address}
    box = HunterImap(SimpleNamespace(), SimpleNamespace(), identity=sb.MailIdentity(address=address, display_name=""),
                     smtp=sb.SmtpSettings(host=host, username=address, password=password, port=smtp_port,
                                          imap_host=imap_host, imap_port=imap_port))
    run = test or (lambda b: b.test_connection())
    try:
        ok, detail = _within(TEST_SECONDS, lambda: run(box))
    except Exception as error:  # noqa: BLE001  (unreachable, timed out or refused: said without the server's words)
        raise ValueError(f"Hunter could not reach the mail servers for {address} ({type(error).__name__}). Check the "
                         "server names and ports, then try again.") from None
    if not ok:
        said = _hide(_login_problem(address, detail), password)[:300]
        raise ValueError(f"Hunter could not sign in to {address}. {said}")
    secret("smtp", address).save({"password": password})
    forget_previous(con, "smtp", address)
    log_connected(con, "smtp", address, servers=public)
    con.commit()
    SIGN_IN.reset()  # an earlier sign-in's "Connected as ..." must not show beside this mailbox
    return {"connected": True, "address": address}


def disconnect(con) -> dict:
    """Forget the connected mailbox's secret and record that it is gone. The pilot's own sign-in app is kept."""
    r = record(con)
    if not r:
        return {"disconnected": False}
    secret(r["kind"], r["address"]).forget()
    log(con, "mailbox_disconnected", "owner", kind=r["kind"], address=r["address"])
    con.commit()
    SIGN_IN.reset()  # its state must not keep saying "Connected as ..."
    return {"disconnected": True, "address": r["address"]}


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
        if not senders:
            raise RuntimeError("Microsoft returned no message in the conversation")
        owner = str(getattr(getattr(box, "identity", None), "address", "") or "").strip().lower()
        if not owner or owner not in senders:  # the conversation must hold the owner's first email
            raise RuntimeError("The conversation does not hold the first email")
        return sorted(senders)
    ref = str(first.get("thread_ref") or "")
    if not ref:
        raise ValueError("The first email has no thread id")
    return await sb.thread_senders(box, ref)
