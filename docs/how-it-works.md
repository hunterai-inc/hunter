# How Hunter works

Hunter is a plugin for Claude. It has two halves that never swap jobs.

- **Claude reads and reasons.** It opens your call transcripts and email threads, decides
  what the buyer said, and talks to you.
- **Hunter stores, checks and counts.** It keeps the records, refuses any claim that has no
  word-for-word quote behind it, and does every piece of arithmetic.

The brain, `hunter-ai`, has no model of its own, makes no network calls and holds no keys. The
outreach package, `hunter-outreach`, is the part that reaches company websites, the search
providers you approve and Gmail, and it holds the Gmail permission in this computer's keychain.
Every number
Claude gives you is meant to come from a Hunter tool, never from Claude's own counting. The
server tells Claude so each time it connects, and the analysis skill repeats it.

```text
 your files, a connector, Sellbird, outreach
              |
              v
   +---------------------+      asks, reads conversations,
   |       Hunter        | <--- records facts with quotes ---- Claude <--- you, in chat
   |  one SQLite file    | ---- counts, labels, quotes ------>
   |  on your computer   |
   +---------------------+
              |
              v
   a report on your computer; (only if you approve the text) one section in an existing
   Sellbird's knowledge file; and, through outreach, the emails you approved
```

## Four levels of storage

Everything is kept in one SQLite file. It has four levels, and each one can be traced to the
level below it. These are levels of storage, not the three layers of the README (the Revenue
Ontology, Intelligence and Execution).

| Level | What it holds | The rule code enforces |
|---|---|---|
| Source records | Your rows and files, as imported | Importing the same file twice changes nothing |
| Objects and links | Accounts, contacts, deals, products, conversations | Every property names the record it came from |
| Facts | What buyers said | Refused unless the quote is in the source, word for word |
| Event log | What was imported, read and decided | Append-only |

**Source records.** Each imported row or file is stored as it arrived, with a hash of its
content. Rows of another tool's results and of inbound leads keep only the values Hunter reads,
and the names of the other columns. On the next import, a row whose hash has not changed is skipped. A row that changed
updates its object in place.

**Objects and links.** There are five object types: account, contact, deal, product and interaction
(a call, meeting, email, note, Slack thread, product doc or piece of feedback). Each interaction
has a kind: conversation, slack_thread, product_doc or feedback. Eight link types join them, such as "this deal is with this
account" and "this conversation was about this deal". Each property on an object records
which source record set it, so any value can be followed back to a row.

**Facts.** A fact is a claim read out of a conversation: a type, a short value and a quote.
See [Facts and quotes](facts-and-quotes.md).

**Event log.** Imports, conversations read, facts reviewed, Sellbird syncs and briefs
written are logged. Two database triggers stop any update or delete on that table.

## What happens when you plug data in

1. Hunter works out what each CSV holds from its column names: deals, accounts or contacts.
2. It renames the columns it recognises to its own property names. HubSpot and Salesforce
   column names are recognised. Columns it does not know are kept under a tidy name and
   become things you can group by.
3. Each row becomes a source record and then an object.
4. Each deal and contact is matched to an account: by the CRM's own id first, then by
   website domain, then by the company name with endings such as "Inc" and "Ltd" removed.
   Two companies with one name and two different domains stay separate, and Hunter lists
   them as possible duplicates. A free-mail address (Gmail, Outlook, Live, GMX, Yandex, QQ,
   Proton and about a hundred other common providers, with their country domains) or a page on
   a shared host (a social network, for example), or a subdomain of one, is never used to
   identify a company. A row from another source does not rename a company; a name that is
   only the domain is replaced by a real one.
5. Conversation files are stored with their full text and linked to a deal or an account
   when their first lines say which.
6. Slack threads, product docs and feedback become interactions of their own kind, linked only
   to companies, contacts, deals and products Hunter already holds.

The details, with every recognised column, are in
[Connecting your data](connecting-your-data.md).

## What happens when Claude reads a conversation

1. Claude asks Hunter for the next unread conversation. Hunter returns the text, what the
   conversation is about, the nine fact types, and the values already in use. Product docs are never handed out.
2. Claude reads it and sends back a list of facts, each with a quote.
3. Hunter checks each quote against the stored text. A fact whose quote is not there is
   refused, with the reason. The rest are saved.
4. The conversation is marked as read. If its text changes on a later import, it becomes
   unread again.

## What happens when you ask a question

1. Claude calls a counting tool, such as `hunter_find_patterns`.
2. Hunter compares the closed deals that have a value against the other closed deals where
   that field is known, with Fisher's exact test, and corrects for the number of
   comparisons it made.
3. Each result comes back with its counts, both denominators and one of four labels:
   strong, preliminary, no clear difference, or insufficient data.
4. Claude reports it in those words and can show the quotes behind it.

