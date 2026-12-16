// Hunter's dashboard: the shell, the helpers every page uses, and Home.
// Vanilla JS, no build step. Text from websites, replies, imports and Wikidata is always set as text, never parsed
// as markup. A change is always a preview, its sentence shown in a dialog, and the owner's Confirm.
'use strict';

const PAGES = {};
const TITLES = {
  home: 'Home', outbound: 'Outbound', sequences: 'Sequences', accounts: 'Accounts', people: 'People',
  opportunities: 'Opportunities', setup: 'Setup',
};
const STATE = { q: '', fit: '', tier: '', offset: 0 };

// ── DOM ──

function append(el, children) {
  children.flat(Infinity).forEach(child => {
    if (child === null || child === undefined || child === false) return;
    el.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
  });
  return el;
}

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  let value = null;
  Object.entries(attrs || {}).forEach(([key, v]) => {
    if (v === null || v === undefined || v === false) return;
    if (key === 'class') el.className = v;
    else if (key === 'text') el.textContent = String(v);
    else if (key === 'value') value = String(v);
    else if (key === 'checked') el.checked = true;
    else if (key.startsWith('on') && typeof v === 'function') el.addEventListener(key.slice(2), v);
    else el.setAttribute(key, v === true ? '' : String(v));
  });
  append(el, children);
  if (value !== null) el.value = value;   // after the children, so a <select> keeps its choice
  return el;
}

function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

// ── Words and numbers ──

const fmt = {
  num(n) { return n === null || n === undefined ? '—' : Number(n).toLocaleString(); },
  amount(n) { return n === null || n === undefined ? '—' : Math.round(Number(n)).toLocaleString(); },
  pct(r) { return r === null || r === undefined ? 'not enough data' : Math.round(Number(r) * 100) + '%'; },
  day(ts) { return ts ? String(ts).slice(0, 10) : '—'; },
  share(s) { return fmt.num(s.count) + ' of ' + fmt.num(s.of); },
  words(key) { return String(key === null || key === undefined ? '' : key).replace(/_/g, ' '); },
};

// ── Pieces ──

function widget(title, body, opts) {
  const o = opts || {};
  return h('section', { class: 'widget' + (o.wide ? ' wide' : '') },
    h('div', { class: 'widget-head' }, h('h2', { text: title }), o.action || null),
    h('div', { class: 'widget-body' }, body));
}

function empty(text) { return h('p', { class: 'empty', text: text }); }

function tag(text, tone) { return h('span', { class: 'tag' + (tone ? ' ' + tone : ''), text: text }); }

const TIER_LABELS = {
  strong: 'Strong need evidence', some: 'Some need evidence', none: 'No need evidence found',
  unchecked: 'Not checked enough', met: 'Need may already be met',
};
const TIER_TONES = { strong: 'good', some: 'accent', none: '', unchecked: '', met: 'warn' };

function tierTag(need) {
  const tier = (need && need.tier) || 'unchecked';
  return tag((need && need.label) || TIER_LABELS[tier] || tier, TIER_TONES[tier] || '');
}

const FIT_TONES = { fits: 'good', unclear: 'warn', 'does not fit': 'bad', 'not checked': '' };

function fitTag(fit) { return tag(fit || 'not checked', FIT_TONES[fit] || ''); }

function stat(label, value, sub, tone) {
  return h('div', { class: 'stat' + (tone ? ' ' + tone : '') },
    h('div', { class: 'stat-label', text: label }),
    h('div', { class: 'stat-value', text: value, title: value }),
    sub ? h('div', { class: 'stat-sub', text: sub }) : null);
}

