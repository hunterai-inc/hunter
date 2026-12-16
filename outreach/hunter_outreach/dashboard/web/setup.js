// Setup: the checklist, sending settings, Gmail, the sending domain, need signals, fit checks, pause and resume.
// Every change is a preview, its sentence shown, and the owner's Confirm. Pause acts at once, as in chat.
'use strict';

function stepsView(d) {
  return h('div', null,
    table([
      { label: 'Step', render: s => s.label },
      { label: 'Done', render: s => (s.done ? tag('done', 'good') : tag('to do', 'warn')) },
      { label: 'Where', render: s => s.where },
    ], d.steps),
    h('p', { class: 'note', text: d.next }),
    d.checklist ? [h('h3', { text: 'Before you send cold email' }),
      h('ul', { class: 'plain' }, d.checklist.items.map(item => h('li', { text: item }))),
      h('p', { class: 'note', text: d.checklist.note })] : null);
}

function sendingView(d) {
  const pause = h('button', { type: 'button', class: 'btn danger', text: 'Pause sending now' });
  pause.addEventListener('click', () => busy(pause, async () => {
    const done = await call('hunter_app_pause', { reason: 'Paused from the dashboard' });
    toast('Sending is paused on the “' + done.workspace + '” workspace. Nothing is sent until you resume.', 'good');
    route();
  }));
  const resume = h('button', { type: 'button', class: 'btn primary', text: 'Resume sending' });
  resume.addEventListener('click', () => busy(resume, async () => {
    ran(await previewAndRun('resume_outreach', {}), 'Sending resumed.');
  }));
  return h('div', { class: 'toolbar' },
    d.paused ? tag('Paused: ' + d.paused, 'warn') : tag('Sending is on', 'good'),
    h('span', { class: 'muted', text: 'Sender: ' + (SENDER_WORDS[d.sender] || [d.sender])[0] }),
    h('span', { class: 'grow' }), d.paused ? resume : pause);
}

function settingsForm(d) {
  const s = Object.assign({}, d.defaults, d.settings || {});
  const ids = name => 'f-' + name;
  const input = (name, attrs) => h('input', Object.assign({ id: ids(name), name: name,
    value: s[name] === null || s[name] === undefined ? '' : s[name] }, attrs || {}));
  const f = {
    sender_name: input('sender_name', { maxlength: 100, autocomplete: 'name' }),
    address: input('address', { type: 'email', maxlength: 200, autocomplete: 'email' }),
    postal_address: input('postal_address', { maxlength: 300 }),
    daily_limit: input('daily_limit', { type: 'number', min: 1, max: d.max_daily, step: 1 }),
    hours_start: input('hours_start', { type: 'time' }),
    hours_end: input('hours_end', { type: 'time' }),
    timezone: input('timezone', { maxlength: 64, placeholder: 'America/Denver' }),
  };
  const signature = h('textarea', { id: ids('signature'), value: s.signature || '' });
  const smtp = h('input', { id: ids('smtp_check'), type: 'checkbox', checked: s.smtp_check !== false });
  const add = h('textarea', { id: ids('dnc-add'), placeholder: 'One address or domain a line' });
  const remove = h('textarea', { id: ids('dnc-remove'), placeholder: 'One entry a line, exactly as listed' });
  const label = (name, words) => h('label', { for: ids(name), text: words });
  const listed = (s.do_not_contact || []).length
    ? h('div', { class: 'mono', text: s.do_not_contact.join(', ') }) : h('span', { class: 'muted', text: 'Nobody yet.' });
  const save = h('button', { type: 'submit', class: 'btn primary', text: 'Preview and save' });
  const form = h('form', { class: 'form', novalidate: true },
    label('sender_name', 'Sender name'), f.sender_name,
    label('address', 'Gmail or Workspace address'), f.address,
    label('postal_address', 'Postal address (footer)'), h('div', null, f.postal_address,
      h('p', { class: 'note', text: 'Goes at the foot of every email Hunter sends, as the law in many places requires.' })),
    label('daily_limit', 'Daily limit (1 to ' + d.max_daily + ')'), f.daily_limit,
    label('hours_start', 'Sending from'), f.hours_start,
    label('hours_end', 'Sending until'), f.hours_end,
    label('timezone', 'Time zone'), f.timezone,
    label('signature', 'Signature'), signature,
    label('smtp_check', 'May ask a company’s mail server whether an address exists'), h('div', null, smtp,
      h('p', { class: 'note', text: 'When this is on, a company’s mail server sees your address. The preview says whether it is on.' })),
    h('label', { text: 'Do not contact' }), listed,
    label('dnc-add', 'Add to do not contact'), add,
    label('dnc-remove', 'Take off do not contact'), h('div', null, remove,
      h('p', { class: 'note', text: 'The list only grows unless you name an entry here; the preview names each one it would take off.' })),
    h('div', { class: 'form-actions' }, save));
  const lines = el => el.value.split('\n').map(x => x.trim()).filter(Boolean);
  form.addEventListener('submit', event => {
    event.preventDefault();
    busy(save, async () => {
      const inputs = {
        sender_name: f.sender_name.value, address: f.address.value, postal_address: f.postal_address.value,
        daily_limit: Number(f.daily_limit.value), hours_start: f.hours_start.value, hours_end: f.hours_end.value,
        timezone: f.timezone.value, signature: signature.value, smtp_check: smtp.checked,
      };
      if (lines(add).length) inputs.do_not_contact = lines(add);
      if (lines(remove).length) inputs.remove_from_do_not_contact = lines(remove);
      ran(await previewAndRun('save_outreach_settings', inputs), 'Settings saved.');
    });
  });
  return form;
}

