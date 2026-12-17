"""Sequences in the dashboard, fix round 1: times in the owner's zone with the zone named, "Due now" instead of past
dates folded into today, arm rates only as the API gives them, the drawer's keys and focus, hidden selections said and
sent, and the plan caveat above the split. Drawn by the dashboard's own scripts in node. Skipped without node."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from dashboard_js import NODE, WS, home_answer, render_page, run_scripts

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

CHICAGO = "America/Chicago"
FAR_EAST = "Pacific/Kiritimati"   # UTC+14: its calendar day is often not UTC's


def setup_answer(zone):
    return {"workspace": WS, "settings": {"timezone": zone} if zone else None,
            "mailbox": {"connected": True, "address": "sam@owner.example", "kind": "google"}}


def email(n, send_at, **changes):
    return dict({"id": f"e{n}", "step": 1, "to": f"p{n}@lakeview.example", "person": f"Person {n}", "subject": f"S{n}",
                 "body": "b", "send_at": send_at, "arm": None, "arm_name": None, "angle": None}, **changes)


def outgoing(groups):
    return {"workspace": WS, "data_note": "d", "groups": groups, "total": sum(len(g["emails"]) for g in groups)}


def group(account, company, tier, emails):
    return {"account_id": account, "company": company, "need": {"tier": tier}, "emails": emails}


def sender_time(send_at, zone):
    """The not-before time exactly as the batch preview words it (batch._local), without its trailing clause."""
    from hunter_outreach import batch

    before = datetime(2000, 1, 1, tzinfo=timezone.utc)   # as it reads while the time is still to come
    return batch._local(send_at, ZoneInfo(zone), now=before).split(", or ")[0]


OPEN_DRAWER = """
      const view = await js('PAGES').sequences([%s]);
      const root = document.createElement('div');
      [].concat(view.body).forEach(n => root.appendChild(n));
      const row = root.find(e => e.tagName === 'TR' && e.className.includes('click'));
