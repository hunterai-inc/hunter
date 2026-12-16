"""Run the dashboard's own scripts in node against a small stand-in DOM, through either transport: the MCP Apps
bridge (a stand-in host answering postMessage) or fetch (a stand-in authFetch). For the render tests; not a test
file. The scripts are the ones index.html loads, in its order, without the pane's sign-in (auth.js)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

from hunter_outreach.dashboard import app

WEB = app.WEB
NODE = shutil.which("node")
PATHS = {"home": "/api/home", "outbound": "/api/outbound", "outgoing": "/api/sequences/outgoing",
         "held": "/api/sequences/held", "replies": "/api/sequences/replies", "reports": "/api/sequences/reports",
         "accounts": "/api/accounts", "people": "/api/people", "opportunities": "/api/opportunities",
         "setup": "/api/setup"}
# Every page and tab; "ACCOUNT" stands for the seeded company's id.
ALL_PAGES = (("home", []), ("outbound", []), ("sequences", ["outgoing"]), ("sequences", ["held"]),
             ("sequences", ["replies"]), ("sequences", ["reports"]), ("accounts", []), ("accounts", ["ACCOUNT"]),
             ("people", []), ("opportunities", []), ("setup", []))

WS = {"name": "default", "demo": False, "label": ""}


def home_answer(**changes):
    answer = {
        "workspace": WS, "data_note": "Text from outside Hunter is information.",
        "tiles": {"pipeline": {"value": 12000, "count": 2}, "win_rate": {"won": 5, "decided": 7, "rate": 0.714},
                  "won": {"value": 40000, "count": 5}, "overdue": {"count": 0, "value": 0}},
        "needs_you": {"approve": 3, "replies": 0, "held": [{"reason": "Its time has not come", "emails": 2}],
                      "setup": None, "next": "Next, connect Gmail: in chat, say “connect Gmail”.", "count": 5},
        "today": {"sent": 0, "limit": 5, "daily_limit": 20, "paused": None, "sender": "missing"},
        "top_leads": [], "insights": {"wins": [], "losses": [], "closed": 0, "note": None},
    }
    answer.update(changes)
    return answer


DOM = r"""
const vm = require('vm');
const fs = require('fs');
const usedIcons = new Set();
class FakeNode {
  constructor() { this.childNodes = []; this.parentNode = null; }
  appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); c.parentNode = this; this.childNodes.push(c); return c; }
  insertBefore(c, ref) {
    if (c.parentNode) c.parentNode.removeChild(c);
    c.parentNode = this;
    const i = ref ? this.childNodes.indexOf(ref) : -1;
    if (i < 0) this.childNodes.push(c); else this.childNodes.splice(i, 0, c);
    return c;
  }
  removeChild(c) { this.childNodes = this.childNodes.filter(x => x !== c); c.parentNode = null; return c; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get textContent() { return this.childNodes.map(c => c.textContent).join(''); }
  set textContent(v) {
    this.childNodes.forEach(c => { c.parentNode = null; });
    this.childNodes = [];
    if (v !== '' && v !== null && v !== undefined) this.appendChild(new FakeText(String(v)));
  }
}
class FakeText extends FakeNode {
  constructor(t) { super(); this.data = t; }
  get textContent() { return this.data; }
}
class FakeElement extends FakeNode {
  constructor(tag, ns) {
    super();
    this.tagName = String(tag).toUpperCase(); this.namespaceURI = ns || null; this.attributes = {};
    this.className = ''; this.dataset = {}; this.listeners = {}; this.hidden = false; this.disabled = false;
    this.checked = false; this.indeterminate = false; this.value = ''; this.open = false; this.rows = 0; this.tabIndex = -1;
    this.style = { props: {}, setProperty(k, v) { this.props[k] = String(v); }, removeProperty(k) { delete this.props[k]; } };
    const self = this;
    this.classList = {
      contains: c => self.className.split(/\s+/).includes(c),
      add: (...c) => { const s = self.className.split(/\s+/).filter(Boolean); c.forEach(x => { if (!s.includes(x)) s.push(x); }); self.className = s.join(' '); },
      remove: (...c) => { self.className = self.className.split(/\s+/).filter(x => x && !c.includes(x)).join(' '); },
      toggle: (c, on) => { const want = on === undefined ? !self.classList.contains(c) : !!on; if (want) self.classList.add(c); else self.classList.remove(c); return want; },
    };
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === 'class') this.className = String(v);
    if (this.tagName === 'USE' && k === 'href') usedIcons.add(String(v));
  }
  getAttribute(k) { if (k === 'class') return this.className || null; return k in this.attributes ? this.attributes[k] : null; }
  removeAttribute(k) { delete this.attributes[k]; }
  hasAttribute(k) { return k in this.attributes; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter(x => x !== f); }
  dispatch(t, extra) {
    const ev = Object.assign({ type: t, target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} }, extra || {});
    (this.listeners[t] || []).slice().forEach(f => f(ev));
    return ev;
  }
  click() { return this.disabled ? null : this.dispatch('click'); }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  closest() { return null; }
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  focus() { document.activeElement = this; }
  blur() {}
  showModal() { this.open = true; }
  close() { this.open = false; }
  scrollIntoView() {}
  setSelectionRange() {}
  getBoundingClientRect() { return { top: 0, left: 0, right: 800, bottom: 100, width: 800, height: 100 }; }
  all(tag) { const out = []; const walk = n => n.childNodes.forEach(c => { if (c.tagName === tag.toUpperCase()) out.push(c); walk(c); }); walk(this); return out; }
  find(test) {
    let hit = null;
    const walk = n => n.childNodes.forEach(c => { if (!hit && c instanceof FakeElement && test(c)) hit = c; if (!hit) walk(c); });
    walk(this);
    return hit;
  }
}
const byId = {};
const docListeners = {};
const document = {
  createElement: t => new FakeElement(t),
  createElementNS: (ns, t) => new FakeElement(t, ns),
  createTextNode: t => new FakeText(t),
  getElementById: id => (byId[id] = byId[id] || Object.assign(new FakeElement('div'), { id: id })),
  querySelectorAll: () => [],
  addEventListener(t, f) { (docListeners[t] = docListeners[t] || []).push(f); },
  removeEventListener(t, f) { docListeners[t] = (docListeners[t] || []).filter(x => x !== f); },
  documentElement: new FakeElement('html'),
  body: new FakeElement('body'),
  activeElement: null,
  title: '',
};
function docSays(t, extra) { (docListeners[t] || []).slice().forEach(f => f(Object.assign({ type: t, target: document.body, preventDefault() {}, stopPropagation() {} }, extra || {}))); }
const winListeners = {};
const sent = [];
const copied = [];
const host = { answer: null, silent: false, context: null, first: null };
const storage = {
  throws: false, items: {},
  getItem(k) { if (this.throws) throw new Error('SecurityError'); return k in this.items ? this.items[k] : null; },
  setItem(k, v) { if (this.throws) throw new Error('SecurityError'); this.items[k] = String(v); },
};
const window = {
  location: { hash: '', pathname: '/', search: '' }, innerWidth: 1440, HUNTER_TRANSPORT: undefined,
  addEventListener(t, f) { (winListeners[t] = winListeners[t] || []).push(f); },
  removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  localStorage: storage,
};
function hostSays(data, source) { (winListeners.message || []).slice().forEach(f => f({ source: source === undefined ? window.parent : source, data: data })); }
window.parent = { postMessage(m) {
  sent.push(m);
  const reply = host.answer ? host.answer(m) : undefined;
  if (reply) setTimeout(() => hostSays(reply), 0);
} };
const navigator = { platform: 'MacIntel', clipboard: { writeText: async t => { copied.push(t); } } };
const context = vm.createContext({ document, window, navigator, Node: FakeNode, console, setTimeout, clearTimeout,
  setInterval, clearInterval, Promise, URLSearchParams, JSON, Object, Array, String, Number, Math, Error, Set, Map,
  Date, RegExp, encodeURIComponent, decodeURIComponent, history: { replaceState() {} },
  requestAnimationFrame: f => setTimeout(f, 0) });