The method and its limits are in [Patterns and statistics](patterns-and-statistics.md).

## The report

`hunter_report` writes two files into the workspace's `reports` folder: one self-contained
HTML page and a plain-text version with the same numbers. They are named
`win-loss-<date>.html` and `win-loss-<date>.txt`. The report shows:

- closed deals, the win rate with its counts, and open deals (which are not counted);
- each pattern with its label, its counts and two bars;
- what buyers said, by fact type, with the quotes and the file each came from;
- fields that were recorded for only one outcome, which are tallied and not compared;
- data gaps: unread conversations, unlinked conversations, deals with no account, possible
  duplicate accounts, and rows skipped on import;
- a footnote on what was and was not measured.

The HTML page loads nothing from the network. Its data is embedded in the page.

## The demo

"Show me the Hunter demo" makes Claude call `hunter_demo`. Hunter switches to a separate
workspace called `demo`, builds an invented company there and writes its report. The company
has 300 deals and 60 accounts on `.example` domains, and about half of its closed deals have
a call. Four patterns are planted in it. Its facts are pre-written and go through the same
quote check as any other fact. The report and the status say the data is synthetic.

While the demo is on, Hunter refuses real imports, Sellbird and the brief, so invented data
and real data never mix. `hunter_demo` with action `stop` returns to your own data. The demo
workspace is kept, apart from yours.

## Workspaces

A workspace is one folder with one database. Hunter uses, in this order: the
`HUNTER_WORKSPACE` environment variable, the name saved in the file `active` in Hunter's
home folder, then `default`. See [Privacy and data](privacy-and-data.md#where-your-files-live)
for the paths.

## The hunt

Outreach finds companies, then each one is checked against a few questions its own website
can answer. Claude does the checking in chat: `outreach_next_company` hands over the saved page
text, and `hunter_record_checks` stores each answer. Answers are stored as facts with a quote
from a saved page, so the same rule holds as for conversations: no quote, no fact. A company
fits when every must-have is yes. Before every email, send check 4 asks again; anything that
does not fit, or is not yet checked, waits for you. Every decision is an action in the event
log, so reply rates can be counted per check and per decision. See
[outreach.md](outreach.md#check-fit).

## What is in the repository

```text
src/hunter/
  store.py        the SQLite file, its schema, workspaces, the event log
  ontology.toml   the object, link and fact types, and the four fact statuses
  ingest.py       CSV exports, connector records and conversation files; account matching
  facts.py        the quote check, the vocabulary, read and unread, human review
  analyze.py      counts, Fisher's exact test, the correction, the labels
  predict.py      estimated chances: as-of features, the leakage guard, three tiers, the replay
  query.py        status and gaps, search, one object in full, read-only SQL
  report.py       the HTML and text report
  sellbird.py     reading Sellbird's database; the brief, its preview and its backup
  checks.py       check sets, quoted answers, the fit ranking, the send rule
  actions.py      previewed actions and the decision log
  sample.py       the invented company used by the demo and the benchmark
  mcp_server.py   the twenty-three tools
  cli.py          the hunter command, for developers
skills/           six skills: onboard, read calls, analyze, Sellbird, the hunt, outreach
outreach/         hunter-outreach (AGPL-3.0-only): finding, website reading, drafts, approval, the sender
outreach/bench/checks/  the benchmark for check answers, run by hand
bench/            the benchmark and its measured results
bench/predict/    the benchmark for estimated chances
tests/            one test file per module, plus one test per review finding
```

The brain has one runtime dependency, the Model Context Protocol Python SDK. `outreach/` also
depends on `hunter-ai` and on Sellbird, at one pinned commit.

## How it is packaged

The same code ships two ways.

- **A Claude Code plugin.** `.claude-plugin/plugin.json`, a marketplace file, the six
  skills, and `.mcp.json`, which starts the brain's server and the outreach server with `uv`.
- **A Claude Desktop extension file.** `scripts/build_bundle.py` zips the manifest, the
  server entry point, the lock file and `src/` into `dist/hunter.mcpb`. The extension file
  has been built and its server starts from the unpacked file. It has not yet been installed
  in Claude Desktop by a real user.

The skills are part of the Claude Code plugin only. The extension file carries the brain's
server and its twenty-three tools. It has no outreach. To guide an agent that has no skills loaded, `hunter_status` ends with a
plain sentence saying what to do next.

## The `hunter` command

There is a command line, and it is for developers and tests. Nothing a user is told to do
needs a terminal. `hunter try` builds the invented company and opens its report,
`hunter import`, `hunter status` and `hunter report` do what the matching tools do,
`hunter fact confirm <id>` and `hunter fact reject <id>` review a fact, and `hunter mcp`
runs the server over stdio. See [CONTRIBUTING.md](../CONTRIBUTING.md).
