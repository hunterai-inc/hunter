"""A mailbox that speaks SMTP and IMAP, read without marking anything read (spec: HunterImap)."""

from __future__ import annotations

from . import sb


class HunterImap(sb.SmtpImapProvider):
    """Sellbird's SMTP+IMAP mailbox, sending as the owner. Reading is replaced in Task 2."""
