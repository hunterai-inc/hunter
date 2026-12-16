"""The dashboard's last fixes before the audit: every count it shows comes from the API over the whole set, the bell and
the Needs you badge say one number, menus say what is on, focus stays where the owner was, and the view inside Claude
uses the tool's first data once. Drawn by the dashboard's own scripts in node, as in test_dashboard_render.py."""

import json
import re

import pytest
from dashboard_js import NODE, WEB, WS, home_answer, real_answers, render_page, run_scripts

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

CSS = (WEB / "app.css").read_text()


def person(n, **changes):
    return dict({"id": f"p{n}", "name": f"Person {n}", "company": "Lakeview Dental", "title": "Owner",
                 "email": f"p{n}@lakeview.example", "email_status": "verified", "sendable": True, "reason": None,
                 "emailed": False, "replied": False}, **changes)


def people_answer(people, **changes):
    return dict({"workspace": WS, "people": people, "total": len(people), "shown": len(people),
                 "counts": {"all": len(people), "emailed": 0, "replied": 0, "ungraded": 0}}, **changes)


def accounts_answer(leads):
    return {"workspace": WS, "leads": leads, "counts": {"fits": len(leads)}, "tier_counts": {"strong": len(leads)},
            "total": len(leads), "offset": 0, "limit": 50, "need_set": True, "need_signals": 3, "need_met_signals": 1,
            "fits": ["fits"], "tiers": [{"key": "strong", "label": "Strong need evidence"}]}


LEAD = {"account_id": 1, "name": "Lakeview Dental", "domain": "lakeview.example", "fit": "fits", "state": "lead",
        "need": {"tier": "strong", "evidenced_count": 3, "met": False}, "must_met": 2, "nice_met": 1,
        "last_checked": "2026-12-10T10:00:00"}


# --- 1. People and Opportunities show the API's counts, never the rows they were sent --------------------------------

def test_people_chips_show_the_api_s_counts_over_everyone_not_the_rows_shown():
    answer = people_answer([person(1, emailed=True)], total=40, shown=1,
                           counts={"all": 40, "emailed": 12, "replied": 3, "ungraded": 5})
    seen = render_page("people", [], {"/api/people": answer})
    chips = [words for words, _ in seen["buttons"]]
    for words in ("All40", "Emailed12", "Replied3", "Address not checked5"):
        assert words in chips, (words, chips)


def test_opportunities_show_the_api_s_open_and_overdue_counts():
    deal = {"id": 1, "name": "Fleet deal", "stage": "demo", "amount": 100, "close_date": "2026-12-30", "overdue": False,
            "estimate": None}
    answer = {"workspace": WS, "deals": [deal], "open": 7, "overdue": 2, "label": None, "said": None, "words": "w",
              "question": None}
    seen = render_page("opportunities", [], {"/api/opportunities": answer})
    assert "Open deals7deals not won or lost yet" in seen["text"]
    assert "Overdue2 of 7open deals past their close date" in seen["text"]
    chips = [words for words, _ in seen["buttons"]]
    assert "All7" in chips and "Overdue2" in chips


# --- 2. The account rail's need signs: "x of y", y from the API ------------------------------------------------------

def test_the_account_rail_takes_its_need_sign_count_from_the_api():
    finding = {"slug": "voicemail_language", "question": "Does the site ask callers to leave a message?",
               "polarity": "need", "points": 3, "state": "evidenced", "quote": "Leave a message",
               "url": "https://lakeview.example/"}
    account = {"workspace": WS, "account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example", "fit": "fits",
               "state": None, "checks": [], "need": {"tier": "some", "evidenced_count": 1}, "needs": [finding],
               "need_signals": 4, "must_met": 1, "nice_met": 0, "last_checked": None, "pages": [], "people": [],
               "emails": [], "replies": [], "emailed": 0, "replied": 0, "history": [], "note": "n", "data_note": "d"}
    seen = render_page("accounts", ["7"], {"/api/accounts/7": account})
    assert "1 of 4 seen" in seen["text"] and "1 of 1 seen" not in seen["text"]