function gmailView(d) {
  const g = d.gmail;
  return h('div', null,
    g.connected ? tag('Connected', 'good') : tag('Not connected', 'warn'),
    g.address ? h('p', { class: 'mono', text: g.address }) : null,
    g.connected ? null : h('p', { class: 'note', text: g.how }),
    g.connected ? null : h('p', { class: 'note', text: 'Say “Connect Gmail” to Claude.' }));
}

function domainView(d) {
  const x = d.domain;
  if (!x) return empty('Save the sending settings first: the domain is the address’s.');
  return h('div', null,
    h('div', { class: 'toolbar' }, h('span', { class: 'mono', text: x.domain }),
      x.ready ? tag('Ready', 'good') : tag('Not ready', 'warn'),
      h('span', { class: 'muted', text: x.checked_at ? 'checked ' + fmt.day(x.checked_at) : 'never checked' })),
    x.why ? h('p', { class: 'note', text: x.why }) : null,
    table([{ label: 'Record', render: r => r.name }, { label: 'Result', render: r => tag(r.status, r.status === 'ok' ? 'good' : 'warn') }],
      x.results, { empty: 'No check yet.' }),
    h('p', { class: 'note', text: 'To check it again, say “check my sending domain” to Claude.' }));
}

const POLARITIES = [['need', 'Need: a sign of the problem'], ['met', 'Met: they already have it']];
const POINTS = [['1', '1: weak context'], ['2', '2: makes the need likely'], ['3', '3: direct evidence'], ['0', '0: for a met signal']];

