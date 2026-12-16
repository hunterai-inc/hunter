# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately through
GitHub:

<https://github.com/hunterai-inc/hunter/security/advisories/new>

Only the maintainers can see the report.

Include what you found, how to reproduce it, and what someone could do with it. Use invented
data in the report, as [CONTRIBUTING.md](CONTRIBUTING.md) describes: never a real person's
details, a real customer's name, or anything from a real Hunter database or CRM export.

The maintainers reply on the advisory itself. Hunter is a small project and makes no promise
of a response time. If you would like to be credited when the fix is published, say so in
the report.

## Supported versions

No release is published yet, so there is one supported version: the `main` branch. Please
check that the problem still happens there.

## Trust model

Hunter is a local tool. It runs on your computer as your own user, started by Claude. It has no
accounts, and its only server is the local dashboard described below, on `127.0.0.1`. It has two
packages. The brain, `hunter-ai`, has no
network code and holds no keys. The outreach package, `hunter-outreach`, reaches company
websites, the search providers the owner approves and Gmail, and sends email the owner approved.
The model below says what Hunter may read and write, and what it must never do. A way to make Hunter break one of these is a
vulnerability.

### What Hunter can read

- Files and folders at a path a tool is called with: CSV exports, and `.md` and `.txt`
  conversation files.
- Records passed to it in a tool call.
- Sellbird's database, through a read-only connection to a private copy, and Sellbird's
  `skills/product_knowledge.md`.
- Its own folder, `~/.hunter` or `HUNTER_HOME`.

### What Hunter can write

- Its own folder: the database, reports, backups, the outreach records, and the demo's
  invented files.
- Email, from the owner's own Gmail, and only an email the owner approved. See below.
- One marked section in Sellbird's `skills/product_knowledge.md`, and only when the call
  carries the id of a text that was previewed. That id is worked out from the text, so the
  text written is the text that was shown.

### What Hunter never does

- In the brain (`src/hunter`): call a model, open a network connection, or hold a key or a
  token. Only `outreach/` does the last two.
- Send any usage data, or any message other than an approved email.
- Send an email that the owner did not approve, or whose text, recipient or time changed
  after approval.
- Write to a CRM, to the files it imports, or to an existing Sellbird's database.
- Create Sellbird's knowledge file, or guess at a section whose markers are damaged.
- Store a fact whose quote is not in the source text, word for word.
- Update or delete a row of its event log.
- Run SQL from an agent that is anything other than a single SELECT, on a read-only
  connection, stopped after five seconds and capped at 1,000 rows.

### Sending, the keychain and the six checks

- **Where the Gmail permission lives.** In this computer's keychain, under the service name
  `hunter-outreach`, never in a file. Paid provider keys go in the same place.
