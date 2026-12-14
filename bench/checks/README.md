# Check benchmark

Forty invented dental practice websites with known answers to three checks. It measures how
often an answer is right (the true answer, with its quote on the page it names), wrong, or
unclear. It runs against the real Claude Code CLI with the same prompt the connector uses, so
it is run by hand and its result is dated in [docs/benchmark.md](../../docs/benchmark.md).

    uv run --project connector python bench/checks/run.py

The scoring is tested in `connector/tests/test_bench.py`.
