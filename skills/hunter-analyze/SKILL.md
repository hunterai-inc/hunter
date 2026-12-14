---
name: hunter-analyze
description: Answer questions about why a company wins and loses deals, from Hunter's local data. Use when the person asks why deals are lost or won, what their best customers have in common, which objections come up, or wants a win/loss report.
---

# Answer revenue questions from evidence

Every number you give must come from a Hunter tool. Do not count or estimate yourself.

1. Call `hunter_status`. If conversations are unread, say so: facts from them are missing
   from any answer. Offer to read them first.
2. For "why are we losing" or "what do winners have in common", call `hunter_find_patterns`.
   For "who replies" or "who books meetings", pass `goal` as `replied` or `meeting`. Those
   goals need outreach results, such as a connected Sellbird. In every result, `won` counts
   the deals where the goal happened; use the result's `positive` and `negative` words.
3. For a question about one field ("how do we do in healthcare?"), call `hunter_win_loss`
   with that dimension. Call it with no dimension to see which exist.
4. To show the evidence behind a pattern, call `hunter_get` on a deal from its `deals` list
   and quote the facts it returns, with the file each came from.
5. For anything the tools do not cover, use `hunter_sql` with one SELECT.
6. For a shareable version, call `hunter_report` and give the person the path.
7. If the person says a fact is wrong, or confirms one, call `hunter_review_fact` with its id
   (from `hunter_get`). A rejected fact is kept and never counted.

How to report a pattern:

- Give the counts with their denominators: "9 of 31 logistics deals were won, against 61 of
  155 elsewhere."
- Give its label in the same sentence: strong, preliminary, or no clear difference.
- "Insufficient data" means fewer than five closed deals. Say that, and give no rate.
- A pattern is a difference in counts. Do not call it a cause. Offer it as something to
  check, and say what would check it.
- Fields under `one_sided` (such as a lost reason) are tallies, not comparisons.
- If nothing passed, say so plainly. Do not reach for a weaker claim to fill the gap.

End with what the data cannot tell them, drawn from the gaps in `hunter_status`.