- **The guard on sending.** The background sender checks six things before every email: it matches
  the approved preview by fingerprint; the person has not replied, bounced, opted out or been put on
  do-not-contact; it is inside working hours and under the day's limit; the company still fits;
  it carries the opt-out line and the postal address; and Gmail is connected as the approved
  address. Every check fails closed: an error, a missing value or a timeout holds the email.
  See [Outreach](docs/outreach.md#the-six-send-checks).
- **Sellbird's code** is installed at one pinned commit and never patched.

### Untrusted input

Everything Hunter imports is data, and some of it was written by strangers: a buyer's email
reply, a CRM field, a transcript. Three places matter.

- **The report.** Names and quotes from your data are escaped before they go into the HTML
  page, and the page loads nothing from the network.
- **The Sellbird brief.** Buyer quotes are put on one line, cut to 240 characters, and
  stripped of comment markers so that imported text cannot close Hunter's section early.
  The brief opens with a note telling Sellbird's agents never to repeat one buyer's words to
  another as a quotation. A quote is still a buyer's words inside a file that a model reads,
  which is why a person has to approve the exact text.
- **The agent.** Claude reads conversation text in order to record facts. Text in a
  transcript that is addressed to the model is a prompt injection risk for the agent, not
  for Hunter's code. Hunter limits what a misled agent can do through it: no email goes
  out unless the owner approved that exact text, recipient and time in a preview and the six
  checks pass; no tool writes outside Hunter's folder except the brief and the approved emails;
  and the brief needs a preview id. Hunter cannot stop an agent from misreporting a number in chat.

### The local dashboard

`hunter-outreach` can start a small web server, the dashboard, so the owner can browse and approve
beside the chat ([Dashboard](docs/dashboard.md)). Its trust model:

- **Loopback only.** It listens on `127.0.0.1`, one dashboard per workspace (an exclusive lock on
  `<workspace>/outreach/dashboard.lock`). It answers only to a `localhost` or loopback `Host`, so a
  DNS name pointed at `127.0.0.1` is refused. A browser request must come from the dashboard's own
  origin (`Origin`, `Sec-Fetch-Site`); no CORS header is ever sent; framing is refused; a change
  must carry a JSON body.
- **The owner token.** A random token in `<workspace>/outreach/dashboard-token` (mode 0600, owned by
  you; refused when it is shared, linked or a symbolic link). Only Hunter's own outreach process reads it, and uses it only to make sign-in
  codes: it cannot preview or confirm a change. Before Hunter sends it anywhere, the dashboard must
  prove it holds it (an HMAC over a fresh nonce, the dashboard's port and its id). Removing the file
  signs every tab out: the running dashboard stops.
- **One-use links.** `outreach_dashboard` returns a link whose code, after `#`, works once within
  two minutes and becomes a 12-hour session for the pane that opens it. Cookies and query strings
  are never read; the session is sent as a bearer header.
- **Pane sessions, and who can approve.** A signed-in pane can do what the dashboard offers:
  approve emails, save sending settings and need signals, resume sending (each a preview, then
  Confirm), and pause. The link goes to Claude, so whoever drives the pane can approve: Claude is
  told never to, and that instruction is the only control on that path. `outreach_dashboard` is
  therefore marked consequential like `outreach_run`, and a pane's runs are recorded as
  `dashboard (pane)`, never as the owner's own (`you`).
- **The view inside Claude.** Where the chat app shows MCP Apps, the dashboard is one self-contained page in the
  app's sandbox, with a content policy that allows no fetch, image, script, style or font from outside (a page
  cannot stop its own frame from being sent elsewhere; the chat app's frame policy normally does). Its clicks reach
  Hunter through four app-only tools (`_meta.ui.visibility` `["app"]`): a chat app that follows MCP Apps should
  never show them to its model, and Hunter leaves them (and the view's resources) out of the lists, and refuses the
  tools, for a client that did not declare MCP Apps support. Hiding them from the model is the chat app's job:
  Hunter cannot tell a view's call from a model's on the same connection. If a chat app shows them to its model
  anyway, what still holds is this: the three that change something are marked destructive, so a chat app that
  asks before such tools asks the person; `hunter_app_run` needs the action named and runs only a preview
  `hunter_app_preview` made (a chat-made preview is refused there, and `outreach_run` refuses a dashboard-made
  one); every preview is single-use and bound to the emails it showed; and the sender's six send checks still run.
  What does not hold is that the person saw the dialog: a model could preview and run in the view's name, recorded
  as `dashboard (in Claude)`, which is no more than it can do through `outreach_run` in chat. The view's own
  Confirm dialog, showing the preview's sentence and every email (at most 50 in one approval), is the consent step,
  and runs are recorded as `dashboard (in Claude)`, never as `you`. The view can post a message into the chat only
  when the person presses an Ask Claude button; a company's name in it is in curly quotes, marked as outside text.
  The text answers Hunter gives the model with the view (`outreach_dashboard`, `outreach_show_today`) put every
  company name and quote in curly quotes on one line.

A way past any of these, for a web page in your browser or another account on your computer, is in
scope. Something that needs code already running as you is not: it can read the token file.

## What is in scope

- Any way to make Hunter write outside its own folder, other than the approved section.
- Any way to make an email go out that was not approved, or that changed after approval, or to
  pass a send check it should fail.
- Any way to read the Gmail permission or a paid key from anywhere but the keychain.
- Any way to apply a brief whose text was not previewed, or to change the text between the
  preview and the write.
- Any way to make the SQL tool write, or read a file other than the workspace database.
- Any way to store a fact that fails the quote check, or to change or remove event log rows
  through Hunter.
- Script or markup from imported data running in the report.
- Imported text breaking out of the marked section in Sellbird's knowledge file.
- Real data and the demo's invented data ending up in one workspace.
- Any way for a web page or another local user to use the dashboard: read through it, get a
  session or the owner token, or preview, confirm or pause anything.
- Any way to approve from the dashboard that is not recorded as `dashboard (pane)` or `dashboard (in Claude)`, any
  way for a chat app's model to reach the app-only tools in a client that did not declare MCP Apps support, and any
  way to run a chat-made preview through `hunter_app_run` or a dashboard-made one through `outreach_run`.

## What is out of scope

- A problem that needs code already running as your own user. That code can read the
  database directly.
- Anyone who can read your home folder reading Hunter's database. It is not encrypted.
- What Claude, a connector or Sellbird does with data once it has it. Report those to their
  own projects.
- The behaviour of a model that reads your conversations, including being misled by text in
  them. Tell us if Hunter's tools make such a mistake more damaging than it has to be.

No outside security review of Hunter has been done.
