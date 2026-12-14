# Hunter: instructions for coding agents

Hunter is the open-source Palantir for revenue: a local model of a company's accounts,
deals and conversations that an agent queries over MCP. Read `README.md` first, then
`docs/superpowers/specs/2026-12-13-hunter-v1-design.md` for the design.

## Layout

- `src/hunter/` is the engine. One module, one job: `store`, `ingest`, `facts`, `analyze`,
  `query`, `sample`, `report`, `sellbird`, `mcp_server`, `cli`.
- `skills/` holds the four skills the plugin ships.
- `manifest.json`, `server.py` and `scripts/build_bundle.py` make the Claude Desktop extension file.
- `bench/run.py` measures the pattern finder against planted patterns.
- `tests/` has one file per module. Run `uv run pytest -q`.

## Rules that must hold

1. **No model, no network.** Nothing in `src/hunter` calls a model or the network. The
   user's agent does the reading and reasoning.
2. **Counting is code.** Every number shown to a person comes from a query in `analyze` or
   `query`, never from model output.
3. **No fact without a quote.** `facts.record` is the only way a fact is stored, and it
   refuses a quote that is not in the source text. Do not add another path.
4. **The event log is append-only.** Do not add code that updates or deletes events.
5. **Company data stays out of the repository.** It lives under `HUNTER_HOME`. Tests use a
   temporary one.
6. **Sample data is invented.** Names are made up and domains end in `.example`.
7. **Say what was measured.** A group under five closed deals gets no win rate. Labels are
   `strong`, `preliminary`, `no clear difference` and `insufficient data`. Do not add words
   such as "proven" or "drives" to output.
8. **Hunter does not write to a CRM** in this version, and never sends anything.
9. **Sellbird is read-only, except one approved section.** `sellbird.py` opens Sellbird's
   database read-only and never imports Sellbird's code (it is AGPL; Hunter is Apache-2.0).
   The only file written outside `HUNTER_HOME` is Sellbird's `skills/product_knowledge.md`,
   between Hunter's markers, and only with the id of a previewed text.
10. **No terminal for users.** Skills, tool results and the README's install steps never
    tell a person to run a command. The `hunter` command is for developers.

## Before you finish a change

Run `uv run pytest -q`. If you touched `analyze` or `sample`, also run
`uv run python bench/run.py --seeds 20` and report the numbers as printed.
