<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/hunter-wordmark-white.svg">
    <img src="docs/brand/hunter-wordmark.svg" alt="Hunter" width="300">
  </picture>
</p>

<p align="center"><strong>The open-source Revenue Engine.</strong></p>

<p align="center">
Hunter turns the business data you already have into a Revenue Ontology.
It learns why you win, then finds companies like the ones you won, checks each one's fit, and follows up.
It runs as tools inside Claude, and keeps your data on your computer.
It is your company's revenue second brain.
</p>

<p align="center">
  <a href="https://github.com/hunterai-inc/hunter/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/hunterai-inc/hunter/actions/workflows/tests.yml/badge.svg"></a>
  <a href="#licenses"><img alt="License: Apache-2.0 and AGPL-3.0" src="https://img.shields.io/badge/license-Apache--2.0%20and%20AGPL--3.0-333333"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-333333?logo=python&logoColor=white">
  <a href="docs/tools.md"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-333333"></a>
  <a href="#quick-start"><img alt="Claude plugin" src="https://img.shields.io/badge/Claude-plugin-333333"></a>
  <a href="https://github.com/hunterai-inc/hunter/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/hunterai-inc/hunter?style=flat&logo=github&label=stars&color=333333"></a>
</p>

> Everything below is built and tested on invented data. No company has used Hunter yet.
> No release is published: Claude Code installs Hunter from this repository, and the Claude
> Desktop file needs a release. Hunter keeps its files on your computer, and Claude, a hosted
> model, reads the data Hunter gives it.
> See [What Hunter will and will not claim](#what-hunter-will-and-will-not-claim).

## The report

Hunter gives Claude a model of how your company wins and loses deals. Claude reads the
conversations and builds the model on your computer: accounts, deals, and what buyers said.
Then you ask questions in chat, or ask for the report.

![The Hunter win/loss report: 232 closed deals counted, 70 won of 232, 68 open deals not counted, then two patterns labelled strong, each with its counts and two bars](docs/screenshots/report.png)

<sub>The demo data is invented: a made-up company with 300 deals and 60 accounts on `.example` domains. The report says so in the box under its title.</sub>

## What it does

Everything happens in chat. Hunter is a set of tools Claude uses, and a place the data is kept.
It works in three layers: the Revenue Ontology holds your data, Intelligence answers from it, and
Execution acts on it.

| Layer | | What happens | More |
|---|---|---|---|
| Revenue Ontology | **Plug in what you have** | CSV exports, call and email transcripts, the Slack channels you name (never direct messages), your product docs, customer feedback, records from a connector you already added to Claude, or Sellbird on the same computer. Importing the same file twice changes nothing. | [Connecting your data](docs/connecting-your-data.md) |
| Revenue Ontology | **Read the conversations** | Claude reads each call, email thread, Slack thread and piece of feedback and records what the buyer said: objections, buying reasons, pains, competitors, decision criteria, buyer roles, buying signals and feature requests, and the seller's moves the buyer responded to. Hunter refuses any fact whose quote is not in the source, word for word. Your product docs are kept apart and never count as what a buyer said. | [Facts and quotes](docs/facts-and-quotes.md) |
| Intelligence | **Count what separates won from lost** | Hunter compares closed deals with Fisher's exact test, corrects for the number of comparisons it made, and labels each pattern strong, preliminary, no clear difference or insufficient data. | [Patterns and statistics](docs/patterns-and-statistics.md) |
| Intelligence | **Answer in chat** | "Why are we losing deals?" gets counts with their denominators and the quotes behind them. Three goals: who buys, who books a meeting, who replies. | [Tools](docs/tools.md) |
| Intelligence | **Write the report** | One HTML page and a text file with the same numbers, saved on your computer. | [The report](docs/how-it-works.md#the-report) |
| Execution | **Find and email new customers** | Hunter finds companies from a free map search (OpenStreetMap), Wikidata, a paid provider you approve, or your own list. It checks each one's fit from its own website, drafts the emails with you, and sends only what you approved, from your own mailbox. | [Setting up outreach](docs/setup-outreach.md) · [Outreach](docs/outreach.md) |
| Execution | **Rank leads by need evidence** | Among companies that fit, Hunter puts first the ones whose own website shows signs of the problem you solve, such as "leave a message" or a job ad for the role you replace. Every sign comes with its quote and page. It is a ranking, not a prediction: Hunter shows how each tier replies to your own emails. | [Need ranking](docs/need-ranking.md) |
| Execution | **A GTM plan that adapts to your results** | Hunter keeps a written plan: who to look for, what to say, and how to split each batch between two or three ways of doing it. Once each person's reply window closes, the next split tilts towards what gets interested replies; every arm keeps at least 20% of a batch, and an arm with too many opt-outs or bounces pauses itself. You approve every change to the plan. At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per approach. | [Outreach](docs/outreach.md#the-gtm-plan) |
| Execution | **Work beside the outbound tool you already use** | Hunter imports the results you export from Instantly, Smartlead, lemlist, Apollo or HubSpot sequences, and your inbound leads, and counts them in its patterns, apart from its own sends. The plan's split uses only Hunter's own sends. It can export an approved plan's leads and emails as a file for Instantly, Smartlead or lemlist; you upload it. Hunter sends nothing through those tools and never emails anyone it exported. The column names are Hunter's reading of each tool's files and are not confirmed against a real one yet; a column it does not know is reported, never guessed. | [Outreach](docs/outreach.md#using-another-tool-to-send) |
| Execution | **Steer an existing Sellbird** | With a Sellbird you already run: Hunter drafts a short brief from the strong patterns. If you approve the exact text, it goes into the knowledge file Sellbird's agents read. | [Outreach](docs/outreach.md#connecting-an-existing-sellbird) |

```text
You:    Set up Hunter with the exports in the Sales exports folder on my Desktop.
Claude: Imported 212 deals (61 won, 94 lost, 57 open), 140 companies and 38 call
        transcripts. 4 transcripts are not linked to a deal. Want me to read the calls?
You:    Yes.
Claude: Read 38 conversations and recorded 96 facts. Hunter refused 3 because my quote
        was not word for word; I dropped those.
You:    Why are we losing deals?
Claude: One strong pattern. "Implementation complexity" came up in 21 deals with calls,
        and 19 of those were lost, against 9 lost of 17 elsewhere. Here are three of the
        quotes, with the call each came from. It is a difference in counts, not a proven
        cause: 38 calls is a small sample.
```

The numbers in that example are illustrative. Yours come from your data.

## No keys, no model bill

Hunter has no model of its own. Claude does the reading and the reasoning on the plan you
already have, within that plan's usage limits. Hunter holds the data, enforces the rules and
does the counting.

| | |
|---|---|
| Model API key | **None.** Hunter calls no model. |
| CRM key | **None.** A connector you added to Claude pulls the records, and Claude passes them over. |
| Network | The brain (`hunter-ai`) makes **no network calls** and holds no keys. The outreach package (`hunter-outreach`) reaches company websites (never your own network), the search providers you approve (OpenStreetMap and Wikidata among them), the email-checking providers whose keys you save, Google's and Microsoft's sign-in and mail services, your own mail provider's servers for a password mailbox, Thunderbird's public mail-settings list, DNS and rdap.org for the domain check, and, unless you turn it off, a small company's own mail server to check an address. [Privacy and data](docs/privacy-and-data.md#what-hunter-outreach-reaches-stores-and-keeps) lists each one. It keeps mailbox sign-ins and passwords in this computer's keychain. |
| Your data | SQLite files in a folder on your computer. |
| Price | Free and open source. You pay for your Claude plan and nothing for Hunter. A paid search or email-checking provider costs money only if you choose one and approve the spend. |

Claude itself is a hosted model, so what Claude reads through Hunter is part of your chat.
[Privacy and data](docs/privacy-and-data.md) says exactly what stays and what leaves.

## Quick start

**Claude Code.** This installs Hunter from this repository, with both the brain and outreach.

```text
/plugin marketplace add hunterai-inc/hunter
/plugin install hunter@hunter
```

The plugin needs two free tools on the computer: [uv](https://docs.astral.sh/uv/) for both
parts, and git for outreach. Installing them once needs a terminal command; Claude Code can run
it for you after you approve it. See [Before you start](docs/setup-outreach.md#before-you-start-uv-and-git).

**Claude Desktop.** No release is published yet, so there is no `hunter.mcpb` file to open.
When one is published, it will be on this repository's
[releases](https://github.com/hunterai-inc/hunter/releases) page. The Claude Desktop file holds
the brain only. Outreach needs the Claude Code plugin.

### See it on an invented company

```text
Show me the Hunter demo.
```

### Set up outreach

```text
Set up outreach.
```

Outreach needs a mailbox, a sending domain with the right records, and a postal address. You
connect your mailbox (Google, Microsoft or any email) in the dashboard.
[Setting up outreach](docs/setup-outreach.md) walks through each step, including Google's 7-day
sign-in limit and how to avoid it.

### Plug in what you have

```text
Set up Hunter with the exports in the Sales exports folder on my Desktop.
```

| What you have | How it gets in | Good for |
|---|---|---|
| Export files (CSV) and call or email transcripts | Tell Claude where they are | Large exports. 20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop; nothing larger has been measured. |
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. The brain holds no keys. | Hundreds of records |
| Slack, product docs and customer feedback | You name the Slack channels first. Then Claude imports the export, the docs folder or the feedback file, or passes records from your Slack or help desk connector | What buyers say outside calls and email, and what you sell. See [Slack](docs/connecting-your-data.md#slack) |
| [Sellbird](https://github.com/ethanplusai/sellbird) on the same computer | Hunter reads Sellbird's database, read-only | Everything Sellbird has done |

HubSpot and Salesforce column names are recognised. Other columns are kept and become
things you can group by.

## MCP server

Hunter is a [Model Context Protocol](https://modelcontextprotocol.io) server over stdio. The
plugin and the extension file start it for you. This section is for developers who want to
start it themselves from a checkout:

```json
{
  "mcpServers": {
    "hunter": {
      "command": "uv",
      "args": ["run", "--no-dev", "--project", "/path/to/hunter", "hunter", "mcp"]
    }
  }
}
```

The brain's server needs no model and no key. It is packaged for Claude Code and Claude Desktop;
no other MCP client has been tried. The Claude Code plugin starts a second server, for outreach,
beside it. The Claude Desktop extension file holds the brain only.

Claude talks to the brain through twenty-three tools.

### Start here

| Tool | What it does |
|---|---|
| `hunter_status` | What is loaded: object counts, deals by outcome, where the data came from, the gaps, and a plain next step. |
| `hunter_ontology` | The object, link and fact types Hunter knows, with what each one means. |
| `hunter_demo` | Switches to an invented company, and back to your own data. |

### Get data in

| Tool | What it does |
|---|---|
| `hunter_import` | Imports a CSV export, a folder of exports and conversation files, a Slack export, product docs, a feedback file, another outbound tool's results or inbound leads. Safe to repeat. |
| `hunter_add_records` | Takes records Claude pulled from a connector (a CRM, Slack, a help desk) or doc text it read, at most 200 per call. |
| `hunter_connect_sellbird` | Reads Sellbird's companies, people, replies and signals. Read-only. |

### Read conversations

| Tool | What it does |
|---|---|
| `hunter_next_conversation` | Hands Claude the next unread conversation, Slack thread or piece of feedback, the fact types and the vocabulary already in use. Never a product doc. |
| `hunter_record_facts` | Stores what the buyer said. A fact whose quote is not in the text is refused, and in Slack a buyer fact must quote a buyer's own message. |
| `hunter_review_fact` | Marks one fact confirmed or rejected when you say it is right or wrong. |

### Ask

| Tool | What it does |
|---|---|
| `hunter_find_patterns` | Everything that separates deals where a goal happened from deals where it did not, with counts, a label and how many deals came from each source. |
| `hunter_win_loss` | Counts for a goal, overall or grouped by one dimension such as industry or objection, and how many deals came from each source. |
| `hunter_search` | Finds accounts, contacts, deals or conversations by name or any property value. |
| `hunter_get` | One object in full: each property with the record it came from, its links, and its facts with quotes. |
| `hunter_sql` | One read-only SELECT, for questions the other tools do not cover. |

### Estimate

| Tool | What it does |
|---|---|
| `hunter_predict` | The estimated chance for each open deal or person emailed, from your own history, with its interval, tier and label. |
| `hunter_backtest` | How those estimates would have done on your past deals, replayed month by month. |

### Hand over

| Tool | What it does |
|---|---|
| `hunter_report` | Writes the win/loss report as HTML and text. |
| `hunter_sellbird_brief` | Previews, applies or removes Hunter's section in Sellbird's knowledge file. |

### The hunt

| Tool | What it does |
|---|---|
| `hunter_leads` | The companies outreach found, ranked by fit and then by need evidence, with reply rates per check and per need tier, and suggested changes. |
| `hunter_lead` | One company: each check with its answer, quote and page, and what you decided about it. |
| `hunter_record_checks` | Records answers to the checks and the need signals for one company. An answer whose quote is not on its page is kept as unclear. |
| `hunter_preview_action` | Says what an action will do, before it does it. |
| `hunter_run_action` | Runs a previewed action, only after your yes. |

### Outreach tools

The outreach server has twenty-one more. Four more tools belong to the dashboard view inside Claude and are never shown to Claude's model ([Tools](docs/tools.md#dashboard-view-app-only-tools)).

| Tool | What it does |
|---|---|
| `outreach_status` | Where outreach stands: setup, drafts, waiting, sent, held with reasons, replies, opt-outs, bounces, and the next step. |
| `outreach_preview` | Says what an outreach action will do and returns its preview id. One action exports an approved plan as a file for another outbound tool. |
| `outreach_run` | Runs a previewed outreach action, once, after your yes. |
| `outreach_connect_gmail` | The advanced path: connects Gmail with your own downloaded sign-in file. The usual way is the dashboard's Setup. |
| `outreach_check_domain` | Checks the sending domain's MX, SPF, DKIM and DMARC records, its age and blocklists, each with a plain fix. |
| `outreach_save_key` | Keeps a paid provider's key in the keychain, read from a file holding only the key. |
| `outreach_find_options` | What to plan from: the sources (Wikidata among the free ones), your wins, patterns, buyer quotes, your own pages and description, and the plan's rules. Looks up Wikidata industries by name. |
| `outreach_import_list` | Uses your own list of companies instead of a search, under one of the plan's segments when a plan is approved. |
| `outreach_next_company` | The next company to check, with the saved text of its own website and the fit checks. |
| `outreach_find_person` | For a company that fits: finds the person to email on its site and grades the address. |
| `outreach_draft_context` | What to write one company's three emails from. |
| `outreach_save_drafts` | Saves one company's three emails for approval, and returns any problem to fix. |
| `outreach_replies` | New replies not sorted yet, with their words. |
| `outreach_sort_reply` | Sorts one reply as interested, not now, no or out of office, with a quote. |
| `outreach_pause` | Stops every send at once. |
| `outreach_mark_fit` | Records your judgment of whether a contacted company was a real fit. |
| `outreach_report` | Replied (opt-outs left out), opted out and interested, by angle, source, fit check and plan arm, with Hunter's labels, other tools' sends on their own line, and the trial's counts. |
| `outreach_plan` | The approved plan and each arm's counts, chance of being best from these counts, label and guardrail state, the next split, and the caveat. |
| `outreach_read_own_site` | Reads your own website and saves it, with your description of who you sell to, for the plan to quote. |
| `outreach_dashboard` | Opens Hunter's dashboard: inside the chat where your Claude app shows interactive views and passes their clicks on, else (in Claude Code, for one) in Claude's browser pane through a one-use link. |
| `outreach_show_today` | What waits for you, today's sends and the top leads by need, as a card in the chat. |

Every parameter and return value: [Tools](docs/tools.md).

## Dashboard

Say "open the Hunter dashboard". Where your Claude app shows interactive views, it opens inside the chat, with a
button for full screen; elsewhere Claude opens it in its browser pane. It has a sidebar with Home, Outbound,
Sequences, Accounts, People, Opportunities and Setup, in light and dark. Home shows the pipeline, the win rate with
its denominator, the top leads by need, what needs you, today's sends and the strongest patterns. Approving emails
(at most 50 at once), saving settings or need signals and resuming sending each show Hunter's sentence of what will
happen, and run only when Confirm is pressed; Hunter records those clicks as the dashboard's, never as yours. Times
are in your sending zone, and amounts carry a currency only if you choose one. See [Dashboard](docs/dashboard.md).

![Hunter's dashboard Home page on invented data: pipeline, win rate, won and overdue deals, the top leads by need with the quote from each company's own site behind its need tier where there is one, then what needs you, today's sends and insights](docs/screenshots/dashboard-home.png)

The Accounts page lists every company with its fit and need tier, and each company's page shows the quote behind
every finding. People and deals open their company's page too.

![Hunter's Accounts page on invented data: four companies, each with its fit, its need tier from Strong need evidence to Need may already be met, and how many need signals were seen](docs/screenshots/dashboard-accounts.png)

Sequences lists every email waiting for your approval, grouped by company with its need tier, beside what was sent
today, what the sender is holding and what is due now and over the next seven days.

![Hunter's Sequences page on invented data: three emails to one company waiting for approval, with today's sends against the daily limit, three emails due now, and the earliest send of each in the sending zone](docs/screenshots/dashboard-sequences.png)

These screenshots use invented companies on .example domains, not real data.

## Outreach

Hunter can find and email new customers for you. You stay in chat, and nothing goes out until
you approve it.

1. You set up once: your sender name, your sending address, a postal address for the footer, a
   daily limit and sending hours. You connect your mailbox (Google, Microsoft or any email) in the
   dashboard. Hunter checks your sending domain and explains any fix. Step by step:
   [Setting up outreach](docs/setup-outreach.md).
2. Hunter proposes a plan from your wins, or, with none yet, from your own website and a few sentences on who you sell to. Every pain and proof in it quotes its source word for word. You edit it and approve it.
3. Hunter finds companies for each segment of the plan, from a free source first (OpenStreetMap, or Wikidata, which lists mostly larger, well-known companies) or from your own list. A paid search shows its cost first.
4. Claude checks each company's fit from its own website, with a word-for-word quote for every answer.
5. Hunter finds the person to email and grades the address. An address it is not sure of waits.
6. Claude drafts three emails per company with you. You approve them in one preview that shows every recipient, text and time.
7. A small background sender sends the approved emails at their times. It checks six things before every email. A reply, a bounce or an opt-out stops that person's follow-ups at once.
8. As reply windows close (14 days after a person's last email), the counts tilt the next split towards the arm getting interested replies. Every change to the plan itself is shown to you first. At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per approach.

Say "pause outreach" and every send stops. Details: [Outreach](docs/outreach.md).

## Nothing leaves without you

The brain reads, counts and writes a report. Outreach can send email, and only the email you
approved.

- **Your CRM is read-only.** Hunter never writes to a CRM. It has no connection of its own to
  one.
- **Hunter sends only what you approved, from your own Gmail.** The brain (`hunter-ai`) sends
  nothing. The outreach package (`hunter-outreach`) sends, through a background sender that checks
  six things before every email: it matches what you approved, the person has not replied or
  opted out, it is inside working hours and the day's limit, the company still fits, it carries
  the opt-out line and your postal address, and Gmail is connected as the address you approved.
  Each check holds the email when it is unsure.
- **Approval is in chat.** One preview shows every recipient, text and time. Its id covers all
  of it, so only what you read can be approved. An email goes out only if Hunter has your approval
  mark on it and Sellbird's records show it approved by you.
- **The Gmail permission stays in the keychain.** It is kept in this computer's keychain, never in
  a file. Paid keys go there too.
- **Sellbird's files change in one way, with your approval.** If you connect an existing Sellbird,
  Hunter reads a copy of its database. The brief goes into Sellbird's knowledge file as one marked
  section, only with the id of a previewed text. Before writing, Hunter saves a copy of the file
  as it was, and the section can be removed at any time.

The brief changes what an existing Sellbird says, not who it emails. Whether it improves reply
rates has not been measured. The buyer quotes in it are sent to the model provider Sellbird uses,
and the preview says so. Details: [Outreach](docs/outreach.md).

This section is about what Hunter does. What Claude reads in order to answer you is part of
your chat with Claude, like anything else you show it: see
[Privacy and data](docs/privacy-and-data.md#what-leaves-your-computer).

## What Hunter will and will not claim

- **Counts, with denominators.** "19 of 21", never a bare percentage.
- **Small groups get no rate.** Fewer than five closed deals is "insufficient data".
- **Every pattern has a label.** Strong, preliminary, or no clear difference. Hunter tests
  many comparisons at once and corrects for that.
- **A pattern is not a cause.** Hunter says what differs, not why.
- **Estimated chances, never "will close".** Every estimate carries its interval, tier and label, and is checked by replaying your own history.
- **No fact without a quote.** A model cannot add a claim that the source does not contain.
- **Not measured is not zero.** The report lists what is missing: unread conversations,
  unlinked files, skipped rows.
- **Synthetic is labelled synthetic.**

## Where your files live

Everything lives in one folder, outside any repository.

| | Folder |
|---|---|
| Default | `~/.hunter` |
| If you set `HUNTER_HOME` | that folder |

Inside it, each workspace is a folder with one SQLite file, `hunter.db`. Your data is in the
workspace `default`. The demo's invented company is in the workspace `demo`, apart from
yours. Reports go in the workspace's `reports` folder, and backups of Sellbird's knowledge
file in `sellbird-backups`. Outreach keeps its records in the workspace's `outreach` folder. To remove everything Hunter holds, delete the folder. Outside it, Hunter may have written export files to a folder you named and, on a Mac, the sender's login item; Privacy and data says how to remove each.

More: [Privacy and data](docs/privacy-and-data.md#where-your-files-live).

## Benchmark

`bench/run.py` builds invented companies with four planted patterns and many fields that
have no effect, then checks what the analysis finds. Over 50 companies:

| Planted pattern | Found, labelled strong | Found, strong or preliminary |
|---|---|---|
| Industry: logistics wins more | 40 of 50 | 49 of 50 |
| Company size: 1-10 wins less | 43 of 50 | 47 of 50 |
| Objection: implementation complexity | 49 of 50 | 50 of 50 |
| Buying reason: faster quoting | 50 of 50 | 50 of 50 |

Of 1450 comparisons on values with no planted effect, 38 were labelled strong. 25 of
those were other industries, sizes, objections or reasons, which differ from the rest by
construction. The other 13 were on fields with no planted pattern at all, 9 of them on
country, which by chance can line up with a planted industry in a company of 60 accounts.
Hunter does not untangle fields that move together.

This measures the counting and statistics only. It does not measure how well an agent reads
conversations. Full output and caveats: [bench/RESULTS.md](bench/RESULTS.md) and
[Benchmark](docs/benchmark.md).

`bench/predict/` grades the estimated chances. On invented deals with no signal, the runs
labelled `backtested` (false alarms), of 20 at each size, were 0 at 15, 0 at 30, 0 at 60, 1 at
120, 0 at 300 and 0 at 600 decided deals. On invented deals with a planted signal, at 600 decided
deals, 20 of 20 runs were labelled `backtested`, and the mean gap between Hunter's estimate and
the true chance was 0.0508. 2,000 invented decided deals ran through `hunter_backtest` in 4.2
seconds.

On the whole UCI Bank Marketing file (CC BY 4.0; credit in
[bench/predict/README.md](bench/predict/README.md)), 45,211 bank telemarketing calls from 2008 to
2010, of which the 24-month replay scored 17,495, the tier used was T2, the model, with a Brier
skill of 0.2623 against the overall rate (90% interval 0.2514 to 0.2733). The success rate in that
file drifts over time, so part of this skill may come from the overall rate being badly
calibrated: the base-rate tier's eight calibration rows (equal estimates share a row) estimated
0.05 to 0.109 against observed rates from 0.096 to 0.52. Its verdict was "better than your
overall rate". Neither is a real B2B pipeline: bank calls are not B2B email, and the invented
deals are invented.

**With fewer deals, expect less.** With the same planted signal, the runs labelled `backtested`
were 0 of 20 at 15 decided deals (all insufficient data), 0 of 20 at 30, 1 of 20 at 60 and 0 of
20 at 120, against 20 of 20 at 300. On samples of the bank file, they were 1 of 20 at 100 calls,
1 of 20 at 200 and 11 of 20 at 400. And with no signal at all, 1 of 20 runs at 120 decided deals
was labelled `backtested`: a false alarm. Below about 300 decided deals, expect your overall
rate, or "not clearly better than your overall rate". Full output:
[bench/predict/RESULTS.md](bench/predict/RESULTS.md).

## Not built yet

- Writing anything back to a CRM.
- Drafted answers to replies and booking meetings. See
  [Roadmap](docs/roadmap.md).
- Reading other outbound tools' results through their APIs, or sending through those tools.
  Their CSV exports are imported, and approved plans exported as files, today.
- Shared team workspaces.
- Matching one deal across two sources. A deal that is in both your CRM and Sellbird is
  counted twice, so load one or the other for the same deals.

Known limits: Hunter compares deals as if each were independent, and does not untangle
fields that move together. In Sellbird, a deal you mark lost for someone who never replied
is not counted as a loss, because Sellbird also uses that stage for bounces and opt-outs.

The Claude Desktop extension file can be built from a checkout, and its server started from
the unpacked file. No release holds it yet, and it has not been installed in Claude Desktop by
anyone.

The full list, including what has never been tried: [Roadmap](docs/roadmap.md).

## Documentation

| Guide | What's in it |
|---|---|
| [How Hunter works](docs/how-it-works.md) | Who does what, the four levels of storage, the report, the demo, and what is in the repository |
| [Connecting your data](docs/connecting-your-data.md) | Export files, transcripts, Slack, product docs, feedback and connector records; every column name Hunter recognises |
| [Facts and quotes](docs/facts-and-quotes.md) | The nine fact types, the quote check, the Slack rule, and correcting a fact |
| [Patterns and statistics](docs/patterns-and-statistics.md) | What is compared, the test, the four labels, and how to read a result |
| [Estimated chances](docs/prediction.md) | What the estimates answer, the three tiers, the guard, the replay, and how to read a label |
| [Setting up outreach](docs/setup-outreach.md) | uv and git, connecting your mailbox, the Google 7-day limit, the sending domain, the postal address and the daily ramp |
| [Need ranking](docs/need-ranking.md) | Need signals, the four states, the five tiers, the level that holds email, and the results by tier |
| [Outreach](docs/outreach.md) | Finding, fit checks, drafts, approval, the sender and its six checks, Gmail, and connecting an existing Sellbird |
| [Dashboard](docs/dashboard.md) | Opening the dashboard inside Claude or in the browser pane, where each has been checked, each page, sign-in and what it can change |
| [Tools](docs/tools.md) | All forty-four tools, and the four only the dashboard view calls, with parameters and return values |
| [Privacy and data](docs/privacy-and-data.md) | Where files live, what Hunter reads and writes, and what leaves your computer |
| [Benchmark](docs/benchmark.md) | How the pattern finder is graded, the measured results, and what they do not show |
| [Troubleshooting](docs/troubleshooting.md) · [Known issues](docs/known-issues.md) · [Roadmap](docs/roadmap.md) | Fixing common problems, what is known to be wrong, and what is built, untried and not built |
| [How Hunter differs](docs/competition.md) · [What Hunter reuses](docs/open-source-reuse.md) | Other products as their public sites described them, and credits |
| [Design](docs/superpowers/specs/2026-12-13-hunter-v1-design.md) | The version 1 design document |

## Contributing

Pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first: it covers the
development setup, the tests, keeping real customer data out of the repository, and signing
off your commits. There is no contributor license agreement. Coding agents should read
[AGENTS.md](AGENTS.md). Questions go through [SUPPORT.md](SUPPORT.md), and
[CHANGELOG.md](CHANGELOG.md) lists what changed.

## Security

Please do not open a public issue for a security problem. Follow [SECURITY.md](SECURITY.md)
and report it privately.

## Telemetry

Hunter sends no usage data, no crash reports and no update checks. The only email it sends is
the email you approved.

## Status

> [!NOTE]
> Hunter is built and tested, no company has used it yet, and no release is
> published yet. Tool names, the database layout and the file formats can still change
> from one version to the next.

## Licenses

| Package | Folder | License | Network and keys |
|---|---|---|---|
| `hunter-ai`, the brain | `src/hunter` | Apache-2.0 | None |
| `hunter-outreach` | `outreach/` | AGPL-3.0-only, because it is built on Sellbird's AGPL-3.0-only code | Company websites, approved search providers, email-checking providers with saved keys, Google's and Microsoft's sign-in and mail services, your own mail provider's servers for a password mailbox, Thunderbird's public mail-settings list, DNS, rdap.org and, unless turned off, a company's mail server; mailbox sign-ins and passwords are kept in the keychain |

A bundle containing both packages is AGPL-3.0-only as a whole. See [outreach/NOTICE](outreach/NOTICE).
Outreach's free map search uses OpenStreetMap data, © OpenStreetMap contributors, available
under the Open Database License (ODbL). Data sources and their licences:
[What Hunter reuses](docs/open-source-reuse.md#data-sources).
For the brain, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
