# Ranking companies by evidence of need: research for the spec

Date: 2026-12-15. Public sources only; nothing behind a login was opened. "Vendor claim" means the
number comes from a company that sells the method and gives no method, sample or baseline.
Licences marked (API) were read from the GitHub API on this date.

## 0. The answer in five lines

1. Every platform does the same four steps: define signals (fit kept separate from need/timing) →
   collect evidence per account, cheapest source first, an AI research step last → points or weights →
   tiers that map to an action, with the drivers and their sources shown. Nothing more is public.
2. There is **no independent study** showing need/intent signals predict conversion better than
   firmographic fit. All numbers are vendor claims (2x to 2.5x). Hunter should treat need ranking as a
   hypothesis and test it with its own Thompson arms (need-ranked vs fit-only), not assert it.
3. Usable sources for a local, open-source tool: the company's own website (best), its public ATS
   job feed (Greenhouse/Lever/Ashby JSON), OSM `opening_hours` (ODbL), schema.org JSON-LD on the
   site. **Not usable for storing:** Yelp (24 h cache, no commercial or direct-marketing use) and
   Google Places content beyond `place_id` (and lat/lng for 30 days).
4. Sellbird (already pinned, AGPL) has most of the collectors: a confirm-before-collect signal
   catalog, an ATS feed reader, booking/tech regexes. It also documents that "no online booking"
   read from homepage HTML was wrong in about half of real cases, which is the evidence for the rule
   "checked and not found is not absent".
5. Minimal design (section 5): per-offer need signals written by Claude from the owner's site, owner
   confirms; each finding is a verbatim quote + URL or a structured fact + source; transparent
   points; tiers "strong need evidence / some / none found / not checked / need may already be met";
   learned weights only once outcomes pass Hunter's existing minimums.

## 1. How commercial platforms rank by need (public docs only)

