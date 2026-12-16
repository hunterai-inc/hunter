import json

import pytest
from conftest import BOOKING, CHECKS, NEEDS, TEAM, save_page

from hunter import actions, checks, needs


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
    said = actions.preview(con, "accept_check_change", suggestion)["will_happen"]
    assert "Each company keeps its last reading" in said
    assert "companies that were waiting only because of this check may now get cold email" in said
    released = actions.preview(con, "release_lead", lead)["will_happen"]
    assert ("every future cold email to the company named “Lakeview Dental” goes, not only the ones queued now, "
            "until you cancel") in released


PARKING = {"slug": "parking", "question": "Does the practice mention parking for patients?", "role": "nice"}


def _checked_with_a_drop_suggested(con, lead):
    checks.save_set(con, [*CHECKS, PARKING], "offer", "t")
    con.commit()
    save_page(con, lead, "https://lakeview.example/", BOOKING + " " + TEAM)
    checks.record_answers(con, lead, [
        {"slug": "phone_only_booking", "answer": "yes", "quote": "We take appointments by phone only.", "url": "https://lakeview.example/"},
        {"slug": "several_dentists", "answer": "yes", "quote": "Dr. Avery and Dr. Brooks see patients", "url": "https://lakeview.example/"},
    ], "t")
    old = checks.active_set(con)["id"]
    cur = con.execute(
        "INSERT INTO proposal(kind, title, payload, created_at, created_by) VALUES ('check_change', 'x', ?, '2026-12-14T00:00:00Z', 'hunter')",
        (json.dumps({"check_set": old, "slug": "parking", "change": "drop", "why": "It made no clear difference."}),))
    con.commit()
    return old, cur.lastrowid


def test_dropping_a_check_keeps_every_company_s_reading(con, lead):
    old, suggestion = _checked_with_a_drop_suggested(con, lead)
    done = actions.run(con, actions.preview(con, "accept_check_change", suggestion)["preview_id"], "owner")
    current = checks.active_set(con)
    assert current["id"] == done["check_set"] != old
    assert checks.fit(current, checks.answers(con, lead, current)) == "fits"


def test_a_recheck_asked_for_before_the_change_still_happens(con, lead):
    _, suggestion = _checked_with_a_drop_suggested(con, lead)
    actions.run(con, actions.preview(con, "recheck_lead", lead)["preview_id"], "owner")
    actions.run(con, actions.preview(con, "accept_check_change", suggestion)["preview_id"], "owner")
    assert checks.answers(con, lead, checks.active_set(con)) is None


def test_old_previews_are_marked_expired_when_a_new_one_is_made(con, lead):
    actions.preview(con, "cancel_lead", lead)
    con.execute("UPDATE proposal SET created_at='2026-01-01T00:00:00Z' WHERE kind='action_preview'")
    actions.preview(con, "cancel_lead", lead)
    statuses = [r["status"] for r in con.execute("SELECT status FROM proposal WHERE kind='action_preview' ORDER BY id")]
    assert statuses == ["expired", "pending"]


def test_saving_need_signals_is_previewed_and_says_whether_email_waits(con):
    calm = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "offer": "AI receptionists"})
    assert "only change the order of leads that fit" in calm["will_happen"]
    assert "no email waits for need evidence" in calm["will_happen"] and "until it qualifies" not in calm["will_happen"]
    assert "(sign of need, 3 points). Counts as evidence:" in calm["will_happen"]
    assert "(sign of need, 1 point). Counts as evidence:" in calm["will_happen"]
    assert "(may already be met). Counts as evidence:" in calm["will_happen"]
    assert calm["will_happen"].endswith("\nNothing is sent.")
    strict = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "some"})
    assert "Some need evidence or Strong need evidence" in strict["will_happen"]
    assert "waits" in strict["will_happen"] and "A lead you released keeps getting cold email." in strict["will_happen"]
    done = actions.run(con, strict["preview_id"], "chat")
    current = needs.active_set(con)
    assert done["need_set"] == current["id"] and current["min_tier"] == "some" and len(current["signals"]) == 4
    with pytest.raises(ValueError, match="3 to 8 need signals"):
        actions.preview(con, "save_needs", 0, {"signals": NEEDS[:2]})


def test_saving_need_signals_without_a_level_keeps_the_level_chosen_and_says_so(con):
    actions.run(con, actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "strong"})["preview_id"],
                "chat")
    again = actions.preview(con, "save_needs", 0, {"signals": NEEDS})  # the model left min_tier out
    assert "Cold email goes only to companies with Strong need evidence." in again["will_happen"]
    assert "The level is" not in again["will_happen"]
    actions.run(con, again["preview_id"], "chat")
    assert needs.active_set(con)["min_tier"] == "strong"
    calm = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "any"})
    assert "Every company that fits can get cold email" in calm["will_happen"]
    assert "The level is" not in calm["will_happen"]
    assert "This removes the level you chose (Strong need evidence)" in calm["will_happen"]
    eased = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "some"})
    assert "This lowers the level you chose from Strong need evidence to Some need evidence" in eased["will_happen"]


def test_the_need_preview_shows_what_counts_as_evidence_and_why(con):
    shown = actions.preview(con, "save_needs", 0, {"signals": NEEDS})["will_happen"]
    for signal in NEEDS:
        assert signal["observable"] in shown and signal["why"] in shown


def test_the_need_preview_names_the_signals_each_company_is_read_against_again(con):
    actions.run(con, actions.preview(con, "save_needs", 0, {"signals": NEEDS})["preview_id"], "chat")
    same = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "some"})["will_happen"]
    assert "Every signal is unchanged, so each company keeps its findings." in same
    changed = [{**NEEDS[0], "question": "Does the site tell callers to leave a voicemail?"}, *NEEDS[1:]]
    shown = actions.preview(con, "save_needs", 0, {"signals": changed})["will_happen"]
    assert ("Each company keeps its findings for the unchanged signals, and is read again for 1 new or changed "
            "signal: Does the site tell callers to leave a voicemail?") in shown


def test_the_save_needs_preview_at_level_any_says_a_site_read_again_has_its_fit_checked_again(con):
    said = actions.preview(con, "save_needs", 0, {"signals": NEEDS, "min_tier": "any"})["will_happen"]
    assert "never hold cold email" not in said
    assert said.endswith(
        "Every company that fits can get cold email: these signals only change the order of leads that fit, and no "
        "email waits for need evidence.\nA company whose saved pages are over 30 days old has its site read again to answer them, and then "
        "its fit is checked again in full: its email waits until those answers are recorded.\nNothing is sent.")


def test_the_need_preview_is_a_short_sentence_then_one_line_per_signal(con):
    said = actions.preview(con, "save_needs", 0, {"signals": NEEDS})["will_happen"]
    lines = said.split("\n")
    assert lines[0] == f"This saves {len(NEEDS)} need signals as the active set:"
    assert [line[2:].split(" (")[0] for line in lines[1:1 + len(NEEDS)]] == [s["question"] for s in NEEDS]
    assert all(line.startswith("- ") and ";" not in line for line in lines[1:1 + len(NEEDS)])
    assert not any(line.startswith("- ") for line in lines[1 + len(NEEDS):])
