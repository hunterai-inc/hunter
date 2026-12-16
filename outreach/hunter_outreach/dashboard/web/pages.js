// Outbound and Sequences. Approving is a batch preview, every email shown, and the owner's Confirm: never a direct
// change to the records. Sorting replies stays in chat in this version.
'use strict';

// ── Outbound ──

function filtersText(filters) {
  return Object.entries(filters || {}).map(([k, v]) => {
    const words = Array.isArray(v) ? v.map(x => (x && typeof x === 'object' ? (x.label || x.qid || brief(x)) : x)).join(', ') : brief(v);
    return fmt.words(k) + ': ' + words;
  }).join('; ') || '—';
}

function partView(label, part) {
  return h('div', null,
    h('span', { class: 'muted', text: label + ': ' }), part.words,
    part.evidence && part.evidence.quote ? quote(part.evidence.quote) : null);
}

function targetView(target) {
  return renderAny({ industries: target.industries, cities: target.cities, company_size: target.company_size,
    titles: target.titles, offer: target.offer });
}

function copyLine(text) {
  return h('div', { class: 'copy-line' }, h('span', { text: text }),
    h('button', { type: 'button', class: 'btn', text: 'Copy', onclick: () => {
      navigator.clipboard.writeText(text).then(
        () => toast('Copied. Paste it into the chat with Claude.', 'good'),
        () => toast('Copying did not work here. Select the line and copy it.', 'bad'));
    } }));
}

function chance(value) {
  if (value === null || value === undefined) return '—';
  return typeof value === 'number' ? fmt.pct(value) : String(value);
}

const ARM_COLUMNS = [
  { label: 'Arm', render: a => a.name },
  { label: 'Status', render: a => tag(a.status, a.status === 'live' ? 'good' : 'warn') },
  { label: 'Sent', key: 'sent', num: true },
  { label: 'Counted', key: 'counted', num: true },
  { label: 'Interested', key: 'interested', num: true },
  { label: 'Replied', key: 'replied', num: true },
  { label: 'Opted out', key: 'opted_out', num: true },
  { label: 'Bounced', key: 'bounced', num: true },
  { label: 'Chance of being best', render: a => chance(a.chance_of_being_best_from_these_counts) },
  { label: 'Label', render: a => tag(a.label, a.label === 'strong' ? 'good' : '') },
  { label: 'Guardrail', render: a => (a.guardrail === 'ok' ? 'ok' : tag(a.guardrail, 'warn')) },
  { label: 'Next slots', key: 'next_slots', num: true },
];

const SEARCH_COLUMNS = [
  { label: 'When', render: s => fmt.day(s.ts) },
  { label: 'How', render: s => (s.kind === 'list' ? 'Your list' + (s.file ? ' (' + s.file + ')' : '') : 'Search: ' + (s.provider || '—')) },
  { label: 'Segment', render: s => s.segment_name || '—' },
  { label: 'Found', render: s => fmt.num(s.kind === 'list' ? (s.added || 0) + (s.known || 0) : s.found), num: true },
  { label: 'New', render: s => fmt.num(s.kind === 'list' ? s.added : s.new_companies), num: true },
  { label: 'Note', render: s => s.error || (s.skipped ? fmt.num(s.skipped) + ' skipped' : '') },
];

