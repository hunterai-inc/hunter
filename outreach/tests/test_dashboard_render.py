"""The dashboard's pages, drawn by their own scripts in node against a small stand-in DOM, from the JSON the API
answers, through the MCP Apps bridge and through fetch. What the owner reads is checked as text. Skipped without
node."""

import json

import pytest
from dashboard_js import ALL_PAGES, NODE, WS, WEB, home_answer, real_answers, render_page, render_shell, run_js, run_scripts

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")


def test_home_shows_four_stat_cards_with_their_denominators():
    seen = render_page("home", [], {"/api/home": home_answer()})
    for words in ("Pipeline", "12,000", "2 open deals", "Win rate", "71%", "5 won of 7 decided", "Won", "40,000",
                  "5 deals won", "Overdue deals", "0 in open deals past their close date"):
        assert words in seen["text"], words
    assert seen["surface"] == "app" and "What needs me today?" in seen["prompts"]


def test_home_needs_you_links_each_row_to_its_page_and_shows_the_next_step():
    seen = render_page("home", [], {"/api/home": home_answer()})
    by_href = {href: words for words, href in seen["links"]}
    assert by_href["#sequences/outgoing"].startswith("Emails waiting for your approval")
    assert by_href["#sequences/held"].startswith("Held: Its time has not come")
    assert "connect Gmail: in chat, say “connect Gmail”" in seen["text"]
    assert "Next: Next, connect Gmail" not in seen["text"]


def test_home_top_leads_label_a_met_quote_and_show_none_without_need_evidence():
    leads = [
        {"account_id": 1, "name": "Met Dental", "domain": "met.example", "need": {"tier": "met", "label": "Need may already be met"},
         "quote": "Calls answered 24/7.", "url": "https://met.example/", "quote_kind": "met"},
        {"account_id": 2, "name": "Quiet Dental", "domain": "quiet.example",
         "need": {"tier": "none", "label": "No need evidence found"}, "quote": None, "url": None, "quote_kind": None},
    ]
    seen = render_page("home", [], {"/api/home": home_answer(top_leads=leads)})
    first, second = seen["cells"][0:4], seen["cells"][4:8]
    assert first == ["1", "Met Dentalmet.example", "Need may already be met", "May already be met: “Calls answered 24/7.”"]
    assert second[2:] == ["No need evidence found", "No need quote"]
    assert seen["headers"] == ["Row", "Company", "Need", "Evidence"]


def test_an_empty_workspace_shows_dashes_and_next_steps_not_zero_percent():
    empty_home = home_answer(
        tiles={"pipeline": {"value": 0, "count": 0}, "win_rate": {"won": 0, "decided": 0, "rate": None},
               "won": {"value": 0, "count": 0}, "overdue": {"count": 0, "value": 0}},
        needs_you={"approve": 0, "replies": 0, "held": [], "next": "Save the sending settings.",
                   "setup": {"key": "settings", "label": "Sending settings", "where": "Here, under Sending settings."}},
        today={"sent": None, "limit": None, "daily_limit": None, "paused": None, "sender": "missing"},
        top_leads=[], insights={"wins": [], "losses": [], "closed": 0, "note": None})
    seen = render_page("home", [], {"/api/home": empty_home})
    text = seen["text"]
    assert "0 won of 0 decided · too few for a rate" in text and "—" in text and "0%" not in text
    for bad in ("NaN", "undefined", "Infinity"):
        assert bad not in text, bad
    for words in ("No company fits yet", "Ask Claude to check fit", "No clear pattern yet", "Setup: Sending settings",
                  "Nothing is sent until the sending settings are saved.", "not set", "Not started"):
        assert words in text, words


def test_home_today_shows_sends_against_the_limit_and_a_paused_sender():
    today = {"sent": 3, "limit": 5, "daily_limit": 20, "paused": "Paused by you", "sender": "current"}
    seen = render_page("home", [], {"/api/home": home_answer(today=today)})
    for words in ("Sent 3 of 5 allowed today", "Sending is paused: Paused by you", "Paused", "Daily limit", "20"):
        assert words in seen["text"], words


def test_home_names_a_demo_workspace_in_its_pill_row():
    ws = {"name": "demo", "demo": True, "label": "Demo — invented data"}
    seen = render_page("home", [], {"/api/home": home_answer(workspace=ws)})
    assert "demo" in seen["text"] and "Demo — invented data" in seen["text"]