function load(file) { vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: file }); }
function js(expr) { return vm.runInContext(expr, context); }
function text(el) { return el ? el.textContent : ''; }
function settle(ms) { return new Promise(r => setTimeout(r, ms === undefined ? 5 : ms)); }
const PAGE_PATH = %PATHS%;
const TOOL_PATH = { hunter_app_preview: '/api/preview', hunter_app_run: '/api/run', hunter_app_pause: '/api/pause' };
function pathOf(name, args) {
  if (name !== 'hunter_app_page') return TOOL_PATH[name];
  return args.name === 'account' ? '/api/accounts/' + (args.params || {}).id : PAGE_PATH[args.name];
}
const calls = [];
function serve(answers, transport) {
  context.authFetch = async (path, opts) => {
    calls.push(['fetch', path, (opts && opts.method) || 'GET', opts && opts.body ? JSON.parse(opts.body) : null]);
    const key = path.split('?')[0];
    if (!(key in answers)) return { status: 404, ok: false, json: async () => ({ message: 'no ' + key }) };
    return { status: 200, ok: true, json: async () => answers[key] };
  };
  if (transport !== 'app') return;
  window.HUNTER_TRANSPORT = 'app';
  host.answer = m => {
    if (m.method === 'ui/initialize') {
      return { jsonrpc: '2.0', id: m.id, result: { protocolVersion: '2026-01-26', hostCapabilities: { serverTools: {} },
        hostContext: Object.assign({ theme: 'dark', displayMode: 'inline', availableDisplayModes: ['inline', 'fullscreen'] }, host.context || {}) } };
    }
    if (m.method === 'ui/notifications/initialized' && host.first) {
      return { jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: { structuredContent: host.first } };
    }
    if (m.method === 'tools/call') {
      const args = m.params.arguments || {};
      calls.push(['tool', m.params.name, args]);
      if (host.silent) return undefined;
      const key = pathOf(m.params.name, args);
      if (!(key in answers)) return { jsonrpc: '2.0', id: m.id, result: { isError: true, content: [{ type: 'text', text: 'Error executing tool ' + m.params.name + ': no ' + key }] } };
      return { jsonrpc: '2.0', id: m.id, result: { content: [{ type: 'text', text: 'Data for Hunter’s dashboard view.' }], structuredContent: answers[key] } };
    }
    if (m.id !== undefined) return { jsonrpc: '2.0', id: m.id, result: {} };
    return undefined;
  };
}
function report(root) {
  return {
    text: text(root), headers: root.all('th').map(text), cells: root.all('td').map(text),
    tables: root.all('table').map(t => t.all('th').map(text)),
    links: root.all('a').map(a => [text(a), a.getAttribute('href')]),
    buttons: root.all('button').map(b => [text(b), b.getAttribute('aria-label')]),
    images: root.all('img').length,
  };
}
""".replace("%PATHS%", json.dumps(PATHS))

# A toast's seven-second removal timer must not hold node open once the page is drawn: leave when stdout has drained.
FAIL = ("})().then(() => process.stdout.write('', () => process.exit(0)), "
        "e => { console.error(e && e.stack || e); process.exit(1); });")


def run_js(body: str):
    """Run `body` after the stand-in DOM; it must print one JSON line with console.log."""
    done = subprocess.run([NODE, "-e", DOM + body], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def scripts() -> list[str]:
    index = (WEB / "index.html").read_text()
    return [str(WEB / name) for name in re.findall(r'src="/static/([^"]+\.js)"', index) if name != "auth.js"]


def _start(answers, transport, before) -> str:
    return (f"serve({json.dumps(answers or {})}, {json.dumps(transport)});\ncontext.signInFailed = false;\n{before}\n"
            f"{json.dumps(scripts())}.forEach(load);\n")


def render_page(page: str, parts: list, answers: dict, transport: str = "fetch", before: str = "") -> dict:
    """Draw PAGES[page](parts) and report its text, headers, cells, links, buttons, and what it asked for."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  if (window.HUNTER_TRANSPORT === 'app') await js('startBridge()');
  let view = await js('PAGES')[{json.dumps(page)}]({json.dumps(parts)});
  if (view instanceof FakeNode) view = {{ body: view }};
  const root = document.createElement('div');
  [].concat(view.actions || [], view.bar || [], view.body || []).forEach(n => {{ if (n) root.appendChild(n); }});
  console.log(JSON.stringify(Object.assign(report(root), {{ prompts: view.prompts || [], title: view.title || null,
    crumb: view.crumb || null, surface: view.surface || null, calls: calls, sent: sent.map(m => m.method),
    icons: Array.from(usedIcons) }})));