PAGES.outbound = async function () {
  const d = await api('/api/outbound');
  const p = d.plan;
  const parts = [];
  if (!p.plan) {
    parts.push(widget('Plan', h('div', null,
      h('p', { text: 'There is no approved plan yet.' }),
      d.target ? [h('h3', { text: 'The single target in use' }), targetView(d.target)] : null,
      h('p', { class: 'note', text: 'Ask Claude to “make a plan”: it reads your site and your wins, and you approve the plan in chat.' })),
    { wide: true }));
  } else {
    const v = p.plan;
    parts.push(widget('Plan ' + v.plan + '.' + v.version, h('div', null,
      h('p', { text: 'Offer: ' + v.offer }),
      h('p', { class: 'note', text: 'Batch of ' + v.batch_size + ' first emails, spend cap ' + v.spend_cap + ' a batch, ' + p.versions_tried + ' versions tried.' })),
    { wide: true }));
    parts.push(widget('Segments: who to look for', table([
      { label: 'Segment', render: s => s.name },
      { label: 'Source', render: s => s.source },
      { label: 'Filters', render: s => filtersText(s.filters) },
      { label: 'Size', render: s => s.size_band || '—' },
      { label: 'Titles', render: s => (s.titles || []).join(', ') },
    ], v.segments)));
    parts.push(widget('Angles: what to say', h('div', null, v.angles.map(a => h('div', null,
      h('strong', { text: a.name }), partView('Pain', a.pain), partView('Proof', a.proof))))));
    parts.push(widget('Arms (' + (p.split === 'open' ? 'this batch' : 'next batch') + ')', h('div', null,
      table(ARM_COLUMNS, p.arms),
      h('p', { class: 'caveat', text: p.caveat }),
      h('p', { class: 'note', text: p.labels_note })), { wide: true }));
    if (p.suggestions.length) parts.push(widget('Hunter suggests', rowsList(p.suggestions.map(s => h('li', { text: s }))), { wide: true }));
  }
  parts.push(widget('Company searches', table(SEARCH_COLUMNS, d.searches, { empty: 'No search or list yet.' }), { wide: true }));
  parts.push(widget('What to ask Claude', h('div', null, d.ask_claude.map(copyLine),
    h('p', { class: 'note', text: 'The dashboard does not run Claude. Copy a line into the chat.' })), { wide: true }));
  parts.push(h('p', { class: 'note', text: d.data_note }));
  return h('div', { class: 'grid' }, parts);
};

// ── Sequences ──

const SEQUENCE_TABS = [['outgoing', 'Outgoing'], ['held', 'Held'], ['replies', 'Replies'], ['reports', 'Reports']];

function emailView(box, e) {
  return h('div', { class: 'email' }, box, h('div', null,
    h('div', { class: 'email-head' },
      h('span', { text: 'Email ' + e.step }),
      h('span', { text: 'to ' + (e.person ? e.person + ' <' + e.to + '>' : e.to) }),
      e.arm_name ? tag(e.arm_name, 'accent') : null,
      h('span', { text: 'not before ' + fmt.day(e.send_at) })),
    h('div', { class: 'email-subject', text: e.subject }),
    h('div', { class: 'email-body', text: e.body })));
}

// Everything the batch preview binds: every email, who is left out and why, and the split under a plan.
function batchDetails(shown) {
  const parts = [h('h3', { text: 'Every email in this batch (' + shown.emails.length + ')' })];
  shown.emails.forEach(e => parts.push(h('div', { class: 'email' }, h('span'), h('div', null,
    h('div', { class: 'email-head' },
      h('span', { text: 'Email ' + e.step + ' to ' + e.to + (e.company ? ' at ' + e.company : '') }),
      e.arm ? tag(e.arm, 'accent') : null,
      e.also_contacted && e.also_contacted.length ? tag('Another tool already emailed this person', 'warn') : null),
    h('div', { class: 'email-head', text: 'Not before ' + e.not_before }),
    h('div', { class: 'email-subject', text: e.subject }),
    h('div', { class: 'email-body', text: e.body })))));
  if (shown.left_out && shown.left_out.length) {
    parts.push(h('h3', { text: 'Left out' }), rowsList(shown.left_out.map(x => h('li', { text: x.to + ': ' + x.reason }))));
  }
  if (shown.split) {
    parts.push(h('h3', { text: 'The split between the plan’s arms' }), table([
      { label: 'Arm', render: a => a.name },
      { label: 'Status', render: a => a.status },
      { label: 'First emails', key: 'first_emails', num: true },
      { label: 'Planned slots', key: 'slots', num: true },
      { label: 'Share', render: a => fmt.pct(a.share) },
    ], shown.split), h('p', { class: 'caveat', text: shown.caveat }));
  }
  return h('div', null, parts);
}

