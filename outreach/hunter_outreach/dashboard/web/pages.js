// Outbound and Sequences. Approving is a batch preview, every email shown, and the owner's Confirm: never a direct
// change to the records. Claude sorts replies with the owner in chat.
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
    return sentence(fmt.words(k)) + ': ' + words;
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
  // Enter sends; Shift+Enter breaks a line; an Enter that ends an input method's composition (Japanese, Chinese…) is
  // the composition's, never a send.
  area.addEventListener('keydown', event => {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    submit();
  });
  sendIt.addEventListener('click', submit);
  const facts = (iconName, label, body) => {
    const b = h('button', { type: 'button', class: 'composer-chip' }, icon(iconName, 16), h('span', { text: label }), icon('chevron-down', 14));
    b.addEventListener('click', () => popover(b, h('div', { class: 'plain-pop' }, body), { alignLeft: true, label: label }));
    return b;
  };
  const chips = v
    ? [facts('globe', 'Plan ' + v.plan + '.' + v.version, kv([['Offer', v.offer], ['Spend cap a batch', fmt.num(v.spend_cap)], ['Versions tried', fmt.num(p.versions_tried)]])),
      facts('users', 'Batch of ' + fmt.num(v.batch_size) + ' first emails', h('p', { text: 'Each batch is split between the plan’s live groups.' }))]
    : [h('span', { class: 'composer-note' }, icon('globe', 14), h('span', { text: 'No plan yet' }))];   // words, not a control
  const info = button({ variant: 'icon', icon: 'info', label: OUTBOUND_INFO });
  info.addEventListener('click', () => popover(info, h('p', { class: 'plain-pop', text: OUTBOUND_INFO }), { alignLeft: true }));
  return h('section', { class: 'composer-band' }, h('h2', { text: OUTBOUND_HEADING }),
    h('div', { class: 'composer' }, area, h('div', { class: 'composer-tools' }, chips, info, h('span', { class: 'grow' }), sendIt)),
    h('p', { class: 'composer-help', text: OUTBOUND_HELP }));
}

const ARM_STATUS = { live: ['Live', 'green'], paused: ['Paused', 'amber'] };

function armStatus(s) { const w = ARM_STATUS[s] || [sentence(fmt.words(s)), 'grey']; return chip(w[0], w[1]); }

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
  { label: 'Guardrail', render: a => (a.guardrail === 'ok' ? h('span', { class: 'muted', text: 'OK' }) : chip(sentence(fmt.words(a.guardrail)), 'amber')) },
  { label: 'Next slots', key: 'next_slots', num: true },
];

function armsSection(p) {
  let words = '', status = '';
  const holder = h('div');
  const count = s => p.arms.filter(a => a.status === s).length;
  const draw = () => {
    const shown = p.arms.filter(a => (!status || a.status === status) && (!words || String(a.name).toLowerCase().includes(words.toLowerCase())));
    clear(holder).appendChild(table(ARM_COLUMNS, shown, { tall: true, keepEmpty: true, empty: 'No group matches.' }));
  };
  const bar = filterBar({
    left: [searchInput({ placeholder: 'Search groups…', label: 'Search plan groups', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All', count: p.arms.length }, { key: 'live', label: 'Live', count: count('live') },
        { key: 'paused', label: 'Paused', count: count('paused') }], '', key => { status = key; draw(); })],
    right: h('span', { class: 'bar-note', text: p.split === 'open' ? 'Splitting this batch' : 'Splitting the next batch' }) });
  draw();
  return h('div', null, bar, holder);
}

// Where a segment's companies come from, in the owner's words (plan.FREE_SOURCES; a paid provider by its name).
const SOURCE_WORDS = { wikidata: 'Wikidata (public company data)', osm: 'OpenStreetMap (public map data)', owner_list: 'Your list' };
function sourceWords(key) { return key ? SOURCE_WORDS[key] || sentence(fmt.words(key)) : null; }

const SEGMENT_COLUMNS = [
  { label: 'Segment', primary: true, render: s => s.name },
  { label: 'Source', render: s => sourceWords(s.source) },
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
  { label: 'How', primary: true, render: s => (s.kind === 'list' ? 'Your list' + (s.file ? ' (' + s.file + ')' : '') : 'Search: ' + (sourceWords(s.provider) || '—')) },
  { label: 'Segment', render: s => s.segment_name },
  { label: 'Found', render: s => fmt.num(s.kind === 'list' ? (s.added || 0) + (s.known || 0) : s.found), num: true },
  { label: 'New', render: s => fmt.num(s.kind === 'list' ? s.added : s.new_companies), num: true },
  { label: 'Note', render: s => s.error || (s.skipped ? fmt.num(s.skipped) + ' skipped' : null) },
];

// A suggestion as the owner reads it: a sentence that names one of Claude's tools (save_plan, retire_plan…) is for
// Claude, and is left out. The server's owner-worded list (owner_suggestions) is used when it sends one.
function ownerSuggestions(p) {
  const list = Array.isArray(p.owner_suggestions) ? p.owner_suggestions : (p.suggestions || []);
  return list.map(s => String(s || '').split(/(?<=[.!?])\s+/).filter(x => !/\b[a-z]+_[a-z_]+\b/.test(x)).join(' ').trim()).filter(Boolean);
}

