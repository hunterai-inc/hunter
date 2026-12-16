// Accounts, one account, People and Opportunities (visual spec 3.4–3.7). Nothing on these pages changes anything.
'use strict';

const ACCOUNT_PROMPTS = ['Find 10 more companies for the plan.', 'Check the next companies’ fit.'];
const FIND_PROMPT = 'Find 10 more companies for the plan.';
const COLUMNS_KEY = 'hunter.columns.accounts';
const FIT_VIEWS = [['', 'All'], ['fits', 'Fits'], ['unclear', 'Unclear'], ['does not fit', 'Does not fit'], ['not checked', 'Not checked']];
const OPTIONAL_COLUMNS = [['domain', 'Domain'], ['signs', 'Need signals'], ['must', 'Must-haves'], ['nice', 'Nice-to-haves'], ['state', 'State'], ['checked', 'Last checked']];
const NARROW_TABLE = '(max-width: 900px)';

// Need signals seen out of the need signals saved. A sign that the need may already be met is never in that count: it
// is said apart. A company nobody read for need says so, never "0 seen".
function evidenceCell(r, total) {
  if (!total) return 'No need signals saved';
  if (!r.need) return null;
  if (r.need.tier === 'unchecked') return 'Not checked';
  return fmt.num(r.need.evidenced_count) + ' of ' + fmt.num(total) + ' seen' + (r.need.met ? ' · may already be met' : '');
}

// The columns the owner hid; until they choose, a narrow view starts without Domain so Need fits beside the name.
function hiddenColumns() {
  const kept = recall(COLUMNS_KEY);
  if (kept === null) return new Set(window.matchMedia && window.matchMedia(NARROW_TABLE).matches ? ['domain'] : []);
  try { return new Set(JSON.parse(kept || '[]')); } catch (e) { return new Set(); }
}

function accountColumns(total, hidden) {
  return [
    { key: 'company', label: 'Company', render: r => companyCell(r.name, null) },
    { key: 'domain', label: 'Domain', render: r => (r.domain ? h('span', { class: 'domain-cell' }, h('span', { text: r.domain }), siteLink(r.domain)) : null) },
    { key: 'fit', label: 'Fit', render: r => fitChip(r.fit) },
    { key: 'need', label: 'Need', render: r => needChip(r.need) },
    { key: 'signs', label: 'Need signals', render: r => evidenceCell(r, total) },
    { key: 'must', label: 'Must-haves', render: r => r.must_met, num: true },
    { key: 'nice', label: 'Nice-to-haves', render: r => r.nice_met, num: true },
    { key: 'state', label: 'State', render: r => (r.state ? sentence(fmt.words(r.state)) : null) },
    { key: 'checked', label: 'Last checked', render: r => fmt.day(r.last_checked) },
  ].filter(c => !hidden.has(c.key));
}

// "1–50 of 120" with Previous and Next. move(to) reads that page; by default Accounts' (STATE.offset, read again).
function pager(d, moveTo) {
  if (d.total <= d.limit) return null;
  const last = Math.min(d.offset + d.limit, d.total);
  const move = to => { if (moveTo) moveTo(Math.max(0, to)); else { STATE.offset = Math.max(0, to); route(); } };
  return h('span', { class: 'pager' }, h('span', { class: 'bar-note num', text: fmt.num(d.offset + 1) + '–' + fmt.num(last) + ' of ' + fmt.num(d.total) }),
    button({ variant: 'icon', icon: 'chevron-left', label: 'Previous page', disabled: d.offset === 0, onclick: () => move(d.offset - d.limit) }),
    button({ variant: 'icon', icon: 'chevron-right', label: 'Next page', disabled: last >= d.total, onclick: () => move(d.offset + d.limit) }));
}

// Under the filters: with no need signals saved, a note that says so; with them, one thin bar of the need tiers of the
// companies in view, each part named in its tooltip (the Need filter picks a tier).
function needStrip(d) {
  if (!d.need_set) {
    return h('div', { class: 'need-strip' }, caveat('No need signals are saved yet, so every company reads “' + TIER_LABELS.unchecked + '”.',
      h('a', { class: 'btn ghost xs', href: '#setup/needs' }, h('span', { class: 'btn-label', text: 'Open Setup' }), icon('arrow-right', 14))));
  }
  const counts = d.tier_counts || {};
  const inView = TIER_ORDER.reduce((a, t) => a + (counts[t] || 0), 0);
  const items = TIER_ORDER.map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t] || 0, dot: TIER_DOTS[t] }));
  return h('div', { class: 'need-bar' }, segBar(items, inView, { title: 'Need tiers of the companies in view' }));
}

