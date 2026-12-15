---
name: hunter-analyze
description: Answer questions about why a company wins and loses deals, from Hunter's local data. Use when the person asks why deals are lost or won, what their best customers have in common, which objections come up, or wants a win/loss report, or asks which open deals or people emailed have the best chance.
---

# Answer revenue questions from evidence

Every number you give must come from a Hunter tool. Do not count or estimate yourself.

1. Call `hunter_status`. If conversations are unread, say so: facts from them are missing
   from any answer. Offer to read them first.
2. For "why are we losing" or "what do winners have in common", call `hunter_find_patterns`.
   For "who replies" or "who books meetings", pass `goal` as `replied` or `meeting`. Those
   goals need outreach results, such as a connected Sellbird or another tool's imported
   export. In every result, `won` counts the deals where the goal happened; use the result's
   `positive` and `negative` words. Always say how many counted deals came from each source
   (`counted_by_source`), such as "from 1,124 people Instantly reached and 64 Hunter emailed".
   If the person wants one source only, pass `source`.
3. For a question about one field ("how do we do in healthcare?"), call `hunter_win_loss`
   with that dimension. Call it with no dimension to see which exist.
4. To show the evidence behind a pattern, call `hunter_get` on a deal from its `deals` list
   and quote the facts it returns, with the file each came from.
5. For anything the tools do not cover, use `hunter_sql` with one SELECT.
6. For a shareable version, call `hunter_report` and give the person the path.
7. If the person says a fact is wrong, or confirms one, call `hunter_review_fact` with its id
   (from `hunter_get`). A rejected fact is kept and never counted.
8. For "which of my open deals have the best chance?", call `hunter_predict`. For "who in my
   outreach is most likely to say yes?", call it with `kind` set to `prospect`. For "how good
   are these estimates?", call `hunter_backtest`.

How to report a pattern:

- Give the counts with their denominators: "9 of 31 logistics deals were won, against 61 of
  155 elsewhere."
- Give its label in the same sentence: strong, preliminary, or no clear difference.
- "Insufficient data" means fewer than five closed deals. Say that, and give no rate.
- A pattern is a difference in counts. Do not call it a cause. Offer it as something to
  check, and say what would check it.
- Fields under `one_sided` (such as a lost reason) are tallies, not comparisons.
- Slack threads linked only to a company, and all customer feedback, are not in won-vs-lost patterns: feedback comes from customers, so counting it would make every request look like it wins. Their facts show on each company with `hunter_get`, and in the report's tallies under "not a deal". Product docs never count.
- If nothing passed, say so plainly. Do not reach for a weaker claim to fill the gap.

How to report an estimated chance:

- Give the estimate, its interval, its tier and its label in one sentence, using the result's
  `shown` and `label`: "Oakridge Dental: estimated chance about 55% (90% interval 39% to 69%),
  segment rate, label estimate."
- Name the comparable segment and its counts: "14 won of 24 decided dental clinic deals."
- Say what the label means. `backtested`: replaying their history, this tier did better than
  their overall rate. `estimate`: it was not clearly better. `base rate`: their overall rate.
- If the label is `insufficient data`, say "Not enough data" plainly, give the counts, and give
  no number.
- Say "estimated chance". Never say a deal will close or a person will reply.
- A field that moves an estimate is not a cause. Never say a chance is high because of a field.
- If `snapshot_note` is present, say which fields have no date of their own.

End with what the data cannot tell them, drawn from the gaps in `hunter_status`.
