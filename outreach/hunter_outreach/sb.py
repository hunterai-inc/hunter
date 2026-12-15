"""The one module that imports Sellbird. Every other module calls Sellbird through these names.

Sellbird (AGPL-3.0-only) is installed at one pinned commit and never patched. It fixes some of
its folders when it is first imported, so this module points it at a folder of Hunter's own
first. Hunter always passes Sellbird's database path, Gmail token store and sender identity
explicitly, so nothing is read from or written to a Sellbird installation of the owner's.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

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
from sellbird.integrations.gmail import GmailProvider, run_auth_flow  # noqa: E402
from sellbird.integrations.mail_provider import InboundMessage, MailIdentity, strip_quoted_reply  # noqa: E402
from sellbird.models.company import Company  # noqa: E402
from sellbird.models.conversation import Conversation, Message  # noqa: E402
from sellbird.models.prospect import Prospect  # noqa: E402
from sellbird.send_window import in_window, zone_for  # noqa: E402
from sellbird.signals import seed_signal_catalog  # noqa: E402
from sellbird.state import StateManager  # noqa: E402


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
