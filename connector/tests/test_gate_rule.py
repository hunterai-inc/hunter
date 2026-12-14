import threading

import pytest
from conftest import CHECKS

from hunter import checks, ingest
from hunter_sellbird import gate, plugin


def email(company, kind="sequence", item="o1"):
    from sellbird.models.prospect import Prospect
    from sellbird.send_hooks import SendCheck

    return SendCheck(item={"id": item, "kind": kind}, prospect=Prospect(company_id=company), config=None, state=None)


async def test_cold_email_to_an_unchecked_company_waits_and_the_decision_is_logged_once(con):
    from sellbird.send_hooks import Hold

    ingest.import_rows(con, "account", [{"_id": "c1", "name": "Lakeview Dental", "domain": "lakeview.example"}], "sellbird")
    checks.save_set(con, CHECKS, "x", "test")
    con.commit()
    assert await gate.rule(email("c1")) == Hold("Waiting to be checked")
    assert await gate.rule(email("c1")) == Hold("Waiting to be checked")
    logged = con.execute("SELECT COUNT(*) FROM event WHERE type='action' AND actor='hunter'").fetchone()[0]
    assert logged == 1


async def test_a_reply_to_someone_who_wrote_back_is_never_held(con):
    assert await gate.rule(email("c1", kind="reply")) is None


def test_the_extension_registers_its_step_and_its_rule():
    from sellbird import extensions

    registry = extensions.reset_for_tests()
    plugin.install(registry)
    assert list(registry.tick_steps) == ["hunter.check"] and list(registry.send_rules) == ["hunter.fit"]


async def test_an_unsupported_sellbird_holds_cold_email_instead_of_stopping_sellbird(monkeypatch):
    from sellbird import extensions
    from sellbird.send_hooks import Hold

    monkeypatch.setattr(plugin, "version", lambda name: "9.9.9")
    registry = extensions.reset_for_tests()
    plugin.install(registry)
    assert registry.tick_steps == {}
    assert await registry.send_rules["hunter.fit"](email("c1")) == Hold("Hunter does not support Sellbird 9.9.9 yet")


def test_sellbird_finds_the_extension_by_its_entry_point():
    from importlib.metadata import entry_points

    assert "hunter" in {ep.name for ep in entry_points(group="sellbird.extensions")}


async def test_the_rule_reads_hunter_s_store_off_the_event_loop(con, monkeypatch):
    threads, real = [], checks.gate
    monkeypatch.setattr(checks, "gate", lambda c, company: threads.append(threading.current_thread()) or real(c, company))
    await gate.rule(email("c1"))
    assert threads and threads[0] is not threading.main_thread()
