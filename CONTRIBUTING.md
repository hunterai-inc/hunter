# Contributing to Hunter

Thank you for looking. This file is for anyone changing this repository and opening pull
requests. If you are a coding agent, read [AGENTS.md](AGENTS.md) as well: it lists the rules
the code must keep.

Hunter is early and small. No company has used it yet. A clear bug report with invented data
is as useful as a patch.

## Set up

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/hunterai-inc/hunter.git
cd hunter
uv sync
uv run pytest -q
```

The suite takes a few seconds and needs no network, no model and no keys. Tests use a
temporary home folder, not `~/.hunter`.

Outreach is a second project in the `outreach/` folder, with its own tests:

```bash
uv sync --project outreach
uv run --project outreach pytest -q outreach/tests
```

Other commands you may need:

```bash
uv run hunter try --no-open             # build the invented company and write its report
uv run python bench/run.py --seeds 50   # the benchmark
uv run python scripts/build_bundle.py   # writes dist/hunter.mcpb
claude plugin validate .                # checks the plugin manifest, if you have Claude Code
```

`hunter try` writes into a workspace called `try` under `~/.hunter`. Set `HUNTER_HOME` to
keep development data somewhere else.

## No real customer data, anywhere it gets published

This repository is public. Hunter's job is reading a company's deals, contacts and
conversations, so working on it puts real names, email addresses and things buyers said in
front of you. Those stay on your machine.

**Never put any of these in a commit, test, fixture, comment, doc, changelog entry, commit
message, pull request, review or issue:**

- a real person's name, email address, phone number or job;
- a real customer's or prospect's company name, domain or deal;
- anything a real buyer said, including a quote from a real call or email;
- anything taken from a Hunter database, a CRM export, a transcript, a report or a Sellbird
  database.

**Do this instead:**

- Write fixtures by hand with invented companies and people. Domains end in `.example`.
  The existing tests show the style.
- When a bug needs a particular export shape to reproduce, rebuild that shape with invented
  rows. Do not trim a copy of the real file.
- Describe what you saw on real data as counts and types only: "212 deals, 14 with no stage
  column". Not the rows.
- Products and vendors are fine to name when the fact is public and about the product, such
  as "HubSpot exports a column called Deal Stage". Their staff and their customers are not.

**Before you push or open a pull request,** check what you are about to publish for
addresses:

```bash
git diff origin/main | grep '^+' | grep -oE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}' | sort -u
```

Every hit should be a placeholder or a project address such as the one in a commit trailer.
If one is not, fix it before pushing. Once something is pushed to a public repository,
deleting it later does not remove it.

Hunter's own data folder, `~/.hunter`, is outside the repository for this reason. Do not
copy anything from it into the tree, and do not point `HUNTER_HOME` inside the checkout.

## Rules the code keeps

[AGENTS.md](AGENTS.md) has the full list. The ones a change most often runs into:

- **No model, no network in `src/hunter`.** Only `outreach/` reaches the network, and it sends
  only what the owner approved, after the six send checks.
- **Counting is code.** Every number shown to a person comes from `analyze` or `query`.
- **No fact without a quote.** `facts.record` is the only way a fact is stored.
- **Say what was measured.** No rate for a group under five closed deals, and no words such
  as "proven" or "drives" in output.
- **No terminal for users.** Skills, tool results and the README's install steps never tell a
  person to run a command.
- **Sellbird's code is reached only through `outreach/hunter_outreach/sb.py`.** It is installed
  at one pinned commit and never patched or copied. `src/hunter` never imports it. `hunter-ai`
  is Apache-2.0 and `hunter-outreach` is AGPL-3.0-only.

## Tests

- One test file per module in `tests/`, with names that say what must hold, such as
  `test_a_rejected_fact_is_not_counted`.
- A bug fix comes with a test that fails without the fix.
- If you touch `src/hunter/analyze.py` or `src/hunter/sample.py`, run the benchmark and
  report the numbers as printed. If they change, update
  [bench/RESULTS.md](bench/RESULTS.md), the README and
  [docs/benchmark.md](docs/benchmark.md) together.
- The workflow in `.github/workflows/tests.yml` runs the suite on Linux and macOS with
  Python 3.11 and 3.12. The suite has never been run on Windows.

## Docs

The docs are for a business owner first and a developer second.

- Plain, concrete English. Short sentences and real numbers.
- Nothing that cannot be checked against the code. When the code and a doc disagree, the
  code wins and the doc is fixed.
- No "production ready", no "enterprise grade", no customer names, no user counts, and no
  dates for things that are not built.
- Do not say what another product lacks. Say what Hunter does.
- If behaviour changes, update the guide in `docs/` and add a line to
  [CHANGELOG.md](CHANGELOG.md) under "Unreleased".
- Every relative link has to resolve.

## Commits and pull requests

- Keep a pull request to one change. Say what it changes and how you tested it.
- Commit subjects in this repository start with `feat:`, `fix:` or `docs:`.
- Fill in the pull request template, including the checklist.

### Sign-off

Sign off every commit to certify that you wrote it or have the right to submit it, under the
[Developer Certificate of Origin](https://developercertificate.org/):

```bash
git commit -s -m "fix: describe the change"
```

That adds a `Signed-off-by: Your Name <you@example.com>` line. Use the name and email you
commit with; a GitHub noreply address is fine.

### Licence

The brain (`src/hunter`) is licensed under the Apache License, Version 2.0, and `outreach/` is
licensed under AGPL-3.0-only. There is no contributor license agreement to sign. A
contribution you submit is under the licence of the folder you change.

## Security problems

Do not open a public issue or pull request for a security problem. Follow
[SECURITY.md](SECURITY.md).
