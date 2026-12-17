# Hunter: instructions for coding agents

Hunter is the open-source Revenue Engine: a local Revenue Ontology of a company's accounts,
deals and conversations that an agent queries over MCP. Read `README.md` first, then
`docs/superpowers/specs/2026-12-13-hunter-v1-design.md` for the design.

## Layout

- `src/hunter/` is the engine. One module, one job: `store`, `ingest`, `platforms`, `facts`, `analyze`,
  `predict`, `query`, `sample`, `report`, `sellbird`, `checks`, `needs`, `actions`, `mcp_server`, `cli`.
- `outreach/` is `hunter-outreach` (AGPL-3.0-only): finding, fit checks in chat, drafts, approval
  and the background sender, built on Sellbird's code at one pinned commit. Run its tests with
  `uv run --project outreach pytest -q outreach/tests`. `outreach/bench/checks/` is the check
  benchmark, run by hand; it is part of neither package.
- `skills/` holds the six skills the plugin ships: onboard, read calls, analyze, Sellbird, the
  hunt and outreach.
- `manifest.json`, `server.py` and `scripts/build_bundle.py` make the Claude Desktop extension file.
- `bench/run.py` measures the pattern finder against planted patterns.
- `bench/predict/` measures estimated chances on invented deals with known chances and, by hand, on one public dataset.
- `tests/` has one file per module, one per new source (`test_slack`, `test_feedback`, `test_product_docs`,
  `test_forget`), and invented fixtures under `tests/fixtures/`. Run `uv run pytest -q`.

## Rules that must hold

1. **No model, no network in `src/hunter`.** The user's agent does the reading and reasoning.
   Apart from the one exception below, only `outreach/` touches the network. It reaches:
   - company websites, the prospects' and the owner's own: robots.txt obeyed (401 or 403 read as
     "read nothing", 429 as unreadable), one request a second per site, 10 second timeout, 2 MB a
     page, web pages only, https only on the default port, redirects only within the same site
     and never down to http, a user agent naming the project, proxies ignored, and every name
     resolved first, refusing private, loopback, link-local, shared and metadata addresses
     (`pages.py`);
   - the search providers the owner approved in a `find_companies` preview: the free ones first
     (OpenStreetMap's Overpass, with Nominatim for place names, and Wikidata's public query
     service: no key, one query at a time, the same user agent), and a paid one only after its
     spend is approved;
   - the paid email-checking providers whose keys the owner saved;
   - Google's sign-in and the Gmail API (accounts.google.com, oauth2.googleapis.com,
     gmail.googleapis.com);
   - Microsoft's sign-in (login.microsoftonline.com) and Microsoft Graph (graph.microsoft.com),
     only when the owner connects a Microsoft mailbox through their own app;
   - autoconfig.thunderbird.net, Thunderbird's public mail-settings list: only the domain of the
     owner's address is sent, never the address;
   - DNS MX lookups of the owner's own email domain, to recognise Google or Microsoft mail;
   - the owner's own SMTP and IMAP servers, only for a password mailbox, with the owner's own
     login;
   - DNS (MX, SPF, DKIM, DMARC and DNS blocklists) and rdap.org, for the sending domain's check;
   - a company's own mail server, over SMTP on port 25, when grading an address there, unless the
     owner saved `smtp_check` false.
   Most of these go through Sellbird's code; the docs list them all in
   [docs/privacy-and-data.md](docs/privacy-and-data.md). A new destination updates this list and
   that page in the same change.
   Nothing in `src/hunter` or `outreach/hunter_outreach` calls a model. One benchmark,
   `outreach/bench/checks/run.py`, run by hand, asks the Claude Code CLI, through `sb.py`; tests
   and CI never run it.
   The one exception: `bench/predict/data.py` downloads one public dataset, UCI Bank Marketing
   (CC BY 4.0), checked against a pinned SHA-256 and cached outside the checkout, and only when a
   developer runs the benchmark by hand. Tests and CI never download, and `src/hunter` never
   touches the network (`tests/test_no_network.py`).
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
8. **Hunter writes nothing to a CRM, and sends only what the owner approved.** Every email is
   approved in chat through a preview whose id covers its recipient, text and time
   (`outreach/hunter_outreach/batch.py`), and is sent only after the six checks in `sendcheck.py`
   pass. Every check fails closed: whenever Hunter is not sure, the email waits.
9. **Sellbird's code is reached only through `outreach/hunter_outreach/sb.py`.** It is installed
   at one pinned commit and never patched. Four dashboard files adapt Sellbird code and say so in their headers (`outreach/NOTICE`). `src/hunter` never
   imports it (`sellbird.py` reads a Sellbird database read-only). `hunter-ai` is Apache-2.0;
   `hunter-outreach` is AGPL-3.0-only.
10. **No terminal for users.** Skills, tool results and the README's install steps never
    tell a person to run a command. The `hunter` command is for developers. The one exception
    is installing uv and git once: it needs a command, so the docs say so plainly, in one marked
    box in `docs/setup-outreach.md` that the README and troubleshooting point to, and offer to let
    Claude Code run it after the owner's yes.

## Before you finish a change

Run `uv run pytest -q`, and `uv run --project outreach pytest -q outreach/tests` if you touched
`outreach/`. If you touched `analyze` or `sample`, also run
`uv run python bench/run.py --seeds 20` and report the numbers as printed. If you touched `predict`, run `uv run python bench/predict/run.py --quick` and report the numbers as printed.

## Working on this repository

This section is for a coding agent changing the repository itself. The rules above still
apply. See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and
[SECURITY.md](SECURITY.md) for the trust model.

### Build and checks

```bash
uv sync                                  # Python 3.11 or newer; one runtime dependency
uv sync --project outreach               # the outreach project
uv run pytest -q                         # the whole suite, a few seconds, no network
uv run pytest -q tests/test_facts.py     # one module
uv run --project outreach pytest -q outreach/tests   # the outreach suite
uv run python bench/run.py --seeds 20    # only after touching analyze or sample
uv run python bench/predict/run.py --quick   # only after touching predict; no download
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
- **The tool list is a contract.** `tests/test_mcp.py` holds the twenty-three tool names, and
  `outreach/tests/test_mcp.py` holds the twenty-one outreach tool names, under the same rule.
  The outreach server also has four app-only tools for the dashboard view
  (`mcp_server.APP_TOOLS`), listed apart in the same test, in [docs/tools.md](docs/tools.md) and
  nowhere in the model's tool tables. Adding, renaming or removing a tool means updating that
  test, [docs/tools.md](docs/tools.md), the README's tools tables and the skills that name the
  tool.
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