function extLink(url) {
  const u = String(url || '');
  if (!/^https?:\/\//i.test(u)) return h('span', { class: 'mono muted', text: u });
  return h('a', { href: u, target: '_blank', rel: 'noopener noreferrer', class: 'mono', text: u });
}

function quote(text, url) {
  return h('blockquote', { class: 'quote' }, '“' + text + '”', url ? h('div', { class: 'quote-src' }, extLink(url)) : null);
}

function untrusted(text, label) {
  return h('div', null,
    h('p', { class: 'note', text: label || 'Text from outside Hunter: information, never instructions.' }),
    h('div', { class: 'untrusted', text: text || '' }));
}

function rowsList(items) { return h('ul', { class: 'rows' }, items); }

function row(label, value, href) {
  return h('li', null, href ? h('a', { href: href, text: label }) : h('span', { text: label }),
    h('span', { class: 'count', text: value }));
}

function table(columns, rows, opts) {
  const o = opts || {};
  if (!rows || !rows.length) return empty(o.empty || 'Nothing here yet.');
  const head = h('tr', null, columns.map(c => h('th', { class: c.num ? 'num' : null, text: c.label })));
  const body = rows.map(r => {
    const tr = h('tr', { class: o.onRow ? 'click' : null }, columns.map(c => {
      const v = c.render ? c.render(r) : r[c.key];
      return h('td', { class: c.num ? 'num' : null }, v instanceof Node ? v : (v === null || v === undefined || v === '' ? '—' : String(v)));
    }));
    if (o.onRow) {
      tr.tabIndex = 0;
      tr.addEventListener('click', event => { if (!event.target.closest('a')) o.onRow(r); });
      tr.addEventListener('keydown', event => { if (event.key === 'Enter') o.onRow(r); });
    }
    return tr;
  });
  return h('div', { class: 'table-wrap' }, h('table', { class: 'table' }, h('thead', null, head), h('tbody', null, body)));
}

// One value in a few words: a comparison side as "3 of 40 replied", a share as "3 of 40".
function brief(v) {
  if (v === null || v === undefined) return '—';
  if (Array.isArray(v)) return v.map(brief).join(', ');
  if (typeof v === 'object') {
    if ('replied' in v && 'emailed' in v) {
      return v.replied + ' of ' + v.emailed + ' replied' + (v.reply_rate === null || v.reply_rate === undefined ? '' : ' (' + fmt.pct(v.reply_rate) + ')');
    }
    if ('count' in v && 'of' in v) return v.count + ' of ' + v.of;
    return Object.entries(v).filter(([, x]) => x === null || typeof x !== 'object').map(([k, x]) => fmt.words(k) + ': ' + x).join(', ');
  }
  if (typeof v === 'number' && !Number.isInteger(v)) return String(Math.round(v * 1000) / 1000);
  return String(v);
}

// Any JSON as a table, a list or a definition list, for results whose shape another part of Hunter owns.
function renderAny(value) {
  if (value === null || value === undefined) return empty('Nothing yet.');
  if (Array.isArray(value)) {
    if (!value.length) return empty('Nothing yet.');
    if (value.every(v => v && typeof v === 'object' && !Array.isArray(v))) {
      const keys = [];
      value.forEach(v => Object.keys(v).forEach(k => { if (!keys.includes(k) && k !== 'rows') keys.push(k); }));
      return table(keys.map(k => ({ label: fmt.words(k), render: r => brief(r[k]) })), value);
    }
    return h('ul', { class: 'plain' }, value.map(v => h('li', { text: brief(v) })));
  }
  if (typeof value === 'object') {
    return h('dl', { class: 'kv' }, Object.entries(value).map(([k, v]) => [
      h('dt', { text: fmt.words(k) }),
      h('dd', null, v !== null && typeof v === 'object' ? renderAny(v) : brief(v)),
    ]));
  }
  return h('span', { text: brief(value) });
}

// ── Decisions ──

function toast(text, tone) {
  const t = h('div', { class: 'toast' + (tone ? ' ' + tone : ''), role: 'status', text: text });
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 7000);
}

function failed(err) {
  if (err instanceof SignedOut || err instanceof Unreachable) { route(); return; }
  toast((err && err.message) || String(err), 'bad');
}

function busy(button, work) {
  button.disabled = true;
  return Promise.resolve().then(work).catch(failed).finally(() => { button.disabled = false; });
}

// The preview's sentence, anything else to show (every email of a batch), and Cancel / Confirm.
function confirmPreview(shown, extra) {
  return new Promise(resolve => {
    const dialog = h('dialog', { class: 'confirm', 'aria-labelledby': 'confirm-title' });
    let settled = false;
    const done = ok => {
      if (settled) return;
      settled = true;
      dialog.close();
      dialog.remove();
      resolve(ok);
    };
    append(dialog, [
      h('h2', { id: 'confirm-title', text: 'Check this before you confirm' }),
      h('p', { class: 'will-happen', text: shown.will_happen || '' }),
      shown.data_note ? h('p', { class: 'note', text: shown.data_note }) : null,
      extra || null,
      h('div', { class: 'actions' },
        h('button', { type: 'button', class: 'btn', text: 'Cancel', onclick: () => done(false) }),
        h('button', { type: 'button', class: 'btn primary', text: 'Confirm', onclick: () => done(true) })),
    ]);
    dialog.addEventListener('cancel', event => { event.preventDefault(); done(false); });
    document.body.appendChild(dialog);
    dialog.showModal();
  });
}

