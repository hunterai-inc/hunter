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
        self.validity, self.uids = b"777", b"41 42"

    def login(self, user, password):
        self.commands.append(("login", user))

    def select(self, box, readonly=False):
        self.commands.append(("select", box, readonly))
        return "OK", [b"1"]

    def response(self, code):
        return "OK", [self.validity] if code == "UIDVALIDITY" else [None]

    def uid(self, command, *args):
        self.commands.append(("uid", command, *args))
        if command.upper() in self.refuse:
            return "NO", [b"refused"]
        if command.upper() == "SEARCH":
            return "OK", [self.uids]
        uid = args[0] if isinstance(args[0], bytes) else str(args[0]).encode()
        return "OK", [(b"%s (UID %s BODY[] {%d}" % (uid, uid, len(REPLY)), REPLY), b")"]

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


def fetched(fake):
    return [c[2] for c in fake.commands if c[:2] == ("uid", "FETCH")]


async def test_a_second_read_of_the_same_inbox_fetches_nothing_again():
    fake = FakeImap()
    box = mailbox_with(fake)
    first = await box.get_replies()
    box.confirm_read()
    assert [m.provider_id for m in first] == ["777:41", "777:42"] and fetched(fake) == [b"41", b"42"]
    assert await box.get_replies() == [] and fetched(fake) == [b"41", b"42"]
    fake.uids = b"41 42 43"
    assert [m.provider_id for m in await box.get_replies()] == ["777:43"] and fetched(fake)[-1] == b"43"


async def test_a_read_not_confirmed_is_fetched_again():
    fake = FakeImap()
    box = mailbox_with(fake)
    await box.get_replies()  # the handler failed: confirm_read never ran
    assert len(await box.get_replies()) == 2 and fetched(fake) == [b"41", b"42", b"41", b"42"]


async def test_a_new_uidvalidity_fetches_the_inbox_again():
    fake = FakeImap()
    box = mailbox_with(fake)
    await box.get_replies()
    box.confirm_read()
    fake.validity = b"778"
    again = await box.get_replies()
    assert [m.provider_id for m in again] == ["778:41", "778:42"] and fetched(fake) == [b"41", b"42", b"41", b"42"]
