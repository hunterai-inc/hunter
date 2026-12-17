// Setup (visual spec 3.8): getting ready to send, sending, need signals and fit checks. Every change to what Hunter
// sends is a preview, its sentence shown, and the owner's Confirm. Pause acts at once, as in chat. The mailbox is
// connected here, in the dashboard window only: inside Claude the card sends the owner there, and nothing secret is
// ever typed into a view inside the chat.
'use strict';

const SETUP_TABS = [['checklist', 'Checklist'], ['sending', 'Sending'], ['needs', 'Need signals'], ['checks', 'Fit checks']];
const SETUP_PROMPTS = ['Check my sending domain', 'Set up my fit checks', 'Make a plan'];
const STEP_ASK = { checks: 'Set up my fit checks.', target: 'Make a plan.' };
const DOMAIN_ASK = 'Check my sending domain.';
const DASHBOARD_ASK = 'Open the Hunter dashboard.';
const SECOND_DOMAIN_TIP = 'Tip: send cold email from a second domain (like getacme.com), not your main one, so a complaint never touches your main email.';
const NEEDS_NOTE = 'Each signal is one sign, on a company’s own website, that it has the problem your offer solves. Keep 3 to 8, at least one “need”; a “met” signal (they already have it) helps too. Saving them holds no email for need evidence unless you raise the lowest tier to email, but a company whose site must be read again has its fit checked again in full, and its email waits for that.';
const CHECKS_NOTE = 'To change the checks, ask Claude: changing them pauses cold email until every company is checked again.';
const KIND_WORDS = { google: 'Google', microsoft: 'Microsoft', smtp: 'Other email' };
const SIGN_IN_NAMES = { google: 'Google', microsoft: 'Microsoft' };
// The four steps done on this page, in order; the rest of d.steps are done with Claude.
const READY_STEPS = ['mailbox', 'settings', 'domain', 'sender_started'];
// Where the owner makes their own sign-in app. Every Google and Microsoft page this page links to is here.
const OWN_APP_LINKS = {
  googleProject: 'https://console.cloud.google.com/projectcreate',
  gmailApi: 'https://console.cloud.google.com/apis/library/gmail.googleapis.com',
  googleScreen: 'https://console.cloud.google.com/auth/overview',
  googleAudience: 'https://console.cloud.google.com/auth/audience',
  googleClient: 'https://console.cloud.google.com/auth/clients/create',
  microsoftRegister: 'https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/CreateApplicationBlade',
};
const walkMeThrough = name => 'Help me set up my ' + name + ' sign-in app for Hunter, step by step, in the browser pane.';

// Hidden through the property, not h()'s attribute: the render tests' stand-in DOM reads only the property.
function hide(el) { el.hidden = true; return el; }

// A line under a control for what went wrong (role=alert), or for what is happening (role=status).
function sayLine(role) {
  const line = hide(h('p', { class: cls('help', role === 'alert' && 'field-error'), role: role }));
  line.say = words => { line.textContent = words || ''; line.hidden = !words; };
  return line;
}

function sayError(line, err) {
  if (err instanceof SignedOut || err instanceof Unreachable) { failed(err); return; }
  line.say((err && err.message) || String(err));
}

// A Google or Microsoft page, in a new tab. Inside Claude the dashboard's own link handler opens it with openLink.
function outLink(url, words) {
  return h('a', { class: 'out-link', href: url, target: '_blank', rel: 'noopener' }, h('span', { text: words }), icon('arrow-up-right', 12));
}

const strong = words => h('strong', { text: words });

function stackField(words, input) {
  return h('label', { class: 'stack-field' }, h('span', { class: 'signal-label', text: words }), input);
}

// ── Getting ready to send ──

// Where the mailbox stands. Hunter counts it connected only once saved settings carry its address, so a mailbox
// just signed in waits for the sending details ('signed_in'); one whose saved address matches but which no longer
// connects has lost its sign-in ('lost').
function mailboxState(d) {
  const m = d.mailbox || {};
  if (m.connected) return 'connected';
  if (!m.address) return 'none';
  const saved = String((d.settings && d.settings.address) || '').trim().toLowerCase();
  return saved === String(m.address).toLowerCase() ? 'lost' : 'signed_in';
}

// d.steps as this page shows them: a mailbox just signed in is done here, and the details wait for its address.
function readySteps(d) {
  const state = mailboxState(d);
  return d.steps.map(s => {
    if (s.key === 'mailbox') return Object.assign({}, s, { done: state === 'connected' || state === 'signed_in' });
    if (s.key === 'settings' && state === 'signed_in') return Object.assign({}, s, { done: false });
    return s;
  });
}

