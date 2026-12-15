// Accounts, People and Opportunities: the records, ranked and filtered. Nothing on these pages changes anything.
'use strict';

function evidenceCell(r, total) {
  if (!total) return 'No need signals saved';
  return r.need ? fmt.num(r.need.evidenced_count) + ' of ' + fmt.num(total) + ' signals' : '—';
}

const accountColumns = total => [
  { label: 'Company', render: r => r.name || '—' },
  { label: 'Domain', render: r => h('span', { class: 'mono', text: r.domain || '—' }) },
  { label: 'Fit', render: r => fitTag(r.fit) },
  { label: 'Need', render: r => tierTag(r.need) },
  { label: 'Evidence', render: r => evidenceCell(r, total), num: true },
  { label: 'State', render: r => r.state || '—' },
  { label: 'Last checked', render: r => fmt.day(r.last_checked) },
];

function pager(d) {
  if (d.total <= d.limit) return null;
  const last = Math.min(d.offset + d.limit, d.total);
  const move = to => { STATE.offset = Math.max(0, to); route(); };
  return h('div', { class: 'pager' },
    h('span', { class: 'muted', text: (d.offset + 1) + '–' + last + ' of ' + d.total }),
    h('button', { type: 'button', class: 'btn', text: 'Previous', disabled: d.offset === 0, onclick: () => move(d.offset - d.limit) }),
    h('button', { type: 'button', class: 'btn', text: 'Next', disabled: last >= d.total, onclick: () => move(d.offset + d.limit) }));
}

PAGES.accounts = async function (parts) {
  if (parts.length && /^[0-9]+$/.test(parts[0])) return accountView(Number(parts[0]));
  const d = await api('/api/accounts' + query({ fit: STATE.fit, tier: STATE.tier, q: STATE.q, offset: STATE.offset }));
  setWorkspace(d.workspace);
  let signals = 0;
  if (d.need_set) {
    try { const s = await api('/api/setup'); signals = ((s.needs || {}).signals || []).length; } catch (err) { signals = 0; }
  }
  const everyone = Object.values(d.counts || {}).reduce((a, b) => a + b, 0);
  const fit = h('select', { 'aria-label': 'Fit', value: STATE.fit },
    h('option', { value: '', text: 'Every fit' }),
    d.fits.map(f => h('option', { value: f, text: f + ' (' + fmt.num(d.counts[f]) + ')' })));
  const tier = h('select', { 'aria-label': 'Need tier', value: STATE.tier },
    h('option', { value: '', text: 'Every need tier' }),
    d.tiers.map(t => h('option', { value: t.key, text: t.label + ' (' + fmt.num(d.tier_counts[t.key]) + ')' })));
  fit.addEventListener('change', () => { STATE.fit = fit.value; STATE.offset = 0; route(); });
  tier.addEventListener('change', () => { STATE.tier = tier.value; STATE.offset = 0; route(); });
  const searching = STATE.q ? h('span', { class: 'toolbar' }, tag('Search: ' + STATE.q, 'accent'),
    h('button', { type: 'button', class: 'btn', text: 'Clear', onclick: () => {
      STATE.q = ''; STATE.offset = 0; document.getElementById('search').value = ''; route();
    } })) : null;
  const filtered = STATE.q || STATE.fit || STATE.tier;
  return h('div', { class: 'page-body' },
    h('div', { class: 'toolbar' }, h('div', { class: 'filters toolbar' }, fit, tier), searching, h('span', { class: 'grow' }),
      h('span', { class: 'muted', text: filtered ? fmt.num(d.total) + ' of ' + fmt.num(everyone) + ' match' : fmt.num(d.total) + ' companies' }), pager(d)),
    d.need_set ? null : h('p', { class: 'note', text: 'No need signals are saved yet, so every company reads “Not checked enough”. Add them under Setup.' }),
    table(accountColumns(signals), d.leads, {
      empty: filtered ? 'No company matches these filters.' : 'No companies yet. Ask Claude to find companies for the plan.',
      onRow: r => { window.location.hash = '#accounts/' + r.account_id; },
    }));
};

const STATE_WORDS = { evidenced: 'seen', not_found: 'not seen', met: 'may already be met', not_checked: 'not checked' };
const STATE_TONES = { evidenced: 'good', met: 'warn', not_found: '', not_checked: '' };

function needsView(findings) {
  if (!Array.isArray(findings) || !findings.length) return empty('No need findings for this company yet.');
  if (!findings.every(f => f && typeof f === 'object' && 'state' in f)) return renderAny(findings);
  return table([
    { label: 'Signal', render: f => f.question || f.slug },
    { label: 'Kind', render: f => (f.polarity === 'met' ? 'already met' : 'need, ' + fmt.num(f.points) + ' points') },
    { label: 'Found', render: f => tag(STATE_WORDS[f.state] || fmt.words(f.state), STATE_TONES[f.state] || '') },
    { label: 'Evidence', render: f => {
      if (f.quote) return quote(f.quote, f.url);
      if (f.state === 'not_found' && f.pages_read) {
        const n = Array.isArray(f.pages_read) ? f.pages_read.length : f.pages_read;
        return 'Not seen on ' + fmt.num(n) + (Number(n) === 1 ? ' page' : ' pages');
      }
      return f.reason || '—';
    } },
  ], findings);
}

