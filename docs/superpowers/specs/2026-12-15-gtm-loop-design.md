# Outreach, part O2: the adaptive GTM loop, and Wikidata as a company source — design

**Date:** 2026-12-15
**Status:** draft for the owner's review
**Project:** O, Hunter's own outreach. This is sub-project 2, called O2 ("the learning loop") in
the [O1 spec](2026-12-14-outreach-o1-design.md). It adds one company source, Wikidata. O3
(drafted answers and booking) and O4 (more mailboxes) are unchanged and come later.
**Evidence:** [GTM loop evidence](../../research/2026-12-15-gtm-loop-evidence.md), cited below
as "research §n". The design follows its §5.

## 1. Why

O1 records everything outreach does: who was emailed, on which angle, from which source, and
what came back. Nothing feeds those counts into the next batch. The owner writes one target by
hand and keeps it until they change it. `report.measures` counts replies by angle and source,
but it counts an opt-out as a reply, and nobody acts on the numbers.

O2 closes the loop. Hunter keeps a written GTM plan: who to look for, what to say to them, and
how to split the next batch between two or three ways of doing it. After each batch, the counts
tilt the next split towards what is getting interested replies. Every change to the plan
itself is shown to the owner and approved in chat.

O2 also adds Wikidata, a free, CC0 list of companies with an official website, so the owner
can search beyond local map listings without paying a provider (research §2).

What O2 does not promise matters as much. At the owner's volumes, 20 to 200 first emails per
arm, the loop can steer the next batch and catch large failures. It cannot show that one plan
beats another. Telling a 3% reply rate from a 6% one needs about 750 sends per arm
(research §1). Every plan report says so.

## 2. What "done" means

All measured on the owner's pilot, on the owner's Mac, with real outreach.

- **Cold start works.** The owner goes from "make a plan" to an approved plan in one chat, from
  their website and a short description of who they sell to. Every pain and proof in it cites a
  quote that Hunter found word for word in its source (n of n, checked again by the trial tool).
- **The loop runs.** At least three batches go out under an approved plan. Each batch has a
  logged allocation, and running the allocation code again from its logged seed and counts gives
  the same shares (n of n).
- **Nothing changed silently.** The log shows **zero** emails sent on an arm that was not live
  when its batch was approved, or that was paused or retired before the email went. It shows
  **zero** batches whose arm split differs from the split its approved preview showed. O1's zeros still hold: no email sent that was not approved,
  differs from what was approved, or failed a send check.
- **Guardrails fire.** A test proves each guardrail pauses its arm. On the pilot, every pause is
  logged with its counts, and no email on a paused arm is sent after the pause.
- **Wikidata is used.** At least one real Wikidata search runs on the pilot. The trial records
  how many companies it found, how many had a readable site, and how many passed the fit checks.
- **Reports are honest.** `outreach_report` and the plan view count replied (opt-outs left out),
  opted out and interested separately, and show the caveat in §14.
- **Tests and docs.** Both test suites pass, with the new tests in §16. No test sends an email
  or reaches Wikidata. The docs in §17 are updated.

"Done" does not include a better reply rate. The pilot's volumes cannot show one (§1).

## 3. Decisions the owner made

| Question | Decision |
|---|---|
| Where does the first plan come from, with no won deals? | The owner's own website, plus a short description of who they sell to, written in chat. Once real wins and replies exist, they take over (§7.4). |
| Which new company source? | Wikidata only. UK Companies House, SEC EDGAR and imports from other tools are out of scope. |

## 4. Rules

**Kept, and binding on O2:**

- Nothing is sent without the owner's approval of that exact email. Batch approval and the six
  send checks in `sendcheck.py` are unchanged.
- Whenever Hunter is not sure, cold email waits. Nothing fails open. An error, a missing count
  or a timeout in the plan code stops the batch or holds the email, never sends it.
- The plan changes only through a preview the owner approved. Allocation is never changed
  silently: the split for a batch is shown in that batch's preview.
- Counting is code. Claude writes the plan's words. Every count, share, chance and label in it
  comes from code.
- No pain or proof without a quote that is in its source, checked with `facts.quote_problem`.
- The event log stays append-only. Every plan version, allocation and pause is a new event.
- Customer data stays out of Git: the owner's site text and description, plan quotes, company
  lists. Committed pilot results are counts only.
- Secrets stay outside the repository. Wikidata needs no key.
- `src/hunter` stays free of network and model. Wikidata is reached only from `outreach/`.
- The daily limit and ramp never grow because an arm is doing well.
- Labels stay `strong`, `preliminary`, `no clear difference` and `insufficient data`. No
  "proven", no "drives", no "winner" in output.
- No claim of "production ready" or "enterprise grade". No claim that another product lacks a
  feature.

**Changed by this project:**

- O1's "learning that changes the next batch (O2)" moves from not built to built.
- `report.measures` and `report.trial` stop counting an opt-out as a reply (report.py lines 110
  and 136). Reply rates already shown to the owner will read lower. The CHANGELOG says why.
- Once a plan is approved, `save_target` is refused with "change the plan instead". Without a
  plan, O1 works as it does today.