// After a change that reads the page again, focus goes back to the control the owner used (STATE.refocus names it).
function keepFocus(el, key) {
  if (el && STATE.refocus === key) { STATE.refocus = ''; setTimeout(() => el.focus(), 0); }
  return el;
}

// The Columns menu: each column a checkbox item. Toggling one draws the table again here, with no new read, and the
// menu stays open with focus on the item, so several columns can be hidden in one go.
function columnsMenu(anchor, hidden, redraw) {
  openMenu(anchor, OPTIONAL_COLUMNS.map(([key, label]) => ({ label: label, checked: !hidden.has(key), onclick: on => {
    if (on) hidden.delete(key); else hidden.add(key);
    remember(COLUMNS_KEY, JSON.stringify(Array.from(hidden)));
    redraw();
  } })));
}

PAGES.accounts = async function (parts) {
  if (parts.length && /^[0-9]+$/.test(parts[0])) return accountView(Number(parts[0]), parts[1] || 'evidence');
  const d = await readPage('accounts', { fit: STATE.fit, tier: STATE.tier, q: STATE.q, offset: STATE.offset });
  const refocus = STATE.searching;
  STATE.searching = false;
  const everyone = Object.values(d.counts || {}).reduce((a, b) => a + b, 0);
  const filtered = !!(STATE.q || STATE.fit || STATE.tier);
  const reload = () => { STATE.offset = 0; route(); };
  const hidden = hiddenColumns();
  const holder = h('div', { class: 'table-host' });
  const columns = button({ icon: 'columns-3', label: 'Columns', size: 'sm' });
  columns.setAttribute('aria-haspopup', 'menu');
  const need = menuButton({ label: 'Need', value: STATE.tier,
    options: [{ key: '', label: 'Every need tier' }].concat(TIER_ORDER.map(t => ({ key: t, label: TIER_LABELS[t], count: (d.tier_counts || {})[t] || 0 }))),
    onPick: key => { STATE.tier = key; STATE.refocus = 'need'; reload(); } });
  keepFocus(need.classList.contains('split-chip') ? need.firstChild : need, 'need');
  // One row of controls, as the reference has it: search, the fit views (a menu in a narrow view), Need and Columns.
  const fitItems = FIT_VIEWS.map(([key, label]) => ({ key: key, label: label, count: key ? (d.counts || {})[key] || 0 : everyone }));
  const fitButtons = chipGroup(fitItems, STATE.fit, key => { STATE.fit = key; STATE.refocus = 'fit:' + key; reload(); });
  fitButtons.forEach((b, i) => keepFocus(b, 'fit:' + fitItems[i].key));
  const fitChips = h('span', { class: 'chip-set wide-only', role: 'group', 'aria-label': 'Fit' }, fitButtons);
  const fitMenu = h('span', { class: 'narrow-only' }, menuButton({ label: 'Fit', value: STATE.fit, options: fitItems.filter(x => x.key),
    onPick: key => { STATE.fit = key; reload(); } }));
  const bar = h('div', null,
    filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search companies', value: STATE.q, refocus: refocus,
      onSearch: v => { STATE.q = v; STATE.searching = true; reload(); } }), fitChips, fitMenu, need, columns],
    right: [pager(d)] }),
    needStrip(d));
  const clearAll = () => { Object.assign(STATE, { q: '', fit: '', tier: '', offset: 0 }); route(); };
  const draw = () => clear(holder).appendChild(table(accountColumns(d.need_signals || 0, hidden), d.leads, {
    numbers: true, records: true, sticky: true, total: d.total, offset: d.offset, onRow: r => go('#accounts/' + r.account_id),
    empty: filtered ? emptyState({ title: 'No company matches these filters.', action: { label: 'Clear filters', icon: 'x', onclick: clearAll } })
      : emptyState({ title: 'No companies yet', body: 'Ask Claude to find companies for the plan.', action: { label: 'Ask Claude to find companies', icon: 'message-circle', onclick: () => askClaude(FIND_PROMPT) } }) }));
  columns.addEventListener('click', () => columnsMenu(columns, hidden, draw));
  draw();
  return { prompts: ACCOUNT_PROMPTS, surface: 'raised', bar: bar, body: holder,
    actions: [button({ icon: 'radar', label: 'Find companies', onclick: () => askClaude(FIND_PROMPT) })] };
};