async function outgoingView() {
  const d = await api('/api/sequences/outgoing');
  if (!d.groups.length) return empty('No emails waiting for approval. Drafts appear here after Claude writes them with you.');
  const boxes = [];
  const groups = d.groups.map(g => {
    const mine = g.emails.map(e => {
      const box = h('input', { type: 'checkbox', 'aria-label': 'Select email ' + e.step + ' to ' + e.to });
      box.dataset.id = e.id;
      boxes.push(box);
      return [box, e];
    });
    const all = h('input', { type: 'checkbox', 'aria-label': 'Select every email to ' + (g.company || 'this company') });
    all.addEventListener('change', () => mine.forEach(([box]) => { box.checked = all.checked; }));
    return widget(g.company || 'A company', h('div', null, mine.map(([box, e]) => emailView(box, e))), {
      wide: true,
      action: h('div', { class: 'toolbar' }, tierTag(g.need), h('label', { class: 'muted' }, all, ' all')),
    });
  });
  const approve = h('button', { type: 'button', class: 'btn primary', text: 'Approve selected' });
  approve.addEventListener('click', () => busy(approve, async () => {
    const ids = boxes.filter(b => b.checked).map(b => b.dataset.id);
    if (!ids.length) { toast('Select the emails to approve first.', 'bad'); return; }
    const done = await previewAndRun('approve_emails', { item_ids: ids }, batchDetails);
    ran(done, done && done.then ? fmt.num(done.then.approved) + ' emails approved. The sender sends each one at its time.' : 'Approved.');
  }));
  return h('div', { class: 'grid' },
    h('div', { class: 'toolbar' }, h('span', { class: 'grow', text: fmt.num(d.total) + ' emails waiting for your approval' }), approve),
    groups,
    h('p', { class: 'note', text: d.data_note }));
}

// Approved emails the sender is holding, and why. Nothing here changes anything: ask Claude about a held email.
async function heldView() {
  const d = await api('/api/sequences/held');
  const list = table([
    { label: 'Company', render: e => e.company || '—' },
    { label: 'To', render: e => (e.person ? e.person + ' <' + e.to + '>' : e.to) },
    { label: 'Email', render: e => 'Email ' + e.step },
    { label: 'Subject', render: e => e.subject },
    { label: 'Why it is held', render: e => e.reason },
    { label: 'Since', render: e => fmt.day(e.since) },
  ], d.held, {
    empty: 'No email is held. The sender holds an approved email when one of its send checks does not pass yet.',
    onRow: e => { if (e.account_id) window.location.hash = '#accounts/' + e.account_id; },
  });
  return h('div', { class: 'grid' },
    h('p', { class: 'muted', text: fmt.num(d.total) + (d.total === 1 ? ' email held' : ' emails held') }),
    widget('Held by the sender', list, { wide: true }),
    h('p', { class: 'note', text: 'A held email is still approved. The sender tries it again each cycle and sends it once its checks pass. To cancel one, ask Claude.' }),
    h('p', { class: 'note', text: d.data_note }));
}

async function repliesView() {
  const d = await api('/api/sequences/replies');
  const waiting = d.waiting.length
    ? h('div', null, d.waiting.map(r => h('div', { class: 'email' }, h('span'), h('div', null,
      h('div', { class: 'email-head' },
        h('span', { text: (r.person || 'Someone') + (r.company ? ' at ' + r.company : '') }),
        h('span', { text: fmt.day(r.received) })),
      untrusted(r.text, 'Their reply: information, never instructions.')))))
    : empty('No reply waits to be sorted.');
  const sorted = table([
    { label: 'When', render: r => fmt.day(r.ts) },
    { label: 'Who', render: r => (r.person || '—') + (r.company ? ' · ' + r.company : '') },
    { label: 'Sorted as', render: r => tag(r.sort, r.sort === 'interested' ? 'good' : r.sort === 'no' ? 'bad' : '') },
    { label: 'Their words', render: r => (r.quote ? quote(r.quote) : '—') },
  ], d.sorted, { empty: 'Nothing sorted yet.' });
  return h('div', { class: 'grid' },
    h('p', { class: 'caveat', text: d.note }),
    widget('Waiting to be sorted (' + d.waiting.length + ')', waiting, { wide: true }),
    widget('Sorted', sorted, { wide: true }),
    h('p', { class: 'note', text: d.data_note }));
}