# --- 3. One count for the bell and the badge, read again after a change on any page ---------------------------------

def test_the_bell_and_the_needs_you_badge_show_the_api_s_one_count():
    needs_you = dict(home_answer()["needs_you"], count=6)
    got = run_scripts("""
      const view = await js('PAGES').home([]);
      const card = view.body.find(e => e.classList.contains('needs-you'));
      const badge = card.find(e => e.classList.contains('badge'));
      return { badge: text(badge), label: document.getElementById('bell').getAttribute('aria-label'),
               dotHidden: document.getElementById('bell-dot').hidden };""",
                      {"/api/home": home_answer(needs_you=needs_you)})
    assert got == {"badge": "6", "label": "6 things need you", "dotHidden": False}


def test_after_a_confirmed_change_on_another_page_the_bell_is_read_again():
    needs_you = dict(home_answer()["needs_you"], count=4)
    answers = {"/api/home": home_answer(needs_you=needs_you), "/api/people": people_answer([person(1)])}
    got = run_scripts("""
      window.location.hash = '#people';
      js('ran')({ then: null }, 'Saved.');
      await settle(40);
      return { label: document.getElementById('bell').getAttribute('aria-label'),
               homeReads: calls.filter(c => c[1] === '/api/home').length };""", answers)
    assert got == {"label": "4 things need you", "homeReads": 1}


def test_a_cancelled_preview_does_not_read_the_bell_again():
    answers = {"/api/home": home_answer(), "/api/people": people_answer([person(1)])}
    got = run_scripts("""
      window.location.hash = '#people';
      js('ran')(null, 'Saved.');
      await settle(40);
      return calls.filter(c => c[1] === '/api/home').length;""", answers)
    assert got == 0


def test_after_pause_the_bell_is_read_again():
    needs_you = dict(home_answer()["needs_you"], count=2)
    answers = {"/api/home": home_answer(needs_you=needs_you), "/api/people": people_answer([person(1)]),
               "/api/pause": {"paused": True, "workspace": "default"}}
    got = run_scripts("""
      window.location.hash = '#people';
      const pause = js('pauseResume')(null);
      pause.click();
      await settle(60);
      return { label: document.getElementById('bell').getAttribute('aria-label'),
               paused: calls.some(c => c[1] === '/api/pause') };""", answers)
    assert got == {"label": "2 things need you", "paused": True}


# --- 4 and 5. The Columns menu says what is on; focus stays where it was ---------------------------------------------

def test_the_columns_menu_says_which_columns_are_on_and_keeps_focus_on_the_item_toggled():
    got = run_scripts("""
      const view = await js('PAGES').accounts([]);
      const root = document.createElement('div');
      [view.bar, view.body].forEach(n => root.appendChild(n));
      const columns = root.find(e => e.tagName === 'BUTTON' && text(e) === 'Columns');
      columns.click();
      const items = () => document.body.all('button').filter(b => b.getAttribute('role') === 'menuitemcheckbox');
      const before = items().map(b => [text(b), b.getAttribute('aria-checked')]);
      items().find(b => text(b) === 'Domain').click();
      await settle(30);
      const f = document.activeElement;
      return { before, after: items().map(b => [text(b), b.getAttribute('aria-checked')]),
               focus: f ? [text(f), f.getAttribute('role')] : null, headers: root.all('th').map(text),
               stored: window.localStorage.getItem('hunter.columns.accounts'), reads: calls.length };""",
                      {"/api/accounts": accounts_answer([LEAD])})
    assert got["before"] and all(checked == "true" for _, checked in got["before"])
    assert ["Domain", "false"] in got["after"] and ["Need signals", "true"] in got["after"]
    assert got["focus"] == ["Domain", "menuitemcheckbox"]
    assert "Domain" not in got["headers"] and "Need signals" in got["headers"]
    assert got["stored"] == '["domain"]' and got["reads"] == 1   # a column is drawn again here, never read again