// A step that is not open is one line: done (with Change, which opens it), or still to come.
function stepLine(step, summary, reopen) {
  return h('section', { class: cls('widget', 'step-card', step.done ? 'done' : 'waiting') },
    h('div', { class: 'widget-head step-done' }, icon(step.done ? 'circle-check' : 'circle-dashed', 16),
      h('h2', { class: 'widget-title', text: step.label }),
      step.done ? chip('Done', 'green') : null,
      step.done && summary ? h('span', { class: 'step-summary', text: summary }) : null,
      h('span', { class: 'grow' }),
      step.done ? button({ variant: 'ghost', size: 'xs', label: 'Change', onclick: reopen }) : null));
}

// One sign-in at a time is followed, however often the page is drawn while it waits.
let signingIn = null;

function followSignIn() {
  if (!signingIn) {
    signingIn = (async () => {
      for (;;) {
        await new Promise(resolve => setTimeout(resolve, HUNTER.timeouts.poll));
        const st = await mailboxCall('sign_in');
        if (st.state !== 'waiting') return st;
      }
    })().finally(() => { signingIn = null; });
  }
  return signingIn;
}

// `failed(kind)` is called when the sign-in does not connect, so the card can offer to change the sign-in app.
async function signIn(kind, said, status, failed) {
  said.say('');
  failed(null);
  let st;
  try {
    st = await mailboxCall('sign_in', { kind: kind });
    status.say(st.message);
    if (st.state === 'waiting') st = await followSignIn();
  } catch (err) {
    status.say('');
    sayError(said, err);
    failed(kind);
    return;
  }
  status.say('');
  if (st.state === 'connected') { toast(st.message || 'Connected.', 'good'); route(); return; }
  said.say(st.message || 'The ' + SIGN_IN_NAMES[kind] + ' sign-in did not finish. Try again.');
  failed(kind);
}

// The owner's own sign-in app: the steps, two boxes to paste into, and Save. The secret box is emptied after every
// Save, whatever the answer.
function ownAppPanel(o) {
  const said = sayLine('alert');
  const save = button({ variant: 'primary', label: 'Save' });
  save.addEventListener('click', () => busy(save, async () => {
    said.say('');
    try {
      await mailboxCall('own_app', Object.assign({ kind: o.kind }, o.read()));
    } catch (err) {
      sayError(said, err);
      return;
    } finally {
      o.clear();
    }
    toast('Your ' + o.name + ' sign-in app is saved.', 'good');
    route();
  }));
  return h('div', { class: 'own-app' },
    h('p', { class: 'strong', text: 'Set up your own ' + o.name + ' sign-in' }),
    h('p', { class: 'muted', text: 'Hunter signs in through a sign-in app you make in your own ' + o.name + ' account. Nobody has to approve it, and it takes about 5 minutes.' }),
    o.head || null,
    h('ol', { class: 'own-steps' }, o.steps.map(parts => h('li', null, parts))),
    o.note || null,
    h('div', { class: 'own-app-fields' }, o.fields.map(([words, input]) => stackField(words, input))),
    said,
    h('div', { class: 'own-app-foot' }, save,
      button({ variant: 'ghost', icon: 'message-circle', label: 'Have Claude walk me through it', onclick: () => askClaude(walkMeThrough(o.name)) })));
}

function googlePanel() {
  const forWorkspace = h('span', null, ' For the audience, choose ', strong('Internal'), '.');
  const forGmail = hide(h('span', null, ' For the audience, choose ', strong('External'), '. Then, on the ',
    outLink(OWN_APP_LINKS.googleAudience, 'Audience page'), ', click ', strong('Publish app'), ': an app left in Testing signs you out every 7 days.'));
  const note = hide(h('p', { class: 'help', text: 'Google will warn that the app isn’t verified: it is your own app, so choose Advanced → Go to Hunter.' }));
  const choice = h('div', { class: 'chip-set own-app-choice', role: 'group', 'aria-label': 'Your Google account' },
    chipGroup([{ key: 'workspace', label: 'Company email on Google Workspace' }, { key: 'gmail', label: 'An @gmail.com address' }], 'workspace', key => {
      forWorkspace.hidden = key !== 'workspace';
      forGmail.hidden = key === 'workspace';
      note.hidden = key === 'workspace';
    }));
  const id = h('input', { id: 'f-google-client-id', class: 'field', autocomplete: 'off', spellcheck: 'false', placeholder: '123456789-abc123.apps.googleusercontent.com' });
  const secret = h('input', { id: 'f-google-client-secret', class: 'field', type: 'password', autocomplete: 'off', spellcheck: 'false' });
  return ownAppPanel({ kind: 'google', name: 'Google', head: choice, note: note,
    steps: [
      ['Create a Google Cloud project named Hunter: ', outLink(OWN_APP_LINKS.googleProject, 'New project'), '.'],
      ['Turn on the Gmail API: open ', outLink(OWN_APP_LINKS.gmailApi, 'Gmail API'), ' and click ', strong('Enable'), '.'],
      ['Set up the sign-in screen: open ', outLink(OWN_APP_LINKS.googleScreen, 'Google Auth Platform'), ' and click ', strong('Get started'),
        '. Enter Hunter as the app name and your own email.', forWorkspace, forGmail],
      ['Create the sign-in client: open ', outLink(OWN_APP_LINKS.googleClient, 'Create client'), ', choose ', strong('Desktop app'), ', click ',
        strong('Create'), ', then copy the Client ID and the Client secret.'],
      ['Paste the ', strong('Client ID'), ' and the ', strong('Client secret'), ' below, then click ', strong('Save'), '. This card then shows Sign in with Google.'],
    ],
    fields: [['Client ID', id], ['Client secret', secret]],
    read: () => ({ client_id: id.value.trim(), client_secret: secret.value }),
    clear: () => { secret.value = ''; } });
}

