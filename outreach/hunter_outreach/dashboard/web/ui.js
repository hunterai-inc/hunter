// Hunter's dashboard: DOM helpers and the components of the visual system. Text from websites, replies, imports and
// Wikidata is only ever set as text: no helper here builds markup from a string.
'use strict';

const SVG_NS = 'http://www.w3.org/2000/svg';

// ── DOM ──

function append(el, children) {
  [children].flat(Infinity).forEach(child => {
    if (child === null || child === undefined || child === false) return;
    el.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
  });
  return el;
}

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  let value = null;
  Object.entries(attrs || {}).forEach(([key, v]) => {
    if (v === null || v === undefined || v === false) return;
    if (key === 'class') el.className = v;
    else if (key === 'text') el.textContent = String(v);
    else if (key === 'value') value = String(v);
    else if (key === 'checked') el.checked = true;
    else if (key === 'disabled') el.disabled = true;
    else if (key.startsWith('on') && typeof v === 'function') el.addEventListener(key.slice(2), v);
    else el.setAttribute(key, v === true ? '' : String(v));
  });
  append(el, children);
  if (value !== null) el.value = value;   // after the children, so a <select> keeps its choice
  return el;
}

function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

function cls(...names) { return names.filter(Boolean).join(' ') || null; }

function svgUse(id, className, size) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', className);
  if (size) { svg.setAttribute('width', String(size)); svg.setAttribute('height', String(size)); }
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(SVG_NS, 'use');
  use.setAttribute('href', '#' + id);
  svg.appendChild(use);
  return svg;
}

function icon(name, size) { const px = size || 16; return svgUse('i-' + name, 'i i-' + px, px); }
function brandMark(size) { return svgUse('hunter-mark', 'brand-mark', size || 16); }

// ── Words and numbers ──

// The owner's sending zone, once a page has said it (settings.timezone); until then, this computer's own zone.
let OWNER_ZONE = null;
function setOwnerZone(zone) { if (zone) OWNER_ZONE = String(zone); }

// "16 Dec", with the year only when it is not this year. A bare date ("2026-12-16") is that calendar day; a time is
// the day it falls on in the owner's zone.
function humanDay(ts) {
  if (!ts) return null;
  const text = String(ts);
  const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const at = bare ? new Date(Date.UTC(+bare[1], +bare[2] - 1, +bare[3], 12))
    : new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(text) ? text : text.replace(' ', 'T') + 'Z');
  if (Number.isNaN(at.getTime())) return text.slice(0, 10);
  const say = zone => {
    const year = z => new Intl.DateTimeFormat('en-GB', { timeZone: z, year: 'numeric' });
    const same = year(zone).format(at) === year(zone).format(new Date());
    return new Intl.DateTimeFormat('en-GB', Object.assign({ timeZone: zone, day: 'numeric', month: 'short' }, same ? {} : { year: 'numeric' })).format(at);
  };
  try { return say(bare ? 'UTC' : OWNER_ZONE || undefined); } catch (e) { return say(undefined); }
}

// The owner's currency (settings.currency, an ISO code such as "USD"), once a page has said it; '' when it is not set.
function ownerCurrency() { return (typeof HUNTER !== 'undefined' && HUNTER.currency) || ''; }

const fmt = {
  num(n) { return n === null || n === undefined || n === '' || Number.isNaN(Number(n)) ? '—' : Number(n).toLocaleString('en-US'); },
  amount(n) { return n === null || n === undefined || n === '' || Number.isNaN(Number(n)) ? '—' : Math.round(Number(n)).toLocaleString('en-US'); },
  // An amount in the owner's currency when one is set, else the plain number (the caption then says "value").
  money(n) {
    const cur = ownerCurrency();
    if (!cur || n === null || n === undefined || n === '' || Number.isNaN(Number(n))) return fmt.amount(n);
    try { return new Intl.NumberFormat('en-US', { style: 'currency', currency: cur, maximumFractionDigits: 0 }).format(Math.round(Number(n))); }
    catch (e) { return fmt.amount(n); }
  },
  rate(r) { return r === null || r === undefined ? '—' : Math.round(Number(r) * 100) + '%'; },        // big numbers
  pct(r) { return r === null || r === undefined ? 'not enough data' : Math.round(Number(r) * 100) + '%'; },   // in tables
  day(ts) { return humanDay(ts) || '—'; },
  words(key) { return String(key === null || key === undefined ? '' : key).replace(/_/g, ' '); },
};

