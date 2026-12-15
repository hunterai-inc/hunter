# Estimated chances

Hunter can give an **estimated chance** for each open deal (of being won) and for each person
emailed from Hunter (of replying interested). Every estimate comes from your own history and
carries the counts behind it. Every estimate is checked by replaying that history month by
month. It is an estimate, not a forecast.

Claude does this with two tools, `hunter_predict` and `hunter_backtest`, when you ask a question
such as "which of my open deals have the best chance?", "who in my outreach is most likely to say
yes?" or "how good are these estimates?". The tools are listed in [Tools](tools.md#estimate).

## What it answers, and what it does not

| It answers | It does not answer |
|---|---|
| The chance an open deal is won | When a deal closes, or how much it brings in |
| The chance a person emailed from Hunter replies interested | Whether they book a meeting |
| How these estimates would have done on your past deals | Which field made one deal's estimate high or low |

A field that moves an estimate is not a cause. Hunter never says a deal's chance is high because
of a field, and never says a deal will close.

## Decided, open and left out

- **A deal** is decided when it is won or lost. Its date is the close date. A decided deal with
  no close date counts as decided before today; as of a past day it is left out, because Hunter
  cannot tell whether it was decided by then. A deal with no create date can be estimated today,
  but the replay cannot place it in time, and as of a past day it is left out.
- **A person emailed from Hunter** is decided yes when their reply is sorted interested, and
  decided no when it is sorted not now or no, when they opt out, or when there is no answer 14
  days after the last email sent to them, the same wait outreach uses before it counts a person
  as not replying. A reply sorted out of office, or seen only in the Gmail thread, is no answer:
  once the 14 days close, it is a no, the same way the GTM plan counts it. An opt-out at any
  point is a no, even after an interested reply. A reply not sorted yet keeps the answer open.
  Someone whose address bounced was never reached and is left out. People synced from Sellbird
  without send dates are not used.
- **Queued follow-ups are not visible.** Hunter's estimates read only emails already sent, so a
  person can be counted as no 14 days after their last sent email while a follow-up still waits
  in the queue. The GTM plan, which reads the queue, waits for it.

The decided counts shown are the deals or people every tier is fitted on, and the plain sentence
of a result with no estimate says how many were left out and why.

## What it uses

- **For deals:** each deal and account field the guard below lets through, such as lead source,
  industry and country; amount and company-size bands; other numbers cut into four bands; the
  system the deal came from, named as patterns name it (another tool's sequences as
  `<tool> (sequences)`, inbound leads as `inbound`); whether each fact type was present in the conversations read so
  far; and, for the model only, days open and conversations in the last 30 days. Only whether a
  fact type is present is used, not its value.
- **For people emailed:** the company's industry and size band, the angle of the first email, how
  the person was found, and the company's fit when the first email was sent. Seniority and
  department are not used: the brain keeps no record of the person beyond the outreach log.

A value seen on fewer than five decided deals is pooled into `other`, and a field with more than
30 values is skipped.

## Three tiers

Hunter picks the highest tier your counts allow, and always says which one it used.

| Tier | What it is | When it can be used |
|---|---|---|
| Not enough data | Counts, and no estimate | Fewer than 20 decided |
| T0, base rate | Your overall rate, with a 90% interval | 20 or more decided |
| T1, segment rate | The rate of comparable deals, pulled toward your overall rate | 20 or more decided, at least 10 of the rarer outcome, and a field that would have predicted your past outcomes better than the overall rate |
| T2, model | A ridge logistic regression on several fields at once | 100 or more decided and at least 25 of the rarer outcome |

In plain words:

- **T0** is your overall rate, nudged half a deal toward 50%, with the range of rates that fit
  your counts (a Jeffreys interval).
- **T1** pulls each segment's rate toward your overall rate. A small segment is pulled hard; a
  large one keeps close to its own counts. How hard depends on how much your segments differ
  beyond chance (empirical Bayes, by the method of moments). Hunter tries one field at a time,
  such as industry or lead source, and keeps the one that would have predicted your past deals
  best, one deal left out at a time. A segment with fewer than five decided deals gets no rate
  of its own: a deal in it, or with no value for that field, gets your overall rate, and says so.
- **T2** weighs several fields at once and holds each weight close to zero unless your data
  pushes it away. The strength of that hold is chosen by how well it would have predicted the
  most recently decided quarter of the deals it trains on. It uses at most one column for every
  ten of the rarer outcome, never more than 20, and the 2,000 most recently decided deals. Its
  interval is approximate.

T1 and T2 answers also show the comparable segment and your overall rate, so all three can be
compared.

## Only what was known at the time

Every value has a date: the date of the conversation it was read from, the time of an outreach
event, or the deal's create date. A value counts for an estimate made on a day only if it is dated
before that day. Fields exported from a CRM have no date: Hunter treats them as known from the day
the deal opened, and every result that uses one says so (`record_snapshot`).

