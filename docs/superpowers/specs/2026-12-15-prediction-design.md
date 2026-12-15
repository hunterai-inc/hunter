# Sub-project 3: prediction, checked against the company's own history — design

**Date:** 2026-12-15
**Status:** draft for the owner's review
**Project:** the third sub-project of the Revenue Engine. It adds one brain module,
`src/hunter/predict.py`, two brain tools, a benchmark in `bench/predict/` and the docs that
go with them. It is one spec, one plan and one build.
**Evidence:** [docs/research/2026-12-15-prediction-evidence.md](../../research/2026-12-15-prediction-evidence.md),
called "the evidence" below. This design follows its §4 recommendation, with the owner's
rulings in §3 where the two differ.

## 1. Why

Hunter can already say why a company wins: which values separate won deals from lost ones,
with counts and labels. It cannot yet say what that means for the deals in front of the owner
today. The owner asks "which of my open deals are worth my time?" and "who in my outreach is
most likely to say yes?". Today Claude can only point at patterns.

This sub-project lets Hunter give an **estimated chance** for each open deal and each
outreach prospect. Every estimate comes from the company's own history and carries the
counts behind it. Every estimate is checked by replaying that history month by month: Hunter
pretends it is an earlier date, estimates the deals that were open then, and scores itself
against what happened.

The evidence's biggest caveat holds here. Most companies Hunter serves have dozens of decided
deals, not thousands. At that size the honest answer is usually the company's overall rate
with an interval, or "not enough data". So this sub-project is judged first on how reliably
it says "not enough data" and "no better than your overall rate", and only then on accuracy.

## 2. What "done" means

- `src/hunter/predict.py` exists, in pure Python, with no new runtime dependency. It works on
  Python 3.11 and 3.12, as CI runs today.
- Two new brain tools, `hunter_predict` and `hunter_backtest`, are listed in
  `tests/test_mcp.py`, which then holds twenty-three names.
- On the demo company, `hunter_predict` returns an estimated chance for each open deal, with
  its interval, tier, label, comparable segment and counts. Its `excluded` list names
  `closed_lost_reason`.
- On the owner's own workspace, the owner asks both questions in chat and gets an answer.
  Nothing from the owner's workspace is committed.
- The test suite in §11 passes, with no network. One test walks every string either tool
  returns and finds no "will".
- `bench/predict/run.py` has been run by hand. `bench/predict/RESULTS.md` is committed and
  holds numbers only.
- On the 2,000-deal synthetic set from the benchmark (§12), `hunter_backtest` finishes in
  under 60 seconds on the owner's Mac. A second call on unchanged data returns the stored result at once.
- The docs in §13 say what prediction does and does not do. The website moves prediction out
  of "Coming next" only after `RESULTS.md` is committed (§14).

## 3. Rulings

The owner made these rulings. Each one names what it costs if it turns out wrong.

| # | Ruling | Cost if wrong |
|---|---|---|
| R1 | **Where it lives.** A new brain module, `src/hunter/predict.py`, in pure Python with no new dependency. The evidence (§2) found that current numpy (2.5.5), scipy (1.18.1) and scikit-learn (1.10.0) need Python 3.12 or newer. | About 400 lines of maths written and tested by hand: the incomplete beta function, a Cholesky solve and the IRLS loop. A bug there gives wrong numbers that look right. The known-answer tests in §11 are the guard. If a library is needed later, the cost is dropping Python 3.11 or pinning old releases. |
| R2 | **What it predicts.** (a) The chance an open deal is won. (b) The chance an outreach prospect replies "interested", from the outreach events in the same store, when they exist. | If owners mostly want "when" or "how much", this answers the wrong question. Time-to-close and money-weighted forecasts are out of scope (§15). Reply prediction rarely has enough data (evidence §3: about 30 replies per 1,000 sends at a 3% rate), so (b) mostly says "not enough data" for months. |
| R3 | **Three tiers, chosen automatically and always reported.** T0 is the base rate with a Jeffreys interval. T1 is empirical-Bayes Beta-binomial shrinkage per segment, where segments are categorical deal fields, the source, and whether a fact type is present. T2 is ridge logistic regression by IRLS, used only with at least 100 decided outcomes and at least 25 of the rarer class. Under 20 decided outcomes, Hunter says "not enough data". | Thresholds set too low show noise as signal. Set too high, they hide real differences for longer. Both are measured in the benchmark's synthetic part (§12), which reports how often each tier is chosen at each size, and how often a tier shows skill on data with none. |
| R4 | **As-of features only.** A feature counts only if it was known before the prediction date. A leakage guard excludes fields recorded at or after close. Each feature records its timestamp source. | Fields exported as a snapshot have no date. Hunter assumes they were known when the deal opened, and says so on each one. A field filled in late, during the deal, can still leak. The backtest catches some of this (§7.6); the rest is a known limit (§16). |
| R5 | **The backtest.** Rolling-origin and monthly, on the company's own history. Brier score, log loss and the Brier skill score against the base rate, each with a bootstrap interval. A calibration table only with at least 200 of each class (Van Calster et al. 2019, evidence §3); otherwise the result says why it is absent. | With dozens of deals, the backtest's own intervals are wide, so most results read "not clearly better than your overall rate". That is the honest answer, but it can disappoint. Leaving out AUC and the calibration slope (§15) means a weak ranking can hide behind a good Brier score; the result reports both Brier and log loss to limit this. |
| R6 | **The output.** A probability with its interval, the tier, the comparable segment and its counts, and the backtest summary. Never "will close" or "will reply": always "estimated chance", always labelled. Every number traces to stored counts. | An owner can still read 70% as a promise. The words, the label and the interval are the only guard. A test bans "will" from every output (§11). |
| R7 | **MCP tools.** Two brain tools: `hunter_predict` (deals or prospects by id, or all open ones) and `hunter_backtest`. Update `docs/tools.md` and the skill that covers the brain, `skills/hunter-analyze`. | Two more tools for Claude to choose between. The tool list is a contract, so a later rename touches the test, the docs and the skill. |
| R8 | **The benchmark.** `bench/predict/` uses UCI Bank Marketing (CC BY 4.0, 45,211 rows, `duration` dropped as leakage), downloaded on demand with a pinned checksum, never committed, credited in the bench README. It uses Maven CRM Sales Opportunities (public domain) for as-of and time-ordered tests. Committed results are numbers only. Bohanec and IBM Win Loss are excluded: no license, or the download link no longer works. | Neither dataset is a real B2B pipeline. Bank Marketing is real outbound phone calls; Maven is a fictitious company. The numbers show the method works on data shaped like Hunter's. They do not show how well it does on the owner's deals. The docs say this in the same paragraph as the numbers. |
| R9 | **The marketing gate.** Prediction moves from "Coming next" into the Intelligence layer only once the benchmark results are committed, and the copy then quotes the measured numbers. Until then nothing claims prediction. | The feature ships in the code before the website mentions it, so for a while it is undersold. That is the intended cost. |

