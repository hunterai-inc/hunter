# Hunter v1 design: the revenue ontology engine

Date: 2026-12-13. Status: design approved in conversation, awaiting written review.

## Purpose

Hunter is the open-source Palantir for revenue. Palantir, Octave and Rox depend on people
to model a customer's business. Hunter's claim is that the coding agent a company already
pays for can do that work: install one plugin, connect deal data, and the agent builds a
model of how the company wins and loses, on the company's own machine.

The pitch: **"Palantir sends engineers. Hunter is a plugin."**

Version one is a GitHub launch with no named first user. It is judged by a stranger's first
five minutes. Success is: they install it, see a win/loss report on sample data in ten
seconds, then watch their agent read call transcripts and answer "why are we losing deals?"
with counts and word-for-word quotes.

## Scope

In this spec:

1. The ontology engine: storage, imports, account matching, evidence on every fact.
2. Intelligence: win/loss counts, pattern finding with honest statistics, a report.
3. The plugin surface: MCP server, CLI, skills, plugin manifest.
4. Sample data and a benchmark.

Not in this spec, each a later spec of its own: a live HubSpot connection, ICP scoring,
write-back actions, a Sellbird adapter, the landing site, and the team tier.

## Approach

A small Python engine with thin skills. The engine owns the data and the counting; skills
are short instructions that tell the agent which tools to call. Hunter has no model of its
own: the user's agent does the reading and reasoning on their existing plan.

Rejected: skills with files as the database (the model would do the counting, so numbers
could be wrong and nothing would enforce evidence), and building on Cognee or Graphiti
(both need a model API key and are built for retrieval, not for counting outcomes).

## Architecture

One Python package, installed as a Claude Code plugin, holding an MCP server, a CLI and
skills. All company data lives in one SQLite file per workspace under `~/.hunter/`
(overridable with `HUNTER_HOME`), outside any repository, so an update cannot overwrite it.

### Data layers

Each layer traces to the one below it.

| Layer | Holds | Rule enforced by code |
|---|---|---|
| Source records | Raw CSV rows and transcript files, as imported | Re-importing an unchanged row does nothing |
| Objects and links | Accounts, contacts, deals, interactions, and their connections | Every property names the source record that set it |
| Facts | Claims read from a conversation | Refused unless the quote appears word for word in the source text |
| Event log | What was imported, read and decided | Append-only: updates and deletes fail |

Fact types: objection, buying reason, pain, competitor, decision criterion, buyer role.
Fact statuses: extracted (by a model, quote checked), confirmed or rejected (by a person).
Rejected facts are kept and never counted.

The ontology (object, link and fact types) is defined in one TOML file shipped with Hunter.
A user's own `ontology.toml` in `HUNTER_HOME` is merged over it.

### Components

- **Store** (`store.py`, `ontology.toml`): schema, connections, event log, ontology loading.
- **Importer** (`ingest.py`): CSV exports and transcript folders into source records, then
  objects. Recognises HubSpot and Salesforce column names. Matches accounts by CRM id, then
  website domain, then normalised name; same name with different domains stays separate.
- **Facts** (`facts.py`): hands the agent unread conversations, records what it extracts,
  runs the quote check, keeps a shared vocabulary, lets a person confirm or reject.
- **Analysis** (`analyze.py`): win/loss counts and pattern finding.
- **Queries** (`query.py`): search, one object's full trail, read-only SQL, status and gaps.
- **Report** (`report.py`): one self-contained HTML page and a plain-text version.
- **MCP server** (`mcp_server.py`): eleven tools, listed below.
- **CLI** (`cli.py`): `hunter try`, `import`, `status`, `report`, `fact`, `mcp`.
- **Skills**: `hunter-onboard`, `hunter-read-calls`, `hunter-analyze`.
- **Sample data** (`sample.py`) and **benchmark** (`bench/run.py`).

### MCP tools

`hunter_status`, `hunter_ontology`, `hunter_import`, `hunter_search`, `hunter_get`,
`hunter_win_loss`, `hunter_find_patterns`, `hunter_next_conversation`,
`hunter_record_facts`, `hunter_report`, `hunter_sql`.