function microsoftPanel() {
  const id = h('input', { id: 'f-ms-client-id', class: 'field', autocomplete: 'off', spellcheck: 'false', placeholder: '1b2c3d4e-5f60-7182-93a4-b5c6d7e8f901' });
  const tenant = h('input', { id: 'f-ms-tenant-id', class: 'field', autocomplete: 'off', spellcheck: 'false' });
  return ownAppPanel({ kind: 'microsoft', name: 'Microsoft',
    steps: [
      ['Register an app named Hunter: open ', outLink(OWN_APP_LINKS.microsoftRegister, 'App registrations'), '. Choose ',
        strong('Accounts in this organizational directory only'), '. Under Redirect URI, choose ', strong('Public client/native (mobile & desktop)'),
        ' and enter ', h('code', { text: 'http://localhost:8766' }), '. Click ', strong('Register'), '.'],
      ['On the app’s ', strong('Authentication'), ' page, set ', strong('Allow public client flows'), ' to ', strong('Yes'), ', then click ', strong('Save'), '.'],
      ['Under ', strong('API permissions'), ', add these Microsoft Graph delegated permissions: Mail.ReadWrite, Mail.Send, User.Read and offline_access. If your company needs an admin to approve them, ask your IT team.'],
      ['On the app’s ', strong('Overview'), ' page, copy the ', strong('Application (client) ID'), ' and the ', strong('Directory (tenant) ID'),
        ', paste them below, and click ', strong('Save'), '.'],
    ],
    fields: [['Application (client) ID', id], ['Directory (tenant) ID', tenant]],
    read: () => ({ client_id: id.value.trim(), tenant_id: tenant.value.trim() }),
    clear: () => {} });
}

// Any other provider: the address finds its mail servers, then an app password is tested before it is kept. The
// password box is emptied after every Connect, whatever the answer.
function otherEmailForm() {
  const address = h('input', { id: 'f-mail-address', class: 'field', type: 'email', autocomplete: 'email', maxlength: 200, placeholder: 'you@company.com' });
  const password = h('input', { id: 'f-mail-password', class: 'field', type: 'password', autocomplete: 'new-password', maxlength: 200 });
  const servers = {
    smtp_host: h('input', { id: 'f-smtp_host', class: 'field', autocomplete: 'off', spellcheck: 'false' }),
    smtp_port: h('input', { id: 'f-smtp_port', class: 'field', type: 'number', min: 1, max: 65535, inputmode: 'numeric', value: '587' }),
    imap_host: h('input', { id: 'f-imap_host', class: 'field', autocomplete: 'off', spellcheck: 'false' }),
    imap_port: h('input', { id: 'f-imap_port', class: 'field', type: 'number', min: 1, max: 65535, inputmode: 'numeric', value: '993' }),
  };
  const serverBox = hide(h('div', { class: 'mail-servers' },
    stackField('Sending server (SMTP)', servers.smtp_host), stackField('Port', servers.smtp_port),
    stackField('Reading server (IMAP)', servers.imap_host), stackField('Port', servers.imap_port)));
  const provider = hide(h('p', { class: 'help' }));
  const note = sayLine('status');
  const said = sayLine('alert');
  const connect = button({ variant: 'primary', label: 'Connect' });
  let blocked = false;
  let lookup = Promise.resolve();
  // Each lookup empties the server boxes, so no host from the last address is kept, and only the latest lookup's
  // answer is used: an earlier one that comes back late is dropped.
  let lookups = 0;
  const findServers = async () => {
    const mine = ++lookups;
    const typed = address.value.trim();
    said.say(''); note.say(''); clear(provider).hidden = true;
    servers.smtp_host.value = ''; servers.imap_host.value = '';
    servers.smtp_port.value = '587'; servers.imap_port.value = '993';
    blocked = false; connect.disabled = false;
    if (!typed) return;
    let found;
    try { found = await mailboxCall('servers', { address: typed }); } catch (err) { if (mine === lookups) sayError(said, err); return; }
    if (mine !== lookups) return;
    if (found.use === 'password') {
      Object.entries(servers).forEach(([key, input]) => { input.value = String(found[key] === null || found[key] === undefined ? '' : found[key]); });
      serverBox.hidden = true;
      append(provider, found.app_password_url
        ? ['Use an app password, not your usual password. ', outLink(found.app_password_url, 'Make an app password at ' + found.provider_name)]
        : 'Found the mail servers for ' + found.provider_name + '.');
      provider.hidden = false;
    } else if (found.use === 'microsoft' || found.use === 'unsupported') {
      blocked = true;
      connect.disabled = true;
      note.say(found.message);
    } else {
      serverBox.hidden = false;
      note.say(found.message);
    }
  };
  address.addEventListener('change', () => { lookup = findServers(); });
  const submit = () => busy(connect, async () => {
    await lookup;
    if (blocked) return;
    said.say('');
    const given = { address: address.value.trim(), password: password.value };
    Object.entries(servers).forEach(([key, input]) => { given[key] = String(input.value || '').trim(); });
    try {
      await mailboxCall('password', given);
    } catch (err) {
      sayError(said, err);
      return;
    } finally {
      password.value = '';
    }
    toast('Connected as ' + given.address + '.', 'good');
    route();
  });
  connect.addEventListener('click', submit);
  password.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); submit(); }
  });
  return h('div', { class: 'mail-form' },
    h('p', { class: 'muted', text: 'Hunter checks that it can send and read with the password before it keeps it, and keeps it only on this computer.' }),
    stackField('Email address', address), provider, note, serverBox,
    stackField('App password', password), said, h('div', null, connect));
}

