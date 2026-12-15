# Roadmap

This page lists what is built, what is not, and what has never been tried.
It carries no dates and no promises. An item under "Not built" may never be built.

## Built and tested

- Storage in one SQLite file, with an append-only event log.
- Repeatable imports of CSV exports, connector records and conversation files, with account
  matching. HubSpot and Salesforce column names are recognised.
- Facts with a word-for-word quote check, a shared vocabulary and human review.
- Win and loss counts, and pattern finding for three goals (won, meeting, replied), with
  Fisher's exact test, a correction for the number of comparisons, and four labels.
- Status with gaps and a next step, search, one object's full trail, and read-only SQL.
- A report as one HTML page and a text file.
- Reading an existing Sellbird's database, and handing back a brief that is previewed,
  approved and backed up.
- Outreach O1 (`hunter-outreach`): finding companies, fit checks in chat, finding the person,
  drafts, one approval preview, a background sender with six send checks, Gmail through the
  keychain, reply sorting, and reply rates by angle, source and check.
- A demo on an invented company, and a benchmark with planted patterns.
- A Claude Code plugin with six skills, and a Claude Desktop extension file built from the
  same code.
- A test suite for each package, run on Python 3.11 and 3.12 on Linux and macOS.

## Built, not yet tried by anyone

- **Need ranking.** Need signals answered from each company's own site, five tiers, an optional
  level that holds email, need evidence in drafts, and reply rates by tier and signal. Tested on
  invented sites; not yet run on real leads.
- **Slack, product docs and customer feedback as sources.** Tested on an invented Slack export, invented feedback files and invented docs; not yet run on a real workspace.
- **Estimated chances** for open deals and for people emailed from Hunter, each with its interval,
  tier and label, checked by replaying your history (`hunter_predict`, `hunter_backtest`). Tested
  on invented data; the benchmark is described in [benchmark.md](benchmark.md#prediction).
- Outreach and the hunt: checks with quoted answers for every company outreach finds, a fit
  ranking, a send check that holds poor fits, actions with a decision log, reply rates per
  check, and the sender. Tested against invented websites, a stand-in for Gmail and a stand-in
  for Claude; the check benchmark is in [benchmark.md](benchmark.md).
- **Outreach O2:** a GTM plan that adapts to your results, and Wikidata as a free company source. Tested with stand-ins for the owner's site, Wikidata, Gmail and Claude; not yet run on a real pilot.
- **Working with other outbound tools, as CSV import and export.** Past results from Instantly, Smartlead, lemlist, Apollo, HubSpot sequences or a generic layout, inbound leads, and an approved plan exported for Instantly, Smartlead, lemlist or a generic layout. Tested on invented files in each layout; no real export from any tool has been read and no file has been uploaded to one yet, and every vendor column name is unconfirmed.
- **No company has used Hunter.** Everything above has been run on invented data and test
  fixtures only.
- **No release is published.** The Claude Desktop extension file can be built from a
  checkout, and its server starts from the unpacked file. It has not yet been installed in
  Claude Desktop by anyone.
- **Windows.** The test suite has never been run on Windows, and the test workflow covers
  Linux and macOS only. The extension's manifest lists Windows, and the code has Windows
  paths for finding Sellbird, but none of it has been tried there.
- **Other MCP clients.** Hunter is an MCP server over stdio. The tests drive it with the MCP
  SDK's own client. It is packaged for Claude Code and Claude Desktop, and no other client
  has been tried.
- **Reading quality.** How well an agent turns conversations into facts has not been
  measured.
- **The brief's effect.** Whether a Sellbird brief raises reply rates has not been measured.
- **Scale.** 20,000 deals imported in about 2 seconds and were analysed in under 1 second on
  a laptop. Nothing larger has been measured.

## Not built

- The dashboard for the hunt (plan 2).
- Outreach O3: drafted answers to replies, and booking meetings.
- Outreach O4: Outlook, SMTP and other mailboxes.
- Starting the sender at login on Windows and Linux.
- Live read-only connections to a CRM, Gmail, a calendar or Stripe.
- A next-step suggestion for each open deal.
- When a deal closes, money-weighted or quarterly forecasts, and meetings as an estimated outcome.
- Saying which field made one deal's estimate high or low.
- Reading other outbound tools' results through their APIs. Their CSV exports are imported today.
- Exporting for Apollo and HubSpot sequences in their own upload layouts. The generic layout covers them.
- Writing anything back to a CRM.
- Shared team workspaces.
- Matching one deal across two sources. A deal that is in both your CRM and Sellbird is
  counted twice, so load one or the other for the same deals.
- A live CRM connection that Hunter holds keys for.
- A setting that maps your own stage names to won and lost.
- A tool to rename or merge fact values that are already stored.
- A chat tool for editing your own fact types.
- A hosted version.

## Known limits of what is built

The smaller problems are in [Known issues](known-issues.md).

- Hunter compares deals as if each were independent, and does not untangle fields that move
  together.
- In Sellbird, a deal you mark lost for someone who never replied is not counted as a loss,
  because Sellbird also uses that stage for bounces and opt-outs.
- Sellbird's table layout was checked against one version, 0.5.0.
- A date with slashes is read month first, and "1.500" is read as fifteen hundred.
- Hunter has no user accounts, no permissions and no encryption of its own.

## Not planned

- **A model of its own.** Hunter stays a tool for the agent you already use.
- **Being a CRM.** Hunter sits on top of the one you have.

## Suggesting something

Open a [feature request](https://github.com/hunterai-inc/hunter/issues/new/choose). Say what
you are trying to do and what gets in the way today.