def test_home_rings_the_bell_only_when_something_needs_the_owner():
    def bell(needs_you):
        return run_scripts("""
          await js('PAGES').home([]);
          return { dot: document.getElementById('bell-dot').hidden, label: document.getElementById('bell').getAttribute('aria-label') };""",
                           {"/api/home": home_answer(needs_you=needs_you)})

    nothing = {"approve": 0, "replies": 0, "held": [], "setup": None, "next": "Nothing to do."}
    assert bell(home_answer()["needs_you"]) == {"dot": False, "label": "5 things need you"}   # 3 to approve, 2 held
    assert bell(nothing) == {"dot": True, "label": "Nothing needs you"}
    assert bell(dict(nothing, setup={"key": "settings", "label": "Sending settings", "where": "Here."})) == \
        {"dot": False, "label": "1 thing needs you"}
    assert bell(dict(nothing, replies=2)) == {"dot": False, "label": "2 things need you"}


NEED_RESULTS = {
    "decided": 9,
    "by_tier": [
        {"key": "strong", "title": "Strong need evidence", "this": {"decided": 6, "interested": 2, "rate": 0.333},
         "the rest": {"decided": 3, "interested": 1, "rate": None}, "p_value": 1.0, "label": "no clear difference"},
        {"key": "met", "title": "Need may already be met", "this": {"decided": 0, "interested": 0, "rate": None},
         "the rest": {"decided": 9, "interested": 3, "rate": 0.333}, "p_value": None, "label": "insufficient data"},
    ],
    "by_signal": [
        {"key": "call_to_book", "title": "Does the site ask people to call to book?",
         "seen": {"decided": 5, "interested": 2, "rate": 0.4}, "not seen": {"decided": 3, "interested": 1, "rate": None},
         "not checked": 1, "p_value": None, "label": "insufficient data"},
    ],
    "note": "Each company emailed from Hunter counts once.",
}


def reports_answer():
    return {"workspace": WS, "contacted": 9, "rate_note": "A rate is shown once at least 5 people were sent a first email.",
            "rates": [{"name": "Replied", "count": 3, "of": 9, "rate": 0.333}],
            "by_arm": {"by_arm": [], "caveat": "", "plan_version": None}, "by_angle": [], "caveat": "",
            "need_results": NEED_RESULTS}


def test_need_results_are_a_table_by_tier_and_by_signal_with_every_rate_s_denominator():
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": reports_answer()})
    tier_table = ["Tier", "Companies emailed", "Interested", "Rate", "The rest", "Label"]
    signal_table = ["Signal", "Companies emailed", "Interested", "Rate", "Not seen", "Not checked", "Label"]
    assert tier_table in seen["tables"] and signal_table in seen["tables"]
    cells = seen["cells"]
    assert "Strong need evidence" in cells and "Does the site ask people to call to book?" in cells
    assert "2 of 6 (33%)" in cells and "1 of 3 (not enough data)" in cells and "0 of 0 (not enough data)" in cells
    assert "2 of 5 (40%)" in cells and "no clear difference" in cells
    assert "9 companies emailed have a decided answer." in seen["text"] and NEED_RESULTS["note"] in seen["text"]
    for raw in ("p value", "key", "this", "decided:", "rate:", "[object"):
        assert raw not in seen["headers"] and raw not in " ".join(cells), raw


def test_need_results_with_no_need_set_say_so():
    answer = reports_answer()
    answer["need_results"] = {"decided": 0, "by_tier": [], "by_signal": [], "note": "n"}
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": answer})
    assert "No company emailed has a decided answer yet." in seen["text"]


def accounts_answer(leads):
    return {"workspace": WS, "leads": leads, "counts": {"fits": len(leads)}, "tier_counts": {}, "total": len(leads),
            "offset": 0, "limit": 50, "need_set": True, "need_signals": 3, "need_met_signals": 1, "fits": ["fits"],
            "tiers": [{"key": "strong", "label": "Strong need evidence"}]}


def test_the_accounts_evidence_counts_need_signs_only_and_shows_a_met_sign_apart():
    leads = [{"account_id": 1, "name": "A", "domain": "a.example", "fit": "fits", "state": "lead",
              "need": {"tier": "strong", "evidenced_count": 3, "met": False}},
             {"account_id": 2, "name": "B", "domain": "b.example", "fit": "fits", "state": "lead",
              "need": {"tier": "met", "evidenced_count": 1, "met": True}}]
    seen = render_page("accounts", [], {"/api/accounts": accounts_answer(leads)})
    assert "3 of 3 need signs seen" in seen["cells"]
    assert "1 of 3 need signs seen · a met sign seen" in seen["cells"]


