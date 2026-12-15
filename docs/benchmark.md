# Benchmark

Deals close won or lost, so a pattern finder can be graded: plant a pattern on purpose,
then see whether it is found. `bench/run.py` does that.

## What it does

For each seed it builds an invented company, runs the analysis, and counts two things:

- how often each **planted** pattern is found, and with which label;
- how often a value with **no planted effect** is labelled strong anyway.

Each invented company has 300 deals across 60 accounts. About four in five deals are closed,
and about half of the closed deals have a call. Four patterns are planted.

| Planted pattern | How it is planted |
|---|---|
| Industry: logistics wins more | The chance of winning is raised for deals with a logistics account |
| Company size: 1-10 wins less | The chance of winning is lowered for accounts with fewer than 11 employees |
| Objection: implementation complexity | The buyer says it in 55% of lost deals' calls and 10% of won deals' calls |
| Buying reason: faster quoting | The buyer says it in 60% of won deals' calls and 15% of lost deals' calls |

Everything else is noise: the deal owner, the lead source, the country, the amount, and
three other things buyers say (pricing, spreadsheets, manual data entry), which come up
equally often in won and lost deals.

## Results

Over 50 companies:

| Planted pattern | Found, labelled strong | Found, strong or preliminary |
|---|---|---|
| Industry: logistics wins more | 40 of 50 | 49 of 50 |
| Company size: 1-10 wins less | 43 of 50 | 47 of 50 |
| Objection: implementation complexity | 49 of 50 | 50 of 50 |
| Buying reason: faster quoting | 50 of 50 | 50 of 50 |

Of 1450 comparisons on values with no planted effect, 38 were labelled strong. 25 of
those were other industries, sizes, objections or reasons, which differ from the rest by
construction. The other 13 were on fields with no planted pattern at all, 9 of them on
country, which by chance can line up with a planted industry in a company of 60 accounts.
Hunter does not untangle fields that move together.

The other 4 of those 13 were 2 on `amount_band`, 1 on `lead_source` and 1 on `pain`.
Counting preliminary labels as well as strong ones, 113 of the 1450 were flagged.

The full output, as printed on 2026-12-13, is in
[bench/RESULTS.md](../bench/RESULTS.md).

## What this does and does not measure

**It measures** the counting and the statistics: given facts that are already recorded, does
the analysis find what was planted, and how often does it flag what was not.

**It does not measure:**

- how well an agent reads conversations. The sample's facts are pre-written, then passed
  through the normal quote check;
- anything about real companies. Every company here is invented, and no real company's data
  has been run through Hunter;
- whether a pattern is a cause;
- whether a Sellbird brief changes reply rates.

## Why country gets flagged

Country belongs to the account, and each invented company has only 60 accounts. By chance, a
country can line up with a planted industry or company size. Hunter compares deals as if
each were independent and does not untangle fields that move together. Read a strong pattern
on an account-level field with that in mind.

## Speed

20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop.
Nothing larger has been measured.

## Run it yourself

This is for developers. From a checkout:

```bash
uv sync
uv run python bench/run.py --seeds 50
```

It prints JSON. The run uses fixed seeds, 0 to 49, and a temporary folder for each company.
If you change `src/hunter/analyze.py` or `src/hunter/sample.py`, run it again and report the
numbers as printed.

## Check answers

A benchmark for check answers is in [outreach/bench/checks](../outreach/bench/checks/README.md). It has not been
run yet, so there is no result to report. It grades a fixed prompt, not the reading Claude does
in chat with the outreach skill, which is how fit is checked now.

An answer counts as right only when three things hold: it matches the truth, it is on the page
that holds the fact, and its quote overlaps the sentence that states the fact. A true answer
without that support counts as unclear. A failure or timeout of the Claude Code CLI counts as
failed, separately from unclear.

## Prediction

`bench/predict/` grades the [estimated chances](prediction.md). It is run by hand, not in CI. Its
[README](../bench/predict/README.md) says what each part measures.

- **Part 1, invented deals with known chances.** Two worlds, one with a planted signal (industry,
  whether a competitor was named, and days open) and one with none, at 15 to 600 decided deals,
  20 seeds each. It reports how often each tier was used, how often the answer was insufficient
  data, the mean gap between Hunter's estimate and the true chance, and the Brier skill. In the
  world with no signal, a run labelled `backtested` is a false alarm. It also times 2,000 decided
  deals through `hunter_backtest`, and plants a leak to compare the guard on and off.
- **Part 2, UCI Bank Marketing.** Bank telemarketing calls from 2008 to 2010, not B2B deals, used as people
  emailed, with the call length dropped because it is known only afterwards.

Neither is a real B2B pipeline. Bank calls are not B2B email, and invented deals are invented.
The numbers show the method works on data shaped like Hunter's. They do not show how well it does
on your deals.

```bash
uv run python bench/predict/run.py --quick   # part 1 only, no download
uv run python bench/predict/run.py           # also part 2, downloaded once and checked
```

### Results

Run once, on 2026-12-15. In the world with no signal, the runs labelled `backtested` (false
alarms), of 20 at each size, were 0 at 15, 0 at 30, 0 at 60, 1 at 120, 0 at 300 and 0 at 600
decided deals. In the world with a planted signal, at 600 decided deals, 20 of 20 runs were
labelled `backtested`, and the mean gap between Hunter's estimate and the true chance was 0.0508.
2,000 decided deals ran through `hunter_backtest` in 4.2 seconds. The planted leak was excluded
by the guard; let through, it raised the model's Brier skill from 0.1545 to 0.9997. On the whole
UCI Bank Marketing file (45,211 bank telemarketing calls, of which the 24-month replay scored 17,495), the tier used
was T2, the model, with a Brier skill of 0.2623 against the overall rate (90% interval 0.2514 to
0.2733). The success rate in that file drifts over time, so part of this skill may come from the overall rate being badly calibrated: the base-rate tier's eight calibration rows (equal estimates share a row) estimated 0.05 to 0.109 against observed rates from 0.096 to 0.52. Its verdict was "better than your overall rate".

**With fewer deals, expect less.** In the world with a planted signal, the runs labelled
`backtested` were 0 of 20 at 15 decided deals (all insufficient data), 0 of 20 at 30, 1 of 20 at
60 and 0 of 20 at 120, against 20 of 20 at 300. On samples of the bank file, they were 1 of 20 at
100 calls, 1 of 20 at 200 and 11 of 20 at 400. In the world with no signal, 1 of 20 runs at 120
decided deals was labelled `backtested`: a false alarm. Below about 300 decided deals, expect your
overall rate, or "not clearly better than your overall rate".

Full output: [bench/predict/RESULTS.md](../bench/predict/RESULTS.md).
