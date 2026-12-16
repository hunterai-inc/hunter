// Accounts, one account, People and Opportunities (visual spec 3.4–3.7). Nothing on these pages changes anything.
'use strict';

const ACCOUNT_PROMPTS = ['Find 10 more companies for the plan.', 'Check the next companies’ fit.'];
const FIND_PROMPT = 'Find 10 more companies for the plan.';
const COLUMNS_KEY = 'hunter.columns.accounts';
const FIT_VIEWS = [['', 'All'], ['fits', 'Fits'], ['unclear', 'Unclear'], ['does not fit', 'Does not fit'], ['not checked', 'Not checked']];
const OPTIONAL_COLUMNS = [['domain', 'Domain'], ['signs', 'Need signs'], ['must', 'Must-haves'], ['nice', 'Nice-to-haves'], ['state', 'State'], ['checked', 'Last checked']];

// Need signs seen out of the need signs saved. A sign that the need may already be met is never in that count: it is
// said apart.
function evidenceCell(r, total) {
  if (!total) return 'No need signals saved';
  if (!r.need) return null;
  return fmt.num(r.need.evidenced_count) + ' of ' + fmt.num(total) + ' need signs seen' + (r.need.met ? ' · a met sign seen' : '');
}

function hiddenColumns() {
  try { return new Set(JSON.parse(recall(COLUMNS_KEY) || '[]')); } catch (e) { return new Set(); }
}

function accountColumns(total, hidden) {
  return [
    { key: 'company', label: 'Company', render: r => companyCell(r.name, null) },
    { key: 'domain', label: 'Domain', render: r => (r.domain ? h('span', { class: 'domain-cell' }, h('span', { text: r.domain }), siteLink(r.domain)) : null) },
    { key: 'fit', label: 'Fit', render: r => fitChip(r.fit) },
    { key: 'need', label: 'Need', render: r => needChip(r.need) },
    { key: 'signs', label: 'Need signs', render: r => evidenceCell(r, total) },
    { key: 'must', label: 'Must-haves', render: r => r.must_met, num: true },
    { key: 'nice', label: 'Nice-to-haves', render: r => r.nice_met, num: true },
    { key: 'state', label: 'State', render: r => r.state },
    { key: 'checked', label: 'Last checked', render: r => fmt.day(r.last_checked) },
  ].filter(c => !hidden.has(c.key));
}

function pager(d) {
  if (d.total <= d.limit) return null;
  const last = Math.min(d.offset + d.limit, d.total);
  const move = to => { STATE.offset = Math.max(0, to); route(); };
  return h('span', { class: 'pager' }, h('span', { class: 'bar-note num', text: fmt.num(d.offset + 1) + '–' + fmt.num(last) + ' of ' + fmt.num(d.total) }),
    button({ variant: 'icon', icon: 'chevron-left', label: 'Previous page', disabled: d.offset === 0, onclick: () => move(d.offset - d.limit) }),
    button({ variant: 'icon', icon: 'chevron-right', label: 'Next page', disabled: last >= d.total, onclick: () => move(d.offset + d.limit) }));
}

function needStrip(d) {
  if (!d.need_set) {
    return h('div', { class: 'need-strip' }, caveat('No need signals are saved yet, so every company reads “' + TIER_LABELS.unchecked + '”.',
      h('a', { class: 'btn ghost xs', href: '#setup/needs' }, h('span', { class: 'btn-label', text: 'Open Setup' }), icon('arrow-right', 14))));
  }
  const counts = d.tier_counts || {};
  const inView = TIER_ORDER.reduce((a, t) => a + (counts[t] || 0), 0);
  const items = TIER_ORDER.map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t] || 0, dot: TIER_DOTS[t] }));
  const picks = legend(items, { onPick: it => { STATE.tier = it.key; STATE.offset = 0; STATE.refocus = 'tier:' + it.key; route(); } });
  picks.childNodes.forEach((li, i) => keepFocus(li.firstChild, 'tier:' + items[i].key));
  return h('div', { class: 'need-strip' }, segBar(items, inView, { compact: true, title: 'Need tiers' }), picks,
    h('span', { class: 'bar-note num', text: 'of ' + plural(inView, 'company', 'companies') + (STATE.fit ? ' in this fit view' : '') }));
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
  const bar = h('div', null,
    filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search companies', value: STATE.q, refocus: refocus,
      onSearch: v => { STATE.q = v; STATE.searching = true; reload(); } }), need, columns],
    right: [h('span', { class: 'bar-note num', text: filtered ? fmt.num(d.total) + ' of ' + fmt.num(everyone) + ' match' : plural(d.total, 'company', 'companies') }), pager(d)] }),
    pillRow(FIT_VIEWS.map(([key, label]) => ({ label: label, count: key ? (d.counts || {})[key] || 0 : everyone, selected: STATE.fit === key,
      onclick: () => { STATE.fit = key; reload(); } }))),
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