## 5. Rulings

Rulings made for this spec, each with what it costs if it turns out wrong.

| # | Ruling | Cost if wrong |
|---|---|---|
| 1 | **Where it lives.** The plan logic is in the outreach package: `outreach/hunter_outreach/plan.py` (records, validation, counts, the actions) and `allocate.py` beside it (pure allocation and guardrail maths, no I/O). Counts come from the brain's stores and event log. | If the Apache-2.0 brain later needs plans, the code moves. The events stay readable as they are, so no data is lost. |
| 2 | **The plan object.** A `gtm_plan` record, written only through a preview, with versions and the statuses proposed, approved and retired. Fields as in §7. | A plan cannot be edited in place. Every fix is a new version, so the history grows. That is intended. |
| 3 | **Every pain and proof cites evidence.** Either a stored fact id (a won-deal buyer quote), or a word-for-word quote from the owner's own site page or chat description. Those two are stored as source records and checked with the existing quote check. | An owner with a thin site and no wins may find little to quote. Claude asks for a fuller description; no plan is saved until each quote checks out. |
| 4 | **One change at a time.** Each plan version changes one dimension against its parent: segment or angle. | Learning is slower. A plan that is wrong in two ways takes two versions to fix. |
| 5 | **Allocation.** Thompson sampling with stdlib `random.betavariate`, a Beta(1,1) prior and a logged seed. Each live arm keeps a 20% floor. | The floor keeps sending up to 20% of each batch to a weaker arm. That costs some interested replies, in exchange for not starving an arm on a few unlucky counts. |
| 6 | **Reward.** A reply sorted "interested". A first email counts only after its reply window closes, 14 days after the person's last email. Emails still inside the window are left out. | Counts lag by about three weeks, so the first two or three batches of a plan are split evenly. |
| 7 | **Who approves what.** The batch preview shows each arm's share and counts, so approving the batch approves that allocation. Structural changes (adding or retiring an arm, changing a segment or angle) need a plan preview. | Shares move between batches without a plan preview. The owner sees each move only in the batch preview. |
| 8 | **Retirement.** Hunter proposes retiring an arm only after 100 or more counted first emails on it and a chance of being best under 5%. | A weak arm lives for several batches. The floor caps what that costs. |
| 9 | **Guardrails.** An arm pauses when opt-outs exceed 2% of 50 or more first emails, or bounces exceed 5% of 10 or more. The daily limit and ramp never grow because an arm is doing well. | A pause on bad luck costs one arm's unsent emails, which can be drafted again under another arm. |
| 10 | **Reporting.** Replied (opt-outs left out), opted out and interested are counted separately. Labels are reused. Every plan report carries the caveat in §14. | Reply rates shown in O1 drop when the fix lands. The CHANGELOG says so. |
| 11 | **Wikidata.** A free `wikidata` provider on find.py's menu, using SPARQL at query.wikidata.org, with the filters, User-Agent and limits in §10. Results go through the existing fit check. Its skew to larger, notable companies is stated in every preview. | Few small companies. The owner's own list and paid providers stay available. |
| 12 | **One `save_plan` action, not propose then approve.** The preview is the proposal: it shows the whole plan, and its id covers it. Running it approves. A separate `retire_plan` action stops planning. My call, because two previews would ask the owner to say yes twice to the same text, and a preview already binds what was shown to what is saved. | A proposal cannot wait for days; Claude previews it again (previews expire after 30 minutes). |
| 13 | **Two new read-or-save tools**, `outreach_plan` (the plan and each arm's counts) and `outreach_read_own_site` (reads the owner's site, saves their description). The tool count goes from 17 to 19. | Two more tools for Claude to choose between. The skill says when to use each. |
| 14 | **Honesty and marketing.** When O2 ships, the README and the website move "a GTM plan that adapts to your results" into the Execution layer, with the caveat. | If the pilot shows the loop changes little, the line must be reworded. The caveat already says it cannot rank plans, which limits what has to be taken back. |

**Calls made inside those rulings, so the plan has no open question:**

- **Later plan versions may hold one angle.** The brief asks for 2 or 3 angles. The first plan
  must have 2 or 3. A later version may have 1 to 3, because retiring an arm can leave one angle,
  and adding a new angle at the same time would break ruling 4.
- **Both outcomes wait for the window.** An "interested" reply inside the window is also left out
  until the window closes. Counting good news at once and bad news three weeks later would tilt
  every split towards the newest arm.
- **Bounces are left out of the Beta counts.** A bounced email reached nobody. Bounces count
  towards the bounce guardrail only. Opt-outs count as a failure and towards the opt-out
  guardrail.
- **The Wikidata query code sits in `wikidata.py`**, beside find.py. find.py lists the provider
  and dispatches to it, as ruling 11 says. This keeps find.py to one job.
- **A paused arm's unsent emails are cancelled**, first emails and follow-ups, through Sellbird's
  own outbox update. Send check 1 already holds anything not approved in the outreach records,
  so the six checks stay unchanged.
