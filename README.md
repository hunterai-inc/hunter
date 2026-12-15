<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/hunter-wordmark-white.svg">
    <img src="docs/brand/hunter-wordmark.svg" alt="Hunter" width="300">
  </picture>
</p>

<p align="center"><strong>The open-source Palantir for revenue.</strong></p>

<p align="center">
Palantir sends engineers. Hunter is a plugin for Claude.
You plug in your deal data, your calls and your outbound, and ask why you win, why you lose and who replies.
Answers come as counts, and every fact about what a buyer said carries their own words.
</p>

<p align="center">
  <a href="https://github.com/hunterai-inc/hunter/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/hunterai-inc/hunter/actions/workflows/tests.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-333333"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-333333?logo=python&logoColor=white">
  <a href="docs/tools.md"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-333333"></a>
  <a href="#quick-start"><img alt="Claude plugin" src="https://img.shields.io/badge/Claude-plugin-333333"></a>
  <a href="https://github.com/hunterai-inc/hunter/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/hunterai-inc/hunter?style=flat&logo=github&label=stars&color=333333"></a>
</p>

> **Status: early.** Everything below is built and tested. No company has used Hunter yet,
> and no release is published yet: the install steps work once the first release is out.
> See [What Hunter will and will not claim](#what-hunter-will-and-will-not-claim).

## The report

Hunter gives Claude a model of how your company wins and loses deals. Claude reads the
conversations and builds the model on your computer: accounts, deals, and what buyers said.
Then you ask questions in chat, or ask for the report.

![The Hunter win/loss report: 232 closed deals counted, 70 won of 232, 68 open deals not counted, then two patterns labelled strong, each with its counts and two bars](docs/screenshots/report.png)

<sub>The demo data is invented: a made-up company with 300 deals and 60 accounts on `.example` domains. The report says so in the box under its title.</sub>

## What it does

Everything happens in chat. Hunter is a set of tools Claude uses, and a place the data is kept.

| | What happens | More |
|---|---|---|
| **Plug in what you have** | CSV exports, call and email transcripts, records from a connector you already added to Claude, or Sellbird on the same computer. Importing the same file twice changes nothing. | [Connecting your data](docs/connecting-your-data.md) |
| **Read the conversations** | Claude reads each call or thread and records what the buyer said: objections, buying reasons, pains, competitors, decision criteria and buyer roles. Hunter refuses any fact whose quote is not in the source, word for word. | [Facts and quotes](docs/facts-and-quotes.md) |
| **Count what separates won from lost** | Hunter compares closed deals with Fisher's exact test, corrects for the number of comparisons it made, and labels each pattern strong, preliminary, no clear difference or insufficient data. | [Patterns and statistics](docs/patterns-and-statistics.md) |
| **Answer in chat** | "Why are we losing deals?" gets counts with their denominators and the quotes behind them. Three goals: who buys, who books a meeting, who replies. | [Tools](docs/tools.md) |
| **Write the report** | One HTML page and a text file with the same numbers, saved on your computer. | [The report](docs/how-it-works.md#the-report) |
| **Steer your outbound** | With Sellbird: Hunter drafts a short brief from the strong patterns. If you approve the exact text, it goes into the knowledge file Sellbird's agents read. | [Hunter and Sellbird](docs/sellbird.md) |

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
| CRM key | **None.** Hunter holds no keys. A connector you added to Claude pulls the records, and Claude passes them over. |
| Network | Hunter's code makes **no network calls**. |
| Your data | One SQLite file in a folder on your computer. |
| Price | Free and open source, Apache-2.0. You pay for your Claude plan and nothing for Hunter. |

Claude itself is a hosted model, so what Claude reads through Hunter is part of your chat.
[Privacy and data](docs/privacy-and-data.md) says exactly what stays and what leaves.

## Quick start

**Claude Desktop.** Open the `hunter.mcpb` file from this repository's
[releases](https://github.com/hunterai-inc/hunter/releases). Claude installs it, and there
is nothing else to set up. This works once the first release is out; none is published yet.

**Claude Code.**

```text
/plugin marketplace add hunterai-inc/hunter
/plugin install hunter@hunter
```

The Claude Code plugin needs [uv](https://docs.astral.sh/uv/) on the machine.

### See it on an invented company

```text
Show me the Hunter demo.
```

### Plug in what you have

```text
Set up Hunter with the exports in the Sales exports folder on my Desktop.
```

| What you have | How it gets in | Good for |
|---|---|---|
| Export files (CSV) and call or email transcripts | Tell Claude where they are | Large exports. 20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop; nothing larger has been measured. |
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. Hunter holds no keys. | Hundreds of records |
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

The server needs no model and no key. It is packaged for Claude Code and Claude Desktop; no
other MCP client has been tried.

Claude talks to Hunter through twenty-one tools.

### Start here

| Tool | What it does |
|---|---|
| `hunter_status` | What is loaded: object counts, deals by outcome, where the data came from, the gaps, and a plain next step. |
| `hunter_ontology` | The object, link and fact types Hunter knows, with what each one means. |
| `hunter_demo` | Switches to an invented company, and back to your own data. |

### Get data in

| Tool | What it does |
|---|---|
| `hunter_import` | Imports a CSV export, or a folder of exports and conversation files. Safe to repeat. |
| `hunter_add_records` | Takes records Claude pulled from a connector, at most 200 per call. |
| `hunter_connect_sellbird` | Reads Sellbird's companies, people, replies and signals. Read-only. |

### Read conversations

| Tool | What it does |
|---|---|
| `hunter_next_conversation` | Hands Claude the next unread conversation, the fact types and the vocabulary already in use. |
| `hunter_record_facts` | Stores what the buyer said. A fact whose quote is not in the text is refused. |
| `hunter_review_fact` | Marks one fact confirmed or rejected when you say it is right or wrong. |

### Ask

| Tool | What it does |
|---|---|
| `hunter_find_patterns` | Everything that separates deals where a goal happened from deals where it did not, with counts and a label. |
| `hunter_win_loss` | Counts for a goal, overall or grouped by one dimension such as industry or objection. |
| `hunter_search` | Finds accounts, contacts, deals or conversations by name or any property value. |
| `hunter_get` | One object in full: each property with the record it came from, its links, and its facts with quotes. |
| `hunter_sql` | One read-only SELECT, for questions the other tools do not cover. |

### Hand over

| Tool | What it does |
|---|---|
| `hunter_report` | Writes the win/loss report as HTML and text. |
| `hunter_sellbird_brief` | Previews, applies or removes Hunter's section in Sellbird's knowledge file. |

### The hunt

| Tool | What it does |
|---|---|
| `hunter_leads` | The companies Sellbird found, ranked by fit, with reply rates per check and suggested changes. |
| `hunter_lead` | One company: each check with its answer, quote and page, and what you decided about it. |
| `hunter_record_checks` | Records answers to the checks for one company. An answer whose quote is not on its page is kept as unclear. |
| `hunter_preview_action` | Says what an action will do, before it does it. |
| `hunter_run_action` | Runs a previewed action, only after your yes. |

Every parameter and return value: [Tools](docs/tools.md).

## Nothing leaves without you

Hunter does not act on your behalf. It reads, counts and writes a report. With the hunt set up,
it also gives Sellbird a send rule, described below.

- **Your CRM is read-only.** Hunter never writes to a CRM. It has no connection of its own to
  one.
- **Hunter never sends anything.** No email, no message, no usage data. Email goes out only
  through Sellbird. Sellbird asks for your approval before each email by default. If you turn
  on autopilot (approval off), cold email to companies that pass Hunter's checks goes without
  asking. Hunter itself never sends anything and never writes to a CRM.
- **Sellbird's data is read-only.** Hunter reads a copy of Sellbird's database and leaves
  Sellbird's folder as it was. With the hunt set up, Hunter's connector runs inside Sellbird
  and gives it a send rule. The rule can hold or cancel a cold email. It can never send one,
  and it writes nothing to Sellbird's database. When the connector asks Claude, it goes
  through Sellbird's own runtime, and Sellbird records that usage in its own database. Without
  the connector, nothing changes.
- **One file is written outside Hunter's folder, and only with your approval.** The brief
  goes into Sellbird's knowledge file as one marked section. Claude shows you the exact text
  first. Hunter writes it only when it is given the id of that previewed text, so what is
  written is what you read.
- **A backup is kept.** Before writing, Hunter saves a copy of Sellbird's file as it was, in
  Hunter's own folder. The section can be removed at any time.

The brief changes what Sellbird says, not who it emails. Without the connector, Hunter cannot
change who Sellbird emails. With it, only the send rule can, by holding or cancelling a cold
email. Whether the brief improves reply rates has not been measured. The buyer quotes in it are sent to the model provider Sellbird uses,
and the preview says so. Details: [Hunter and Sellbird](docs/sellbird.md).

This section is about what Hunter does. What Claude reads in order to answer you is part of
your chat with Claude, like anything else you show it: see
[Privacy and data](docs/privacy-and-data.md#what-leaves-your-computer).

## What Hunter will and will not claim

- **Counts, with denominators.** "19 of 21", never a bare percentage.
- **Small groups get no rate.** Fewer than five closed deals is "insufficient data".
- **Every pattern has a label.** Strong, preliminary, or no clear difference. Hunter tests
  many comparisons at once and corrects for that.
- **A pattern is not a cause.** Hunter says what differs, not why.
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
file in `sellbird-backups`. To remove everything Hunter holds, delete the folder.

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

## The hunt

With Sellbird installed alongside Hunter's connector, Hunter checks every company Sellbird
finds against a few questions its website can answer, with a quote behind every answer, and
stops cold email to the ones that do not fit. Cold email to a company you cancelled in
Hunter is cancelled. Other cold email to a company that does not fit, or is unclear or not yet
checked, is held until you release or cancel it. Cold email to a company without a website
of its own always waits. See [docs/sellbird.md](docs/sellbird.md#the-hunt). It is built and tested on invented websites, and
no one has used it on real ones yet.

## Not built yet

- Writing anything back to a CRM.
- Shared team workspaces.
- Matching one deal across two sources. A deal that is in both your CRM and Sellbird is
  counted twice, so load one or the other for the same deals.

Known limits: Hunter compares deals as if each were independent, and does not untangle
fields that move together. In Sellbird, a deal you mark lost for someone who never replied
is not counted as a loss, because Sellbird also uses that stage for bounces and opt-outs.

The Claude Desktop extension file is built and its server starts from the unpacked file.
It has not yet been installed in Claude Desktop by a real user.

The full list, including what has never been tried: [Roadmap](docs/roadmap.md).

## Documentation

| Guide | What's in it |
|---|---|
| [How Hunter works](docs/how-it-works.md) | Who does what, the four data layers, the report, the demo, and what is in the repository |
| [Connecting your data](docs/connecting-your-data.md) | Export files, transcripts and connector records; every column name Hunter recognises |
| [Facts and quotes](docs/facts-and-quotes.md) | The six fact types, the quote check, the vocabulary, and correcting a fact |
| [Patterns and statistics](docs/patterns-and-statistics.md) | What is compared, the test, the four labels, and how to read a result |
| [Hunter and Sellbird](docs/sellbird.md) | Reading Sellbird's results, how its records map, and the brief |
| [Tools](docs/tools.md) | All twenty-one tools, with parameters and return values |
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

Hunter sends nothing: no usage data, no crash reports and no update checks.

## Status

> [!NOTE]
> Hunter is early. It is built and tested, no company has used it yet, and no release is
> published yet. Tool names, the database layout and the file formats can still change
> from one version to the next.

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
