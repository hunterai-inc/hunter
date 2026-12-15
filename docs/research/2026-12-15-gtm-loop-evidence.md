# Evidence for an adaptive GTM loop

Research note, 15 December 2026. Every source was opened on that date unless marked UNVERIFIED.
License readings are the project's reading, not legal advice.

**Starting point.** `target.py` saves one target the owner writes by hand. `find.py` sends it to
Sellbird's discovery, and OSM (Overpass) comes first. `report.measures` already counts replies by
angle and source, but nothing feeds those counts into the next batch. One thing to fix first:
`measures` counts an opt-out as a reply. A learning loop must reward positive replies (sorted
`interested`), not any reply.

## 1. Adapting from small, noisy counts

| Option | License | Fits AGPL / Apache-2.0 | Weight |
|---|---|---|---|
| Python stdlib `random.betavariate` (Beta-Bernoulli [Thompson sampling](https://arxiv.org/abs/1707.02038)) | PSF | both | none |
| [MABWiser](https://github.com/fidelity/mabwiser) 2.7.4 (Aug 2024) | Apache-2.0 | both (Apache-2.0 can go into AGPL-3.0) | numpy, pandas, scikit-learn, scipy, seaborn, joblib |
| [Vowpal Wabbit](https://github.com/VowpalWabbit/vowpal_wabbit) 9.11.9 (Sep 2026) | BSD-3-Clause | both | native C++ wheels, Python 3.10+ |
| [bayesian-testing](https://github.com/Matt52/bayesian-testing) 0.10.0 (Oct 2026) | MIT | both | numpy only |
| [spotify-confidence](https://github.com/spotify/confidence) 4.1.0, includes sequential tests | Apache-2.0 | both | numpy, scipy, pandas, statsmodels, chartify, ipywidgets |
| [confseq](https://github.com/gostevehoward/confseq) 0.0.11 (Jan 2023 on PyPI), anytime-valid intervals | MIT | both | C++ build with pybind11, plus numpy, scipy, pandas, matplotlib |
| [PyMC](https://github.com/pymc-devs/pymc) 6.5.0 | Apache-2.0 | both | heavy (pytensor, arviz and more) |

**Guarding against early false winners.** Evan Miller's [simulation](https://www.evanmiller.org/how-not-to-run-an-ab-test.html)
shows that stopping at the first p < 0.05, checking after every data point, gave false positives
about 26% of the time, not 5%. Fixes: a sample size set in advance, planned checkpoints, or
always-valid inference ([Johari, Pekelis and Walsh](https://arxiv.org/abs/1512.04922)). A bandit
moves traffic gradually instead of declaring a winner.

**What is realistic at 20 to 200 sends per arm.** I checked this with a standard two-proportion
formula and a 400-run simulation (Beta(1,1) priors, one look):

- Detecting 3% vs 6% with 80% power needs about **750 sends per arm**; 1% vs 2% needs about 2,300.
- At 200 sends per arm, a real doubling (3% to 6%) reached 95% posterior probability only **41%**
  of the time. At 100 it was 21%, at 20 it was 3%.
- With two equal arms at 3%, one was wrongly called better at the 95% level in about **8 to 10%**
  of runs at 100 to 200 sends, and that is before any repeated peeking.

So at Hunter's volumes, the honest uses are: tilting the next batch with Thompson sampling while
each arm keeps a floor share; catching **large** failures; and guardrails on bounces and opt-outs.
Contextual bandits (VW, LinTS) need far more data and are not worth their weight here.

## 2. Free or open company data with a website

| Source | Terms for prospecting | Coverage | Limits and cost | Useful fields |
|---|---|---|---|---|
| [Wikidata SPARQL](https://www.mediawiki.org/wiki/Wikidata_Query_Service/User_Manual#Query_limits) | Data is [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing): no restriction | Global, skewed to notable firms. 146,689 items typed directly as "business" have an [official website](https://www.wikidata.org/wiki/Property:P856) (my query; subclasses such as "company" not counted) | Free; 60 s per query, 5 parallel per IP, User-Agent required | website, industry, country, HQ, employees, founded, stock ticker |
| [OpenCorporates](https://opencorporates.com/terms-of-use-2/) | Database under ODbL (attribution and share-alike). Free keys only for journalists, NGOs and academics; companies are not permitted users; bulk extraction and scraping barred | Global registries | [Paid](https://opencorporates.com/pricing/): from £225 a month for 500 calls | registry number, status, address, officers; no website (UNVERIFIED for every jurisdiction) |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) | Free and public; no stated use restriction | US filers | 10 requests a second; a User-Agent with a contact email is required | SIC code, addresses, phone, tickers, EIN. The `website` field was empty even for Apple when I fetched it |
| [UK Companies House API](https://developer-specs.company-information.service.gov.uk/companies-house-public-data-api/reference/search/advanced-company-search) | Free key. Companies House says it places [no rules](https://www.gov.uk/government/publications/companies-house-accreditation-to-information-fair-traders-scheme/public-task-copyright-and-crown-copyright) on how register information is used. OGL v3 for API output is UNVERIFIED | All UK companies | [600 requests per 5 minutes](https://developer-specs.company-information.service.gov.uk/guides/rateLimiting); search returns up to 5,000 | name, number, SIC codes, status, incorporation date, address; **no website** |
| [Common Crawl](https://commoncrawl.org/terms-of-use) + [index](https://index.commoncrawl.org/) | **Forbids** using crawled content to send unsolicited advertising, and harvesting personal information | Billions of pages | Free; asks users not to overload the index | URLs and page text |
| [YC directory](https://www.ycombinator.com/legal) | Terms **forbid** scraping, data mining and commercial reuse. The [yc-oss/api](https://github.com/yc-oss/api) mirror is unofficial and has no license | 6,417 YC companies | n/a | website, industry, team size, location, batch, hiring flag |
| [GitHub organisations](https://docs.github.com/en/rest/orgs/orgs) | The [Acceptable Use Policy](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies) bars using GitHub information to send unsolicited email to its users. Using only an org's website to find a company is a grey area | Software companies | [60 an hour without a token, 5,000 with one](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) | `blog` (website), location, description, public repos |
| [Product Hunt API](https://api.producthunt.com/v2/docs) | **No commercial use** without written permission | Launched products | Unstated rate limits | posts, makers, topics |
| [Greenhouse](https://docs.greenhouse.io/job-board.html) / [Lever](https://github.com/lever/postings-api) boards | Public read endpoints; no stated terms; Lever notes postings can be scraped | Only companies whose board name you already know; there is no list of all boards | Free; may be rate-limited | job title, team, location, description: hiring signals |
| OpenStreetMap ([Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html), [Nominatim](https://operations.osmfoundation.org/policies/nominatim/)) | ODbL; attribution and share-alike; Nominatim forbids systematic area downloads | Local businesses; thin for B2B software | About 10,000 Overpass requests a day; Nominatim at most 1 a second | name, tags, website, address, phone |

## 3. Importing results from other tools

All five offer read access to the account's own results with the owner's key. I found no clause
forbidding an owner from exporting their own campaign results, but I did not read each vendor's
full terms. The terms question is **UNVERIFIED** for all five. Apollo's limits on reusing contact
data that came from Apollo itself are also UNVERIFIED.

- **Instantly** API v2: [`/campaigns/analytics`](https://developer.instantly.ai/api-reference/campaign/get-campaigns-analytics.md)
  returns sent, unique replies (auto-replies excluded), bounces, unsubscribes and opportunities.
  Bearer key.
- **Smartlead**: [`/campaigns/{id}/statistics`](https://api.smartlead.ai/api-reference/campaigns/statistics)
  returns one row per email, with step, variant, sent and reply times, and bounce and unsubscribe
  flags. CSV lead export too. Key in the query string.
- **lemlist**: [lead export](https://developer.lemlist.com/api-reference/endpoints/campaigns/export-campaign-leads)
  as CSV or JSON, filtered by state (replied, interested, bounced, and so on). Limit: 20 requests
  per 2 seconds. The v1 endpoint is deprecated.
- **Apollo**: [sequence search](https://docs.apollo.io/reference/search-for-sequences) returns
  sequence totals (unique delivered, replied, bounced). Paid plan and master key needed. These are
  sequence totals, not per-person results.
- **HubSpot**: the [Sequences API](https://developers.hubspot.com/docs/api-reference/automation-sequences-v4/guide)
  lists sequences and enrollments but documents no reply outcomes. It needs a Sales Hub or Service
  Hub Professional seat. Reply outcomes are UNVERIFIED and would have to come from email events.

**Open source.** [Mautic](https://github.com/mautic/mautic) (GPL-3.0-or-later) can sit beside
the AGPL package but not in the Apache-2.0 brain. [listmonk](https://github.com/knadh/listmonk)
(AGPL-3.0) is an opt-in newsletter tool that tracks views, clicks and bounces, not replies. I found
no open-source ICP scoring project worth reusing: demos, hosted actors, or no clear license
([glsm](https://pypi.org/project/glsm/)).

**Cheapest path:** extend the CSV import to read per-person exports into one shape (domain, step,
variant, sent, replied, positive, bounced, opted out). No keys are needed.

## 4. Reply-rate benchmarks

Each vendor defines "reply rate" differently, so the numbers cannot be compared with each other.

| Source | Type | Method | Reply rate |
|---|---|---|---|
| [Belkins 2026](https://belkins.io/blog/cold-email-response-rates) | Vendor marketing (agency) | 7.5M emails from its own clients in 2025; unique replies ÷ emails sent; auto-replies excluded | 0.45% average; 0.72% at 0 to 10 staff, 0.22% at 10,000+ |
| [Smartlead benchmarks](https://www.smartlead.ai/benchmarks) | Vendor marketing | 850M+ platform emails, Jan to Jun 2026; senders with at least 500 emails | 0.74% typical; top 10% 2.63%. Step 1 1.18%, step 7 0.33% |
| [Instantly 2026](https://instantly.ai/cold-email-benchmark-report-2026) | Vendor marketing | Platform data for 2025; all replies, follow-ups included, ÷ emails sent; auto-replies not stated | 3.43% average; top 10% 10.7%+; 58% of replies from step 1 |
| [Backlinko / Pitchbox 2019](https://backlinko.com/email-outreach-study) | Vendor-partnered content study | 12M link-building outreach emails, not sales | 8.5% |
| [Sahni, Wheeler and Chintagunta, *Marketing Science* 2018](https://gsb.stanford.edu/faculty-research/working-papers/personalization-email-marketing-role-non-informative-advertising) | Academic, randomised | Field experiments at three firms, millions of recipients; marketing email, not cold | Name in subject: opens +20%, leads +31%, unsubscribes −17% |

**What moves reply rates, and how strong the evidence is:**

- **Personalisation.** The only randomised evidence is Sahni et al., and it covers marketing email,
  not cold email. Backlinko's +30 to 33% is correlational, as its author says.
- **Follow-ups.** The vendors agree that follow-ups bring in a large share of replies (42% for
  Instantly, about 59% for Belkins) and that each later step earns less.
- **Volume and reputation.** Smartlead's typical mailbox sends about 14 cold emails a day. Instantly
  advises 5 to 10 a day on new domains and bounces under 2%. Google requires a spam rate under 0.3%
  and SPF or DKIM for [all senders](https://support.google.com/a/answer/81126). Hunter's ramp
  already fits; its 5% bounce pause is looser than Instantly's 2%.
- **Company size.** Belkins reports that small companies reply about three times as often as large
  ones.

For planning, assume a 0.5 to 3% reply rate. At that rate, 100 sends brings 0 to 6 replies.

## 5. Recommendation: Hunter's loop

**The plan object.** This is a new `gtm_plan` event in the append-only log, written only through a preview. It holds:

- id, parent plan, status (proposed, approved or retired) and the preview id;
- **segment**: the source and its filters (for example Wikidata industry and country, Companies House
  SIC codes and region, or OSM tags and city), size band and titles;
- **fit checks** (the existing check set) and the **offer**;
- **angles**: 2 or 3 at most. Each names its pain and proof by fact id, with the buyer quote and
  counts behind it;
- **sequence**: steps, word caps and gaps (today 60/50/30 words, days 0/3/7);
- **arms**: segment × angle pairs. At most 3 are live, each with its Beta counts and an
  allocation share of at least 20%;
- batch size, spend cap, reply window (14 days after the last step), random seed, and the counts
  that justified each choice.

**How it is chosen.** The brain counts and Claude proposes. Counts come from
`hunter_find_patterns` (won, meeting, replied) and won-deal buyer quotes. Claude writes the plan,
and the brain checks that every pain and proof cites a stored fact. Change one dimension at a time
(segment *or* angle) so that results can be traced to a cause.

**How results update it.** When an arm's reply window closes, code adds 1 to α for each positive
reply and 1 to β for every other first email. Opt-outs and bounces are counted separately as
guardrails. The next batch's shares come from Thompson sampling with the logged seed, and the
floor stays. Labels reuse `strong`, `preliminary`, `no clear difference` and `insufficient data`.
Hunter proposes retiring an arm only after 100 or more sends **and** a posterior chance of being
best under 5%. Every change is a new plan version for the owner to approve.

**Safeguards.**

- The owner approves every plan and every plan change through a preview. Allocation is never
  changed silently.
- Batch approval and the six send checks are unchanged. Nothing sends without approval.
- An arm pauses automatically when its opt-outs exceed 2% of 50 or more sends, or its bounces
  exceed 5% of 10 or more. The bounce rule already exists for the whole sender.
- The daily limit and ramp never grow because an arm is "winning".
- Reports state how many arms and plan versions were tried.

**Data sources to add first.**

1. **Imports from other tools** (CSV first, then the Smartlead and lemlist APIs). This brings the
   owner's past outcomes into the loop.
2. **Wikidata SPARQL.** CC0 and free, with a website field: the cleanest any-company source.
3. **Companies House** (UK) and **SEC EDGAR** (US) for registry-grade lists by SIC code. Neither
   gives a reliable website, so a domain-finding step is needed. That step is the weak link: hold
   any company whose domain cannot be confirmed from its own site.
4. **GitHub organisations**, only for sellers to developers, using the website field only.
   **Greenhouse and Lever** boards serve as hiring signals for domains Hunter already has.

Avoid Common Crawl, the YC directory, Product Hunt and OpenCorporates for prospecting, for the
terms reasons above.

**Biggest caveat.** At 20 to 200 sends per arm, Hunter can steer the next batch and catch large
failures, but it cannot show that one plan beats another.