def test_a_plain_menu_item_is_still_a_menuitem():
    got = run_scripts("""
      const anchor = document.createElement('button');
      js('openMenu')(anchor, [{ label: 'Open Opportunities', onclick() {} }]);
      const item = document.body.find(e => e.classList.contains('menu-item'));
      return [item.getAttribute('role'), item.getAttribute('aria-checked')];""")
    assert got == ["menuitem", None]


def _boot_accounts(code):
    return run_scripts("""
      await js('boot()'); await settle(30);
      const bar = () => document.getElementById('page-bar');
      const focused = () => document.activeElement ? text(document.activeElement) : null;
      """ + code, {"/api/accounts": accounts_answer([LEAD])}, before="window.location.hash = '#accounts';")


def test_choosing_a_need_tier_keeps_focus_on_the_need_filter():
    got = _boot_accounts("""
      bar().find(e => e.tagName === 'BUTTON' && text(e) === 'Need').click();
      document.body.find(e => e.getAttribute('role') === 'menuitem' && text(e).startsWith('Strong need evidence')).click();
      await settle(60);
      const picked = focused(), inBar = bar().contains(document.activeElement);
      bar().find(e => e.tagName === 'BUTTON' && e.getAttribute('aria-label') === 'Clear Need').click();
      await settle(60);
      return { picked, inBar, cleared: focused(), clearedInBar: bar().contains(document.activeElement) };""")
    assert got["picked"] == "Need: Strong need evidence" and got["inBar"]
    assert got["cleared"] == "Need" and got["clearedInBar"]


def test_choosing_a_fit_view_keeps_focus_on_that_view():
    # The need legend row is gone (the audit's I10): the Need filter picks a tier; the fit views sit in the one row.
    got = _boot_accounts("""
      const pick = () => bar().find(e => e.classList.contains('fchip') && text(e).startsWith('Fits'));
      pick().click();
      await settle(60);
      return { focus: focused(), same: document.activeElement === pick() };""")
    assert got["focus"].startswith("Fits") and got["same"]


# --- 6. Enter while an input method is composing ---------------------------------------------------------------------

