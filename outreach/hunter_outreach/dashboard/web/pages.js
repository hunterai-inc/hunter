// Outbound and Sequences. Approving is a batch preview, every email shown, and the owner's Confirm: never a direct
// change to the records. Sorting replies stays in chat in this version.
'use strict';

// ── Outbound (visual spec 3.2) ──

const OUTBOUND_HEADING = 'Who should Hunter look for next?';
const OUTBOUND_PLACEHOLDER = 'Ex. Find 10 more companies like the ones we won, in the cities we already sell to';
const OUTBOUND_HELP = 'Nothing is sent from here. Claude asks before it changes anything.';
const OUTBOUND_INFO = 'Claude finds and checks companies, and drafts with you. You approve every email before it is sent.';
const PLAN_PROMPT = 'Make a plan.';

function filtersText(filters) {
  return Object.entries(filters || {}).map(([k, v]) => {
    const words = Array.isArray(v) ? v.map(x => (x && typeof x === 'object' ? (x.label || x.qid || brief(x)) : x)).join(', ') : brief(v);
    return fmt.words(k) + ': ' + words;
  }).join('; ') || null;
}

function composer(p) {
  const v = p.plan;
  const area = h('textarea', { rows: 3, placeholder: OUTBOUND_PLACEHOLDER, 'aria-label': OUTBOUND_HEADING, maxlength: 2000 });
  const sendIt = h('button', { type: 'button', class: 'send-btn', 'aria-label': 'Send to Claude', title: 'Send to Claude' }, icon('arrow-up', 16));
  const update = () => {
    sendIt.classList.toggle('ready', !!String(area.value || '').trim());
    area.rows = Math.min(6, Math.max(3, String(area.value || '').split('\n').length));
  };
  const submit = () => {
    const words = String(area.value || '').trim();
    if (!words) return;
    askClaude(words).then(ok => { if (ok) { area.value = ''; update(); } });
  };
  area.addEventListener('input', update);
  area.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submit(); } });
  sendIt.addEventListener('click', submit);
  const facts = (iconName, label, body) => {
    const b = h('button', { type: 'button', class: 'composer-chip' }, icon(iconName, 16), h('span', { text: label }), icon('chevron-down', 14));
    b.addEventListener('click', () => popover(b, h('div', { class: 'plain-pop' }, body), { alignLeft: true, label: label }));
    return b;
  };
  const chips = v
    ? [facts('globe', 'Plan ' + v.plan + '.' + v.version, kv([['Offer', v.offer], ['Spend cap a batch', fmt.num(v.spend_cap)], ['Versions tried', fmt.num(p.versions_tried)]])),
      facts('users', 'Batch of ' + fmt.num(v.batch_size) + ' first emails', h('p', { text: 'Each batch is split between the plan’s live arms.' }))]
    : [h('span', { class: 'composer-chip static' }, icon('globe', 16), h('span', { text: 'No plan yet' }))];
  const info = button({ variant: 'icon', icon: 'info', label: OUTBOUND_INFO });
  info.addEventListener('click', () => popover(info, h('p', { class: 'plain-pop', text: OUTBOUND_INFO }), { alignLeft: true }));
  return h('section', { class: 'composer-band' }, h('h2', { text: OUTBOUND_HEADING }),
    h('div', { class: 'composer' }, area, h('div', { class: 'composer-tools' }, chips, info, h('span', { class: 'grow' }), sendIt)),
    h('p', { class: 'composer-help', text: OUTBOUND_HELP }));
}

const ARM_STATUS = { live: ['Live', 'green'], paused: ['Paused', 'amber'] };

function armStatus(s) { const w = ARM_STATUS[s] || [fmt.words(s), 'grey']; return chip(w[0], w[1]); }

function chance(value) {
  if (value === null || value === undefined) return '—';
  return typeof value === 'number' ? fmt.pct(value) : String(value);
}

const ARM_COLUMNS = [
  { label: 'Name', primary: true, cls: 'arm-name', render: a => h('span', { class: 'name-cell' }, icon('split', 16), h('span', { class: 'name', text: a.name, title: a.name })) },
  { label: 'Status', render: a => armStatus(a.status) },
  { label: 'Sent', key: 'sent', num: true },
  { label: 'Counted', key: 'counted', num: true },
  { label: 'Replied', num: true, render: a => h('div', { class: 'cell-two num' }, h('span', { text: fmt.num(a.replied) }), h('span', { class: 'sub', text: 'of ' + fmt.num(a.counted) + ' counted' })) },
  { label: 'Interested', key: 'interested', num: true },
  { label: 'Opted out', key: 'opted_out', num: true },
  { label: 'Bounced', key: 'bounced', num: true },
  { label: 'Chance of being best', render: a => chance(a.chance_of_being_best_from_these_counts) },
  { label: 'Label', render: a => labelChip(a.label) },
  { label: 'Guardrail', render: a => (a.guardrail === 'ok' ? h('span', { class: 'muted', text: 'ok' }) : chip(a.guardrail, 'amber')) },
  { label: 'Next slots', key: 'next_slots', num: true },
];