// ── One account ──

// The company's name goes to the chat in curly quotes: it came from outside Hunter.
function findPersonAsk(name) { return 'Find the person to email at ' + quoted(name) + '.'; }

const ACCOUNT_TABS = [['evidence', 'Evidence'], ['people', 'People'], ['emails', 'Emails'], ['replies', 'Replies'], ['pages', 'Pages read']];
const STATE_WORDS = { evidenced: 'Seen', not_found: 'Not seen', met: 'May already be met', not_checked: 'Not checked' };
const STATE_DOTS = { evidenced: 'green', not_found: 'grey', met: 'amber', not_checked: 'hollow' };
const ANSWER_DOTS = { yes: 'green', no: 'red', unclear: 'amber' };

// "Not seen on N pages": counting only the pages read in full, and saying apart the longer pages read only in part.
function notSeen(f) {
  const read = Array.isArray(f.pages_read) ? f.pages_read.length : Number(f.pages_read) || 0;
  const cut = Array.isArray(f.pages_cut) ? f.pages_cut.length : Number(f.pages_cut) || 0;
  return 'Not seen on ' + plural(read - cut, 'page', 'pages') + (cut ? ', nor in the part shown of ' + plural(cut, 'longer page', 'longer pages') : '');
}

function needsView(findings) {
  if (!Array.isArray(findings) || !findings.length) return emptyState({ title: 'No need signals are saved yet.' });
  return table([
    { label: 'Signal', primary: true, render: f => f.question || f.slug },
    { label: 'Kind', cls: 'nw', render: f => (f.polarity === 'met' ? 'Already met' : 'Need sign · ' + plural(f.points, 'point', 'points')) },
    { label: 'Found', cls: 'nw', render: f => chip(STATE_WORDS[f.state] || sentence(fmt.words(f.state)), STATE_DOTS[f.state] || 'grey') },
    { label: 'Evidence', render: f => {
      if (f.quote) return quote(f.quote, f.url, { met: f.state === 'met' });
      if (f.state === 'not_found' && f.pages_read) return notSeen(f);
      return f.reason || null;
    } },
  ], findings, { tall: true });
}

function checksView(checks) {
  return table([
    { label: 'Check', primary: true, render: c => c.question },
    { label: 'Role', cls: 'nw', render: c => (c.role === 'must' ? 'Must-have' : 'Nice-to-have') },
    { label: 'Answer', cls: 'nw', render: c => chip(sentence(c.answer || 'not answered'), ANSWER_DOTS[c.answer] || 'hollow') },
    { label: 'Evidence', render: c => (c.quote ? quote(c.quote, c.url) : (c.reason || null)) },
  ], checks, { tall: true, empty: 'No fit checks are saved yet.' });
}

function addressChip(p) { return chip(p.email_status ? sentence(fmt.words(p.email_status)) : 'Not checked', p.sendable ? 'green' : p.sendable === false ? 'red' : 'hollow'); }

function pagesView(pages) {
  if (!pages || !pages.length) return emptyState({ title: 'No page of this company’s own site is saved.' });
  return h('div', { class: 'list' }, pages.map(p => {
    const body = h('div', { class: 'page-text' }, untrusted(p.text, 'Text read from the company’s website'),
      p.text_cut_at ? footnote('Cut at ' + fmt.num(p.text_cut_at) + ' characters.') : null);
    body.hidden = true;
    const head = h('button', { type: 'button', class: 'list-row accordion', 'aria-expanded': 'false' }, icon('chevron-right', 14),
      h('span', { class: 'grow page-url', text: p.url }), h('span', { class: 'muted', text: 'Read ' + fmt.day(p.fetched_at) }));
    head.addEventListener('click', () => {
      body.hidden = !body.hidden;
      head.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
      head.classList.toggle('open', !body.hidden);
    });
    return h('div', null, head, body);
  }));
}

