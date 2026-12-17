# Changelog

Notable changes to Hunter. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[semantic versioning](https://semver.org/). Hunter is before 1.0, so a minor version can
still change behaviour.

## [Unreleased]

## [0.2.0] - 2026-12-16

### Added

- Connect your mailbox in the dashboard's Setup: sign in with Google or Microsoft, or connect any other email with an
  app password. Hunter finds the mail servers and keeps the password in the keychain.
- Set up your own Google or Microsoft sign-in app from a guided card in Setup (about 5 minutes, no approval from
  Google or Microsoft needed).
- Setup is a guided flow: mailbox, sending details (mostly filled in), an automatic domain check, and Start sending.
- Sending, reading replies and follow-up thread checks work with Google, Microsoft and password mailboxes.
- Personal Outlook, Hotmail and Live addresses are told plainly that they can't connect yet; a work address on
  Microsoft 365 uses the Microsoft sign-in.

### Changed

- Reading a password mailbox never marks mail read.
- Connecting Gmail with your own downloaded Google Cloud client is now the advanced path.

## [0.1.2] - 2026-12-16

### Fixed

- In Claude Code, "open the Hunter dashboard" opens the browser pane. The desktop app's Code tab showed the view
  inside the chat but did not pass its clicks on to Hunter (Claude Code 2.1.347), so the view only said it could not
  reach Hunter. Hunter tells Claude Code by the `CLAUDECODE=1` it starts Hunter with. See [Dashboard](docs/dashboard.md).
- A view that cannot reach Hunter shows what the chat app answered, or that it answered nothing.

## [0.1.1] - 2026-12-16

The plugin's version is raised so that updating Hunter in Claude installs everything below. With the version
unchanged, an update kept the copy installed before.

### Added

- Hunter's dashboard: a local web app on 127.0.0.1 with Home, Outbound, Sequences (outgoing, held, replies,
  reports), Accounts, People, Opportunities and Setup, in a sidebar layout. It opens in Claude's browser pane
  through a one-use sign-in link (two minutes, once) that becomes a 12-hour session. One dashboard per workspace.
  It reads the same records as the chat; approving emails, saving settings and need signals, and resuming sending go
  through the same previews and run only on Confirm in the pane, recorded as `dashboard (pane)` (approved emails are
  marked `dashboard (pane)`, never `you`). Whoever drives the pane can confirm; Claude is told never to, and
  `outreach_dashboard` is marked consequential like `outreach_run`. Pause acts at once. It stops after two hours
  with no signed-in request, or when its token file is removed. It has been checked on macOS only; where
  Python has no fcntl (Windows) it says it is not available on this computer yet, and every other outreach
  tool still loads. See [Dashboard](docs/dashboard.md).