A guard leaves out fields that give the answer away, and lists each with its reason:

1. A field that names the outcome, such as the stage, the close date or a lost reason, and any
   field whose name says probability, forecast, weighted or projected, which a CRM works out from
   the stage, closedwon or closedlost, as in HubSpot's date a deal entered that stage, or
   lifecycle, which a CRM moves to customer when a deal is won. Hunter keeps only a deal's
   final stage, so the stage restates the outcome. So does a field with any of the values
   customer, client, former customer, churned, won, lost, closed won or closed lost (in any
   case), such as an account's type, which a CRM sets when a deal is won.
2. A field filled in on at least five deals decided by today and on no deal open today, as a
   field filled in at close would be. This looks at today's record even when you ask about a past
   day, because a deal decided since then already carries the fields filled in at its close.
3. A field filled in only on won deals, or only on lost ones (at least three).
4. Any value dated on or after the day of the estimate.
5. The number of people on a deal. It has no date and grows as a deal goes on, so it is never
   used.

## The replay

Hunter pretends it is the first day of each past month, trains only on what was decided before
then, estimates the deals that were open that month, and scores itself against what happened. It
replays at most the last 24 months, starting from the first month with 20 decided before it. For
each tier it reports:

- the **Brier score**, the mean squared gap between estimate and outcome (lower is better);
- the **log loss**, which punishes confident misses hard;
- the **Brier skill** against your overall rate: above 0 is better, 0 the same, below 0 worse;
- a 90% interval for each, from 1,000 resamples of your deals;
- a verdict: better than your overall rate, not clearly better, or worse;
- a calibration table of up to ten rows, equal estimates always in the same row, only when the
  scored deals include at least 200 of each outcome, and otherwise the reason it is absent.

The first call of either tool on new data runs the replay and stores it in Hunter's log as a
`backtest` event, with counts and scores only. Later calls reuse it until your data changes or the
day changes.

## The labels

| Label | Meaning |
|---|---|
| `insufficient data` | Fewer than 20 decided. Counts, and no estimate |
| `base rate` | Your overall rate |
| `estimate` | A segment rate or model whose replay was not clearly better than your overall rate, or had too few resolved deals to check |
| `backtested` | A segment rate or model whose replay was better than your overall rate: the lower end of its Brier skill interval is above 0 |

A tier that did clearly worse than your overall rate in the replay is not used. Hunter drops to
the tier below and says why.

## How to read an estimate

> Oakridge Dental: estimated chance about 55% (90% interval 39% to 69%). Comparable deals: 14 won
> of 24 decided dental clinic deals. Label: estimate.

- The number is shown in steps of five points, "under 5%" and "over 95%" at the ends. The raw
  value, to three decimals, is in the result.
- The interval matters more than the number. Two deals at 50% and 60% with wide intervals are not
  clearly different.
- The label says whether the replay backed the tier.
- With dozens of deals, most answers are your overall rate, or "not clearly better than your
  overall rate". At that size, that is the honest answer.

## What it cannot tell you

- **Fields filled in during a deal**, on open deals too, pass every guard rule. They make the
  replay look better than live estimates, because past months are scored with today's final
  values, which were not known then. The replay cannot see this, and no field is named. Each
  result lists the undated fields it used.
- **The amount is the value at close.** Hunter keeps one amount per deal, so a decided deal's
  amount band is its final amount, not what it was while the deal was open.
- **Fact types gather over a deal's life.** For segment rates, a decided deal's fact types are
  taken as of its close, and an open deal's as of today.
- **A segment rate's interval is a little too narrow**, because it treats the fitted pull toward
  your overall rate as exact.
- **`backtested` can happen by chance.** The label needs the lower end of a 90% interval above 0,
  a one-sided 95% bound, so about 1 in 20 histories with no real signal could still be labelled
  `backtested`. The label is worked out again each day, so it can change from one day to the
  next.
- **The calibration table counts predictions, not deals.** A deal scored in several months can
  appear in more than one of its rows.
- **Equal estimates share one calibration row.** The rows hold about a tenth of the predictions
  each, but a run of equal estimates is never split, so the overall rate and segment rates, which
  give few distinct estimates, can have fewer than ten rows.
- **The guard leaves out some ordinary fields.** Its name rule also catches names such as
  `forecasting_tool_used`, and its value rule a field such as a previous vendor's status with
  the value churned, which do not restate the outcome. Each one is listed in `excluded`.
- **History drifts.** If your market or offer changed, old deals are a poor guide, and the replay
  sees that only after it has happened.
- **Reply estimates need volume.** At a 3% reply rate, 1,000 emails give about 30 replies. Until
  20 people have a decided answer, Hunter says "Not enough data".

A pattern and an estimate are different things: see [Patterns and statistics](patterns-and-statistics.md).
How the method was graded: [Benchmark](benchmark.md#prediction).