const ACCOUNT_TAB_VIEWS = {
  evidence: d => [widgetCard({ icon: 'file-search', title: 'Need evidence', flush: true, body: needsView(d.needs) }),
    widgetCard({ icon: 'list-checks', title: 'Fit checks', flush: true, body: checksView(d.checks) })],
  people: (d, name) => widgetCard({ icon: 'users', title: 'People', flush: true, body: table([
    { label: 'Name', primary: true, render: p => p.name },
    { label: 'Title', render: p => p.title },
    { label: 'Email', render: p => p.email },
    { label: 'Address', render: addressChip },
  ], d.people, { empty: emptyState({ title: 'Nobody found yet', action: { label: 'Ask Claude to find the person', icon: 'message-circle',
    onclick: () => askClaude(findPersonAsk(name)) } }) }) }),
  emails: d => widgetCard({ icon: 'mail', title: 'Emails', flush: true, body: table([
    { label: 'Step', key: 'step', num: true },
    { label: 'To', render: e => e.to_email },
    { label: 'Subject', primary: true, render: e => e.subject },
    { label: 'Status', render: e => chip(sentence(fmt.words(e.status)), e.status === 'sent' ? 'blue' : e.status === 'approved' ? 'green' : 'grey') },
    { label: 'Sent', render: e => (e.sent_at ? fmt.day(e.sent_at) : null) },
  ], d.emails, { empty: 'No emails yet.' }) }),
  replies: d => widgetCard({ icon: 'reply', title: 'Replies', flush: true, body: table([
    { label: 'When', render: r => fmt.day(r.received) },
    { label: 'Who', primary: true, render: r => r.person },
    { label: 'Sorted as', render: r => (r.sort ? chip(sentence(r.sort), SORT_DOTS[r.sort] || 'grey') : 'Not sorted yet') },
  ], d.replies, { empty: 'No replies.' }) }),
  pages: d => widgetCard({ icon: 'globe', title: 'Pages read', flush: true, body: pagesView(d.pages) }),
};

// What happened, in the owner's words: Hunter's own names for its actions are never shown as they are stored.
const HISTORY_WORDS = { lead_checked: 'Fit checked', find_companies: 'Found by a company search', import_list: 'Added from your list',
  find_person: 'Person found', save_drafts: 'Emails drafted', approve_emails: 'Emails approved', email_sent: 'Email sent',
  sort_reply: 'Reply sorted', reply_sorted: 'Reply sorted', mark_fit: 'Fit marked', record_checks: 'Fit checked',
  needs_checked: 'Need checked', check_needs: 'Need checked', outreach_reply: 'Reply received' };
const ACTOR_WORDS = { you: 'you', claude: 'Claude', 'dashboard (in Claude)': 'the dashboard', dashboard: 'the dashboard' };

function historyWords(x) {
  const what = HISTORY_WORDS[x.type] || HISTORY_WORDS[x.action] || sentence(fmt.words(x.action || x.type));
  const who = x.actor ? ACTOR_WORDS[x.actor] || x.actor : '';
  return what + (who ? ' · by ' + who : '');
}

function timeline(items) {
  if (!items || !items.length) return emptyState({ title: 'Nothing has happened here yet.' });
  return h('ol', { class: 'timeline' }, items.slice().reverse().map(x => h('li', null, dot('grey'),
    h('div', null, h('p', { class: 'caption', text: fmt.day(x.ts) }), h('p', { class: 'timeline-event', text: historyWords(x) })))));
}

function accountRail(d) {
  const total = Number(d.need_signals) || 0;   // the API's count of need signs saved: a met sign is never in it
  const seen = (d.need && d.need.evidenced_count) || 0;
  return h('aside', { class: 'account-rail' },
    widgetCard({ title: 'Details', body: kv([['Domain', d.domain], ['Fit', fitChip(d.fit)], ['Need tier', needChip(d.need)],
      ['Need signals', total ? fmt.num(seen) + ' of ' + fmt.num(total) + ' seen' : 'No need signals saved'],
      ['Must-haves', d.must_met], ['Nice-to-haves', d.nice_met], ['People emailed', fmt.num(d.emailed)],
      ['Replied', fmt.num(d.replied) + ' of ' + fmt.num(d.emailed) + ' emailed'], ['Last checked', d.last_checked ? fmt.day(d.last_checked) : null]]) }),
    widgetCard({ icon: 'history', title: 'History', body: timeline(d.history) }));
}

