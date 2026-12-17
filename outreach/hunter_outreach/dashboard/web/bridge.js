/*
  Hunter's bridge between the dashboard view and the chat app (the MCP Apps standard). The message bridge (rpc with
  pending ids and a timeout, notify, the message handler that takes only the parent window's JSON-RPC 2.0 answers,
  and the ui/initialize payload) is adapted from Sellbird's sellbird/web/card.html (AGPL-3.0-only; Copyright (C) 2026
  Voyage Studios LLC, doing business as Sellbird, and the Sellbird contributors), at commit
  b9787e43dd06f75fb000b42aab8cd611fd93abb4. The rest is Hunter's.
*/
// How Hunter's dashboard reaches Hunter. Inside Claude (an MCP App view) every read and change is a tools/call to
// Hunter's app-only tools over the MCP Apps bridge; in the browser pane the same names go to /api with the pane's
// session (auth.js). Pages call call(name, params) and never know which. Nothing here builds markup from text.
'use strict';

const HUNTER = {
  mode: window.HUNTER_TRANSPORT === 'app' ? 'app' : 'fetch',
  host: {},            // the host context: theme, displayMode, availableDisplayModes, containerDimensions
  initial: null,       // outreach_dashboard's structuredContent: { view, page, name, params, data, version }
  where: '',           // the page shown inside Claude, as '#accounts/12' (a view does not rely on its own URL)
  unreachable: false,  // the last tool call got no answer or an error from the host; the next one that works clears it
  hostSaid: '',        // what the host answered that call, shown on the "cannot reach Hunter" view
  started: false,      // the host answered ui/initialize and was told we are initialized
  timeouts: { read: 10000, change: 45000, host: 8000, initial: 1500, poll: 2000 },   // poll: a sign-in's state
  label: '',           // the workspace as the owner knows it (workspace_label: their sending name or company)
  currency: '',        // the owner's currency (settings.currency), '' when not set
};

class SignedOut extends Error {}
class Unreachable extends Error {}
// A change (a Confirm, a pause) that got no answer in time: it may still have happened, so it is never called
// "cannot reach Hunter".
class NoAnswer extends Error {}
const CHANGES = ['hunter_app_run', 'hunter_app_pause'];

const PAGE_PATHS = {
  home: '/api/home', outbound: '/api/outbound', outgoing: '/api/sequences/outgoing', held: '/api/sequences/held',
  replies: '/api/sequences/replies', reports: '/api/sequences/reports', accounts: '/api/accounts',
  people: '/api/people', opportunities: '/api/opportunities', setup: '/api/setup', email: '/api/email',
};
const WITH_QUERY = ['accounts', 'people', 'email'];

// What the page being drawn read: route() makes one per render, and call() fills in the workspace it describes.
let reading = null;

function query(params) {
  const q = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined && v !== 0) q.set(k, String(v)); });
  const s = q.toString();
  return s ? '?' + s : '';
}

function pagePath(name, params) {
  if (name === 'account') return '/api/accounts/' + encodeURIComponent(String((params || {}).id));
  if (!PAGE_PATHS[name]) throw new Error('There is no dashboard page called ' + name + '.');
  return PAGE_PATHS[name] + (WITH_QUERY.includes(name) ? query(params) : '');
}

// ── In the browser pane: /api with the pane's session ──

async function fetchJson(path, opts) {
  const response = await authFetch(path, opts);
  let body = null;
  try { body = await response.json(); } catch (e) { body = null; }
  if (response.status === 401) throw new SignedOut('signed out');
  if (!response.ok) throw new Error((body && body.message) || 'Hunter could not do that (' + response.status + ').');
  return body;
}

function postJson(path, data) {
  return fetchJson(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}) });
}

function viaFetch(name, p) {
  if (name === 'hunter_app_page') return fetchJson(pagePath(p.name, p.params || {}));
  if (name === 'hunter_app_preview') return postJson('/api/preview', { action: p.action, inputs: p.inputs || {} });
  if (name === 'hunter_app_run') return postJson('/api/run', { preview_id: p.preview_id, action: p.action });
  if (name === 'hunter_app_pause') return postJson('/api/pause', { reason: p.reason || '' });
  return Promise.reject(new Error('The dashboard has no call named ' + name + '.'));
}

// The mailbox's own calls, made from the dashboard window only: inside Claude a view never carries a password or a
// secret, so there each one is refused before anything is sent. A call with no data reads; with data it changes.
const IN_DASHBOARD = 'Connect your mailbox in the dashboard window.';
const MAILBOX_PATHS = {
  sign_in: '/api/mailbox/sign-in', servers: '/api/mailbox/servers', password: '/api/mailbox/password',
  own_app: '/api/mailbox/own-app', disconnect: '/api/mailbox/disconnect', domain_check: '/api/domain/check',
};

