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
