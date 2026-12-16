// Setup (visual spec 3.8): the checklist, sending, need signals and fit checks. Every change is a preview, its
// sentence shown, and the owner's Confirm. Pause acts at once, as in chat.
'use strict';

const SETUP_TABS = [['checklist', 'Checklist'], ['sending', 'Sending'], ['needs', 'Need signals'], ['checks', 'Fit checks']];
const SETUP_PROMPTS = ['Connect Gmail', 'Check my sending domain', 'Set up my fit checks', 'Make a plan'];
const STEP_ASK = { gmail: 'Connect Gmail.', domain: 'Check my sending domain.', checks: 'Set up my fit checks.', target: 'Make a plan.', sender_started: 'Start the sender.' };
const NEEDS_NOTE = 'Each signal is one sign, on a company’s own website, that it has the problem your offer solves. Keep 3 to 8, at least one “need”; a “met” signal (they already have it) helps too. Saving them holds no email for need evidence unless you raise the lowest tier to email, but a company whose site must be read again has its fit checked again in full, and its email waits for that.';
const CHECKS_NOTE = 'To change the checks, ask Claude: changing them pauses cold email until every company is checked again.';

function checklistTab(d) {
  const done = d.steps.filter(s => s.done).length;
  const first = d.steps.find(s => !s.done);
  const rows = d.steps.map(s => h('div', { class: cls('step-row', s.done && 'done') }, icon(s.done ? 'circle-check' : 'circle-dashed', 18),
    h('div', { class: 'grow cell-two' }, h('span', { class: 'step-label', text: s.label }), h('span', { class: 'sub', text: s.where })),
    s !== first ? null : s.key === 'settings'
      ? h('a', { class: 'btn ghost xs', href: '#setup/sending' }, h('span', { class: 'btn-label', text: 'Open' }), icon('arrow-right', 14))
      : button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Do this in chat', onclick: () => askClaude(STEP_ASK[s.key] || s.label) })));
  return [
    widgetCard({ icon: 'list-checks', title: 'Get ready to send', footnote: d.next, body: [
      h('div', { class: 'today-bar' }, h('p', { class: 'group-label num', text: done + ' of ' + d.steps.length + ' steps done' }),
        segBar([{ label: 'Done', count: done, dot: 'green' }], d.steps.length, { title: 'Steps done' })),
      h('div', { class: 'list' }, rows)] }),
    d.checklist ? widgetCard({ icon: 'shield-check', title: 'Before you send cold email', footnote: d.checklist.note,
      body: h('ul', { class: 'checks' }, d.checklist.items.map(item => h('li', null, icon('check', 14), h('span', { text: item })))) }) : null,
  ];
}

function domainBody(d) {
  const x = d.domain;
  if (!x) return emptyState({ title: 'Save the sending settings first: the domain is the address’s.' });
  const head = h('div', { class: 'domain-head' }, h('span', { class: 'strong', text: x.domain }), x.ready ? chip('Ready', 'green') : chip('Not ready', 'amber'),
    h('span', { class: 'muted', text: x.checked_at ? 'checked ' + fmt.day(x.checked_at) : 'never checked' }));
  if (!(x.results || []).length) {
    return [head, h('p', { class: 'muted', text: 'No check yet: it reads the domain’s mail records (MX, SPF, DKIM, DMARC) and blocklists.' }),
      h('div', null, button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Check it in chat', onclick: () => askClaude(STEP_ASK.domain) }))];
  }
  return [head, table([{ label: 'Record', render: r => r.name }, { label: 'Result', render: r => chip(r.status, r.status === 'ok' ? 'green' : 'amber') }], x.results)];
}

// The daily limit as the whole number typed, or an Error that says what to type. An empty box is never 0, and only
// digits are a whole number: "1e1", "20.0" or "+20" are refused, never read as 10 or 20.
function dailyLimit(input, most) {
  const typed = String(input.value === null || input.value === undefined ? '' : input.value).trim();
  if (!typed) throw new Error('Enter a daily limit: a whole number from 1 to ' + most + '.');
  const n = /^[0-9]+$/.test(typed) ? Number(typed) : NaN;
  if (!Number.isInteger(n) || n < 1 || n > most) throw new Error('The daily limit must be a whole number from 1 to ' + most + '.');
  return n;
}

function settingsCard(d) {
  const s = Object.assign({}, d.defaults, d.settings || {});
  const id = name => 'f-' + name;
  const field = (name, attrs) => h('input', Object.assign({ id: id(name), name: name, class: 'field',
    value: s[name] === null || s[name] === undefined ? '' : s[name] }, attrs || {}));
  const f = {
    sender_name: field('sender_name', { maxlength: 100, autocomplete: 'name' }),
    address: field('address', { type: 'email', maxlength: 200, autocomplete: 'email' }),
    postal_address: field('postal_address', { maxlength: 300 }),
    daily_limit: field('daily_limit', { type: 'number', min: 1, max: d.max_daily, step: 1, inputmode: 'numeric' }),
    hours_start: field('hours_start', { type: 'time' }),
    hours_end: field('hours_end', { type: 'time' }),
    timezone: field('timezone', { maxlength: 64, placeholder: 'America/Denver' }),
  };
  const signature = h('textarea', { id: id('signature'), class: 'field', value: s.signature || '' });
  const smtp = toggle({ id: id('smtp_check'), checked: s.smtp_check !== false });
  const add = h('textarea', { id: id('dnc-add'), class: 'field', placeholder: 'One address or domain a line' });
  const remove = h('textarea', { id: id('dnc-remove'), class: 'field', placeholder: 'One entry a line, exactly as listed' });
  const label = (name, words) => h('label', { for: id(name), text: words });
  const help = words => h('p', { class: 'help', text: words });
  const limitError = h('p', { class: 'help field-error', id: id('daily_limit-error'), role: 'alert', hidden: true });
  f.daily_limit.setAttribute('aria-describedby', id('daily_limit-error'));
  const dnc = { role: 'group', 'aria-labelledby': id('dnc-label') };
  const listed = (s.do_not_contact || []).length ? h('div', Object.assign({ class: 'chips' }, dnc), s.do_not_contact.map(x => chip(x)))
    : h('span', Object.assign({ class: 'missing chips', text: 'Nobody yet.' }, dnc));
  const save = button({ variant: 'primary', label: 'Preview and save' });
  save.setAttribute('type', 'submit');
  const form = h('form', { class: 'settings-form', novalidate: true },
    h('div', { class: 'form-grid' },
      label('sender_name', 'Sender name'), f.sender_name,
      label('address', 'Gmail or Workspace address'), f.address,
      label('postal_address', 'Postal address (footer)'), h('div', null, f.postal_address, help('Goes at the foot of every email Hunter sends, as the law in many places requires.')),
      label('daily_limit', 'Daily limit (1 to ' + d.max_daily + ')'), h('div', { class: 'narrow' }, f.daily_limit, limitError),
      label('hours_start', 'Sending from'), h('div', { class: 'narrow' }, f.hours_start),
      label('hours_end', 'Sending until'), h('div', { class: 'narrow' }, f.hours_end),
      label('timezone', 'Time zone'), h('div', { class: 'narrow' }, f.timezone),
      label('signature', 'Signature'), signature,
      label('smtp_check', 'May ask a company’s mail server whether an address exists'),
      h('div', { class: 'toggle-cell' }, smtp.el, help('When this is on, a company’s mail server sees your address. The preview says whether it is on.')),
      h('span', { class: 'form-label', id: id('dnc-label'), text: 'Do not contact' }), listed,
      label('dnc-add', 'Add to do not contact'), add,
      label('dnc-remove', 'Take off do not contact'), h('div', null, remove, help('The list only grows unless you name an entry here; the preview names each one it would take off.'))),
    h('div', { class: 'form-foot' }, save));
  const lines = el => String(el.value || '').split('\n').map(x => x.trim()).filter(Boolean);
  const showLimit = words => {
    limitError.textContent = words || '';
    limitError.hidden = !words;
    if (words) f.daily_limit.setAttribute('aria-invalid', 'true'); else f.daily_limit.removeAttribute('aria-invalid');
  };
  f.daily_limit.addEventListener('input', () => showLimit(''));
  form.addEventListener('submit', event => {
    event.preventDefault();
    let limit;
    // Said beside the box, not in a toast: a toast would sit over this button.
    try { limit = dailyLimit(f.daily_limit, d.max_daily); } catch (err) { showLimit(err.message); f.daily_limit.focus(); return; }
    showLimit('');
    busy(save, async () => {
      const inputs = {
        sender_name: f.sender_name.value, address: f.address.value, postal_address: f.postal_address.value,
        daily_limit: limit, hours_start: f.hours_start.value, hours_end: f.hours_end.value,
        timezone: f.timezone.value, signature: signature.value, smtp_check: !!smtp.input.checked,
      };
      if (lines(add).length) inputs.do_not_contact = lines(add);
      if (lines(remove).length) inputs.remove_from_do_not_contact = lines(remove);
      ran(await previewAndRun('save_outreach_settings', inputs), 'Settings saved.');
    });
  });
  return widgetCard({ icon: 'sliders-horizontal', title: 'Sending settings', flush: true, cls: 'settings-card', body: form });
}

function sendingTab(d) {
  const sender = SENDER_WORDS[d.sender] || [fmt.words(d.sender), 'grey'];
  const g = d.gmail;
  return [h('div', { class: 'setup-cards' },
    widgetCard({ icon: 'send', title: 'Sending', body: h('div', { class: 'setup-stack' }, h('div', null, d.paused ? chip('Paused: ' + d.paused, 'amber') : chip('Sending is on', 'green')),
      kv([['Sender', chip(sender[0], sender[1])]]), h('div', null, pauseResume(d.paused))) }),
    widgetCard({ icon: 'mail', title: 'Gmail', footnote: g.connected ? null : g.how, body: h('div', { class: 'setup-stack' },
      h('div', null, g.connected ? chip('Connected', 'green') : chip('Not connected', 'amber')),
      g.address ? h('p', { class: 'strong', text: g.address }) : null,
      g.connected ? null : h('div', null, button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Connect Gmail in chat', onclick: () => askClaude(STEP_ASK.gmail) }))) }),
    widgetCard({ icon: 'globe', title: 'Sending domain', footnote: d.domain && d.domain.why, body: h('div', { class: 'setup-stack' }, domainBody(d)) })),
  settingsCard(d)];
}

const POLARITIES = [['need', 'Need: a sign of the problem'], ['met', 'Met: they already have it']];
const POINTS = [['1', '1: weak context'], ['2', '2: makes the need likely'], ['3', '3: direct evidence'], ['0', '0: for a met signal']];

// The brain's own rules for a need set (hunter.needs.validate), in its words, so a mistake is named before any
// preview. The preview checks them again; these only save a round trip.
const NEED_RULES = { min: 3, max: 8, question: 150, texts: { observable: [10, 200], why: [10, 200] } };
const SLUG = /^[a-z][a-z0-9_]{1,39}$/;
const squash = v => String(v === null || v === undefined ? '' : v).split(/\s+/).filter(Boolean).join(' ');

// The first mistake as { words, at, field }: `at` is the signal's place in the list and `field` the box it concerns,
// both null for a mistake in the set as a whole. null when there is none.
function needsProblem(signals) {
  const r = NEED_RULES;
  const wrong = (words, at, field) => ({ words: words, at: at === undefined ? null : at, field: field || null });
  if (signals.length < r.min || signals.length > r.max) return wrong('A need set has ' + r.min + ' to ' + r.max + ' need signals; this one has ' + signals.length + '.');
  const seen = new Set();
  for (const [at, s] of signals.entries()) {
    if (!SLUG.test(s.slug)) return wrong('\'' + s.slug + '\' is not a usable id: lower-case letters, digits and _, starting with a letter.', at, 'slug');
    if (seen.has(s.slug)) return wrong('Two need signals use the id \'' + s.slug + '\'.', at, 'slug');
    if (s.question.length < 10 || !s.question.endsWith('?')) return wrong('Need signal \'' + s.slug + '\' needs a question a website can answer, ending with \'?\'.', at, 'question');
    if (s.question.length > r.question) return wrong('Need signal \'' + s.slug + '\' has a question over ' + r.question + ' characters.', at, 'question');
    for (const [key, [low, high]] of Object.entries(r.texts)) {
      if (s[key].length < low || s[key].length > high) return wrong('Need signal \'' + s.slug + '\' needs ' + key + ' of ' + low + ' to ' + high + ' characters.', at, key);
    }
    if (s.polarity === 'need' && ![1, 2, 3].includes(s.points)) return wrong('Need signal \'' + s.slug + '\' is a sign of need, so give it points 1, 2 or 3.', at, 'points');
    if (s.polarity === 'met' && s.points !== 0) return wrong('Need signal \'' + s.slug + '\' says the need may already be met, so it has 0 points.', at, 'points');
    seen.add(s.slug);
  }
  if (!signals.some(s => s.polarity === 'need')) return wrong('At least one need signal must be a sign of need, not only a sign that it is met.');
  return null;
}

// A mistake said under the box it concerns, tied to it (aria-describedby, aria-invalid), never only in a toast that
// could sit over the Preview and save button. Typing in the box clears it.
let fieldErrors = 0;

function fieldError(control) {
  const said = h('p', { class: 'help field-error', id: 'field-error-' + (++fieldErrors), role: 'alert', hidden: true });
  const show = words => {
    said.textContent = words || '';
    said.hidden = !words;
    if (words) { control.setAttribute('aria-invalid', 'true'); control.setAttribute('aria-describedby', said.getAttribute('id')); }
    else { control.removeAttribute('aria-invalid'); control.removeAttribute('aria-describedby'); }
  };
  control.addEventListener('input', () => show(''));
  control.addEventListener('change', () => show(''));
  return { el: said, show: show };
}

function selectField(options, value, label) {
  const sel = h('select', { class: 'field', value: value, 'aria-label': label || null }, options.map(([v, l]) => h('option', { value: v, text: l })));
  return { input: sel, el: h('span', { class: 'select' }, sel, icon('chevron-down', 14)) };
}

function signalCard(sig) {
  const box = h('section', { class: 'signal' });
  const errors = {};
  const field = (words, el, wide, key) => {
    const control = el.tagName === 'SPAN' ? el.firstChild : el;   // a select sits in its chevron wrapper
    errors[key] = fieldError(control);
    errors[key].control = control;
    return h('div', { class: cls('signal-field', wide && 'wide') }, h('label', null, h('span', { class: 'signal-label', text: words }), el), errors[key].el);
  };
  const slug = h('input', { class: 'field', value: sig.slug || '', maxlength: 40, placeholder: 'voicemail_language' });
  const polarity = selectField(POLARITIES, sig.polarity || 'need');
  const points = selectField(POINTS, String(sig.points === undefined ? 2 : sig.points));
  const question = h('input', { class: 'field', value: sig.question || '', maxlength: 150, placeholder: 'Does the site ask callers to leave a message?' });
  const observable = h('input', { class: 'field', value: sig.observable || '', maxlength: 200, placeholder: 'Words such as leave a message' });
  const why = h('input', { class: 'field', value: sig.why || '', maxlength: 200 });
  polarity.input.addEventListener('change', () => {
    if (polarity.input.value === 'met') points.input.value = '0';
    else if (points.input.value === '0') points.input.value = '2';
  });
  box.showProblem = (key, words) => {
    Object.values(errors).forEach(e => e.show(''));
    if (key && errors[key]) { errors[key].show(words); errors[key].control.focus(); }
  };
  box.readSignal = () => ({ slug: String(slug.value || '').trim(), question: squash(question.value),
    observable: squash(observable.value), polarity: polarity.input.value, points: Number(points.input.value), why: squash(why.value) });
  const remove = button({ variant: 'icon', icon: 'trash-2', label: 'Remove signal', cls: 'signal-remove', onclick: () => box.remove() });
  return append(box, h('div', { class: 'signal-grid' },
    field('Short name', slug, false, 'slug'), field('Kind', polarity.el, false, 'polarity'), field('Points', points.el, false, 'points'), remove,
    field('Question about their website', question, true, 'question'), field('What on the site counts as evidence', observable, true, 'observable'),
    field('Why it suggests the need', why, true, 'why')));
}

function needsTab(d) {
  const set = d.needs || { signals: [], min_tier: 'any', offer: (d.checks && d.checks.offer) || '' };
  const list = h('div', { class: 'signals' });
  const addRow = sig => list.appendChild(signalCard(sig || { polarity: 'need', points: 2 }));
  (set.signals || []).forEach(addRow);
  const minTier = selectField(d.min_tiers.map(t => [t.key, t.label]), set.min_tier || 'any', 'Lowest need tier to email');
  const offer = h('input', { class: 'field', value: set.offer || '', maxlength: 300, 'aria-label': 'Your offer' });
  const add = button({ icon: 'plus', label: 'Add a signal', onclick: () => addRow() });
  // A mistake in the set as a whole (how many, none a sign of need) is said under the list, tied to Add a signal.
  const setError = h('p', { class: 'help field-error', id: 'needs-error', role: 'alert', hidden: true });
  const showSetError = words => {
    setError.textContent = words || '';
    setError.hidden = !words;
    if (words) add.setAttribute('aria-describedby', 'needs-error'); else add.removeAttribute('aria-describedby');
  };
  const save = button({ variant: 'primary', label: 'Preview and save' });
  save.addEventListener('click', () => busy(save, async () => {
    const boxes = Array.from(list.childNodes);
    const signals = boxes.map(box => box.readSignal());
    const problem = needsProblem(signals);
    boxes.forEach(box => box.showProblem(null));
    showSetError('');
    if (problem && problem.at !== null && boxes[problem.at]) { boxes[problem.at].showProblem(problem.field, problem.words); return; }
    if (problem) { showSetError(problem.words); add.focus(); return; }
    ran(await previewAndRun('save_needs', { signals: signals, min_tier: minTier.input.value, offer: offer.value }), 'Need signals saved.');
  }));
  return widgetCard({ icon: 'target', title: 'Need signals', badge: (set.signals || []).length, footnote: NEEDS_NOTE, body: h('div', { class: 'setup-stack' },
    (set.signals || []).length ? null : h('p', { class: 'muted', text: 'No need signals are saved yet. Add 3 to 8, or ask Claude to suggest them from your own site.' }),
    list, setError,
    h('label', { class: 'offer-field' }, h('span', { class: 'signal-label', text: 'Offer' }), offer),
    h('div', { class: 'signal-tools' }, add, h('span', { class: 'grow' }),
      h('label', { class: 'inline-field' }, h('span', { class: 'signal-label', text: 'Lowest tier to email' }), minTier.el), save)) });
}

function checksTab(d) {
  const ask = button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Ask Claude', onclick: () => askClaude('Set up my fit checks.') });
  if (!d.checks) return widgetCard({ icon: 'list-checks', title: 'Fit checks', body: emptyState({ title: 'No fit checks yet.', body: 'Ask Claude to “set up my fit checks”.' }) });
  return widgetCard({ icon: 'list-checks', title: 'Fit checks', flush: true, footnote: CHECKS_NOTE, right: ask, body: table([
    { label: 'Check', primary: true, render: c => c.question },
    { label: 'Role', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
    { label: 'From', render: c => (c.source === 'pattern' ? 'a winning pattern' : 'your offer') },
  ], d.checks.checks) });
}

const SETUP_VIEWS = { checklist: checklistTab, sending: sendingTab, needs: needsTab, checks: checksTab };

PAGES.setup = async function (parts) {
  const d = await readPage('setup');
  const tab = SETUP_VIEWS[(parts || [])[0]] ? parts[0] : 'checklist';
  return { prompts: SETUP_PROMPTS, surface: 'sunken', actions: [pauseResume(d.paused)],
    bar: underlineTabs('Setup', SETUP_TABS.map(([key, label]) => ({ label: label, href: '#setup/' + key, active: key === tab }))),
    body: h('div', { class: 'page-pad' }, SETUP_VIEWS[tab](d)) };
};
