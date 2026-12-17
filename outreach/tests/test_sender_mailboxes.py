import json
from datetime import date

import httpx
import pytest

from hunter_outreach import imap, mailbox, sb


class FakeGraph:
    def __init__(self, senders):
        self.senders = senders

    def __call__(self, request: httpx.Request):
        assert "conversationId eq 'conv-1'" in request.url.params.get("$filter", "")
        return httpx.Response(200, json={"value": [{"from": {"emailAddress": {"address": a}}} for a in self.senders]})


def graph_box(monkeypatch, answer, owner="sam@owner.example"):
    box = sb.MicrosoftProvider(None, type("E", (), {"m365_client_id": "id", "m365_tenant_id": "common"})(),
                               httpx.MockTransport(answer),
                               identity=sb.MailIdentity(address=owner, display_name="Sam") if owner else None)

    async def token():
        return "t"

    monkeypatch.setattr(box, "_token", token)
    return box


async def test_microsoft_threads_are_read_by_conversation(monkeypatch):
    box = graph_box(monkeypatch, FakeGraph(["Sam@owner.example", "pat@buyer.example"]))
    got = await mailbox.thread_senders(box, {"thread_ref": "conv-1"}, "pat@buyer.example")
    assert got == ["pat@buyer.example", "sam@owner.example"]


async def test_an_empty_microsoft_conversation_cannot_be_checked(monkeypatch):
    with pytest.raises(RuntimeError, match="no message"):
        await mailbox.thread_senders(graph_box(monkeypatch, FakeGraph([])), {"thread_ref": "conv-1"}, "pat@buyer.example")


async def test_a_microsoft_conversation_without_the_owner_s_first_email_cannot_be_checked(monkeypatch):
    with pytest.raises(RuntimeError, match="first email"):
        await mailbox.thread_senders(graph_box(monkeypatch, FakeGraph(["pat@buyer.example"])), {"thread_ref": "conv-1"},
                                     "pat@buyer.example")
    unknown = graph_box(monkeypatch, FakeGraph(["sam@owner.example"]), owner="")
    with pytest.raises(RuntimeError, match="first email"):  # the owner's address is unknown: Hunter cannot tell
        await mailbox.thread_senders(unknown, {"thread_ref": "conv-1"}, "pat@buyer.example")


async def test_a_microsoft_conversation_graph_refuses_cannot_be_checked(monkeypatch):
    box = graph_box(monkeypatch, lambda request: httpx.Response(503, json={"error": {"code": "busy"}}))
    with pytest.raises(httpx.HTTPStatusError):
        await mailbox.thread_senders(box, {"thread_ref": "conv-1"}, "pat@buyer.example")


async def test_a_microsoft_conversation_longer_than_ten_pages_cannot_be_checked(monkeypatch):
    pages = []

    def endless(request):
        pages.append(request.url)
        return httpx.Response(200, json={"value": [{"from": {"emailAddress": {"address": "sam@owner.example"}}}],
                                         "@odata.nextLink": f"https://graph.microsoft.com/v1.0/me/messages?p={len(pages)}"})

    with pytest.raises(RuntimeError, match="longer than Hunter reads"):
        await mailbox.thread_senders(graph_box(monkeypatch, endless), {"thread_ref": "conv-1"}, "pat@buyer.example")
    assert len(pages) == 10


async def test_password_mailbox_threads_use_the_first_email_s_message_id_and_day():
    asked = {}

    class Box(imap.HunterImap):
        def __init__(self):
            pass

        async def thread_senders(self, message_id, to_email, since):
            asked.update(mid=message_id, to=to_email, since=since)
            return ["pat@buyer.example"]

    got = await mailbox.thread_senders(Box(), {"message_id": "<m1@owner.example>", "thread_ref": "<m1@owner.example>",
                                               "sent_at": "2026-12-01T15:00:00"}, "pat@buyer.example")
    assert got == ["pat@buyer.example"]
    assert asked == {"mid": "<m1@owner.example>", "to": "pat@buyer.example", "since": date(2026, 12, 1)}


async def test_a_password_mailbox_thread_with_no_sent_day_cannot_be_checked():
    class Box(imap.HunterImap):
        def __init__(self):
            pass

    with pytest.raises(ValueError):
        await mailbox.thread_senders(Box(), {"message_id": "<m1@owner.example>"}, "pat@buyer.example")


async def test_the_cycle_pauses_in_plain_words_when_no_mailbox_is_connected(con):
    from conftest import save_settings
    from hunter_outreach import sender

    save_settings(con)
    con.commit()
    out = await sender.cycle()
    assert out["paused"]
    st = await sb.state()
    assert await st.get_setting("sending_paused") == ("The mailbox is not connected, or its sign-in was lost. Connect "
                                                     "it again in the dashboard's Setup.")


async def test_an_email_sent_from_a_password_mailbox_is_logged_as_smtp(con):
    from conftest import NOW, StandInGmail, no_sleep, sendable
    from hunter_outreach import sender

    await sendable(con)
    mailbox.log_connected(con, "smtp", "sam@owner.example",
                          servers={"smtp_host": "smtp.owner.example", "smtp_port": 587, "imap_host": "imap.owner.example",
                                   "imap_port": 993, "username": "sam@owner.example"})
    mailbox.secret("smtp", "sam@owner.example").save({"password": "pw"})
    con.commit()
    fake = StandInGmail()
    fake.name = "smtp"
    out = await sender.cycle(gmail=fake, now=NOW, sleep=no_sleep)
    assert out["sent"] == 1
    logged = sb.rows("SELECT details_json FROM actions WHERE action_type='email_sent'")
    assert [json.loads(r["details_json"])["provider"] for r in logged] == ["smtp"]


async def test_a_gmail_thread_with_no_thread_id_holds_the_follow_up(con):
    from conftest import StandInGmail, item
    from hunter_outreach import sender

    box = StandInGmail()
    st = await sb.state()
    why = await sender._thread_hold(con, st, box, {"address": "sam@owner.example"}, {"to_email": "pat@buyer.example"},
                                    {"message_id": "<m1@owner.example>", "thread_ref": ""})
    assert why.startswith("The thread could not be read (ValueError)")
    assert box.requests == []
