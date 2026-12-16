"""Changes from the dashboard: the same previews as chat, run only on Confirm, as the owner, for four actions only."""

from conftest import SETTINGS, TARGET, drafted, save_settings

from hunter import actions
from hunter_outreach import login, sb, sender

NEEDS = {
    "signals": [
        {"slug": "voicemail_language", "question": "Does the site ask callers to leave a message?",
         "observable": "Words such as leave a message or if we miss your call", "polarity": "need", "points": 3,
         "why": "Missed calls are the problem the offer solves."},
        {"slug": "phone_only_booking", "question": "Is booking done by phone only, with no online booking?",
         "observable": "Call us to book, and no booking link anywhere", "polarity": "need", "points": 2,
         "why": "Every booking needs someone free to answer the phone."},
        {"slug": "answering_service", "question": "Does the site mention an answering service?",
         "observable": "Words such as 24/7 answering service", "polarity": "met", "points": 0,
         "why": "The practice may already have its calls answered."},
    ],
    "min_tier": "any", "offer": "A phone answering service for busy dental practices.",
}


async def preview(dash, action, inputs=None):
    r = await dash.post("/api/preview", json={"action": action, "inputs": inputs or {}})
    assert r.status_code == 200, r.text
    return r.json()


def actor_of(con, action):
    return con.execute("SELECT actor FROM event WHERE type='action' AND json_extract(payload, '$.action')=? "
                       "ORDER BY id DESC LIMIT 1", (action,)).fetchone()[0]


async def test_approving_runs_the_same_batch_preview_as_chat_with_the_pane_as_actor(con, dash):
    _, ids = await drafted(con)
    shown = await preview(dash, "approve_emails", {"item_ids": ids})
    assert shown["will_happen"].startswith("This approves 3 emails to 1 people") and len(shown["emails"]) == 3
    assert shown["left_out"] == []
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "approve_emails"})
    done = r.json()
    assert r.status_code == 200 and done["done"] == "approve_emails" and done["then"]["approved"] == 3
    assert {row["status"] for row in sb.rows("SELECT status FROM outbox")} == {"approved"}
    assert actor_of(con, "approve_emails") == "dashboard (pane)"


async def test_settings_saved_from_the_dashboard_are_recorded_as_the_pane_s(con, dash):
    shown = await preview(dash, "save_outreach_settings", SETTINGS)
    assert "This saves the outreach settings" in shown["will_happen"]
    assert (await dash.post("/api/run", json={"preview_id": shown["preview_id"]})).status_code == 200
    row = con.execute("SELECT actor, payload FROM event WHERE type='outreach_settings' ORDER BY id DESC").fetchone()
    assert row["actor"] == "dashboard (pane)" and '"sam@owner.example"' in row["payload"]


async def test_need_signals_are_saved_through_the_same_preview_as_chat(con, dash):
    from hunter import needs

    shown = await preview(dash, "save_needs", NEEDS)
    assert shown["action"] == "save_needs"
    ran = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "save_needs"})
    assert ran.status_code == 200, ran.text
    saved = needs.active_set(con)
    assert [s["slug"] for s in saved["signals"]] == ["voicemail_language", "phone_only_booking", "answering_service"]
    assert actor_of(con, "save_needs") == "dashboard (pane)"


async def test_the_dashboard_previews_only_its_four_actions(con, dash):
    for action in ("save_target", "start_sender", "find_companies", "send_everything"):
        r = await dash.post("/api/preview", json={"action": action, "inputs": {}})
        assert r.status_code == 400 and "previews only" in r.json()["message"], action
    bad = await dash.post("/api/preview", json={"action": "save_outreach_settings", "inputs": ["not", "an", "object"]})
    assert bad.status_code == 400 and "inputs" in bad.json()["message"]


async def test_the_dashboard_will_not_run_a_preview_made_in_chat_for_another_action(con, dash):
    save_settings(con)
    chat = actions.preview(con, "save_target", 0, TARGET)
    r = await dash.post("/api/run", json={"preview_id": chat["preview_id"]})
    assert r.status_code == 400 and "runs only previews of" in r.json()["message"]
    pending = con.execute("SELECT status FROM proposal WHERE kind='action_preview' ORDER BY id DESC").fetchone()[0]
    assert pending == "pending"  # refused before it was claimed: chat can still run it