def test_sequences_has_a_held_tab_listing_each_held_email_with_its_company_and_reason():
    held = {"workspace": WS, "total": 1, "data_note": "note", "held": [
        {"id": "x1", "step": 2, "to": "ana@lakeview.example", "person": "Ana Avery", "company": "Lakeview Dental",
         "account_id": 7, "subject": "Following up", "send_at": "2026-12-16T15:00:00", "reason": "The email before it has not been sent",
         "since": "2026-12-15T10:00:00Z"}]}
    seen = render_page("sequences", ["held"], {"/api/sequences/held": held})
    assert ["Held", "#sequences/held"] in seen["links"]
    assert "Lakeview Dental" in seen["cells"] and "The email before it has not been sent" in seen["cells"]
    assert "Following up" in seen["cells"] and "1 email held" in seen["text"]


def render_card(data: dict) -> str:
    html = (WEB / "card.html").read_text()
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    body = f"""
vm.runInContext({json.dumps(script)}, context);
window.hunterRender({json.dumps(data)});
console.log(JSON.stringify(text(document.getElementById('card'))));
"""
    return run_js(body)


def test_the_card_shows_held_emails_and_labels_a_met_quote():
    data = {"title": "Hunter today", "workspace": "default", "workspace_label": "default", "page": "home", "note": "n",
            "needs_you": {"approve": 0, "replies": 0, "held": 2, "setup": None}, "sent_today": 0, "limit": 0,
            "paused": None, "top_leads": [{"name": "Met Dental", "domain": "met.example", "tier_label": "Need may already be met",
                                           "quote": "Calls answered 24/7.", "quote_kind": "met"}]}
    shown = render_card(data)
    assert "2 emails held" in shown
    assert "May already be met: “Calls answered 24/7.”" in shown
    assert "0 of 0" in shown  # a limit of 0 keeps its denominator


BROWSER_ASK = "Open the Hunter dashboard in the browser pane."
VIEW_TOOLS = {"hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause"}


async def test_every_page_renders_through_the_bridge_and_through_fetch(con, tmp_path):
    answers, account = await real_answers(con, tmp_path)
    for page, parts in ALL_PAGES:
        parts = [str(account) if p == "ACCOUNT" else p for p in parts]
        for transport in ("fetch", "app"):
            seen = render_page(page, parts, answers, transport)
            where = f"{page}/{'/'.join(parts)} via {transport}"
            assert seen["text"].strip(), where
            for bad in ("undefined", "NaN", "[object Object]", "Infinity"):  # a real bug in that page: fix it there
                assert bad not in seen["text"], (where, bad)
            kinds = {c[0] for c in seen["calls"]}
            if transport == "app":
                assert kinds == {"tool"} and {c[1] for c in seen["calls"]} <= VIEW_TOOLS, where
            else:
                assert kinds == {"fetch"}, where


def test_inside_claude_the_view_opens_on_the_page_the_tool_named_without_reading_it_again():
    account = {"workspace": WS, "account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example",
               "fit": "fits", "state": None, "checks": [], "need": None, "needs": [], "pages": [], "people": [],
               "emails": [], "replies": [], "emailed": 0, "replied": 0, "history": [], "note": "n", "data_note": "d"}
    first = {"view": "dashboard", "page": "accounts/7", "name": "account", "params": {"id": 7}, "data": account,
             "version": "0123456789"}
    seen = render_shell({}, "app", before=f"host.first = {json.dumps(first)};")
    assert "Accounts" in seen["title"] or "Lakeview Dental" in seen["title"]
    assert "Lakeview Dental" in seen["text"]  # title, actions, bar and page together
    assert not [c for c in seen["calls"] if c[0] == "tool"]
    assert seen["sent"][:2] == ["ui/initialize", "ui/notifications/initialized"]


def test_a_host_that_never_passes_a_call_on_says_so_and_offers_the_browser_pane():
    seen = render_shell({}, "app", before="host.silent = true;",
                        ready="js('HUNTER.timeouts.read = 30; HUNTER.timeouts.initial = 10;');",
                        after="await settle(80); const b = document.getElementById('page').all('button').find(x => x.textContent.startsWith('Ask Claude')); if (b) b.click(); await settle(20);")
    assert "This view cannot reach Hunter here" in seen["page"]
    assert seen["messages"] == [BROWSER_ASK]


TRY_AGAIN = "const b = document.getElementById('page').all('button').find(x => x.textContent === 'Try again'); b.click(); await settle(60);"


