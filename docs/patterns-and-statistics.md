# Patterns and statistics

All of Hunter's arithmetic is code in `src/hunter/analyze.py`. No model is involved. This
page says exactly what is compared, how each label is given, and what the result cannot
tell you.

## Goals

A goal names the outcome being explained. Only deals where that outcome is decided are
compared.

| Goal | Counts as yes | Counts as no | Needs |
|---|---|---|---|
| `won` (the default) | the deal was won | the deal was lost | closed deals |
| `meeting` | booked a meeting | replied without booking | outreach results, such as Sellbird's |
| `replied` | replied | was contacted and did not reply | outreach results, such as Sellbird's |

Open deals are not counted for `won`. They are reported as a separate number.

In every result the field `won` counts the deals where the goal happened and `lost` counts
the deals where it did not. The fields `positive` and `negative` give the words to use, such
as "replied" and "did not reply".

## What can be compared

A dimension is anything a deal can be grouped by:

- every property on the deal, including columns Hunter did not recognise, except its name,
  stage, outcome, amount, dates and the reply and meeting flags;
- the deal's amount band: under 10k, 10k-50k, 50k-100k, 100k+;
- every property on the deal's account, except its name, domain, employee count and
  revenue;
- the account's size band, from its employee count: 1-10, 11-50, 51-200, 201-1000, 1001+;
- the products the deal is for, from a product column (the dimension `product`);
- every fact type, where a deal can hold several values at once.

If a deal and its account both have a property with the same name, the deal's is used.

## Which text counts

Buyer evidence is conversations, Slack threads and feedback. That list is fixed in the code,
not in `ontology.toml`, so a file you edit cannot change it.

- Product docs never count. A fact that reaches one by any path is left out of every count.
- A Slack thread counts against a deal only when its channel names that deal. A thread linked
  only to a company is not in won-vs-lost patterns.
- Feedback never reaches won-vs-lost patterns. It comes from customers, nearly all of them won
  deals, so every feature request would look like it "wins more" by construction. Feedback facts
  show on the company, and in the tallies under "not a deal".

## One comparison

For one value of one dimension, say industry = logistics, Hunter fills a two-by-two table.

| | Won | Lost |
|---|---|---|
| Deals with the value | a | b |
| Other deals where the field is known | c | d |

"Where the field is known" matters. A deal with no industry recorded is left out, not
counted as "not logistics".

For a fact type the rule is different, because a missing objection is not a missing field.
The other deals are those whose conversations have been read, plus any that already hold a
fact of that type. A deal with no conversation read is left out. That is why reading the
calls changes the counts.

Hunter then runs Fisher's exact test, two-sided, on the table. It gives a p-value: how often
a split at least this uneven would turn up by chance if the value made no difference.

## Correcting for many comparisons

Hunter tests every value of every dimension in one go. With dozens of comparisons, a few
will look uneven by chance alone. So Hunter adjusts all the p-values together with the
Benjamini-Hochberg method, which controls the share of flagged results expected to be false.
The adjusted figure is returned as `q_value`.

## The four labels

| Label | When it is given |
|---|---|
| `strong` | The adjusted value is below 0.05 |
| `preliminary` | The unadjusted p-value is below 0.05, and the adjusted one is not |
| `no clear difference` | Neither |
| `insufficient data` | The value appears in fewer than five decided deals. It is not tested and gets no rate |

Results labelled `no clear difference` are counted and not listed. `hunter_find_patterns`
returns how many there were. The threshold of five can be raised with its `min_deals`
parameter, never lowered: a smaller number is read as five.

`hunter_win_loss`, which counts by one dimension without testing, uses two labels: `counted`
for a group with at least five decided deals, and `insufficient data` for a smaller group,
which gets its counts and no rate.

## What each pattern carries

```json
{
  "dimension": "objection",
  "value": "implementation complexity",
  "won": 3, "lost": 47, "n": 50, "win_rate": 0.06,
  "rest_won": 36, "rest_lost": 40, "rest_win_rate": 0.474,
  "p_value": 0.0, "q_value": 1.2e-05,
  "direction": "wins less",
  "label": "strong",
  "deals": ["..."]
}
```

This is what Hunter returns for the first pattern in the invented demo company, the one at
the top of the [report screenshot](screenshots/report.png). Both values are rounded to six
decimal places, which is why this p-value shows as 0.0.

- `win_rate` is `won / (won + lost)`.
- `direction` is "wins more" or "wins less" for the goal `won`, and "more often" or "less
  often" for the others.
- `deals` lists up to 25 deal names, so Claude can open one and show its quotes.

Hunter also turns a pattern into a sentence with both denominators. This is the form the
report prints, and the Sellbird brief uses the same counts:

```text
implementation complexity (objection) wins less: 3 of 50 won (6%), against 36 of 76 elsewhere (47%).
```

## What is set aside, and why

A result also lists what Hunter did not test.

| Field in the result | What it holds |
|---|---|
| `insufficient` | Values with fewer than five decided deals. The 40 largest are listed |
| `one_sided` | A field recorded for only one outcome, such as a lost reason, when at least three deals have it. It is tallied, not compared, because there is no other side |
| `skipped` | A dimension not compared, with its reason: more than 30 distinct values, such as a free-text field, or a column that restates whether the deal was won or lost, such as "Closed Reason", or a probability, forecast, weighted or projected field worked out from the stage, or a date of entering closed won or closed lost, or a lifecycle field that a CRM moves to customer at a win |

A value that every known deal has is not tested either, because there is nothing to compare
it with.

## How to read a result

- **A pattern is a difference in counts, not a cause.** "Logistics deals are won more
  often" does not say that being in logistics is why.
- **Fields that move together all show up.** If your logistics customers are also your
  large customers, both industry and size will be flagged. Hunter does not untangle them.
- **Deals are treated as independent.** Ten deals with one account count as ten. An
  account-level field, such as country, can be flagged strong on the strength of a few
  accounts with many deals. The [benchmark](benchmark.md) shows this happening.
- **Strong is not certain.** In the benchmark, 38 of 1450 comparisons on values with no
  planted effect were labelled strong.
- **A small sample limits everything.** With fewer than about 20 closed deals, most groups
  come back as insufficient data.
- **Someone emailed recently counts as "did not reply"** until they answer. An opt-out is
  not counted as a reply.

Hunter's output never uses words such as "proven" or "drives". Claude is told to give each
pattern's counts and label in the same sentence, and to say plainly when nothing passed.

## Patterns and estimated chances

A pattern says which values separate won deals from lost ones, in counts. An estimated chance
says what your history suggests for one open deal, with an interval, and is checked by replaying
that history. They are different things: a value can be a strong pattern and still move an
estimate very little, and neither says why. See [Estimated chances](prediction.md).
