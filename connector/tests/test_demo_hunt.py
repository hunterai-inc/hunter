from types import SimpleNamespace

from conftest import CHECKS, Sleeps, Web, dental, make_sellbird, think

from hunter import actions, checks
from hunter_sellbird import gate, tick
from test_gate_rule import email

# 20 invented dental practices: 8 fit; 6 book online; 4 have one dentist; 1 blocks robots; 1 needs JavaScript.
FIT = range(0, 8)
ONLINE = range(8, 14)
ONE_DENTIST = range(14, 18)


def sites():
    out = {}
    for i in range(20):
        if i in FIT:
            out[f"d{i}.example"] = dental(evenings=i % 2 == 0)
        elif i in ONLINE:
            out[f"d{i}.example"] = dental(phone_only=False)
        elif i in ONE_DENTIST:
            out[f"d{i}.example"] = dental(two=False)
        elif i == 18:
            out[f"d{i}.example"] = dental(robots="User-agent: *\nDisallow: /")
        else:
            out[f"d{i}.example"] = {"robots": "", "pages": {"/": "<html><body><div id='app'></div><script>x()</script></body></html>"}}
    return out


async def test_the_demo_hunt(con, tmp_path):
    from sellbird.send_hooks import Cancel, Hold

    home = await make_sellbird(tmp_path / "sellbird", [(f"c{i}", f"Practice {i}", f"d{i}.example") for i in range(20)])
    actions.run(con, actions.preview(con, "save_checks", inputs={"checks": CHECKS, "offer": "AI receptionists"})["preview_id"], "chat")
    web = Web(sites())
    for _ in range(4):
        async with web.client() as client:
            await tick.step(SimpleNamespace(config=None, state=None), think=think, client=client, sleep=Sleeps(), sellbird_home=home)

    ranked = checks.rank(con, limit=50)
    assert ranked["counts"] == {"fits": 8, "unclear": 2, "does not fit": 10, "not checked": 0}
    assert {r["name"] for r in ranked["leads"] if r["fit"] == "fits"} == {f"Practice {i}" for i in FIT}
    assert ranked["leads"][0]["nice_met"] == "1 of 1"  # the ones open in the evening come first

    assert await gate.rule(email("c0")) is None
    held = await gate.rule(email("c8"))
    assert isinstance(held, Hold) and held.reason.startswith("Doesn't fit: Is booking done by phone only")
    assert await gate.rule(email("c18")) == Hold("Couldn't confirm: Is booking done by phone only, with no online booking?")

    released = checks.account_for_company(con, "c14")
    actions.run(con, actions.preview(con, "release_lead", released)["preview_id"], "chat")
    assert await gate.rule(email("c14")) is None
    cancelled = checks.account_for_company(con, "c0")
    actions.run(con, actions.preview(con, "cancel_lead", cancelled)["preview_id"], "chat")
    assert await gate.rule(email("c0")) == Cancel("Cancelled in Hunter")

    assert all(url.split("/")[2].endswith(".example") for url in web.requests)  # nothing reached the internet
