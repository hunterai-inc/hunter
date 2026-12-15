import pytest
from conftest import NEEDS

from hunter import needs

SLUGS = [s["slug"] for s in NEEDS]


@pytest.mark.parametrize("bad, message", [
    ("not a list", "Give the need signals as a list"),
    (NEEDS[:2], "3 to 8 need signals"),
    ([*NEEDS, {**NEEDS[0]}], "Two need signals use the id"),
    ([{**NEEDS[0], "slug": "Bad Id"}, *NEEDS[1:]], "not a usable id"),
    ([{**NEEDS[0], "question": "Voice?"}, *NEEDS[1:]], "ending with"),
    ([{**NEEDS[0], "question": "x" * 150 + "?"}, *NEEDS[1:]], "over 150 characters"),
    ([{**NEEDS[0], "observable": "short"}, *NEEDS[1:]], "needs observable of 10 to 200 characters"),
    ([{**NEEDS[0], "why": ""}, *NEEDS[1:]], "needs why of 10 to 200 characters"),
    ([{**NEEDS[0], "polarity": "maybe"}, *NEEDS[1:]], "polarity need or met"),
    ([{**NEEDS[0], "points": 0}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": 4}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": True}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([{**NEEDS[0], "points": "3"}, *NEEDS[1:]], "points 1, 2 or 3"),
    ([*NEEDS[:3], {**NEEDS[3], "points": 2}], "0 points"),
    ([{**s, "polarity": "met", "points": 0} for s in NEEDS], "At least one need signal must be a sign of need"),
])
def test_a_need_set_must_be_usable(bad, message):
    with pytest.raises(ValueError, match=message):
        needs.validate(bad)


def test_the_lowest_tier_to_email_is_any_some_or_strong():
    assert needs.validate(NEEDS)["min_tier"] == "any"
    assert needs.validate(NEEDS, "strong")["min_tier"] == "strong"
    with pytest.raises(ValueError, match="min_tier must be any, some or strong"):
        needs.validate(NEEDS, "hot")


def test_a_clean_need_set_keeps_its_fields_and_a_met_signal_may_leave_out_points():
    loose = [{**NEEDS[0], "question": "  Does the site ask callers   to leave a message?"}, *NEEDS[1:3],
             {k: v for k, v in NEEDS[3].items() if k != "points"}]
    clean = needs.validate(loose)
    assert clean["signals"][0]["question"] == "Does the site ask callers to leave a message?"
    assert clean["signals"][3]["points"] == 0
    assert set(clean["signals"][0]) == {"slug", "question", "observable", "polarity", "points", "why"}


def test_the_newest_saved_need_set_is_active(con):
    assert needs.active_set(con) is None
    first = needs.save_set(con, NEEDS, "first", "test")
    second = needs.save_set(con, NEEDS, "second", "test", min_tier="strong")
    current = needs.active_set(con)
    assert (current["id"], current["offer"], current["min_tier"]) == (second, "second", "strong") and first < second
    assert [s["slug"] for s in current["signals"]] == SLUGS