PAGES.outbound = async function () {
  const d = await readPage('outbound');
  const p = d.plan;
  const parts = [];
  const askPlan = { label: 'Ask Claude to make a plan', icon: 'message-circle', onclick: () => askClaude(PLAN_PROMPT) };
  if (!p.plan) {
    if (!d.searches.length && !d.target) {
      // Nothing yet: one card, one empty state, one way on.
      parts.push(widgetCard({ icon: 'search-check', title: 'Plan and company searches', body: emptyState({ title: 'No plan or company search yet',
        body: 'Ask Claude to make a plan: it reads your site and your wins, and you approve it in chat. Searches show here after.',
        action: askPlan }) }));
      return { prompts: d.ask_claude, surface: 'sunken', body: h('div', null, composer(p), h('div', { class: 'page-pad' }, parts)) };
    }
    parts.push(widgetCard({ icon: 'split', title: 'Plan', body: emptyState({ title: 'No approved plan yet',
      body: 'Ask Claude to make a plan: it reads your site and your wins, and you approve it in chat.', action: askPlan }) }));
    if (d.target) {
      const t = d.target;
      parts.push(widgetCard({ icon: 'target', title: 'The single target in use', body: kv([['Industries', brief(t.industries)], ['Cities', brief(t.cities)],
        ['Company size', brief(t.company_size)], ['Titles', brief(t.titles)], ['Offer', t.offer]]) }));
    }
  } else {
    parts.push(caveat(p.caveat),
      widgetCard({ icon: 'split', title: 'Plan groups', badge: p.arms.length, flush: true, body: armsSection(p), footnote: p.labels_note }),
      h('div', { class: 'two-col' },
        widgetCard({ icon: 'users-round', title: 'Segments: who to look for', flush: true, body: table(SEGMENT_COLUMNS, p.plan.segments) }),
        widgetCard({ icon: 'message-square-quote', title: 'Angles: what to say', body: anglesView(p.plan.angles) })));
    const ideas = ownerSuggestions(p);
    if (ideas.length) {
      parts.push(widgetCard({ icon: 'lightbulb', title: 'Hunter suggests', flush: true,
        body: h('div', { class: 'list' }, ideas.map(s => h('div', { class: 'list-row static' }, icon('lightbulb', 16), h('span', { class: 'grow', text: s })))) }));
    }
  }
  parts.push(widgetCard({ icon: 'search-check', title: 'Company searches', flush: true, body: table(SEARCH_COLUMNS, d.searches, { empty: 'No search or list yet.' }) }));
  return { prompts: d.ask_claude, surface: 'sunken', body: h('div', null, composer(p), h('div', { class: 'page-pad' }, parts)) };
};

// ── Sequences (visual spec 3.3). Approving is a batch preview, every email shown, and the owner's Confirm. ──

const SEQUENCE_TABS = [['outgoing', 'Outgoing'], ['held', 'Held'], ['replies', 'Replies'], ['reports', 'Reports']];
const SEQUENCE_PROMPTS = ['Draft the emails for the companies that fit.', 'Sort the new replies.', 'Why is an email held?'];
const DRAFT_PROMPT = 'Draft the emails for the companies that fit.';
const SORT_PROMPT = 'Sort the new replies.';
const GMAIL_PROMPT = 'Connect Gmail.';
const MIN_N = 5;   // hunter.analyze.MIN_N: a rate is shown from five
const MAX_BATCH = 50;   // one approval in the view covers at most this many emails (the batch preview refuses more)
const SORT_DOTS = { interested: 'green', no: 'red', 'not interested': 'red' };
const RATE_DOTS = { Replied: 'blue', Interested: 'green', 'Opted out': 'violet', Bounced: 'red' };
const REPLIES_WORDS = 'Claude sorts replies with you in chat.';
const PAUSED_WORDS = 'Sending is paused. Nothing goes out until you resume.';

// Times in the owner's sending zone (settings.timezone), worded as the batch preview words them (batch._local):
// "Tue 01 Dec 2026, 09:00 CST". The outbox keeps a bare time in UTC; without a zone the time says it is UTC.
function ownerZone(setup) {
  const zone = (setup && setup.settings && setup.settings.timezone) || null;
  setOwnerZone(zone);
  return zone;
}

function instant(ts) {
  if (!ts) return null;
  const text = String(ts);
  const at = new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(text) ? text : text + 'Z');
  return Number.isNaN(at.getTime()) ? null : at;
}