- **The offer and the sequence are not experiment dimensions.** Changing either starts a new plan
  with no parent, whose counts start fresh. Past plans stay in the reports.
- **Wins take over at five.** Once the brain holds buyer quotes from 5 or more won deals
  (`analyze.MIN_N`), every new angle's pain and proof must cite won-deal facts (§7.4).

## 6. How the parts fit

### Modules

- **`outreach/hunter_outreach/plan.py`** (new): plan validation, the `save_plan` and `retire_plan`
  actions, the counts per arm, the open allocation, arm assignment, the guardrail run and the
  plan view.
- **`outreach/hunter_outreach/allocate.py`** (new, pure): chance of being best, shares with the
  floor, slots per arm, the retirement test and the guardrail test. Standard library only. It
  takes counts and a seed and returns numbers. No database, clock or network.
- **`outreach/hunter_outreach/wikidata.py`** (new): label search, the count estimate and the
  company search against query.wikidata.org.
- **Changed:** `find.py` (the Wikidata provider; searches by segment), `drafts.py` (each draft
  carries its arm and cites the arm's evidence), `batch.py` (the preview shows and binds the
  split), `report.py` (the counting fix, counts by arm and plan), `sender.py` (runs the
  guardrails each cycle), `mcp_server.py` and `registry.py` (tools and actions), `target.py`
  (refused while a plan is approved).
- **Brain (`src/hunter`), one small change:** `checks.save_owner_text`, beside `save_page`. It
  stores the owner's own page text or description as a `source_record` with source `owner` and
  kind `owner_page` or `owner_description`. No network and no model, as before.

### Data flow

1. **Owner's material in.** `outreach_read_own_site` reads the owner's site with O1's polite
   website reader and saves each page, and the owner's description, as owner source records in
   the brain.
2. **What to plan from.** `outreach_find_options` returns, from code: won-deal buyer quotes with
   fact ids, win counts by industry, size and location, patterns for won, meeting and replied,
   the owner source records, the providers (Wikidata among the free ones), and the plan rules.
3. **Claude writes the plan.** In chat. `outreach_preview save_plan` validates it in code,
   checks every quote, adds the counts that justify it and a seed, and returns the preview.
4. **Owner approves.** `outreach_run` logs a `gtm_plan` event with status approved, and a
   `gtm_plan` event retiring the parent version.
5. **A batch opens.** The first batch step after an approved batch (a `find_companies` preview,
   a list import, or a draft context) opens an allocation. `plan.py` counts each live arm's
   closed outcomes from the event log. `allocate.py` turns them into shares and slots with the
   seed. A `gtm_allocation` event records all of it.
6. **Find.** Each search names a segment. Wikidata, OpenStreetMap, a paid provider or the
   owner's list fills it. Companies go into Sellbird's records as today, and a `gtm_found` event
   ties them to the segment.
7. **Fit and person.** Unchanged from O1.
8. **Draft.** `outreach_draft_context` assigns the company to an arm of its segment with slots
   left, and returns that arm's angle, pain and proof with their quotes. `outreach_save_drafts`
   refuses a draft that does not cite the arm's pain or proof.
9. **Approve.** The batch preview groups the emails by arm and shows the split. Its id covers the
   allocation and each email's arm. Approving it approves the split.
10. **Send.** The sender and its six checks are unchanged. Each cycle it also runs the arm
    guardrails after reading the inbox.
11. **Replies.** Sorted in chat as today. When a person's reply window closes, their first email
    enters their arm's counts, and the next allocation reads it.

## 7. The plan

### 7.1 Fields

A plan version is the payload of a `gtm_plan` event. Claude supplies the words. Code supplies
everything marked "code".

| Field | What it holds |
|---|---|
| `plan` | Lineage id, from code. A new lineage starts when the offer or sequence changes. |
| `version`, `parent` | Version number and the version it replaces, from code. |
| `status` | `approved` or `retired`. A proposed version lives in its pending preview (§7.3). |
| `preview_id` | The preview the owner approved. |
| `segments` | 1 to 3. Each has an id, a `source` (`wikidata`, `osm`, a configured paid provider, or `owner_list`), its filters, a size band and 1 to 5 job titles to email. |
| `check_set` | The active fit check set's id. Fit checks are saved as today with `save_checks`. |
| `offer` | 10 to 300 characters, as in `save_target`. |
| `angles` | 2 or 3 in the first plan; 1 to 3 after. Each has an id, a name of up to 120 characters (the draft's angle line), a `pain` and a `proof`. Each of those has its words and one piece of evidence (§7.2). |
| `sequence` | Steps 1 to 3, 60/50/30 words at most, days 0/3/7. Recorded from `drafts.py`, not chosen. |
| `arms` | Segment × angle pairs, each with an id and a status: `live`, `paused` or `retired`. At most 3 live. |
| `floor` | 0.20. Fixed. |
| `batch_size` | First emails per batch, 5 to 50. At least 5, so every live arm gets at least one. |
| `spend_cap` | Most a batch's searches may spend, 0 to 20 dollars (find.py's `MAX_SPEND`). |
| `reply_window_days` | 14. Fixed in O2, recorded so a later change shows. |
| `seed` | A random whole number from code, made when the preview is made. |
| `basis` | Code: the counts that justified the plan. Won deals, buyer quotes, the patterns cited with their labels, and for each arm carried from the parent, its counts at the time. |