| Platform | What its public pages say | Source |
|---|---|---|
| Clay | Scoring is a Formula column: points per attribute summed, conditional tiers, or yes/no fit. Fit, engagement and a combined "lead grade" are separate scores. Claygent (web research agent) is for data "that doesn't exist in databases"; test the prompt on 10 rows first. Waterfalls query providers in order, cheapest first, and stop at the first hit; Claygent can be the last step of a waterfall. Clay's account-scoring post: keep a fit score (0-100, thresholds) and an engagement score apart, tier on both (Work now / Nurture / Build committee / Skip), and give each score its reasons with every input linked to a source. Community advice: one Claygent per specific question, results summed in a formula. | [lead scoring overview](https://university.clay.com/docs/lead-scoring-overview), [account scoring model](https://www.clay.com/blog/account-lead-scoring-model), [waterfall](https://university.clay.com/docs/building-a-data-waterfall), [custom waterfalls](https://www.clay.com/changelog/custom-waterfalls), [Claygent lesson](https://university.clay.com/lessons/enrich-with-claygent-for-last-mile-data-discovery) |
| Apollo | AI auto-scores are generated from **your company website** and your prospecting activity; the AI picks filters and signals; each prospect earns points per matched criterion; the score is the sum. Weights not published. (Help page returned 403 to the fetcher; this is from the search snippet of the help page.) | [Scores overview](https://knowledge.apollo.io/hc/en-us/articles/4988048582285) |
| Common Room | Rules (signal or attribute) each get a weight on a slider; one slider sets behaviour vs fit; person scores roll up to the account; ranges map to "Not a fit / Fair / Good / Excellent"; hovering a score shows its top drivers. "2-3x lift in propensity-to-buy" is a vendor claim with no method. | [scoring blog](https://www.commonroom.io/blog/score-leads-and-accounts-using-every-signal/), [Scores guide](https://www.commonroom.io/docs/set-preferences/scores/) |
| Unify | Signals (website visits, product events, G2) trigger "Plays" (find people, sequence, sync). Best-practice page: act fast because intent "gets stale quickly". | [plays best practices](https://docs.unifygtm.com/best-practices/plays), [signals](https://docs.unifygtm.com/reference/signals/overview) |
| Warmly | An ML model combines signals (first-party web, hiring, email engagement, Bombora, news) with recency weighting and shows why each account scored. Weights not published. | [intent scoring](https://www.warmly.ai/p/tam-agent/intent-scoring) |
| Rox | Agents watch accounts for hiring, product, exec and funding changes; a rubric filters events (founder note: flags under 10% of public events); research "provides verifiable sources"; daily digest lists changed signals with source links. | [Insights docs](https://docs.rox.com/development/how-to-use-rox/getting-started/insights), [custom account research](https://docs.rox.com/development/how-rox-works/agent-swarm/abilities/research/custom-account-research) |
| Ocean.io | Ranks companies similar to ones you won; third parties say similarity uses ML/NLP over website language. No public scoring docs found. | [ocean.io](https://ocean.io/), [llms.txt](https://www.ocean.io/llms.txt) |

**The general method, as Hunter can copy it:**
1. Separate *fit* (could they buy: a gate) from *need/timing* (do they show the problem now: a rank).
   Pedowitz states this split directly: fit as a threshold, intent ranks inside the qualified pool
   ([source](https://www.pedowitzgroup.com/account-scoring-and-prioritization)). Hunter's checks are
   already the gate.
2. One narrow question per signal, answered per account (Clay's "one Claygent per question").
3. Cheapest deterministic source first; the LLM reads pages only for what regex/structured data
   cannot answer (Clay waterfall).
4. Points per signal, summed; tiers mapped to an action.
5. Every score shows its drivers with the source (Clay, Common Room, Rox).
6. Weights tuned on closed-won later (Clay, Warmly, Common Room), never at the start.

## 2. Open-source code we can reuse

Hunter core (`hunter-ai`) is Apache-2.0; `hunter-outreach` is AGPL-3.0-only.

| Project | Licence | Use | Where it may go |
|---|---|---|---|
| Sellbird `signals.py`, `collectors/ats.py`, `collectors/profile.py`, `site_facts.py`, `fit.py` (pinned commit b9787e4) | AGPL-3.0-only | Already a dependency. `SIGNAL_CATALOG` + "only confirmed signals get collected" + "every signal is an OBSERVATION row" is the exact pattern. `ats.detect_board`/`read_board`/`matching_roles` read Greenhouse, Lever, Ashby, Workable feeds a site links. `BOOKING_HINTS` and tech regexes exist. `site_facts.py` already excludes `NO_ONLINE_BOOKING` from claims because homepage-HTML reading "called a bookable business unbookable in about half of the cases checked". | Call from `hunter-outreach` only (as today via `sb.py`) |
| [enthec/webappanalyzer](https://github.com/enthec/webappanalyzer) | GPL-3.0 (API) | Maintained fork of the Wappalyzer fingerprint JSON. Relevant categories: 52 Live chat, 72 Appointment scheduling, 93 Reservations, 90 Reviews, 101 Recruitment, 110 Form builders, 53 CRM. Gives "vendor X detected on URL Y by pattern Z" facts (e.g. an existing chat or scheduling tool = need may already be met). | GPL-3.0 may be combined with AGPL-3.0 (section 13 of each), so outreach only; never in the Apache core |
| [scrapinghub/extruct](https://github.com/scrapinghub/extruct) | BSD-3-Clause (API) | Reads JSON-LD/microdata: schema.org `LocalBusiness.openingHours(Specification)`, `telephone`, `potentialAction` (ReserveAction). Structured facts with the page URL. | Either package |
| [remi-dupre/opening-hours-rs](https://github.com/remi-dupre/opening-hours-rs) (`opening-hours-py` on PyPI) | Apache-2.0 (API) | Parse OSM `opening_hours` strings ("Mo-Fr 08:00-17:00") to compute "closed after 17:00 / weekends". Rust wheel; check Python 3.11 wheels before adopting. | Either |
| [rezemika/humanized_opening_hours](https://github.com/rezemika/humanized_opening_hours) | AGPL-3.0 (API) | Same job, pure Python, unmaintained since 2021. Fallback only. | Outreach only |
| [adbar/trafilatura](https://github.com/adbar/trafilatura) | Apache-2.0 (API; GPL before v1.8) | Main-text extraction, if `pages.text_of` proves too noisy for quoting. | Either |
| [assafelovic/gpt-researcher](https://github.com/assafelovic/gpt-researcher), [stanford-oval/storm](https://github.com/stanford-oval/storm) | Apache-2.0, MIT (API) | Pattern only: plan sub-questions, gather sources, answer with citations. Too heavy to import; Hunter's agent-in-chat already does the research step. | Pattern only |

No maintained open-source "lead scoring library" worth importing was found; points-plus-tiers is a few
lines, and Hunter already has the Beta/empirical-Bayes/ridge code in `src/hunter/predict.py` and
Thompson arms in `outreach/hunter_outreach/allocate.py`.

## 3. Free/public data sources for need signals

| Source | What it gives | Terms | Usable to store locally? |
|---|---|---|---|
| Company's own website (homepage, contact, hours, booking, careers, FAQ pages; robots.txt respected as `pages.read_site` does) | Verbatim quotes: hours, "call to book", "leave a message", "we're hiring a front desk", emergency lines; presence of booking/chat/form vendors | Public pages; Hunter already saves pages for 90 days (`checks.PAGE_DAYS`) | **Yes** (already does) |
| schema.org JSON-LD on that site (extruct) | `openingHoursSpecification`, `telephone`, `ReserveAction` as structured facts | Same as the site | **Yes** |
| [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) `GET boards-api.greenhouse.io/v1/boards/{token}/jobs` | Open roles (titles, departments, `content=true` for text) | Unauthenticated GET; "may be rate limited"; no other terms stated | **Yes**, with source URL; mostly tech/SMB-plus, rare for local businesses |
| [Lever Postings API](https://github.com/lever/postings-api) `GET api.lever.co/v0/postings/{site}?mode=json` | Published postings | No auth for GET; page notes published postings "may be scraped by third parties"; no formal ToS on the page | **Yes** |
| [Ashby public posting API](https://developers.ashbyhq.com/docs/public-job-posting-api) `GET api.ashbyhq.com/posting-api/job-board/{name}` | Postings, optional compensation | No auth; no terms stated | **Yes** |
| OSM `opening_hours` via Overpass ([tag](https://wiki.openstreetmap.org/wiki/Key:opening_hours), [ODbL FAQ](https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ), [Overpass limits](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html)) | Hours as a structured fact, plus `opening_hours:phone`, `check_date:opening_hours`, `contact:phone` | ODbL: internal use is not "Public Use", so no share-alike for the owner's local DB; attribute "© OpenStreetMap contributors"; public Overpass asks for ≤ ~10,000 requests and ≤ ~1 GB a day | **Yes**, with OSM element id + `check_date` as the source; coverage of hours for small businesses is patchy |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) | Firmographics for larger orgs (employees, founded) | CC0 | **Yes**, but rarely a need signal |
| [Common Crawl](https://commoncrawl.org/terms-of-use) | Historic copies of sites ("site changed / unchanged since 2023") | Limited, non-sublicensable licence; recommends legal advice for commercial use; underlying sites' terms still apply | Possible but not worth it in v1: fetch the live site instead |
| [Google Places API](https://cloud.google.com/maps-platform/terms/maps-service-terms) | Hours, reviews, ratings | Only `place_id` may be cached long-term; lat/lng 30 days; general bans on caching/exporting Maps content; no use with a non-Google map | **No** for storing reviews/hours. At most store `place_id` and a link the owner opens |
| [Yelp Fusion](https://terms.yelp.com/developers/api_terms/) | Reviews ("never answer the phone") | No caching beyond 24 h; no commercial use without consent; bans "direct marketing and/or telemarketing"; no building a business-listing database | **No** |
| Indeed / LinkedIn jobs | Hiring signals | No public API; scraping against their terms | **No** |

The richest need evidence (reviews complaining about phones) sits in sources Hunter cannot store. The
honest option is: show the owner a search link, let them read it, and let them record a fact by hand
(an owner-entered fact, labelled as such).

## 4. Evidence, honest scoring without outcomes, and learning weights

**4a. Do need signals beat firmographic fit? Evidence is weak.**
- No peer-reviewed or independent head-to-head comparison was found.
- Vendor claims: Common Room "2-3x lift" (no method) [link](https://www.commonroom.io/blog/score-leads-and-accounts-using-every-signal/);
  8.4% vs 21.3% opportunity conversion, firmographic-only vs intent-flagged, attributed to The Starr
  Conspiracy 2025 benchmark, seen only second-hand via a vendor blog
  [link](https://www.datamagnet.co/post/buyer-intent-signals-vs-firmographic-data/) (UNVERIFIED);
  HG Insights' benchmark page admits it is a "pattern analysis ... not a randomized trial" and
  argues fit predicts *who*, intent predicts *when* [link](https://hginsights.com/blog/account-scoring-benchmarks-what-predicts-conversion/);
  "only 24% of teams report exceptional ROI from intent data" (same page, citing a vendor).
- Real but different: HBR 2011, "The Short Life of Online Sales Leads" (Oldroyd, McElheran,
  Elkington) shows response *timing* matters for inbound leads; it says nothing about need signals in
  cold outbound [link](https://scholarsarchive.byu.edu/facpub/9711).
- Base-rate warning for the dentist example: vendor sources put unanswered calls at dental/healthcare
  practices around 30-38% ([Dental Economics](https://www.dentaleconomics.com/practice/article/55385634/the-economics-of-missed-calls-quantifying-revenue-loss-in-dental-practices),
  vendor-sourced). If the problem is near-universal in a segment, a signal only helps if it
  separates practices *within* the segment. That is an empirical question per owner.
- Conclusion for the spec: do not claim need ranking raises replies. Ship it as a ranking with
  visible evidence, and measure it.

**4b. Scoring honestly with no won deals.**
- Points are **owner-confirmed priors**, not learned: 3 = direct evidence of the problem, 2 = a
  condition that makes it likely, 1 = weak context. Show them as "points the owner chose".
- Rank first by **count of distinct evidenced signals**, then by points, then by fit; each with its
  quotes. A count of quoted facts is explainable and cannot be inflated by the model.
- Only an evidenced finding (quote or structured fact) earns points. "Checked, not found" earns 0
  and is shown with what was read ("not seen on 5 pages read: /, /contact, /hours, ...").
- Counter-evidence (e.g. "24/7 answering service", a detected AI-receptionist or scheduling vendor)
  is recorded and moves the company to "need may already be met"; it does not silently subtract.
- Language: tiers describe evidence, never likelihood of buying.

**4c. Learning weights once outcomes exist (reuse what Hunter has).**
- Outcome = positive reply or meeting (from outreach `sort_reply`), not opens.
- Per signal: Beta-binomial reply rate for "evidenced" vs "not evidenced", shrunk to the overall rate
  (empirical Bayes, as `predict.py` T1 does), reported with Hunter's labels (strong / preliminary /
  no clear difference / insufficient data) and its minimums (`MIN_DECIDED` 20, `analyze.MIN_N` 5).
- At `MIN_DECIDED_T2` (100 decided) fit a ridge logistic on signal indicators, encoding each signal as
  two dummies (evidenced; checked-not-found) with "not checked" as baseline, so missingness is not
  read as absence. Backtest against the prior points; show learned weights beside the owner's
  points and only switch when the backtest beats them.
- Selection bias: only contacted companies have outcomes. Keep exploration: run the ranking policy
  itself as Thompson arms in `allocate.py` (arm A = need-ranked within fit, arm B = fit-only order),
  so Hunter measures, for this owner, whether need ranking helps. This is the only honest answer to
  4a.

## 5. Recommended minimal design

**5.1 Signal definition (per offer, generated, owner-confirmed)**

Claude reads the owner's site (`outreach_read_own_site`) and description and writes 3 to 8 need
signals. Each is stored like a check set (versioned, `actor`, confirmed by the owner before any
collection: Sellbird's rule). Schema:

```json
{
  "slug": "after_hours_gap",
  "need": "Calls that arrive outside opening hours go unanswered",       // the problem the offer solves, in owner's words
  "observable": "Published hours end by 18:00 on weekdays or are closed at weekends",
  "kind": "quote | fact",               // what counts as evidence
  "sources": ["site", "jsonld", "osm"], // allowed list: site, jsonld, osm, ats, tech, owner
  "polarity": "need | met",             // 'met' = counter-evidence (need may already be met)
  "points": 2,                          // 1 weak context, 2 likely condition, 3 direct evidence
  "question": "Do the published hours end by 18:00 on weekdays or close at weekends?",
  "why": "One sentence the owner can read: why this suggests the need",
  "fresh_days": 90
}
```

Validation rules: a signal must be answerable from an allowed public source (reject "misses 30% of
calls": that is private data; offer it as a question for the first call instead); no signal may be
defined purely as an absence on the homepage; at least one `met` signal is suggested so the owner sees
counter-evidence.

Example, AI receptionist offer, dentists: `hiring_front_desk` (3, quote from careers page or ATS
title), `voicemail_language` (3, quote "leave a message" / "if we miss your call"), `phone_only_booking`
(2, quote "call us to schedule"), `after_hours_gap` (2, hours quote, JSON-LD or OSM fact),
`single_line_many_locations` (1, quote), `answering_service` (met, quote "24/7 answering"),
`scheduling_or_ai_vendor` (met, webappanalyzer fact). For a bookkeeping offer the same schema yields
e.g. `hiring_bookkeeper`, `owner_does_books` (quote), `uses_xero_or_qbo` (tech fact).

**5.2 Evidence collection (cheapest first, per company, per signal)**

1. Structured, no model: JSON-LD via extruct; tech fingerprints (outreach only); ATS feed if the site
   links one (Sellbird `ats`); OSM `opening_hours` when Sellbird discovery already found the OSM
   element (store element id + `check_date`).
2. Saved pages of the company's own site (already fetched by `pages.read_site`): the agent answers
   each signal's question with a quote, validated word-for-word against the saved page exactly as
   `checks.record_answers` does today.
3. Owner-entered facts (e.g. after reading reviews in their own browser), labelled `owner`.

Every finding row: `account_id, signal_slug, state, quote | fact_json, source_url | source_ref,
source_kind, pages_read[], found_at, signal_set_version`. A finding without a verifiable quote or a
structured source is refused, never stored.

**5.3 Four states, never collapsed**

| State | Meaning | Points |
|---|---|---|
| `evidenced` | Quote/fact supports the need | signal points |
| `met` | Quote/fact says the need is already handled | 0; flags the company |
| `not_found` | Checked; nothing on the N pages/sources read (listed) | 0; shown as "not seen", never "they don't have" |
| `not_checked` | Source unreachable, blocked, no pages, or signal added later | 0; counts against coverage |

Absence-type observations (no booking widget, no chat) may appear only as `not_found` with the list
of pages read. They never become a claim in an email (Sellbird's half-wrong result is the reason).

**5.4 Score and tiers (inside companies whose fit checks pass)**

- `need_points` = sum of points over `evidenced` signals; `evidenced_count`; `coverage` = checked /
  confirmed signals.
- Tiers:
  - **Need may already be met**: any `met` finding (shown with its quote; owner decides).
  - **Strong need evidence**: ≥ 2 distinct `evidenced` signals and ≥ 1 worth 3 points.
  - **Some need evidence**: ≥ 1 `evidenced` signal.
  - **No need evidence found**: coverage ≥ half the signals, nothing evidenced.
  - **Not checked enough**: coverage below half.
- Order within a tier: evidenced_count, then need_points, then fit, then newest evidence.
- Every row shows its quotes and URLs. Wording is fixed: "evidence of need", never "will buy",
  "likely to buy" or a percentage, until `predict.py` has enough outcomes to give a chance with its
  interval and label.

**5.5 Learning (later, automatic, labelled)**

Per-signal reply rates and the ridge model as in 4c, with the need-ranked vs fit-only arms running
from the first batch, so the owner learns from their own sends whether need evidence matters.

**5.6 Licence placement**

Signal schema, states, tiers, scoring and learning: Apache core (`hunter-ai`), pure Python.
Collectors that use Sellbird or webappanalyzer: `hunter-outreach` (AGPL). extruct (BSD-3) and
opening-hours-py (Apache-2.0) can go in either. Add OSM attribution where hours facts are shown.
