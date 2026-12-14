# Hunter v1 design

Date: 2026-12-13. Revised the same day after two decisions: Hunter is a plugin used entirely by chat, and it connects to Sellbird.

## Purpose

Hunter is the open-source Palantir for revenue. Palantir sends engineers to model a business and wire that model to the systems that run it. Hunter is a plugin: the customer's own agent (Claude) does the modelling, on the customer's machine, and Hunter holds the model, enforces the evidence rules and does the counting.

**Who it is for.** A business owner or sales lead who is not technical. They install one plugin, plug in what they already have, and ask questions in plain English. They never open a terminal.

**What they get.** Insights: why deals are won and lost, who replies, what buyers actually said, each with counts and quotes. And better outbound: what Hunter learns is handed to Sellbird, the open-source tool that finds companies and sends email.

## How Hunter and Sellbird fit together

Sellbird is the hands: it finds companies, writes and sends email, and handles replies. Its knowledge is a set of fixed Markdown files and its company fit score has fixed weights; nothing in it changes from results. Hunter is the memory: it knows which deals were won, who replied, and what buyers said.

They never call each other. There are two points of contact, both files on the user's machine:

1. **Hunter reads Sellbird's database, read-only.** Companies, people, stages, deal values, reply threads and signals.
2. **Hunter writes one marked section into Sellbird's knowledge file** (`skills/product_knowledge.md`, which every Sellbird agent loads), only after a person has seen and approved the exact text.

The loop: Sellbird acts, results land in its database, Hunter reads them with everything else the business has, counts what separates good outcomes from bad, and hands the findings back as the brief. Sellbird's agents read the brief on their next cycle.

Hunter does not import Sellbird's code, so Hunter stays Apache-2.0 while Sellbird is AGPL-3.0.

## Scope of v1

In:

- The engine: storage, imports, facts with a quote check, analysis, report.
- Three ways to get data in: files, records handed over by the agent from any connector, and Sellbird's local database.
- Three outcomes to analyse: won, booked a meeting, replied.
- The Sellbird brief, with preview and approval.
- A demo on an invented company, started by chat.
- Packaging: a Claude Code plugin (skills and the MCP server) and a Claude Desktop extension file (`.mcpb`) that needs nothing else installed.
- A benchmark with planted patterns, and documentation including how Hunter differs from competitors.

Out, for later specs:

- Code running inside Sellbird (an extension that checks each email before it is sent, or syncs on every cycle).
- Scoring or ranking prospects.
- Writing to a CRM.
- Live API connections that Hunter holds keys for.
- A hosted or team version, and a landing site.

## Data layers

| Layer | Holds | Rule enforced in code |
|---|---|---|
| Source records | Rows and files exactly as received | Receiving the same record twice changes nothing |
| Objects and links | Accounts, contacts, deals, conversations | Every property names the source record that set it |
| Facts | What buyers said | Refused unless the quote appears word for word in the source text |
| Event log | What was imported, read, approved and written | Append-only |

One SQLite file per workspace under `~/.hunter/` (`HUNTER_HOME`). The active workspace is `HUNTER_WORKSPACE` if set, else the name saved in `~/.hunter/active`, else `default`.

## Getting data in

1. **Files.** CSV exports of deals, companies and contacts (HubSpot and Salesforce column names are recognised; other columns are kept) and conversation files (`.md`, `.txt`). A first line such as `deal: Acme renewal` links a conversation to a deal.
2. **Records from the agent.** The agent pulls records from a connector the person has already added to Claude (HubSpot, a call recorder, anything) and passes them to Hunter, at most 200 per call. Hunter maps the field names as it does for a CSV, and returns the running total it holds for that source so the agent can check it against the source's own count. This suits hundreds of records, not tens of thousands.
3. **Sellbird.** Hunter finds Sellbird's folder (`SELLBIRD_HOME`, or the per-user default on macOS, Windows and Linux, or a path the person gives) and reads `data/sellbird.db` through a read-only connection.

### How Sellbird's records map

| Sellbird | Hunter |
|---|---|
| Company | Account. Its latest observation per signal becomes a yes/no property (`signal_hiring_role`). |
| Person with an email | Contact |
| Person who was contacted | Deal, one per person, with `replied`, `meeting`, `outcome` and the deal value |
| Reply thread with at least one message from the prospect | Conversation, linked to that deal, with lines marked `Buyer:` and `Rep:` |

Rules for a contacted person:

- **Contacted** means the status is one of contacted, replied, interested, accepted_offer, meeting, not_interested, opted_out, lost, or the stage is past `new`. Anyone else, including a bounced address, is not a deal.
- **Replied** is yes when they wrote back for any reason other than to opt out. Otherwise no.
- **Meeting** is recorded only for people who replied: yes when the stage is meeting booked, proposal or won.
- **Outcome** is won when the stage is won; lost when the stage is lost and they had replied; open when they replied and it is undecided. A person who never replied has no sales outcome. A bounce or an opt-out is never a lost deal.

If Sellbird's tables lack a column Hunter needs, the sync stops with a plain message naming the version it was checked against (0.5.0) and imports nothing.

