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