async def test_a_preview_run_under_another_action_s_name_is_refused(con, dash):
    shown = await preview(dash, "save_outreach_settings", SETTINGS)
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "approve_emails"})
    assert r.status_code == 400 and "another action" in r.json()["message"]
    missing = await dash.post("/api/run", json={"preview_id": "999-abc"})
    assert missing.status_code == 400 and "No preview has that id" in missing.json()["message"]


async def test_a_preview_runs_once_even_when_confirmed_twice(con, dash):
    _, ids = await drafted(con)
    shown = await preview(dash, "approve_emails", {"item_ids": ids})
    first = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "approve_emails"})
    second = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "approve_emails"})
    assert first.status_code == 200 and second.status_code == 400
    assert "already used" in second.json()["message"]
    approvals = con.execute("SELECT COUNT(*) FROM event WHERE type='action' AND "
                            "json_extract(payload, '$.action')='approve_emails'").fetchone()[0]
    assert approvals == 1


async def test_an_expired_preview_is_refused_and_changes_nothing(con, dash, monkeypatch):
    from datetime import datetime, timedelta, timezone

    shown = await preview(dash, "save_outreach_settings", SETTINGS)
    later = datetime.now(timezone.utc) + timedelta(minutes=actions.PREVIEW_MINUTES + 1)

    class Later(datetime):  # the owner left the confirm dialog open for 31 minutes
        @classmethod
        def now(cls, tz=None):
            return later

    monkeypatch.setattr(actions, "datetime", Later)
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "save_outreach_settings"})
    assert r.status_code == 400 and "expired" in r.json()["message"]
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_settings'").fetchone()[0] == 0


async def test_pause_acts_at_once_and_resume_needs_a_confirmed_preview(con, dash):
    paused = (await dash.post("/api/pause", json={})).json()
    assert paused == {"paused": True, "workspace": "default"}
    st = await sb.state()
    assert await st.get_setting(sender.PAUSED) == "Paused from the dashboard"
    assert con.execute("SELECT actor FROM event WHERE type='outreach_paused'").fetchone()[0] == "dashboard (pane)"
    shown = await preview(dash, "resume_outreach")
    assert shown["will_happen"].startswith("Sending resumes.")
    done = (await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "resume_outreach"})).json()
    assert done["then"] == {"resumed": True} and not await st.get_setting(sender.PAUSED)
    assert con.execute("SELECT actor FROM event WHERE type='outreach_resumed'").fetchone()[0] == "dashboard (pane)"


async def test_while_the_sender_sends_from_another_workspace_the_dashboard_changes_nothing_but_pause_works(con, dash):
    login.record("elsewhere")
    r = await dash.post("/api/preview", json={"action": "save_outreach_settings", "inputs": SETTINGS})
    assert r.status_code == 400 and "'elsewhere' workspace" in r.json()["message"]
    paused = (await dash.post("/api/pause", json={"reason": "Lunch"})).json()
    assert paused == {"paused": True, "workspace": "elsewhere"}
    assert await (await sb.state("elsewhere")).get_setting(sender.PAUSED) == "Lunch"


async def test_chat_runs_still_record_chat_as_the_actor(con):
    from hunter_outreach import mcp_server

    shown = actions.preview(con, "save_outreach_settings", 0, SETTINGS)
    await mcp_server.outreach_run(shown["preview_id"])
    assert actor_of(con, "save_outreach_settings") == "chat"


