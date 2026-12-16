# Need ranking: rank found companies by evidence that they need the offer — design

**Date:** 2026-12-15
**Status:** built without a review gate, as the owner asked ("do whatever you need, without my
permission"). Every open question is settled as a ruling in §9, each with what it costs if wrong.
**Evidence:** `docs/research/2026-12-15-need-ranking-evidence.md`.

## 1. Why

On first use the owner said: Sellbird "will find dentists in the area, but cant find dentists who
need ai receptionists". Today Hunter finds companies, checks fit with 3–8 yes/no questions read off
each company's own site, and ranks by fit, nice-to-have checks met and matched win patterns
(`checks.rank`, sort key at `checks.py:473`). Nothing asks whether the company shows signs of
*needing* what the owner sells.

Public docs of Clay, Apollo, Common Room, Unify, Warmly and one more revenue platform (named in the
research note) all describe the same method: keep fit separate from need, define a few need
signals, collect evidence per account (cheapest source first), score with transparent points, put
accounts into tiers that map to an action, and show what drove each score with its source. No
independent study shows need signals beat fit; every number is a vendor claim. So Hunter ships need
ranking as a ranking with visible evidence and measures it on the owner's own replies. It never
claims that ranking raises replies.

## 2. What the owner sees

1. After the fit checks are saved, Claude drafts 3–8 **need signals** from the owner's own site and
   description: each is one observable sign, on a company's public website, that the company has
   the problem the offer solves. At least one is a **"need may already be met"** signal (they
   already have the thing). The owner sees them in a preview and saves them with a yes, or edits
   them on the dashboard's Setup page.
2. When Claude checks a company's fit, it answers the need signals from the same saved pages in
   the same pass: for each signal it gives a word-for-word quote and the page's URL, or says it
   was not seen.
3. Leads are ranked: companies that fit come first, and among them **Strong need evidence**, then
   **Some need evidence**, then **No need evidence found**, **Not checked enough**, and last
   **Need may already be met**. Each lead shows its quotes and links.
4. Drafts may quote the evidence ("your site says 'if we miss your call, please leave a
   message'"). A sign that was not seen is never mentioned in an email.
5. Optionally the owner sets the lowest tier that may be emailed (for example "only Strong or Some
   need evidence"). Email to companies below it is held, with the reason.
6. Once replies come in, Hunter shows the reply rate by tier and by signal, with its usual labels
   (strong, preliminary, no clear difference, insufficient data) and minimums.

Example for an AI receptionist offer to dentists: `hiring_front_desk` (3 points: a job ad for a
receptionist on the site), `voicemail_language` (3: "leave a message", "if we miss your call"),
`phone_only_booking` (2: "call us to schedule", no booking link quoted), `short_hours` (2: hours
quote ending by 17:00 or closed weekends), `answering_service` (met: "24/7 answering service"),
`online_scheduling` (met: "book online" quote).

## 3. The need set

A need set is versioned exactly like a check set: a `proposal` row with `kind='need_set'`,
`status='approved'`, payload `{signals, min_tier, offer}`; the newest one is active. It is saved only
through a new previewed action `save_needs` (`actions.preview` → owner yes → `actions.run`).

**Saving a need set does not pause cold email.** Unlike a check set (whose answers decide send or
hold), need answers only order leads, except when `min_tier` is above `any`: then saving holds email
to companies not yet checked against the new set, and the preview sentence says so.

Each signal:

| Field | Rule |
|---|---|
| `slug` | same regex as check slugs; unique in the set |
| `question` | 10–150 characters, ends with `?`, answerable from the company's own public site |
| `observable` | 10–200 characters: what text on the site counts as evidence |
| `polarity` | `need` or `met` |
| `points` | 1, 2 or 3 for `need` (1 weak context, 2 a condition that makes the need likely, 3 direct evidence of the problem); 0 for `met` |
| `why` | 10–200 characters: why this suggests the need (or that it is met), in the owner's words |

Set rules: 3–8 signals; at least one `need` signal; `min_tier` in `any`, `some`, `strong` (default
`any`). Code cannot tell whether a question asks about private data the site cannot show (numbers
of missed calls, revenue, staff counts). Claude is told that rule in the skill and the tool
description, and the owner reviews the preview.

## 4. Findings: four states, never merged

For each company and each signal of the active set, Hunter holds one finding:

| State | Meaning | How it is stored | Points |
|---|---|---|---|
| `evidenced` | a quote on a saved page supports the need | fact, predicate `need:<slug>`, value `evidenced`, with the quote and its page's source record | the signal's points |
| `met` | a quote says the need is already handled (a `met` signal found) | fact, predicate `need:<slug>`, value `met` | 0; moves the company to "need may already be met" |
| `not_found` | checked; not seen on the pages read | in the `need_checked` event, with the URLs of the pages read | 0; shown as "not seen on N pages", never "they don't have" |
| `not_checked` | no answer given, the site could not be read, or the signal was added after the check | nothing stored; the default | 0; counts against coverage |

A quote must pass the same word-for-word check as a fit answer (`facts.record_check`): it must
appear on a saved page of this company's own site, at the minimum length. A quote that fails is
refused and the signal stays `not_checked` with the reason in the event; it is never stored as
evidence. Answering `evidenced` for a `met` signal is stored as `met`; answering `met` for a
`need` signal is refused.

Recording: `hunter_record_checks` gains an optional `needs` list,
`[{slug, state: "evidenced"|"met"|"not_found", quote?, url?}]`. It clears the account's previous
`need:*` facts, records each finding, and logs one `need_checked` event `{account, need_set,
domain, results: {slug: {state, pages_read?|reason?}}}`. A call with only `needs` (no fit answers)
is allowed, so leads checked before the need set existed can be filled in.

Findings belong to a need set version. A finding for an older version, or for another domain, is
ignored (the company reads as `not_checked` for the current set), exactly as check answers are.

## 5. Score, tiers and order

For one company and the active set:

- `evidenced_count` = number of distinct `need` signals in state `evidenced`;
- `need_points` = sum of their points;
- `met` = any `met` finding;
- `coverage` = signals in a state other than `not_checked` ÷ all signals.

Tier, first match wins:

1. **Need may already be met** (`met`), when `met` is true.
2. **Strong need evidence** (`strong`): `evidenced_count ≥ 2` and at least one evidenced signal
   worth 3 points.
3. **Some need evidence** (`some`): `evidenced_count ≥ 1`.
4. **No need evidence found** (`none`): `coverage ≥ 0.5`.
5. **Not checked enough** (`unchecked`): otherwise.

With no active need set every company's tier is `unchecked` and the order is today's.

`checks.rank` sorts by: fit order (unchanged), then tier in the order strong, some, none,
unchecked, met, then `-evidenced_count`, `-need_points`, then today's `-nice_met`, `-patterns`,
name. Every lead row gains `need: {tier, label, evidenced_count, need_points, coverage, met}`.
`lead_detail` gains each signal with its state, quote, URL, points and why, or the pages read.

Words are fixed: "need evidence", never "will buy", "likely to buy", "hot" or a percentage. The
labels are `Strong need evidence`, `Some need evidence`, `No need evidence found`,
`Not checked enough`, `Need may already be met`.

## 6. Where it acts

- **Checking order.** `fit.next_company` returns a company when its fit answers are missing for
  the active check set *or* its need findings are missing for the active need set. It sends the
  active need signals beside the checks, so Claude answers both from the same pages in one pass.
  Saved pages under 30 days old are reused, so filling in needs for an already checked company
  reads nothing new.
- **Working order.** Wherever outreach chooses which fitted company to find a person for or draft
  for next, it goes in `checks.rank` order.
- **Send gate.** `checks.gate` adds one rule after fit: with `min_tier` = `some`, a fitted company
  in tier `none`, `unchecked` or `met` is held with the reason "Need evidence below the level you
  chose (<label>)"; with `strong`, anything but `strong` is held. With `any`, nothing changes.
- **Drafts.** `drafts.context` adds the company's `evidenced` quotes with their URLs as "need
  evidence", wrapped like other page text (untrusted). `met` quotes are shown to Claude as a
  caution, and `not_found` is never passed to the drafter.
- **Results.** `needs.results(con)` gives, for emailed companies with a decided outcome (the GTM
  loop's rule: replied interested = yes; no reply 14 days after the last email, or opted out =
  no), the reply rate by tier, and per signal for evidenced vs not evidenced. Each comparison uses
  `analyze`'s labels and `MIN_N`. `hunter_leads` returns it beside `results`.

## 7. Code placement

- `src/hunter/needs.py` (new, Apache, no network): `validate`, `save_set`, `active_set`,
  `record`, `findings`, `score`, `tier`, `results`. Pure reads and writes of the brain database.
- `src/hunter/checks.py`: rank key and row field, `lead_detail`, `gate`.
- `src/hunter/actions.py`: action `save_needs`.
- `src/hunter/mcp_server.py`: `hunter_record_checks` takes `needs`; `hunter_leads` returns need
  results. The brain keeps 23 tools.
- `outreach/hunter_outreach/fit.py`: `next_company` sends need signals and picks companies with
  missing need findings.
- `outreach/hunter_outreach/drafts.py`: need evidence in the context. Working order where outreach
  picks the next fitted company.
- Skills: `skills/hunter-hunt` (write need signals, answer them, read tiers) and
  `skills/hunter-outreach` (quote evidence, never absence).
- Docs: `docs/need-ranking.md` (new), `docs/tools.md`, README feature list, CHANGELOG.

## 8. Tests that pin it

- Validation: counts, polarity/points pairs, `min_tier`, slug clash, question shape.
- A quote not on a saved page of the company's own site is refused; the signal stays
  `not_checked` with the reason.
- `not_found` keeps the pages read and earns 0; it is never stored as a fact.
- `met` beats any number of evidenced signals; `strong` needs two signals and a 3-pointer.
- Order: fit first; within fits, strong before some before none before unchecked before met.
- A new need set makes old findings `not_checked` and does not pause email unless `min_tier` is
  above `any`.
- Gate with `min_tier = some` holds a fitted `none` company with the reason, sends a `some` one.
- `next_company` returns an already checked company whose need findings are missing, without
  reading its site again when pages are fresh.
- Drafts context carries evidenced quotes only.
- Results labels follow `analyze` (insufficient data below `MIN_N`).

## 9. Rulings

1. **Sources in v1 are the company's own saved pages only.** Job-board feeds (Greenhouse, Lever,
   Ashby), OpenStreetMap opening hours and schema.org data are usable and named in the research,
   but each is a new collector; the own site already carries careers pages, hours and contact
   text. Cost if wrong: some evidence is missed until those collectors are added.
2. **Reviews are out.** Yelp's and Google's terms forbid storing review text for this use. The
   owner can read reviews and tell Claude, which records an owner note on the lead, not a need
   finding. Cost if wrong: the strongest signal for some offers (complaints about missed calls)
   is not ranked automatically.
3. **No new tool.** Need answers ride on `hunter_record_checks`; the need set rides on
   `hunter_preview_action`. Cost if wrong: one tool does two jobs, and its description grows.
4. **Tiers before points, count before points.** A count of quoted signals cannot be inflated by
   generous point choices. Cost if wrong: an owner who weights one signal heavily sees it count
   less than they meant.
5. **"Need may already be met" ranks last among fits but is not held** unless `min_tier` says so.
   A company with an answering service may still switch. Cost if wrong: some wasted sends.
6. **The ranking-versus-fit-only experiment (Thompson arms) is not built now.** Results by tier and
   signal are shown instead. Cost if wrong: the owner cannot yet tell whether need ranking itself
   helps, only how each tier replies.
7. **Point weights are not learned yet.** The owner's points rank leads; per-signal results are
   shown beside them. Learning weights waits for enough outcomes. Cost if wrong: slower
   improvement.