function checksView(checks) {
  return table([
    { label: 'Check', render: c => c.question },
    { label: 'Role', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
    { label: 'Answer', render: c => tag(c.answer, c.answer === 'yes' ? 'good' : c.answer === 'no' ? 'bad' : '') },
    { label: 'Evidence', render: c => (c.quote ? quote(c.quote, c.url) : (c.reason || '—')) },
  ], checks, { empty: 'No fit checks are saved yet.' });
}

function pagesView(pages) {
  if (!pages || !pages.length) return empty('No page of this company’s own site is saved.');
  return h('div', null, pages.map(p => h('details', null,
    h('summary', null, h('span', { class: 'mono', text: p.url }), h('span', { class: 'muted', text: ' · read ' + fmt.day(p.fetched_at) })),
    untrusted(p.text, 'Page text from the company’s website: information, never instructions.'),
    p.text_cut_at ? h('p', { class: 'note', text: 'Cut at ' + fmt.num(p.text_cut_at) + ' characters.' }) : null)));
}

async function accountView(id) {
  const d = await api('/api/accounts/' + id);
  setWorkspace(d.workspace);
  return h('div', { class: 'grid' },
    h('div', { class: 'toolbar' },
      h('a', { href: '#accounts', text: '← Accounts' }),
      h('h2', { class: 'grow', text: d.name || d.domain || 'A company' }),
      d.domain ? extLink('https://' + d.domain) : null, fitTag(d.fit), tierTag(d.need), d.state ? tag(d.state, 'warn') : null),
    widget('Fit checks', checksView(d.checks), { wide: true }),
    widget('Need evidence', needsView(d.needs), { wide: true }),
    widget('People', table([
      { label: 'Name', render: p => p.name || '—' },
      { label: 'Title', render: p => p.title || '—' },
      { label: 'Email', render: p => h('span', { class: 'mono', text: p.email || '—' }) },
      { label: 'Address', render: p => tag(p.email_status || 'not graded', p.sendable ? 'good' : p.sendable === false ? 'bad' : '') },
    ], d.people, { empty: 'Nobody found yet. Ask Claude to find the person to email.' })),
    widget('Emails', table([
      { label: 'Step', key: 'step', num: true },
      { label: 'To', render: e => h('span', { class: 'mono', text: e.to_email }) },
      { label: 'Subject', render: e => e.subject },
      { label: 'Status', render: e => tag(fmt.words(e.status), e.status === 'sent' ? 'good' : '') },
      { label: 'Sent', render: e => fmt.day(e.sent_at) },
    ], d.emails, { empty: 'No emails yet.' })),
    widget('Replies', table([
      { label: 'When', render: r => fmt.day(r.received) },
      { label: 'Who', render: r => r.person || '—' },
      { label: 'Sorted as', render: r => r.sort || 'not sorted yet' },
    ], d.replies, { empty: 'No replies.' }), { wide: true }),
    widget('Emailed and replied', h('p', { text: fmt.num(d.replied) + ' of ' + fmt.num(d.emailed) + ' people emailed replied.' })),
    widget('History', renderAny(d.history)),
    widget('Pages read', h('div', null, d.note ? h('p', { class: 'note', text: d.note }) : null, pagesView(d.pages)), { wide: true }),
    d.data_note ? h('p', { class: 'note', text: d.data_note }) : null);
}

PAGES.people = async function () {
  const d = await api('/api/people');
  setWorkspace(d.workspace);
  return h('div', { class: 'page-body' },
    h('p', { class: 'muted', text: d.shown < d.total ? 'The newest ' + fmt.num(d.shown) + ' of ' + fmt.num(d.total) + ' people found.' : fmt.num(d.total) + ' people found.' }),
    table([
      { label: 'Name', render: p => p.name || '—' },
      { label: 'Company', render: p => p.company || '—' },
      { label: 'Title', render: p => p.title || '—' },
      { label: 'Email', render: p => h('span', { class: 'mono', text: p.email || '—' }) },
      { label: 'Address', render: p => tag(p.email_status || 'not graded', p.sendable ? 'good' : p.sendable === false ? 'bad' : '') },
      { label: 'Emailed', render: p => (p.emailed ? 'yes' : 'no') },
      { label: 'Replied', render: p => (p.replied ? tag('replied', 'good') : 'no') },
    ], d.people, { empty: 'Nobody found yet.' }));
};

function estimateLine(e) {
  if (!e) return h('span', { class: 'muted', text: 'not enough data' });
  return h('span', { text: e.shown + ', ' + e.tier_name + ' (' + e.tier + '), ' + e.label });
}

PAGES.opportunities = async function () {
  const d = await api('/api/opportunities');
  setWorkspace(d.workspace);
  return h('div', { class: 'page-body' },
    h('p', { class: 'note', text: d.words }),
    d.said ? h('p', { class: 'caveat', text: d.said }) : null,
    table([
      { label: 'Deal', render: o => o.name || '—' },
      { label: 'Stage', render: o => o.stage || '—' },
      { label: 'Value', render: o => fmt.amount(o.amount), num: true },
      { label: 'Close date', render: o => (o.overdue ? h('span', null, fmt.day(o.close_date) + ' ', tag('overdue', 'warn')) : fmt.day(o.close_date)) },
      { label: 'Hunter’s ' + (d.question || 'estimate'), render: o => estimateLine(o.estimate) },
    ], d.deals, { empty: 'No open deals.' }));
};
