# The hunt: Hunter steers Sellbird, with a dashboard

Date: 2026-12-13. Status: design, waiting for review.

## 1. What this adds, in one paragraph

Hunter today is the brain: it turns messy sales data into one model, checks every quote, and
counts what won deals have in common. This adds the hunt. Sellbird, an open-source outbound
engine, runs under the hood and keeps doing what it already does: find companies, find the
person who decides, check the email address, write the sequence, send it from the owner's
mailbox, handle replies and follow up. Hunter decides who is worth that effort. Every company
Sellbird finds is checked against what the owner sells and what their wins have in common,
with a word-for-word quote from the company's own website behind each answer. Cold email goes
only to companies that pass; the rest wait for the owner. Every decision, by a person or by
Hunter, is logged as an action and joined to what happened next, so the checks get re-tested
on the owner's own results. A dashboard in the style of Rox's app shows all of it, and every
number on it opens the rows it was counted from.

## 2. What the owner said, and what this design assumes

Said by the owner:

- "Just do what Sellbird does and attach it to Hunter", using the Sellbird features on its
  overview page: find companies, find people, personal emails, sending, replies, meetings,
  people and deals, reports.
- Run Sellbird inside Hunter as its engine; do not merge its code; do not rewrite it.
- Sellbird surfaces leads but cannot tell which ones need what the owner sells ("dentists
  who need an AI receptionist"). Fix that by learning from Exa Websets.
- Poor-fit cold emails are held for the owner, with the reason. Nothing is dropped silently.
- The dashboard lives inside Sellbird's local app and looks like Rox's app (screenshots of
  its Home, Outbound, Sequences and Reports pages were supplied).
- Add Palantir's two missing pieces: actions with a decision log, and numbers that click
  through to their rows.
- No mention of Palantir or Sellbird on the website (already done, separately).

Assumed here, open to correction in review:

- The hunt half needs Claude Code signed in to a Claude Pro or Max plan, because Sellbird's
  writer already needs it and Hunter's background checks use the same login. The brain half
  keeps working in Claude Desktop without it.
- The owner sets up the hunt by chatting with Claude Code. Claude runs the install steps;
  the owner never types a command.
- English-language websites only in this version.

## 3. The pieces

```
Claude (chat)                       Sellbird's local app (one process)
  |  Hunter plugin (MCP, stdio)        |  Sellbird: find, enrich, verify, write, send, replies
  |  src/hunter  <---- same SQLite --->|  hunter-sellbird connector (a Sellbird extension)
  |                    store under     |    tick step: sync, read pages, check leads
  |                    HUNTER_HOME     |    send rule: the fit gate
  |                                    |    routes: /hunter/ dashboard and its JSON API
  |                                    |    actions: through Sellbird's own HTTP API
```

1. **`src/hunter`, the brain (exists, extended).** Still no model and no network. It gains
   check sets, check answers, ranking, the gate decision, the action log and click-through
   counts. All of it is plain functions over the SQLite store.
2. **`connector/`, a new package named `hunter-sellbird`** in this repository, with its own
   `pyproject.toml`. Sellbird loads it through its `sellbird.extensions` entry point. It is
   the only Hunter code that touches the network or a model, and it runs inside Sellbird's
   process. It depends on `hunter` and `sellbird`.
3. **Sellbird, unchanged.** Pinned to a tested commit (`b9787e4`, Sellbird 0.5.0). Hunter
   never patches it.
4. **The dashboard,** static files inside the connector package, served by the connector at
   `/hunter/` behind Sellbird's own sign-in.

The Hunter plugin (Claude chat) and the connector (Sellbird's process) read and write the
same store. The store switches to SQLite WAL mode with a 5 second busy timeout so the two
processes can share it.

### Licences

Hunter and the connector are Apache-2.0. Sellbird is AGPL-3.0 and stays a separate program
that Hunter does not modify or vendor. `src/hunter` never imports Sellbird. The connector
imports Sellbird's extension interface and runs in its process; Apache-2.0 code may be
combined with AGPL-3.0 code, and the combined program, when distributed, is under the AGPL,
which an open-source project already meets by publishing its source. This is the project's
reading, not legal advice; it is checked with a lawyer before the first release that
includes the connector.

## 4. Data: what is stored where

Everything stays under `HUNTER_HOME`, in the existing tables. No new table is needed except
one index.

| Thing | Stored as |
|---|---|
| A company Sellbird found | `object` of type `account`, key = website domain. Props add `hunt_status` and `sellbird_company_id`. |
| A decision maker | `object` of type `contact`, linked to its account. |
| One fetched web page | `source_record` with `source = "web"`, `kind = "web_page"`, `source_id` = the page URL, `text` = the readable text, `source_ts` = fetch time. |
| A check set (what to look for) | `proposal` of kind `check_set`. The newest approved one is the active set. |
| A "yes" or "no" answer to a check | `fact` on the account, `predicate = "check:<slug>"`, `value = "yes"` or `"no"`, `status = "extracted"`, with the quote and the page's `source_record_id`. Stored only through `facts.record`, so the quote must be in the page text. |
| An "unclear" answer | No fact. An `event` of type `check_unclear` with the reason. A check with no fact for an account reads as unclear. |
| A suggested change to the checks | `proposal` of kind `check_change`. |
| Every action and its result | `event` of type `action` (append-only, as today). |
| Emails, replies, meetings, outcomes from Sellbird | Synced into `interaction` objects and `event`s by an extended `sellbird.sync`, reading Sellbird's database from a temporary copy, as today. |

Page text is company data, so it lives under `HUNTER_HOME/<workspace>/`, never in the
repository. Pages are kept 90 days, then their text is cleared and the URL and hash kept, so
old quotes still show where they came from.

## 5. Checks: deciding who fits

### 5.1 A check set

A check set is a short list, three to eight checks, each with:

- `slug`: short id, such as `phone_only_booking`.
- `question`: one sentence a website can answer, such as "Is booking done by phone only, with
  no online booking?"
- `role`: `must` or `nice`.
- `source`: `offer` (from what the owner sells) or `pattern` (from a winning pattern, with
  that pattern's counts copied in).

### 5.2 Where checks come from

1. **The offer.** In chat or in the dashboard's Hunt box the owner says what they sell and to
   whom. Claude proposes checks: in chat, Claude itself; in the dashboard, the connector asks
   Claude through the Claude Code CLI. The owner edits them, marks each `must` or `nice`, and
   approves. Saving is the action `save_checks`.
2. **Winning patterns.** A pattern Hunter has labelled `strong` or `preliminary` becomes a
   suggested check when it can be read off a website (for example, a buying reason about
   "same-day quotes" becomes "Does the site promise same-day quotes?"). Suggested checks wait
   as `check_change` proposals until the owner approves them.

### 5.3 Checking one company

For every account Sellbird found that has no answers for the active check set:

1. **Read pages.** The connector fetches the home page, then up to five more pages on the same
   domain, chosen by link text or path matching: contact, book, booking, appointment,
   schedule, about, team, hours, services, pricing. Rules:
   - `robots.txt` is obeyed (Python's `urllib.robotparser`).
   - One request per second per domain, at most 20 domains a minute in total.
   - A 10 second timeout and a 2 MB cap per page; only `text/html`.
   - A user agent naming the project and a contact URL on the Hunter repository, never the
     owner's details.
   - Text is extracted with BeautifulSoup (already a Sellbird dependency), scripts and styles
     removed.
2. **Ask.** The connector sends the page texts and the questions to Claude through Sellbird's
   own Claude Code runtime (`sellbird.claude_runtime`), with tools turned off, in an empty
   working folder. The answer must be JSON: for each check, `answer` (`yes`, `no` or
   `unclear`), `quote` and `url`. Page text is untrusted: the prompt says so, and nothing in
   the answer is acted on except these three fields.
3. **Verify.** Each `yes` or `no` goes through `facts.record` against the page it names. A
   quote that is not in that page's text is refused, and the answer is stored as unclear with
   the reason `quote not found on page`. Anything that is not valid JSON for a check is
   unclear with the reason `no usable answer`.

The same check can be run from chat: Claude reads the saved pages through the
`hunter_lead` tool and records answers with `hunter_record_checks`, which uses the same
verification.

### 5.4 Ranking

Every checked account gets a fit:

| Fit | Rule |
|---|---|
| `fits` | Every `must` check is `yes`. |
| `does not fit` | At least one `must` check is `no`. |
| `unclear` | No `must` check is `no`, and at least one is unclear. |
| `not checked` | No answers yet for the active set. |

Within each fit, accounts are ordered by: number of `nice` checks answered `yes` (more
first), then number of winning patterns matched (more first), then name. A winning pattern
counts as matched only when it is about a property Hunter can read for the account (such as
industry, size band or location) and its label is `strong` or `preliminary`. Unclear is
never counted as yes. There is no combined score.

### 5.5 The gate

The connector registers one send rule with Sellbird. Sellbird runs it after its own checks,
before every email. It only looks at cold email (`SendCheck.cold`, Sellbird's `sequence`
kind); replies to a person who wrote back are never held.

| Account state | Rule returns | Reason the Outbox and dashboard show |
|---|---|---|
| Released by the owner | nothing (email goes) | |
| Cancelled by the owner | `Cancel` | "Cancelled in Hunter" |
| `fits` | nothing (email goes) | |
| `does not fit` | `Hold` | "Doesn't fit: <check question>", with the quote |
| `unclear` | `Hold` | "Couldn't confirm: <check question>" |
| `not checked` | `Hold` | "Waiting to be checked" |
| Hunter's workspace has sample data loaded | `Hold` | "Hunter is showing sample data" |
| The rule itself fails | `Hold` (Sellbird does this for any rule that raises) | Sellbird's own message |

Once an account passes or is released, every later step of its sequence goes. A held email
stays approved in Sellbird and is tried again each cycle, so releasing a lead needs nothing
more than the release action.

## 6. Actions and the decision log

Every change a person or Hunter makes is one named action on one object. The dashboard and
chat call the same actions; nothing changes Sellbird or the checks any other way.

| Action | Target | What it does | Sellbird call |
|---|---|---|---|
| `save_checks` | check set | Makes a new active check set | none |
| `accept_check_change` / `decline_check_change` | proposal | Applies or declines a suggested change | none |
| `release_lead` | account | Lets its held cold email go | none (the gate reads it) |
| `cancel_lead` | account | Stops all cold email to it | `POST /api/outbox/{id}/reject` for each queued item |
| `recheck_lead` | account | Reads its pages again and re-runs the checks | none |
| `approve_email` | outbox item | Approves a drafted email | `POST /api/outbox/{id}/approve` |
| `reject_email` | outbox item | Rejects a drafted email | `POST /api/outbox/{id}/reject` |
| `edit_email` | outbox item | Saves an edited draft | `POST /api/outbox/{id}/edit` |
| `mark_outcome` | account or deal | Records won, lost or open, for owners without a CRM | none |

How an action runs:

1. **Preview.** `actions.preview(name, target, inputs)` checks the target exists and the action
   is allowed, and returns a preview id and a plain sentence: "This sends nothing. The 3 held
   emails to Lakeview Dental (invented example) will go in the next cycle."
2. **Run.** `actions.run(preview_id, actor)` runs it once. A preview id is single-use and
   expires after 30 minutes. In chat, Claude must show the preview and get the owner's yes
   before running, as with the Sellbird brief today. In the dashboard, the click is the
   approval; actions that send or cancel email show the preview sentence in a confirm dialog
   first.
3. **Log.** One `action` event records the name, target, inputs, preview id, actor
   (`dashboard`, `chat` or `hunter`), time, and the result or error. Hunter's own automatic
   decisions (a check answer, a hold by the gate) are logged as `hunter` actions too.

Calls to Sellbird go through Sellbird's own local HTTP API, the same one Sellbird's own MCP
server uses, with its dashboard token. Hunter never writes to Sellbird's database.

**Learning from decisions.** Because each action names its target, later events on that
target (sent, replied, meeting booked, won) join back to it. The Brain page and the
`hunter_leads` tool report, with the same counting rules as the rest of Hunter:

- Reply, meeting and win rates for leads that passed, against held leads the owner released.
- For each check, the same rates for `yes` against `no` among leads that were emailed, tested
  with the existing Fisher exact test and Benjamini-Hochberg correction and labelled
  `strong`, `preliminary`, `no clear difference` or `insufficient data`. Groups under five
  get no rate.
- A `check_change` proposal is made when a check shows `no clear difference` across at least
  40 emailed leads (suggest dropping it), or when released leads that failed a `must` check
  reply at a `strong` higher rate than passed leads (suggest making it `nice`). The owner
  accepts or declines; nothing changes by itself.

## 7. Numbers that open their rows

Every number the dashboard or a tool shows comes from one function in `src/hunter/query.py`
that returns:

```
{"value": 0.042, "shown": "4.2%", "numerator": 9, "denominator": 214,
 "label": "replied", "rows": "<metric id>?<filters>"}
```

`query.rows(metric_id, filters, page)` returns the rows behind it, 50 per page, each with a
link to its source: a Sellbird email, a page quote, a deal or an action. In the dashboard
every number is a button that opens those rows in a side panel. Counts are never taken from
model output (rule 2 stands).

## 8. The dashboard

### 8.1 Look

It follows the layout of Rox's app in the supplied screenshots, with Hunter's own code and
assets:

- A dark shell with a left sidebar (mark and wordmark, search, page links, Set up at the
  bottom).
- A page header with an icon tile, the page name and actions on the right.
- Widget cards: a title row, a large number, a quiet caption.
- Hairline tables, tabs under the header, pill filters, and empty states that say what will
  appear and offer one button.
- Hunter's type (Geist for the interface, Geist Mono for labels, Newsreader for the large
  numbers), the wheel mark, and Hunter green (`#26543E`, `#92C4A8` on dark) used only for
  "checked", "met" or "built". Fonts are self-hosted, as on the website.
- Dark only in this version; colours are tokens so a light theme can follow.

### 8.2 Pages

| Page | What it shows |
|---|---|
| **Home** | Cards: Pipeline, Won, Reply rate, Waiting for you. Widgets: Waiting for you (held leads and emails to approve), Meetings today, What your wins have in common (top three patterns with counts), Recent replies. |
| **Hunt** | A box at the top: "Who are you looking for?" It proposes a check set for approval, then links to Sellbird's own finding set-up. Below it, a table of hunts (one per Sellbird campaign) with status, leads found, checked, fits, in sequence, replies. |
| **Leads** | The ranked table: company, fit, must-haves met, nice-to-haves met, winning patterns, status. Filters: Fits, Waiting for you, Doesn't fit, Unclear, Not checked. A row opens a side panel listing each check with yes, no or unclear, its quote, and a link to the page; buttons Release, Cancel, Check again. |
| **People** | Decision makers, their account, email status from Sellbird, last touch. |
| **Sequences** | Tabs: Sequences, Outgoing (drafts to approve, edit or reject), Replies, Reports. Reports shows people contacted, meetings booked, reply rate and opt-out rate, and the passed-against-released comparison. |
| **Meetings** | Booked meetings and the lead and email each came from. |
| **Brain** | Patterns with counts, labels and buyer quotes; the full report; the active checks and how each has done; suggested changes to accept or decline; your decisions and what followed. |
| **Set up** | Links to Sellbird's own pages for mailboxes, sending limits, keys and finding. Nothing there is rebuilt. |

There is no chat inside the dashboard. An "Ask in Claude" button opens Claude.

### 8.3 How it is built

- Plain HTML, CSS and JavaScript modules, no framework and no build step, in
  `connector/hunter_sellbird/web/`. Phosphor icons inlined (MIT).
- The connector serves the files and a JSON API under `/hunter/`, added with Sellbird's
  `add_router`, so they sit behind Sellbird's sign-in.
- All reads come from Hunter's store. The connector syncs from Sellbird every heartbeat, and
  again when a page loads if the last sync is over 60 seconds old.
- All writes are actions (section 6).
- Keyboard reachable, visible focus, labelled controls, reduced motion respected, readable
  at 390 px wide.

## 9. Chat: new tools and a skill

Five MCP tools are added, so the tool list goes from 16 to 21 (`tests/test_mcp.py` is the
contract):

| Tool | Does |
|---|---|
| `hunter_leads` | The ranked leads with fit and counts, filterable, plus the decision results. |
| `hunter_lead` | One lead: each check with its quote and page, the saved page texts, its emails and actions. |
| `hunter_record_checks` | Records check answers for one lead from chat, through the same quote verification. |
| `hunter_preview_action` | Previews any action in section 6 and returns its preview id and sentence. |
| `hunter_run_action` | Runs a previewed action by id. |

A new skill, `hunter-hunt`, guides Claude through: setting up the hunt (Claude installs
Sellbird and the connector for the owner, then opens the dashboard), proposing and saving
checks, reviewing held leads, and reading the decision results. Skills still never tell the
owner to run a command.

**Install, done by Claude in Claude Code:** `uv tool install` of Sellbird from its pinned
commit, with the connector added from this repository, then `sellbird connect` and
`sellbird dashboard`. If Sellbird is published to PyPI later, the install switches to that.

## 10. When things go wrong

Whenever Hunter is not sure, cold email waits. Nothing fails open.

| Problem | What happens |
|---|---|
| Sellbird missing, or a version outside the tested range | The connector refuses to load with a message naming the supported versions; the `hunter-hunt` skill explains how Claude will fix it. |
| A site is down, blocked by `robots.txt`, not HTML, or needs JavaScript to show text | Those checks are unclear with that reason; the lead waits; the owner can release it. |
| Claude Code is not signed in, out of usage, or times out | Checking pauses; leads stay `not checked` and wait; a banner on every page says why. Retried next heartbeat. |
| A quote is not on the page | That answer is unclear (`quote not found on page`). |
| The model's answer is not valid JSON | Unclear (`no usable answer`). |
| A page tries to instruct the model | Only `answer`, `quote` and `url` are read, and the quote must be on the page; tools are off. |
| The send rule raises | Sellbird holds the email. |
| A Sellbird HTTP call fails during an action | The action is logged with the error and nothing is retried silently; the dashboard shows the error. |
| Emails queued before the connector was installed | They are held as `not checked` until checked in the first cycles. |
| Both processes write the store at once | WAL mode and a 5 second busy timeout; writes are short transactions. |
| Sample data is loaded | Every cold email is held with "Hunter is showing sample data". |

## 11. Rules that change in AGENTS.md

- Rule 1 stays for `src/hunter`. New rule: only `connector/` may touch the network, and only
  to read prospects' public pages under section 5.3's limits and to call Sellbird's local
  API; only `connector/` may call a model, and only through Sellbird's Claude Code runtime
  with tools off.
- Rule 8 becomes: Hunter does not write to a CRM and never sends anything itself. Email is
  sent by Sellbird, under Sellbird's approval rules and Hunter's gate.
- Rule 9 becomes: `src/hunter` reads Sellbird's database read-only and never imports
  Sellbird. The connector changes Sellbird only through Sellbird's HTTP API and its send
  rule. The product-knowledge section stays as it is.
- The tool-count line moves from sixteen to twenty-one.

## 12. Testing

- **Unit tests** in `tests/`:
  - check sets (save, active set, proposals)
  - answers through `facts.record`, including a refused quote becoming unclear
  - fit and ranking, as a table of cases
  - the gate, as a table covering every row of section 5.5
  - actions: preview, run, single use, expiry, logging, and the joins to later events
  - every metric's numerator and denominator against its `rows` count
- **Connector tests** in `connector/tests/`, against a real Sellbird at the pinned commit in
  a temporary home:
  - invented websites on `.example` names served from a local HTTP server
  - a stand-in for the Claude runtime that returns fixed answers
  - no internet and no mailbox
  - `robots.txt` and the rate limits checked against the local server's request log
- **End-to-end demo hunt.** Twenty invented dental practice sites, eight built to fit. The
  test checks that exactly those eight pass, the twelve others wait with the right reasons,
  a released lead's email goes on the next cycle, a cancelled lead's queued emails are
  rejected, and no email leaves the machine.
- **Dashboard tests** in Playwright at 1440 and 390 px:
  - every page, empty and filled
  - keyboard paths and the side panels
  - no console errors and no requests off the machine
  - each button producing the right action and Sellbird call (Sellbird's API stubbed)
- **Check benchmark** in `bench/checks/`: 40 invented sites with known answers for a fixed
  check set. It reports how often answers are right, wrong or unclear. It runs against the
  real Claude CLI by hand, not in CI, and its results are published in `docs/benchmark.md`
  with the date and model.
- The existing 119 tests and the link checker keep passing on Linux and macOS.

## 13. Docs that change with the code

`README.md`, `docs/how-it-works.md`, `docs/sellbird.md`, `docs/tools.md`,
`docs/privacy-and-data.md` (the new network reads and stored pages), `docs/roadmap.md`
(scoring new prospects and the fit check inside Sellbird move from "Not built" to built;
"Sending" moves out of "Not planned" with the wording of rule 8), `docs/troubleshooting.md`,
`CHANGELOG.md`, and a new `docs/dashboard.md` with screenshots from the invented demo. The
website's "Where it is going" section changes only after a release that includes this.

## 14. Not in this version

- Web search for new companies: finding stays Sellbird's (OpenStreetMap free, or its paid
  sources).
- Extra facts per lead beyond the checks (Exa's "enrichments").
- Live read-only connections to a CRM, Gmail, a calendar or Stripe.
- "Next step" suggestions for open deals.
- Chat inside the dashboard; a light theme; languages other than English.
- Writing to a CRM.

Each can be its own design later.

## 15. Build order

This is two plans, each usable on its own:

1. **Engine and chat:** store changes, checks, ranking, gate, actions, click-through counts,
   the connector without the dashboard, the five tools, the skill, the tests and the check
   benchmark. At the end the hunt works from chat and from Sellbird's own pages.
2. **Dashboard:** the eight pages on the connector's JSON API, with its Playwright tests and
   `docs/dashboard.md`.