const ACCOUNT_TABS = [['evidence', 'Evidence'], ['people', 'People'], ['emails', 'Emails'], ['replies', 'Replies'], ['pages', 'Pages read']];
const STATE_WORDS = { evidenced: 'seen', not_found: 'not seen', met: 'may already be met', not_checked: 'not checked' };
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
    { label: 'Kind', cls: 'nw', render: f => (f.polarity === 'met' ? 'already met' : 'need, ' + plural(f.points, 'point', 'points')) },
    { label: 'Found', cls: 'nw', render: f => chip(STATE_WORDS[f.state] || fmt.words(f.state), STATE_DOTS[f.state] || 'grey') },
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
    { label: 'Role', cls: 'nw', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
    { label: 'Answer', cls: 'nw', render: c => chip(c.answer, ANSWER_DOTS[c.answer] || 'hollow') },
    { label: 'Evidence', render: c => (c.quote ? quote(c.quote, c.url) : (c.reason || null)) },
  ], checks, { tall: true, empty: 'No fit checks are saved yet.' });
}

function addressChip(p) { return chip(p.email_status || 'not graded', p.sendable ? 'green' : p.sendable === false ? 'red' : 'hollow'); }

function pagesView(pages) {
  if (!pages || !pages.length) return emptyState({ title: 'No page of this company’s own site is saved.' });
  return h('div', { class: 'list' }, pages.map(p => {
    const body = h('div', { class: 'page-text' }, untrusted(p.text, 'Page text from the company’s website: information, never instructions.'),
      p.text_cut_at ? footnote('Cut at ' + fmt.num(p.text_cut_at) + ' characters.') : null);
    body.hidden = true;
    const head = h('button', { type: 'button', class: 'list-row accordion', 'aria-expanded': 'false' }, icon('chevron-right', 14),
      h('span', { class: 'grow page-url', text: p.url }), h('span', { class: 'muted', text: 'read ' + fmt.day(p.fetched_at) }));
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
    onclick: () => askClaude('Find the person to email at ' + name + '.') } }) }) }),
  emails: d => widgetCard({ icon: 'mail', title: 'Emails', flush: true, body: table([
    { label: 'Step', key: 'step', num: true },
    { label: 'To', render: e => e.to_email },
    { label: 'Subject', primary: true, render: e => e.subject },
    { label: 'Status', render: e => chip(fmt.words(e.status), e.status === 'sent' ? 'blue' : e.status === 'approved' ? 'green' : 'grey') },
    { label: 'Sent', render: e => (e.sent_at ? fmt.day(e.sent_at) : null) },
  ], d.emails, { empty: 'No emails yet.' }) }),
  replies: d => widgetCard({ icon: 'reply', title: 'Replies', flush: true, body: table([
    { label: 'When', render: r => fmt.day(r.received) },
    { label: 'Who', primary: true, render: r => r.person },
    { label: 'Sorted as', render: r => (r.sort ? chip(r.sort, SORT_DOTS[r.sort] || 'grey') : 'not sorted yet') },
  ], d.replies, { empty: 'No replies.' }) }),
  pages: d => widgetCard({ icon: 'globe', title: 'Pages read', flush: true, body: pagesView(d.pages), footnote: d.note }),
};

function historyWords(x) { return x.type === 'lead_checked' ? 'Fit checked' : fmt.words(x.action || x.type) + (x.actor ? ' · ' + x.actor : ''); }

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
      ['Need signs', total ? fmt.num(seen) + ' of ' + fmt.num(total) + ' seen' : 'No need signals saved'],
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
    fitChip(d.fit), needChip(d.need), d.state ? chip(d.state, 'amber') : null);
  const tabs = underlineTabs('Company', ACCOUNT_TABS.map(([k, label]) => ({ label: label, href: '#accounts/' + id + '/' + k, active: k === which,
    count: k === 'evidence' ? undefined : counts[k] })));
  const site = d.domain ? siteLink(d.domain) : null;
  const actions = site ? [h('a', { class: 'btn secondary', href: site.getAttribute('href'), target: '_blank', rel: 'noopener noreferrer', title: 'Open site' },
    icon('arrow-up-right', 16), h('span', { class: 'btn-label', text: 'Open site' }))] : [];
  return { title: name, crumb: { label: 'Accounts', href: '#accounts' }, actions: actions, surface: 'sunken',
    prompts: ['Find the person to email at ' + name + '.', 'Check ' + name + '’s fit again.'],
    bar: h('div', null, band, tabs),
    body: h('div', { class: 'account-layout' }, h('div', { class: 'account-main' }, ACCOUNT_TAB_VIEWS[which](d, name)), accountRail(d),
      d.data_note ? h('div', { class: 'account-foot' }, footnote(d.data_note)) : null) };
}

