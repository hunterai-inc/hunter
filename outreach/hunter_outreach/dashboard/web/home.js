// Home: what needs the owner, today's sends, the pipeline, patterns and the top leads by need (visual spec 3.1).
'use strict';

const SENDER_WORDS = { current: ['Running', 'green'], stale: ['Needs starting again', 'amber'], missing: ['Not started', 'grey'] };
const HOME_PROMPTS = ['What needs me today?', 'Check the next companies’ fit.', 'Draft the emails for the companies that fit.', 'How is the plan doing?'];
const FIT_PROMPT = 'Check the next companies’ fit.';

function workspacePills(ws) {
  if (!ws) return null;
  const pills = [{ icon: 'database', label: ws.name || 'Hunter', selected: true }];
  if (ws.demo) pills.push({ dot: 'amber', label: ws.label || 'Demo — invented data' });
  return pillRow(pills);
}

function homeStats(t) {
  const win = t.win_rate;
  const toDeals = [{ label: 'Open Opportunities', icon: 'arrow-right', onclick: () => go('#opportunities') }];
  return h('div', { class: 'home-stats' },
    statCard({ title: 'Pipeline', value: fmt.amount(t.pipeline.value), caption: plural(t.pipeline.count, 'open deal', 'open deals'), menu: toDeals }),
    statCard({ title: 'Win rate', value: fmt.rate(win.rate),
      caption: fmt.num(win.won) + ' won of ' + fmt.num(win.decided) + ' decided' + (win.rate === null || win.rate === undefined ? ' · too few for a rate' : '') }),
    statCard({ title: 'Won', value: fmt.amount(t.won.value), caption: plural(t.won.count, 'deal won', 'deals won') }),
    statCard({ title: 'Overdue deals', value: fmt.num(t.overdue.count), caption: fmt.amount(t.overdue.value) + ' in open deals past their close date',
      tone: t.overdue.count > 0 ? 'amber' : null, menu: toDeals }));
}

// How many things wait for the owner: emails to approve, replies to sort, held emails, and a missing setup step.
function waitingCount(n) {
  return (Number(n.approve) || 0) + (Number(n.replies) || 0) + (n.held || []).reduce((a, x) => a + (Number(x.emails) || 0), 0) + (n.setup ? 1 : 0);
}

function needsYou(n) {
  const rows = [];
  if (n.approve) rows.push({ icon: 'mail-check', label: 'Emails waiting for your approval', count: n.approve, href: '#sequences/outgoing' });
  if (n.replies) rows.push({ icon: 'reply', label: 'Replies to sort, in chat', count: n.replies, href: '#sequences/replies' });
  (n.held || []).forEach(x => rows.push({ icon: 'clock-alert', label: 'Held: ' + x.reason, count: x.emails, href: '#sequences/held' }));
  if (n.setup) rows.push({ icon: 'circle-dashed', label: 'Setup: ' + n.setup.label, count: null, href: '#setup' });
  const body = rows.length
    ? h('div', { class: 'list' }, rows.map(r => h('a', { class: 'list-row', href: r.href }, icon(r.icon, 16), h('span', { class: 'grow', text: r.label }),
      r.count === null ? h('span', { class: 'list-count muted', text: 'to do' }) : h('span', { class: 'list-count num', text: fmt.num(r.count) }),
      icon('chevron-right', 14))))
    : emptyState({ title: 'Nothing waits for you', body: 'Approvals, replies and held emails show up here.' });
  return widgetCard({ cls: 'needs-you', icon: 'inbox', title: 'Needs you', badge: rows.length, flush: true, body: body, footnote: n.next });
}

