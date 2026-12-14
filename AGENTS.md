# Hunter: instructions for coding agents

Hunter is the open-source Palantir for revenue: a local model of a company's accounts,
deals and conversations that an agent queries over MCP. Read `README.md` first, then
`docs/superpowers/specs/2026-12-13-hunter-v1-design.md` for the design.

## Layout

- `src/hunter/` is the engine. One module, one job: `store`, `ingest`, `facts`, `analyze`,
  `query`, `sample`, `report`, `sellbird`, `checks`, `actions`, `mcp_server`, `cli`.
- `connector/` is the Sellbird extension (`hunter-sellbird`). Run its tests with
  `uv run --project connector pytest -q connector/tests`.
- `skills/` holds the five skills the plugin ships.
- `manifest.json`, `server.py` and `scripts/build_bundle.py` make the Claude Desktop extension file.
- `bench/run.py` measures the pattern finder against planted patterns.
- `tests/` has one file per module. Run `uv run pytest -q`.

## Rules that must hold

1. **No model, no network in `src/hunter`.** The user's agent does the reading and reasoning.
   Only `connector/` touches the network, and only to read prospects' public web pages
   (robots.txt obeyed, one request a second per site, 10 second timeout, 2 MB a page, web
   pages only, redirects only within the same site, a user agent naming the project). Only
   `connector/` calls a model, and only through Sellbird's Claude Code runtime, with tools off.
2. **Counting is code.** Every number shown to a person comes from a query in `analyze` or
   `query`, never from model output.
3. **No fact without a quote.** `facts.py` is the only module that stores facts, through
   `record` (conversations) and `record_check` (web pages). Both refuse a quote that is not in
   the source text, with `facts.quote_problem`. Do not add another path.
4. **The event log is append-only.** Do not add code that updates or deletes events.
5. **Company data stays out of the repository.** It lives under `HUNTER_HOME`. Tests use a
   temporary one.
6. **Sample data is invented.** Names are made up and domains end in `.example`.
7. **Say what was measured.** A group under five closed deals gets no win rate. Labels are
   `strong`, `preliminary`, `no clear difference` and `insufficient data`. Do not add words
   such as "proven" or "drives" to output.
8. **Hunter does not write to a CRM and never sends anything itself.** Email is sent by
   Sellbird, under Sellbird's approval rules and Hunter's gate (`checks.gate`). Whenever Hunter
   is not sure, cold email waits.
9. **Sellbird is read-only to `src/hunter`.** `sellbird.py` opens Sellbird's database read-only
   and never imports Sellbird's code. The only file written outside `HUNTER_HOME` is Sellbird's
   `skills/product_knowledge.md`, between Hunter's markers, and only with the id of a previewed
   text. The connector changes Sellbird only through its send rule (hold or cancel a cold
   email). Hunter and the connector are Apache-2.0; Sellbird is AGPL-3.0, installed separately
   and never patched.
10. **No terminal for users.** Skills, tool results and the README's install steps never
    tell a person to run a command. The `hunter` command is for developers.

## Before you finish a change

Run `uv run pytest -q`. If you touched `analyze` or `sample`, also run
`uv run python bench/run.py --seeds 20` and report the numbers as printed.

## Working on this repository

This section is for a coding agent changing the repository itself. The rules above still
apply. See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and
[SECURITY.md](SECURITY.md) for the trust model.

### Build and checks

```bash
uv sync                                  # Python 3.11 or newer; one runtime dependency
uv run pytest -q                         # the whole suite, a few seconds, no network
uv run pytest -q tests/test_facts.py     # one module
uv run python bench/run.py --seeds 20    # only after touching analyze or sample
uv run python scripts/build_bundle.py    # writes dist/hunter.mcpb
claude plugin validate .                 # the plugin and marketplace manifests
```

`.github/workflows/tests.yml` runs `uv sync` and `uv run pytest -q` on Linux and macOS with
Python 3.11 and 3.12. The suite has never been run on Windows.

### Non-obvious rules

- **No real data in the tree.** No real person's name or email address, no real company's
  data, nothing a real buyer said, in code, tests, docs, commit messages or pull requests.
  Fixtures are invented and use `.example` domains.
- **Do not point `HUNTER_HOME` inside the checkout,** and do not run the `hunter` command
  against the owner's real `~/.hunter` while testing. Set `HUNTER_HOME` to a temporary
  folder.
- **Versions move together.** `pyproject.toml`, `manifest.json` and
  `.claude-plugin/plugin.json` carry the same version. `scripts/build_bundle.py` stops if
  the first two differ.
- **The tool list is a contract.** `tests/test_mcp.py` holds the twenty-one tool names. Adding,
  renaming or removing a tool means updating that test, [docs/tools.md](docs/tools.md), the
  README's tools tables and the skills that name the tool.
- **Docs follow the code.** A behaviour change updates the matching guide in `docs/` and
  [CHANGELOG.md](CHANGELOG.md) in the same change. Numbers in the README's benchmark section
  are copied from [bench/RESULTS.md](bench/RESULTS.md) as printed, never rounded again.
- **Docs make no claim that cannot be checked.** No user counts, no customer names, no dates
  for things that are not built, and no statement about what another product lacks.
- **Every relative link resolves.** The README is shown on GitHub and is also packed into
  the extension file, so its images and links are relative paths into this repository.
- **The brand files are fixed.** `docs/brand/` holds the mark and the wordmark as SVG paths.
  The wordmark's letters are outlines, not text, because GitHub does not load fonts inside
  an SVG.
- **Leave `docs/superpowers/` as it is.** The design and plan there are a record of how
  version 1 was built, including file names that have since moved.
- **Commits** start with `feat:`, `fix:` or `docs:`, and are signed off (`git commit -s`).