### How the rulings are applied

These choices fill gaps the rulings leave. None changes a ruling.

- **The "not enough data" label.** The result's label is `insufficient data`, the word AGENTS.md
  rule 7 already uses. The sentence shown says "Not enough data".
- **T1 also needs at least 10 of the rarer outcome**, as the evidence recommends (§4). With 20
  decided and 3 won, segment rates mean little.
- **Counts choose the tier; the backtest chooses the label.** The highest tier the counts
  allow is used. Its label is `backtested` when the lower end of its Brier skill interval is
  above 0, and `estimate` when the interval includes 0 or the backtest has too few resolved
  predictions to score. When the upper end is below 0, so the tier did clearly worse than the
  base rate, Hunter drops to the tier below and says why. T0's label is `base rate`.
- **T1 uses one segment field at a time**: the one that would have predicted past outcomes
  best, one deal left out at a time (§8.3). If no field beats the base rate, every estimate is
  T0.
- **Empirical Bayes uses the method of moments**, as ruled. The evidence suggested maximum
  likelihood. Moments are closed-form and can be checked by hand.
- **Intervals are 90%**, as in the evidence.
- **A prospect counts as "no"** once 21 days have passed since the first email, and 14 since
  the last, with no reply (§7.2). The evidence's 14-day rule is measured from the last email,
  and O1's follow-ups go on days 3 and 7.
- **The backtest result is stored** as an event, so `hunter_predict` can show it without
  running it again, and every figure has a stored source (§7.7).
- **The benchmark adds a third, synthetic part** with known true probabilities, which the
  evidence calls the main check. It needs no download.

## 4. Rules

**Kept, and binding on this sub-project:**

- No model and no network in `src/hunter`. `predict.py` reads the local workspace only.
- Counting is code. Every number Claude gives comes from `predict.py`, `analyze` or `query`.
- The event log is append-only. `predict.py` adds events and never changes one.
- Company data stays out of Git. Tests and the synthetic benchmark use invented data on
  `.example` domains. The downloaded datasets live outside the checkout and are never
  committed.
- Say what was measured. A segment under five decided outcomes gets no rate of its own. No
  output uses "will", "proven", "drives" or "because" about a field. A field that moves an
  estimate is not a cause.
- No terminal for users. Skills and tool results never tell a person to run a command.
- No "production ready", "enterprise grade" or "early". No claim that another product lacks a
  feature.

**Changed by this sub-project:**

- AGENTS.md rule 1 says only `outreach/` touches the network. It gains one exception:
  `bench/predict/data.py` downloads two public datasets when a developer runs the benchmark by
  hand. Tests and CI never download.

## 5. How the parts fit

### Files

| File | What it holds |
|---|---|
| `src/hunter/predict.py` (new) | Units and as-of features, the leakage guard, the three tiers, the backtest, the two tool functions, and the maths helpers in §8 |
| `src/hunter/mcp_server.py` | Two new tools and one more sentence in the server's instructions |
| `tests/test_predict.py` (new) | The tests in §11 |
| `tests/test_mcp.py` | Twenty-three tool names; one call to each new tool |
| `bench/predict/` (new) | `README.md`, `data.py`, `synthetic.py`, `run.py`, `RESULTS.md` (§12) |

`predict.py` reuses `analyze` for the goal words, `size_band`, `amount_band`, `OUTCOME_LIKE`,
`DEAL_SKIP`, `MIN_N` and `MAX_VALUES`, and `facts.read_ids` for which conversations have been
read. It does not change them. It reuses `checks.fit` to rebuild a prospect's fit at send time.

### Two layers inside `predict.py`

1. **From the store to units.** `units(con, kind, as_of)` turns deals or outreach prospects
   into plain `Unit` records. This is the only part that reads SQL.
2. **From units to estimates.** `estimate(train, targets, at)` and `backtest_units(units,
   mode, as_of)` take units and return results. They never touch the store. The benchmark
   builds units from CSV files and calls this layer directly.

A `Unit` holds:

| Field | Meaning |
|---|---|
| `id`, `name` | The deal's object id, or the prospect's id; a name to show |
| `start` | When it opened: a deal's create date, or a prospect's first send. May be missing for a deal |
| `decided_at` | When the outcome became known. Missing while open |
| `outcome` | 1 (won, or replied interested), 0 (lost, or not interested), or none while open |
| `features` | A list of `Feature(name, value, known_at, known_from)` |

`known_from` is the timestamp source, one of:

| `known_from` | Where the date comes from |
|---|---|
| `conversation_date` | The date of the conversation a fact was read from |
| `event_time` | The time of an event in Hunter's log, such as an outreach send |
| `create_date` | The deal's create date, for days open |
| `record_snapshot` | No date. A field of the deal or account as exported. Hunter assumes it was known when the unit opened, and every result that uses one says so |

A feature is used at time `t` only if its `known_at` is before `t`, compared as calendar days
in UTC. A `record_snapshot` feature counts as known from `start`.

### The flow of one `hunter_predict` call