function todayCard(td) {
  const sending = td.sent !== null && td.sent !== undefined;
  const hasLimit = td.limit !== null && td.limit !== undefined;
  const sender = td.paused ? ['Paused', 'amber'] : (SENDER_WORDS[td.sender] || [fmt.words(td.sender), 'grey']);
  return widgetCard({ cls: 'today', icon: 'calendar-clock', title: 'Today', body: [
    td.paused ? caveat('Sending is paused: ' + td.paused) : null,
    sending
      ? h('div', { class: 'today-bar' }, h('p', { class: 'group-label', text: 'Sent today' }),
        segBar([{ label: 'Sent today', count: td.sent, dot: 'blue' }], hasLimit ? td.limit : td.sent, { title: 'Sent today' }),
        h('p', { class: 'caption num', text: hasLimit ? 'Sent ' + fmt.num(td.sent) + ' of ' + fmt.num(td.limit) + ' allowed today' : 'Sent ' + fmt.num(td.sent) + ' today' }))
      : h('p', { class: 'caption', text: 'Nothing is sent until the sending settings are saved.' }),
    kv([['Daily limit', td.daily_limit === null || td.daily_limit === undefined ? 'not set' : fmt.num(td.daily_limit)], ['Sender', chip(sender[0], sender[1])]]),
  ] });
}

function insightRows(list) {
  return list.map(p => h('div', { class: 'insight' },
    h('div', { class: 'grow' }, h('p', { class: 'insight-name', text: fmt.words(p.dimension) + ' = ' + p.value }),
      h('p', { class: 'caption num', text: fmt.num(p.won) + ' won of ' + fmt.num(p.n) })), labelChip(p.label)));
}

function insightsCard(ins) {
  const any = ins.wins.length || ins.losses.length;
  return widgetCard({ cls: 'insights', icon: 'activity', title: 'Insights',
    body: any ? [ins.wins.length ? [h('p', { class: 'group-label', text: 'Won more often' }), insightRows(ins.wins)] : null,
      ins.losses.length ? [h('p', { class: 'group-label', text: 'Won less often' }), insightRows(ins.losses)] : null]
      : emptyState({ title: 'No clear pattern yet', body: ins.note || 'Patterns appear once enough deals are decided.' }),
    footnote: any ? 'From ' + fmt.num(ins.closed) + ' decided deals. A pattern is a difference in counts, not a cause.' : null });
}

// The quote that goes with the lead's need tier, as the API chose it: a need sign seen, or the words that say the need
// may already be met (labelled so), or none. One line; the whole quote is in the tooltip.
function leadEvidence(r) {
  if (!r.quote) return h('span', { class: 'missing', text: 'No need quote' });
  const met = r.quote_kind === 'met';
  return h('span', { class: 'evidence', title: (met ? 'May already be met: ' : '') + '“' + r.quote + '”' },
    met ? h('span', { class: 'quote-met', text: 'May already be met: ' }) : null, '“' + r.quote + '”');
}

function leadsCard(leads) {
  return widgetCard({ cls: 'top-leads', icon: 'target', title: 'Top leads by need', expand: '#accounts', flush: true,
    body: table([
      { label: 'Company', render: r => companyCell(r.name, r.domain) },
      { label: 'Need', render: r => needChip(r.need) },
      { label: 'Evidence', cls: 'evidence-cell', render: leadEvidence },
    ], leads, { numbers: true, tall: true, onRow: r => go('#accounts/' + r.account_id),
      empty: emptyState({ title: 'No company fits yet', body: 'Claude checks each company’s fit from its own website.',
        action: { label: 'Ask Claude to check fit', icon: 'message-circle', onclick: () => askClaude(FIT_PROMPT) } }) }) });
}

PAGES.home = async function () {
  const d = await readPage('home');
  const n = d.needs_you;
  setNeedsYou(waitingCount(n));
  return {
    prompts: HOME_PROMPTS, surface: 'app', bar: workspacePills(d.workspace),
    body: h('div', { class: 'home' }, homeStats(d.tiles),
      h('div', { class: 'home-widgets' }, needsYou(n), todayCard(d.today), insightsCard(d.insights), leadsCard(d.top_leads)),
      footnote(d.data_note)),
  };
};