def test_the_dashboard_process_knows_the_four_actions_and_the_outreach_hooks(tmp_path):
    """The dashboard is served by its own process, which never imports the MCP server: making the app must register
    outreach's actions and after-the-yes steps there too. Checked in a fresh interpreter, as `--port` starts it."""
    import os
    import subprocess
    import sys

    script = (
        "from pathlib import Path\n"
        "import sys\n"
        "from hunter_outreach.dashboard import app, api\n"
        "from hunter_outreach import registry\n"
        "from hunter import actions\n"
        "app.create_app(token_path=Path(sys.argv[1]), instance='x')\n"
        "app.create_app(token_path=Path(sys.argv[1]), instance='y')  # twice is harmless\n"
        "missing = [a for a in api.ALLOWED if a not in actions.ACTIONS]\n"
        "hooks = {'approve_emails', 'resume_outreach'} - set(registry.HOOKS)\n"
        "assert not missing and not hooks, (missing, sorted(hooks))\n"
        "print('registered')\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("HUNTER_WORKSPACE",)}
    env.update(HUNTER_HOME=str(tmp_path / "home"), NO_PROXY="*", HTTPS_PROXY="", HTTP_PROXY="")
    done = subprocess.run([sys.executable, "-c", script, str(tmp_path / "token")], env=env, capture_output=True,
                          text=True, timeout=60, cwd=tmp_path)
    assert done.returncode == 0 and done.stdout.strip() == "registered", done.stderr[-2000:]


async def test_a_run_is_refused_while_the_sender_sends_from_another_workspace(con, dash):
    shown = await preview(dash, "save_outreach_settings", SETTINGS)  # made before the demo started sending
    login.record("elsewhere")
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "save_outreach_settings"})
    assert r.status_code == 400 and "'elsewhere' workspace" in r.json()["message"]
    pending = con.execute("SELECT status FROM proposal WHERE kind='action_preview' ORDER BY id DESC").fetchone()[0]
    assert pending == "pending"
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_settings'").fetchone()[0] == 0


# --- Fable audit fixes: whoever drives the pane can approve, and it is recorded as the pane (server I1) -------------


async def test_a_dashboard_approval_is_recorded_as_the_pane_s_never_as_yours_and_still_sends(con, dash):
    from datetime import datetime

    from conftest import connect, domain_checked

    from hunter_outreach import sendcheck, settings

    connect()
    _, ids = await drafted(con)
    domain_checked(con)
    shown = await preview(dash, "approve_emails", {"item_ids": ids})
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"], "action": "approve_emails"})
    assert r.status_code == 200, r.text
    marks = {row["approved_by"] for row in sb.rows("SELECT approved_by FROM outbox")}
    assert marks == {"dashboard (pane)"}  # never 'you': nobody can tell who clicked in the pane
    st = await sb.state()
    ctx = await sendcheck.context(con, st, settings.current(con), datetime(2099, 1, 1))
    first = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert await sendcheck.approved(ctx, first) == ("send", "")  # the sender accepts the pane's approval


async def test_the_owner_token_only_makes_sign_in_links_it_never_previews_or_runs(con, dash):
    owner = {"Authorization": f"Bearer {dash.owner_token}"}
    r = await dash.post("/api/preview", json={"action": "save_outreach_settings", "inputs": SETTINGS}, headers=owner)
    assert r.status_code == 403
    shown = await preview(dash, "save_outreach_settings", SETTINGS)
    r = await dash.post("/api/run", json={"preview_id": shown["preview_id"]}, headers=owner)
    assert r.status_code == 403
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_settings'").fetchone()[0] == 0


async def test_approve_selected_changes_nothing_before_confirm_and_runs_no_guardrail(con, dash, monkeypatch):
    from hunter_outreach import plan

    async def guard(con_):
        raise AssertionError("the plan's guardrails ran before Confirm")

    monkeypatch.setattr(plan, "guard", guard)
    _, ids = await drafted(con)
    events = con.execute("SELECT COUNT(*) FROM event").fetchone()[0]
    before = sb.rows("SELECT id, status, approved_by, updated_at FROM outbox ORDER BY id")
    shown = await preview(dash, "approve_emails", {"item_ids": ids})
    assert len(shown["emails"]) == 3
    assert con.execute("SELECT COUNT(*) FROM event").fetchone()[0] == events
    assert sb.rows("SELECT id, status, approved_by, updated_at FROM outbox ORDER BY id") == before