1. Build units as of the given date (today by default).
2. Apply the leakage guard (§7.4) and list what it excluded.
3. Count decided outcomes. Pick the highest tier the counts allow (§7.5).
4. Find the stored backtest for this exact data (§7.7). If there is none, run it and store it.
5. Set each tier's label from the backtest. Drop a tier that did clearly worse.
6. Estimate each requested open unit with the chosen tier. Return each estimate with its
   counts, features and backtest summary.

`hunter_backtest` runs steps 1, 2 and 4, and returns the full backtest.

## 6. What the owner does in chat

An invented company, Fernhill Software (`fernhill.example`), sells booking software to
clinics. In June 2027 it has 74 decided deals (23 won, 51 lost) and 19 open ones, and has
sent outreach from Hunter for six weeks. Claude's words follow the skill (§13). Numbers are
from the tools.

1. **"Which of my open deals have the best chance?"** Claude calls `hunter_predict` with kind
   `deal`. Hunter finds T1 allowed (74 decided, 23 of the rarer outcome) and picks the segment
   field `industry`, which beat the base rate on past deals. Claude answers:

   > Here is the estimated chance of being won for your 19 open deals. These are estimates
   > from your own history, not forecasts.
   >
   > - **Oakridge Dental** (dental clinics): estimated chance about 55% (90% interval 39% to
   >   69%). Comparable deals: 14 won of 24 decided dental clinic deals. Hunter pulls that
   >   toward your overall rate because 24 deals is a small group.
   > - **Birchway Physio** (physiotherapy): about 25% (11% to 39%). Comparable deals: 4 won
   >   of 19.
   > - **Halden Vets**: no industry is recorded, so Hunter gives your overall rate: about 30%
   >   (23% to 40%), from 23 won of 74 decided.
   >
   > Label: estimate. Hunter replayed your last 9 months: segment estimates were not clearly
   > better than your overall rate (Brier skill 0.04, 90% interval −0.06 to 0.13). Treat the
   > gaps between deals as rough.

   Halden Vets shows a **T0** estimate inside a T1 answer. When no field beats the base rate,
   or with 20 to 99 decided and fewer than 10 of the rarer outcome, every deal gets T0 with
   the label `base rate`.

2. **"Who in my outreach is most likely to say yes?"** Claude calls `hunter_predict` with kind
   `prospect`. Hunter has 9 decided prospects (2 interested, 7 not) and 31 still waiting.

   > Not enough data yet. 9 people have a decided answer: 2 replied interested and 7 did not.
   > 31 more were emailed less than 21 days ago, so their answer is still open. Hunter needs
   > 20 decided before it gives an estimated chance. Until then, `hunter_find_patterns` with
   > the goal `replied` shows the counts.

3. **"How good are these estimates?"** Claude calls `hunter_backtest`. It reports, for each
   tier that could run, the months replayed, how many deals were scored and resolved, the
   Brier score, the log loss and the Brier skill, each with its interval. The calibration
   table is absent, and the result says why: "A calibration table needs 200 won and 200 lost
   among the scored deals. This history has 11 won and 30 lost."

4. **Nine months later**, in March 2028, Fernhill has 162 decided deals (51 won, 111 lost).
   T2 is allowed. The same question gets:

   > - **Northgate Clinics**: estimated chance about 60% (approximate 90% interval 44% to
   >   75%). Model: ridge logistic regression on 3 fields (days open, whether a competitor
   >   was named, and source), fitted on 162 decided deals. Industry was left out: it needs
   >   4 columns, and with 51 won the cap is 5. Comparable deals: 31 won of 52 decided dental
   >   clinic deals. Your overall rate is about 30% (26% to 38%).
   >
   > Label: backtested. Over 18 months replayed, 131 resolved deals: the model's Brier skill
   > against your overall rate was 0.11 (90% interval 0.03 to 0.18). No calibration table:
   > the scored deals hold 38 won and 93 lost, short of 200 each.

Claude never says a deal "will close" or a person "will reply", and never says a field is why
a deal is won. The skill tells Claude to give the label and the interval in the same sentence
as the estimate.

## 7. How it works

### 7.1 Deals

- **Units.** Every deal whose `outcome` is `won`, `lost` or `open`. Sellbird people with the
  outcome `none` are not deals, as in `analyze`.
- **Outcome.** 1 for won, 0 for lost. `decided_at` is `close_date`.
- **Start.** `create_date`. A deal without one can still be estimated today, but the backtest
  cannot place it in time and counts it as undated.
- **A decided deal with no close date** counts as decided before today. When `as_of` is in the
  past, it is left out of training, because Hunter cannot tell whether it was decided by then.

### 7.2 Prospects

From the outreach events in the brain's log, when they exist:

- **Units.** Each prospect with at least one `outreach_sent` event. `start` is the first send.
- **Yes.** A `reply_sorted` event with sort `interested`. `decided_at` is the time of the
  `outreach_reply` it sorted.
- **No.** A reply sorted `not now` or `no`, at the reply's time. An `outreach_opt_out`, at its
  time. Or no reply by the later of 21 days after the first send and 14 days after the last.
- **Still open.** A reply sorted `out of office`, or a reply not yet sorted, or a reply found
  only in the Gmail thread (which cannot be sorted). The result counts each kind.
- **Left out.** Prospects with an `outreach_bounce`: they were never reached.

Sellbird history synced by `hunter_connect_sellbird` has no send dates in the brain, so it is
not used here.

### 7.3 Features

**For deals**, as of time `t`:

| Feature | Kind | `known_from` |
|---|---|---|
| Each deal field not excluded by `DEAL_SKIP` or the guard, such as lead source | category | `record_snapshot` |
| Each account field, as `analyze` uses them, such as industry and country | category | `record_snapshot` |
| Amount band and company-size band, as `analyze` cuts them | category | `record_snapshot` |
| Other numeric fields, cut into four bands at the training data's quartiles | category | `record_snapshot` |
| The source: the system the deal was imported from (`source_record.source`, such as hubspot or sellbird) | category | `record_snapshot` |
| For each fact type: present, absent, or unknown | category | `conversation_date` |
| Days open: `t` minus the create date (T2 only) | number | `create_date` |
| Conversations dated in the 30 days before `t` (T2 only) | number | `conversation_date` |