function mailboxCall(name, data) {
  if (HUNTER.mode === 'app') return Promise.reject(new Error(IN_DASHBOARD));
  const path = MAILBOX_PATHS[name];
  if (!path) return Promise.reject(new Error('The dashboard has no call named ' + name + '.'));
  return data === undefined ? fetchJson(path) : postJson(path, data);
}

// ── Inside Claude: JSON-RPC over postMessage with the host ──

let rpcId = 0;
const pending = {};

function send(message) { window.parent.postMessage(message, '*'); }

function rpc(method, params, wait) {
  const id = ++rpcId;
  send({ jsonrpc: '2.0', id: id, method: method, params: params || {} });
  return new Promise(resolve => {
    const giveUp = setTimeout(() => { if (pending[id]) { delete pending[id]; resolve({ timedOut: true }); } }, wait || HUNTER.timeouts.host);
    pending[id] = answer => { clearTimeout(giveUp); resolve(answer); };
  });
}

function notify(method, params) { send({ jsonrpc: '2.0', method: method, params: params || {} }); }

function toolText(result) {
  const first = result && Array.isArray(result.content) ? result.content.find(c => c && c.type === 'text') : null;
  return first ? String(first.text || '') : '';
}

async function viaBridge(name, p) {
  const wait = name === 'hunter_app_page' ? HUNTER.timeouts.read : HUNTER.timeouts.change;
  const answer = await rpc('tools/call', { name: name, arguments: p }, wait);
  if (answer.timedOut && CHANGES.includes(name)) throw new NoAnswer('no answer in time');
  if (answer.timedOut || answer.error) {
    HUNTER.unreachable = true;
    HUNTER.hostSaid = answer.error ? String(answer.error.message || answer.error.code || 'an error').slice(0, 300)
      : 'nothing within ' + wait / 1000 + ' seconds';
    throw new Unreachable('unreachable');
  }
  HUNTER.unreachable = false;   // the host passed this one on, so it can be reached
  const result = answer.result || {};
  if (result.isError) throw new Error(toolText(result).replace(/^Error executing tool [\w-]+: /, '') || 'Hunter could not do that.');
  if (result.structuredContent && typeof result.structuredContent === 'object') return result.structuredContent;
  try { return JSON.parse(toolText(result)); } catch (e) { throw new Error('Hunter answered in a way the dashboard cannot read.'); }
}

// The first page comes with outreach_dashboard's own result: use it once instead of asking again.
function takeInitial(name, params) {
  const first = HUNTER.initial;
  if (!first || first.used || first.view !== 'dashboard' || !first.data || first.name !== name) return null;
  if (query(first.params || {}) !== query(params || {})) return null;
  first.used = true;
  return first.data;
}

// Once the first page is drawn the tool's data is spent, used or not: a later visit to its page reads it fresh.
function initialDrawn() { if (HUNTER.initial) HUNTER.initial.used = true; }

async function call(name, params) {
  const into = reading;   // taken before the first await, so an older render's late answer lands in its own record
  const p = params || {};
  let body = HUNTER.mode === 'app' && name === 'hunter_app_page' ? takeInitial(p.name, p.params || {}) : null;
  if (!body) body = HUNTER.mode === 'app' ? await viaBridge(name, p) : await viaFetch(name, p);
  if (into && name === 'hunter_app_page' && body && body.workspace && typeof body.workspace === 'object') into.workspace = body.workspace;
  if (name === 'hunter_app_page' && body && typeof body === 'object') {
    if (typeof body.workspace_label === 'string' && body.workspace_label.trim()) HUNTER.label = body.workspace_label.trim();
    if (typeof body.currency === 'string') HUNTER.currency = body.currency.trim().toUpperCase();
    const zone = body.settings && body.settings.timezone;
    if (zone && typeof setOwnerZone === 'function') setOwnerZone(zone);
  }
  return body;
}

function readPage(name, params) { return call('hunter_app_page', { name: name, params: params || {} }); }

// ── The host: initialize, its context (theme, size, display mode), its notifications ──

let initialArrived = null;
const initialReady = new Promise(resolve => { initialArrived = resolve; });