def test_the_cannot_reach_view_has_a_try_again_that_reads_the_same_page_once_the_host_answers():
    seen = render_shell({"/api/home": home_answer()}, "app", before="host.silent = true;",
                        ready="js('HUNTER.timeouts.read = 30; HUNTER.timeouts.initial = 10;');",
                        after="await settle(80); host.silent = false; " + TRY_AGAIN)
    assert "This view cannot reach Hunter here" not in seen["page"]
    assert "Home" in seen["title"]
    assert [c[2]["name"] for c in seen["calls"] if c[0] == "tool"] == ["home", "home"]


def test_one_host_error_or_one_slow_read_does_not_cut_off_the_rest_of_the_session():
    got = run_scripts("""
      js('HUNTER.timeouts.read = 30');
      await js('startBridge()');
      const outcome = async () => { try { await js('readPage')('home'); return 'ok'; } catch (e) { return e.constructor.name; } };
      const real = host.answer;
      host.answer = m => m.method === 'tools/call' ? { jsonrpc: '2.0', id: m.id, error: { code: -32603, message: 'busy' } } : real(m);
      const afterError = await outcome(); const flagError = js('HUNTER.unreachable');
      host.answer = real; host.silent = true;
      const afterSilence = await outcome(); const flagSilence = js('HUNTER.unreachable');
      host.silent = false;
      const next = await outcome();
      return { afterError, flagError, afterSilence, flagSilence, next, flag: js('HUNTER.unreachable') };""",
                      {"/api/home": home_answer()}, "app")
    assert got == {"afterError": "Unreachable", "flagError": True, "afterSilence": "Unreachable", "flagSilence": True,
                   "next": "ok", "flag": False}


def test_a_call_that_is_answered_leaves_no_give_up_timer_behind():
    got = run_scripts("""
      await js('startBridge()');
      const before = live.size;
      await js('readPage')('home');
      return { before, after: live.size };""", {"/api/home": home_answer()}, "app",
                      before="""const live = new Set(); const real = context.setTimeout;
                      context.setTimeout = (f, ms) => { const t = real(() => { live.delete(t); f(); }, ms); if (ms >= 1000) live.add(t); return t; };
                      const realClear = context.clearTimeout; context.clearTimeout = t => { live.delete(t); realClear(t); };""")
    assert got["after"] == got["before"]


def test_the_bridge_ignores_what_is_not_an_answer_from_the_host_to_one_of_its_calls():
    got = run_scripts("""
      await js('startBridge()');
      host.silent = true;
      const good = { jsonrpc: '2.0', result: { structuredContent: { ok: 'yes' } } };
      const bad = {
        'a foreign source': [Object.assign({ id: 0 }, good), { origin: 'elsewhere' }],
        'an unknown id': [Object.assign({ id: 9999 }, good)],
        'a string id': [Object.assign({ id: 0 }, good, { id: '0' })],
        'no data': [null], 'text': ['hello'], 'a number': [42], 'a list': [[1, 2]],
        'a wrong version': [Object.assign({ id: 0 }, good, { jsonrpc: '1.0' })],
      };
      const out = {};
      for (const [what, [msg, source]] of Object.entries(bad)) {
        const read = js('readPage')('home').then(v => ({ got: v }), e => ({ failed: e.constructor.name }));
        const id = js('rpcId');
        if (msg && typeof msg === 'object' && !Array.isArray(msg) && 'id' in msg && msg.id !== 9999) msg.id = typeof msg.id === 'string' ? String(id) : id;
        hostSays(msg, source);
        await settle(5);
        const kept = id in js('pending');
        hostSays(Object.assign({ id: id }, good));
        out[what] = { kept, then: await read };
      }
      return out;""", {}, "app")
    for what, seen in got.items():
        assert seen == {"kept": True, "then": {"got": {"ok": "yes"}}}, what


def test_a_signed_out_pane_shows_the_signed_out_view_not_the_cannot_reach_view():
    seen = render_shell({}, "fetch", before="context.authFetch = async () => ({ status: 401, ok: false, json: async () => ({}) });")
    assert "This tab is not signed in" in seen["page"]
    assert "cannot reach Hunter" not in seen["page"]


