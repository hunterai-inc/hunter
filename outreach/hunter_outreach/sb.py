"""The one module that imports Sellbird. Every other module calls Sellbird through these names.

Sellbird (AGPL-3.0-only) is installed at one pinned commit and never patched. It fixes some of
its folders when it is first imported, so this module points it at a folder of Hunter's own
first. Hunter always passes Sellbird's database path, Gmail token store and sender identity
explicitly, so nothing is read from or written to a Sellbird installation of the owner's.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import quote

from hunter import store

PIN = "b9787e43dd06f75fb000b42aab8cd611fd93abb4"
VERSION = "0.5.0"

os.environ["SELLBIRD_HOME"] = str(store.home() / "sellbird-home")  # before the first import of sellbird

from sellbird import deliverability  # noqa: E402
from sellbird.agents.handler import OurText  # noqa: E402  (tells their words from our quote)
from sellbird.agents.handler import _opt_out_reason as opt_out_reason  # noqa: E402  (a pure function)
from sellbird.collectors.discover import (  # noqa: E402
    build_queries, estimate_cost, normalize_domain, provider_menu, run_discovery, site_name_from_html,
)
from sellbird.collectors.people import emails_on_page, find_people  # noqa: E402
from sellbird.config import (  # noqa: E402
    DEFAULT_OPT_OUT_LINE, ComplianceConfig, EnvConfig, ICPConfig, PersonaConfig, ProductConfig, SellbirdConfig,
    SendWindowConfig, WarmupConfig,
)
from sellbird.email_style import style_problems  # noqa: E402
from sellbird.gate import do_not_contact_match, pre_send_check  # noqa: E402
from sellbird.integrations.email_finder import (  # noqa: E402
    DEFAULT_PATTERN, find_email, site_email_evidence, verify_published_address,
)
from sellbird.integrations import email_finder as _email_finder  # noqa: E402
from sellbird.integrations.gmail import GmailProvider, run_auth_flow  # noqa: E402
from sellbird.integrations.gmail import authorized_address as google_address  # noqa: E402
from sellbird.integrations.gmail import API_BASE as GMAIL_API, TOKEN_URL as GOOGLE_TOKEN_URL  # noqa: E402
from sellbird.integrations.microsoft import MicrosoftProvider  # noqa: E402
from sellbird.integrations.microsoft import GRAPH, authorized_address as microsoft_address  # noqa: E402
from sellbird.integrations.microsoft import _token_url as microsoft_token_url  # noqa: E402
from sellbird.integrations.microsoft import run_auth_flow as microsoft_auth_flow  # noqa: E402
from sellbird.integrations.microsoft import SCOPE as MICROSOFT_SCOPE  # noqa: E402
from sellbird.integrations.smtp_mail import SmtpImapProvider, SmtpSettings, imap_problem  # noqa: E402
from sellbird.integrations.mail_provider import InboundMessage as _Inbound, looks_like_bounce  # noqa: E402,F401
from sellbird.integrations.mail_provider import InboundMessage, MailIdentity, strip_quoted_reply  # noqa: E402
from sellbird.models.company import Company  # noqa: E402
from sellbird.models.conversation import Conversation, Message  # noqa: E402
from sellbird.models.prospect import Prospect  # noqa: E402
from sellbird.send_window import in_window, zone_for  # noqa: E402
from sellbird.signals import seed_signal_catalog  # noqa: E402
from sellbird.state import StateManager  # noqa: E402


def claude_cli():
    """Sellbird's Claude Code CLI runtime and its JSON reader, for the check benchmark only.

    outreach/bench/checks/run.py, run by hand, is the one caller. Nothing in this package calls a model; this only
    hands the benchmark Sellbird's modules, so that it reaches Sellbird through this file like everything else.
    """
    from sellbird import claude_runtime
    from sellbird.brain import Brain

    return claude_runtime, Brain._extract_json


async def thread_senders(gmail, thread_ref: str) -> list[str]:
    """The lower-cased From address of every message in one Gmail thread, or raise.

    It asks for each message's From header only, through the provider's own request (gmail.py,
    `_request`), which answers None for any error. A thread that cannot be read in full raises.
    """
    data = await gmail._request("GET", f"/threads/{quote(thread_ref, safe='')}",
                                params={"format": "metadata", "metadataHeaders": "From"})
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list) or not messages:
        raise RuntimeError("Gmail did not return the thread")
    senders = []
    for message in messages:
        headers = ((message.get("payload") if isinstance(message, dict) else None) or {}).get("headers") or []
        found = [parseaddr(str(h.get("value") or ""))[1].strip().lower() for h in headers
                 if isinstance(h, dict) and str(h.get("name") or "").lower() == "from"]
        if not found or not found[0]:
            raise RuntimeError("A message in the thread has no sender")
        senders.append(found[0])
    return senders


@contextmanager
def smtp_probe(allowed: bool):
    """Whether Sellbird's grading may ask a company's own mail server, over SMTP on port 25 from this computer's
    internet address, whether an address exists. When the owner turned it off, Sellbird's SMTP check answers "could
    not tell" for the duration, the answer it gives itself when port 25 is blocked, so an address is graded from what
    the company publishes and the paid checks only. Sellbird's code is not changed; only this one call is answered."""
    if allowed:
        yield
        return
    real = _email_finder.verify_email_smtp

    async def could_not_tell(email: str):
        return None

    _email_finder.verify_email_smtp = could_not_tell
    try:
        yield
    finally:
        _email_finder.verify_email_smtp = real


def folder(workspace: str | None = None) -> Path:
    """The outreach records: Sellbird's database format, in a folder of the Hunter workspace."""
    return store.workspace_dir(workspace) / "outreach"


def db_path(workspace: str | None = None) -> Path:
    return folder(workspace) / "data" / "sellbird.db"


async def state(workspace: str | None = None) -> StateManager:
    """Sellbird's own database layer over the outreach records, created on first use."""
    manager = StateManager(str(db_path(workspace)))
    await manager.init_db()
    return manager


async def cancel_approved(st: StateManager, item_id, reason: str) -> bool:
    """Cancel an email only while it is still approved. False when the sender claimed it or it already changed."""
    async with st._connect() as db:
        cursor = await db.execute(
            "UPDATE outbox SET status='cancelled', error=?, updated_at=? WHERE id=? AND status='approved'",
            (reason, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), item_id))
        await db.commit()
        return cursor.rowcount == 1


async def cancel_drafts(st: StateManager, item_ids, reason: str) -> bool:
    """Cancel drafts still waiting for review, all of them or none. False, with nothing changed, when one of them is
    no longer waiting (approved, edited away or cancelled meanwhile)."""
    ids = list(item_ids)
    if not ids:
        return False
    async with st._connect() as db:
        cursor = await db.execute(
            f"UPDATE outbox SET status='cancelled', error=?, updated_at=? WHERE status='pending_review' AND id IN "
            f"({','.join('?' * len(ids))})",
            (reason, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), *ids))
        if cursor.rowcount != len(ids):
            await db.rollback()
            return False
        await db.commit()
        return True


def rows(sql: str, params: tuple = (), workspace: str | None = None) -> list[dict]:
    """A read of the outreach records, for code that cannot wait on Sellbird's async layer. Never writes."""
    path = db_path(workspace)
    if not path.exists():
        return []
    con = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()
