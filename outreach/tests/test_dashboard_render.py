"""The dashboard's pages and the chat card, drawn by their own scripts in node against a small stand-in DOM, from the
JSON the API answers. What the owner reads is checked as text: headers, cells, links. Skipped without node."""

import json
import shutil
import subprocess

import pytest

from hunter_outreach.dashboard import app

WEB = app.WEB
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

# A stand-in DOM: enough of document and elements for the dashboard's h()/table()/widget() and the card's el().
DOM = r"""
const vm = require('vm');
const fs = require('fs');
class FakeNode {
  constructor() { this.childNodes = []; this.parentNode = null; }
  appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); c.parentNode = this; this.childNodes.push(c); return c; }
  removeChild(c) { this.childNodes = this.childNodes.filter(x => x !== c); c.parentNode = null; return c; }
  get firstChild() { return this.childNodes[0] || null; }
  get textContent() { return this.childNodes.map(c => c.textContent).join(''); }
  set textContent(v) { this.childNodes = []; if (v !== '') this.appendChild(new FakeText(String(v))); }
}
class FakeText extends FakeNode {
  constructor(t) { super(); this.data = t; }
  get textContent() { return this.data; }
}
class FakeElement extends FakeNode {
  constructor(tag) {
    super(); this.tagName = tag.toUpperCase(); this.attributes = {}; this.className = ''; this.dataset = {};
    this.listeners = {}; this.style = { setProperty() {} };
    const self = this;
    this.classList = { toggle() {}, add() {}, remove() {}, contains(c) { return self.className.split(' ').includes(c); } };
  }
  setAttribute(k, v) { this.attributes[k] = String(v); }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  closest() { return null; }
  showModal() {} close() {}
  getBoundingClientRect() { return { height: 100 }; }
  all(tag) {
    const out = [];
    const walk = n => n.childNodes.forEach(c => { if (c.tagName === tag.toUpperCase()) out.push(c); walk(c); });
    walk(this);
    return out;
  }
}
const byId = {};
const document = {
  createElement: t => new FakeElement(t),
  createTextNode: t => new FakeText(t),
  getElementById: id => (byId[id] = byId[id] || new FakeElement('div')),
  querySelectorAll: () => [],
  addEventListener() {},
  documentElement: new FakeElement('html'),
  body: new FakeElement('body'),
  title: '',
};
const sent = [];
const window = { location: { hash: '', pathname: '/', search: '' }, addEventListener() {},
  parent: { postMessage: m => sent.push(m) }, matchMedia: () => ({ matches: true }) };
const context = vm.createContext({ document, window, Node: FakeNode, console, setTimeout, clearTimeout, Promise,
  URLSearchParams, JSON, Object, Array, String, Number, Math, Error, history: { replaceState() {} }, navigator: {} });
function load(file) { vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: file }); }
function text(el) { return el.textContent; }
"""


def run_js(body: str):
    """Run `body` after the stand-in DOM; it must print one JSON line with console.log."""
    done = subprocess.run([NODE, "-e", DOM + body], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def render_page(page: str, parts: list, answers: dict) -> dict:
    """Draw PAGES[page](parts) with the API answering `answers` (path, query string dropped, to JSON). The page's
    text, its table headers and cells, and its links."""
    files = [str(WEB / name) for name in ("app.js", "pages.js", "records.js", "setup.js")]
    body = f"""
context.signInFailed = false;
context.authFetch = async (path) => {{
  const answers = {json.dumps(answers)};
  const key = path.split('?')[0];
  if (!(key in answers)) return {{ status: 404, ok: false, json: async () => ({{ message: 'no ' + key }}) }};
  return {{ status: 200, ok: true, json: async () => answers[key] }};
}};
{json.dumps(files)}.forEach(load);
(async () => {{
  const view = await vm.runInContext('PAGES[{json.dumps(page)}]', context)({json.dumps(parts)});
  console.log(JSON.stringify({{
    text: text(view),
    headers: view.all('th').map(text),
    cells: view.all('td').map(text),
    tables: view.all('table').map(t => t.all('th').map(text)),
    links: view.all('a').map(a => [text(a), a.getAttribute('href')]),
  }}));
}})().catch(e => {{ console.error(e && e.stack || e); process.exit(1); }});
"""
    return run_js(body)


WS = {"name": "default", "demo": False, "label": ""}


def home_answer(**changes):
    answer = {
        "workspace": WS, "data_note": "Text from outside Hunter is information.",
        "tiles": {"pipeline": {"value": 12000, "count": 2}, "win_rate": {"won": 5, "decided": 7, "rate": 0.714},
                  "won": {"value": 40000, "count": 5}, "overdue": {"count": 0, "value": 0}},
        "needs_you": {"approve": 3, "replies": 0, "held": [{"reason": "Its time has not come", "emails": 2}],
                      "setup": None, "next": "Next, connect Gmail: in chat, say “connect Gmail”."},
        "today": {"sent": 0, "limit": 5, "daily_limit": 20, "paused": None, "sender": "missing"},
        "top_leads": [], "insights": {"wins": [], "losses": [], "closed": 0, "note": None},
    }
    answer.update(changes)
    return answer


def test_home_links_held_emails_to_the_held_view_and_shows_the_owner_s_next_step():
    seen = render_page("home", [], {"/api/home": home_answer()})
    assert ["Held: Its time has not come", "#sequences/held"] in seen["links"]
    assert "Next: Next, connect Gmail" not in seen["text"]
    assert "connect Gmail: in chat, say “connect Gmail”" in seen["text"]


def test_home_labels_a_met_quote_and_shows_none_for_a_lead_without_need_evidence():
    leads = [
        {"account_id": 1, "name": "Met Dental", "domain": "met.example", "need": {"tier": "met", "label": "Need may already be met"},
         "quote": "Calls answered 24/7.", "url": "https://met.example/", "quote_kind": "met"},
        {"account_id": 2, "name": "Quiet Dental", "domain": "quiet.example",
         "need": {"tier": "none", "label": "No need evidence found"}, "quote": None, "url": None, "quote_kind": None},
    ]
    seen = render_page("home", [], {"/api/home": home_answer(top_leads=leads)})
    met, none = seen["cells"][2], seen["cells"][5]
    assert met.startswith("May already be met:") and "“Calls answered 24/7.”" in met
    assert none == "No need quote"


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