function zoneParts(at, zone) {
  const ask = z => new Intl.DateTimeFormat('en-US', { timeZone: z, weekday: 'short', day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' }).formatToParts(at);
  let parts;
  try { parts = ask(zone || 'UTC'); } catch (err) { parts = ask('UTC'); zone = null; }
  const p = {};
  parts.forEach(x => { p[x.type] = x.value; });
  if (!zone) p.timeZoneName = 'UTC';
  return p;
}

function zoned(ts, zone) {
  const at = instant(ts);
  if (!at) return null;
  const p = zoneParts(at, zone);
  return p.weekday + ' ' + p.day + ' ' + p.month + ' ' + p.year + ', ' + p.hour + ':' + p.minute + ' ' + p.timeZoneName;
}

// An email's earliest send in the table: "Tue 1 Dec, 09:00" (the zone is said once, in the column's header), or, when
// that time has passed, that it goes once approved, in the sending hours.
const PASSED_TITLE = 'Its earliest time has passed: once approved it goes out in your sending hours.';
function earliest(ts, zone) {
  const at = instant(ts);
  if (!at || at.getTime() <= Date.now()) return h('span', { title: PASSED_TITLE, text: 'As soon as approved' });
  const p = zoneParts(at, zone);
  return p.weekday + ' ' + Number(p.day) + ' ' + p.month + ', ' + p.hour + ':' + p.minute;
}

// The drawer's earliest send, in the confirm dialog's words (batch._local): a time already passed says the email goes
// once approved, and keeps the time it had.
function earliestLong(ts, step, zone) {
  const at = instant(ts);
  const stamp = zoned(ts, zone);
  if (!at || at.getTime() > Date.now()) return stamp;
  return 'As soon as approved' + (Number(step) > 1 ? ' and after the email before it' : '') + ", in the recipient's working hours (its earliest time, " + stamp + ', has passed)';
}

function zoneName(zone) { return zoneParts(new Date(), zone).timeZoneName; }

const MONTHS = { Jan: '01', Feb: '02', Mar: '03', Apr: '04', May: '05', Jun: '06', Jul: '07', Aug: '08', Sep: '09', Oct: '10', Nov: '11', Dec: '12' };

// "2026-12-01": the calendar day of an instant in the owner's zone.
function zoneDay(at, zone) { const p = zoneParts(at, zone); return p.year + '-' + MONTHS[p.month] + '-' + p.day; }

function heldCount(home) {
  if (home && home.needs_you.held_total !== undefined) return home.needs_you.held_total;
  return ((home && home.needs_you.held) || []).reduce((a, x) => a + (x.emails || 0), 0);
}

// Whether anything could be sent now: Gmail connected, the settings saved and the sender started. Pause is offered only
// then; when Hunter cannot tell (no Setup answer), it is offered.
function canSend(home, setup) {
  if (setup) return !!(setup.gmail && setup.gmail.connected && setup.settings && setup.sender !== 'missing');
  if (home) return home.today.sender !== 'missing' && home.today.sent !== null && home.today.sent !== undefined;
  return true;
}

// Pause acts at once, as "pause outreach" does in chat; resuming is a preview and the owner's Confirm. Both are plain
// buttons here: red is kept for the confirm inside a dialog.
function pauseResume(paused) {
  if (paused) {
    const resume = button({ variant: 'primary', icon: 'play', label: 'Resume sending' });
    resume.addEventListener('click', () => busy(resume, async () => ran(await previewAndRun('resume_outreach', {}), 'Sending resumed.')));
    return resume;
  }
  const pause = button({ icon: 'pause', label: 'Pause sending' });
  pause.addEventListener('click', () => busy(pause, async () => {
    await call('hunter_app_pause', { reason: 'Paused from the dashboard' });
    toast(PAUSED_WORDS, 'good');
    changed();
  }));
  return pause;
}

function statStrip(home, setup) {
  if (!home) return null;
  const td = home.today;
  const gmail = setup && setup.gmail;
  const cell = (name, main, sub, extra) => h('div', { class: 'strip-cell' }, h('span', { class: 'strip-icon' }, icon(name, 16)),
    h('div', { class: 'strip-text grow' }, h('span', { class: 'strip-main num', text: main }), h('span', { class: 'strip-sub', text: sub })), extra || null);
  const sentToday = td.sent === null || td.sent === undefined ? 'Nothing sent today' : fmt.num(td.sent) + ' sent today';
  const limit = td.limit === null || td.limit === undefined ? 'no daily limit yet' : 'of ' + fmt.num(td.limit) + ' allowed';
  return h('div', { class: 'stat-strip' },
    gmail ? (gmail.connected ? cell('mail', 'Gmail connected', gmail.address || '')
      : cell('mail', 'Gmail not connected', 'Connect it in chat', button({ label: 'Connect', size: 'xs', title: 'Ask Claude to connect Gmail', onclick: () => askClaude(GMAIL_PROMPT) }))) : null,
    cell('send', sentToday, limit),
    cell('clock-alert', fmt.num(heldCount(home)) + ' held', 'approved, not sent yet'));
}

// The strip and any cards above a tab's table, then the table edge to edge.
function withStrip(strip, parts, cards) {
  const top = [strip].concat(cards || []).filter(Boolean);
  return h('div', { class: 'tab-body' }, top.length ? h('div', { class: 'page-pad strip-pad' }, top) : null, parts);
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const DUE_NOW_TITLE = 'Earliest time today or already passed, in your sending zone. A follow-up still waits for the email before it.';

// Waiting emails by their earliest day in the owner's zone: "Due now" (today, or a day that has passed, or no time
// at all), then each of the next six days, then how many come later.
function nextSevenDays(emails, zone) {
  const today = zoneDay(new Date(), zone);
  const [y, m, d] = today.split('-').map(Number);
  const days = Array.from({ length: 6 }, (_, i) => {
    const t = new Date(Date.UTC(y, m - 1, d + i + 1, 12));
    return { iso: t.toISOString().slice(0, 10), name: WEEKDAYS[t.getUTCDay()], count: 0 };
  });
  let due = 0, later = 0;
  emails.forEach(e => {
    const at = instant(e.send_at);
    const day = at ? zoneDay(at, zone) : '';
    if (!day || day <= today) { due += 1; return; }
    const hit = days.find(x => x.iso === day);
    if (hit) hit.count += 1; else later += 1;
  });
  return { due: due, days: days, later: later };
}

function seqCard(title, right, body, opts) {
  return h('section', { class: cls('seq-card', opts && opts.cls) },
    h('div', { class: 'seq-card-head' }, h('h2', { class: 'seq-card-title', text: title }), right || null), body);
}

// What waits for the owner, counted from the waiting emails and Home: never a task list Hunter does not keep.
function todoCard(d, home, zone) {
  const col = (iconName, label, value, caption) => h('div', { class: 'todo-col' },
    h('span', { class: 'todo-head' }, icon(iconName, 14), h('span', { text: label })),
    h('span', { class: 'todo-num num', text: value }), h('span', { class: 'todo-caption', text: caption }));
  const all = [].concat(...d.groups.map(g => g.emails));
  const week = nextSevenDays(all, zone);
  const emails = n => (n ? plural(n, 'email', 'emails') : 'no email');
  const days = h('ul', { class: 'days' },
    h('li', { class: cls('day', 'today', !week.due && 'none'), 'aria-label': 'Due now: ' + emails(week.due), title: DUE_NOW_TITLE },
      h('span', { class: 'day-name', text: 'Due now' }), h('span', { class: 'day-count num', text: fmt.num(week.due) })),
    week.days.map(x => h('li', { class: cls('day', !x.count && 'none'), 'aria-label': x.name + ' ' + fmt.day(x.iso) + ': ' + emails(x.count) },
      h('span', { class: 'day-name', text: x.name }), h('span', { class: 'day-count num', text: fmt.num(x.count) }))));
  const replies = home ? Number(home.needs_you.replies) || 0 : null;
  return seqCard('To do', null, h('div', { class: 'todo' },
    col('mail-check', 'To approve', fmt.num(d.total), d.total === 1 ? 'email waiting' : 'emails waiting'),
    col('reply', 'Replies to sort', replies === null ? '—' : fmt.num(replies), 'with Claude, in chat'),
    h('div', { class: 'todo-week' },
      h('span', { class: 'todo-head' }, icon('calendar-clock', 14), h('span', { text: 'Scheduled, next 7 days' }),
        week.later ? h('span', { class: 'todo-later num', text: fmt.num(week.later) + ' later' }) : null),
      days)), { cls: 'todo-card' });
}

// The waiting emails by their company's need tier: one bar out of every waiting email, with its legend.
function needCard(d, counts, pick) {
  const items = TIER_ORDER.filter(t => counts[t]).map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t], dot: TIER_DOTS[t] }));
  return seqCard('Waiting emails by need', legend(items, { onPick: it => pick(it.key) }),
    h('div', { class: 'need-row' }, h('span', { class: 'need-total num' }, h('span', { class: 'strong', text: fmt.num(d.total) }), ' total'),
      segBar(items, d.total, { title: 'Waiting emails by need' })), { cls: 'need-card' });
}

