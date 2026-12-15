# Evidence for Hunter's prediction engine

Date: 2026-12-15. A research note, not a design, for (a) the chance an open deal is won and
(b) the chance a prospect replies to, or books a meeting from, cold email. Every source was
opened on this date unless marked UNVERIFIED.

## 1. Public datasets with real outcomes

| Dataset | License (as the page states it) | Size | Outcome | How Hunter could use it |
|---|---|---|---|---|
| [Bohanec et al. B2B sales](https://www.salvirt.com/research/b2bdataset/) | **None stated** | 448 deals, 22 attributes plus `Status` | won or lost; the papers call the data real and anonymised | The closest public match to a small CRM. Can be fetched at benchmark time, never stored in the repository |
| [Maven "CRM Sales Opportunities"](https://mavenanalytics.io/data-playground/crm-sales-opportunities) | Public Domain | About 8,800 opportunities in 4 tables ([project page](https://mavenanalytics.io/guided-projects/sales-pipeline-analysis)); the playground page says 499 records and 25 fields | **Fictitious** company | Its dates allow time-ordered and as-of tests. Not evidence of real accuracy |
| IBM Watson "Sales Win Loss" ([mirror](https://raw.githubusercontent.com/vkrit/data-science-class/master/WA_Fn-UseC_-Sales-Win-Loss.csv)) | **None found**; the original IBM link no longer works | 78,024 rows ([Dataquest](https://www.dataquest.io/blog/sci-kit-learn-tutorial/)), 19 columns, 8.9 MB | Real or synthetic: UNVERIFIED | A leakage test: several columns are measured at close |
| [UCI Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing) | CC BY 4.0 | 45,211 calls (41,188 in the version with added features), May 2008 to Nov 2010 | Real outbound phone campaigns; outcome is whether the client subscribed | The best licensed stand-in for outreach response. Its rows are in date order |
| X Education leads ([Kaggle](https://www.kaggle.com/datasets/ashydv/leads-dataset), [HF subset](https://huggingface.co/datasets/shawhin/lead-scoring-x)) | Kaggle lists it as "Unknown" | 9,240 leads, 37 columns (counts from third-party write-ups) | `Converted`; real or synthetic: UNVERIFIED | Do not use until the license is clear |
| [B2B Cold Email Benchmark 2026](https://huggingface.co/datasets/emailmarketingdataset/B2B-Cold-Email-Benchmark-Dataset-2026) | CC BY 4.0 | Aggregate rates only; the repository holds only a README | Campaign-level and vendor-sourced | A sanity check on base rates, not for training a model |
| [Gong Call Playbook](https://huggingface.co/datasets/gong-io-research/call-playbook) | Custom: non-commercial research only, not in products | 5 tasks × 400 snippets from 50 real calls | Whether a concept is present, not deal outcomes | Its tasks match Hunter's fact types, but the licence rules it out |
| [Persuasion for Good](https://convokit.cornell.edu/documentation/persuasionforgood.html) | Apache-2.0 (ConvoKit page) | 1,017 dialogues | Real donations by crowdworkers | A licensed check of whether facts read from a conversation predict its outcome. Not sales |
| [SaaS sales conversations](https://huggingface.co/datasets/DeepMostInnovations/saas-sales-conversations), [LeadForge](https://huggingface.co/datasets/shaypal5/leadforge-lead-scoring-v1) | Apache-2.0; MIT | 1K to 100K | **Synthetic** (the first was written by GPT-4) | Plumbing tests only, never an accuracy claim |
| Avocado email ([paper](https://www.microsoft.com/en-us/research/publication/characterizing-predicting-enterprise-email-reply-behavior/)) | LDC licence; terms UNVERIFIED because the catalogue was down | 279 accounts (UNVERIFIED) | Real reply behaviour | Not redistributable. Only cite it. [Enron](https://www.cs.cmu.edu/~enron/) names no licence and is not outreach |

Notes:
- **Bohanec:** the [CROR 2017 paper](https://hrcak.srce.hr/file/285662) confirms 448 instances and 22 features. The site's CSV link now serves a 102-byte placeholder, and no mirror was found. Treat it as unavailable until the authors confirm the file and terms.
- **IBM Win Loss:** columns such as "Total Days Identified Through Closing" and "Sales Stage Change Count" are known only once a deal ends. Published accuracies of 76 to 82% use them, so they say nothing about open deals.
- **Bank Marketing:** `duration` is the length of the last call, known only afterwards, so it must be dropped. This is my reading of the field's definition; the UCI page gives no warning.
- **Not found:** any public, licensed dataset of individual cold emails with real reply labels, or of call transcripts with real won/lost labels. Reply prediction must be benchmarked on stand-ins and on each company's own Sellbird history.

## 2. Methods and libraries

Hunter supports Python 3.11. The current releases of numpy (2.5.5), scipy (1.18.1) and scikit-learn (1.10.0) require Python 3.12 or newer, according to their PyPI metadata. Adding any of them would mean pinning older releases or dropping 3.11.

| Method | Library | License | Weight (runtime dependencies from PyPI) |
|---|---|---|---|
| L2 (ridge) logistic regression, Platt and isotonic calibration, Brier score, log loss, calibration curves, `TimeSeriesSplit` | [scikit-learn](https://scikit-learn.org/stable/modules/calibration.html) | BSD-3 | numpy, scipy, joblib, threadpoolctl, narwhals |
| Beta-binomial priors | scipy.stats (BSD-3); PyMC for full hierarchies | BSD-3; Apache-2.0 | numpy; PyMC is heavy (pytensor, arviz). The Beta posterior is closed-form, so pure Python suffices |
| Venn-Abers calibration ([Vovk & Petej](https://arxiv.org/abs/1211.0025)) | [venn-abers](https://github.com/ip200/venn-abers) | MIT | numpy, scikit-learn, pandas |
| Conformal prediction | MAPIE; [crepes](https://github.com/henrikbostrom/crepes) (Mondrian too) | BSD-3; BSD-3 | numpy, scipy, scikit-learn; numpy, pandas, scipy |
| Time-to-close (Kaplan-Meier, Cox) | [lifelines](https://lifelines.readthedocs.io/) | MIT | numpy, scipy, pandas, matplotlib, autograd, formulaic |
| Calibration toolkit | netcal | Apache-2.0 | torch, pyro, gpytorch: far too heavy |
| Sample-size criteria | pmsampsize (R) | **GPL-3** | Reimplement the published formulas; do not port the code |

All the licences above are compatible with Apache-2.0 except pmsampsize's.

At Hunter's scale:
- scikit-learn's guide says isotonic calibration overfits small datasets and needs roughly 1,000 samples to match sigmoid. Below that, use Platt scaling or none.
- The same guide warns that a lower Brier score does not by itself mean better calibration, because Brier mixes calibration with discrimination. Report both.
- Venn-Abers gives a probability interval, an honest form of "uncertain". Its guarantee assumes exchangeable data, which deals ordered in time are not.

## 3. Published evidence

**Accuracy on real B2B pipelines.**
- [Rezazadeh 2020](https://www.mdpi.com/2571-9394/2/3/15) (*Forecasting*, peer-reviewed): 25,578 closed opportunities at one consulting firm, 58% won. A gradient-boosting ensemble scored 0.83 accuracy on a later validation set of 846 deals; the probabilities reps had entered scored 0.63. The reps did slightly better on money-weighted accuracy (0.77 against 0.75).
- [Zahid et al. 2021](https://arxiv.org/abs/2109.06815) (preprint, IBM tenders): about 85% accuracy and an average AUC of 0.94 after handling class imbalance. Sample size UNVERIFIED.
- [Yan et al. 2015](https://arxiv.org/abs/1502.06229) (IBM) names scarce, noisy B2B data and a fast-changing market as the obstacles.

**Small samples.**
- [Bohanec et al. 2017, CROR](https://hrcak.srce.hr/file/285662): on the 448-deal set, reliably finding the single most important feature took a median of 355 deals (79% of the data). Rankings of which feature "matters" are unstable at this scale. Upselling and the client came out on top.
- [van Smeden et al. 2019](https://doi.org/10.1177/0962280218784726): "10 events per variable" is not a good rule. Out-of-sample performance depends on the number of predictors, the total sample size and the share of outcomes.
- [Riley et al. 2020, BMJ](https://doi.org/10.1136/bmj.m441) sets formal sample-size criteria; the full text was blocked, so their details are UNVERIFIED. By plain binomial arithmetic (mine, not the paper's), estimating a 50% base rate within ±5 points takes about 385 decided outcomes.
- [Van Calster et al. 2019, BMC Medicine](https://doi.org/10.1186/s12916-019-1466-7): a precise calibration curve needs about 200 cases with the outcome and 200 without. With fewer, report only the calibration intercept and slope.

**What predicts wins.**
- Gong Labs (**vendor marketing**, [page](https://www.gong.io/resources/labs/army-of-champions-is-must-now-theres-data-to-prove-it/)): won deals averaged 8.22 email participants against 3.38 for lost deals. The page does not say whether it controls for deal length. Longer deals gather more people, so a feature counted at close leaks the outcome. Hunter must count contacts as of the prediction date.
- This search found no peer-reviewed study giving win drivers that generalise across companies. That is a reason to learn each company's drivers from its own data and to shrink them hard.

**Cold email.**
- [Sahni, Wheeler & Chintagunta 2018](https://econpapers.repec.org/RePEc:inm:ormksc:v:37:y:2018:i:2:p:236-258) (*Marketing Science*, randomised field experiments): putting the recipient's name in the subject line raised opens from 9.05% to 10.80% and leads from 0.39% to 0.51%.
- Hunter.io's [State of Cold Email](https://hunter.io/the-state-of-cold-email) (**vendor**, not this project): 31M emails sent in 2025; the reply definition and controls are not stated. Replies averaged 4.5%, and 3% for sales sequences. They rose with personalisation (3.6% to 5.6%), smaller lists and up to three messages.
- [Yang et al., SIGIR 2017](https://www.microsoft.com/en-us/research/publication/characterizing-predicting-enterprise-email-reply-behavior/): past interaction between sender and recipient, content and timing all predict replies. Figures not verified.

What this means in practice: at a 3% reply rate, 1,000 sends give about 30 replies. Reply prediction needs far more volume than deal prediction, and segment-level rates will usually be "insufficient data".

## 4. Recommendation for version 1

**Model.** Pure Python, with no new runtime dependency, in a new module `src/hunter/predict.py`. Build it in three tiers and always show the simplest tier that has data:
1. **Base rate.** Beta(1,1) posterior mean with a 90% interval. Shown whenever there are any decided outcomes.
2. **Shrunk segment rates.** An empirical-Bayes Beta-binomial: each segment's rate is pulled toward the base rate, with a prior strength fitted by maximum likelihood. This extends `analyze.win_loss` from counts to estimates with intervals.
3. **Ridge logistic regression.** Fitted by Newton's method (IRLS) in about 80 lines. The penalty is chosen by time-ordered cross-validated log loss. Without Platt or isotonic recalibration, but with calibration reported. scikit-learn can sit in the `dev` group to cross-check the fit in tests.

**Features**, all computed as of the prediction date from the event log, never from the deal's final state:
- **For deals:** amount band; company-size band; industry and lead source, with rare values pooled into "other"; days open; interactions in the last 30 days; the number of `deal_contact` links; and, for each fact type, whether the deal has one: an `objection`, a named `competitor`, a `buyer_role` that is a decision-maker, a `pain`, a `decision_criterion`. Values flagged `strong` by `analyze.patterns` on training data only may enter as indicators. Exclude anything `OUTCOME_LIKE`, the stage when the deal closed, and facts from conversations dated after the cutoff.
- **For replies:** company-size band, industry, the contact's role, whether the fit check passed, whether the email was personalised, the sequence step, and the sending domain.

**Minimum data**, counted in decided outcomes, with "minority" meaning the rarer of yes and no:
- Under 20, or a minority under 5: "not enough data". Counts only, which matches today's `MIN_N`.
- 20 to 99 with a minority of at least 10: tiers 1 and 2.
- 100 or more with a minority of at least 25: tier 3, with at most minority ÷ 10 features (a cap, not a rule of thumb).
- A calibration curve is shown only at 200 yes and 200 no. Below that, show the calibration intercept and slope.
- Replies: the same rules, counted in replies. Count a prospect as "no reply" only after 14 days without one.

**Backtest.** Use rolling origins on close dates. For each monthly cutoff, train on deals decided before it, rebuild the features of deals open at that moment, and score them once they resolve. Deals still open at the end are reported as unresolved, not dropped. Time-to-close with lifelines can wait for a later version. Report:
- Brier score and log loss;
- **Brier skill against two baselines**, the base rate and the historical rate for the deal's stage (which needs stage history rebuilt from the event log);
- AUC;
- calibration intercept and slope;
- bootstrap 90% intervals for each figure.

If the interval on Brier skill includes 0, the tool says the model is no better than the base rate, and shows the base rate.

**Honest reporting.** Every prediction carries its tier, its interval, the counts behind it, the backtest's Brier skill and calibration, and one label: `insufficient data`, `estimate` or `backtested`. Probabilities are shown in steps of 5 points. Hunter never says "will close" or names a feature as the cause, under the same rule that already bans "proven" and "drives".

**Benchmark** (`bench/predict.py`):
1. **The `hunter.sample` generator** extended with known true probabilities, so calibration error is measured exactly. Measure at 30, 60, 120 and 300 deals; this is the main check.
2. **UCI Bank Marketing**, CC BY 4.0, real and in date order, with `duration` dropped. Subsample it to 50, 100, 200 and 400 decided outcomes for a learning curve at CRM scale.
3. **Maven CRM**, public domain and fictitious, for as-of feature tests and survival tests.
4. **IBM Win Loss**, as a leakage test: the backtest must flag that its close-time columns make performance look better than it is.
5. **Bohanec B2B**, once the file and terms are confirmed. Fetch it at run time and never store it in the repository.

## Biggest caveat

Most companies Hunter serves will sit at tier 1 or 2. With dozens of deals, the backtest's own error bars are wider than any gain a model could show, and calibration can be checked only coarsely. The honest product is usually a base rate with an interval, plus the patterns Hunter already finds. Version 1 should be judged on how reliably it says "not enough data", not on accuracy.