function onHostMessage(event) {
  if (event.source !== window.parent) return;
  const m = event.data;
  if (!m || m.jsonrpc !== '2.0') return;
  if (m.id !== undefined && m.method === undefined) {   // an answer to one of ours: a number we sent, once
    const done = typeof m.id === 'number' ? pending[m.id] : null;
    const result = m.result && typeof m.result === 'object' && !Array.isArray(m.result) ? m.result : {};
    if (done) { delete pending[m.id]; done(m.error ? { error: m.error } : { result: result }); }
    return;
  }
  if (m.method === 'ui/notifications/tool-result') {
    const s = (m.params || {}).structuredContent;
    HUNTER.initial = s && typeof s === 'object' ? Object.assign({}, s) : { view: null };
    initialArrived(HUNTER.initial);
  } else if (m.method === 'ui/notifications/host-context-changed') {
    HUNTER.host = Object.assign({}, HUNTER.host, m.params || {});
    applyHost();
  } else if (m.id !== undefined) {   // a request we do not handle (teardown among them): answer it empty
    send({ jsonrpc: '2.0', id: m.id, result: {} });
  }
}

async function startBridge() {
  window.addEventListener('message', onHostMessage);
  const answer = await rpc('ui/initialize', {
    protocolVersion: '2026-01-26',
    appInfo: { name: 'hunter-dashboard', version: '1' }, clientInfo: { name: 'hunter-dashboard', version: '1' },
    appCapabilities: { availableDisplayModes: ['inline', 'fullscreen'] }, capabilities: {},
  });
  HUNTER.host = Object.assign({}, (answer.result && answer.result.hostContext) || {});
  notify('ui/notifications/initialized');
  HUNTER.started = true;
  applyHost();
  return HUNTER.host;
}

function waitForInitial() {
  return Promise.race([initialReady, new Promise(resolve => setTimeout(() => resolve(null), HUNTER.timeouts.initial))]);
}

function themeNow() {
  if (HUNTER.mode === 'app') return HUNTER.host.theme === 'light' ? 'light' : 'dark';
  const light = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  return light ? 'light' : 'dark';
}

const INLINE_HEIGHT = 720;

function viewHeight() {
  const d = HUNTER.host.containerDimensions || {};
  if (HUNTER.host.displayMode === 'fullscreen' && d.height) return d.height;
  return Math.max(480, Math.min(INLINE_HEIGHT, d.maxHeight || d.height || INLINE_HEIGHT));
}

function applyHost() {
  const root = document.documentElement;
  root.setAttribute('data-theme', themeNow());
  root.setAttribute('data-mode', HUNTER.mode);
  if (HUNTER.mode !== 'app' || !HUNTER.started) return;
  root.setAttribute('data-display', HUNTER.host.displayMode === 'fullscreen' ? 'fullscreen' : 'inline');
  const height = viewHeight();
  root.style.setProperty('--view-height', height + 'px');
  notify('ui/notifications/size-changed', { height: height });
  if (typeof onDisplayChanged === 'function') onDisplayChanged();
}

function canFullscreen() {
  return HUNTER.mode === 'app' && (HUNTER.host.availableDisplayModes || []).includes('fullscreen');
}

async function setDisplayMode(mode) {
  const answer = await rpc('ui/request-display-mode', { mode: mode });
  const got = answer.result && answer.result.mode;
  if (got) { HUNTER.host.displayMode = got; applyHost(); }
  return got || null;
}

function openLink(url) {
  if (!/^https?:\/\//i.test(String(url || ''))) return Promise.resolve(false);
  return rpc('ui/open-link', { url: String(url) }).then(a => !!(a.result && !a.result.isError));
}

// ── Ask Claude: into the chat inside Claude, onto the clipboard in the pane ──

async function askClaude(text) {
  const words = String(text || '').trim();
  if (!words) return false;
  if (HUNTER.mode === 'app') {
    const answer = await rpc('ui/message', { role: 'user', content: [{ type: 'text', text: words }] });
    if (answer.result && !answer.result.isError) { toast('Sent to Claude', 'good'); return true; }
  }
  try {
    await navigator.clipboard.writeText(words);
    toast(HUNTER.mode === 'app' ? 'Claude did not take it here, so it was copied. Paste it into the chat.' : 'Copied. Paste it into your chat with Claude.', 'good');
    return true;
  } catch (e) {
    toast('Copying did not work here. Select this and copy it: ' + words, 'bad');
    return false;
  }
}

// ── Where we are, and small preferences a sandboxed view may not be allowed to keep ──

function currentHash() { return HUNTER.mode === 'app' ? HUNTER.where : (window.location.hash || ''); }

function go(href) {
  const target = String(href || '#home');
  if (HUNTER.mode === 'app') { HUNTER.where = target; route(); return; }
  if (window.location.hash === target) route();
  else window.location.hash = target;
}

function recall(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }

function remember(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* not kept here */ } }
