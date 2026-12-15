from datetime import timedelta

import pytest
from conftest import NOW, StandInGmail, inbound, no_sleep, sendable

from hunter_outreach import replies, sb, sender

REPLY = "Thanks Sam, tell me more about the evening cover for our front desk."


async def replied(con):
    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    gmail.inbox = [inbound("ana@lakeview.example", REPLY)]
    await sender.cycle(gmail=gmail, now=NOW + timedelta(hours=1), sleep=no_sleep)


async def test_an_unsorted_reply_is_listed_with_its_words(con):
    await replied(con)
    waiting = replies.pending(con)
    assert len(waiting) == 1 and waiting[0]["text"] == REPLY and waiting[0]["company"] == "Lakeview Dental"


async def test_a_sort_is_kept_only_with_a_quote_from_the_reply_and_updates_the_person(con):
    await replied(con)
    cid = replies.pending(con)[0]["conversation_id"]
    with pytest.raises(ValueError):
        await replies.sort(con, cid, "interested", "We would love a demo tomorrow.")
    with pytest.raises(ValueError, match="interested, not now, no or out of office"):
        await replies.sort(con, cid, "maybe", "tell me more about the evening cover")
    out = await replies.sort(con, cid, "interested", "tell me more about the evening cover")
    assert out["sort"] == "interested" and replies.pending(con) == []
    assert sb.rows("SELECT status FROM prospects")[0]["status"] == "interested"
    with pytest.raises(ValueError, match="already sorted"):
        await replies.sort(con, cid, "no", "tell me more about the evening cover")
