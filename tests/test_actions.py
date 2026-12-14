import pytest
from conftest import CHECKS

from hunter import actions, checks


def test_a_preview_says_what_will_happen_and_running_it_does_it(con, lead):
    shown = actions.preview(con, "release_lead", lead)
    assert shown["target"] == f"account:{lead}" and "Lakeview Dental" in shown["will_happen"]
    assert checks.lead_state(con, lead) == ""
    done = actions.run(con, shown["preview_id"], "chat")
    assert done["done"] == "release_lead" and checks.lead_state(con, lead) == "released"
    event = con.execute("SELECT actor, payload FROM event WHERE type='action'").fetchone()
    assert event["actor"] == "chat" and f'"target": "account:{lead}"' in event["payload"]


def test_saving_checks_is_an_action(con):
    shown = actions.preview(con, "save_checks", inputs={"checks": CHECKS, "offer": "AI receptionists"})
    assert "3 checks" in shown["will_happen"] and "Nothing is sent." in shown["will_happen"]
    actions.run(con, shown["preview_id"], "chat")
    assert checks.active_set(con)["offer"] == "AI receptionists"


def test_a_bad_check_set_is_refused_at_preview(con):
    with pytest.raises(ValueError, match="3 to 8 checks"):
        actions.preview(con, "save_checks", inputs={"checks": CHECKS[:1]})


def test_a_preview_runs_once(con, lead):
    shown = actions.preview(con, "cancel_lead", lead)
    actions.run(con, shown["preview_id"], "chat")
    with pytest.raises(ValueError, match="already used"):
        actions.run(con, shown["preview_id"], "chat")


def test_a_preview_expires_after_thirty_minutes(con, lead, monkeypatch):
    monkeypatch.setattr(actions, "now", lambda: "2026-01-01T00:00:00Z")
    shown = actions.preview(con, "release_lead", lead)
    monkeypatch.undo()
    with pytest.raises(ValueError, match="expired"):
        actions.run(con, shown["preview_id"], "chat")


def test_a_made_up_preview_id_is_refused(con, lead):
    good = actions.preview(con, "release_lead", lead)["preview_id"]
    forged = good[:-1] + ("1" if good[-1] == "0" else "0")
    with pytest.raises(ValueError, match="No preview has that id"):
        actions.run(con, forged, "chat")
    with pytest.raises(ValueError, match="No preview has that id"):
        actions.run(con, "nonsense", "chat")


def test_unknown_actions_and_targets_are_refused(con):
    with pytest.raises(ValueError, match="is not an action"):
        actions.preview(con, "send_everything")
    with pytest.raises(ValueError, match="No company has id 999"):
        actions.preview(con, "release_lead", 999)


def test_a_failed_action_is_logged_with_its_error(con, monkeypatch):
    shown = actions.preview(con, "save_checks", inputs={"checks": CHECKS, "offer": "x"})

    def broken(*args):
        raise ValueError("the store is full")

    monkeypatch.setattr(checks, "save_set", broken)
    with pytest.raises(ValueError, match="the store is full"):
        actions.run(con, shown["preview_id"], "chat")
    payload = con.execute("SELECT payload FROM event WHERE type='action'").fetchone()["payload"]
    assert '"error": "the store is full"' in payload


def test_hunters_own_decisions_are_logged_once(con):
    assert actions.record_decision(con, "hold_email", "outbox:o1", reason="Waiting to be checked")
    assert not actions.record_decision(con, "hold_email", "outbox:o1", reason="Waiting to be checked")
    assert actions.record_decision(con, "hold_email", "outbox:o1", reason="Couldn't confirm: x")
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='action' AND actor='hunter'").fetchone()[0] == 2


def test_two_runs_racing_past_the_status_check_apply_once(con, lead, monkeypatch):
    from hunter import store

    shown = actions.preview(con, "cancel_lead", lead)
    other = store.connect()
    real_digest = actions._digest
    raced = []

    def digest_then_race(*args):
        if not raced:  # run() has read 'pending'; another process runs the same preview now
            raced.append(True)
            actions.run(other, shown["preview_id"], "other")
        return real_digest(*args)

    monkeypatch.setattr(actions, "_digest", digest_then_race)
    with pytest.raises(ValueError, match="already used"):
        actions.run(con, shown["preview_id"], "chat")
    other.close()
    rows = con.execute("SELECT actor, payload FROM event WHERE type='action'").fetchall()
    assert len(rows) == 1 and rows[0]["actor"] == "other" and '"error"' not in rows[0]["payload"]


def test_an_unexpected_error_is_logged_and_nothing_else_persists(con, lead, monkeypatch):
    def apply_then_crash(con, target_id, inputs, actor):
        con.execute("INSERT INTO proposal(kind, title, payload, status, created_at, created_by) VALUES ('stray', 's', '{}', 'pending', 't', 'x')")
        raise RuntimeError("disk on fire")

    monkeypatch.setitem(actions.ACTIONS, "cancel_lead", (actions.ACTIONS["cancel_lead"][0], apply_then_crash))
    shown = actions.preview(con, "cancel_lead", lead)
    with pytest.raises(RuntimeError, match="disk on fire"):
        actions.run(con, shown["preview_id"], "chat")
    con.commit()  # a later commit on the same connection must not resurrect anything
    payloads = [r["payload"] for r in con.execute("SELECT payload FROM event WHERE type='action'")]
    assert len(payloads) == 1 and '"error": "disk on fire"' in payloads[0]
    assert con.execute("SELECT status FROM proposal WHERE kind='action_preview'").fetchone()["status"] == "used"
    assert con.execute("SELECT COUNT(*) FROM proposal WHERE kind='stray'").fetchone()[0] == 0


def test_previews_say_a_released_lead_keeps_getting_cold_email(con, lead):
    kept = "A lead you released keeps getting cold email."
    assert kept in actions.preview(con, "recheck_lead", lead)["will_happen"]
    assert kept in actions.preview(con, "save_checks", inputs={"checks": CHECKS, "offer": "x"})["will_happen"]
    suggestion = con.execute(
        "INSERT INTO proposal(kind, title, payload, created_at, created_by) VALUES ('check_change', 'x', ?, 'now', 'hunter')",
        ('{"check_set": 1, "slug": "evening_hours", "change": "drop", "why": "It made no difference."}',),
    ).lastrowid
    assert kept in actions.preview(con, "accept_check_change", suggestion)["will_happen"]
    released = actions.preview(con, "release_lead", lead)["will_happen"]
    assert "every future cold email to Lakeview Dental goes, not only the ones queued now, until you cancel" in released
