## What this changes

<!-- What and why, in a few lines. Link the issue if there is one. -->

## How it was tested

<!-- Tests added or run, and what you checked by hand. Describe anything seen on real data as counts only. -->

## Checklist

- [ ] No real person's name or email address, no real company's data and nothing a real buyer said, anywhere in the code, tests, docs or this description ([CONTRIBUTING.md](https://github.com/hunterai-inc/hunter/blob/main/CONTRIBUTING.md)).
- [ ] `uv run pytest -q` passes.
- [ ] If `analyze` or `sample` changed: `uv run python bench/run.py --seeds 20` was run and its numbers are reported above as printed.
- [ ] Nothing in `src/hunter` calls a model or the network, and no output tells a person to run a command ([AGENTS.md](https://github.com/hunterai-inc/hunter/blob/main/AGENTS.md)).
- [ ] Docs and `CHANGELOG.md` updated if behaviour changed.
- [ ] Commits are signed off (`git commit -s`).