Arms keep their counts across versions when neither their segment nor their angle changed.
Segment and angle ids are content hashes of their fields, so an edited segment is a new segment
and its arms start fresh.

### 7.2 Evidence

Every pain and proof names exactly one source:

- `{kind: fact, fact_id, quote}`: a buyer-quote fact on a won deal, by the same rule drafts use
  (`drafts._won_facts`). The quote must be in the fact's quote.
- `{kind: owner_page, source_id, quote}`: a saved page of the owner's own site.
- `{kind: owner_description, source_id, quote}`: the owner's description, as saved.

Each quote is checked with `facts.quote_problem` against its source text. A quote under
`facts.MIN_QUOTE` characters, or not found word for word, refuses the whole plan with the
reason. Replies steer the plan through the arm counts, not as quotes.

### 7.3 Versions and statuses

- **Proposed.** A pending `save_plan` preview. It expires after 30 minutes, like every preview.
  Hunter's own suggestions (retire an arm, an arm paused by a guardrail) are shown by
  `outreach_plan` and become a proposal only when Claude previews them.
- **Approved.** Running the preview logs the version with status approved. Only one version is
  approved at a time.
- **Retired.** Approving a new version logs a `gtm_plan` event retiring its parent. `retire_plan`
  retires the current version with no successor; outreach then works as in O1.
- The preview binds to the current approved version. If another version was approved after the
  preview was made, running it is refused: "The plan changed after this was shown."

### 7.4 Validation, in code

A plan is refused, with every reason listed, when:

- a field is missing, out of range, or over its limit;
- a quote fails §7.2;
- `check_set` is not the active check set;
- an arm names a segment or angle that is not in the plan, two arms are the same pair, more than
  3 are live, or a segment or angle is used by no live arm;
- a segment's source is a paid provider that has no key saved, or its filters fail §10;
- against its parent, both the segments and the angles changed (ruling 4). Batch size and spend
  cap may change with either;
- the offer or the sequence differs from the parent's. That is a new plan, previewed with no
  parent;
- the brain holds buyer quotes from 5 or more won deals and a new angle's pain or proof cites
  anything but a won-deal fact. Angles carried from the parent keep their evidence.

## 8. Allocation and counts

### 8.1 What is counted

For each live arm, from the event log and the outreach records:

- **sent**: people whose first email went out on this arm (`outreach_sent` step 1, joined to the
  draft's arm);
- **counted**: of those, people whose reply window has closed. The window closes 14 days after
  the last email sent to that person, once none of their emails is still approved and unsent.
  A reply that is not yet sorted keeps the person out of the counts until it is sorted;
- **interested**: counted people with a reply sorted interested. α = 1 + interested;
- **failures**: counted people with no interested reply, opt-outs included, bounces left out.
  β = 1 + failures;
- **opted out** and **bounced**: of all sent, window or not, for the guardrails.

### 8.2 Shares

`allocate.py` does this, and nothing else:

1. Make a `random.Random(seed)`. The seed is the plan's seed plus the number of allocations
   already logged for this version, so each allocation has its own logged seed.
2. Draw 10,000 rounds. In each, draw `betavariate(α, β)` for every live arm, in arm id order.
   An arm's **chance of being best** is the share of rounds its draw was highest.
3. With k live arms and floor f = 0.2, each arm's **share** is f + (1 − k·f) × its chance of
   being best. Shares sum to 1 and none is under 20%. With one live arm, its share is 1.
4. **Slots**: batch size × share, rounded down, then the remaining slots go to the largest
   remainders, ties to the lower arm id. Every live arm gets at least one slot.

The same inputs and seed give the same shares and slots on any machine. The allocation event
stores the inputs, the seed and the outputs, so anyone can run it again and compare.

### 8.3 The open allocation

- An allocation opens at the first batch step after the last approved batch: a `find_companies`
  preview, an `outreach_import_list` with a segment, or an `outreach_draft_context`. If one is
  open, it is reused, so the split does not move while a batch is being built.
- It closes when a batch preview under it is approved. A new plan version voids it.
- A paused or retired arm gets no slots. If every arm is paused, no allocation opens (§15).

### 8.4 Assigning a company to an arm

A company belongs to the segment it was found under (`gtm_found`). When Claude asks for its draft
context, `plan.py` picks, among the live arms of that segment, the one with the most slots left;
ties go to a draw from the allocation's seed and the company's id. The choice is logged as
`gtm_assigned` and does not change. If no arm of that segment has a slot left, the company waits
for the next batch, with that reason. A company found before any plan, or under a retired
segment, gets no arm; the owner can bring it in again as a list under a current segment.

### 8.5 Labels and retirement

- Each arm is compared with the rest on interested of counted, with the existing
  `checks._compare` and `checks._label` (Fisher's exact test, corrected for the number of
  comparisons). Labels are the usual four. Under 5 counted, the label is `insufficient data`.
- Hunter suggests retiring an arm only when it has 100 or more counted first emails **and** a
  chance of being best under 5%. The suggestion shows both numbers.
- The owner may retire any arm at any time with a plan preview. When the rule above does not
  hold, the preview says the counts do not show that arm doing worse.

## 9. Guardrails

- **An arm pauses itself** when its opt-outs exceed 2% of 50 or more sent, or its bounces exceed
  5% of 10 or more sent. The sender's whole-mailbox bounce pause is unchanged and still applies.
- **When it runs:** in every sender cycle, after the inbox is read and before any send; and
  whenever a batch preview or the plan view is made.
- **What a pause does:** logs `gtm_arm_paused` with the rule and its counts; cancels that arm's
  approved emails not yet sent, first emails and follow-ups, through Sellbird's own outbox update,
  each logged with the reason; gives the arm no slots from then on. Send check 1 already holds
  any email not approved in the outreach records, so the six checks do not change.
- **Undoing a pause** takes a new plan version that sets the arm live again. Its preview shows
  the guardrail's counts and says the rule fired.
- **If the guardrail code fails** in a cycle, that cycle sends nothing and logs the error. After
  three failing cycles in a row, the sender pauses itself with the reason, as it does for repeated
  Gmail errors.
- **The daily limit and ramp** are read only from the outreach settings. No plan field and no arm
  count can raise them.

## 10. The Wikidata provider

- **Where.** `wikidata` joins find.py's provider menu as a free source that needs no key, listed
  after OpenStreetMap. The queries live in `wikidata.py`.
- **Endpoint.** SPARQL at `https://query.wikidata.org/sparql`, results as SPARQL JSON. Label
  search runs on the same endpoint through its `wikibase:mwapi` EntitySearch service, so Hunter
  reaches one host.
- **Filters.**
  - Industry: 1 to 5 values of P452 (industry), as Q-ids. They are found by label search:
    `outreach_find_options` with `wikidata_search` returns up to 10 items with their Q-id, label
    and description. The owner picks; the plan stores Q-id and label.
  - Country: 1 to 5 values of P17 (country), given as ISO 3166-1 two-letter codes and matched
    through P297, so no label is guessed.
  - Employee band: optional, a lowest and highest count on P1128 (employees). When it is set,
    companies with no employee count are left out, and the preview says so.
  - Official website: P856 is required. Items with a P576 (dissolved) date are left out.
- **Query shape.** One `SELECT` of item, label, website and employees, ordered by item, 100 rows
  a page, at most 5 pages a search, stopping once the count asked for is reached. Example:

  ```sparql
  SELECT ?item ?itemLabel ?website ?employees WHERE {
    VALUES ?industry { wd:Q1 }   # the plan's Q-ids
    VALUES ?code { "GB" }        # the plan's countries
    ?item wdt:P452 ?industry ; wdt:P17 ?country ; wdt:P856 ?website .
    ?country wdt:P297 ?code .
    OPTIONAL { ?item wdt:P1128 ?employees }
    FILTER NOT EXISTS { ?item wdt:P576 ?dissolved }
    SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
  } ORDER BY ?item LIMIT 100 OFFSET 0
  ```

  Q-ids must match `Q` followed by digits, codes two capital letters and the band whole numbers.
  Label search text is limited to letters, digits, spaces and hyphens, up to 60 characters.
  Nothing else from chat enters a query.
- **Results.** One row per item: the first website in sorted order, normalised with Sellbird's
  `normalize_domain`. A row without a website of the company's own (`checks.own_site`) is
  skipped. Companies are added through Sellbird's records with source `wikidata`, as
  `import_list` does, then synced into the brain. Every one then goes through the fit check like
  any other company.
- **Etiquette.**
  - User-Agent: O1's `pages.USER_AGENT`, which names HunterBot and the project's URL as the
    contact. Never the owner's name, address or domain.
  - One query at a time across the whole process, behind a lock.
  - A 60 second timeout a query, Wikidata's own limit. At most 5 MB a response.
  - On a 429 or 503 with a `Retry-After` of 60 seconds or less, wait that long and try once more.
    A longer wait, or a second refusal, stops the search and says when to try again.
- **The preview.** The `find_companies` preview for a Wikidata segment shows the filters with
  their labels, the estimated number of matching companies (one `COUNT` query, run when the
  preview is made and stored in it), the count asked for, a cost of $0, and this sentence:
  "Wikidata lists mostly larger, well-known companies. Small firms are often missing. Your own
  list and the other providers stay available."
- **Licence.** Wikidata's data is CC0 (research §2). Nothing from Wikidata is committed.

## 11. What the owner does in chat

Each step that changes anything shows a preview first and needs the owner's yes.

1. **Make the first plan.** "Make a plan." With no plan, Claude asks for the website and two or
   three sentences on who the owner sells to. `outreach_read_own_site` reads the site and saves
   the description. `outreach_find_options` gives the counts, the quotes and the providers. For a
   Wikidata segment, Claude looks up industries by label. If no fit checks are active, Claude
   proposes 3 to 8 and saves them with `hunter_preview_action save_checks`. Claude then
   previews `save_plan` and shows the whole plan: the segment, the offer, each angle with its
   pain and proof and where each quote comes from, the arms, the batch size and the caveat.
2. **Run a batch.** "Start the next batch." Claude previews `find_companies` for the segment;
   the preview shows the split for this batch. Then fit, people and drafts as in O1. Each draft
   context names its arm, and each draft cites that arm's pain or proof.
3. **Approve.** The batch preview shows every email grouped by arm, each arm's share, its slots
   and how many emails it got, and each arm's counts so far. One yes approves the emails and the
   split.
4. **Sort replies.** As in O1.
5. **Check the plan.** "How's the plan doing?" `outreach_plan` shows each arm's counts, chance of
   being best, label, guardrail state, the next split, any suggestion, and the caveat.
6. **Change the plan.** "Try a new angle instead of audit." Claude previews `save_plan` with one
   change. Hunter refuses a version that changes both segment and angle.
7. **Stop planning.** "Stop the plan." Claude previews `retire_plan`. Outreach goes back to
   O1's single target.

"Pause outreach" still stops every send at once.

### Sample chat

The companies are invented and every number is illustrative.

```text
You:    Make a plan for who to email next.
Claude: Hunter has no won deals yet, so the first plan comes from your own words. What is
        your website, and who do you sell to, in two or three sentences?
You:    fernhill.example. We sell payroll checks to UK haulage firms with 50 to 500 staff.
        Finance managers hate re-running payroll when drivers' hours come in wrong.
Claude: I read 5 pages of fernhill.example and saved your description. Wikidata's closest
        industry is "road freight transport". For the UK, with 50 to 500 staff and a website,
        it estimates 140 companies. Plan 1:
        - Segment: Wikidata, road freight transport, UK, 50 to 500 staff. Email the finance
          manager. Your 4 active fit checks.
        - Angle "re-runs". Pain: "hate re-running payroll when drivers' hours come in wrong"
          (your description). Proof: "cut payroll corrections by half" (fernhill.example/results).
        - Angle "audit". Pain: "HMRC questions on overtime" (fernhill.example/why). Proof:
          "every payslip checked against the timesheet" (fernhill.example/how).
        - Two arms, half each until replies come in. 30 first emails a batch. $0 to search.
        Wikidata lists mostly larger, well-known companies. At these volumes the plan steers
        the next batch and catches large failures; it cannot show that one angle beats the
        other. Approve plan 1?
You:    Yes.
Claude: Plan 1 is approved. Shall I start the first batch?

        [three weeks and three batches later]

You:    How's the plan doing?
Claude: Re-runs: 61 sent, 41 with the reply window closed, 2 interested, 1 opt-out.
        Audit: 59 sent, 40 closed, 0 interested, 0 opt-outs. Chance of being best, from these
        counts: re-runs 86%, audit 14%. Label: no clear difference. The next batch would be
        21 re-runs and 9 audit.
You:    Fine. Start it.
Claude: Northfield Haulage (northfield.example) fits; it gets the re-runs angle. ...
        The batch: 27 people, 81 emails. Re-runs 19 first emails (21 planned; 2 companies
        did not fit), audit 8 (9 planned). Approve these emails and this split?
You:    Yes.
```

## 12. Chat tools and actions

**Tools (17 become 19):**

- `outreach_plan` (new, read): the approved plan; each arm's sent, counted, interested, replied,
  opted out, bounced, α and β, chance of being best, label and guardrail state; the open
  allocation or the next split; suggestions; the caveat; a `next` line.
- `outreach_read_own_site(domain, description)` (new, acts at once): reads the owner's own site
  with O1's website reader and saves each page and the description as owner source records.
  Either may be empty, not both. Returns the saved text with source ids for quoting. It sends
  nothing and changes no plan. Claude passes the owner's description exactly as written.
- `outreach_find_options` gains an optional `wikidata_search` (label search) and returns the
  buyer quotes, owner source records, the plan rules and the current plan.
- `outreach_import_list` gains an optional `segment`, for an `owner_list` segment.
- `outreach_report` gains counts by arm and plan version, and the counting fix.

**Actions through `outreach_preview` and `outreach_run`:**

- `save_plan` (new, inputs: the plan's words, §7.1): previewed with the whole plan shown.
- `retire_plan` (new, no inputs): stops planning.
- `find_companies` gains `segment`. The provider comes from the segment, `max_spend` may not
  exceed the plan's spend cap, and the preview shows the batch's split and that segment's slots.
- `approve_emails` binds the allocation id and each email's arm.

`tests/test_mcp.py` in outreach, `docs/tools.md`, the README's tools table and the skill change
with the tool list, as AGENTS.md requires.

## 13. Records and events

All in the brain's event log, append-only, under `HUNTER_HOME`.

| Event | Written when | Holds |
|---|---|---|
| `gtm_plan` | `save_plan` or `retire_plan` runs | the version's fields (§7.1) and its status; for a retirement, the version and what replaced it |
| `gtm_allocation` | a batch opens (§8.3) | plan version, allocation number, seed, α and β per arm, chance of being best, shares, slots, time |
| `gtm_found` | a search or list import for a segment finishes | segment id, provider, the company ids added or already known |
| `gtm_assigned` | a draft context assigns a company | account, arm, allocation |
| `gtm_arm_paused` | a guardrail fires | arm, rule, sent, opt-outs or bounces, emails cancelled |
| `owner_sources_saved` | `outreach_read_own_site` runs | domain, source ids, pages read and skipped |

Changed payloads: `outreach_draft` gains `arm` and `plan_version`; `companies_found` gains
`segment`. Owner source records are `source_record` rows (source `owner`), written only by
`checks.save_owner_text`. Wikidata companies are in Sellbird's records with source `wikidata`.

## 14. Reporting

- **The counting fix.** `report.measures` and `report.trial` count:
  - replied: people with a reply, opt-outs left out;
  - opted out: people who opted out;
  - interested: people with a reply sorted interested.
  Each with its rate, shown only at 5 or more people emailed, as today.
- **By arm and by plan.** `outreach_report` adds each arm's counts and label, and how many plan
  versions and arms have been tried (research §5).
- **The caveat.** Every plan report and the plan view end with: "At these volumes the plan steers
  the next batch and catches large failures. It cannot show that one plan beats another: telling
  a 3% reply rate from 6% takes about 750 emails per arm." The words "chance of being best" are
  always followed by "from these counts".
- **The trial.** `report.trial` adds opted out, interested, plan versions, arms, allocations
  re-run from their seeds (n of n matched), and Wikidata companies found, readable and fitting.
  Counts only.

## 15. When things go wrong

| What | What Hunter does |
|---|---|
| Wikidata is down, refuses, or a query times out | The search stops. Companies from pages that finished are kept and synced; the result says how many of the count asked for were found and why it stopped. A `companies_found` event logs the error. Claude offers to try later, OpenStreetMap or the owner's list. Nothing else changes. |
| Wikidata asks to wait | Waits once, if 60 seconds or less. Otherwise stops and says when to try again. |
| The count estimate fails | The preview still shows, with "Wikidata did not give a count in time". The search can still be approved. |
| Label search finds nothing | Says so and asks for other words. No Q-id is guessed. |
| The owner's site cannot be read | Says why (robots.txt, no text without JavaScript, timeout). The description alone can carry the plan. |
| No facts to cite | With no won-deal quotes and no owner sources, `save_plan` is refused: "Every pain and proof needs a quote. Tell me who you sell to, or give me your website." A description under 12 characters cannot be quoted, and Claude asks for more. |
| A quote is not in its source | The plan is refused with every failing quote listed. Claude fixes the quotes, not the sources. |
| Every arm is paused | No allocation opens, no batch preview can be made, and no draft context is given. `outreach_plan` says which rules fired and suggests a new version with a new segment or angle, or `retire_plan`. Nothing is sent on those arms. |
| The active fit checks changed after the plan was approved | Batch steps are refused until a plan version naming the new check set is approved. That version counts as a segment change. |
| The plan changed while a batch was being built | The open allocation is void. Drafts on arms still live keep their arm; drafts on arms no longer live are refused in the batch preview and must be drafted again. |
| Counting or allocation raises an error | No allocation opens and the batch step is refused with the reason. A batch preview is never made without a split. |
| The guardrail code fails in the sender | That cycle sends nothing. Three in a row pause the sender (§9). |

## 16. Testing

No test sends an email or reaches Wikidata. Tests use a temporary `HUNTER_HOME`, invented
companies on `.example` domains, the stand-in Gmail and stand-in for Claude from O1, and a local
stand-in HTTP server for Wikidata.

- **Allocation is deterministic.** Fixed counts and a seed give fixed shares and slots, checked
  against stored values. The same inputs give the same output twice; a different seed can
  differ. A logged allocation re-runs to the same result.
- **The floor.** Over many random counts with 1, 2 and 3 arms: every share is at least 0.2,
  shares sum to 1, slots sum to the batch size, and every live arm gets at least one slot for
  batch sizes 5 to 50.
- **Chance of being best** is close to a closed-form value for two arms within a set tolerance.
- **Reward and window.** An email inside its window is left out, interested or not. An unsorted
  reply keeps it out. Bounces are left out of α and β. Opt-outs count as failures. The window is
  measured from the last email actually sent.
- **Guardrails.** Opt-outs at 1 of 50 (no pause), 2 of 50 (pause), 2 of 49 (no pause). Bounces at
  1 of 20 (no pause: 5% is not over 5%), 1 of 10 (pause), 1 of 9 (no pause: under 10 sent). A pause cancels the arm's unsent first
  emails and follow-ups, and send check 1 then holds them. A paused arm gets no slots. A guardrail
  error sends nothing that cycle; three pause the sender.
- **The daily limit.** No plan input or arm count changes `settings.daily_cap`.
- **Retirement rule.** Suggested at 100 counted and 4.9%; not at 99 counted, and not at 5.0%.
- **Plan validation.** One test for each refusal in §7.4: two dimensions changed, four live arms,
  an unused angle, a fake fact id, a quote not on the owner's page, a stale parent, a check set
  that is not active, a new angle citing an owner quote once 5 won deals have buyer quotes.
- **Approval binding.** Changing an email's arm, or the allocation, after the batch preview makes
  approval fail. A stale `save_plan` preview fails once another version is approved.
- **Counting fix.** An opt-out no longer counts as a reply in `measures` or `trial`.
- **Wikidata, against the stand-in server:** the query carries the Q-ids, codes and band asked
  for; injection attempts in label search are refused before any request; the User-Agent is
  HunterBot with the project URL and nothing of the owner's; only one query is in flight at
  once; a timeout, a 429 with `Retry-After: 5` (waits, then succeeds), a 503 with
  `Retry-After: 600` (stops), and a response over 5 MB are each handled as §15 says; rows without
  an own website are skipped; multiple websites per item give one company; the count estimate is
  stored in the preview.
- **End to end, with stand-ins:** cold start from a stand-in owner site and a description, plan
  approved, three batches through find (Wikidata stand-in), fit, person, drafts, approval and the
  stand-in sender, replies sorted, windows closed by a moved clock, the split tilting towards the
  arm with interested replies while the floor holds, a guardrail pause, and a one-change plan
  version. The log then shows zero sends on paused or retired arms.

## 17. Docs that change

- `README.md`: the Execution layer table gains a row, "A GTM plan that adapts to your results",
  with the caveat in §14, linking to the outreach guide. The same line leaves "Not built yet".
  The tools table gains the two new tools. Wikidata joins the free sources in the outreach
  section.
- `docs/outreach.md`: a section on the plan, arms, the split, guardrails and the caveat; Wikidata
  as a source, with its skew; the counting fix; "What O1 does not do" loses its O2 line.
- `docs/tools.md`: the two new tools, the new actions and the changed inputs.
- `docs/privacy-and-data.md`: Wikidata is reached from `hunter-outreach` with the project's user
  agent; the owner's own pages and description are stored in the brain, under `HUNTER_HOME`.
- `docs/roadmap.md`: O2 moves to "Built, not yet tried by anyone" until the pilot runs.
- `docs/trial-2026-12.md`: the new pilot counts, reading "not run yet".
- `docs/known-issues.md`: the Wikidata skew, and that the loop cannot rank plans at these volumes.
- `skills/hunter-outreach/SKILL.md`: making the first plan, the batch with its split, the plan
  check-in, changing one thing at a time, and the caveat to read out.
- `CHANGELOG.md`: all of the above, and that reply rates now leave out opt-outs.
- The website (separate repository): "a GTM plan that adapts to your results" moves from
  "Coming next" into the Execution layer, with the caveat. The site still does not name Sellbird.

## 18. Not in O2

- UK Companies House, SEC EDGAR, GitHub organisations, job boards and any other new source.
- Importing results from other outreach tools (Instantly, Smartlead, lemlist, Apollo, HubSpot).
- Contextual bandits, or any model of which company suits which angle (research §1).
- Changing the sequence, the word caps or the gaps as an experiment.
- Changing the reply window from 14 days.
- Rewarding meetings or won deals instead of interested replies. They are reported, not used to
  allocate.
- Raising the daily limit or ramp for any reason.
- Drafted answers to replies and booking (O3); other mailboxes (O4).
- A dashboard.

## 19. Risks

- **Too few counts to learn from.** At 0.5% to 3% reply rates (research §4), 100 sends bring 0 to
  6 replies. Many plans will show no clear difference for months. The caveat says so; the floor
  keeps every arm alive; the guardrails still catch large failures.
- **The owner reads a lead as a result.** A chance of being best of 86% sounds firm. The plan view
  always pairs it with "from these counts", the label and the caveat.
- **Repeated looks.** The owner checks the plan after every batch. Hunter never declares a winner,
  and retirement needs 100 counted sends and under 5%, which limits acting on a lucky streak
  (research §1).
- **Cold-start claims.** The first plan's evidence is the owner's own marketing. A quote proves
  only that the owner wrote it, not that buyers feel it. The plan preview says where each quote
  came from, and wins take over at five.
- **Wikidata's skew.** Mostly larger, notable companies, which reply less often (research §4,
  vendor data). The preview says so. Coverage of small firms in any country is thin.
- **Wikidata limits and changes.** The public endpoint can be slow or refuse. Hunter queries
  one at a time and stops rather than retrying hard. A change to property use (P452, P1128) would
  shrink results without an error; the trial counts found and fitting companies per search.
- **Owner text in the brain.** The owner's description and site text are stored like any other
  source record, under `HUNTER_HOME` and out of Git.
- **Drift between plan and practice.** A company's arm is fixed when it is assigned, and drafts
  must cite the arm's evidence, but Claude still writes the email. An email can lean away from
  its angle. The batch preview shows each email under its arm and angle for the owner to read.
- **More to read at approval.** The batch preview grows by one block per arm. It stays short:
  three arms at most.