"""


def test_outgoing_shows_not_before_in_the_owner_s_zone_as_the_confirm_dialog_does():
    send_at = "2026-12-01T15:00:00"   # stored in UTC, as the outbox keeps it
    answers = {"/api/sequences/outgoing": outgoing([group(7, "Lakeview Dental", "strong", [email(1, send_at)])]),
               "/api/home": home_answer(), "/api/setup": setup_answer(CHICAGO)}
    got = run_scripts(OPEN_DRAWER % "'outgoing'" + """
      const cells = root.all('td').map(td => td.textContent);
      row.click();
      return { cells, drawer: root.find(e => e.tagName === 'ASIDE').textContent };""", answers)
    shown = sender_time(send_at, CHICAGO)
    assert shown == "Tue 01 Dec 2026, 09:00 CST"
    # in the table a time that has passed says the email goes once approved; the drawer says so too, in the same
    # words as the confirm dialog (batch._local), and keeps the time with its zone (Fable minor 4)
    assert "As soon as approved" in got["cells"] and shown in got["drawer"]
    assert "As soon as approved, in the recipient's working hours (its earliest time, " + shown + ", has passed)" in got["drawer"]
    assert "15:00" not in got["drawer"] and "15:00" not in " ".join(got["cells"])


def test_a_future_earliest_send_is_said_once_with_its_zone_in_the_header():
    future = (datetime.now(timezone.utc) + timedelta(days=3)).replace(hour=15, minute=0, second=0, microsecond=0)
    answers = {"/api/sequences/outgoing": outgoing([group(7, "Lakeview Dental", "strong", [email(1, future.strftime("%Y-%m-%dT%H:%M:%S"))])]),
               "/api/home": home_answer(), "/api/setup": setup_answer(CHICAGO)}
    got = run_scripts(OPEN_DRAWER % "'outgoing'" + """
      return { cells: root.all('td').map(td => td.textContent), headers: root.all('th').map(th => th.textContent) };""", answers)
    local = future.astimezone(ZoneInfo(CHICAGO))
    assert f"{local.strftime('%a')} {local.day} {local.strftime('%b')}, 09:00" in got["cells"]
    assert "Earliest send (CST)" in got["headers"]


def test_without_the_owner_s_zone_the_time_says_it_is_utc():
    answers = {"/api/sequences/outgoing": outgoing([group(7, "Lakeview Dental", "strong", [email(1, "2026-12-01T15:00:00")])])}
    got = run_scripts(OPEN_DRAWER % "'outgoing'" + "row.click(); return root.find(e => e.tagName === 'ASIDE').textContent;", answers)
    assert "Tue 01 Dec 2026, 15:00 UTC" in got


def held_answer():
    return {"workspace": WS, "total": 2, "data_note": "note", "held": [
        {"id": f"x{n}", "step": 2, "to": f"p{n}@lakeview.example", "person": f"Person {n}", "company": f"Company {n}",
         "account_id": n, "subject": "Following up", "send_at": "2026-12-16T15:00:00",
         "reason": "The email before it has not been sent", "since": "2026-12-15T10:00:00Z"} for n in (1, 2)]}


def test_held_shows_its_times_in_the_owner_s_zone():
    answers = {"/api/sequences/held": held_answer(), "/api/home": home_answer(), "/api/setup": setup_answer(CHICAGO)}
    got = run_scripts(OPEN_DRAWER % "'held'" + "row.click(); return root.find(e => e.tagName === 'ASIDE').textContent;", answers)
    assert sender_time("2026-12-16T15:00:00", CHICAGO) in got and sender_time("2026-12-15T10:00:00", CHICAGO) in got


def at_noon(zone, days):
    """A UTC send_at for noon in `zone`, `days` from today there."""
    here = datetime.now(ZoneInfo(zone)).date() + timedelta(days=days)
    return datetime.combine(here, time(12), ZoneInfo(zone)).astimezone(timezone.utc).replace(tzinfo=None).isoformat()


def test_to_do_says_due_now_for_past_and_today_and_counts_days_in_the_owner_s_zone():
    emails = [email(n, at_noon(FAR_EAST, d)) for n, d in enumerate([-3, 0, 2, 9])] + [email(9, None)]
    answers = {"/api/sequences/outgoing": outgoing([group(7, "Lakeview Dental", "strong", emails)]),
               "/api/home": home_answer(), "/api/setup": setup_answer(FAR_EAST)}
    got = run_scripts("""
      const view = await js('PAGES').sequences(['outgoing']);
      const root = document.createElement('div');
      [].concat(view.body).forEach(n => root.appendChild(n));
      const days = root.all('li').filter(e => e.className.split(' ').includes('day'));
      return { text: root.textContent, days: days.map(d => [d.getAttribute('aria-label'), d.textContent]) };""", answers)
    today = datetime.now(ZoneInfo(FAR_EAST)).date()
    later = [today + timedelta(days=i) for i in range(1, 7)]
    expected = [["Due now: 3 emails", "Due now3"]] + [
        [f"{d.strftime('%a')} {d.day} {d.strftime('%b')}: {'1 email' if i == 1 else 'no email'}", d.strftime("%a") + ("1" if i == 1 else "0")]
        for i, d in enumerate(later)]
    assert got["days"] == expected
    assert "1 later" in got["text"] and "Today" not in got["text"]


ARM = {"name": "Dentists × Missed lunch calls", "status": "live", "sent": 12, "counted": 10, "interested": 2,
       "replied": 3, "opted_out": 1, "bounced": 0, "label": "preliminary", "reply_rate": 0.3}


def reports_with(arms):
    return {"workspace": WS, "contacted": 9, "rate_note": "r", "rates": [], "by_angle": [], "caveat": "",
            "by_arm": {"by_arm": arms, "caveat": "At these volumes the plan steers the next batch.", "plan_version": "1.1"},
            "need_results": {"decided": 0, "by_tier": [], "by_signal": [], "note": "n"}}


def test_an_arm_s_reply_rate_is_the_api_s_and_none_beside_insufficient_data():
    unsure = dict(ARM, name="Clinics × Lunch", counted=11, replied=1, label="insufficient data", reply_rate=0.091)
    bare = dict(ARM, name="Clinics × After hours")
    del bare["reply_rate"]
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": reports_with([ARM, unsure, bare])})
    assert "30%" in seen["text"] and "3 of 10 counted" in seen["text"]
    assert "9%" not in seen["text"] and "1 of 11 counted" in seen["text"]
    assert seen["text"].count("—") >= 2   # the unsure arm and the arm the API gave no rate for


def test_pages_js_never_works_out_a_rate_itself():
    from dashboard_js import WEB

    source = (WEB / "pages.js").read_text()
    assert "Math.round(Number(a.replied)" not in source and "/ Number(a.counted)" not in source


async def test_the_report_gives_each_arm_its_reply_rate_from_five_counted(con, monkeypatch):
    from conftest import approved_plan

    from hunter_outreach import plan, report

    await approved_plan(con)
    real = plan.counts

    def counts(con_, version, now=None):
        got = real(con_, version, now)
        first, second = sorted(got)
        got[first].update(counted=10, replied=3, interested=2, failures=8)
        got[second].update(counted=4, replied=2, interested=1, failures=3)
        return got

    monkeypatch.setattr(plan, "counts", counts)
    rates = sorted(a["reply_rate"] if a["reply_rate"] is not None else -1 for a in report.plans(con)["by_arm"])
    assert rates == [-1, 0.3]


def test_held_rows_open_on_enter_close_on_escape_and_focus_goes_back_to_the_row():
    answers = {"/api/sequences/held": held_answer()}
    got = run_scripts(OPEN_DRAWER % "'held'" + """
      row.focus();
      row.dispatch('keydown', { key: 'Enter' });
      const aside = root.find(e => e.tagName === 'ASIDE');
      const opened = !!aside, inside = document.activeElement === aside;
      aside.dispatch('keydown', { key: 'Escape' });
      return { opened, inside, closed: !root.find(e => e.tagName === 'ASIDE'), back: document.activeElement === row };""", answers)
    assert got == {"opened": True, "inside": True, "closed": True, "back": True}


def test_outgoing_rows_open_on_enter_close_on_escape_and_focus_goes_back_to_the_row():
    answers = {"/api/sequences/outgoing": outgoing([group(7, "Lakeview Dental", "strong", [email(1, "2026-12-01T15:00:00")])])}
    got = run_scripts(OPEN_DRAWER % "'outgoing'" + """
      row.focus();
      row.dispatch('keydown', { key: 'Enter', target: row });
      const aside = root.find(e => e.tagName === 'ASIDE');
      const opened = !!aside;
      aside.dispatch('keydown', { key: 'Escape' });
      return { opened, closed: !root.find(e => e.tagName === 'ASIDE'), back: document.activeElement === row };""", answers)
    assert got == {"opened": True, "closed": True, "back": True}


def two_tiers():
    return outgoing([group(7, "Lakeview Dental", "strong", [email(1, None), email(2, None)]),
                     group(8, "Harbor Clinic", "met", [email(3, None)])])


def test_selected_emails_hidden_by_the_filter_are_said_and_still_previewed():
    answers = {"/api/sequences/outgoing": two_tiers(),
               "/api/preview": {"preview_id": "9-abc", "action": "approve_emails", "will_happen": "w", "data_note": "n",
                                "left_out": [], "emails": []}}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').sequences(['outgoing']);
      const root = document.createElement('div');
      [].concat(view.actions, view.body).forEach(n => root.appendChild(n));
      const strong = root.find(e => e.tagName === 'INPUT' && e.dataset.group === '7');
      strong.checked = true; strong.dispatch('change');
      const before = root.textContent;
      root.find(e => e.tagName === 'BUTTON' && e.textContent.startsWith('Need may already be met')).click();
      const after = root.textContent;
      view.actions[0].click(); await settle(40);
      return { before, after, label: view.actions[0].textContent,
               sent: calls.filter(c => c[0] === 'tool' && c[1] === 'hunter_app_preview').map(c => c[2].inputs.item_ids) };""",
                      answers, transport="app")
    assert "hidden by the filter" not in got["before"]
    assert "2 selected, 2 hidden by the filter" in got["after"] and got["label"] == "Approve 2"
    assert got["sent"] == [["e1", "e2"]]


def test_the_plan_caveat_comes_before_the_split_it_qualifies():
    answers = {"/api/sequences/outgoing": two_tiers(),
               "/api/preview": {"preview_id": "9-abc", "action": "approve_emails", "will_happen": "w", "data_note": "n",
                                "left_out": [], "emails": [], "caveat": "At these volumes the plan steers the next batch.",
                                "split": [{"name": "Arm A", "status": "live", "first_emails": 1, "slots": 10, "share": 0.5}]}}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').sequences(['outgoing']);
      const root = document.createElement('div');
      [].concat(view.actions, view.body).forEach(n => root.appendChild(n));
      const box = root.find(e => e.tagName === 'INPUT' && e.dataset.id !== undefined);
      box.checked = true; box.dispatch('change');
      view.actions[0].click(); await settle(40);
      return document.body.find(e => e.tagName === 'DIALOG').textContent;""", answers, transport="app")
    assert got.index("At these volumes the plan steers the next batch.") < got.index("First emails")
    assert got.index("How this batch splits between the plan’s groups") < got.index("At these volumes")