async function accountView(id, tab) {
  const d = await readPage('account', { id: id });
  const name = d.name || d.domain || 'A company';
  const which = ACCOUNT_TABS.some(([k]) => k === tab) ? tab : 'evidence';
  const counts = { people: (d.people || []).length, emails: (d.emails || []).length, replies: (d.replies || []).length, pages: (d.pages || []).length };
  const band = h('div', { class: 'account-band' }, avatar(name, { size: 36 }),
    h('div', { class: 'cell-two grow' }, h('span', { class: 'account-name', text: name }), d.domain ? h('span', { class: 'sub', text: d.domain }) : null),
    fitChip(d.fit), needChip(d.need), d.state ? chip(sentence(fmt.words(d.state)), 'amber') : null);
  const tabs = underlineTabs('Company', ACCOUNT_TABS.map(([k, label]) => ({ label: label, href: '#accounts/' + id + '/' + k, active: k === which,
    count: k === 'evidence' ? undefined : counts[k] })));
  const site = d.domain ? siteLink(d.domain) : null;
  const actions = site ? [h('a', { class: 'btn secondary', href: site.getAttribute('href'), target: '_blank', rel: 'noopener noreferrer', title: 'Open site' },
    icon('arrow-up-right', 16), h('span', { class: 'btn-label', text: 'Open site' }))] : [];
  return { title: name, crumb: { label: 'Accounts', href: '#accounts' }, actions: actions, surface: 'sunken',
    prompts: [findPersonAsk(name), 'Check the fit of ' + quoted(name) + ' again.'],
    bar: h('div', null, band, tabs),
    body: h('div', { class: 'account-layout' }, h('div', { class: 'account-main' }, ACCOUNT_TAB_VIEWS[which](d, name)), accountRail(d),
      h('div', { class: 'account-foot' }, footnote('Quotes are copied word for word from the company’s own website.'))) };
}

// ── People ──

// A person's row opens their company: its page when Hunter knows which account it is, else Accounts searched for it.
function openCompany(accountId, company) {
  if (accountId !== null && accountId !== undefined && accountId !== '') { go('#accounts/' + Number(accountId)); return; }
  if (company) searchAccounts(String(company).slice(0, 100));
}

const PEOPLE_COLUMNS = [
  { label: 'Name', render: p => h('span', { class: 'name-cell' }, avatar(p.name, { round: true }), h('span', { class: 'name', text: p.name || '—' })) },
  { label: 'Company', render: p => p.company },
  { label: 'Title', render: p => p.title },
  { label: 'Email', render: p => p.email },
  { label: 'Address', render: addressChip },
  { label: 'Emailed', render: p => (p.emailed ? 'Yes' : h('span', { class: 'missing', text: 'No' })) },
  { label: 'Replied', render: p => (p.replied ? chip('Replied', 'green') : h('span', { class: 'missing', text: 'No' })) },
];
const PEOPLE = { q: '', filter: '', offset: 0, limit: 50 };   // asked of Hunter: it searches, filters and pages every person