Tools are question-shaped, not record-level. (Attio's MCP package exposes about 45
record-level tools; Hunter deliberately does the opposite.) No tool writes to a CRM.

### Statistics

- Only closed deals (won or lost) are counted in win rates.
- A group with fewer than five closed deals is labelled "insufficient data" and gets no
  win rate.
- Each pattern compares deals with a value against other deals where that field is known.
  For fact types, "known" means the deal has at least one conversation that has been read.
- Significance uses Fisher's exact test, two-sided, then the Benjamini-Hochberg correction
  across every pattern tested.
- Labels: "strong" (corrected value below 0.05), "preliminary" (uncorrected below 0.05),
  otherwise "no clear difference".
- A field filled in for only one outcome (such as "closed lost reason") is shown as a tally
  and kept out of pattern finding.
- A field with more than 30 distinct values is skipped, and the skip is reported.

## How it flows

### The ten-second hook: `hunter try`

1. Generates the sample company: about 300 invented deals, 60 accounts and about 120 call
   transcripts on `.example` domains, with a fixed seed.
2. Imports them into a separate `try` workspace.
3. Loads pre-extracted facts for the sample calls through the same quote check an agent
   goes through. The report labels them "pre-extracted for the demo".
4. Writes the report and opens it in the browser.

### The report

- Warm off-white (`#F7F6F4`), black text, serif headlines, the Hunter mark, one HTML file.
- Top line: closed deals counted, win rate, date range.
- Patterns: counts with denominators and a label.
- Objections and other facts: each count opens to the quotes, with deal and file.
- Data gaps: unlinked conversations, deals with no account, possible duplicate accounts,
  conversations not yet read, rows skipped on import.
- Footer: what was measured, what was not, and whether the data is synthetic.

### The depth: the agent conversation

1. Install the plugin in Claude Code; skills and MCP server register together.
2. "Set up Hunter with my HubSpot export": the agent imports the CSVs and the transcript
   folder, then shows what it found and the gaps.
3. The agent reads unread conversations one at a time and records facts with quotes.
   Hunter refuses any fact whose quote is not in the text and returns the vocabulary in use.
4. "Why are we losing deals?": the agent calls the pattern tool and answers with counts,
   labels and quotes, noting limits when the sample is small.
5. The agent can open any deal's full trail or run read-only SQL.

### Control

Nothing leaves the machine except what the user's own agent reads. Hunter never writes to
a CRM in this version. A person confirms or rejects facts from the CLI.

## Errors

- CSV whose kind cannot be told: stop and name the `--kind` flag. Never guess.
- Rows with no identity: skipped, counted, shown in the import summary and status.
- Unlinked conversations: imported, listed as a gap with the header line that links them.
- Bad quote: that fact is refused with the reason; other facts in the same call still save.
- No closed deals: the report says so and shows no patterns.
- Read-only SQL: a connection that cannot write, one statement, a row limit.

## Testing

- Unit tests per component (pytest).
- MCP smoke test over the real stdio protocol.
- The report opened in a real browser with Playwright: numbers match the analysis; checked
  at phone and desktop widths.
- Plugin manifest validated by Claude Code.

## Benchmark

The generator plants known patterns beside fields with no effect. `bench/run.py` runs the
analysis across many seeds and reports how often planted patterns are found and how often
an unplanted one is labelled strong. It measures the counting and statistics only, not how
well an agent reads calls. The README publishes both numbers as measured, with the seed
count, and says what the benchmark does not cover.

## Claims

The README states what the benchmark measured, that the sample is synthetic, and that no
company has used Hunter yet. It does not claim conversion lifts, cost savings, "enterprise
grade" or "production ready".

## Constraints

- Licence: Apache-2.0.
- Python 3.11 or newer, managed with uv. One runtime dependency: `mcp`.
- No model calls, no network calls, no telemetry in the engine.
- Sample data uses invented names on `.example` domains only.
- Plain language in every user-facing string: no "leverage", no "seamless".