function armsSection(p) {
  let words = '', status = '';
  const holder = h('div');
  const count = s => p.arms.filter(a => a.status === s).length;
  const draw = () => {
    const shown = p.arms.filter(a => (!status || a.status === status) && (!words || String(a.name).toLowerCase().includes(words.toLowerCase())));
    clear(holder).appendChild(table(ARM_COLUMNS, shown, { tall: true, empty: 'No arm matches.' }));
  };
  const bar = filterBar({
    left: [searchInput({ placeholder: 'Search arms…', label: 'Search arms', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All arms', count: p.arms.length }, { key: 'live', label: 'Live', count: count('live') },
        { key: 'paused', label: 'Paused', count: count('paused') }], '', key => { status = key; draw(); })],
    right: h('span', { class: 'bar-note', text: 'Batch: ' + (p.split === 'open' ? 'this batch' : 'next batch') }) });
  draw();
  return h('div', null, bar, holder);
}

const SEGMENT_COLUMNS = [
  { label: 'Segment', primary: true, render: s => s.name },
  { label: 'Source', render: s => s.source },
  { label: 'Filters', cls: 'seg-wide', render: s => filtersText(s.filters) },
  { label: 'Size', render: s => s.size_band },
  { label: 'Titles', cls: 'seg-wide', render: s => (s.titles || []).join(', ') },
];

function anglePart(label, part) {
  return h('div', { class: 'angle-part' }, h('span', { class: 'angle-label', text: label }),
    h('div', null, h('p', { class: 'angle-words', text: part.words }), part.evidence && part.evidence.quote ? quote(part.evidence.quote) : null));
}

function anglesView(angles) {
  return h('div', { class: 'angles' }, angles.map(a => h('div', { class: 'angle' }, h('p', { class: 'angle-name', text: a.name }),
    anglePart('Pain', a.pain), anglePart('Proof', a.proof))));
}

const SEARCH_COLUMNS = [
  { label: 'When', render: s => fmt.day(s.ts) },
  { label: 'How', primary: true, render: s => (s.kind === 'list' ? 'Your list' + (s.file ? ' (' + s.file + ')' : '') : 'Search: ' + (s.provider || '—')) },
  { label: 'Segment', render: s => s.segment_name },
  { label: 'Found', render: s => fmt.num(s.kind === 'list' ? (s.added || 0) + (s.known || 0) : s.found), num: true },
  { label: 'New', render: s => fmt.num(s.kind === 'list' ? s.added : s.new_companies), num: true },
  { label: 'Note', render: s => s.error || (s.skipped ? fmt.num(s.skipped) + ' skipped' : null) },
];

PAGES.outbound = async function () {
  const d = await readPage('outbound');
  const p = d.plan;
  const parts = [];
  if (!p.plan) {
    parts.push(h('section', { class: 'widget' }, emptyState({ title: 'No approved plan yet',
      body: 'Ask Claude to make a plan: it reads your site and your wins, and you approve it in chat.',
      action: { label: 'Ask Claude to make a plan', icon: 'message-circle', onclick: () => askClaude(PLAN_PROMPT) } })));
    if (d.target) {
      const t = d.target;
      parts.push(widgetCard({ icon: 'target', title: 'The single target in use', body: kv([['Industries', brief(t.industries)], ['Cities', brief(t.cities)],
        ['Company size', brief(t.company_size)], ['Titles', brief(t.titles)], ['Offer', t.offer]]) }));
    }
  } else {
    parts.push(caveat(p.caveat),
      widgetCard({ icon: 'split', title: 'Arms', badge: p.arms.length, flush: true, body: armsSection(p), footnote: p.labels_note }),
      h('div', { class: 'two-col' },
        widgetCard({ icon: 'users-round', title: 'Segments: who to look for', flush: true, body: table(SEGMENT_COLUMNS, p.plan.segments) }),
        widgetCard({ icon: 'message-square-quote', title: 'Angles: what to say', body: anglesView(p.plan.angles) })));
    if (p.suggestions && p.suggestions.length) {
      parts.push(widgetCard({ icon: 'lightbulb', title: 'Hunter suggests', flush: true,
        body: h('div', { class: 'list' }, p.suggestions.map(s => h('div', { class: 'list-row static' }, icon('lightbulb', 16), h('span', { class: 'grow', text: s })))) }));
    }
  }
  parts.push(widgetCard({ icon: 'search-check', title: 'Company searches', flush: true, body: table(SEARCH_COLUMNS, d.searches, { empty: 'No search or list yet.' }) }),
    footnote(d.data_note));
  return { prompts: d.ask_claude, surface: 'sunken', body: h('div', null, composer(p), h('div', { class: 'page-pad' }, parts)) };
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
  const d = await readPage('outgoing');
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
  const d = await readPage('held');
  const list = table([
    { label: 'Company', render: e => e.company || '—' },
    { label: 'To', render: e => (e.person ? e.person + ' <' + e.to + '>' : e.to) },
    { label: 'Email', render: e => 'Email ' + e.step },
    { label: 'Subject', render: e => e.subject },
    { label: 'Why it is held', render: e => e.reason },
    { label: 'Since', render: e => fmt.day(e.since) },
  ], d.held, {
    empty: 'No email is held. The sender holds an approved email when one of its send checks does not pass yet.',
    onRow: e => { if (e.account_id) go('#accounts/' + e.account_id); },
  });
  return h('div', { class: 'grid' },
    h('p', { class: 'muted', text: fmt.num(d.total) + (d.total === 1 ? ' email held' : ' emails held') }),
    widget('Held by the sender', list, { wide: true }),
    h('p', { class: 'note', text: 'A held email is still approved. The sender tries it again each cycle and sends it once its checks pass. To cancel one, ask Claude.' }),
    h('p', { class: 'note', text: d.data_note }));
}

async function repliesView() {
  const d = await readPage('replies');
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
  const d = await readPage('reports');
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