function mailboxCard(d, step) {
  const m = d.mailbox;
  const title = { icon: 'mail', title: step.label, cls: 'step-card' };
  const state = mailboxState(d);
  const known = state === 'connected' || state === 'signed_in';
  const connectedAs = known ? h('p', null, m.address ? ['Connected as ', strong(m.address)] : 'Connected.',
    m.kind ? h('span', { class: 'muted', text: ' · ' + KIND_WORDS[m.kind] }) : null) : null;
  if (HUNTER.mode === 'app') {
    return widgetCard(Object.assign(title, { body: h('div', { class: 'setup-stack' }, connectedAs,
      h('p', { text: known ? 'To use a different mailbox, open the dashboard window.' : IN_DASHBOARD }),
      h('div', null, button({ label: 'Open the dashboard window', onclick: () => askClaude(DASHBOARD_ASK) }))) }));
  }
  if (known) {
    const other = button({ variant: 'ghost', size: 'xs', label: 'Use a different mailbox' });
    other.addEventListener('click', () => busy(other, async () => { await mailboxCall('disconnect', {}); route(); }));
    return widgetCard(Object.assign(title, { body: h('div', { class: 'setup-stack' }, connectedAs, h('div', null, other)) }));
  }
  const said = sayLine('alert');
  const status = sayLine('status');
  const slot = hide(h('div', { class: 'mail-panel' }));
  const toggles = {};
  let showing = null;
  const show = (key, make) => {
    showing = showing === key ? null : key;
    clear(slot).hidden = !showing;
    if (showing) slot.appendChild(make());
    Object.entries(toggles).forEach(([k, b]) => b.setAttribute('aria-expanded', k === showing ? 'true' : 'false'));
  };
  const panel = kind => (kind === 'google' ? googlePanel : microsoftPanel);
  // A wrong sign-in app is put right here: the same guided panel opens from beside the sign-in button, and from
  // beside a failed sign-in's message.
  const changeApp = kind => {
    const b = button({ variant: 'ghost', size: 'xs', label: 'Change sign-in app', onclick: () => show(kind, panel(kind)) });
    b.setAttribute('aria-label', 'Change the ' + SIGN_IN_NAMES[kind] + ' sign-in app');
    return b;
  };
  const fix = h('span', { class: 'mail-fix' });
  const failed = kind => { clear(fix); if (kind && SIGN_IN_NAMES[kind]) fix.appendChild(changeApp(kind)); };
  const choice = kind => {
    const name = SIGN_IN_NAMES[kind];
    if (!m[kind + '_ready']) {
      return (toggles[kind] = button({ label: 'Set up ' + name + ' sign-in', onclick: () => show(kind, panel(kind)) }));
    }
    const b = button({ label: 'Sign in with ' + name });
    b.addEventListener('click', () => busy(b, () => signIn(kind, said, status, failed)));
    return h('span', { class: 'mail-choice' }, b, (toggles[kind] = changeApp(kind)));
  };
  const buttons = [choice('google'), choice('microsoft'), (toggles.smtp = button({ label: 'Other email', onclick: () => show('smtp', otherEmailForm) }))];
  Object.values(toggles).forEach(b => b.setAttribute('aria-expanded', 'false'));
  // Drawn again while a sign-in waits in the browser: say so, and read the page again once it ends.
  const sign = m.sign_in || {};
  if (sign.state === 'waiting') {
    status.say(sign.message);
    if (!signingIn) followSignIn().then(() => route(), () => route());
  } else if (sign.state === 'failed') {
    said.say(sign.message);
    if (m[sign.kind + '_ready']) failed(sign.kind);
  }
  return widgetCard(Object.assign(title, { body: h('div', { class: 'setup-stack' },
    state === 'lost' ? caveat('The sign-in for ' + m.address + ' no longer works. Connect it again.') : null,
    h('p', { class: 'muted', text: 'Hunter sends from your own mailbox and reads its replies there.' }),
    h('div', { class: 'mail-choices' }, buttons), status, h('div', { class: 'mail-failed' }, said, fix),
    h('p', { class: 'help', text: SECOND_DOMAIN_TIP }), slot) }));
}