function signalRow(sig) {
  const box = h('div', { class: 'signal' });
  const field = (words, el, cls) => h('label', { class: cls }, h('span', { class: 'note', text: words }), el);
  const slug = h('input', { class: 'field', value: sig.slug || '', maxlength: 40, placeholder: 'voicemail_language' });
  const polarity = h('select', { class: 'field', value: sig.polarity || 'need' }, POLARITIES.map(([v, l]) => h('option', { value: v, text: l })));
  const points = h('select', { class: 'field', value: String(sig.points === undefined ? 2 : sig.points) }, POINTS.map(([v, l]) => h('option', { value: v, text: l })));
  const question = h('input', { class: 'field', value: sig.question || '', maxlength: 150, placeholder: 'Does the site ask callers to leave a message?' });
  const observable = h('input', { class: 'field', value: sig.observable || '', maxlength: 200, placeholder: 'Words such as leave a message' });
  const why = h('input', { class: 'field', value: sig.why || '', maxlength: 200 });
  polarity.addEventListener('change', () => {
    if (polarity.value === 'met') points.value = '0';
    else if (points.value === '0') points.value = '2';
  });
  box.readSignal = () => ({ slug: slug.value.trim(), question: question.value.trim(), observable: observable.value.trim(),
    polarity: polarity.value, points: Number(points.value), why: why.value.trim() });
  return append(box, [
    field('Short name', slug, 'third'), field('Kind', polarity, 'third'), field('Points', points, 'third'),
    field('Question about their website', question, 'full'),
    field('What on the site counts as evidence', observable, 'full'),
    field('Why it suggests the need', why, 'full'),
    h('div', { class: 'full' }, h('button', { type: 'button', class: 'btn', text: 'Remove', onclick: () => box.remove() })),
  ]);
}

function needsEditor(d) {
  const set = d.needs || { signals: [], min_tier: 'any', offer: (d.checks && d.checks.offer) || '' };
  const list = h('div', { class: 'signals' });
  const addRow = sig => list.appendChild(signalRow(sig || { polarity: 'need', points: 2 }));
  (set.signals || []).forEach(addRow);
  const minTier = h('select', { class: 'field', 'aria-label': 'Lowest need tier to email', value: set.min_tier || 'any' },
    d.min_tiers.map(t => h('option', { value: t.key, text: t.label })));
  const offer = h('input', { class: 'field', value: set.offer || '', maxlength: 300, 'aria-label': 'Your offer' });
  const save = h('button', { type: 'button', class: 'btn primary', text: 'Preview and save' });
  save.addEventListener('click', () => busy(save, async () => {
    const signals = Array.from(list.children).map(box => box.readSignal());
    ran(await previewAndRun('save_needs', { signals: signals, min_tier: minTier.value, offer: offer.value }), 'Need signals saved.');
  }));
  return h('div', null,
    h('p', { class: 'note', text: 'Each signal is one sign, on a company’s own website, that it has the problem your offer solves. Keep 3 to 8, at least one “need”; a “met” signal (they already have it) helps too. Saving them holds no email for need evidence unless you raise the lowest tier to email, but a company whose site must be read again has its fit checked again in full, and its email waits for that.' }),
    list,
    h('div', { class: 'toolbar' },
      h('button', { type: 'button', class: 'btn', text: 'Add a signal', onclick: () => addRow() }),
      h('span', { class: 'grow' }),
      h('span', { class: 'muted', text: 'Offer' }), offer,
      h('span', { class: 'muted', text: 'Lowest tier to email' }), minTier,
      save));
}

function fitChecksView(d) {
  if (!d.checks) return empty('No fit checks yet. Ask Claude to “set up my fit checks”.');
  return h('div', null,
    table([
      { label: 'Check', render: c => c.question },
      { label: 'Role', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
      { label: 'From', render: c => (c.source === 'pattern' ? 'a winning pattern' : 'your offer') },
    ], d.checks.checks),
    h('p', { class: 'note', text: 'To change the checks, ask Claude: changing them pauses cold email until every company is checked again.' }));
}

PAGES.setup = async function () {
  const d = await readPage('setup');
  return h('div', { class: 'grid' },
    widget('Setup', stepsView(d), { wide: true }),
    widget('Sending', sendingView(d), { wide: true }),
    widget('Sending settings', settingsForm(d), { wide: true }),
    widget('Gmail', gmailView(d)),
    widget('Sending domain', domainView(d)),
    widget('Need signals', needsEditor(d), { wide: true }),
    widget('Fit checks', fitChecksView(d), { wide: true }));
};
