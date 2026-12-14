# Changelog

Notable changes to Hunter. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[semantic versioning](https://semver.org/). Hunter is before 1.0, so a minor version can
still change behaviour.

## [Unreleased]

### Added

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

### Fixed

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