function detailsCard(d, step) {
  return settingsCard(d, { title: step.label, checkDomain: true });
}

function domainCheckButton(d) {
  if (!d.domain) return null;
  if (HUNTER.mode === 'app') {
    return button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Check it in chat', onclick: () => askClaude(DOMAIN_ASK) });
  }
  const b = button({ variant: 'ghost', size: 'xs', label: d.domain.checked_at ? 'Check again' : 'Check now' });
  b.addEventListener('click', () => busy(b, async () => { await mailboxCall('domain_check', {}); route(); }));
  return b;
}

function domainCard(d, step) {
  return widgetCard({ icon: 'globe', title: step.label, cls: 'step-card', footnote: d.domain && d.domain.why,
    body: h('div', { class: 'setup-stack' }, domainBody(d), h('div', null, domainCheckButton(d))) });
}

function startCard(d, step) {
  const rule = 'Hunter sends only the emails you approve, within your daily limit and sending hours.';
  if (d.sender === 'current') {
    return widgetCard({ icon: 'send', title: step.label, cls: 'step-card', body: h('div', { class: 'setup-stack' },
      h('div', null, chip('Sending is on', 'green')), h('p', { class: 'muted', text: rule })) });
  }
  const start = button({ variant: 'primary', icon: 'play', label: 'Start sending' });
  start.addEventListener('click', () => busy(start, async () => ran(await previewAndRun('start_sender', {}), 'Sending started.')));
  return widgetCard({ icon: 'send', title: step.label, cls: 'step-card', body: h('div', { class: 'setup-stack' },
    d.sender === 'stale' ? caveat('The sender stopped. Start it again.') : null,
    h('p', { class: 'muted', text: 'Hunter’s sender runs on this computer. ' + rule }), h('div', null, start)) });
}

const READY_CARDS = { mailbox: mailboxCard, settings: detailsCard, domain: domainCard, sender_started: startCard };

function stepSummary(d, key) {
  if (key === 'mailbox') return d.mailbox.address || '';
  if (key === 'settings') return d.settings ? d.settings.sender_name || '' : '';
  if (key === 'domain') return d.domain ? d.domain.domain : '';
  return '';
}

// The four steps of this page as cards: the chosen one, else the first not done, is open; the rest are one line.
function getReadyFlow(d, chosen, reopen) {
  const all = readySteps(d);
  const steps = READY_STEPS.map(key => all.find(s => s.key === key)).filter(Boolean);
  const first = steps.find(s => !s.done);
  const open = chosen || (first ? first.key : null);
  return steps.map(s => (s.key === open ? READY_CARDS[s.key](d, s) : stepLine(s, stepSummary(d, s.key), () => reopen(s.key))));
}