def test_the_view_follows_the_host_theme_and_the_pane_defaults_to_dark():
    light = render_shell({"/api/home": home_answer()}, "app",
                         before="host.context = { theme: 'light' }; host.first = { view: 'dashboard', page: 'home', name: 'home', params: {}, data: " + json.dumps(home_answer()) + " };")
    assert light["theme"] == "light"
    changed = render_shell({"/api/home": home_answer()}, "app",
                           before="host.first = { view: 'dashboard', page: 'home', name: 'home', params: {}, data: " + json.dumps(home_answer()) + " };",
                           after="hostSays({ jsonrpc: '2.0', method: 'ui/notifications/host-context-changed', params: { theme: 'light' } });")
    assert changed["theme"] == "light"
    pane = render_shell({"/api/home": home_answer()}, "fetch")
    assert pane["theme"] == "dark"


def test_without_storage_or_clipboard_the_dashboard_still_works():
    seen = render_shell({"/api/home": home_answer()}, "fetch",
                        before="storage.throws = true; navigator.clipboard = undefined;",
                        after="js('remember')('hunter.sidebar', 'rail'); const ok = await js('askClaude')('How is the plan doing?'); document.body.appendChild(document.createTextNode(ok ? 'COPIED' : 'NOT COPIED'));")
    assert "Home" in seen["title"]
    assert "NOT COPIED" in seen["toasts"] and "Copying did not work here" in seen["toasts"]


def test_ask_claude_inside_claude_sends_the_words_to_the_chat():
    first = {"view": "dashboard", "page": "home", "name": "home", "params": {}, "data": home_answer()}
    seen = render_shell({"/api/home": home_answer()}, "app", before=f"host.first = {json.dumps(first)};",
                        after="await js('askClaude')('Check the next companies’ fit.');")
    assert seen["messages"] == ["Check the next companies’ fit."]
    assert "Sent to Claude" in seen["toasts"]


async def test_outbound_without_a_plan_offers_to_make_one_and_keeps_the_composer(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("outbound", [], answers)
    for words in ("Who should Hunter look for next?", "No plan yet", "No approved plan yet", "Ask Claude to make a plan",
                  "Nothing is sent from here. Claude asks before it changes anything.", "Company searches",
                  "No search or list yet."):
        assert words in seen["text"], words
    assert seen["prompts"] == answers["/api/outbound"]["ask_claude"]
    assert seen["surface"] == "sunken"


async def test_outbound_with_a_plan_shows_its_arms_segments_and_angles(con):
    from conftest import approved_plan

    from hunter_outreach.dashboard import api
    from dashboard_js import _plain

    await approved_plan(con)
    seen = render_page("outbound", [], {"/api/outbound": _plain(await api.page(con, "outbound"))})
    assert ["Name", "Status", "Sent", "Counted", "Replied", "Interested", "Opted out", "Bounced", "Chance of being best",
            "Label", "Guardrail", "Next slots"] in seen["tables"]
    for words in ("Plan 1.1", "Batch of 20 first emails", "Live", "too few to say", "insufficient data",
                  "Segments: who to look for", "Angles: what to say", "Pain", "Proof", "It cannot show that one plan",
                  "All arms", "Batch:"):
        assert words in seen["text"], words


def test_the_composer_sends_the_owner_s_words_to_claude_inside_claude():
    outbound = {"workspace": WS, "plan": {"plan": None, "versions_tried": 0, "caveat": "c"}, "target": None,
                "searches": [], "ask_claude": ["How is the plan doing?"], "data_note": "d"}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').outbound([]);
      const area = view.body.find(e => e.tagName === 'TEXTAREA');
      area.value = 'Find 10 dentists in Denver'; area.dispatch('input');
      area.dispatch('keydown', { key: 'Enter', shiftKey: false });
      await settle(30);
      return sent.filter(m => m.method === 'ui/message').map(m => m.params.content[0].text);""",
                      {"/api/outbound": outbound}, transport="app")
    assert got == ["Find 10 dentists in Denver"]


def test_shift_enter_in_the_composer_breaks_a_line_and_sends_nothing():
    outbound = {"workspace": WS, "plan": {"plan": None, "versions_tried": 0, "caveat": "c"}, "target": None,
                "searches": [], "ask_claude": ["How is the plan doing?"], "data_note": "d"}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').outbound([]);
      const area = view.body.find(e => e.tagName === 'TEXTAREA');
      area.value = 'Find 10 dentists'; area.dispatch('input');
      let stopped = false;
      area.dispatch('keydown', { key: 'Enter', shiftKey: true, preventDefault() { stopped = true; } });
      await settle(30);
      return { stopped, sent: sent.filter(m => m.method === 'ui/message').length };""",
                      {"/api/outbound": outbound}, transport="app")
    assert got == {"stopped": False, "sent": 0}