PAGES.people = async function () {
  let d = await readPage('people', PEOPLE);
  const holder = h('div', { class: 'table-host' });
  const scopeNote = h('span', { class: 'pager-slot' });
  const n = d.counts || {};   // over everyone, counted by Hunter
  const draw = () => {
    const rows = d.people || [];
    const filtered = !!(PEOPLE.q || PEOPLE.filter);
    const page = { total: Number(d.total) || 0, offset: Number(d.offset) || 0, limit: Number(d.limit) || PEOPLE.limit };
    clear(scopeNote);
    if (page.total > page.limit) append(scopeNote, pager(page, to => { PEOPLE.offset = to; readPage('people', PEOPLE).then(x => { d = x; draw(); }).catch(failed); }));
    else if (d.shown !== undefined && d.shown < d.total) scopeNote.appendChild(h('span', { class: 'bar-note num', text: 'The newest ' + fmt.num(d.shown) + ' of ' + fmt.num(d.total) + ' people' }));
    clear(holder).appendChild(table(PEOPLE_COLUMNS, rows, { numbers: true, records: true, sticky: true, offset: d.offset || 0,
      onRow: rows.some(p => p.account_id || p.company) ? p => openCompany(p.account_id, p.company) : null,
      empty: filtered ? emptyState({ title: 'Nobody matches.' }) : emptyState({ title: 'Nobody found yet', body: 'Claude finds the person to email at each company that fits.',
        action: { label: 'Ask Claude to find people', icon: 'message-circle', onclick: () => askClaude('Find the person to email at each company that fits.') } }) }));
  };
  const reload = async () => { PEOPLE.offset = 0; d = await readPage('people', PEOPLE); draw(); };
  draw();
  const graded = n.not_graded !== undefined ? n.not_graded : n.ungraded;
  return { prompts: ['Find the person to email at each company that fits.'], surface: 'raised', body: holder,
    bar: filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search people', value: PEOPLE.q, onSearch: v => { PEOPLE.q = v; reload().catch(failed); } }),
      chipGroup([{ key: '', label: 'All', count: n.all }, { key: 'emailed', label: 'Emailed', count: n.emailed },
        { key: 'replied', label: 'Replied', count: n.replied }, { key: 'not_graded', label: 'Address not checked', count: graded }], PEOPLE.filter,
      key => { PEOPLE.filter = key; reload().catch(failed); })],
    right: scopeNote }) };
};

// ── Opportunities ──

// The chance never stands alone: its interval is in `shown`, and its tier and label sit under it in the same cell.
function estimateCell(o) {
  const e = o.estimate;
  if (!e) return h('span', { class: 'missing', text: 'Not enough data' });
  return h('div', { class: 'cell-two' }, h('span', { class: 'strong', text: e.shown }), h('span', { class: 'sub', text: e.tier_name + ' (' + e.tier + ') · ' + e.label }));
}

PAGES.opportunities = async function () {
  const d = await readPage('opportunities');
  const deals = d.deals || [];
  const open = Number(d.open) || 0, overdue = Number(d.overdue) || 0;   // counted by Hunter, not from the rows here
  let only = '';
  const holder = h('div', { class: 'table-host' });
  // The estimate column only once Hunter has an estimate for some deal: the note above says why there is none.
  const estimates = deals.some(o => o.estimate);
  const draw = () => clear(holder).appendChild(table([
    { label: 'Deal', primary: true, render: o => o.name },
    { label: 'Stage', render: o => o.stage },
    { label: ownerCurrency() ? 'Value' : 'Value (as imported)', num: true, render: o => fmt.money(o.amount) },
    { label: 'Close date', render: o => (o.overdue ? h('span', { class: 'name-cell' }, h('span', { text: fmt.day(o.close_date) }), chip('Overdue', 'amber')) : fmt.day(o.close_date)) },
    estimates ? { label: 'Hunter’s ' + (d.question || 'estimate'), render: estimateCell } : null,
  ].filter(Boolean), deals.filter(o => !only || o.overdue), { records: true, numbers: true, tall: true,
    onRow: deals.some(o => o.account_id || o.company) ? o => openCompany(o.account_id, o.company) : null,
    empty: emptyState({ title: only ? 'No open deal is past its close date.' : 'No open deals.' }) }));
  draw();
  return { prompts: ['Which open deals need attention?'], surface: 'sunken',
    bar: filterBar({ left: chipGroup([{ key: '', label: 'All', count: open }, { key: 'overdue', label: 'Overdue', count: overdue }], '', k => { only = k; draw(); }) }),
    body: h('div', { class: 'opps' },
      h('div', { class: 'opps-band' }, statCard({ title: 'Open deals', value: fmt.num(open), caption: 'deals not won or lost yet' }),
        statCard({ title: 'Overdue', value: fmt.num(overdue) + ' of ' + fmt.num(open), caption: 'open deals past their close date', tone: overdue ? 'amber' : null })),
      h('div', { class: 'opps-notes' }, d.said ? caveat(d.said) : null, footnote(d.words)), holder) };
};