// Everything the batch preview binds: every email, who is left out and why, and the split under a plan.
function batchDetails(shown) {
  const parts = [h('p', { class: 'group-label', text: 'Every email in this batch (' + fmt.num(shown.emails.length) + ')' })];
  shown.emails.forEach(e => parts.push(h('div', { class: 'mail-card' },
    h('div', { class: 'mail-meta' }, h('span', { text: 'Email ' + e.step + ' to ' + e.to + (e.company ? ' at ' + e.company : '') }),
      e.arm ? chip(e.arm) : null, e.also_contacted && e.also_contacted.length ? chip('Another tool already emailed this person', 'amber') : null,
      h('span', { text: 'Earliest send: ' + e.not_before })),
    h('p', { class: 'mail-subject', text: e.subject }), h('div', { class: 'mail-body', text: e.body }))));
  if (shown.left_out && shown.left_out.length) {
    parts.push(h('p', { class: 'group-label', text: 'Left out' }), h('div', { class: 'list' }, shown.left_out.map(x => h('div', { class: 'list-row static', text: x.to + ': ' + x.reason }))));
  }
  if (shown.split) {
    parts.push(h('p', { class: 'group-label', text: 'How this batch splits between the plan’s groups' }), caveat(shown.caveat), table([
      { label: 'Plan group', primary: true, render: a => a.name },
      { label: 'Status', render: a => armStatus(a.status) },
      { label: 'First emails', key: 'first_emails', num: true },
      { label: 'Planned slots', key: 'slots', num: true },
      { label: 'Share of the batch', render: a => fmt.pct(a.share) },
    ], shown.split));
  }
  return h('div', { class: 'batch' }, parts);
}

// One drawer beside a tab's table (a sheet over the page in a narrow view): opening another replaces it; closing gives
// focus back to the row that opened it.
function drawerHost() {
  const wrap = h('div', { class: 'with-drawer' });
  let open = null, from = null;
  const close = () => {
    if (!open) return;
    open.remove(); open = null;
    if (from && from.focus) from.focus();
    from = null;
  };
  const show = (title, body, opener) => {
    if (open) { open.remove(); open = null; }
    from = opener || document.activeElement || null;
    open = drawer({ title: title, body: body, onClose: close });
    open.tabIndex = -1;
    wrap.appendChild(open);
    open.focus({ preventScroll: true });
    return open;
  };
  return { wrap: wrap, close: close, show: show };
}

// A waiting email in the drawer: the list carries only its start (preview); the whole email (its body, angle and plan
// group) is read when it is opened, and drawn in place of the start.
function emailDetails(g, e, zone) {
  const box = h('div', { class: 'mail-details' });
  const draw = (x, loading) => append(clear(box), [
    h('p', { class: 'mail-subject', text: x.subject }),
    kv([['To', x.person ? x.person + ' <' + x.to + '>' : x.to], ['Need', needChip(g.need)], x.arm_name ? ['Plan group', x.arm_name] : null,
      x.angle ? ['Angle', x.angle] : null, ['Earliest send', earliestLong(x.send_at, x.step, zone)]]),
    h('div', { class: cls('mail-body', loading && 'loading'), text: x.body !== undefined && x.body !== null ? x.body : (x.preview || '') + (x.preview ? '…' : '') })]);
  draw(e, e.body === undefined);
  if (e.body === undefined) {
    readPage('email', { id: e.id }).then(answer => draw(Object.assign({}, e, (answer && answer.email) || answer || {}), false))
      .catch(err => { draw(e, false); if (err instanceof SignedOut || err instanceof Unreachable) failed(err); });
  }
  return box;
}