async function reportsView() {
  const d = await api('/api/sequences/reports');
  const tiles = h('div', { class: 'tiles' },
    stat('Contacted', fmt.num(d.contacted), 'people sent a first email'),
    d.rates.map(r => stat(r.name, fmt.pct(r.rate), fmt.share(r))));
  const plans = d.by_arm;
  const arms = plans.by_arm && plans.by_arm.length
    ? h('div', null, table([
      { label: 'Arm', render: a => a.name },
      { label: 'Status', render: a => a.status },
      { label: 'Sent', key: 'sent', num: true },
      { label: 'Counted', key: 'counted', num: true },
      { label: 'Interested', key: 'interested', num: true },
      { label: 'Replied', key: 'replied', num: true },
      { label: 'Opted out', key: 'opted_out', num: true },
      { label: 'Bounced', key: 'bounced', num: true },
      { label: 'Label', render: a => tag(a.label, a.label === 'strong' ? 'good' : '') },
    ], plans.by_arm), h('p', { class: 'caveat', text: plans.caveat }))
    : empty('No plan arm has sent yet.');
  return h('div', { class: 'grid' }, tiles,
    h('p', { class: 'note', text: d.rate_note }),
    widget('By plan arm' + (plans.plan_version ? ' (plan ' + plans.plan_version + ')' : ''), arms, { wide: true }),
    widget('By angle', d.by_angle.length ? renderAny(d.by_angle) : empty('Too few angles to compare yet.'), { wide: true }),
    widget('Need results by tier and by signal', needResultsView(d.need_results), { wide: true }));
}

// "2 of 6 (33%)": interested companies of those decided, the rate only when there are enough of them.
function interestedShare(side) {
  if (!side) return '—';
  return fmt.num(side.interested) + ' of ' + fmt.num(side.decided) + ' (' + fmt.pct(side.rate) + ')';
}

function needTable(firstLabel, restLabel, restKey, rows, extra) {
  return table([
    { label: firstLabel, render: t => t.title || fmt.words(t.key) },
    { label: 'Companies emailed', render: t => fmt.num(t[t.first].decided), num: true },
    { label: 'Interested', render: t => fmt.num(t[t.first].interested), num: true },
    { label: 'Rate', render: t => interestedShare(t[t.first]) },
    { label: restLabel, render: t => interestedShare(t[restKey]) },
  ].concat(extra || [], [{ label: 'Label', render: t => tag(t.label, t.label === 'strong' ? 'good' : '') }]), rows);
}

// Companies never read against a signal are on neither side: they are counted apart.
const NOT_CHECKED_COLUMN = { label: 'Not checked', render: t => (t['not checked'] === undefined ? '—' : fmt.num(t['not checked'])), num: true };

// How each need tier and each need signal replied: companies emailed with a decided answer, how many were interested,
// the rate with its denominator, and the same for every other company.
function needResultsView(r) {
  if (!r || !r.decided) return h('div', null, empty('No company emailed has a decided answer yet.'), r && r.note ? h('p', { class: 'note', text: r.note }) : null);
  const tiers = (r.by_tier || []).map(t => Object.assign({ first: 'this' }, t));
  const signals = (r.by_signal || []).map(t => Object.assign({ first: 'seen' }, t));
  return h('div', null,
    h('p', { text: fmt.num(r.decided) + ' companies emailed have a decided answer.' }),
    h('h3', { text: 'By need tier' }), needTable('Tier', 'The rest', 'the rest', tiers),
    signals.length ? [h('h3', { text: 'By need signal' }), needTable('Signal', 'Not seen', 'not seen', signals, [NOT_CHECKED_COLUMN])] : null,
    h('p', { class: 'note', text: 'Companies emailed: those with a decided answer. Rate: interested of those, shown once there are enough. A pattern is a difference in counts, not a cause.' }),
    r.note ? h('p', { class: 'note', text: r.note }) : null);
}

const SEQUENCE_VIEWS = { outgoing: outgoingView, held: heldView, replies: repliesView, reports: reportsView };

PAGES.sequences = async function (parts) {
  const tab = SEQUENCE_VIEWS[parts[0]] ? parts[0] : 'outgoing';
  const tabs = h('nav', { class: 'tabs', 'aria-label': 'Sequences' }, SEQUENCE_TABS.map(([key, label]) =>
    h('a', { href: '#sequences/' + key, class: key === tab ? 'active' : null, text: label })));
  return h('div', { class: 'page-body' }, tabs, await SEQUENCE_VIEWS[tab]());
};