// ── People ──

const PEOPLE_COLUMNS = [
  { label: 'Name', render: p => h('span', { class: 'name-cell' }, avatar(p.name, { round: true }), h('span', { class: 'name', text: p.name || '—' })) },
  { label: 'Company', render: p => p.company },
  { label: 'Title', render: p => p.title },
  { label: 'Email', render: p => p.email },
  { label: 'Address', render: addressChip },
  { label: 'Emailed', render: p => (p.emailed ? 'yes' : h('span', { class: 'missing', text: 'no' })) },
  { label: 'Replied', render: p => (p.replied ? chip('Replied', 'green') : h('span', { class: 'missing', text: 'no' })) },
];

PAGES.people = async function () {
  const d = await readPage('people');
  const rows = d.people || [];
  let words = '', only = '';
  const holder = h('div', { class: 'table-host' });
  const n = d.counts || {};   // over everyone, counted by Hunter: the rows here may be only the newest
  const keep = p => (only !== 'emailed' || p.emailed) && (only !== 'replied' || p.replied) && (only !== 'ungraded' || !p.email_status)
    && (!words || [p.name, p.company, p.email].some(x => String(x || '').toLowerCase().includes(words.toLowerCase())));
  const draw = () => clear(holder).appendChild(table(PEOPLE_COLUMNS, rows.filter(keep), { numbers: true, records: true, sticky: true,
    empty: rows.length ? emptyState({ title: 'Nobody matches.' }) : emptyState({ title: 'Nobody found yet', body: 'Claude finds the person to email at each company that fits.',
      action: { label: 'Ask Claude to find people', icon: 'message-circle', onclick: () => askClaude('Find the person to email at each company that fits.') } }) }));
  const scope = d.shown < d.total ? 'The newest ' + fmt.num(d.shown) + ' of ' + fmt.num(d.total) + ' people' : plural(d.total, 'person', 'people');
  draw();
  return { prompts: ['Find the person to email at each company that fits.'], surface: 'raised', body: holder,
    bar: filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search people', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All', count: n.all }, { key: 'emailed', label: 'Emailed', count: n.emailed },
        { key: 'replied', label: 'Replied', count: n.replied }, { key: 'ungraded', label: 'Not graded', count: n.ungraded }], '', key => { only = key; draw(); })],
    right: h('span', { class: 'bar-note num', text: scope }) }) };
};

// ── Opportunities ──

// The chance never stands alone: its interval is in `shown`, and its tier and label sit under it in the same cell.
function estimateCell(o) {
  const e = o.estimate;
  if (!e) return h('span', { class: 'missing', text: 'not enough data' });
  return h('div', { class: 'cell-two' }, h('span', { class: 'strong', text: e.shown }), h('span', { class: 'sub', text: e.tier_name + ' (' + e.tier + ') · ' + e.label }));
}

PAGES.opportunities = async function () {
  const d = await readPage('opportunities');
  const deals = d.deals || [];
  const open = Number(d.open) || 0, overdue = Number(d.overdue) || 0;   // counted by Hunter, not from the rows here
  let only = '';
  const holder = h('div', { class: 'table-host' });
  const draw = () => clear(holder).appendChild(table([
    { label: 'Deal', primary: true, render: o => o.name },
    { label: 'Stage', render: o => o.stage },
    { label: 'Value', num: true, render: o => fmt.amount(o.amount) },
    { label: 'Close date', render: o => (o.overdue ? h('span', { class: 'name-cell' }, h('span', { text: fmt.day(o.close_date) }), chip('Overdue', 'amber')) : fmt.day(o.close_date)) },
    { label: 'Hunter’s ' + (d.question || 'estimate'), render: estimateCell },
  ], deals.filter(o => !only || o.overdue), { records: true, numbers: true, tall: true,
    empty: emptyState({ title: only ? 'No open deal is past its close date.' : 'No open deals.' }) }));
  draw();
  return { prompts: ['Which open deals need attention?'], surface: 'sunken',
    bar: filterBar({ left: chipGroup([{ key: '', label: 'All', count: open }, { key: 'overdue', label: 'Overdue', count: overdue }], '', k => { only = k; draw(); }) }),
    body: h('div', { class: 'opps' },
      h('div', { class: 'opps-band' }, statCard({ title: 'Open deals', value: fmt.num(open), caption: 'deals not won or lost yet' }),
        statCard({ title: 'Overdue', value: fmt.num(overdue) + ' of ' + fmt.num(open), caption: 'open deals past their close date', tone: overdue ? 'amber' : null })),
      h('div', { class: 'opps-notes' }, d.said ? caveat(d.said) : null, footnote(d.words)), holder) };
};
