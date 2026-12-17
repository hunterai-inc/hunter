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
    assert "m1@owner.example" in flat and "pat@buyer.example" in flat and "30-Nov-2026" in flat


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


async def test_a_message_the_server_sent_no_body_for_is_fetched_again():
    class NoBody(FakeImap):
        def uid(self, command, *args):
            if command.upper() == "FETCH" and args[0] == b"42":
                self.commands.append(("uid", command, *args))
                return "OK", [b")"]  # OK, but no message: it may hold an opt-out, so it is read again
            return super().uid(command, *args)

    fake = NoBody()
    box = mailbox_with(fake)
    assert [m.provider_id for m in await box.get_replies()] == ["777:41"]
    box.confirm_read()
    await box.get_replies()
    assert fetched(fake) == [b"41", b"42", b"42"]


async def test_a_new_uidvalidity_fetches_the_inbox_again():
    fake = FakeImap()
    box = mailbox_with(fake)
    await box.get_replies()
    box.confirm_read()
    fake.validity = b"778"
    again = await box.get_replies()
    assert [m.provider_id for m in again] == ["778:41", "778:42"] and fetched(fake) == [b"41", b"42", b"41", b"42"]


def test_the_inbox_connection_gives_up_after_30_seconds(monkeypatch):
    opened = []

    def ssl(host, port, **kwargs):
        opened.append((host, port, kwargs))
        return FakeImap()

    monkeypatch.setattr(imap.imaplib, "IMAP4_SSL", ssl)
    box = imap.HunterImap(SimpleNamespace(), SimpleNamespace(),
                          identity=sb.MailIdentity(address="sam@owner.example", display_name="Sam"),
                          smtp=sb.SmtpSettings(host="smtp.mail.example", username="sam@owner.example", password="pw",
                                               imap_host="imap.mail.example"))
    box._close(box._open())
    assert opened == [("imap.mail.example", 993, {"timeout": 30})]


async def test_the_thread_check_looks_from_the_day_before_the_first_email():
    fake = FakeImap()
    await mailbox_with(fake).thread_senders("<m1@owner.example>", "pat@buyer.example", date(2026, 12, 1))
    flat = " ".join(" ".join(map(str, c)) for c in fake.commands)
    assert "SINCE 30-Nov-2026" in flat  # a first email sent late on 1 December in another time zone is still found


def test_imap_days_use_english_month_names_whatever_the_locale():
    import locale

    before = locale.setlocale(locale.LC_TIME)
    for name in ("de_DE.UTF-8", "fr_FR.UTF-8", "de_DE", "fr_FR"):
        try:
            locale.setlocale(locale.LC_TIME, name)
            break
        except locale.Error:
            continue
    try:
        assert imap._imap_day(date(2026, 5, 3)) == "03-May-2026"
        assert imap._imap_day(date(2026, 12, 1)) == "01-Dec-2026"
        assert imap._imap_day(date(2026, 3, 9)) == "09-Mar-2026"
    finally:
        locale.setlocale(locale.LC_TIME, before)


def test_a_quoted_search_term_carries_no_line_break():
    assert imap._quoted('<m1@owner.example>\r\nX DELETE "a"\\') == '"<m1@owner.example>X DELETE a"'