A fact type is **present** if a conversation dated before `t` holds a fact of that type that
is not rejected. It is **absent** if the deal has a read conversation dated before `t` and none
holds that type. Otherwise it is **unknown**, the same rule `analyze` uses for "where the field
is known". Only the presence of a fact type is used, not its value.

**For prospects**, as of the first send:

| Feature | Kind | `known_from` |
|---|---|---|
| The account's industry and company-size band | category | `record_snapshot` |
| The person's seniority and department | category | `record_snapshot` |
| The angle of the first email (`outreach_draft`) | category | `event_time` |
| The source: how the person was found (`person_found`'s `source`) | category | `event_time` |
| Fit at send time: `checks.fit` with the check set approved before the send and the answers stored before it. If the company was checked again after the send, its earlier answers may be gone, so the value is unknown | category | `event_time` |

**Common rules.** A category value seen on fewer than 5 decided units is pooled into `other`. A
field with more than 30 values after pooling is skipped, as in `analyze`. A missing value is
its own value, `unknown`.

### 7.4 The leakage guard

A field is excluded, and listed in the result's `excluded` with its reason, when:

1. **It names the outcome.** `outcome`, `stage`, `close_date`, `replied`, `meeting`, the closed
   flags, and any name that `analyze.OUTCOME_LIKE` matches, such as `closed_lost_reason`.
   Stage is excluded because Hunter keeps only the final stage of a decided deal, not its
   history.
2. **It is recorded only on decided units.** Present on at least 5 decided units and on no open
   unit. A field filled in only at close looks like this, such as Maven's `close_value`. If
   there are no open units, this check cannot run, and the result says so.
3. **It is recorded for one outcome only.** Present on at least 3 decided units, all won or
   all lost, the `one_sided` rule in `analyze`.
4. **It is stamped at or after the as-of time.** Facts from conversations dated on or after
   `t`, and events at or after `t`, are left out of that row. This is per value, not per field.
5. **It has no date and can only grow.** The count of `deal_contact` links has no date, and
   a deal gathers people as it goes on (evidence §3, the Gong Labs note). It is not built as a
   feature at all.

### 7.5 Choosing the tier

Counts are of decided units in the training set. "Minority" is the rarer of yes and no.

| Decided | Minority | Tier allowed |
|---|---|---|
| under 20 | any | none: `insufficient data`, counts only |
| 20 or more | under 10 | T0 |
| 20 or more | 10 or more | T1, if a segment field beats the base rate (§8.3); else T0 |
| 100 or more | 25 or more | T2 |

Per unit:

- **T2** gives every open unit an estimate.
- **T1** gives a unit its segment's estimate. If the unit's value in the chosen field is
  unknown, or its pooled `other` segment has under 5 decided units, that unit gets T0, and its
  `why_this_tier` says so.
- **T0** gives every unit the base rate.

T2 and T1 results also carry the comparable segment from T1 and the base rate from T0, so the
owner can see all three.

### 7.6 The backtest

**Origins.** The first day of each month. The first origin is the first month start with at
least 20 decided units before it. The last is the latest month start on or before `as_of`.
At most the 24 latest origins are used.

**At each origin `t`:**

1. Train on units decided before `t`, with features as of their training rows (below).
2. Choose the tier allowed by those counts, and also fit every lower tier.
3. Score every unit that was live during the month `[t, next origin)`:
   - **Deals** are live while open: from `start` up to `decided_at`. A deal is scored at
     `max(start, t)`, with features as of that time.
   - **Prospects** are scored once, at their first send, by the model of the latest origin
     before it.
4. Units still open at `as_of` are counted as unresolved, not scored and not dropped.

**Training rows.** A decided deal is seen at more than one age, as it would have been scored:
at `start` and at each month start between `start` and `decided_at`. Hunter keeps the latest 3
of these. Each row weighs `1/r`, where `r` is the deal's number of rows, so every deal counts
once. A prospect has one row, at its first send. T0 and T1 count decided units, not rows. For
T1, a decided deal's fact-type values are taken as of its close date: only conversations
dated before it count.

**Scoring weights.** A deal scored at `s` origins gives each of those predictions weight
`1/s`, so every deal counts once in the metrics.

**What it reports**, for each tier on the predictions where that tier could run:

- Brier score, log loss, and Brier skill against T0 at the same origins (§8.5);
- a 90% bootstrap interval for each, resampling units (§8.6);
- the verdict: "better than your overall rate" when the Brier skill interval is above 0, "not
  clearly better" when it includes 0, and "worse" when it is below 0;
- the calibration table, or the reason it is absent (§8.7);
- per origin: the training counts, the tier allowed, and the units scored;
- the counts of undated, unresolved and left-out units.

Under 20 resolved predictions, a tier is not scored, and the result says "too few resolved
predictions to check".

**Why the backtest is the last guard.** Test rows are always built as of the origin, from
values dated before it. A leak the guard missed can make a training fit look good, but it
cannot make the replayed estimates better than the data allows. A leak shows up as a tier that
fails its backtest.

### 7.7 Storing the backtest

A run stores one `backtest` event: the kind, `as_of`, the origins, the per-tier metrics and
intervals, the per-origin counts, and a fingerprint. The fingerprint is a SHA-256 of the
method version (a constant in `predict.py`), the origins, and every unit's id, outcome, start,
decided date and dated feature values. `hunter_predict` reuses the latest `backtest` event
with the same fingerprint, and runs a new one when the data has changed. The event holds
counts and metrics only, never names or quotes.

### 7.8 Limits on size

- T2 fits on at most the 2,000 most recently decided units.
- T2 uses at most `minority ÷ 10` columns (evidence §4), and never more than 20.
- The backtest uses at most 24 origins.

## 8. The maths

All arithmetic is plain Python: `math.lgamma`, `math.log`, `math.exp`, lists and a seeded
`random.Random`. Every function below is tested against values worked out by hand (§11).

### 8.1 The base rate (T0): Jeffreys

With `k` yes out of `n` decided, the estimate comes from a Beta(½, ½) prior updated by the
counts:

```
posterior    Beta(k + 1/2, n − k + 1/2)
estimate     (k + 1/2) / (n + 1)
interval     [Q(0.05), Q(0.95)] of that posterior
             lower end is 0 when k = 0; upper end is 1 when k = n
```

`Q` is the quantile of the Beta distribution. Hunter finds it by bisection on the regularised
incomplete beta function `I_x(a, b)`, to within 1e-10. `I_x(a, b)` is computed with the
continued fraction (modified Lentz), using `I_x(a, b) = 1 − I_{1−x}(b, a)` when
`x > (a + 1) / (a + b + 2)`.

In plain words: the overall rate, nudged half a deal toward 50%, with the range of rates that
fit the counts.

### 8.2 Segment rates (T1): empirical Bayes by the method of moments

A segment field splits the decided units into `J` segments. Segment `j` has `k_j` yes of `n_j`.
`N = Σ n_j`, `K = Σ k_j`.

```
μ     = K / N                                   pooled rate
p̂_j   = k_j / n_j
S     = Σ n_j (p̂_j − μ)²                        spread of segment rates
ρ̂     = ( S / (μ(1 − μ)) − (J − 1) )  /  ( N − Σ n_j² / N − (J − 1) )
```

`ρ̂` is how much the segments differ beyond chance. If `ρ̂ ≤ 0`, they do not, and the field is
not used. Otherwise:

```
m     = max(1/ρ̂ − 1, 2)                         prior strength, in deals
α     = μ m
β     = (1 − μ) m
segment j:  posterior Beta(α + k_j, β + n_j − k_j)
            estimate (α + k_j) / (m + n_j), interval as in 8.1
```

In plain words: each segment's rate is pulled toward the overall rate. A small segment is
pulled hard. A large one keeps close to its own counts. `m` says how many deals' worth of pull
there is, and the floor of 2 keeps any segment from resting on its own counts alone. The
formula for `ρ̂` comes from setting `S` equal to its expected value under the Beta-binomial
model, `μ(1−μ)[(J−1) + (N − Σn_j²/N − (J−1))ρ]`. When `μ` is 0 or 1, T1 cannot run.

The interval treats `α` and `β` as known, so it is a little too narrow. §16 says so.

### 8.3 Choosing the segment field

For each candidate field with at least 2 segments of 5 or more decided units, Hunter fits
`α, β` and computes the leave-one-out log loss over the decided units:

```
unit i in segment j, with outcome y_i:
  T1 leave-one-out estimate   (α + k_j − y_i) / (m + n_j − 1)
  T0 leave-one-out estimate   (k − y_i + 1/2) / n
```

`α` and `β` stay at their full-data values. A unit whose value is unknown gets the T0 estimate
under both. The field with the lowest log loss wins, if it is lower than T0's. If none is, T1
is not used. For a fact type, only units where it is known enter the fit.

### 8.4 The model (T2): ridge logistic regression by IRLS

**Columns.** Each category becomes 0/1 columns, one per value except the most common. A
number becomes `log(1 + x)`, plus a 0/1 column when it is unknown. Every column is
standardised with the training rows' weighted mean and standard deviation. An intercept
column of 1s is added and is not penalised.

**Which columns.** Fields are ranked by how much they beat T0 in §8.3, using each unit's latest
training row. A number is cut into four quartile bands for the ranking only. Fields join in
rank order while the column count stays within the cap in §7.8. A field that would pass the cap
is skipped, and the next one is tried.

**The fit.** With rows `x_i`, outcomes `y_i`, row weights `w_i` and penalty `λ`, Hunter
maximises

```
ℓ(b) = Σ w_i [ y_i log p_i + (1 − y_i) log(1 − p_i) ] − (λ/2) Σ_{j≥1} b_j²
p_i  = 1 / (1 + exp(−x_i·b))
```

by Newton's method, which for this model is IRLS:

```
g  = Xᵀ (w ∘ (y − p)) − λ P b              gradient
H  = Xᵀ diag(w_i p_i (1 − p_i)) X + λ P    curvature
b ← b + H⁻¹ g                               solved by Cholesky
```

`P` is the identity with a 0 for the intercept. Start from `b = 0`, with the intercept at the
log odds of the weighted base rate. Stop when every step is under 1e-8, or after 50 steps. If
a step lowers `ℓ`, halve it, up to 20 times. If the fit does not settle, or the Cholesky solve
fails, T2 is not used and the result says so.

**The penalty.** `λ` is chosen from {0.3, 1, 3, 10, 30, 100}. Hunter fits on the first 75%
of the training units by decided date and scores log loss on the latest 25%, then refits on
all of them with the best `λ`. Each fit starts from the previous `λ`'s answer.

**The interval** is approximate. With `η = x·b` and `v = xᵀ H⁻¹ x`:

```
interval = [ 1/(1 + exp(−(η − 1.645√v))),  1/(1 + exp(−(η + 1.645√v))) ]
```

The result calls it "approximate 90% interval".

In plain words: the model weighs several fields at once and holds each weight close to zero
unless the data pushes it away. The penalty is chosen by how well it would have predicted the
most recent quarter of the history.

### 8.5 Scores

With predictions `p_i`, outcomes `y_i` and weights `w_i`:

```
Brier      B = Σ w_i (p_i − y_i)² / Σ w_i
log loss   L = − Σ w_i [ y_i log p_i + (1 − y_i) log(1 − p_i) ] / Σ w_i
             with p_i clipped to [1e-6, 1 − 1e-6]
skill      BSS = 1 − B_tier / B_T0
             B_T0 from T0's predictions for the same rows at the same origins
```

Brier is the mean squared gap between the estimate and what happened: lower is better, and 0
is perfect. Log loss punishes confident misses hard. Brier skill above 0 means better than the
overall rate; 0 means the same; below 0 means worse. If `B_T0` is 0, skill is not scored.

### 8.6 Bootstrap intervals

1,000 resamples of units, with replacement, from `random.Random(20261215)`, so the same data
always gives the same answer. Every prediction of a unit moves with it. Each resample
recomputes the weighted scores. The interval is the 5th to 95th percentile.

### 8.7 The calibration table

Shown only when the resolved scored units include at least 200 yes and 200 no (Van Calster et
al. 2019). The predictions are split into 10 groups of equal weight by estimated chance. Each
row gives the group's mean estimate, its observed rate, and its counts of units, yes and no.
Otherwise the result gives the reason with the counts it has.

### 8.8 Showing a number

The estimate is shown in steps of 5 points, as the evidence recommends: "about 55%". Under 5%
it reads "under 5%", and over 95% "over 95%". The interval is shown in whole percents. The raw
values, to three decimals, are in the result next to the words.

## 9. What each result carries

A `hunter_predict` result, trimmed to one deal:

```json
{
  "kind": "deal",
  "as_of": "2027-06-14",
  "question": "estimated chance of being won",
  "decided": {"yes": 23, "no": 51, "total": 74, "yes_word": "won", "no_word": "lost"},
  "open": 19,
  "tier_allowed": "T1",
  "base_rate": {"estimate": 0.313, "interval": [0.229, 0.404], "yes": 23, "of": 74,
                "shown": "about 30% (90% interval 23% to 40%)"},
  "segment_field": {"dimension": "industry", "alpha": 1.615, "beta": 3.370,
                    "segments": 4, "decided": 71, "yes": 23},
  "estimates": [{
    "id": 412, "name": "Oakridge Dental",
    "estimate": 0.539, "interval": [0.387, 0.687],
    "shown": "estimated chance about 55% (90% interval 39% to 69%)",
    "tier": "T1", "tier_name": "segment rate", "label": "estimate",
    "segment": {"dimension": "industry", "value": "dental clinics", "yes": 14, "of": 24},
    "why_this_tier": "T1: industry predicted past deals better than the overall rate.",
    "features": [{"name": "industry", "value": "dental clinics", "known_from": "record_snapshot"}]
  }],
  "backtest": {"origins": 9, "scored_units": 49, "resolved": 41, "unresolved": 8,
               "tiers": {"T1": {"brier": 0.201, "log_loss": 0.589, "skill": 0.04,
                                "skill_interval": [-0.06, 0.13],
                                "verdict": "not clearly better than your overall rate"}},
               "calibration": {"shown": false,
                               "reason": "A calibration table needs 200 won and 200 lost among the scored deals. This history has 11 won and 30 lost."},
               "stored_as_event": 2291},
  "excluded": [{"dimension": "closed_lost_reason", "reason": "it restates whether the deal was won or lost"}],
  "snapshot_note": "Fields marked record_snapshot have no date. Hunter treats them as known when the deal opened.",
  "words": "An estimated chance from this company's own history. It is not a forecast."
}
```

Every figure traces to stored counts: the base rate to the decided deals, the segment to its
deals, `α` and `β` to the segment counts, the backtest to its stored event. A `hunter_get` on
any deal shows the record each feature came from.

A `hunter_backtest` result carries the full `backtest` block for every tier, the per-origin
rows, and the calibration table or its reason.

**The tools:**

```
hunter_predict(kind: str = "deal", ids: list[str] | None = None, as_of: str = "",
               limit: int = 50, offset: int = 0) -> dict
hunter_backtest(kind: str = "deal", as_of: str = "") -> dict
```

- `kind` is `deal` or `prospect`.
- `ids` are deal object ids written as text (as `hunter_get` shows them) or prospect ids (as
  the outreach tools show them). Empty means every open one.
- `as_of` is a past date, `YYYY-MM-DD`, to see what Hunter would have estimated then. Empty
  means today.
- All open units are sorted by estimate, highest first, then by id, and returned a page at a
  time.

The server's instructions gain one sentence: "Give an estimated chance with its interval, tier
and label in the same sentence; never say a deal will close or a person will reply."

## 10. Error handling

Every failure is one plain sentence, through the existing `plain_errors` wrapper.

| Situation | What happens |
|---|---|
| `kind` is not `deal` or `prospect` | "kind must be deal or prospect." |
| `as_of` is not a date, or is after today | "as_of must be a past date written YYYY-MM-DD." |
| An id that does not exist | "No deal has id 42." or "No prospect has id p-17." |
| An id that is already decided | Returned with its outcome and no estimate: "Already decided: won on 2027-05-02." |
| No deals at all | `insufficient data` with "No deals are loaded." and the next step from `hunter_status` |
| No outreach sent from Hunter yet | `insufficient data` with "No outreach has been sent from Hunter yet, so there is nothing to estimate from." |
| No open units | The counts and the backtest, and "No open deals to estimate." |
| No open units for guard rule 2 | The guard runs rules 1, 3, 4 and 5, and the result says rule 2 could not run |
| All decided units have one outcome | T0 with its interval; T1 and T2 cannot run, and the result says why |
| The IRLS fit does not settle, or Cholesky fails | T2 is not used; T1 or T0 is shown with "The model fit did not settle." |
| Too few resolved predictions to score a tier | That tier's label is `estimate`, with "too few resolved predictions to check" |
| No create dates at all | Estimates as of today still run; the backtest reports "No deal has a create date, so the history cannot be replayed." |

No path raises on ordinary data. A tier that cannot run falls back to the tier below, and the
result says which and why.

## 11. Testing

All tests except the tool list are in `tests/test_predict.py`. They use a temporary `HUNTER_HOME` and invented data on
`.example` domains, and make no network call.

**Known answers, worked out by hand:**

- `I_x(1, 1) = x`; `I_x(a, 1) = x^a`; `I_x(1, b) = 1 − (1 − x)^b`;
  `I_x(½, ½) = (2/π) arcsin √x`; `I_x(3/2, 1/2) = (2/π)(arcsin √x − √(x(1−x)))`, from the
  recurrence `I_x(a+1, b) = I_x(a, b) − x^a (1−x)^b / (a B(a, b))`. At `x = 0.3`, the last is
  0.0772743.
- Symmetry: `I_x(a, b) = 1 − I_{1−x}(b, a)` on a grid.
- Beta(½, ½) quantiles: `Q(q) = sin²(πq/2)`, so `Q(0.05) = 0.0061558` and `Q(0.95) = 0.9938442`.
- Jeffreys estimate: 23 of 74 gives 23.5/75 = 0.31333. The interval ends are 0 when `k = 0`
  and 1 when `k = n`.
- Method of moments: segments (10, 2), (10, 5), (10, 8) give `μ = 0.5`, `S = 1.8`,
  `ρ̂ = 13/45`, `m = 32/13`, `α = β = 16/13`, and the first segment's estimate is exactly 7/27.
- Two segments with the same rate give `ρ̂ ≤ 0`, so the field is not used.
- IRLS, intercept only: 3 of 10 gives `b₀ = log(3/7) = −0.847298`, for any `λ`.
- IRLS, one 0/1 column, `λ = 1e-9`: 6 of 10 against 3 of 10 gives a slope of
  `log(3.5) = 1.252763` on the unstandardised scale.
- IRLS, any `λ`: the gradient at the answer is under 1e-8.
- Scores: estimates (0.8, 0.3, 0.6) against outcomes (1, 0, 0) give Brier 0.163333 and log loss
  0.498703. Against a constant 1/3, Brier is 2/9 and skill is 0.265.
- The bootstrap gives the same interval twice in a row.

**Leakage:**

- `closed_lost_reason` on the demo company is excluded by rule 1.
- A field filled only on decided deals (`final_value`) is excluded by rule 2.
- A field filled only on lost deals is excluded by rule 3.
- A fact from a conversation dated on the close date is not in that deal's T1 values.
- A conversation dated after `as_of` changes no estimate made as of that date.
- `stage` is never a feature, whatever its values.
- A planted leak: adding a field equal to the outcome, filled only at close, leaves every
  estimate and the backtest unchanged.
- Rebuilding units as of a past date and as of today, on a store where nothing new happened in
  between, gives the same features.

**Thresholds:**

- 19 decided gives `insufficient data`; 20 gives T0.
- 30 decided with 9 of the rarer outcome gives T0; with 10 it allows T1.
- 99 decided with 30 of the rarer outcome does not allow T2; 100 with 24 does not; 100 with
  25 does.
- A calibration table with 199 yes and 200 no is absent with its reason; with 200 and 200 it
  is shown.
- Under 20 resolved predictions, a tier is not scored.
- A segment of 4 decided units is pooled into `other`.
- The column cap is `minority ÷ 10`, and never more than 20.

**The backtest on synthetic data with a known signal:**

- A generator in the test file builds deals over 24 months with a true chance
  `σ(−1 + 1.2·[industry = logistics] + 0.8·[competitor named])`. With 600 decided deals, T1
  picks `industry`, T2's Brier skill interval is above 0, and its label is `backtested`.
- The same generator with no signal, on 10 fixed seeds: no run is labelled `backtested`.
- Prospect units built from outreach events: the 21- and 14-day rules, opt-outs, bounces, and
  out-of-office replies each land where §7.2 says.
- A second `hunter_predict` on unchanged data reuses the stored `backtest` event; after a new
  deal is imported, it stores a new one.
- No `backtest` event holds a name, an email address or a quote.

**Words:**

- A test calls both tools on every fixture above, including the error cases, walks every
  string in the results, and fails if any matches `\bwill\b`, "going to close" or "going to
  reply", case ignored.
- Every estimate, at any tier, carries a `label` and a `shown` string that starts "estimated
  chance". A result with no estimate carries the label `insufficient data`.

**The tools:** `tests/test_mcp.py` lists twenty-three names and calls each new tool once
against the demo over stdio.

## 12. The benchmark: `bench/predict/`

Run by hand, not in CI. `--quick` runs the synthetic part only, with no download.

```
uv run python bench/predict/run.py            # all three parts
uv run python bench/predict/run.py --quick    # synthetic only
```

| File | What it does |
|---|---|
| `README.md` | What each part measures, the licenses, and the attribution below |
| `data.py` | Downloads a dataset once into a cache outside the checkout (`HUNTER_BENCH_CACHE`, default `~/.cache/hunter-bench`), checks its SHA-256 against a pinned value, and stops with a plain message on any mismatch |
| `synthetic.py` | The generator with known true chances |
| `run.py` | Builds units, runs the backtest, prints JSON |
| `RESULTS.md` | The printed numbers, the command and the date. Numbers only: no rows, names or values from any dataset |

The plan's first bench task downloads each file once by hand, records its URL and SHA-256 as
constants in `data.py`, and commits those constants.

**Part 1, synthetic, with known truth.** Invented deals on `.example` domains, two worlds: one
with a planted signal (industry, a fact type, days open) and one with none. Sizes of 15, 30,
60, 120, 300 and 600 decided deals, 20 seeds each, and one run of 2,000 decided deals timed
for the 60-second check in §2. It reports, per size: how often each tier
was chosen; how often the answer was `insufficient data`; the mean absolute gap between
Hunter's estimate and the true chance; and the Brier skill with its interval. In the world with
no signal it reports how many runs were labelled `backtested`. That last figure is the false
alarm rate, and the main number for R3.

**Part 2, UCI Bank Marketing.** CC BY 4.0. The 45,211-row file (`bank-full.csv`), real
outbound phone calls from May 2008 to November 2010. Used as prospects: each call is one unit,
estimated at the time of the call.

- `duration` is dropped: it is the length of the call, known only afterwards (evidence §1).
- `day` and `month` give each row its date. The file has no year: the year rises by one each
  time the month goes backwards in row order.
- Categories: `job`, `marital`, `education`, `default`, `housing`, `loan`, `contact`,
  `poutcome`. Numbers cut into quartile bands: `age`, `balance`, `campaign`, `pdays`,
  `previous`.
- Sizes of 100, 200, 400 and 1,000 decided units, 20 random subsets each kept in date order,
  then the whole file once. It reports the tier chosen, Brier, log loss and Brier skill with
  intervals, and the calibration table for the whole file.

Attribution, in the bench README: Moro, S., Rita, P., and Cortez, P. (2014). *Bank
Marketing* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5K306.
Licensed under CC BY 4.0. Hunter drops the `duration` column and derives dates from row order.

**Part 3, Maven CRM Sales Opportunities.** Public domain, a fictitious company, about 8,800
opportunities with engage and close dates. Used as deals, with monthly origins.

- `deal_stage` Won and Lost are decided; Engaging is open; Prospecting has no engage date and
  counts as undated.
- Features: sales agent, product, the account's sector, revenue band, employee band and office
  location, and the team's manager and regional office.
- **The leakage test.** `close_value` is filled only on closed deals. The run checks that guard
  rule 2 excludes it, then runs once more with that one field allowed, and reports both Brier
  skills. The gap shows how far a leak inflates a score.

It reports the same figures as part 2, per origin as well as overall, and the run time.

**Excluded:** Bohanec et al. (no license stated, and the CSV link serves a placeholder) and IBM
Watson Sales Win Loss (no license found, and the original link no longer works), as the
evidence found (§1).

`AGENTS.md` gains: "If you touched `predict`, run `uv run python bench/predict/run.py --quick`
and report the numbers as printed."

## 13. Docs that change

- `docs/prediction.md` (new): what the two tools answer and what they do not; the three tiers
  and their thresholds; as-of features and the guard; the backtest; the formulas in §8 in plain
  words; the labels; how to read an estimate; and what it cannot tell you.
- `docs/tools.md`: a new group, "Estimate", with both tools, their parameters and returns; the
  count becomes twenty-three; the standing instructions gain the new sentence.
- `README.md`: the tools table; a line in "What Hunter will and will not claim" (estimated
  chances, never "will close"); the documentation table links `docs/prediction.md`. "Not
  built yet" loses its prediction line, and a prediction paragraph quotes the numbers from
  `bench/predict/RESULTS.md` as printed, in the same change as or after the commit of
  `RESULTS.md`.
- `skills/hunter-analyze/SKILL.md`: when the owner asks about chances, call `hunter_predict`;
  for "how good is it", `hunter_backtest`; give the estimate, interval, tier and label in one
  sentence; name the comparable segment and its counts; say "not enough data" plainly; never
  say "will"; never call a field a cause.
- `docs/patterns-and-statistics.md`: one paragraph linking to `docs/prediction.md`, saying a
  pattern and an estimate are different things.
- `docs/benchmark.md`: a "Prediction" section with the results as printed, and the caveat that
  neither dataset is a real B2B pipeline.
- `docs/privacy-and-data.md`: the brain still makes no network call; the benchmark's download
  is for developers only and fetches two public datasets; the `backtest` event holds counts
  only.
- `docs/how-it-works.md`: `predict` in the module list.
- `docs/roadmap.md`: prediction moves to built; time-to-close and the rest of §15 are listed as
  not built.
- `docs/known-issues.md`: snapshot fields; T1's fact-type values for decided deals taken as of
  close; T1's interval a little too narrow; reply estimates need volume.
- `AGENTS.md`: `predict` in the module list; `bench/predict` in the layout; twenty-three tool
  names; the rule 1 exception in §4; the bench line in §12.
- `CHANGELOG.md`: the new module, tools and benchmark.

## 14. The marketing gate

Until `bench/predict/RESULTS.md` is committed, no README line, doc or website copy says Hunter
predicts anything.

After it is committed, and with the owner's go-ahead to push the website:

- The website (separate repository, `index.html`) removes "Predictions: Checked against your
  own history" from "Coming next", and its count of items there drops from four to three.
- Layer 2, "Intelligence", adds prediction to its line, quoting only numbers from
  `RESULTS.md` as printed, and naming the dataset each comes from.
- No copy says "will close", "accurate" without a number, or that another product lacks
  prediction.

## 15. Not in scope

- When a deal closes (time-to-close), and money-weighted or quarterly revenue forecasts.
- Stage history, and the stage-rate baseline the evidence suggests. Hunter keeps only the
  current stage.
- Fact values as features (which competitor, which objection). Only whether a fact type is
  present.
- The number of people on a deal, until links carry a date.
- AUC, and the calibration intercept and slope.
- Platt or isotonic recalibration, Venn-Abers and conformal intervals.
- Saying which field made one deal's estimate high or low.
- Scoring the estimates shown in chat against later outcomes, beyond the backtest.
- Meetings as an outcome, and reply estimates from Sellbird history without send dates.
- Using estimates to order outreach or change the next batch (outreach O2).
- Writing estimates to a CRM. Hunter writes nothing to a CRM.
- A dashboard.

## 16. Risks

- **Most companies sit at T0 or T1.** With dozens of deals, the backtest's intervals are wider
  than any gain a model could show (evidence, "Biggest caveat"). The product then mostly says
  "your overall rate, with an interval". That is correct, and it may read as thin.
- **Snapshot fields can leak.** A CRM field filled in during the deal, and on open deals too,
  passes every guard rule. The backtest shows its effect only as a tier that fails, not as a
  named field. Each result lists the snapshot fields it used, so Claude can say which ones are
  undated.
- **Fact types gather over a deal's life.** For T1, a decided deal's fact-type values are taken
  as of its close, while an open deal's are taken as of today. Long, lost deals hold more facts,
  so a fact type can look worse than it is. T2's training rows at several ages reduce this.
  The backtest measures the result.
- **T1's interval is a little too narrow**, because it treats the fitted `α` and `β` as exact.
- **History drifts.** A market or offer that changed makes old deals a poor guide. The backtest
  sees drift only after it has happened.
- **Pure Python is slow.** The caps in §7.8 keep the backtest near a minute on 2,000 deals.
  Larger histories use their most recent 2,000 decided units for T2. The bench prints run
  times.
- **The benchmarks are stand-ins.** Bank calls are not B2B email, and Maven is invented. The
  docs say so next to every number.
- **Dataset links move.** A changed file fails its checksum and the bench stops. Nothing falls
  back to an unchecked file.
- **The words.** An owner may still read an estimate as a promise. The label, the interval and
  the ban on "will" are the guards. The skill tells Claude to lead with them.
