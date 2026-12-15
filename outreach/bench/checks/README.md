# Check benchmark

Forty invented dental practice websites with known answers to three checks. It measures how
often an answer is right, wrong, or unclear. An answer is right only when it is the true
answer and its quote is on the page that holds the supporting sentence, and overlaps that sentence.
A yes or no that contradicts the truth is wrong. A missing answer, or a true answer the page does
not support, is unclear. A run that cannot get a reply from the CLI counts as failed. It runs against the real Claude Code CLI with the fixed prompt in `judge.py`, beside this file, so
it is run by hand and its result is dated in [docs/benchmark.md](../../../docs/benchmark.md).

It grades a fixed prompt, not the reading Claude does in chat with the outreach skill. Fit is
now checked in chat, and the prompt lives here, not in the shipped package.

It sits under `outreach/`, so it is AGPL-3.0-only like the rest of that folder, and it reaches
Sellbird's Claude Code runtime through `outreach/hunter_outreach/sb.py`, as every outreach module
does. It is the one place in the repository that asks a model, and it is run by hand only, never
by the tests or CI. It is part of neither Python package. See rule 1 in
[AGENTS.md](../../../AGENTS.md).

    uv run --project outreach python outreach/bench/checks/run.py

The scoring is tested in `outreach/tests/test_bench.py`.
