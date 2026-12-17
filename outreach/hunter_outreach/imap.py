"""A mailbox that speaks SMTP and IMAP, read without marking anything read.

Sellbird's SMTP+IMAP reader asks for UNSEEN mail and marks it seen: replies would vanish from the owner's view, and an
opt-out read just before a crash would be lost. Hunter reads the last 7 days read-only, like its Gmail and Microsoft
readers, and its reply handling already skips a message it has seen before.

The sender keeps one HunterImap across its cycles, so each message is downloaded once: a read fetches only the UIDs
it has not fetched before, and they count as fetched once the reply handling confirms it handled them (confirm_read).
A new UIDVALIDITY means the server renumbered the inbox: everything is fetched again.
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
TIMEOUT = 30  # seconds: a server that stops answering must not hold up a sender cycle for ever
_UID = re.compile(rb"UID (\d+)")
# IMAP dates use English month names, whatever the computer's language (strftime's %b follows the locale).
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _imap_day(day: date) -> str:
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year:04d}"


def _quoted(text: str) -> str:
    """A quoted IMAP string: no backslash, quote or line break can end it early or start a new command."""
    return '"' + re.sub(r'[\\"\r\n]', "", str(text)) + '"'


class HunterImap(sb.SmtpImapProvider):
    """Sellbird's SMTP+IMAP mailbox, sending as the owner and reading without marking mail read."""

    connect = staticmethod(lambda host, port: imaplib.IMAP4_SSL(host, port, timeout=TIMEOUT))

    def _fetched_state(self) -> tuple:
        if not hasattr(self, "_seen"):
            self._validity, self._seen, self._pending = None, set(), set()
        return self._validity, self._seen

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
        old, seen = self._fetched_state()
        self._pending = set()
        conn = self._open()
        try:
            validity = ((conn.response("UIDVALIDITY")[1] or [b"0"])[0] or b"0").decode()
            if validity != old:  # the inbox was renumbered: nothing fetched before counts
                self._validity, self._seen = validity, set()
                seen = self._seen
            since = _imap_day(datetime.now(timezone.utc).date() - timedelta(days=READ_DAYS))
            new = [uid for uid in self._search(conn, "SINCE", since) if f"{validity}:{uid.decode()}" not in seen]
            out, done = [], set()
            for uid in new[-limit:]:
                status, parts = conn.uid("FETCH", uid, "(UID BODY.PEEK[])")
                if status != "OK":
                    raise RuntimeError(f"The mail server refused to read a message ({status}).")
                bodies = [part for part in parts or [] if isinstance(part, tuple)]
                for part in bodies:
                    message = self._parse_rfc822(part[1])
                    if message:
                        found = _UID.search(part[0])
                        message.provider_id = f"{validity}:{(found.group(1) if found else uid).decode()}"
                        out.append(message)
                if bodies:  # an OK with no message is read again: it may hold an opt-out
                    done.add(f"{validity}:{uid.decode()}")
            self._pending = done
            return out
        finally:
            self._close(conn)

    async def get_replies(self, limit: int = MAX_READ) -> list:
        return await asyncio.to_thread(self._read, limit)

    def confirm_read(self) -> None:
        """The reply handling handled everything the last read returned: those messages are not fetched again."""
        validity, seen = self._fetched_state()
        seen |= {key for key in self._pending if key.split(":", 1)[0] == validity}
        self._pending = set()

    def _senders(self, message_id: str, to_email: str, since: date) -> list[str]:
        conn = self._open()
        try:
            mid = _quoted(message_id.strip())
            uids = set(self._search(conn, "OR", "HEADER", "In-Reply-To", mid, "HEADER", "References", mid))
            # The first email's day is in UTC; the server may file it under the day before in its own time zone.
            day = _imap_day(since - timedelta(days=1))
            uids |= set(self._search(conn, "FROM", _quoted(to_email), "SINCE", day))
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
