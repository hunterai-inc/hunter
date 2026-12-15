# Check benchmark

Forty invented dental practice websites with known answers to three checks. It measures how
often an answer is right, wrong, or unclear. An answer is right only when it is the true
answer and its quote is on the page that holds the supporting sentence, and overlaps that sentence.
A yes or no that contradicts the truth is wrong. A missing answer, or a true answer the page does
not support, is unclear. A run that cannot get a reply from the CLI counts as failed. It runs against the real Claude Code CLI with the fixed prompt `hunter_outreach/judge.py` holds, so
it is run by hand and its result is dated in [docs/benchmark.md](../../docs/benchmark.md).

It grades a fixed prompt, not the reading Claude does in chat with the outreach skill. Fit is
now checked in chat, and `judge.py` is used by nothing but this benchmark.

This folder is the one exception to two rules in [AGENTS.md](../../AGENTS.md): it calls a model
(the Claude Code CLI), and it imports Sellbird's `claude_runtime` directly rather than through
`outreach/hunter_outreach/sb.py`, from a folder under the Apache-2.0 root. It is run by hand
only and is part of neither Python package. It should move under `outreach/`.

    uv run --project outreach python bench/checks/run.py

The scoring is tested in `outreach/tests/test_bench.py`.