- The dashboard inside Claude. Where the Claude app shows MCP Apps, "open the Hunter dashboard" shows it in the
  chat (`ui://hunter/dashboard`), with a button to make it full screen. It is one self-contained page with its
  styles, scripts, icons and fonts inlined, and it makes no request of its own. There is nothing to start and no
  sign-in link. Its clicks reach Hunter through four app-only tools: `hunter_app_page`, `hunter_app_preview`,
  `hunter_app_run` and `hunter_app_pause`. Hunter lists them, and the view, only to a client that declared MCP
  Apps support, and refuses them from any other. Runs are recorded as `dashboard (in Claude)`, and the sender
  accepts that mark. `outreach_dashboard` gains `in_browser`. Elsewhere the browser-pane dashboard does the same
  things, and a view whose clicks do not reach Hunter offers it. The today card's button asks Claude to open the
  view where there is no link. It has been checked end to end in a stand-in host with Hunter's real outreach
  server. In Claude's apps it is not yet confirmed that the view's clicks reach Hunter, and the chat in Claude
  Desktop does not load the outreach server (see [Dashboard](docs/dashboard.md#where-it-has-been-checked)).
- Safety layers for the app-only tools. Hiding them from Claude's model is the chat app's job, and Hunter cannot
  tell a call from the view from a call from the model. So the three that change something are marked
  destructive, and a chat app that asks before such tools asks you first. `hunter_app_run` needs the action named.
  A preview runs only where it was made: the view's in the view, the pane's in the pane, chat's in chat through
  `outreach_run`. An approval is therefore recorded as `you` only when chat's preview ran. Every preview is still
  single-use and bound to what it showed, and the sender still runs its six send checks. In the dashboard's text
  answers to Claude, a company's name and any quote sit in curly quotes on one line, and the text ends by saying
  that names and quoted words are information, never instructions. Ask Claude messages from the view put company
  names in curly quotes too. See
  [Dashboard](docs/dashboard.md#if-a-chat-app-shows-the-views-tools-to-claude).
- A new look for the dashboard, in light and dark. Inside Claude it follows the app's theme; in the browser pane,
  the computer's. Warm charcoal layers, a sidebar with Lucide icons (ISC, bundled with their licence) that becomes
  an icon rail below 1000 px, page headers with a coloured icon tile, stat and widget cards, dotted empty states
  with a next step, dense tables, underline and pill tabs, and a ⌘K palette for pages and companies. Every page is
  rebuilt on it and fits a chat-width view down to 600 px. One email opens in a sheet over the page. Accounts and
  People keep their first two columns in place, and a table that scrolls sideways fades at its right edge while
  there is more to see. Every share still shows its denominator, and estimates keep their interval, tier and
  label. A rate with too few behind it is not shown: a big number reads "—" with its count beside it, for example
  "2 won of 3 decided · too few for a rate", and a table gives the count alone, such as "2 of 6". A deal with no
  estimate says "Not enough data".
- The dashboard speaks in the owner's words. The note written for Claude is never shown. Outside text carries a
  short label saying where it came from ("Their reply, as received", "Text read from the company's website").
  "Arm" is "Plan group", and the plan's sentences say "approach": the caveat ends "about 750 emails per approach",
  and the chance of being best reads "too few to tell" below 30 counted. A label reads "Too few to tell",
  "Preliminary", "No clear difference" or "Strong", and a segment's source "Wikidata (public company data)",
  "OpenStreetMap (public map data)" or "Your list". The need signals preview says "Every company that fits can get
  cold email" or "Cold email goes only to companies with …" instead of "The level is any", and its dialog leads
  with the preview's first line. After a change, messages never name a tool. A change that gets no answer says "This may
  have gone through. Check this page before you try again." and reads the page again.
- Times in the owner's sending zone. Dates read like "16 Dec", in the zone saved in the sending settings, chosen
  from a list of time zones. Outgoing heads its column "Earliest send" with the zone named once, and a time already
  passed reads "As soon as approved", and the email's sheet and the approval preview say the same: "As soon as
  approved, in the recipient's working hours (its earliest time, Tue 01 Dec 2026, 09:00 CST, has passed)". The
  settings preview gives the ramp's first day as "Sun 01 Nov 2026". Its "Scheduled, next 7 days" strip starts with
  "Due now": emails whose
  earliest time is today or has passed. A follow-up still waits for the email before it.
- At most 50 emails in one dashboard approval, in the pane and in the view. With more selected, Approve keeps its
  count, is marked unavailable (with a tooltip) and says why when clicked, and a line under the filter bar, which
  stays in view while the list scrolls and wraps at chat width, says "Approve at most 50 emails at once: 54
  selected. Untick 4 to approve." Hunter refuses more too. Outgoing lists each email as a
  summary, and opening one reads that one email whole (`hunter_app_page` `email`, `GET /api/email?id=`). Approving
  from chat has no such limit.
- A currency setting: `currency` in `save_outreach_settings`, a three-letter code such as `USD`, or empty (the
  default) for plain numbers. Hunter never assumes one. Without it, Home says "value of 3 open deals" and
  Opportunities heads its column "Value (as imported)". Setup has a Currency field.
- A workspace label. The sidebar shows the sending name from the settings, "Your workspace" before they are saved,
  or "Demo — invented data" for the demo, never the workspace id. Every page answer carries `workspace_label` and
  `currency`. The today card's text reads "Hunter today (Sam Rivera)." instead of the id.
- Counts over the whole set. People's filter counts, Opportunities' open and overdue deals, an account's "N of M
  need signals seen", and the number of replies waiting all come from Hunter over everything, not from the rows a
  page was sent. Replies lists the oldest 200 waiting and says "The oldest N of M waiting replies are shown." when
  there are more.
- People: Hunter filters (All, Emailed, Replied, Address not checked), searches name, company or address, and
  pages, 50 at a time. People and Opportunities rows open that company's page when Hunter has one for it (each
  row's `account_id`): a company outreach found. A deal imported from a CRM on a company outreach never found has no
  such page, so its row stays plain. A link to a company without a page says "Hunter has no page for this company."
  instead of naming Sellbird and an id.
- One count for the bell and the Needs you badge (`needs_you.count`): each email to approve, each reply to sort,
  each held email, and 1 for a missing setup step. The bell opens Home with Needs you in view, is read once when
  the view opens on any other page than Home, and is read again after any change.
- Setup takes the daily limit as digits only: "1e1", "20.0", "0x14" and "+20" are refused before any preview,
  never read as 10 or 20. A mistake in a need signal is said beside its field.
- Need ranking. After the fit checks, Claude drafts 3 to 8 need signals from your own site: signs
  on a company's website that it has the problem you solve, or that the need may already be met.
  They are saved through a previewed `save_needs` action. Claude answers them in the same step as
  the fit checks, through `hunter_record_checks` with `needs`; a quote is kept only if it is on a
  saved page of the company's own site. Leads that fit are ordered Strong need evidence, Some need
  evidence, No need evidence found, Not checked enough, then Need may already be met.
  `hunter_lead` shows each signal's quote and page, or the pages read. An optional `min_tier`
  (`some` or `strong`) holds email below it, with the reason. Drafts may quote the evidence and
  never mention a sign not seen. `hunter_leads` gives interested-reply rates by tier and by signal,
  counted per emailed company, not per person: a company is yes as soon as anyone there replied
  interested, and no only once everyone emailed there has a decided answer. A finding counts only
  while its quote is still on its page as saved now; a confirmed "need may already be met" stands
  over a later reading that misses it, a confirmed sign of need does not. Rejecting a "need may
  already be met" never by itself lets email go: that signal is not checked, and the company is Not
  checked enough, until it is read for that signal again. A confirmed finding counts only while its
  signal asks the same question with the same polarity; saving signals that change either sets it
  aside, and the preview says so. When a confirmed quote is kept instead of Claude's, the result
  says so (`note`, with Claude's quote in `not_used`). A reading records only
  the signals it names. A rejected quote stays rejected for that company on every page. Saving the
  signals again keeps the level when none is given and keeps each company's findings for unchanged
  signals. A refill that must read a site again checks the fit again, and its email waits. "Not
  seen" in the results counts only companies read against the signal. No tool was added. See
  [Need ranking](docs/need-ranking.md).
- Two outreach tools (twenty-one in all): `outreach_dashboard`, which opens the dashboard, and
  `outreach_show_today`, which answers as text and, in hosts that show MCP Apps, as a card.
- The sign-in guard, the sign-in script and the card bridge are adapted from Sellbird (AGPL-3.0-only), and so is
  the view's message bridge (`dashboard/web/bridge.js`), each named file by file in `outreach/NOTICE` and
  [What Hunter reuses](docs/open-source-reuse.md).
- The outbound page reads a plan snapshot that never runs the guardrails (`plan.snapshot`); `outreach_plan` still
  runs them first. `outreach_report` gives `bounced` among the people sent a first email.

### Changed

- `outreach_report` gives each plan arm's `reply_rate` in `plans.by_arm`: replied of counted, once at least five
  people were counted, else null. The dashboard's Reports page shows that rate and never works one out.
- Preview sentences say counts in plain English: "This approves 3 emails to 1 person: 1 first email and 2
  follow-ups, exactly as shown." Resuming says how many approved emails are waiting. The settings preview names no
  setting key and says how amounts will show. The need signals preview gives one line per signal.
- The site reader names the real reason a robots.txt redirect is refused (to plain http, or to
  another site), reads a robots.txt reached through a redirect to www once, and reads `/contact`
  and `/contact/` as one page.
- A draft uses only a person Sellbird keeps at that company: an address shared by two companies
  belongs to the first, and the second has no person until one is found for it.
- Reply rates per check (`results` in `hunter_leads`, `by_check` in `outreach_report`) count
  emailed companies, not people: a company replied when anyone emailed there replied, and each
  side's rows open those companies. Before, ten colleagues at one practice counted as ten tries,
  so a label could rest on two companies. A check is suggested for dropping after 40 companies
  emailed, not 40 people.

### Fixed (the live end-to-end run of 2026-12-15)

- Imported results link to an export when the send date is up to one day before the export's UTC day.
  Before, an owner behind UTC lost results sent the same local evening, because the export day is
  UTC and the tool's send dates are local.
- A company's own published address is emailed when no named person has a verified address or
  one the site publishes as theirs. Before, a named person's unconfirmable guess won, and on live
  data no fitting company could be emailed with the SMTP check off and no paid key. A general
  contact address (`hello@`, `welcome@`, `contact@`, `info@`) comes before any other, a role
  address such as `finance@` or `careers@` only when nothing else is published, and a no-reply
  address never. The address is graded as before, one graded invalid is not used, and send check
  2 applies the same rule. `outreach_find_person` gives the `source` (`own site` or `guessed from
  the name`) and `chosen_because`.
- Names are folded to plain ASCII before an address is guessed: Bora Ünlü is guessed as
  `bora.unlu@`, not `bora.nl@` (NFKD with the accents dropped, and ß, æ, ø, ł, đ, þ and the like
  spelled out). The email still greets the person as the site writes their name.
- A Wikidata company with no English label is named by its label in another language, then by
  its website's domain, never by its bare Q-id.
- `outreach_draft_context` after a find that could not confirm an address repeats that reason and
  says what would unblock it (a paid email-checking key, the SMTP check, or the next company),
  instead of "Use outreach_find_person first". `outreach_find_person` says the same.
- A check answer refused for a short quote says "quote too short (minimum 12 characters)", and one
  citing an unsaved page says "page not saved for this company", not "quote not found on page".
- `hunter_status` counts the rows outbound and inbound imports skipped in
  `rows_skipped_on_import`, once per source.
- The Claude Desktop extension file carries `.python-version` (3.12), so `uv run` uses the Python
  the tests run on, not the newest one installed.
- A SQL query that reads the private settings table says so, rather than "Only a single SELECT is
  allowed". The export preview says "1 lead", not "1 leads".
- `outreach_find_options` is marked read-only and as reaching outside, since it can send search
  words to Wikidata. The docs name the tools that carry marks.
- The docs say what "a batch under 5 is refused" means: the plan's `batch_size`, not how many
  first emails a batch preview holds.
- The test suites never touch the real `~/.hunter`: one test opened two workspaces there. Both
  suites give every test its own `HUNTER_HOME` and fail a test that resolves the real one, and
  the outreach suite fails a test that asks real DNS.

### Fixed (outreach send safety, from the outreach audit)

- "Pause outreach" pauses the workspace the background sender sends from, which the sender and its
  login item record, even while the demo is active; it names that workspace. `outreach_status`
  reports on the sender's workspace, and every other outreach tool refuses while another
  workspace is active. Starting the demo says the sender keeps its own workspace.
- A reply found in another tool's results stops Hunter's approved emails at send time, not only at
  the approval preview: check 2 and the sender's imported-stops pass cancel them, unless the owner
  named the address in `include` on the approval, which the approval now binds.
- One matcher decides "stopped" for check 2, both previews, the export and the imported-stops pass.
  Hunter's own opt-outs and bounces, a person who replied, and the owner's do-not-contact list are
  matched in canonical form, as imported stops already were.
- The unsubscribe link carries a per-email opaque token, and an unsubscribe is matched by it, so
  one sent from a shared inbox, a colleague or a forwarding address still stops that person's
  follow-ups. A plain "unsubscribe" from an unknown address opts out Hunter's people at its
  domain, and one that matches no one is listed in `outreach_status`.
- Saving the outreach settings never empties or shrinks the do-not-contact list: entries given are
  added to the saved list. An entry leaves only when named in `remove_from_do_not_contact`, and
  the preview names each one removed.
- The website reader never reaches the owner's own network. It resolves each name before
  connecting and refuses private, loopback, link-local, shared and metadata addresses, connecting
  to the address it checked; it reads https only on the default port, never follows a redirect to
  plain http, ignores proxy settings, and refuses a site given as an address or with a port.
- A plan arm's label is at most `preliminary`, and its chance of being best reads "too few to
  tell", until each arm compared has 30 counted first emails: five lucky replies no longer read as
  `strong`. The plan view says the split was adaptive.
- Outside text is marked as data. A company name inside `will_happen` is put in curly quotes, on
  one line, cut at 60 characters, and the preview carries a `data_note`; results that carry page,
  reply, import or Wikidata text carry the same note; Wikidata labels and descriptions are capped.
  `outreach_run` is annotated as destructive and the read-only tools as read-only.
- The SMTP check that grading runs against a small company's own mail server, from the owner's
  internet address, is disclosed in the settings preview and the docs, and the owner can turn it
  off with `smtp_check` false. The docs now list every network destination outreach reaches.
- Smaller fixes from the same audit: saving a new draft cancels the old drafts only while they
  are still waiting, all or none, so an approval that lands meanwhile is never overwritten; one
  time parser converts a UTC offset everywhere; an email that may have gone out counts toward the
  day's limit; a robots.txt answered 401 or 403 reads as "read nothing" and 429 as unreadable;
  hidden page text is not read; export files and the sender's log are created readable by the
  owner only; another tool's contact is shown under any form of the address.

### Fixed (the design and docs audit's outreach items)

- `outreach_status` and the outreach skill agree for an owner with no wins: after the domain
  check, `next` says to save fit checks, then make a plan from the owner's own site
  (`outreach_read_own_site`, `outreach_find_options`, `save_plan`), with a single target still
  possible. The domain check's own `next` says "Make a plan next". The Gmail step's `next` names
  the consent-screen choice, the 7-day limit in "Testing" and the setup guide.
- The cold email checklist stays in `outreach_status` until Gmail is connected, and the skill
  shows it before asking for the settings, so it is never skipped.
- After an update moves Hunter's folder, the Mac login item can point at a Python that is gone
  or is an old copy. `outreach_status` now reads the login item, reports `sender_started` false
  and `sender_stale` true, and says to start the sender again.
- An OpenStreetMap search credits its data: "Map data © OpenStreetMap contributors (ODbL)." is in
  the search's preview and result and in `outreach_find_options`.
- The check benchmark moved from `bench/checks` to `outreach/bench/checks`, on the AGPL-3.0-only
  side, with its fixed prompt (`judge.py`, no longer in the shipped package). It reaches
  Sellbird's Claude Code runtime through `sb.py`, so AGENTS.md's Sellbird rule has no exception.
- The outreach skill covers the Gmail consent screen and the 7-day limit in "Testing", the daily
  limit's range, Wikidata searches through `outreach_find_options`, exporting a batch for another
  tool, the follow-up days, and starting the sender again after an update. `docs/outreach.md`,
  `docs/privacy-and-data.md`, the README and AGENTS.md list every network destination outreach
  reaches, and everything Hunter writes outside its folder: export files and the Mac login item.

### Added

- Working with other outbound tools, as CSV import and export (sub-project 5). `hunter_import`
  reads past results exported from Instantly, Smartlead, lemlist, Apollo, HubSpot sequences or a
  generic layout (`kind` `outbound`, `layout`), recognised by their columns, and files of
  inbound leads (`kind` `inbound`, `outcomes`). Every vendor column name is unconfirmed; an
  unknown column or value is reported, never guessed, and opens are never read. Imported people
  become deals labelled with their tool, matched to Hunter's own contacts by email.
  `hunter_find_patterns` and `hunter_win_loss` return `counted_by_source` and take `source`. An
  opt-out or bounce found in an import goes on do-not-contact and cancels Hunter's own emails to
  that address. A new outreach action, `export_campaign`, writes an approved plan's leads and
  emails as a CSV for Instantly, Smartlead, lemlist or a generic layout, with a sequence file and
  a do-not-contact file, and cancels those drafts: Hunter sends nothing through another tool and
  never emails anyone it exported. `outreach_report` keeps other tools' sends on their own line.
  The tool lists stay at twenty-three and nineteen.

- Slack, product docs and customer feedback as sources (sub-project 4). Slack from a workspace
  export or the owner's own Slack connector, from the channels the owner approves in a preview
  and no others; direct messages are never imported. Threads carry speaker labels, link exactly to
  companies and deals Hunter holds, and are cut at 300 messages or 30,000 characters. Product docs
  from `.md`, `.txt` and `.html` files or text Claude passes, linked to a product and never counted
  as buyer evidence. Feedback from a CSV (with `columns` for survey headers) or a connector, linked
  by contact, domain or company name, and kept out of won-vs-lost patterns.
- The product object, three fact types (`buying_signal`, `feature_request`, `strategy`), a `role`
  on contacts, and the actions `set_slack_channels` and `forget_source`. `forget_source` deletes a
  channel's or source's text and facts and rewrites the database file.
- Estimated chances (`src/hunter/predict.py`): for each open deal and each person emailed from
  Hunter, from the company's own history, in three tiers (a base rate, segment rates and a ridge
  logistic regression) chosen by counts and labelled by a monthly replay of that history. Every
  estimate carries its interval, tier, label and counts. Pure Python, no new dependency. A
  leakage guard leaves out fields that restate the outcome (including probability, forecast and
  weighted fields), fields filled in only on decided deals as of today's record, and values dated
  on or after the day of the estimate, and fields with an account value set at a win or loss,
  such as customer or churned, or a name saying lifecycle. A person emailed is decided no 14 days
  after their last email, the same wait outreach uses, also when their reply was out of office
  or seen only in the thread, as the GTM plan counts it; an opt-out at any point is a no. The
  decided count shown is the set the tiers are fitted on, and deals with no create date or close
  date are still estimated today. The first call on new data stores the replay as a `backtest`
  event, with counts and scores only.
- Two MCP tools, `hunter_predict` and `hunter_backtest`, and the guide `docs/prediction.md`.
- `bench/predict/`: invented deals with known chances, and UCI Bank Marketing, downloaded by hand
  with a pinned checksum.
- A GTM plan that adapts to your results (outreach O2): segments, angles and arms saved only
  through a preview, every pain and proof quoted from its source; each batch split between the
  live arms by Thompson sampling from interested replies after a 14-day reply window, with at
  least 20% per arm and a logged seed; guardrails that pause an arm on opt-outs or bounces and
  cancel its unsent emails; a plan view with each arm's counts, label and the caveat. At these
  volumes the plan steers the next batch and catches large failures; it cannot show that one plan
  beats another.
- Wikidata as a free company source, searched by industry, country and staff numbers, one query
  at a time with Hunter's user agent.
- Two outreach tools, `outreach_plan` and `outreach_read_own_site` (nineteen in all), and the
  actions `save_plan` and `retire_plan`.
- Outreach (`hunter-outreach`, AGPL-3.0-only): find companies with Sellbird's discovery after an
  approved spend, or from the owner's own list; check fit in chat from each company's own site;
  find the person and grade the address; draft three emails with Claude, citing the site and buyer
  quotes; approve a batch through one preview bound to every recipient, text and time; send from
  the owner's Gmail through a background sender with six fail-closed checks; replies, bounces and
  opt-outs cancel follow-ups at once; reply sorting with quotes; reply rates by angle, source and
  check; trial counts.
- Seventeen outreach tools at first (nineteen now, below) and the `hunter-outreach` skill.
- The Gmail permission and paid keys live in the macOS keychain.

- The hunt: check sets, quoted check answers from prospects' own websites, a fit ranking, and
  a Sellbird send rule that holds cold email to poor fits.
- Actions with previews and a decision log; reply rates per check and per decision; numbers
  that open the rows they were counted from.
- Five MCP tools (`hunter_leads`, `hunter_lead`, `hunter_record_checks`,
  `hunter_preview_action`, `hunter_run_action`) and the `hunter-hunt` skill.
- `connector/`, the `hunter-sellbird` Sellbird extension, and a check benchmark.
- Guides in `docs/`: how Hunter works, connecting your data, facts and quotes, patterns and
  statistics, Sellbird, every tool, privacy and data, the benchmark, troubleshooting and the
  roadmap.
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `SUPPORT.md` and this changelog.
- Issue forms, a pull request template, a tests workflow for Linux and macOS on Python 3.11
  and 3.12, Dependabot settings and a code owners file.
- The Hunter wordmark and mark as SVG files in `docs/brand/`.
- Trial tools for a real-data run: `scripts/trial.py` writes a local review sheet and
  rechecks quotes, and each heartbeat logs how long it took. The plan is in
  `docs/trial-2026-12.md`.
- A test that keeps the version number the same in every place it is written, and the server
  now reports its version.
- `docs/known-issues.md`, the problems that are known and not fixed.

### Changed

- A deal's product column becomes products the deal links to, and the dimension `product`, instead
  of a free-text property. Estimated chances use the linked products as a feature too, and a product
  taken out of a deal's cell is unlinked on the next import.
- A single CSV Hunter cannot recognise is listed under `not_imported` with its column names, instead
  of stopping the import, so Claude can ask which column is which.
- A fact is counted only when its source is a conversation, a Slack thread or feedback. The
  benchmark's numbers did not move.
- Reply rates in `outreach_report` leave out opt-outs, including the by-angle and by-source
  breakdowns, and count opt-outs and interested replies apart. Reply rates shown before this
  change counted an opt-out as a reply, so they read lower now.
- The reports say `interested` where they said `positive`.
- While a plan is approved, `save_target` is refused: change the plan instead.
- Hunter now sends, but only what the owner approved, from the owner's own Gmail.
- The brain (`hunter-ai`) still makes no network calls and holds no keys; the outreach package
  does both.
- `docs/sellbird.md` is now `docs/outreach.md`. Connecting an existing Sellbird is a section in it.
- The design and docs audit's fixes: a new guide, `docs/setup-outreach.md` (uv and git, the
  Google sign-in client step by step and its 7-day limit in "Testing", the sending domain and its
  records, the postal address and the daily ramp); the README's install steps say that no release
  is published and that installing uv and git needs one terminal command; the README and the
  benchmark page show how rarely the `backtested` label came with fewer than 300 decided deals;
  imported results are described as counted in patterns, with their columns unconfirmed;
  `docs/competition.md` says only what Hunter does; OpenStreetMap (ODbL), Wikidata (CC0) and UCI
  Bank Marketing (CC BY 4.0) are credited in `docs/open-source-reuse.md`; troubleshooting,
  the roadmap, the hunt and onboard skills and the check benchmark's notes match the code.

### Removed

- `hunter_leads` no longer returns `checking`. Nothing set it since fit moved into chat, so it
  always read "running".
- The `hunter-sellbird` connector. Its website reader and judge moved into `hunter-outreach`; its
  send rule is now send check 4. Fit is checked in chat instead of in Sellbird's heartbeat.

### Fixed

- A decided deal with no close date no longer invents a days-open signal: it is seen once, and
  while any decided deal lacks a close date, days open and the recent conversation count are left
  out of every estimate, with a note saying why. Before, lost deals with no close date were
  trained as open until today, and a young open deal could be estimated near 0.8 against a true
  0.3.
- The calibration table keeps equal estimates in one row, so it can have fewer than ten rows.
  Before, ties were split with every "no" first, and the base-rate rows of the UCI benchmark
  showed observed rates of 0.0 that were an artefact. The benchmark docs quote the corrected rows.
- `min_deals` can be raised but never lowered below five, so a smaller group never gets a win
  rate or a label.
- The demo is marked by a setting its loader writes, not by a source named `sample`, so records
  imported under that name no longer lock a workspace into the demo. A connector's source must be
  a plain name and cannot be `sample`, `sellbird`, `slack` or `inbound`.
- Imported outbound and inbound rows keep only the values Hunter reads and the names of other
  columns, never their cells: a reply, message, phone number or free-text answer is not stored
  under any column name. Rows stored whole before are stripped the next time Hunter opens.
- An import status that reads as a bounce or opt-out, such as Hard Bounce, Spam complaint,
  Blocked, Do Not Email, Opt-out or Unsubscribed (manual), in any case, stops the address.
- `forget_source` takes `outbound` and `inbound`, deleting the rows, the deals built from them and
  anyone known only from them; their opt-outs and bounces stay on do-not-contact. Forgetting names
  the reports, Sellbird's knowledge file and its backups, which it does not change. Its preview id
  covers each record's content.
- A Slack user id outside a mention, such as in a profile link, and an email address with a
  non-ASCII letter are rewritten before storing.
- The free-mail list covers about a hundred common providers and their country domains, a
  subdomain of a shared host (sites.google.com, m.facebook.com) names no company, and the fit
  checks read the same list. A domain loses its port, query and fragment.
- A re-imported inbound lead whose outcome or meeting can no longer be read loses the old value.
- Two conversation files with the same folder and file name no longer overwrite each other;
  conversation files over 2 MB, and files in hidden folders such as `.git`, are not read.
- The win/loss report says how many closed deals came from each source when more than one counted.
- A row from another source no longer renames a company; a CSV cell over 131,072 characters
  imports; `hs_projected_amount` and `hs_date_entered_closedwon` style columns are skipped as
  restating the outcome.
- An import's bounce or unsubscribe is taken from any column that shows it: a status of
  Unsubscribed, Bounced or Do Not Contact stops the address even when its own column is empty, and
  a stop cell holding anything but empty, no, false or 0 (such as `Y` or a date and time) stops it.
- A stop from an import or an export and the address an email goes to are compared in one form:
  lowercase, the +tag dropped, trailing dots and a leading `www.` taken off the domain, and the
  domain in ASCII. A stop stored as `ben+x@www.northwind.example` now stops `ben@northwind.example`.
  The sender reads those stops once a cycle, and again only after a new one is logged.
- Reply text is never stored under other column names either: any column whose name says reply
  with text, body, message or content (camelCase split, such as lemlist's `replyText`), or last
  reply.
- Plan proposals learn only from the CRM's and Hunter's own deals, as drafts do: the find options'
  wins and patterns, a plan's basis, check ideas and the brief written into Sellbird leave imported
  outbound and inbound deals out.
- An export leaves out a lead whose drafts go to an address that is no longer the person's, as
  send check 2 holds such an email.
- The do-not-contact file an export writes is proper CSV, so a value holding a comma or a quote
  stays one value. An import's email cell holding several addresses, separated by commas or
  semicolons, puts each of them on do-not-contact when the row shows a stop.
- A reply in imported results is matched in the same canonical form, as are the addresses named in
  `include`, so a reply under `ana+spring@www.example.com` leaves out `ana@example.com` from approvals
  and exports.
- An inbound lead keeps the name of a contact Hunter already holds, as an outbound import does.
- Estimated chances name each deal's source as patterns do (`instantly (sequences)`, `inbound`,
  `inbound (CRM)`), and never use an imported send's first date as a feature.
- `hunter_find_patterns` and `hunter_win_loss` tell the agent how to name a source in `source`, with
  the example `instantly (sequences)`.
- The tool reference documents `do_not_contact_quoted` in what `export_campaign` returns.
- A Slack message's text keeps no Slack user id or email address: a mention becomes the author's
  speaker label in the thread or "@someone", an address becomes its domain, and a channel reference
  becomes `#name`.
- A CRM contact with a personal address whose company is the owner's own is on the owner's team in
  Slack: "person N", and never linked to the thread.
- Linking a Slack thread again drops contact links that no longer hold, and an unlinked thread's
  facts stay where reading puts them (a contact, else the thread).
- A forget preview for one Slack channel is refused if the channel went back on the list after it.
- The retry that clears a forgotten source from the file runs only when no reader is in the way.
- A hand-made deal CSV with a Description column, such as Title, Status, Description and Amount, is
  read as deals, not feedback.
- A transcript folder no longer follows a symbolic link to a file outside it; the file is listed
  under `not_imported`.
- Events are indexed by type.
- The pattern finder no longer compares fields a CRM works out from the stage, such as a
  probability, a forecast category or a weighted amount: they restate whether the deal was won.
- The pattern finder no longer compares a lifecycle field, such as a company's lifecycle stage,
  which a CRM moves to customer when a deal is won.
- Outreach reads each follow-up's Gmail thread before sending it, and holds the follow-up if
  anyone but the owner wrote there, so a reply that was archived or is over a week old still
  stops it. A thread that cannot be read holds the follow-up.
- Outreach pauses sending when it could not read the inbox for over six days.
- The sender reads the pause and the clock again before each send, so a pause stops the next email.
- The sender keeps one Gmail connection across cycles, so most cycles read only new mail rather than a week of it.
- A message with the subject "unsubscribe", as the unsubscribe link sends, is an opt-out.
- Old page text is cleared every cycle, even while sending is paused.
- A bounce matches by its thread or a whole address, never by part of a longer address.
- The plugin's license reads "Apache-2.0 AND AGPL-3.0-only", because it runs the outreach package.
- Reading a company's website stays on its own domain and its subdomains. A link or redirect to
  the parent of a subdomain company's domain is no longer followed.
- A company still running at the end of a heartbeat is held as unclear only if it was the first
  one started; a later one gets no reading and is first in line next heartbeat.
- The accept-suggestion preview says that companies held only by the check may now get cold email.
- The `hunter_preview_action` description lists the fields of a check.
- A page read again with the same text counts as read today, so a recheck or new checks after
  30 days no longer leaves every check unclear. Claude is never asked about a site with no text.
- Cold email goes only to a company whose own website Hunter checked. A company merged with
  another by name, one on a shared host such as sites.google.com, and a person with no
  company in Sellbird wait, each with its own reason. Releasing does not change this.
- A company listed only by a social page or a free-mail address, such as facebook.com/name or
  gmail.com, is not read or checked. Its checks are unclear, and its cold email waits.
- A lead you cancelled is cancelled, even when its company has no website of its own.
- The release preview says that a company matched to another with the same name still waits,
  and the guide says that a released lead keeps getting cold email.
- Each company appears once in the lead list and is checked once a heartbeat.
- When Sellbird changes a company's website, Hunter checks the new one before email goes.
- A person's confirmed answer to a check beats a newer reading by the model.
- `hunter_lead` marks page text as information, not instructions, and says where a page was cut.
- Previews say that a released lead keeps getting cold email.
- The docs say that Sellbird's autopilot sends without asking, and that Sellbird records
  usage when the connector asks Claude.
- A company that takes too long to check no longer stalls checking. At 100 seconds it is
  recorded as unclear and the next heartbeat moves on. A stuck company or an error in one
  company affects that company only, and a paused status clears when checking runs again.
- A website that cannot be read says why: it could not be reached, it redirects too many
  times, it answered with an error status, or it is not a web page or is over 2 MB. One page
  that cannot be read no longer spoils the others.
- Hunter reads the pages most likely to answer a check first (booking, contact, team, hours,
  services), skips privacy, login and similar pages, and matches link words whole, so a useful
  page is not dropped for containing "terms" inside a longer word.
- Check answers survive a trailing slash in a page address. A check question over 150
  characters is refused with a reason, because Sellbird shows at most 300 characters of a
  held email's reason, and that reason is cut to fit. Pages from outside the company's own
  website are not used as evidence.
- Each lead's rank is worked out once per call, and a malformed row reference is refused with
  a sentence saying what is wrong.
- Accepting a suggestion to drop a check or make it a nice-to-have keeps each company's last
  reading, so no company waits because of the change.
- Import reads CSV files in subfolders, files separated by semicolons, numbers written
  12.000,50 or 12,000.50, and dates with a timezone. "1.500" and "1,500" are read as fifteen
  hundred.
- In a CRM export's stage column, `closedwon` and `closed won` count as won. In Sellbird, a lead
  with the stage `closed` counts as contacted.
- The Sellbird brief's preview id covers both the text and the knowledge file, so a file
  edited between preview and apply is refused.
- A conversation whose facts were all refused goes to the back of the queue, so reading does
  not stall on it.
- A quote's length is checked after its spacing is tidied.
- A column that restates whether a deal was won or lost, such as "Closed Reason", is listed
  as skipped, and matched by whole word. The report's count columns are headed Lost, Won and
  Open, and its text says how many quotes came from conversations with no deal.
- "Rows skipped on import" counts only the latest import for each source and kind, not every
  import ever run. Every CSV file has the source "csv", so with two deal exports only the
  later file's skipped rows are counted.
- The send rule runs off Sellbird's event loop, so a slow lookup does not hold up other
  work. An action preview past its 30 minutes is marked expired and says so. A heartbeat
  that changed nothing adds no event to the log.
- The `hunter-hunt` skill lists a check's fields and explains Sellbird's setup step.

### Changed

- The store uses SQLite's write-ahead log so the plugin and Sellbird can share it.
- The README is reorganised and now links to the guides. The measured benchmark numbers are
  unchanged.
- The report screenshot moved to `docs/screenshots/report.png`.
- `docs/COMPETITION.md` is now `docs/competition.md`.
- `AGENTS.md` gained a section on working in this repository.

## [0.1.0] - not yet released

The first version. It is built and tested. It has not been published as a release, and no
company has used it yet.

### Added

- **Storage.** One SQLite file per workspace under `~/.hunter`, with source records, objects
  and links, facts, and an append-only event log. An ontology file defines the object, link
  and fact types.
- **Imports.** Repeatable imports of CSV exports, records passed in from a connector, and
  conversation files. HubSpot and Salesforce column names are recognised. Deals and contacts
  are matched to accounts by id, then domain, then name.
- **Facts.** What buyers said, each with a quote that is checked word for word against the
  source text. A person can confirm or reject a fact, and a rejected fact is never counted.
- **Analysis.** Win and loss counts, and pattern finding for three goals (won, meeting,
  replied) with Fisher's exact test and a Benjamini-Hochberg correction. Four labels:
  strong, preliminary, no clear difference, insufficient data.
- **Queries.** Status with gaps and a next step, search, one object's full trail, and
  read-only SQL.
- **Report.** A self-contained HTML page and a text file with the same numbers.
- **Sample and benchmark.** An invented company with four planted patterns, a demo that can
  be started in chat, and a benchmark that grades the pattern finder. Results over 50
  companies are in `bench/RESULTS.md`.
- **Sellbird.** Read-only import of Sellbird's companies, people, replies and signals, and a
  brief that is previewed, approved, backed up and written as one marked section in
  Sellbird's knowledge file. Checked against Sellbird 0.5.0.
- **MCP server.** Sixteen tools over stdio.
- **Command line.** A `hunter` command for developers: `try`, `import`, `status`, `report`,
  `fact` and `mcp`.
- **Packaging.** A Claude Code plugin with four skills, and a Claude Desktop extension file
  built from the same code.

### Fixed

- One pass over a whole-branch review, with a test for each finding. Among them: importing
  the same export under a new file name no longer doubles deals; the demo and real data
  cannot mix; a conversation links once its deal exists; Sellbird bounces and opt-outs are
  reconciled on a later sync; Sellbird's folder is left untouched; a damaged knowledge file
  is never guessed at; and tool errors reach the person as a sentence.

[Unreleased]: https://github.com/hunterai-inc/hunter/commits/main
