# The Hunter dashboard inside Claude — design

**Date:** 2026-12-15
**Status:** built without a review gate, as the owner asked. Open questions are settled as rulings
in §10, each with what it costs if wrong.
**Reads with:** `2026-12-15-need-ranking-design.md` (the Accounts page shows need tiers).

## 1. Why

Setting Hunter up in chat, the owner said "its making it so difficult". Every setting, check and
approval is a question and an answer in chat. Sellbird, which outreach is built on, shows the same
work in a dashboard that opens beside the chat, and as small cards inside it. The owner wants
that for Hunter, and wants it to look like the CRM screenshots the owner shared: a dark sidebar, a
Home page of widgets, and pages for outbound, sequences, accounts, people and opportunities.

Hunter takes the layout and feel from those screenshots, never another product's name, logo or
wording.

## 2. How it works

- A small local web app, `hunter-outreach dashboard`, serves the dashboard on `127.0.0.1` only.
  It reads the same two databases the MCP tools read (`hunter.db` and outreach's `sellbird.db`)
  and calls the same functions, so the chat and the dashboard always agree.
- A new outreach tool, `outreach_dashboard(page)`, starts the app in the background if it is not
  running, and returns a **one-use sign-in link** for Claude to open in its browser pane. The link
  carries a code after `#`, works once within two minutes, and becomes a 12-hour session for that
  pane. The owner can also open the dashboard in their own browser from the link.
- A second new tool, `outreach_show_today`, answers with plain text and, in hosts that support MCP
  Apps, a small card in the chat: what waits for the owner, what was sent today, and the top
  leads. Its one button asks the host to open the dashboard.
- Every change the dashboard makes goes through `actions.preview` → `actions.run`, the same
  single-use, 30-minute previews the chat uses. The dashboard shows the preview's `will_happen`
  sentence in a confirm dialog, and **Confirm** in the pane runs it with actor `dashboard (pane)`
  (see ruling 4). **Pause sending** acts at once, as `outreach_pause` does.

## 3. The server

Package `outreach/hunter_outreach/dashboard/` (AGPL, like the rest of outreach):

| File | Job |
|---|---|
| `app.py` | Starlette app: routes, static files, JSON API, idle shutdown |
| `auth.py` | adapted from Sellbird's `dashboard_auth.py` (AGPL-3.0, credited): loopback Host check, same-origin check (`Origin`, `Sec-Fetch-Site`), bearer token, JSON-only mutations, security headers (CSP, `frame-ancestors 'none'`), owner token file (0600), one-use pane codes (120 s, at most 10 open) redeemed for 12-hour sessions (at most 5), a cap on failed redeems |
| `api.py` | one function per page, returning JSON-ready dicts from existing functions |
| `run.py` | start in the background, address file, instance check, stop |
| `web/` | `index.html`, `app.css`, `app.js`, `auth.js`, `card.html`, fonts |

- **Port** 5577 by default; when taken, the next free port up to 5599. The address, port, process
  id and a random instance id are written to `<workspace>/outreach/dashboard.json` (0600).
  `GET /api/instance` (no sign-in) returns the instance id, so a caller can tell this dashboard
  from another program on the port.
- **Start.** `outreach_dashboard` reads `dashboard.json`; if the instance answers, it reuses it;
  otherwise it starts `python -m hunter_outreach dashboard --port N` detached (new session, output
  to `<workspace>/outreach/dashboard.log`), waits up to 10 seconds for `/api/instance`, then mints
  a code with the owner token over loopback.
- **Stop.** The app exits by itself after 2 hours with no request. `hunter-outreach dashboard
  --stop` stops it.
- **Workspace.** The dashboard serves one workspace: the one outreach serves (the sender's
  workspace rule applies). Its header names the workspace; the demo workspace is labelled
  "Demo — invented data".

## 4. Pages

Left sidebar, top to bottom: workspace name; **Search** (filters Accounts by name or domain);
**Home**, **Outbound**, **Sequences**; a divider; **Accounts**, **People**, **Opportunities**;
at the bottom **Setup**. Hash routes: `#home`, `#outbound`, `#sequences/outgoing|replies|reports`,
`#accounts`, `#accounts/<id>`, `#people`, `#opportunities`, `#setup`.

**Home** (widgets):
- Stat tiles: **Pipeline** (open deals' value and count), **Win rate** (won ÷ decided, with its
  denominator, or "not enough data"), **Won** (value and count), **Overdue deals** (open deals past
  their close date).
- **Needs you:** emails waiting for approval, replies to sort, held emails by reason, and the
  setup step still missing (from `report.status`). Each links to its page.
- **Today:** sent today and today's limit (the ramp), sender running or paused and why.
- **Top leads by need:** the first five fitted leads in rank order, with tier and one quote.
- **Insights:** the strongest win and loss patterns from `analyze`, with their labels.

**Outbound:** the active GTM plan — segments, angles, the live arms with their split and counts,
and the plan's caveat — plus the history of company searches. A **"What to ask Claude"** box gives
copyable lines ("Find 10 more companies for the plan", "Check the next companies' fit"), since the
dashboard does not run Claude.

**Sequences**, three tabs:
- **Outgoing:** emails waiting for approval, grouped by company, each with subject, body, the arm
  it belongs to and the need tier. **Approve selected** makes a `batch.preview` and shows its
  sentence, every email, the left-out list and the split, then **Confirm** runs it.
- **Replies:** replies waiting to be sorted and sorted ones, with the sort. Reply text is shown as
  untrusted text. Sorting stays in chat in v1 (the page says "Ask Claude to sort replies").
- **Reports:** people contacted, reply rate, interested rate, opt-out rate and bounce rate, each
  with its denominator; the same by plan arm, with the plan's caveat; need results by tier.

**Accounts:** the ranked leads table (`checks.rank`): name, domain, fit, need tier, evidence count,
state, last checked. Filters: fit, tier. A row opens the account: fit checks with answers and
quotes, need findings with quotes and URLs or the pages read, people found, emails and replies,
and the history.

**People:** contacts found, with company, title, email status, emailed and replied.

**Opportunities:** open deals with stage, value, close date and Hunter's estimate where
`predict` gives one — chance, interval, tier and label in one line — or "not enough data".

**Setup:**
- The setup checklist from `report.status`, each step with where to do it.
- **Sending settings** form (sender name, address, postal address, daily limit, hours, time zone,
  SMTP check, do-not-contact additions) → `save_outreach_settings` preview → Confirm.
- **Gmail:** connected or not; connecting stays in chat (it needs the downloaded client file and
  a browser sign-in), and the page says what to say.
- **Sending domain:** the last domain check and its fixes.
- **Need signals:** the active set, editable (question, observable, polarity, points, why,
  lowest tier to email) → `save_needs` preview → Confirm.
- **Fit checks:** the active set, read only, with "Ask Claude to change the checks".
- **Pause sending** (immediate) and **Resume sending** (preview → Confirm).

## 5. Look

Dark theme, as in the owner's screenshots: page `#0e0e10`, panels `#151518`, raised `#1c1c20`, borders `#26262b`, text
`#ececef`, muted `#8b8b93`, accent `#4f7cff`, good `#3fb68b`, warn `#d9a441`, bad `#e5484d`. Geist
for text, Geist Mono for numbers (the Geist fonts Sellbird ships, OFL). Base size 13 px, tight
spacing, 8 px radius, 1 px borders, no shadows. Widgets have a small title row and a clear empty
state ("No emails waiting"). Tables are dense with sticky headers. The layout holds from 900 px
wide (the browser pane) up.

## 6. API

All under `/api`, bearer-signed, JSON:

| Route | Returns / does |
|---|---|
| `GET /api/instance` | instance id (public) |
| `POST /api/pane/redeem` | one-use code → session token (public, rate-capped) |
| `GET /api/home` | the Home widgets |
| `GET /api/outbound` | plan view (read-only: it must not run the plan guard's writes) and find history |
| `GET /api/sequences/outgoing`, `/replies`, `/reports` | the three tabs |
| `GET /api/accounts?fit=&tier=&q=&offset=` and `/api/accounts/<id>` | ranked leads, one lead |
| `GET /api/people`, `/api/opportunities` | lists |
| `GET /api/setup` | checklist, settings, Gmail, domain, need set, check set |
| `POST /api/preview` | `{action, inputs}` for the allow-listed actions `approve_emails`, `save_outreach_settings`, `save_needs`, `resume_outreach` → `{preview_id, will_happen, …}` |
| `POST /api/run` | `{preview_id}` → runs it with actor `dashboard (pane)` (pane sessions only), then the outreach hook, as `outreach_run` does |
| `POST /api/pause` | pauses sending at once |
| `POST /api/pane/code` | owner token only: mints a one-use code (used by `outreach_dashboard`) |

The run route accepts only previews of the allow-listed actions. Every text that came from a page,
a reply, an import or Wikidata is returned as data and rendered with `textContent`, never as HTML.

## 7. The chat card

`outreach_show_today` declares `_meta.ui.resourceUri = "ui://hunter/today?v=<hash>"`. The resource
is `card.html` (`text/html;profile=mcp-app`), adapted from Sellbird's card bridge: it renders the
tool's `structuredContent` (needs you, today's sends, top three leads), follows the host's light or
dark theme, fits 320 px, and its **Open dashboard** button asks the host to call
`outreach_dashboard`. A host without MCP Apps shows the text answer. The card never approves,
sends or resumes.

## 8. Tools and docs

- Outreach tools go from 19 to 21: `outreach_dashboard`, `outreach_show_today`. The contract list
  in `outreach/tests/test_mcp.py`, `AGENTS.md` and `docs/tools.md` move with them.
- The outreach MCP instructions and `skills/hunter-outreach` say: offer the dashboard for setup,
  approvals and browsing; open the link in the browser pane; never click **Confirm** or **Approve**
  in the dashboard yourself — those clicks are the owner's.
- `docs/dashboard.md` (new): opening it, each page, sign-in and sessions, what it can change, and
  that it runs only on this computer.
- `docs/open-source-reuse.md` and `outreach/NOTICE`: Hunter now adapts parts of Sellbird's
  dashboard sign-in and card code (AGPL-3.0), named file by file.
- README: a short Dashboard section and screenshot.

## 9. Tests

- Auth: non-loopback Host refused; cross-origin `Origin` refused; no token → 401; a code works
  once, expires after 120 s, a used code fails; a session works; failed-redeem cap; JSON-only
  mutations; security headers present.
- API: each page route returns the shape above on the demo workspace and on an empty one; the
  outbound route writes nothing (no `gtm_arm_paused` events); preview/run refuses a non-listed
  action and a preview made for another action; run records actor `dashboard (pane)`; pause sets
  the paused flag.
- Untrusted text: a page quote containing `<script>` comes back as plain data; `app.js` contains no
  `innerHTML`, `outerHTML`, `insertAdjacentHTML` or `document.write`.
- Run: the address file is 0600; a stale address file (dead pid, wrong instance) is replaced; the
  idle timer stops the app.
- MCP: the two new tools are listed; `outreach_show_today` has `_meta.ui.resourceUri` and the
  resource has the MCP Apps MIME type; `outreach_dashboard` returns a link with `#code=`.
- End to end (audit stage): open the dashboard in a real browser on the demo workspace, visit every
  page, approve a batch through Confirm, and check every number against the MCP tools.

## 10. Rulings

1. **Starlette, not FastAPI.** Both are already installed through Sellbird; Starlette alone is
   enough for about 15 routes. Cost if wrong: none worth noting.
2. **No Chat, Automations, Meetings or Apps pages.** Hunter has no meeting booking or automation
   builder; empty pages would pretend it does. Cost if wrong: the sidebar is shorter than the screenshots'.
3. **Gmail connection and reply sorting stay in chat in v1.** Connecting needs the downloaded
   client file and a browser sign-in; sorting replies needs Claude to read them. Cost if wrong:
   two trips back to chat.
4. **Whoever drives the pane can approve.** The sign-in link Claude receives is approval-grade:
   the pane it signs in can confirm approvals, settings, need signals and resuming, with three HTTP
   requests and no click. Claude is told never to; that instruction is the only control on this
   path. So `outreach_dashboard` carries the same consequential annotation as `outreach_run` (a host
   that asks before consequential tools asks before opening it), the owner token cannot preview or
   run, and a pane's runs are recorded honestly: actor `dashboard (pane)`, and approved emails
   marked `dashboard (pane)`, never `you`. Cost if wrong: an approval the owner did not make, wider
   than chat's (no per-run prompt), visible afterwards in the log and the outreach records.
5. **Dark only.** The screenshots' look is dark. Cost if wrong: owners who want light mode wait.
6. **One workspace at a time.** The dashboard serves outreach's workspace. Cost if wrong: switching
   workspaces needs a restart.
7. **Copying Sellbird code** (auth, card bridge, fonts) changes the statement in
   `docs/open-source-reuse.md` that Sellbird code is never copied; both packages are AGPL-3.0, and
   the notice names each adapted file. Cost if wrong: none legally; the doc must stay accurate.
8. **No light-weight agent token.** Only the owner token (read from its 0600 file by the outreach
   process) mints sign-in codes; there is no separate agent key. Cost if wrong: none for one
   owner on one computer.