async function outgoingTab(ctx) {
  const d = await readPage('outgoing');
  if (!d.groups.length) {
    return { actions: [], body: withStrip(ctx.strip, h('div', { class: 'page-pad' }, h('section', { class: 'widget' }, emptyState({ title: 'No emails waiting',
      body: 'Drafts appear here after Claude writes them with you.', action: { label: 'Ask Claude to draft', icon: 'message-circle', onclick: () => askClaude(DRAFT_PROMPT) } })))) };
  }
  const selected = new Set();
  let words = '', tier = '';
  const tierOf = g => (g.need && g.need.tier) || 'unchecked';
  const withArm = d.groups.some(g => g.emails.some(e => e.arm_name));   // a plan group column only under a plan
  const approve = button({ variant: 'primary', icon: 'check-check', label: 'Approve selected', disabled: true, cls: 'approve' });
  let visible = new Set();
  // The reason Approve is off, or that some chosen emails are filtered out: its own line under the filter bar, which
  // stays in view while the list scrolls, so it is on screen at every width (never in the bar's overflow).
  const hintId = 'approve-hint';
  const hint = h('div', { class: 'bar-hint num', role: 'status', id: hintId });
  hint.hidden = true;
  const sync = () => {
    const over = selected.size > MAX_BATCH;
    const tooMany = 'Approve at most ' + MAX_BATCH + ' emails at once: ' + fmt.num(selected.size) + ' selected.';
    // Past the limit Approve stays focusable with its count and says why (aria-disabled, its tooltip, the hint);
    // a click says it again. With nothing selected it is simply off.
    approve.disabled = selected.size === 0;
    if (over) { approve.setAttribute('aria-disabled', 'true'); approve.setAttribute('aria-describedby', hintId); }
    else { approve.removeAttribute('aria-disabled'); approve.removeAttribute('aria-describedby'); }
    approve.classList.toggle('counted', selected.size > 0);
    approve.labelEl.textContent = selected.size ? 'Approve ' + fmt.num(selected.size) : 'Approve selected';
    approve.setAttribute('title', over ? tooMany + ' Untick some to approve.'
      : selected.size ? 'Approve the ' + plural(selected.size, 'selected email', 'selected emails') : 'Select the emails to approve');
    // Emails chosen and then filtered out stay chosen: say so, since Approve and the dialog include them.
    const hidden = Array.from(selected).filter(id => !visible.has(id)).length;
    hint.textContent = over ? tooMany + ' Untick ' + fmt.num(selected.size - MAX_BATCH) + ' to approve.'
      : hidden ? fmt.num(selected.size) + ' selected, ' + fmt.num(hidden) + ' hidden by the filter' : '';
    hint.classList.toggle('warn', over);
    hint.hidden = !over && !hidden;
  };
  const tbody = h('tbody');
  const host = drawerHost();
  const openEmail = (g, e, from) => host.show('Email ' + e.step + ' to ' + (g.company || e.to), [
    emailDetails(g, e, ctx.zone),
    footnote('Nothing is sent from here. Select it and approve it, and you see it again before you confirm.')], from);
  const draw = () => {
    clear(tbody);
    visible = new Set();
    const q = words.toLowerCase();
    d.groups.forEach(g => {
      if (tier && tierOf(g) !== tier) return;
      const emails = g.emails.filter(e => !q || [g.company, e.person, e.to].some(x => String(x || '').toLowerCase().includes(q)));
      if (!emails.length) return;
      emails.forEach(e => visible.add(e.id));
      const boxes = [];
      const all = h('input', { type: 'checkbox', class: 'check', 'aria-label': 'Select every email to ' + (g.company || 'this company') });
      all.dataset.group = String(g.account_id === null || g.account_id === undefined ? g.company : g.account_id);
      const syncGroup = () => {
        const n = emails.filter(e => selected.has(e.id)).length;
        all.checked = n === emails.length;
        all.indeterminate = n > 0 && n < emails.length;
      };
      all.addEventListener('change', () => {
        emails.forEach(e => { if (all.checked) selected.add(e.id); else selected.delete(e.id); });
        boxes.forEach(b => { b.checked = all.checked; b.row.classList.toggle('selected', all.checked); });
        syncGroup(); sync();
      });
      tbody.appendChild(h('tr', { class: 'group-row' }, h('td', { class: 'rownum' }, all),
        h('td', { colspan: withArm ? 5 : 4 }, h('div', { class: 'name-cell' }, avatar(g.company), h('span', { class: 'name', text: g.company || 'A company' }),
          needChip(g.need), h('span', { class: 'muted', text: plural(emails.length, 'email', 'emails') })))));
      emails.forEach(e => {
        const box = h('input', { type: 'checkbox', class: 'check', 'aria-label': 'Select email ' + e.step + ' to ' + e.to, checked: selected.has(e.id) || null });
        box.dataset.id = e.id;
        const tr = h('tr', { class: cls('click', selected.has(e.id) && 'selected'), tabindex: 0 }, h('td', { class: 'rownum' }, box), h('td', { class: 'muted nw', text: 'Email ' + e.step }),
          h('td', null, h('div', { class: 'cell-two' }, h('span', { text: e.person || e.to }), e.person ? h('span', { class: 'sub', text: e.to }) : null)),
          h('td', { class: 'primary', text: e.subject, title: e.subject }),
          withArm ? h('td', null, e.arm_name ? chip(e.arm_name) : h('span', { class: 'missing', text: '—' })) : null,
          h('td', { class: 'nw' }, earliest(e.send_at, ctx.zone)));
        box.addEventListener('change', () => {
          if (box.checked) selected.add(e.id); else selected.delete(e.id);
          tr.classList.toggle('selected', box.checked);
          syncGroup(); sync();
        });
        box.row = tr;
        boxes.push(box);
        tr.addEventListener('click', ev => { if (!(ev.target && ev.target.closest && ev.target.closest('input'))) openEmail(g, e, tr); });
        tr.addEventListener('keydown', ev => { if (ev.key === 'Enter' && ev.target === tr) openEmail(g, e, tr); });
        tbody.appendChild(tr);
      });
      syncGroup();
    });
    sync();
  };
  approve.addEventListener('click', () => busy(approve, async () => {
    const ids = Array.from(selected);
    if (!ids.length) { toast('Select the emails to approve first.', 'bad'); return; }
    if (ids.length > MAX_BATCH) { toast('Approve at most ' + MAX_BATCH + ' emails at once. Untick ' + fmt.num(ids.length - MAX_BATCH) + ' to approve.', 'bad'); return; }
    const done = await previewAndRun('approve_emails', { item_ids: ids }, batchDetails);
    ran(done, done && done.then ? plural(done.then.approved, 'email approved', 'emails approved') + '. The sender sends each one at its time.' : 'Approved.');
  }));
  const counts = {};
  d.groups.forEach(g => { counts[tierOf(g)] = (counts[tierOf(g)] || 0) + g.emails.length; });
  const tierItems = [{ key: '', label: 'All', count: d.total }].concat(TIER_ORDER.filter(t => counts[t]).map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t], dot: TIER_DOTS[t] })));
  const tierChips = chipGroup(tierItems, '', key => { tier = key; draw(); });
  const pickTier = key => { const i = tierItems.findIndex(x => x.key === key); if (i >= 0) tierChips[i].click(); };
  const filters = filterBar({
    left: [searchInput({ placeholder: 'Company or person…', label: 'Search company or person', onSearch: v => { words = v; draw(); } }), tierChips],
    right: [h('span', { class: 'bar-note num wide-only', text: plural(d.total, 'email waiting for your approval', 'emails waiting for your approval') })] });
  draw();
  host.wrap.appendChild(scrollCue(h('div', { class: 'table-wrap' }, h('table', { class: 'dt tall' },
    h('thead', null, h('tr', null, h('th', { class: 'rownum' }, h('span', { class: 'sr', text: 'Select' })), h('th', { text: 'Email' }), h('th', { text: 'To' }),
      h('th', { text: 'Subject' }), withArm ? h('th', { text: 'Plan group' }) : null, h('th', { text: 'Earliest send (' + zoneName(ctx.zone) + ')' }))), tbody))));
  sync();
  return { actions: [approve], body: withStrip(ctx.strip, [h('div', { class: 'bar-stack' }, filters, hint), host.wrap], [todoCard(d, ctx.home, ctx.zone), needCard(d, counts, pickTier)]) };
}

