# Prediction benchmark

Grades Hunter's estimated chances (`src/hunter/predict.py`, described in `docs/prediction.md`). It is
run by hand, not in CI.

```bash
uv run python bench/predict/run.py --quick    # part 1 only: invented deals, no download
uv run python bench/predict/run.py            # also part 2: a public dataset, downloaded once
```

It prints JSON: counts, scores and timings only, never a row, a name or a value from any dataset.

## Part 1: invented deals with known chances

`synthetic.py` invents deals over 24 months. In the world with a signal, a deal's chance when it
opens is σ(−1 + 1.2·[industry is logistics] + 0.8·[a competitor was named]), and won deals close
in 10 to 60 days against 20 to 120 for lost ones, so days open carries a signal too. In the world
with none, every chance is σ(−1) and every deal closes in 10 to 120 days. Because the truth is
known, the gap between Hunter's estimate and the true chance can be measured: on 200 new deals,
each estimated 30 days after it opened.

For 15, 30, 60, 120, 300 and 600 decided deals, 20 seeds each, it reports per world and size:

| Field | Meaning |
|---|---|
| `tier_used` | How often each tier was used after the backtest: `none` (insufficient data), T0, T1, T2 |
| `labelled_backtested` | How often the label was `backtested`. In the world with no signal, each one is a false alarm |
| `mean_gap_to_true_chance` | The mean absolute gap between the estimate and the true chance |
| `brier_skill_of_tier_used` | The Brier skill of the tier used, against the overall rate: median, lowest and highest |

`false_alarms` repeats the no-signal world's `labelled_backtested` for each size. `leak` plants
`final_value`, equal to the outcome and filled in only at close, and reports each tier's Brier
skill with the guard on and with the leak let through. `timed` runs 2,000 decided deals through a
Hunter store and the function behind `hunter_backtest`, then calls it again to check that the
stored result is reused.

## Part 2: UCI Bank Marketing

Bank telemarketing calls from May 2008 to November 2010, not B2B deals (`bank-full.csv`, 45,211 rows), each
used as an outreach prospect and decided on the day of the call. `duration` is dropped: it is the
length of the call, known only afterwards. The file has no year, so the year starts at 2008 and
goes up by one each time the month goes backwards in row order. Categories: job, marital,
education, default, housing, loan, contact, poutcome. Numbers cut into quartile bands: age,
balance, campaign, pdays, previous.

It reports, for 100, 200, 400 and 1,000 decided calls, 20 random subsets each kept in date order,
the tier used and its Brier skill; then the whole file once, with each tier's Brier score, log
loss and Brier skill with their intervals, and the calibration table.

The success rate in this file drifts over time, so the overall rate of past calls is badly
calibrated for later ones, and part of a tier's Brier skill against it may come from that. Read
the whole file's skill next to the base-rate tier's calibration table in `RESULTS.md`: its eight
rows estimated 0.05 to 0.109 against observed rates from 0.096 to 0.52. A calibration row never
splits a run of equal estimates, so the base-rate and segment tiers can have fewer than ten rows.

Neither part is a real B2B pipeline. Bank calls are not B2B email, and invented deals are
invented. The numbers show the method works on data shaped like Hunter's. They do not show how
well it does on a company's own deals.

### The download

`data.py` downloads `bank+marketing.zip` from the UCI Machine Learning Repository once, into
`HUNTER_BENCH_CACHE` (default `~/.cache/hunter-bench`), outside the checkout. It refuses the file
unless its SHA-256 equals `BANK_SHA256`, reads it in memory and never unpacks it to disk. Nothing
falls back to an unchecked file. With no checksum pinned, it downloads nothing. Tests and CI never
download.

To pin the checksum, a developer downloads the file once by hand into the cache, checks that it
holds `bank-full.csv`, and sets `BANK_SHA256` to its SHA-256. A changed file then fails its
checksum and the benchmark stops.

### Licence and attribution

Moro, S., Rita, P., and Cortez, P. (2014). *Bank Marketing* [Dataset]. UCI Machine Learning
Repository. https://doi.org/10.24432/C5K306. Licensed under CC BY 4.0. Hunter drops the
`duration` column and derives dates from row order. The dataset is not stored in this repository.

Not used: Bohanec et al.'s B2B sales set (no licence stated, and its link serves a placeholder),
IBM Watson Sales Win Loss (no licence found, and the original link no longer works), and Maven CRM
Sales Opportunities (left out of this build; the planted leak in part 1 stands in for its leakage
test).