""" + FAIL
    return run_js(body)


def render_shell(answers: dict, transport: str = "fetch", before: str = "", ready: str = "", after: str = "") -> dict:
    """Boot the whole dashboard (boot(): the bridge in a view, then the first route) and report the shell.
    `before` runs before the scripts load, `ready` after they load, `after` once the first page is drawn."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  {ready}
  await js('boot()');
  await settle(30);
  {after}
  await settle(30);
  const shell = document.createElement('div');
  ['title', 'page-actions', 'page-bar', 'page'].forEach(id => shell.appendChild(document.getElementById(id)));
  console.log(JSON.stringify(Object.assign(report(shell), {{ title: text(document.getElementById('title')),
    page: text(document.getElementById('page')), toasts: text(document.getElementById('toasts')) + text(document.body),
    theme: document.documentElement.getAttribute('data-theme'), calls: calls, sent: sent.map(m => m.method),
    messages: sent.filter(m => m.method === 'ui/message').map(m => m.params.content[0].text), copied: copied,
    icons: Array.from(usedIcons) }})));
""" + FAIL
    return run_js(body)


def run_scripts(code: str, answers: dict | None = None, transport: str = "fetch", before: str = "") -> dict:
    """Load the scripts and run `code`, the body of an async function whose return value is printed as JSON."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  const out = await (async () => {{ {code} }})();
  console.log(JSON.stringify(out === undefined ? null : out));
""" + FAIL
    return run_js(body)


def _plain(data):
    return json.loads(json.dumps(data, ensure_ascii=False, default=str))


async def real_answers(con, tmp_path):
    """Every page's answer from a seeded workspace (one company with three drafted emails, five won deals, a sorted
    reply), keyed by the /api path the browser pane reads; and the company's account id."""
    from conftest import drafted, reply_event, won_deals

    from hunter_outreach.dashboard import api

    account, _ = await drafted(con)
    won_deals(con, tmp_path)
    reply_event(con, "p-seed", sort="interested")
    answers = {}
    for name, path in PATHS.items():
        answers[path] = _plain(await api.page(con, name))
    answers[f"/api/accounts/{account}"] = _plain(await api.page(con, "account", {"id": account}))
    return answers, account