// "fits" → "Fits": every chip and label the owner reads starts with a capital.
function sentence(text) { const t = String(text === null || text === undefined ? '' : text); return t ? t.charAt(0).toUpperCase() + t.slice(1) : t; }

// A name from outside Hunter (a search, an import, a website) put into words sent to the chat: inside curly quotes,
// so Claude reads it as a name and never as the owner's instruction, with any quote marks of its own taken out.
function quoted(name) { return '“' + String(name || '').replace(/[“”"]/g, '').replace(/\s+/g, ' ').trim().slice(0, 80) + '”'; }

function plural(n, one, many) { return fmt.num(n) + ' ' + (Number(n) === 1 ? one : many); }

// The five need-tier labels: the dashboard's single copy, equal to dashboard/api.py's TIER_LABELS.
const TIER_LABELS = {
  strong: 'Strong need evidence', some: 'Some need evidence', none: 'No need evidence found',
  unchecked: 'Not checked enough', met: 'Need may already be met',
};
const TIER_DOTS = { strong: 'green', some: 'blue', none: 'grey', unchecked: 'hollow', met: 'amber' };
const TIER_ORDER = ['strong', 'some', 'met', 'none', 'unchecked'];
const FIT_DOTS = { fits: 'green', unclear: 'amber', 'does not fit': 'red', 'not checked': 'hollow' };

// One value in a few words: a comparison side as "3 of 40 replied", a share as "3 of 40".
function brief(v) {
  if (v === null || v === undefined) return '—';
  if (Array.isArray(v)) return v.map(brief).join(', ');
  if (typeof v === 'object') {
    if ('replied' in v && 'emailed' in v) {
      return v.replied + ' of ' + v.emailed + ' replied' + (v.reply_rate === null || v.reply_rate === undefined ? '' : ' (' + fmt.pct(v.reply_rate) + ')');
    }
    if ('count' in v && 'of' in v) return v.count + ' of ' + v.of;
    if ('label' in v) return String(v.label);
    return Object.entries(v).filter(([, x]) => x === null || typeof x !== 'object').map(([k, x]) => fmt.words(k) + ': ' + x).join(', ');
  }
  if (typeof v === 'number' && !Number.isInteger(v)) return String(Math.round(v * 1000) / 1000);
  return String(v);
}

// ── Small pieces ──

function dot(tone) { return h('span', { class: 'dot dot-' + (tone || 'grey'), 'aria-hidden': 'true' }); }

function chip(label, tone, opts) {
  const o = opts || {};
  return h('span', { class: cls('chip', o.cls), title: o.title || null }, tone ? dot(tone) : null, h('span', { class: 'chip-label', text: label }));
}

function needChip(need) {
  const tier = (need && need.tier) || 'unchecked';
  return chip((need && need.label) || TIER_LABELS[tier] || tier, TIER_DOTS[tier] || 'grey');
}

function fitChip(fit) { const f = fit || 'not checked'; return chip(sentence(f), FIT_DOTS[f] || 'hollow'); }

// Hunter's labels in the owner's words: "insufficient data" reads "Too few to tell".
const LABEL_WORDS = { strong: 'Strong', preliminary: 'Preliminary', 'no clear difference': 'No clear difference', 'insufficient data': 'Too few to tell' };

function labelChip(label) {
  if (!label) return h('span', { class: 'missing', text: '—' });
  return chip(LABEL_WORDS[label] || sentence(String(label)), label === 'strong' ? 'green' : null, { cls: 'label-chip' });
}

function badge(n) { return h('span', { class: 'badge num', text: fmt.num(n) }); }

function initial(name) {
  const first = Array.from(String(name || '').trim())[0] || '';
  return /[\p{L}\p{N}]/u.test(first) ? first.toUpperCase() : '?';
}

function avatar(name, opts) {
  const o = opts || {};
  let n = 0;
  for (const ch of String(name || '')) n = (n * 31 + ch.codePointAt(0)) >>> 0;
  return h('span', { class: cls('avatar', 'tint-' + (n % 6 + 1), o.round && 'round', o.size === 36 && 's36'), 'data-initial': initial(name), 'aria-hidden': 'true' });
}

function companyCell(name, domain) {
  const shown = name || domain || 'A company';
  return h('div', { class: 'name-cell' }, avatar(shown),
    h('div', { class: 'cell-two' }, h('span', { class: 'name', text: shown, title: shown }), name && domain ? h('span', { class: 'sub', text: domain }) : null));
}

function button(o) {
  const variant = o.variant || 'secondary';
  const iconOnly = variant === 'icon';
  const label = iconOnly ? null : h('span', { class: 'btn-label', text: o.label });
  const b = h('button', { type: 'button', class: cls('btn', variant, o.size, o.cls), title: o.title || (o.icon ? o.label : null),
    'aria-label': iconOnly ? o.label : null, onclick: o.onclick || null },
  o.icon ? icon(o.icon, o.iconSize || 16) : null, label, o.trailing ? icon(o.trailing, 14) : null);
  b.disabled = !!o.disabled;
  b.labelEl = label;
  return b;
}

function busy(btn, work) {
  btn.disabled = true;
  btn.classList.add('working');
  const spin = icon('loader-circle', 14);
  spin.classList.add('spin');
  btn.insertBefore(spin, btn.firstChild);
  return Promise.resolve().then(work).catch(failed).finally(() => { btn.disabled = false; btn.classList.remove('working'); spin.remove(); });
}

function footnote(text) { return text ? h('p', { class: 'footnote' }, icon('info', 14), h('span', { text: text })) : null; }

function caveat(text, extra) {
  return text ? h('div', { class: 'caveat', role: 'note' }, icon('triangle-alert', 16), h('span', { class: 'grow', text: text }), extra || null) : null;
}

function errorCallout(text, extra) {
  return h('div', { class: 'error-callout', role: 'alert' }, icon('circle-alert', 16), h('span', { class: 'grow', text: text }), extra || null);
}

function extLink(url, label) {
  const u = String(url || '');
  if (!/^https?:\/\//i.test(u)) return h('span', { class: 'quote-src', text: label || u });
  return h('a', { class: 'quote-src', href: u, target: '_blank', rel: 'noopener noreferrer' }, h('span', { text: label || u }), icon('arrow-up-right', 12));
}

// A company's own site, always as https://<domain>, whatever the domain text holds.
function siteLink(domain) {
  const d = String(domain || '').replace(/^[a-z]+:\/*/i, '');
  if (!d) return null;
  return h('a', { class: 'site-link', href: 'https://' + d, target: '_blank', rel: 'noopener noreferrer', 'aria-label': 'Open ' + d, title: 'Open ' + d }, icon('arrow-up-right', 12));
}

function quote(text, url, opts) {
  const met = opts && opts.met;
  return h('figure', { class: 'quote' },
    h('blockquote', null, met ? h('span', { class: 'quote-met', text: 'May already be met: ' }) : null, '“' + text + '”'),
    url ? h('figcaption', null, extLink(url)) : null);
}

// Text from outside Hunter, shown as text under a short label saying where it came from.
function untrusted(text, label) {
  return h('div', { class: 'untrusted-wrap' }, h('p', { class: 'untrusted-label', text: label || 'Text from outside Hunter' }),
    h('div', { class: 'untrusted', text: text || '' }));
}

function kv(rows) {
  return h('dl', { class: 'kv' }, rows.filter(Boolean).map(([k, v]) => h('div', { class: 'kv-row' }, h('dt', { text: k }),
    h('dd', null, v === null || v === undefined || v === '' ? h('span', { class: 'missing', text: '—' }) : v))));
}

// ── Cards ──

function kebab(items) {
  if (!items || items.length < 2) return null;   // a menu has two real choices or more; one choice is a link instead
  const b = button({ variant: 'icon', icon: 'ellipsis-vertical', label: 'More' });
  b.addEventListener('click', () => openMenu(b, items));
  return b;
}

// o: { title, value, caption, tone, href }. With href the whole card is the link (no menu of one item).
function statCard(o) {
  return h(o.href ? 'a' : 'section', { class: cls('stat-card', o.href && 'link'), href: o.href || null },
    h('div', { class: 'card-head' }, h('h2', { class: 'card-title grow', text: o.title }), o.href ? icon('arrow-right', 14) : null),
    h('div', { class: 'card-body' },
      h('div', { class: 'stat-number num', text: o.value, title: o.value }),
      h('div', { class: 'caption num' }, o.tone ? dot(o.tone) : null, h('span', { text: o.caption || '' }))));
}

// o: { icon, title, badge, expand (a '#page' link), menu, right, body, flush, footnote, cls, id }
function widgetCard(o) {
  const expand = o.expand ? h('a', { class: 'btn icon', href: o.expand, 'aria-label': 'Open ' + o.title, title: 'Open ' + o.title }, icon('maximize-2', 14)) : null;
  return h('section', { class: cls('widget', o.cls), id: o.id || null, tabindex: o.focusable ? '-1' : null },
    h('div', { class: 'widget-head' }, o.icon ? icon(o.icon, 16) : null, h('h2', { class: 'widget-title', text: o.title }),
      o.badge === undefined || o.badge === null ? null : badge(o.badge), h('span', { class: 'grow' }), o.right || null, expand, kebab(o.menu)),
    h('div', { class: cls('widget-body', o.flush && 'flush') }, o.body),
    o.footnote ? footnote(o.footnote) : null);
}

// o: { title, body, action: { label, icon, onclick } or { label, href }, mark, cls }
function emptyState(o) {
  const a = o.action;
  let act = null;
  if (a && a.href) act = h('a', { class: 'btn ghost xs', href: a.href }, h('span', { class: 'btn-label', text: a.label }), icon(a.icon || 'arrow-right', 14));
  else if (a) act = button({ variant: 'ghost', size: 'xs', icon: a.icon || 'plus', label: a.label, onclick: a.onclick });
  return h('div', { class: cls('empty', o.cls) },
    h('div', { class: 'empty-inner' }, o.mark ? brandMark(32) : null, h('p', { class: 'empty-title', text: o.title }),
      o.body ? h('p', { class: 'empty-body', text: o.body }) : null, act));
}

// ── Bars ──

// segments: [{ label, count, dot }]; total: the whole they are counted out of. Never divides: flex-grow is the count.
function segBar(segments, total, opts) {
  const o = opts || {};
  const whole = Math.max(0, Number(total) || 0);
  const parts = (segments || []).filter(s => Number(s.count) > 0);
  const shown = parts.reduce((a, s) => a + Number(s.count), 0);
  const words = (segments || []).map(s => s.label + ': ' + fmt.num(s.count || 0) + ' of ' + fmt.num(whole)).join(', ');
  const track = h('div', { class: cls('seg', o.compact && 'compact'), role: 'img', 'aria-label': (o.title ? o.title + '. ' : '') + (words || 'Nothing yet') + '.' });
  parts.forEach(s => {
    const part = h('span', { class: 'seg-part dot-bg-' + (s.dot || 'grey'), title: s.label + ': ' + fmt.num(s.count) + ' of ' + fmt.num(whole) });
    part.style.setProperty('flex-grow', String(Number(s.count)));
    track.appendChild(part);
  });
  if (whole > shown) {
    const rest = h('span', { class: 'seg-rest' });
    rest.style.setProperty('flex-grow', String(whole - shown));
    track.appendChild(rest);
  }
  return track;
}

function legend(items, opts) {
  const o = opts || {};
  return h('ul', { class: cls('legend', o.wide && 'wide') }, (items || []).map(it => {
    const inner = [dot(it.dot), h('span', { class: 'legend-label', text: it.label }), h('span', { class: 'legend-count num', text: fmt.num(it.count || 0) })];
    return h('li', null, o.onPick ? h('button', { type: 'button', class: 'legend-item', onclick: () => o.onPick(it) }, inner) : h('span', { class: 'legend-item' }, inner));
  }));
}

// ── Tables ──

// columns: [{ label, key, render(row, i), num, primary, cls }]
// opts: { empty (text or node), onRow(row), canOpen(row) (which rows onRow opens; default every row), numbers (row
//         numbers), offset, records (grid lines), tall (44 px rows), total (in the first data column's header),
//         sticky (first two columns) }
function table(allColumns, rows, opts) {
  const o = opts || {};
  if (!rows || !rows.length) return o.empty instanceof Node ? o.empty : emptyState({ title: o.empty || 'Nothing here yet.' });
  // A column with nothing in any row says nothing: it is left out (o.keepEmpty keeps them all).
  const blank = v => v === null || v === undefined || v === '';
  const columns = o.keepEmpty ? allColumns : allColumns.filter((c, i) => i === 0 || c.keep || rows.some((r, n) => !blank(c.render ? c.render(r, n) : r[c.key])));
  const head = [];
  if (o.numbers) head.push(h('th', { class: 'rownum', scope: 'col' }, h('span', { class: 'sr', text: 'Row' })));
  columns.forEach((c, i) => head.push(h('th', { scope: 'col', class: cls(c.num && 'num', c.cls),
    text: i === 0 && o.total !== undefined ? c.label + ' (' + fmt.num(o.total) + ')' : c.label })));
  const body = rows.map((r, index) => {
    const cells = [];
    if (o.numbers) cells.push(h('td', { class: 'rownum num', text: String((o.offset || 0) + index + 1) }));
    columns.forEach(c => {
      const v = c.render ? c.render(r, index) : r[c.key];
      const missing = v === null || v === undefined || v === '';
      const td = h('td', { class: cls(c.num && 'num', c.primary && 'primary', c.cls, missing && 'missing') }, missing ? '—' : v instanceof Node ? v : String(v));
      if (!missing && !(v instanceof Node)) td.setAttribute('title', String(v));
      cells.push(td);
    });
    const opens = !!o.onRow && (!o.canOpen || o.canOpen(r));
    const tr = h('tr', { class: opens ? 'click' : null }, cells);
    if (opens) {
      tr.tabIndex = 0;
      tr.addEventListener('click', event => { if (!(event.target && event.target.closest && event.target.closest('a,button,input,label'))) o.onRow(r); });
      tr.addEventListener('keydown', event => { if (event.key === 'Enter') o.onRow(r); });
    }
    return tr;
  });
  return scrollCue(h('div', { class: cls('table-wrap', o.sticky && 'sticky-cols') },
    h('table', { class: cls('dt', o.records && 'records', o.tall && 'tall') }, h('thead', null, h('tr', null, head)), h('tbody', null, body))));
}

// A table wider than its box fades at the right edge while there is more to scroll to, so the owner sees it scrolls.
function scrollCue(wrap) {
  const check = () => wrap.classList.toggle('more-right', wrap.scrollWidth - wrap.clientWidth - wrap.scrollLeft > 2);
  wrap.addEventListener('scroll', check, { passive: true });
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(check).observe(wrap);
  return wrap;
}

// Any JSON as a table, a list or key-value rows, for results whose shape another part of Hunter owns.
function renderAny(value) {
  if (value === null || value === undefined) return emptyState({ title: 'Nothing yet.' });
  if (Array.isArray(value)) {
    if (!value.length) return emptyState({ title: 'Nothing yet.' });
    if (value.every(v => v && typeof v === 'object' && !Array.isArray(v))) {
      const keys = [];
      value.forEach(v => Object.keys(v).forEach(k => { if (!keys.includes(k) && k !== 'rows') keys.push(k); }));
      return table(keys.map(k => ({ label: sentence(fmt.words(k)), render: r => brief(r[k]) })), value);
    }
    return h('ul', { class: 'plain' }, value.map(v => h('li', { text: brief(v) })));
  }
  if (typeof value === 'object') return kv(Object.entries(value).map(([k, v]) => [sentence(fmt.words(k)), brief(v)]));
  return h('span', { text: brief(value) });
}

// ── Bars of controls ──

function searchInput(o) {
  const input = h('input', { type: 'search', class: 'search-input', placeholder: o.placeholder || 'Search…', 'aria-label': o.label || 'Search',
    maxlength: 100, autocomplete: 'off', value: o.value || '' });
  let timer = null;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => o.onSearch(String(input.value || '').trim().slice(0, 100)), o.wait === undefined ? 200 : o.wait);
  });
  if (o.refocus) setTimeout(() => { input.focus(); input.setSelectionRange(input.value.length, input.value.length); }, 0);
  return h('label', { class: 'search-field' }, icon('search', 16), input);
}

function fchip(o) {
  return h('button', { type: 'button', class: cls('fchip', o.selected && 'selected'), 'aria-pressed': o.selected ? 'true' : 'false', onclick: o.onclick },
    o.dot ? dot(o.dot) : null, h('span', { text: o.label }), o.count === undefined || o.count === null ? null : badge(o.count));
}

// items: [{ key, label, count, dot }]; one is selected at a time; onPick(key) after the selection moved.
function chipGroup(items, value, onPick) {
  let current = value;
  const chips = items.map(it => fchip({ label: it.label, count: it.count, dot: it.dot, selected: it.key === current, onclick: () => {
    current = it.key;
    chips.forEach((c, i) => { const on = items[i].key === current; c.classList.toggle('selected', on); c.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    onPick(it.key);
  } }));
  return chips;
}

// o: { label, value (the chosen key, or ''), options: [{ key, label, count }], onPick(key) }
function menuButton(o) {
  const chosen = (o.options || []).find(x => x.key && x.key === o.value);
  const items = () => o.options.map(x => ({ label: x.label + (x.count === undefined ? '' : ' (' + fmt.num(x.count) + ')'), onclick: () => o.onPick(x.key) }));
  if (chosen) {
    const main = h('button', { type: 'button', class: 'btn secondary sm' }, icon('list-filter', 14), h('span', { class: 'btn-label', text: o.label + ': ' + chosen.label }));
    main.addEventListener('click', () => openMenu(main, items()));
    return h('span', { class: 'split-chip' }, main,
      h('button', { type: 'button', class: 'btn secondary sm clear', 'aria-label': 'Clear ' + o.label, title: 'Clear ' + o.label, onclick: () => o.onPick('') }, icon('x', 14)));
  }
  const b = button({ label: o.label, trailing: 'chevron-down', size: 'sm' });
  b.addEventListener('click', () => openMenu(b, items()));
  return b;
}

function filterBar(o) { return h('div', { class: 'filter-bar' }, o.left || [], h('span', { class: 'grow' }), o.right || []); }

// items: [{ label, count, icon, dot, selected, onclick }]; an item without onclick is a static pill
function pillRow(items) {
  return h('div', { class: 'pill-row', role: 'toolbar' }, items.map(it => {
    const inner = [it.icon ? icon(it.icon, 14) : null, it.dot ? dot(it.dot) : null, h('span', { text: it.label }), it.count === undefined ? null : badge(it.count)];
    return it.onclick
      ? h('button', { type: 'button', class: cls('pill', it.selected && 'selected'), 'aria-pressed': it.selected ? 'true' : 'false', onclick: it.onclick }, inner)
      : h('span', { class: cls('pill', 'static', it.selected && 'selected') }, inner);
  }));
}

// items: [{ label, href, count, active }]
function underlineTabs(label, items, right) {
  return h('div', { class: 'tabs-bar' },
    h('nav', { class: 'tabs', 'aria-label': label }, items.map(it => h('a', { class: 'tab', href: it.href, 'aria-current': it.active ? 'page' : null },
      h('span', { text: it.label }), it.count === undefined || it.count === null ? null : badge(it.count)))),
    h('span', { class: 'grow' }), right || null);
}

// ── Popovers and menus ──

let openPop = null;

function closePopover() { if (openPop) { const p = openPop; openPop = null; p.close(); } }

function popover(anchor, content, opts) {
  closePopover();
  const o = opts || {};
  const box = h('div', { class: cls('popover', o.cls), role: o.role || 'dialog', 'aria-label': o.label || null }, content);
  const r = anchor.getBoundingClientRect();
  box.style.setProperty('top', Math.round(r.bottom + 6) + 'px');
  if (o.alignLeft) box.style.setProperty('left', Math.round(r.left) + 'px');
  else box.style.setProperty('right', Math.round(window.innerWidth - r.right) + 'px');
  const onKey = e => { if (e.key === 'Escape') { closePopover(); anchor.focus(); } };
  const onDown = e => { if (!box.contains(e.target) && !anchor.contains(e.target)) closePopover(); };
  document.body.appendChild(box);
  document.addEventListener('keydown', onKey);
  document.addEventListener('mousedown', onDown);
  openPop = { close() { box.remove(); document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onDown); } };
  return box;
}

// items: [{ label, icon, onclick, checked }]. An item with `checked` (true or false) is a checkbox that says whether it is
// on; choosing it calls onclick(on) and leaves the menu open with focus on it, so several can be changed in one go.
function openMenu(anchor, items) {
  const blank = () => h('span', { class: 'i i-14' });
  const mark = on => (on ? icon('check', 14) : blank());
  const list = h('div', { class: 'menu', role: 'menu' }, items.map(it => {
    const box = typeof it.checked === 'boolean';
    const b = h('button', { type: 'button', class: 'menu-item', role: box ? 'menuitemcheckbox' : 'menuitem', 'aria-checked': box ? String(it.checked) : null },
      box ? mark(it.checked) : it.icon ? icon(it.icon, 14) : blank(), h('span', { text: it.label }));
    b.addEventListener('click', () => {
      if (!box) { closePopover(); it.onclick(); return; }
      const on = b.getAttribute('aria-checked') !== 'true';
      b.setAttribute('aria-checked', String(on));
      const old = b.firstChild;
      b.insertBefore(mark(on), old);
      b.removeChild(old);
      it.onclick(on);
      b.focus();
    });
    return b;
  }));
  popover(anchor, list, { role: 'presentation' });
  if (list.firstChild) list.firstChild.focus();
}

const ASK_FOOT = 'The dashboard does not run Claude. Claude asks you before anything changes.';

function askClaudeButton(prompts) {
  const b = button({ variant: 'icon', icon: 'message-circle', label: 'Ask Claude' });
  b.addEventListener('click', () => {
    const rows = prompts.map(p => h('button', { type: 'button', class: 'ask-row', onclick: () => { closePopover(); askClaude(p); } },
      h('span', { class: 'grow', text: p }), icon('corner-down-left', 14)));
    popover(b, [h('p', { class: 'ask-head', text: 'Ask Claude' }), h('div', { class: 'ask-list' }, rows), h('p', { class: 'ask-foot', text: ASK_FOOT })],
      { cls: 'ask', label: 'Ask Claude' });
  });
  return b;
}

// ── Dialogs, toasts, drawers ──

// o: { title, icon, body, footer, wide, cls, bare (no head), label, onCancel }
function openDialog(o) {
  const dialog = h('dialog', { class: cls('dialog', o.wide && 'wide', o.cls), 'aria-label': o.label || o.title || null });
  let closed = false;
  const close = () => { if (closed) return; closed = true; if (dialog.open) dialog.close(); dialog.remove(); };
  const cancel = () => { close(); if (o.onCancel) o.onCancel(); };
  append(dialog, [
    o.bare ? null : h('div', { class: 'dialog-head' }, o.icon ? icon(o.icon, 16) : null, h('h2', { text: o.title }), h('span', { class: 'grow' }),
      button({ variant: 'icon', icon: 'x', label: 'Close', onclick: cancel })),
    o.bare ? o.body : h('div', { class: 'dialog-body' }, o.body),
    o.footer ? h('div', { class: 'dialog-foot' }, o.footer) : null,
  ]);
  dialog.addEventListener('cancel', event => { event.preventDefault(); cancel(); });
  document.body.appendChild(dialog);
  dialog.showModal();
  return { dialog: dialog, close: close };
}

// The preview's words as Hunter wrote them: the first sentence (what happens) stands out, the rest follows in plain
// type, so a long preview reads as a lead and its details rather than one block.
// The preview's sentence: its first line in bold when it has lines (a list follows), else its first sentence.
function willHappen(text) {
  const all = String(text || '').trim();
  const line = all.indexOf('\n');
  const cut = line >= 0 ? line - 1 : all.search(/[.!?](\s+)(?=[A-Z“"(])/);
  const first = cut < 0 ? all : all.slice(0, cut + 1).trim();
  const rest = cut < 0 ? '' : all.slice(cut + 1).trim();
  return h('div', { class: 'will-happen' }, h('p', { class: 'will-lead', text: first }), rest ? h('p', { class: 'will-rest', text: rest }) : null);
}

// The preview's sentence, anything else to show (every email of a batch), and Cancel / Confirm. Focus starts on Cancel.
// The preview's data_note is for Claude, not the owner: it is never shown here.
function confirmPreview(shown, extra) {
  return new Promise(resolve => {
    let settled = false;
    let opened = null;
    const done = ok => { if (settled) return; settled = true; opened.close(); resolve(ok); };
    const no = button({ label: 'Cancel', onclick: () => done(false) });
    const yes = button({ variant: 'primary', label: 'Confirm', onclick: () => { yes.disabled = true; done(true); } });
    opened = openDialog({ title: 'Check this before you confirm', icon: 'shield-check', wide: true, onCancel: () => done(false),
      body: [willHappen(shown.will_happen), extra || null],
      footer: [no, yes] });
    no.focus();
  });
}

function toast(text, tone) {
  const place = document.getElementById('toasts') || document.body;
  const t = h('div', { class: cls('toast', tone), role: tone === 'bad' ? 'alert' : 'status' }, dot(tone === 'bad' ? 'red' : 'green'), h('span', { text: text }));
  place.appendChild(t);
  let timer = setTimeout(() => t.remove(), 7000);
  t.addEventListener('mouseenter', () => clearTimeout(timer));
  t.addEventListener('mouseleave', () => { timer = setTimeout(() => t.remove(), 3000); });
  return t;
}

// o: { title, body, onClose }; the page places it beside its table inside a .with-drawer
function drawer(o) {
  const el = h('aside', { class: 'drawer', 'aria-label': o.title },
    h('div', { class: 'drawer-head' }, h('h2', { text: o.title }), h('span', { class: 'grow' }), button({ variant: 'icon', icon: 'x', label: 'Close', onclick: o.onClose })),
    h('div', { class: 'drawer-body' }, o.body));
  el.addEventListener('keydown', event => { if (event.key === 'Escape') o.onClose(); });
  return el;
}

// o: { id, checked, label }; returns { input, el }
function toggle(o) {
  const input = h('input', { type: 'checkbox', role: 'switch', class: 'toggle-input', id: o.id, checked: o.checked || null, 'aria-label': o.label || null });
  return { input: input, el: h('span', { class: 'toggle' }, input, h('span', { class: 'toggle-track', 'aria-hidden': 'true' }, h('span', { class: 'toggle-knob' }))) };
}

function skeleton(kind) {
  const bar = c => h('span', { class: 'sk ' + c });
  if (kind === 'table') return h('div', { class: 'sk-table' }, Array.from({ length: 8 }, () => h('div', { class: 'sk-row' }, bar('w60'), bar('w40'), bar('w30'))));
  return h('div', { class: 'sk-cards' }, Array.from({ length: 4 }, () => h('div', { class: 'sk-card' }, bar('t'), bar('n'), bar('c'))));
}
