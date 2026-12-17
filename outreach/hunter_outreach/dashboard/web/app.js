// Hunter's dashboard: the shell (sidebar, page header, router, ⌘K palette). Pages register in PAGES and return a view
// { title, crumb, actions, bar, body, prompts, surface }; the shell draws the rest. A change is always a preview,
// its sentence shown in a dialog, and the owner's Confirm.
'use strict';

const PAGES = {};
const PAGE_META = {
  home: { title: 'Home', icon: 'house', href: '#home' },
  outbound: { title: 'Outbound', icon: 'radar', href: '#outbound' },
  sequences: { title: 'Sequences', icon: 'send', href: '#sequences/outgoing' },
  accounts: { title: 'Accounts', icon: 'briefcase-business', href: '#accounts' },
  people: { title: 'People', icon: 'users', href: '#people' },
  opportunities: { title: 'Opportunities', icon: 'circle-dollar-sign', href: '#opportunities' },
  setup: { title: 'Setup', icon: 'sliders-horizontal', href: '#setup' },
};
// refocus: the control to focus again once the page is drawn after the owner used it (records.js keepFocus)
// spotlight: a part of the next page to bring into view and mark (the bell opens Home on Needs you)
const STATE = { q: '', fit: '', tier: '', offset: 0, searching: false, refocus: '', spotlight: '' };
const SIDEBAR_KEY = 'hunter.sidebar';
const NARROW = '(max-width: 1000px)';   // the icon rail: a chat-width view, and any window this narrow
const BROWSER_ASK = 'Open the Hunter dashboard in the browser pane.';
const UNREACHABLE_TITLE = 'This view cannot reach Hunter here';
const UNREACHABLE_WORDS = 'This chat app shows the dashboard but does not pass its clicks on to Hunter. The dashboard in the browser pane does the same things.';
const SIGNED_OUT_WORDS = 'Ask Claude to “open the Hunter dashboard”. Each sign-in link works once, within two minutes, on this computer only.';

// ── Changes ──

const NO_ANSWER_WORDS = 'Hunter did not answer in time. This may have gone through. Check this page before you try again.';

function failed(err) {
  if (err instanceof SignedOut || err instanceof Unreachable) { route(); return; }
  if (err instanceof NoAnswer) { toast(NO_ANSWER_WORDS, 'bad'); changed(); return; }
  toast((err && err.message) || String(err), 'bad');
}

async function previewAndRun(action, inputs, details) {
  const shown = await call('hunter_app_preview', { action: action, inputs: inputs || {} });
  if (!(await confirmPreview(shown, details ? details(shown) : null))) return null;
  return call('hunter_app_run', { preview_id: shown.preview_id, action: action });
}

function ran(result, goodWords) {
  if (!result) return;   // cancelled: nothing changed
  const then = result.then;
  // The dashboard's answers carry the owner's words here (no tool names); these are said only if one is missing.
  if (then && then.error) toast([then.error, then.note].filter(Boolean).join(' ') || 'The step after it did not finish. Check Sequences to see where things stand.', 'bad');
  else if (then && then.skipped && then.skipped.length) {
    toast(then.next || plural(then.skipped.length, 'email was', 'emails were') + ' not approved: they changed or were already decided. Select them on Sequences and approve again.', 'bad');
  } else toast(goodWords, 'good');
  changed();
}

// After any change (a Confirm, a pause): the page is read again, and so is the bell, whatever page this is. Home sets
// the bell itself when it is drawn; boot reads it for any other first page.
function changed() {
  route();
  if (parseHash().page !== 'home') refreshBell();
}

function refreshBell() {
  return readPage('home').then(d => setNeedsYou(d && d.needs_you ? d.needs_you.count : 0)).catch(() => {});
}

// ── The sidebar ──

// The workspace as the owner knows it: their sending name or company (workspace_label), never its id.
const YOUR_WORKSPACE = 'Your workspace';

function setWorkspace(ws) {
  if (!ws) return;
  const name = HUNTER.label || YOUR_WORKSPACE;
  document.getElementById('ws-name').textContent = name;
  const note = document.getElementById('ws-note');
  note.textContent = ws.demo && ws.label && ws.label !== name ? ws.label : ws.demo ? 'Demo workspace' : 'Workspace';
  note.classList.toggle('demo', !!ws.demo);
  const words = name.split(/\s+/).map(w => Array.from(w.replace(/[^\p{L}\p{N}]/gu, ''))[0]).filter(Boolean);
  document.getElementById('ws-avatar').textContent = HUNTER.label ? words.slice(0, 2).join('').toUpperCase() || 'H' : 'H';
  document.title = 'Hunter · ' + name;
}