## Facts

Hunter cannot read a conversation; the agent does. For each conversation the agent records facts of six types (objection, buying reason, pain, competitor, decision criterion, buyer role), each with a short value and a quote. Hunter stores a fact only if the quote, at least 12 characters, appears word for word in the source text, ignoring case, runs of whitespace and curly-versus-straight quote marks. A person can confirm or reject any fact; rejected facts are kept and never counted.

## Analysis

All arithmetic is code. A **goal** names the outcome being explained:

| Goal | Counts as yes | Counts as no |
|---|---|---|
| `won` (default) | outcome won | outcome lost |
| `meeting` | booked a meeting | replied without booking |
| `replied` | replied | contacted, no reply |

For a goal, each value of each field is compared with the other deals where that field is known, using Fisher's exact test (two-sided) with Benjamini-Hochberg correction across all comparisons. Labels: `strong` (corrected p below 0.05), `preliminary` (raw p below 0.05), `no clear difference`, `insufficient data` (fewer than 5 decided deals; no rate is shown). A field recorded for only one outcome is tallied, not compared. A field with more than 30 distinct values is skipped and reported. A pattern is a difference in counts, never called a cause.

## The Sellbird brief

A Markdown section built from code, not from a model:

- strong patterns only, for each goal, as counts with denominators;
- the most common buying reasons, objections, pains and competitors (in at least two deals), each with one buyer quote.

`preview` returns the text, the file it would change and an id derived from the text. `apply` requires that id, so the text written is the text shown; it backs the file up, replaces Hunter's marked section if one exists or appends it, and logs the event. `remove` takes the section out. If there is nothing strong to say, the brief is empty and says why.

Buyer quotes placed in that file are sent to whichever model provider Sellbird uses. The preview says so.

## MCP tools

Sixteen, question-shaped: `hunter_status`, `hunter_ontology`, `hunter_import`, `hunter_add_records`, `hunter_connect_sellbird`, `hunter_search`, `hunter_get`, `hunter_win_loss`, `hunter_find_patterns`, `hunter_next_conversation`, `hunter_record_facts`, `hunter_report`, `hunter_sellbird_brief`, `hunter_demo`, `hunter_review_fact` (a person confirms or rejects one fact; added after review, because the design promised review and had no tool for it), `hunter_sql` (one read-only SELECT, at most 1,000 rows, stopped after five seconds).

`hunter_status` returns what is loaded, the gaps, and a plain-language next step, so an agent with no skills loaded can still guide the person.

## Demo

`hunter_demo` switches to a `demo` workspace, builds an invented company (300 deals, 60 accounts, about 120 calls, `.example` domains, fixed seed) with four planted patterns, records its pre-extracted facts through the normal quote check, and writes the report. Everything is labelled synthetic. `hunter_demo` with `stop` returns to the person's own data.

## Report

One self-contained HTML page and a plain-text version with the same numbers: closed deals and win rate, each pattern with counts and bars, what buyers said with expandable quotes, fields tallied but not compared, data gaps, and a footnote on what was and was not measured. Paper background `#F7F6F4`, black ink, serif headlines, the Hunter mark.

## Packaging

- **Claude Desktop extension:** `hunter.mcpb`, manifest version 0.4, server type `uv`. Per the format's specification the host supplies Python and installs dependencies, so the person installs nothing else. This claim comes from the specification and must be tested during the build.
- **Claude Code plugin:** `.claude-plugin/plugin.json`, a marketplace file, four skills (onboard, read calls, analyze, Sellbird) and the MCP server started with `uv`.
- **`hunter` command:** kept for developers and tests only. No user-facing instruction mentions a terminal.

## Control and honesty

- Hunter calls no model and no network, and holds no keys.
- Hunter never sends anything and never writes to a CRM.
- The only file Hunter writes outside its own folder is Sellbird's knowledge file, and only with an approved preview id.
- Counts carry denominators. Small groups get no rate. Not measured is not zero: the report lists unread conversations, unlinked files and skipped rows.
- Sample data is invented and labelled.
- No "enterprise grade" or "production ready". The README states that no company has used Hunter yet and that the brief's effect on reply rates is unmeasured.

## Errors

Plain sentences, no tracebacks: an unrecognised CSV names what to do; a missing path says so; a refused fact gives its reason; a refused SQL statement says only one SELECT is allowed; Sellbird not found asks for its folder; a Sellbird schema mismatch imports nothing.

## Testing

- pytest, one file per module, with a temporary `HUNTER_HOME`.
- Sellbird: a fixture database with the columns Hunter reads, plus one check against a database created by Sellbird's own migration code.
- The MCP server exercised over stdio.
- The report opened in a real browser at phone and desktop widths.
- The plugin manifest validated; the extension file built and its server started the way the host starts it.
- The benchmark run over 50 invented companies, with results published as measured.

## Constraints

Apache-2.0. Python 3.11 or newer. One runtime dependency (`mcp`). Company data stays under `HUNTER_HOME`, never in the repository. Plain language throughout.
