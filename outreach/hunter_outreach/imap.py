"""A mailbox that speaks SMTP and IMAP, read without marking anything read.

Sellbird's SMTP+IMAP reader asks for UNSEEN mail and marks it seen: replies would vanish from the owner's view, and an
opt-out read just before a crash would be lost. Hunter reads the last 7 days read-only, like its Gmail and Microsoft
readers, and its reply handling already skips a message it has seen before.
"""

from __future__ import annotations

import asyncio
import email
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
    """Sellbird's SMTP+IMAP mailbox, sending as the owner and reading without marking mail read."""

    connect = staticmethod(imaplib.IMAP4_SSL)

    def _open(self):
        conn = self.connect(self.imap_host, self.imap_port)
        try:
            conn.login(self.imap_user, self.imap_pass)
            status, _ = conn.select("INBOX", readonly=True)
            if status != "OK":
                raise RuntimeError("The inbox could not be opened.")
        except Exception:
            self._close(conn)
            raise
        return conn

    @staticmethod
    def _close(conn) -> None:
        try:
            conn.logout()
        except Exception:
            pass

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
            self._close(conn)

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
                        address = parseaddr(str(email.message_from_bytes(part[1]).get("From") or ""))[1]
                        if address.strip():
                            senders.append(address.strip().lower())
            return sorted(set(senders))
        finally:
            self._close(conn)

    async def thread_senders(self, message_id: str, to_email: str, since: date) -> list[str]:
        return await asyncio.to_thread(self._senders, message_id, to_email, since)