// The Since column is a day in the owner's zone; the drawer has the time with its zone. To is two lines, person over
// address, so the reason and the day still fit beside an open drawer.
const heldColumns = () => [
  { label: 'Company', render: e => companyCell(e.company, null) },
  { label: 'To', render: e => h('div', { class: 'cell-two' }, h('span', { text: e.person || e.to }), e.person ? h('span', { class: 'sub', text: e.to }) : null) },
  { label: 'Email', render: e => 'Email ' + e.step },
  { label: 'Subject', primary: true, render: e => e.subject },
  { label: 'Why it is held', render: e => h('span', { class: 'held-why' }, chip('Held', 'amber'), h('span', { text: e.reason, title: e.reason })) },
  { label: 'Since', render: e => (e.since ? fmt.day(e.since) : null) },
];

// Approved emails the sender is holding, and why. Nothing here changes anything: ask Claude about a held email.
async function heldTab(ctx) {
  const d = await readPage('held');
  const host = drawerHost();
  const open = e => host.show('Email ' + e.step + ' to ' + (e.company || e.to), [
    kv([['Company', e.company], ['To', e.person ? e.person + ' <' + e.to + '>' : e.to], ['Subject', e.subject], ['Why it is held', e.reason],
      ['Since', zoned(e.since, ctx.zone)], ['Earliest send', zoned(e.send_at, ctx.zone)]]),
    e.account_id ? h('a', { class: 'btn secondary sm', href: '#accounts/' + e.account_id }, h('span', { class: 'btn-label', text: 'Open the company' }), icon('arrow-right', 14)) : null,
    footnote('To cancel one, ask Claude.')]);
  host.wrap.appendChild(table(heldColumns(), d.held, { tall: true, onRow: open,
    empty: emptyState({ title: 'No email is held', body: 'The sender holds an approved email when a send check does not pass yet.' }) }));
  return { body: withStrip(ctx.strip, [filterBar({ right: h('span', { class: 'bar-note num', text: plural(d.total, 'email held', 'emails held') }) }), host.wrap,
    h('div', { class: 'page-pad' }, footnote('A held email is still approved. The sender tries it again each cycle.'))]) };
}

