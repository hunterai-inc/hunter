// Home (moved unchanged from app.js; rebuilt in Task 4).
'use strict';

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