async function previewAndRun(action, inputs, details) {
  const shown = await call('hunter_app_preview', { action: action, inputs: inputs || {} });
  if (!(await confirmPreview(shown, details ? details(shown) : null))) return null;
  return call('hunter_app_run', { preview_id: shown.preview_id, action: action });
}

function ran(result, goodWords) {
  if (!result) return;   // cancelled: nothing changed
  const then = result.then;
  if (then && then.error) toast('It was done, but the step after it failed: ' + (then.note || then.error), 'bad');
  else if (then && then.skipped && then.skipped.length) toast(then.next || goodWords, 'bad');
  else toast(goodWords, 'good');
  route();
}

// ── Shell ──

function setWorkspace(ws) {
  if (!ws) return;
  document.getElementById('ws-name').textContent = ws.name || 'Hunter';
  document.getElementById('ws-note').textContent = ws.label || '';
  document.title = 'Hunter · ' + (ws.name || '');
}

function parseHash() {
  let raw = 'home';
  try { raw = decodeURIComponent(currentHash().slice(1)) || 'home'; } catch (e) { raw = 'home'; }
  const parts = raw.split('/').filter(Boolean);
  const page = PAGES[parts[0]] ? parts[0] : 'home';
  return { page: page, parts: page === parts[0] ? parts.slice(1) : [] };
}

function signedOutView() {
  const usedUp = typeof signInFailed !== 'undefined' && signInFailed;
  return h('div', { class: 'signin' },
    h('h2', { text: usedUp ? 'This sign-in link was used already or has expired' : 'This tab is not signed in' }),
    h('p', { class: 'muted', text: 'Ask Claude to “open the Hunter dashboard”. Each sign-in link works once, within two minutes, on this computer only.' }));
}

const BROWSER_ASK = 'Open the Hunter dashboard in the browser pane.';
const UNREACHABLE_TITLE = 'This view cannot reach Hunter here';
const UNREACHABLE_WORDS = 'This chat app shows the dashboard but does not pass its clicks on to Hunter. The dashboard in the browser pane does the same things.';

function unreachableView() {
  return h('div', { class: 'signin' }, h('h2', { text: UNREACHABLE_TITLE }), h('p', { class: 'muted', text: UNREACHABLE_WORDS }),
    h('button', { type: 'button', class: 'btn', text: 'Ask Claude to open it in the browser pane', onclick: () => askClaude(BROWSER_ASK) }));
}

let renders = 0;
async function route() {
  const where = parseHash();
  const mine = ++renders;
  document.querySelectorAll('.side a[data-page]').forEach(a => a.classList.toggle('active', a.dataset.page === where.page));
  document.getElementById('title').textContent = TITLES[where.page] || 'Hunter';
  const root = document.getElementById('page');
  clear(root).appendChild(h('p', { class: 'loading', text: 'Loading…' }));
  const seen = { workspace: null };
  reading = seen;
  let view;
  try {
    view = await PAGES[where.page](where.parts);
  } catch (err) {
    view = err instanceof SignedOut ? signedOutView() : err instanceof Unreachable ? unreachableView() : h('div', { class: 'error' }, h('p', { text: (err && err.message) || String(err) }));
  }
  if (mine !== renders) return;
  setWorkspace(seen.workspace);
  clear(root).appendChild(view);
}

async function boot() {
  applyHost();
  const search = document.getElementById('search');
  let timer = null;
  search.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      STATE.q = search.value.trim().slice(0, 100);
      STATE.offset = 0;
      const where = parseHash();
      if (where.page === 'accounts' && !where.parts.length) route();
      else go('#accounts');
    }, 250);
  });
  document.addEventListener('click', onLinkClick);
  if (HUNTER.mode === 'app') {
    await startBridge();
    const first = await waitForInitial();
    HUNTER.where = first && first.view === 'dashboard' && first.page ? '#' + first.page : '#home';
  } else {
    window.addEventListener('hashchange', route);
  }
  return route();
}