function replyRow(r) {
  const full = h('div', { class: 'reply-full' }, untrusted(r.text, 'Their reply, as received'));
  full.hidden = true;
  const head = h('button', { type: 'button', class: 'list-row accordion', 'aria-expanded': 'false' }, icon('chevron-right', 14),
    h('div', { class: 'grow cell-two' }, h('span', { class: 'strong', text: (r.person || 'Someone') + (r.company ? ' · ' + r.company : '') + ' · ' + fmt.day(r.received) }),
      h('span', { class: 'sub', text: String(r.text || '').slice(0, 140) })));
  head.addEventListener('click', () => {
    full.hidden = !full.hidden;
    head.setAttribute('aria-expanded', full.hidden ? 'false' : 'true');
    head.classList.toggle('open', !full.hidden);
  });
  return h('div', null, head, full);
}

async function repliesTab(ctx) {
  const d = await readPage('replies');
  const total = d.waiting_total === undefined || d.waiting_total === null ? d.waiting.length : Number(d.waiting_total);
  const cut = !!d.cut || total > d.waiting.length;
  const waiting = d.waiting.length ? h('div', { class: 'list' }, d.waiting.map(replyRow))
    : emptyState({ title: 'No reply waits to be sorted', body: 'New replies show up here until Claude sorts them with you.' });
  const sorted = table([
    { label: 'When', render: r => fmt.day(r.ts) },
    { label: 'Who', primary: true, render: r => [r.person, r.company].filter(Boolean).join(' · ') || 'Someone' },
    { label: 'Sorted as', render: r => chip(sentence(r.sort), SORT_DOTS[r.sort] || 'grey') },
    { label: 'Their words', render: r => (r.quote ? h('span', { class: 'evidence', title: '“' + r.quote + '”', text: '“' + r.quote + '”' }) : null) },
  ], d.sorted, { empty: 'Nothing sorted yet.' });
  return { body: withStrip(ctx.strip, h('div', { class: 'page-pad' },
    caveat(REPLIES_WORDS, button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Ask Claude to sort replies', onclick: () => askClaude(SORT_PROMPT) })),
    widgetCard({ icon: 'inbox', title: 'Waiting to be sorted', badge: total, flush: true, body: waiting,
      footnote: cut ? 'The oldest ' + fmt.num(d.waiting.length) + ' of ' + plural(total, 'waiting reply', 'waiting replies') + ' are shown.' : null }),
    widgetCard({ icon: 'list-checks', title: 'Sorted', flush: true, body: sorted }))) };
}

function metric(title, big, caption) {
  return h('section', { class: 'metric' }, h('h3', { class: 'metric-title', text: title }), h('div', { class: 'metric-number num', text: big }),
    h('p', { class: 'caption num', text: caption }));
}

function standing(d, right) {
  return widgetCard({ icon: 'activity', title: 'Where replies stand', right: right,
    body: d.rates.map(r => h('div', { class: 'stand-row' }, h('span', { class: 'stand-label' }, dot(RATE_DOTS[r.name] || 'blue'), h('span', { text: r.name })),
      segBar([{ label: r.name, count: r.count, dot: RATE_DOTS[r.name] || 'blue' }], d.contacted, { title: r.name }),
      h('span', { class: 'caption num', text: fmt.num(r.count) + ' of ' + fmt.num(d.contacted) })) ) });
}

// An (i) button that opens the words that explain a card: how a number is worked out, kept off the page itself.
function infoButton(label, words) {
  const b = button({ variant: 'icon', icon: 'info', label: label });
  b.addEventListener('click', () => popover(b, h('div', { class: 'plain-pop' }, [].concat(words).filter(Boolean).map(w => h('p', { text: w }))), { label: label }));
  return b;
}

// The reply rate is the one the API gives (report.plans: replied of counted, from five counted). None is shown beside
// "insufficient data", and the page never works one out.
function armCard(a) {
  const rate = a.reply_rate === null || a.reply_rate === undefined ? null : a.reply_rate;
  const few = Number(a.counted) < MIN_N;
  const unsure = a.label === 'insufficient data';
  const shown = rate !== null && !unsure && !few;
  const why = few ? ' · too few for a rate' : unsure && rate !== null ? ' · too few to compare groups' : '';
  return h('section', { class: 'metric breakdown' },
    h('div', { class: 'metric-title' }, h('span', { class: 'grow', text: a.name }),
      h('a', { class: 'view-arm', href: '#outbound' }, h('span', { text: 'View group' }), icon('arrow-right', 12))),
    h('p', { class: 'caption', text: 'Reply rate' }),
    h('div', { class: 'metric-number num', text: shown ? fmt.rate(rate) : '—' }),
    h('p', { class: 'caption num', text: fmt.num(a.replied) + ' of ' + fmt.num(a.counted) + ' counted' + why }),
    h('hr'),
    h('dl', { class: 'sub-metrics' }, [['Sent', a.sent], ['Counted', a.counted], ['Interested', a.interested], ['Replied', a.replied],
      ['Opted out', a.opted_out], ['Bounced', a.bounced]].map(([k, v]) => h('div', null, h('dt', { text: k }), h('dd', { class: 'num', text: fmt.num(v) })))),
    h('div', { class: 'metric-foot' }, armStatus(a.status), labelChip(a.label)));
}

// "2 of 6 (33%)": interested companies of those decided, the rate only when there are enough of them.
function interestedShare(side) {
  if (!side) return null;
  return fmt.num(side.interested) + ' of ' + fmt.num(side.decided) + (side.rate === null || side.rate === undefined ? '' : ' (' + fmt.pct(side.rate) + ')');
}

function needTable(firstLabel, restLabel, restKey, rows, extra) {
  return table([
    { label: firstLabel, primary: true, render: t => t.title || sentence(fmt.words(t.key)) },
    { label: 'Companies emailed', render: t => fmt.num(t[t.first].decided), num: true },
    { label: 'Interested', render: t => fmt.num(t[t.first].interested), num: true },
    { label: 'Rate', render: t => interestedShare(t[t.first]) },
    { label: restLabel, render: t => interestedShare(t[restKey]) },
  ].concat(extra || [], [{ label: 'Label', render: t => labelChip(t.label) }]), rows);
}

// Companies never read against a signal are on neither side: they are counted apart.
const NOT_CHECKED_COLUMN = { label: 'Not checked', render: t => (t['not checked'] === undefined ? null : fmt.num(t['not checked'])), num: true };
const NEED_METHOD = ['Companies emailed: those with a decided answer. Rate: interested of those, shown once there are enough.',
  'A pattern is a difference in counts, not a cause.'];

function needResultsView(r) {
  if (!r || !r.decided) return emptyState({ title: 'No company emailed has a decided answer yet.', body: 'Results by need show once companies answer.' });
  const tiers = (r.by_tier || []).map(t => Object.assign({ first: 'this' }, t));
  const signals = (r.by_signal || []).map(t => Object.assign({ first: 'seen' }, t));
  return [
    h('p', { text: plural(r.decided, 'company emailed has', 'companies emailed have') + ' a decided answer.' }),
    h('p', { class: 'group-label', text: 'By need tier' }), needTable('Tier', 'The rest', 'the rest', tiers),
    signals.length ? [h('p', { class: 'group-label', text: 'By need signal' }), needTable('Signal', 'Not seen', 'not seen', signals, [NOT_CHECKED_COLUMN])] : null,
  ];
}

async function reportsTab() {
  const d = await readPage('reports');
  const plans = d.by_arm || {};
  const head = [h('div', { class: 'reports-band' }, brandMark(18), h('h2', { text: 'Outreach results' }), h('span', { class: 'grow' }),
    h('span', { class: 'scope-note', title: 'Reports count every email Hunter has sent.' }, icon('calendar', 14), h('span', { text: 'All time' })))];
  if (!Number(d.contacted)) {
    // Nobody contacted: one sentence, not four dashes and a paragraph of method.
    return { body: h('div', { class: 'reports' }, head, h('div', { class: 'reports-content' },
      h('section', { class: 'widget' }, emptyState({ title: 'No email has gone out yet',
        body: 'Results appear here after the first ' + MIN_N + ' people are contacted.',
        action: { label: 'Open Outgoing', href: '#sequences/outgoing' } })))) };
  }
  const arms = plans.by_arm && plans.by_arm.length
    ? [caveat(plans.caveat), h('p', { class: 'group-label', text: 'By plan group' + (plans.plan_version ? ' (plan ' + plans.plan_version + ')' : '') }),
      h('div', { class: 'arm-cards' }, plans.by_arm.map(armCard))]
    : null;
  const rateInfo = infoButton('How rates are counted', [d.rate_note, 'Each bar is out of everyone contacted. One person can be in more than one bar.']);
  return { body: h('div', { class: 'reports' }, head,
    h('div', { class: 'reports-content' },
      h('div', { class: 'metric-row' }, metric('Contacted', fmt.num(d.contacted), 'people sent a first email'),
        d.rates.map(r => metric(r.name, fmt.rate(r.rate), fmt.num(r.count) + ' of ' + fmt.num(r.of) + ' contacted'))),
      h('div', { class: 'two-col' }, standing(d, rateInfo),
      widgetCard({ icon: 'list-checks', title: 'By angle', flush: !!d.by_angle.length,
        body: d.by_angle.length ? renderAny(d.by_angle) : emptyState({ title: 'Too few angles to compare yet.' }) })),
      arms,
      widgetCard({ icon: 'target', title: 'Need results by tier and by signal', right: infoButton('How need results are counted', NEED_METHOD.concat(d.need_results && d.need_results.note ? [d.need_results.note] : [])),
        body: needResultsView(d.need_results) }))) };
}

const SEQUENCE_VIEWS = { outgoing: outgoingTab, held: heldTab, replies: repliesTab, reports: reportsTab };

PAGES.sequences = async function (parts) {
  const tab = SEQUENCE_VIEWS[parts[0]] ? parts[0] : 'outgoing';
  const [home, setup] = await Promise.all([readPage('home').catch(() => null),
    tab === 'reports' ? Promise.resolve(null) : readPage('setup').catch(() => null)]);
  const view = await SEQUENCE_VIEWS[tab]({ strip: tab === 'reports' ? null : statStrip(home, setup), home: home, zone: ownerZone(setup) });
  const n = home ? home.needs_you : null;
  const counts = n ? { outgoing: n.approve, held: heldCount(home), replies: n.replies } : {};
  const paused = home ? home.today.paused : null;
  return {
    prompts: SEQUENCE_PROMPTS, surface: 'sunken',
    bar: underlineTabs('Sequences', SEQUENCE_TABS.map(([key, label]) => ({ label: label, href: '#sequences/' + key, active: key === tab, count: counts[key] }))),
    actions: (view.actions || []).concat(tab === 'outgoing' && home && (paused || canSend(home, setup)) ? [pauseResume(paused)] : []),
    body: view.body,
  };
};