@pytest.mark.parametrize("composing", ["isComposing: true", "keyCode: 229"])
def test_enter_while_an_input_method_is_composing_sends_nothing(composing):
    outbound = {"workspace": WS, "plan": {"plan": None, "versions_tried": 0, "caveat": "c"}, "target": None,
                "searches": [], "ask_claude": ["How is the plan doing?"], "data_note": "d"}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').outbound([]);
      const area = view.body.find(e => e.tagName === 'TEXTAREA');
      area.value = '東京の歯医者'; area.dispatch('input');
      let stopped = false;
      area.dispatch('keydown', { key: 'Enter', shiftKey: false, COMPOSING, preventDefault() { stopped = true; } });
      await settle(30);
      return { stopped, sent: sent.filter(m => m.method === 'ui/message').length, left: area.value };""".replace("COMPOSING", composing),
                      {"/api/outbound": outbound}, transport="app")
    assert got == {"stopped": False, "sent": 0, "left": "東京の歯医者"}


# --- 7. The Today card says "sent today" once --------------------------------------------------------------------------

def test_the_today_card_says_what_was_sent_once():
    seen = render_page("home", [], {"/api/home": home_answer()})
    assert "Sent 0 of 5 allowed today" in seen["text"]
    assert "Sent today" not in seen["text"]


# --- 8. Setup: errors beside their field, whole numbers only, a named list, the footer and the offer --------------------

def signal(**changes):
    return dict({"slug": "voicemail_language", "question": "Does the site ask callers to leave a message?",
                 "observable": "Words such as leave a message", "polarity": "need", "points": 2,
                 "why": "Callers are sent to voicemail instead of a person."}, **changes)


SAVE_NEEDS = """
  const view = await js('PAGES').setup(['needs']);
  view.body.find(e => e.tagName === 'BUTTON' && e.textContent === 'Preview and save').click(); await settle(40);
  const a = document.activeElement;
  const describedBy = a && a.getAttribute('aria-describedby');
  const said = describedBy ? view.body.find(e => e.getAttribute('id') === describedBy) : null;
  const card = a ? (function up(n) { return !n ? null : n.tagName === 'SECTION' && n.classList.contains('signal') ? n : up(n.parentNode); })(a) : null;
  const label = (function up(n) { return !n ? null : n.tagName === 'LABEL' ? n : up(n.parentNode); })(a);
  return { toasts: document.getElementById('toasts').textContent, focus: label ? text(label.firstChild) : null,
           invalid: a ? a.getAttribute('aria-invalid') : null, said: said ? [said.getAttribute('role'), text(said)] : null,
           inCard: !!(card && said && card.contains(said)),
           cards: view.body.all('section').filter(s => s.classList.contains('signal')).indexOf(card),
           posts: calls.filter(c => c[2] === 'POST').length };"""


async def test_a_need_signal_mistake_is_said_beside_the_field_it_concerns(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)

    def save(signals):
        answers["/api/setup"]["needs"] = {"signals": signals, "min_tier": "any", "offer": "An answering service."}
        return run_scripts(SAVE_NEEDS, answers)

    no_mark = save([signal(slug="a_one"), signal(slug="b_one", question="Does the site ask callers to leave a message"),
                    signal(slug="c_one")])
    words = "Write a question a website can answer, ending with “?”."
    assert no_mark["said"] == ["alert", words] and no_mark["inCard"] and no_mark["cards"] == 1
    assert no_mark["focus"] == "Question about their website" and no_mark["invalid"] == "true"
    assert words not in no_mark["toasts"] and no_mark["posts"] == 0
    short_why = save([signal(slug="a_one"), signal(slug="b_one"), signal(slug="c_one", why="Short.")])
    assert short_why["focus"] == "Why it suggests the need" and short_why["cards"] == 2 and short_why["inCard"]
    assert "Why it suggests the need: write 10 to 200 characters." in short_why["said"][1]


async def test_a_mistake_in_the_whole_set_is_said_beside_the_list(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    answers["/api/setup"]["needs"] = {"signals": [signal(), signal(slug="b_one")], "min_tier": "any", "offer": "x"}
    got = run_scripts("""
      const view = await js('PAGES').setup(['needs']);
      view.body.find(e => e.tagName === 'BUTTON' && e.textContent === 'Preview and save').click(); await settle(40);
      const said = view.body.find(e => e.getAttribute('id') === 'needs-error');
      const add = view.body.find(e => e.tagName === 'BUTTON' && e.textContent === 'Add a signal');
      return { said: said ? [said.getAttribute('role'), said.hidden, text(said)] : null,
               toasts: document.getElementById('toasts').textContent, focus: document.activeElement === add,
               describedBy: add.getAttribute('aria-describedby') };""", answers)
    words = "Keep 3 to 8 need signals; there are 2 now."
    assert got["said"] == ["alert", False, words] and words not in got["toasts"]
    assert got["focus"] and got["describedBy"] == "needs-error"


@pytest.mark.parametrize("typed", ["1e1", "20.0", "0x14", "+20", "2 0"])
async def test_the_daily_limit_refuses_anything_but_a_whole_number_as_typed(con, tmp_path, typed):
    answers, _ = await real_answers(con, tmp_path)
    got = run_scripts("""
      const view = await js('PAGES').setup(['sending']);
      const form = view.body.find(e => e.className === 'settings-form');
      form.find(e => e.getAttribute('id') === 'f-daily_limit').value = TYPED;
      form.find(e => e.tagName === 'BUTTON' && text(e) === 'Preview and save').click(); await settle(40);
      return { error: text(form.find(e => e.getAttribute('id') === 'f-daily_limit-error')),
               posts: calls.filter(c => c[2] === 'POST').length };""".replace("TYPED", json.dumps(typed)), answers)
    most = answers["/api/setup"]["max_daily"]
    assert got == {"error": f"The daily limit must be a whole number from 1 to {most}.", "posts": 0}


async def test_do_not_contact_names_its_list(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    answers["/api/setup"]["settings"]["do_not_contact"] = ["rival.example"]
    got = run_scripts("""
      const view = await js('PAGES').setup(['sending']);
      const group = view.body.find(e => e.getAttribute('role') === 'group');
      const name = group && view.body.find(e => e.getAttribute('id') === group.getAttribute('aria-labelledby'));
      return { name: name ? text(name) : null, list: group ? text(group) : null };""", answers)
    assert got == {"name": "Do not contact", "list": "rival.example"}


def test_the_settings_footer_keeps_the_card_s_bottom_edge_while_it_sticks():
    rule = re.search(r"\.form-foot \{([^}]*)\}", CSS).group(1)
    assert "position: sticky" in rule and "border-top: 1px" not in rule and "border: 1px solid var(--line)" in rule
    assert "bottom: 12px" in rule   # never under the panel's edge
    assert "background: var(--bg-sunken)" in re.search(r"\.form-foot::after \{([^}]*)\}", CSS).group(1)   # hides what scrolls under


async def test_the_offer_has_a_row_of_its_own(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    got = run_scripts("""
      const view = await js('PAGES').setup(['needs']);
      const offer = view.body.find(e => e.tagName === 'INPUT' && e.getAttribute('aria-label') === 'Your offer');
      const tools = view.body.find(e => e.classList.contains('signal-tools'));
      return { inTools: tools.contains(offer), row: offer.parentNode.className };""", answers)
    assert got == {"inTools": False, "row": "offer-field"}
    assert re.search(r"\.offer-field \{[^}]*\}", CSS)


# --- 9. The Accounts need legend wraps in a narrow view ----------------------------------------------------------------

def test_the_need_legend_wraps_instead_of_running_past_the_panel():
    strip = re.search(r"\.need-strip \{([^}]*)\}", CSS).group(1)
    assert "flex-wrap: wrap" in strip and "overflow-x: auto" not in strip
    assert "nowrap" not in re.search(r"\.need-strip > \.legend \{([^}]*)\}", CSS).group(1)


# --- 10. The bridge: the tool's first data once, and no link moves the view's frame -----------------------------------

def test_the_tool_s_first_data_is_used_for_the_first_page_only():
    stale = people_answer([person(1, name="Stale Person")])
    fresh = people_answer([person(2, name="Fresh Person")])
    first = {"view": "dashboard", "page": "nowhere", "name": "people", "params": {}, "data": stale, "version": "x"}
    got = run_scripts("""
      await js('boot()'); await settle(40);
      js('go')('#people'); await settle(40);
      return { page: text(document.getElementById('page')),
               tools: calls.filter(c => c[0] === 'tool').map(c => c[2].name) };""",
                      {"/api/home": home_answer(), "/api/people": fresh}, transport="app",
                      before=f"host.first = {json.dumps(first)};")
    assert "Fresh Person" in got["page"] and "Stale Person" not in got["page"]
    assert got["tools"] == ["home", "people"]


def test_inside_claude_a_plain_link_never_moves_the_view_s_frame():
    got = run_scripts("""
      await js('startBridge()');
      const click = href => {
        const a = document.createElement('a'); a.setAttribute('href', href);
        let stopped = false;
        js('onLinkClick')({ target: { closest: () => a }, preventDefault() { stopped = true; } });
        return stopped;
      };
      const web = click('https://lakeview.example/about'), script = click('javascript:alert(1)'), page = click('/api/home');
      await settle(30);
      return { web, script, page, opened: sent.filter(m => m.method === 'ui/open-link').map(m => m.params.url) };""",
                      {}, transport="app")
    assert got == {"web": True, "script": True, "page": True, "opened": ["https://lakeview.example/about"]}


# --- 11. No stale screenshot -------------------------------------------------------------------------------------------

def test_every_screenshot_in_the_docs_is_shown_somewhere():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    texts = "\n".join(p.read_text(errors="ignore") for p in [root / "README.md", *(root / "docs").rglob("*.md")]
                      if "superpowers" not in p.parts)
    unused = [p.name for p in (root / "docs" / "screenshots").glob("*.png") if f"screenshots/{p.name}" not in texts]
    assert unused == []