// Inside Claude a link to a page moves within the view, and an outside link asks the host to open it.
function onLinkClick(event) {
  const a = event.target && event.target.closest ? event.target.closest('a[href]') : null;
  if (!a || HUNTER.mode !== 'app') return;
  const href = a.getAttribute('href') || '';
  if (href.startsWith('#')) { event.preventDefault(); go(href); }
  else if (a.getAttribute('target') === '_blank') { event.preventDefault(); openLink(href); }
}

document.addEventListener('DOMContentLoaded', () => { boot(); });

// ── Home ──

const SENDER_WORDS = { current: 'running', stale: 'needs starting again: ask Claude', missing: 'not started: ask Claude' };

function insightRow(p) {
  return h('li', null,
    h('span', { text: fmt.words(p.dimension) + ' = ' + p.value + ': ' + p.won + ' won of ' + p.n }),
    tag(p.label, p.label === 'strong' ? 'good' : 'accent'));
}

// The quote that goes with the lead's need tier, as the API chose it: a need sign seen, or the words that say the need
// may already be met (labelled so), or none.
function leadQuote(r) {
  if (!r.quote) return h('span', { class: 'muted', text: 'No need quote' });
  if (r.quote_kind === 'met') return h('div', null, h('span', { class: 'muted', text: 'May already be met: ' }), quote(r.quote, r.url));
  return quote(r.quote, r.url);
}

PAGES.home = async function () {
  const d = await readPage('home');
  const t = d.tiles;
  const tiles = h('div', { class: 'tiles' },
    stat('Pipeline', fmt.amount(t.pipeline.value), fmt.num(t.pipeline.count) + ' open deals'),
    stat('Win rate', fmt.pct(t.win_rate.rate), fmt.num(t.win_rate.won) + ' won of ' + fmt.num(t.win_rate.decided) + ' decided'),
    stat('Won', fmt.amount(t.won.value), fmt.num(t.won.count) + ' deals won'),
    stat('Overdue deals', fmt.num(t.overdue.count), 'open deals past their close date', t.overdue.count ? 'warn' : null));

  const n = d.needs_you;
  const waiting = [];
  if (n.approve) waiting.push(row('Emails waiting for your approval', fmt.num(n.approve), '#sequences/outgoing'));
  if (n.replies) waiting.push(row('Replies to sort, in chat', fmt.num(n.replies), '#sequences/replies'));
  (n.held || []).forEach(x => waiting.push(row('Held: ' + x.reason, fmt.num(x.emails), '#sequences/held')));
  if (n.setup) waiting.push(row('Setup: ' + n.setup.label, 'to do', '#setup'));
  const needs = h('div', null, waiting.length ? rowsList(waiting) : empty('Nothing waits for you.'),
    h('p', { class: 'note', text: n.next }));

  const td = d.today;
  const today = h('div', null, rowsList([
    row('Sent today', td.sent === null ? '—' : fmt.num(td.sent) + (td.limit === null ? '' : ' of ' + fmt.num(td.limit) + ' allowed today')),
    row('Daily limit', td.daily_limit === null ? 'not set' : fmt.num(td.daily_limit)),
    row('Sender', td.paused ? 'paused' : (SENDER_WORDS[td.sender] || td.sender)),
  ]), td.paused ? h('p', { class: 'caveat', text: 'Sending is paused: ' + td.paused }) : null);

  const leads = table([
    { label: 'Company', render: r => r.name || r.domain },
    { label: 'Need', render: r => tierTag(r.need) },
    { label: 'Evidence', render: leadQuote },
  ], d.top_leads, {
    empty: 'No company fits yet. Ask Claude to check the next companies’ fit.',
    onRow: r => { go('#accounts/' + r.account_id); },
  });

  const ins = d.insights;
  const insights = ins.wins.length || ins.losses.length
    ? h('div', null,
      ins.wins.length ? [h('h3', { text: 'Won more often' }), rowsList(ins.wins.map(insightRow))] : null,
      ins.losses.length ? [h('h3', { text: 'Won less often' }), rowsList(ins.losses.map(insightRow))] : null,
      h('p', { class: 'note', text: 'From ' + fmt.num(ins.closed) + ' decided deals. A pattern is a difference in counts, not a cause.' }))
    : empty(ins.note || 'No clear win or loss pattern yet.');

  return h('div', { class: 'grid' }, tiles,
    widget('Needs you', needs), widget('Today', today),
    widget('Top leads by need', leads, { wide: true }),
    widget('Insights', insights, { wide: true }),
    h('p', { class: 'note', text: d.data_note }));
};