function checklistTab(d) {
  const done = readySteps(d).filter(s => s.done).length;
  const flow = h('div', { class: 'ready-flow' });
  const draw = key => append(clear(flow), getReadyFlow(d, key, draw));
  draw(null);
  const later = d.steps.filter(s => !READY_STEPS.includes(s.key)).map(s => h('div', { class: cls('step-row', s.done && 'done') },
    icon(s.done ? 'circle-check' : 'circle-dashed', 18),
    h('div', { class: 'grow cell-two' }, h('span', { class: 'step-label', text: s.label }), h('span', { class: 'sub', text: s.done ? 'Done' : s.where })),
    s.done ? null : button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Ask Claude', onclick: () => askClaude(STEP_ASK[s.key] || s.label) })));
  return [
    widgetCard({ icon: 'list-checks', title: 'Get ready to send', body:
      h('div', { class: 'today-bar' }, h('p', { class: 'group-label num', text: done + ' of ' + d.steps.length + ' steps done' }),
        segBar([{ label: 'Done', count: done, dot: 'green' }], d.steps.length, { title: 'Steps done' })) }),
    flow,
    later.length ? widgetCard({ icon: 'message-circle', title: 'Then, with Claude', body: h('div', { class: 'list' }, later) }) : null,
    d.checklist ? widgetCard({ icon: 'shield-check', title: 'Before you send cold email', footnote: d.checklist.note,
      body: h('ul', { class: 'checks' }, d.checklist.items.map(item => h('li', null, icon('check', 14), h('span', { text: item })))) }) : null,
  ];
}

function domainBody(d) {
  const x = d.domain;
  if (!x) return emptyState({ title: 'Save the sending settings first: the domain is the address’s.' });
  const head = h('div', { class: 'domain-head' }, h('span', { class: 'strong', text: x.domain }), x.ready ? chip('Ready', 'green') : chip('Not ready', 'amber'),
    h('span', { class: 'muted', text: x.checked_at ? 'Checked ' + fmt.day(x.checked_at) : 'Never checked' }));
  if (!(x.results || []).length) {
    return [head, h('p', { class: 'muted', text: 'No check yet: it reads the domain’s mail records (MX, SPF, DKIM, DMARC) and blocklists.' })];
  }
  return [head, table([{ label: 'Record', render: r => r.name }, { label: 'Result', render: r => chip(r.status === 'ok' ? 'OK' : sentence(fmt.words(r.status)), r.status === 'ok' ? 'green' : 'amber') }], x.results)];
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

const CURRENCIES = ['USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF', 'JPY', 'SEK', 'NOK', 'DKK', 'INR', 'SGD', 'ZAR', 'BRL', 'MXN'];

// Every time zone this browser knows, the saved one first in the list if it knows it not.
function zoneOptions(saved) {
  let zones = [];
  try { zones = Intl.supportedValuesOf('timeZone'); } catch (e) { zones = []; }
  if (saved && !zones.includes(saved)) zones = [saved].concat(zones);
  return zones.map(z => [z, z.replace(/_/g, ' ')]);
}

function guessZone() { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { return ''; } }

// The sending settings. No <form>: inside a sandboxed frame a submit may never fire, so Save is a button with a click
// handler, and Enter in a one-line box does the same. The connected mailbox's address is the sending address and is
// not typed; its name fills Sender name until settings are first saved. o: { title, checkDomain } (the Setup flow's
// card checks the domain after a save, so its step is up to date).
function settingsCard(d, o) {
  const opts = o || {};
  const m = d.mailbox || {};
  const s = Object.assign({}, d.defaults, d.settings || {});
  if (!d.settings && m.display_name) s.sender_name = m.display_name;
  if (m.address) s.address = m.address;
  const id = name => 'f-' + name;
  const field = (name, attrs) => h('input', Object.assign({ id: id(name), name: name, class: 'field',
    value: s[name] === null || s[name] === undefined ? '' : s[name] }, attrs || {}));
  const f = {
    sender_name: field('sender_name', { maxlength: 100, autocomplete: 'name' }),
    address: field('address', { type: 'email', maxlength: 200, autocomplete: 'email', readonly: m.address ? true : null }),
    postal_address: field('postal_address', { maxlength: 300 }),
    daily_limit: field('daily_limit', { type: 'number', min: 1, max: d.max_daily, step: 1, inputmode: 'numeric' }),
    hours_start: field('hours_start', { type: 'time' }),
    hours_end: field('hours_end', { type: 'time' }),
  };
  const zone = selectField(zoneOptions(s.timezone), s.timezone || guessZone(), 'Time zone');
  zone.input.setAttribute('id', id('timezone'));
  // Currency: only an owner's choice, never assumed. Shown once Hunter keeps it (settings.currency).
  const keepsCurrency = 'currency' in s || d.currency !== undefined;
  const savedCurrency = String(s.currency || d.currency || '').toUpperCase();
  const currency = keepsCurrency ? selectField([['', 'Not set: plain numbers']].concat((CURRENCIES.includes(savedCurrency) || !savedCurrency ? [] : [savedCurrency])
    .concat(CURRENCIES).map(c => [c, c])), savedCurrency, 'Currency') : null;
  if (currency) currency.input.setAttribute('id', id('currency'));
  const signature = h('textarea', { id: id('signature'), class: 'field', rows: 3, value: s.signature || '' });
  const smtp = toggle({ id: id('smtp_check'), checked: s.smtp_check !== false });
  const add = h('textarea', { id: id('dnc-add'), class: 'field', rows: 2, placeholder: 'One address or domain a line' });
  const remove = h('textarea', { id: id('dnc-remove'), class: 'field', rows: 2, placeholder: 'One entry a line, exactly as listed' });
  const label = (name, words) => h('label', { for: id(name), text: words });
  const help = words => h('p', { class: 'help', text: words });
  const limitError = h('p', { class: 'help field-error', id: id('daily_limit-error'), role: 'alert', hidden: true });
  f.daily_limit.setAttribute('aria-describedby', id('daily_limit-error'));
  const dnc = { role: 'group', 'aria-labelledby': id('dnc-label') };
  const listed = (s.do_not_contact || []).length ? h('div', Object.assign({ class: 'chips' }, dnc), s.do_not_contact.map(x => chip(x)))
    : h('span', Object.assign({ class: 'missing chips', text: 'Nobody yet.' }, dnc));
  const save = button({ variant: 'primary', label: 'Preview and save' });
  const panel = h('div', { class: 'settings-form' },
    h('div', { class: 'form-grid' },
      label('sender_name', 'Sender name'), f.sender_name,
      label('address', 'Sending address'), m.address ? h('div', null, f.address, help('The mailbox you connected. To send from another, use a different mailbox under Connect your mailbox.')) : f.address,
      label('postal_address', 'Postal address (footer)'), h('div', null, f.postal_address, help('Goes at the foot of every email Hunter sends, as the law in many places requires.')),
      label('daily_limit', 'Daily limit (1 to ' + d.max_daily + ')'), h('div', { class: 'narrow' }, f.daily_limit, limitError),
      label('hours_start', 'Sending from'), h('div', { class: 'narrow' }, f.hours_start),
      label('hours_end', 'Sending until'), h('div', { class: 'narrow' }, f.hours_end),
      label('timezone', 'Time zone'), h('div', { class: 'narrow' }, zone.el),
      currency ? label('currency', 'Currency') : null,
      currency ? h('div', { class: 'narrow' }, currency.el, help('Deal amounts on Home and Opportunities show in it. Not set: plain numbers.')) : null,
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
  const submit = () => {
    let limit;
    // Said beside the box, not in a toast: a toast would sit over this button.
    try { limit = dailyLimit(f.daily_limit, d.max_daily); } catch (err) { showLimit(err.message); f.daily_limit.focus(); return; }
    showLimit('');
    busy(save, async () => {
      const inputs = {
        sender_name: f.sender_name.value, address: f.address.value, postal_address: f.postal_address.value,
        daily_limit: limit, hours_start: f.hours_start.value, hours_end: f.hours_end.value,
        timezone: zone.input.value, signature: signature.value, smtp_check: !!smtp.input.checked,
      };
      if (currency) inputs.currency = currency.input.value;
      if (lines(add).length) inputs.do_not_contact = lines(add);
      if (lines(remove).length) inputs.remove_from_do_not_contact = lines(remove);
      const result = await previewAndRun('save_outreach_settings', inputs);
      if (result && opts.checkDomain && HUNTER.mode !== 'app') {
        // The domain step follows the address just saved. A check that fails is said; the settings are saved anyway.
        try { await mailboxCall('domain_check', {}); } catch (err) { if (err instanceof SignedOut || err instanceof Unreachable) throw err; toast(err.message, 'bad'); }
      }
      ran(result, 'Settings saved.');
    });
  };
  save.addEventListener('click', submit);
  Object.values(f).forEach(input => input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); submit(); }
  }));
  return widgetCard({ icon: 'sliders-horizontal', title: opts.title || 'Sending settings', flush: true, cls: 'settings-card', body: panel });
}

// One sending status, said once: paused, not sending yet (and the first thing missing), or sending.
function sendingStatus(d) {
  if (d.paused) return chip('Paused: ' + d.paused, 'amber');
  if (!d.settings) return chip('Not sending yet: save the sending settings', 'amber');
  if (mailboxState(d) === 'signed_in') return chip('Not sending yet: save your sending details with the new address', 'amber');
  if (!(d.mailbox && d.mailbox.connected)) return chip('Not sending yet: connect your mailbox', 'amber');
  if (d.sender === 'missing') return chip('Not sending yet: start the sender', 'amber');
  if (d.sender === 'stale') return chip('Not sending: the sender needs starting again', 'amber');
  return chip('Sending is on', 'green');
}

function sendingTab(d) {
  const sender = SENDER_WORDS[d.sender] || [sentence(fmt.words(d.sender)), 'grey'];
  const m = d.mailbox;
  return [h('div', { class: 'setup-cards' },
    widgetCard({ icon: 'send', title: 'Sending', body: h('div', { class: 'setup-stack' }, h('div', null, sendingStatus(d)),
      kv([['Sender', chip(sender[0], sender[1])]])) }),
    widgetCard({ icon: 'mail', title: 'Mailbox', body: h('div', { class: 'setup-stack' },
      h('div', null, m.connected ? chip('Connected', 'green') : chip('Not connected', 'amber')),
      m.address ? h('p', null, strong(m.address), m.kind ? h('span', { class: 'muted', text: ' · ' + KIND_WORDS[m.kind] }) : null) : null,
      m.connected ? null : h('div', null, h('a', { class: 'btn ghost xs', href: '#setup/checklist' }, h('span', { class: 'btn-label', text: 'Connect your mailbox' }), icon('arrow-right', 14)))) }),
    widgetCard({ icon: 'globe', title: 'Sending domain', footnote: d.domain && d.domain.why, body: h('div', { class: 'setup-stack' }, domainBody(d), h('div', null, domainCheckButton(d))) })),
  settingsCard(d)];
}

const POLARITIES = [['need', 'Need: a sign of the problem'], ['met', 'Met: they already have it']];
const POINTS = [['1', '1: weak context'], ['2', '2: makes the need likely'], ['3', '3: direct evidence'], ['0', '0: for a met signal']];

// The brain's own rules for a need set (hunter.needs.validate), so a mistake is named before any preview, in the
// words of the boxes the owner sees. The preview checks them again; these only save a round trip.
const NEED_RULES = { min: 3, max: 8, question: 150, texts: { observable: [10, 200], why: [10, 200] } };
const TEXT_NAMES = { observable: 'What on the site counts as evidence', why: 'Why it suggests the need' };
const SLUG = /^[a-z][a-z0-9_]{1,39}$/;
const squash = v => String(v === null || v === undefined ? '' : v).split(/\s+/).filter(Boolean).join(' ');

// A signal's short name, which Hunter keeps but the owner never types: made from its question, "does_the_site_ask…".
function slugFrom(question, taken) {
  let base = String(question || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  if (!/^[a-z]/.test(base)) base = 'signal_' + base;
  base = base.slice(0, 36).replace(/_+$/, '') || 'signal';
  let slug = base, n = 2;
  while (taken.has(slug)) slug = base.slice(0, 36) + '_' + n++;
  return slug;
}

// The first mistake as { words, at, field }: `at` is the signal's place in the list and `field` the box it concerns,
// both null for a mistake in the set as a whole. null when there is none.
function needsProblem(signals) {
  const r = NEED_RULES;
  const wrong = (words, at, field) => ({ words: words, at: at === undefined ? null : at, field: field || null });
  if (signals.length < r.min || signals.length > r.max) return wrong('Keep ' + r.min + ' to ' + r.max + ' need signals; there ' + (signals.length === 1 ? 'is 1' : 'are ' + signals.length) + ' now.');
  const seen = new Set();
  for (const [at, s] of signals.entries()) {
    if (!SLUG.test(s.slug)) return wrong('Write the question in words: it names the signal.', at, 'question');
    if (seen.has(s.slug)) return wrong('Two signals ask the same question. Make each one different.', at, 'question');
    if (s.question.length < 10 || !s.question.endsWith('?')) return wrong('Write a question a website can answer, ending with “?”.', at, 'question');
    if (s.question.length > r.question) return wrong('Keep the question under ' + r.question + ' characters.', at, 'question');
    for (const [key, [low, high]] of Object.entries(r.texts)) {
      if (s[key].length < low || s[key].length > high) return wrong(TEXT_NAMES[key] + ': write ' + low + ' to ' + high + ' characters.', at, key);
    }
    if (s.polarity === 'need' && ![1, 2, 3].includes(s.points)) return wrong('A sign of need has 1, 2 or 3 points.', at, 'points');
    if (s.polarity === 'met' && s.points !== 0) return wrong('A sign that they already have it has 0 points.', at, 'points');
    seen.add(s.slug);
  }
  if (!signals.some(s => s.polarity === 'need')) return wrong('At least one signal must be a sign of need, not only a sign that they already have it.');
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
  box.savedSlug = sig.slug || '';
  const errors = {};
  const field = (words, el, wide, key) => {
    const control = el.tagName === 'SPAN' ? el.firstChild : el;   // a select sits in its chevron wrapper
    errors[key] = fieldError(control);
    errors[key].control = control;
    return h('div', { class: cls('signal-field', wide && 'wide') }, h('label', null, h('span', { class: 'signal-label', text: words }), el), errors[key].el);
  };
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
  // A saved signal keeps its short name; a new one gets one made from its question when the set is saved.
  box.readSignal = taken => {
    const q = squash(question.value);
    return { slug: sig.slug || slugFrom(q, taken), question: q,
      observable: squash(observable.value), polarity: polarity.input.value, points: Number(points.input.value), why: squash(why.value) };
  };
  const remove = button({ variant: 'icon', icon: 'trash-2', label: 'Remove signal', cls: 'signal-remove', onclick: () => box.remove() });
  return append(box, h('div', { class: 'signal-grid' },
    field('Question about their website', question, true, 'question'),
    field('Kind', polarity.el, false, 'polarity'), field('Points', points.el, false, 'points'), remove,
    field('What on the site counts as evidence', observable, true, 'observable'),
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
    const taken = new Set(boxes.map(box => box.savedSlug).filter(Boolean));
    const signals = boxes.map(box => { const sig = box.readSignal(taken); taken.add(sig.slug); return sig; });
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
    { label: 'Role', render: c => (c.role === 'must' ? 'Must-have' : 'Nice-to-have') },
    { label: 'From', render: c => (c.source === 'pattern' ? 'A winning pattern' : 'Your offer') },
  ], d.checks.checks) });
}

const SETUP_VIEWS = { checklist: checklistTab, sending: sendingTab, needs: needsTab, checks: checksTab };

PAGES.setup = async function (parts) {
  const d = await readPage('setup');
  const tab = SETUP_VIEWS[(parts || [])[0]] ? parts[0] : 'checklist';
  return { prompts: SETUP_PROMPTS, surface: 'sunken', actions: d.paused || canSend(null, d) ? [pauseResume(d.paused)] : [],
    bar: underlineTabs('Setup', SETUP_TABS.map(([key, label]) => ({ label: label, href: '#setup/' + key, active: key === tab }))),
    body: h('div', { class: 'page-pad' }, SETUP_VIEWS[tab](d)) };
};