function setNeedsYou(count) {
  const n = Number(count) || 0;
  document.getElementById('bell-dot').hidden = n === 0;
  document.getElementById('bell').setAttribute('aria-label', n === 0 ? 'Nothing needs you' : plural(n, 'thing needs you', 'things need you'));
}

function markNav(page) {
  Object.keys(PAGE_META).forEach(key => {
    const a = document.getElementById('nav-' + key);
    if (!a) return;
    const on = key === page;
    a.classList.toggle('active', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
}

function showRail(rail) {
  const label = rail ? 'Expand sidebar' : 'Collapse sidebar';
  const collapse = document.getElementById('collapse');
  document.getElementById('shell').classList.toggle('rail', rail);
  collapse.setAttribute('aria-label', label);
  collapse.setAttribute('title', label);
  document.getElementById('collapse-icon').setAttribute('href', rail ? '#i-panel-left-open' : '#i-panel-left');
}

function applyRail() {
  const narrow = !!(window.matchMedia && window.matchMedia(NARROW).matches);
  showRail(narrow || recall(SIDEBAR_KEY) === 'rail');
}

function toggleSidebar() {
  const rail = document.getElementById('shell').classList.contains('rail');
  remember(SIDEBAR_KEY, rail ? 'full' : 'rail');
  if (recall(SIDEBAR_KEY) === null) showRail(!rail);   // not kept here
  else applyRail();
}

// ── The page header ──

let shown = null;   // { where, view }: what is on screen, for redrawing the header alone

function fullscreenButton() {
  const full = HUNTER.host.displayMode === 'fullscreen';
  const b = button({ variant: 'icon', icon: full ? 'minimize-2' : 'maximize-2', label: full ? 'Leave full screen' : 'Open full screen' });
  b.addEventListener('click', () => { setDisplayMode(full ? 'inline' : 'fullscreen'); });
  return b;
}

function renderHeader(where, view) {
  const meta = PAGE_META[where.page];
  document.getElementById('page-tile').setAttribute('data-page', where.page);
  document.getElementById('page-icon').setAttribute('href', '#i-' + meta.icon);
  const title = clear(document.getElementById('title'));
  if (view && view.crumb) append(title, [h('a', { class: 'crumb', href: view.crumb.href, text: view.crumb.label }), icon('chevron-right', 14), h('span', { class: 'crumb-here', text: view.title })]);
  else title.textContent = (view && view.title) || meta.title;
  const prompts = (view && view.prompts) || [];
  append(clear(document.getElementById('page-actions')), [(view && view.actions) || [], canFullscreen() ? fullscreenButton() : null, prompts.length ? askClaudeButton(prompts) : null]);
  const bar = clear(document.getElementById('page-bar'));
  if (view && view.bar) bar.appendChild(view.bar);
}

function onDisplayChanged() { if (shown) renderHeader(shown.where, shown.view); }

// ── The router ──

// Screen readers hear the new page's title and nothing else: a small hidden status line, not the page body.
function announce(title) {
  const line = document.getElementById('route-status');
  if (line.textContent !== title) line.textContent = title;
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
  return emptyState({ mark: true, cls: 'page-empty', body: SIGNED_OUT_WORDS,
    title: usedUp ? 'This sign-in link was used already or has expired' : 'This tab is not signed in' });
}

// Its own look: a card over the dotted canvas, Hunter's mark with an amber dot (here but not connected), one way on.
function unreachableView() {
  return h('div', { class: 'empty page-empty unreachable' },
    h('div', { class: 'unreachable-card' },
      h('span', { class: 'unreachable-mark' }, brandMark(20), h('span', { class: 'unreachable-dot', 'aria-hidden': 'true' })),
      h('h2', { class: 'unreachable-title', text: UNREACHABLE_TITLE }),
      h('p', { class: 'unreachable-body', text: UNREACHABLE_WORDS }),
      HUNTER.hostSaid ? h('p', { class: 'unreachable-said', text: 'What the app answered: ' + HUNTER.hostSaid }) : null,
      button({ variant: 'primary', label: 'Try again', onclick: () => route() }),
      button({ variant: 'secondary', icon: 'message-circle', label: 'Ask Claude to open it in the browser pane', onclick: () => askClaude(BROWSER_ASK) })));
}

function errorView(err) {
  if (err instanceof SignedOut) return { body: signedOutView(), surface: 'app' };
  if (err instanceof Unreachable) return { body: unreachableView(), surface: 'app' };
  return { surface: 'sunken', body: h('div', { class: 'page-pad' },
    errorCallout((err && err.message) || String(err), button({ variant: 'ghost', size: 'xs', label: 'Try again', onclick: () => route() }))) };
}

let renders = 0;
async function route() {
  const where = parseHash();
  const mine = ++renders;
  closePopover();
  markNav(where.page);
  const root = document.getElementById('page');
  const progress = document.getElementById('progress');
  const again = !!(shown && shown.where.page === where.page && root.firstChild);
  // Another page or tab opens at its top; the same one read again (a search, a change) keeps the owner's place.
  const moved = !(shown && shown.where.page === where.page && shown.where.parts.join('/') === where.parts.join('/'));
  if (again) { root.classList.add('dimmed'); progress.hidden = false; }
  const seen = { workspace: null };
  reading = seen;
  let since = 0;
  const slow = again ? null : setTimeout(() => {
    if (mine !== renders) return;
    since = Date.now();
    renderHeader(where, null);
    clear(root).appendChild(skeleton(where.page === 'home' ? 'cards' : 'table'));
  }, 150);
  let view;
  try {
    view = await PAGES[where.page](where.parts);
  } catch (err) {
    view = errorView(err);
  }
  STATE.refocus = '';   // a control the page drew took it; any other is gone
  clearTimeout(slow);
  initialDrawn();
  if (since) { const left = 300 - (Date.now() - since); if (left > 0) await new Promise(r => setTimeout(r, left)); }
  if (mine !== renders) return;
  if (view instanceof Node) view = { body: view };
  progress.hidden = true;
  setWorkspace(seen.workspace);
  shown = { where: where, view: view };
  renderHeader(where, view);
  root.className = 'page-body surface-' + (view.surface || 'sunken');
  clear(root).appendChild(view.body || h('div'));
  if (moved) root.scrollTop = 0;
  if (STATE.spotlight && view.spotlight) spotlight(view.spotlight);
  STATE.spotlight = '';
  announce((view.title) || PAGE_META[where.page].title);
}

// Bring a part of the page into view and mark it for a moment (the bell's Needs you).
function spotlight(el) {
  if (el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  el.classList.add('flash');
  if (el.focus) el.focus({ preventScroll: true });
  setTimeout(() => el.classList.remove('flash'), 1600);
}

function openNeedsYou() {
  STATE.spotlight = 'needs-you';
  go('#home');
}

// ── ⌘K ──

// total: how many companies match the words in all, so the last row can open Accounts searched for them.
function paletteRows(q, companies, total) {
  const words = q.toLowerCase();
  const pages = Object.entries(PAGE_META).filter(([, m]) => !words || m.title.toLowerCase().includes(words))
    .map(([key, m]) => ({ group: 'Pages', label: m.title, icon: m.icon, href: m.href, page: key }));
  const found = (companies || []).slice(0, 8).map(c => ({ group: 'Companies', label: c.name || c.domain || 'A company',
    sub: c.name ? c.domain : null, need: c.need, href: '#accounts/' + Number(c.account_id) }));
  const all = q && found.length ? [{ group: 'Companies', label: 'Search Accounts for “' + q + '”', icon: 'search', search: q,
    sub: plural(total || found.length, 'company', 'companies'), href: '#accounts' }] : [];
  return pages.concat(found, all);
}

// Accounts, searched for the words, with no other filter left over from before.
function searchAccounts(q) {
  Object.assign(STATE, { q: q, fit: '', tier: '', offset: 0 });
  go('#accounts');
}

let palette = null;   // the open ⌘K dialog, so a second ⌘K does not stack another

function openPalette() {
  if (palette && palette.dialog.parentNode) { palette.input.focus(); return; }
  closePopover();
  const input = h('input', { type: 'text', class: 'palette-input', role: 'combobox', 'aria-expanded': 'true', 'aria-controls': 'palette-list', 'aria-autocomplete': 'list',
    placeholder: 'Search pages and companies', 'aria-label': 'Search pages and companies', autocomplete: 'off', maxlength: 100 });
  const list = h('div', { class: 'palette-list', id: 'palette-list', role: 'listbox', 'aria-label': 'Results' });
  let rows = [], active = 0, asked = 0, timer = null, companies = [], total = 0, loading = false, opened = null;
  const pick = r => { opened.close(); if (r.search) searchAccounts(r.search); else go(r.href); };
  const draw = () => {
    clear(list);
    const q = String(input.value || '').trim();
    rows = paletteRows(q, companies, total);
    active = Math.max(0, Math.min(active, rows.length - 1));
    if (!rows.length) {
      input.removeAttribute('aria-activedescendant');
      list.appendChild(h('p', { class: 'palette-none', text: loading ? 'Searching…' : 'No match for “' + q + '”.' }));
      return;
    }
    input.setAttribute('aria-activedescendant', 'palette-opt-' + active);
    let group = '';
    rows.forEach((r, i) => {
      if (r.group !== group) { group = r.group; list.appendChild(h('p', { class: 'palette-group', text: group })); }
      list.appendChild(h('button', { type: 'button', id: 'palette-opt-' + i, role: 'option', tabindex: '-1', class: cls('palette-row', i === active && 'active'), 'aria-selected': i === active ? 'true' : 'false', onclick: () => pick(r) },
        r.page ? h('span', { class: 'nav-tile', 'data-page': r.page }, icon(r.icon, 16)) : r.icon ? h('span', { class: 'palette-glyph' }, icon(r.icon, 16)) : avatar(r.label),
        h('span', { class: 'palette-label', text: r.label }), r.sub ? h('span', { class: 'palette-sub', text: r.sub }) : null,
        h('span', { class: 'grow' }), r.group === 'Companies' && !r.search ? needChip(r.need) : null));
    });
  };
  const search = () => {
    const q = String(input.value || '').trim().slice(0, 100);
    const mine = ++asked;
    if (!q) { companies = []; loading = false; draw(); return; }
    readPage('accounts', { q: q, limit: 8 })
      .then(d => { if (mine === asked) { companies = d.leads || []; total = Number(d.total) || 0; loading = false; active = 0; draw(); } })
      .catch(() => { if (mine === asked) { companies = []; loading = false; draw(); } });
  };
  input.addEventListener('input', () => {
    active = 0;
    companies = [];   // the old query's companies are stale the moment the text changes
    loading = String(input.value || '').trim() !== '';
    draw();
    clearTimeout(timer);
    timer = setTimeout(search, 200);
  });
  input.addEventListener('keydown', event => {
    if (event.key === 'ArrowDown') { event.preventDefault(); active = Math.min(active + 1, rows.length - 1); draw(); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); active = Math.max(active - 1, 0); draw(); }
    else if (event.key === 'Enter' && rows[active]) { event.preventDefault(); pick(rows[active]); }
  });
  opened = openDialog({ bare: true, cls: 'palette', label: 'Search pages and companies', body: [h('div', { class: 'palette-field' }, icon('search', 16), input), list] });
  palette = { dialog: opened.dialog, input: input };
  draw();
  input.focus();
}

// ── Start ──

// Inside Claude a link to a page moves within the view, and any other link asks the host to open it (every outside
// link is target=_blank today; this keeps a plain one from navigating the sandboxed frame).
function onLinkClick(event) {
  const a = event.target && event.target.closest ? event.target.closest('a[href]') : null;
  if (!a || HUNTER.mode !== 'app') return;
  const href = a.getAttribute('href') || '';
  event.preventDefault();   // nothing may move the view's own frame
  if (href.startsWith('#')) go(href);
  else openLink(href);       // the host opens http(s) links only; anything else goes nowhere
}

async function boot() {
  applyHost();
  applyRail();
  const mac = /Mac|iPhone|iPad/.test((navigator && navigator.platform) || '');
  document.getElementById('kbd-mod').textContent = mac ? '⌘' : 'Ctrl';
  document.getElementById('collapse').addEventListener('click', toggleSidebar);
  document.getElementById('open-palette').addEventListener('click', openPalette);
  document.getElementById('bell').addEventListener('click', openNeedsYou);
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && String(event.key).toLowerCase() === 'k') { event.preventDefault(); openPalette(); }
  });
  document.addEventListener('click', onLinkClick);
  if (window.matchMedia) {
    const narrow = window.matchMedia(NARROW);
    if (narrow.addEventListener) narrow.addEventListener('change', applyRail);
  }
  if (HUNTER.mode === 'app') {
    await startBridge();
    const first = await waitForInitial();
    HUNTER.where = first && first.view === 'dashboard' && first.page ? '#' + first.page : '#home';
  } else {
    window.addEventListener('hashchange', route);
    const scheme = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)');
    if (scheme && scheme.addEventListener) scheme.addEventListener('change', applyHost);
  }
  const shown = route();
  // Home sets the bell when it is drawn; opened on any other page, the bell reads Home's count once from the start.
  if (parseHash().page !== 'home') refreshBell();
  return shown;
}

document.addEventListener('DOMContentLoaded', () => { boot(); });
