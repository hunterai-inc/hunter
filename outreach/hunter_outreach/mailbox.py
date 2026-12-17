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
