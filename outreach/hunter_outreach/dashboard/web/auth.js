// Hunter dashboard sign-in.
//
// Adapted from Sellbird's sellbird/web/auth.js (AGPL-3.0-only; Copyright (C) 2026 Voyage Studios LLC, doing business
// as Sellbird, and the Sellbird contributors), at commit b9787e43dd06f75fb000b42aab8cd611fd93abb4. Changed for
// Hunter: one-use codes only (no long-lived token in a link), its own storage key, and its own page names.
//
// A sign-in link carries a one-use code after '#'. Browsers never send a fragment to a server or put it in a
// Referer. The code is swapped once for a session token, kept in sessionStorage (this tab only, gone when it
// closes), and the address bar is cleaned before anything else runs. The token is only ever sent as an
// Authorization header, and only to this origin: never a cookie, never a query string, never another host.
'use strict';

var AUTH_KEY = 'hunter-dashboard-token';
var AUTH_TOKEN_RE = /^[A-Za-z0-9_-]{43,128}$/;
var _pendingSignIn = null;   // the swap in flight; every request waits for it
var signInFailed = false;    // the link's code was used already, expired, or malformed

function takeSignInCode() {
  var hash = window.location.hash || '';
  if (!hash) return false;
  var params = new URLSearchParams(hash.slice(1));
  var code = params.get('code');
  if (code === null) return false;   // "#accounts": a page name, left for app.js
  var page = (params.get('page') || '').replace(/[^a-z0-9_\/-]/gi, '');
  history.replaceState(null, '', window.location.pathname + window.location.search + '#' + (page || 'home'));
  if (AUTH_TOKEN_RE.test(code)) {
    signInFailed = false;
    _pendingSignIn = redeemSignInCode(code);
  } else {
    signInFailed = true;
  }
  return true;
}

function redeemSignInCode(code) {
  return fetch('/api/pane/redeem', {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code: code}),
    mode: 'same-origin', credentials: 'omit', cache: 'no-store', redirect: 'error', referrerPolicy: 'same-origin',
  }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    if (d && d.token && setAuthToken(d.token)) signInFailed = false;
    else signInFailed = true;
  }).catch(function () { signInFailed = true; }).finally(function () { _pendingSignIn = null; });
}

function authToken() {
  try { return sessionStorage.getItem(AUTH_KEY) || ''; } catch (e) { return ''; }
}

function setAuthToken(token) {
  if (!AUTH_TOKEN_RE.test(token || '')) return false;
  try { sessionStorage.setItem(AUTH_KEY, token); return true; } catch (e) { return false; }
}

// A same-origin URL for an absolute path ("/api/..."), or null.
function sameOriginUrl(path) {
  if (typeof path !== 'string' || path.charAt(0) !== '/' || path.slice(0, 2) === '//' || path.indexOf('\\') >= 0) return null;
  var url;
  try { url = new URL(path, window.location.origin); } catch (e) { return null; }
  return url.origin === window.location.origin ? url : null;
}

// fetch() for this dashboard's own API, with the session attached. Refuses anything not same-origin, and never
// follows a redirect.
function authFetch(path, opts) {
  if (_pendingSignIn) return _pendingSignIn.then(function () { return authFetch(path, opts); });
  var url = sameOriginUrl(path);
  if (!url) return Promise.reject(new Error('refusing to send the dashboard session off this computer'));
  var o = Object.assign({}, opts || {});
  var headers = new Headers(o.headers || {});
  var token = authToken();
  if (token) headers.set('Authorization', 'Bearer ' + token);
  o.headers = headers;
  o.mode = 'same-origin';
  o.credentials = 'omit';
  o.cache = 'no-store';
  o.redirect = 'error';
  o.referrerPolicy = 'same-origin';   // not no-referrer: that makes a POST's Origin "null", which the guard refuses
  return fetch(url.href, o);
}

takeSignInCode();
// A new link opened in a pane that already shows the dashboard changes only the fragment: take its code too.
// This listener is added before app.js adds its own, so app.js reads the cleaned address.
window.addEventListener('hashchange', takeSignInCode);
