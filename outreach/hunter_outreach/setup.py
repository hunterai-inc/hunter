"""Setting up outreach: the Gmail sign-in, the Gmail sender, the sending-domain check and the checklist."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from hunter.store import log

from . import keychain, sb, settings

CHECKLIST = (
    "Email businesses at their work addresses, about something that matters to their work.",
    "Say who you are: your real name, your business, and an address that receives replies.",
    "Keep each subject line honest about what the email is.",
    "Every email carries your postal address and a plain way to opt out. Hunter adds both.",
    "Stop at once when someone opts out. Hunter does this, and keeps them off for good.",
    "Some countries need consent before any marketing email, even to businesses. Check the rules where your recipients are.",
)
NOT_ADVICE = "This is a short checklist, not legal advice."
DOMAIN_DAYS = 30
BLOCKING = ("MX", "SPF", "DMARC")


def _need_settings(con) -> dict:
    s = settings.current(con)
    if not s:
        raise ValueError("Save the sender's details first (outreach_preview with save_outreach_settings).")
    return s


def _client(path: str) -> dict:
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError(f"There is no file at {file}.")
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except ValueError:
        raise ValueError("That file is not the sign-in file Google gives you (it should be JSON).") from None
    block = data.get("installed") if isinstance(data, dict) else None
    if not isinstance(block, dict) or not block.get("client_id") or not block.get("client_secret"):
        raise ValueError("That file is not a Desktop app sign-in client. In Google Cloud, create an OAuth client "
                         "of type Desktop app and download its file.")
    return {"client_id": str(block["client_id"]), "client_secret": str(block["client_secret"])}


async def connect_gmail(con, client_file: str, *, auth=None) -> dict:
    """Run Sellbird's Google sign-in in the browser. The token goes to the keychain, never to a file."""
    s = _need_settings(con)
    client = _client(client_file)
    if not keychain.available():
        raise keychain.Unavailable()  # before opening Google's sign-in: a token with nowhere to go
    tokens = keychain.Tokens(s["address"])
    flow = auth or sb.run_auth_flow

    def run():
        with contextlib.redirect_stdout(sys.stderr):  # Sellbird prints progress; stdout carries the protocol
            return flow(client["client_id"], client["client_secret"], save=tokens.save, expected_address=s["address"])

    ok = await asyncio.to_thread(run)
    if ok:
        keychain.put("gmail-client", json.dumps(client))
    log(con, "gmail_connected" if ok else "gmail_not_connected", "chat", address=s["address"])
    con.commit()
    if not ok:
        return {"connected": False,
                "next": f"Google did not confirm {s['address']}. Sign in again, as {s['address']}, within five minutes."}
    return {"connected": True, "address": s["address"],
            "note": "The Gmail permission is in this computer's keychain. You can delete the downloaded file now.",
            "next": "Check the sending domain with outreach_check_domain."}


def connected(s: dict | None) -> bool:
    return bool(s) and keychain.gmail_client() is not None and keychain.Tokens(s["address"]).load() is not None


def gmail(s: dict, transport=None):
    """Sellbird's Gmail sender for the owner's address, or None when the sign-in is missing."""
    client = keychain.gmail_client()
    if not client or keychain.Tokens(s["address"]).load() is None:
        return None
    env = SimpleNamespace(gmail_client_id=client["client_id"], gmail_client_secret=client["client_secret"])
    return sb.GmailProvider(SimpleNamespace(), env, transport,
                            identity=sb.MailIdentity(address=s["address"], display_name=s["sender_name"]),
                            tokens=keychain.Tokens(s["address"]))


def _checks(domain: str) -> list:
    d = sb.deliverability
    return [d.check_mx(domain), d.check_spf(domain), d.check_dmarc(domain), d.check_dkim(domain),
            d.check_domain_age(domain), *d.check_domain_blocklists(domain)]


async def check_domain(con) -> dict:
    """Sellbird's deliverability checks on the sending domain. Without good MX, SPF and DMARC records, nothing sends."""
    s = _need_settings(con)
    domain = s["address"].split("@", 1)[1]
    found = await asyncio.to_thread(_checks, domain)
    by_name = {c.name: c for c in found}
    good = (sb.deliverability.OK, sb.deliverability.WARN)
    ready = all(name in by_name and by_name[name].status in good for name in BLOCKING)
    results = [{"name": c.name, "status": c.status, "detail": c.detail, "fix": sb.deliverability.how_to_fix(c, domain)}
               for c in found]
    log(con, "domain_checked", "hunter", domain=domain, ready=ready,
        results=[{"name": r["name"], "status": r["status"]} for r in results])
    con.commit()
    return {"domain": domain, "ready": ready, "checks": results,
            "next": ("The domain can send. Make a plan next." if ready else
                     "Fix the records marked fail or info (each says how), then check again. Nothing sends until then.")}


def domain_ready(con, s: dict, now: datetime | None = None) -> tuple[bool, str]:
    domain = s["address"].split("@", 1)[1]
    row = con.execute(
        "SELECT ts, payload FROM event WHERE type='domain_checked' AND json_extract(payload, '$.domain')=?"
        " ORDER BY id DESC LIMIT 1", (domain,)).fetchone()
    if not row:
        return False, f"The sending domain {domain} has not been checked"
    if not json.loads(row["payload"])["ready"]:
        return False, f"The sending domain {domain} needs its MX, SPF or DMARC record fixed"
    checked = datetime.strptime(row["ts"], "%Y-%m-%dT%H:%M:%SZ")
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    if now - checked > timedelta(days=DOMAIN_DAYS):
        return False, f"The sending domain was last checked more than {DOMAIN_DAYS} days ago"
    return True, ""
