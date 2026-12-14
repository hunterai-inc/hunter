# A dependable first release — design

**Date:** 2026-12-14
**Status:** draft for the owner's review
**Project:** A of six. The others, in order: B the dashboard, C a self-hosted team server, D live CRM connectors, E other AI apps (Cursor, Codex and others), and F the website, hosted on Vercel. Each one gets its own spec, plan and build.

## 1. Why

Hunter is a revenue engine for businesses of any size. Its core is the ontology, the "second brain". Today it passes its tests, but it has only run on invented companies. It has never been installed by a real person, and it has never run on Windows. It has no published release.

Project A turns today's Hunter into a release that has been proven on real data, so that later projects build on firm ground. Solo owners stay a first-class audience. Bigger companies come later, through the team server (C) and live connectors (D).

## 2. What "done" means

- The owner's own business data has been through the brain, and the hunt has checked about 30 of the owner's real prospects. Hunter made **zero wrong "fits" verdicts**, as the owner judged them.
- Every deferred finding a real owner could notice is fixed, each one with a test that failed first. The rest are listed on a known-issues page.
- The test suites pass on macOS, Windows and Linux. A person has installed Hunter by hand on each of them.
- A security review of every place the outside world reaches Hunter is done, and its findings are fixed or written down with a reason. CI scans dependencies for known vulnerabilities.
- GitHub release **v0.2.0** is built by CI from a tag. It includes the Claude Desktop file, its SHA-256 checksum, and notes taken from the CHANGELOG. Install instructions point at that tag, not at `main`.
- The docs say what was actually tested. They never claim "production ready" or "enterprise grade". The website is not touched.

## 3. Rules that bind every phase

- Customer data stays out of Git. That covers the owner's exports, calls, prospect names, quotes and website text. Committed trial results are counts and timings only.
- Hunter never sends anything itself. CRM access is read-only. During the trial, nothing is approved for sending in Sellbird.
- Secrets live outside the repository. The crawler's user agent never carries the owner's details.
- Whenever Hunter is not sure, cold email waits. Nothing fails open.
- Pushing to GitHub, tagging and publishing need the owner's explicit go-ahead at that moment.
- Sellbird stays pinned at `b9787e43dd06f75fb000b42aab8cd611fd93abb4`. It is never vendored or patched.

## 4. The phases, in order (trial-led)

### Phase 1: fix the known issues a real owner would notice

During the hunt build, 65 small findings were deferred, recovered from that session's record. The table in §8 sorts them. Every row marked **Fix** is built test-first, with a fresh builder and a review per task, the same way as the hunt. Rows marked **Known issue** go on `docs/known-issues.md` in plain words. Rows marked **Done** were fixed by later work and need no action.

*Done when:* every **Fix** row has a test that failed first and now passes, and `docs/known-issues.md` lists every **Known issue** row.

### Phase 2: the real-data trial on the owner's Mac

**Part 1 — the brain.**
- The owner rebuilds and installs the plugin, then loads their own CRM export and any call notes through chat, the way a new owner would.
- They ask the questions a real owner asks: why we win, why we lose, who replies.
- Check 1: every number Hunter gives matches a count the owner can see in their CRM.
- Check 2: every fact's quote really appears in its source.
- Any mismatch is a bug.

**Part 2 — the hunt.**
- The owner sets real checks in chat and approves them through the preview.
- Sellbird runs with email approval on, and no email is approved during the trial.
- Hunter checks about 30 of the owner's real prospects over several heartbeats.

**Judgement.**
- A local review sheet, written outside Git under the scratchpad or `HUNTER_HOME`, lists each company with:
  - Hunter's verdict;
  - the quotes;
  - the page links.
- The owner marks each company agree or disagree, with a short reason for each disagreement.

**What is measured:**
- wrong "fits" verdicts (must be zero);
- wrong "doesn't fit" verdicts;
- how often a company comes back unclear, and why;
- unreadable sites;
- Claude calls used;
- time per heartbeat.

**The benchmark** in `bench/checks` gets its first real run, about 40 calls on the owner's Claude plan. Its result goes into `docs/benchmark.md`.

**Who does what.** Claude writes the trial scripts and the review sheet and reads the results. The owner does the exports, Sellbird's mailbox setup and the agree/disagree marks.

*Done when:* a trial report in `docs/trial-2026-12.md` gives the counts and timings above, with no customer details, and states the wrong-"fits" count.

### Phase 3: fix what the trial finds

Each problem the trial finds gets a test that reproduces it on invented data, then a fix, built the same way as phase 1. A wrong "fits" verdict blocks the release until it is fixed and the affected companies are checked again.

*Done when:* every trial bug is fixed, or recorded as a known issue with the owner's agreement, and the wrong-"fits" count is zero after re-checking.

### Phase 4: Windows and Linux

**Automated tests.** `.github/workflows/tests.yml` gains `windows-latest` for both suites, using the action versions it already uses.

**Questions to answer:**
- Does Sellbird at the pinned commit run on Windows?
- Are Hunter's Windows paths for finding Sellbird correct?

If Sellbird does not run on Windows, the release says plainly that the hunt needs macOS or Linux, while the brain and the chat tools work on Windows.

**Hands-on installs** on Windows and on Linux. Each one:
1. installs the Claude Desktop file;
2. loads the invented demo (`hunter_demo`);
3. asks one question and gets a counted answer.

Windows needs a PC or a cloud machine the owner can reach. Linux can be a virtual machine that Claude scripts.

*Done when:* CI passes on all three systems and both installs are recorded in `docs/roadmap.md`.

### Phase 5: security review

A review by the most capable model covers:

- **Website reading.**
  - A prospect's domain must not be able to point Hunter at the owner's own network: `localhost`, private and link-local addresses, cloud metadata addresses. This holds after DNS lookup and after every redirect. `pages.py` has no such check today.
  - Redirect and site-family rules, size and time limits, robots.txt.
- **Page text inside prompts**, both in the background check and in chat.
- **The send rule and approvals.** No path to "send" without a verified fit on the company's own current website, and no action that runs without its preview.
- **Imported files.** Odd names and paths, very large files, CSV formula injection in anything Hunter writes out.
- **The local store.** What sits on disk unencrypted, and the file permissions.
- **Secrets.** None in the repository, in logs, or in the user agent.

**CI:** a dependency-vulnerability scan of both lock files fails the build on a known vulnerability.

**Docs:** `SECURITY.md` explains in plain words what Hunter protects and what it does not. For example, the data is an unencrypted file protected by the computer's login.

*Done when:* every finding is fixed test-first, or recorded with a reason, and the scan runs in CI.

### Phase 6: the release

**One version number.** Hunter (`pyproject.toml`), the Claude Desktop manifest (`manifest.json`) and the connector (`connector/pyproject.toml`) all carry `0.2.0`. A test fails if they differ. The MCP server reports that version in its server info; today the field is empty.

**The release workflow.** Pushing tag `v0.2.0` triggers it. It:
1. runs both suites on all three systems;
2. builds `dist/hunter.mcpb` with `scripts/build_bundle.py`;
3. writes `hunter.mcpb.sha256`;
4. takes that version's CHANGELOG section as the notes;
5. publishes the release with GitHub's own token. Only this job gets `contents: write`.

**Pinning.** The hunt skill's install command and the Claude Code marketplace entry point at the `v0.2.0` tag.

**Docs.**
- "No release is published" and "not yet installed by a real user" become what is now true.
- The README and roadmap "tested on" lines state the systems, the trial counts and the benchmark result.

*Done when:* the owner approves the push and the tag, CI publishes the release, and the Claude Desktop file downloaded from the release page installs and answers a question.

## 5. Not in this project

- The dashboard (B), the team server (C), live CRM connectors (D), and packaging for other AI apps (E).
- The website, including hosting it on Vercel (F).
- PyPI publishing and the Claude Desktop extension directory. The owner chose a GitHub release only for now. PyPI is likely to come back with project E.
- Any change to Sellbird.

## 6. Risks

- **Sellbird on Windows.** It may not run there, which limits the hunt to macOS and Linux for this release.
- **The trial may find a wrong "fits".** That is the point of the trial, but it can lengthen phase 3.
- **The owner's own data may be small or unusual.** The brain's checks then prove less. The trial report says how many deals, people and calls went in.
- **Benchmark and trial runs use the owner's Claude plan.** The total is about 40 calls for the benchmark, plus one call per company checked.

## 7. Testing approach

Every code change is test-first: write the test, watch it fail for the stated reason, fix, watch it pass. Each phase ends with both suites green. Tests never reach the internet or the real Claude CLI. Real network and CLI use happens only in the trial and the benchmark, run on purpose by the owner.

## 8. Deferred findings, sorted

Lines come from the hunt build's ledger. Lines that end mid-sentence were cut off in the recovered record. Phase 1 starts by reading the full line from that session's transcript at `/Users/avibedi/.claude/projects/-Users-avibedi-Desktop-hunter/ccf20ba6-4711-4b22-8e93-6881fc6a187b.jsonl`.

### Fix (a real owner could notice)

| # | Finding | Why an owner notices |
|---|---|---|
| 1 | One company whose prompt always times out stalls checking for everyone (fixed order), and `except TimeoutError` around `check_one` also catches inner timeouts | No other company is ever checked |
| 2 | A trailing-slash URL mismatch makes a true answer unclear | Good companies held |
| 3 | `likely_links` drops bare-host links on a `www` site; the `LIKELY` pattern is loose and document order can crowd out booking and team pages | Wrong "unclear" |
| 4 | An unreadable robots.txt on a subpage's host aborts the whole read | Whole site unclear for one page |
| 5 | `_get` collapses 404, PDF, oversize and timeout into one message | Vague reason shown |
| 6 | No maximum question length; Sellbird cuts the hold reason at 300 characters | Quote missing from the reason |
| 7 | Every set change re-checks all companies, pausing cold email for a long time on big lists; `drop` and `make_nice` could carry readings over | Outbound stalls |
| 8 | `hunter_leads` recomputes the ranking 5–6 times, and every metric or rows call recomputes it | Slow on big lists |
| 9 | `validate()` raises AttributeError instead of a sentence; `fit()` raises KeyError on a partial dict | Code errors in chat |
| 10 | Malformed row references return 0 rows instead of an error | Silent wrong answer |
| 11 | A stale "paused" status persists when no companies are left to check | Misleading banner |
| 12 | `gate.rule` runs blocking sqlite calls inside Sellbird's event loop | Sellbird stalls up to 5 s |
| 13 | Expired previews stay pending, and a sync event is logged every heartbeat | Store grows without end |
| 14 | Answers recorded from chat can quote old-domain pages, and a person-confirmed "yes" from an old website survives a domain change | Fit on a site that is no longer the company's |
| 15 | The skill and the preview docstring never list a check's fields; copied pattern candidates reappear | Claude gets checks wrong |
| 16 | The skill lets Claude run `sellbird connect` and Sellbird setup without saying what each step changes | Owner surprised |
| 17 | The MCP server reports an empty version in its server info | Shown in AI apps (phase 6) |
| 18 | A folder import skips CSV files in subfolders quietly, and does not read semicolon-separated CSV | Data missing, common outside the US |
| 19 | `rows_skipped_on_import` sums every import ever run, not the latest | Wrong number |
| 20 | A conversation whose facts were all refused stays first in the queue | Reading stalls |
| 21 | A preview binds the text, not the file, so a file edited between preview and apply is still written | Approval not of what is written |
| 22 | The truncated earlier-project lines: "on a phone the quote column in the…", "Sellbird status…", "a column that restates the outcome (such as…", "README gives…", "the text report omits…" | Read in full first; fix if user-visible, else known issue |

### Known issue (no owner-visible effect; listed in docs/known-issues.md)

- **Test gaps:**
  - Task 1 writer-wait tests;
  - Task 2 `record_check` cases;
  - Task 3 cases;
  - Task 4 failure and expiry tests;
  - Task 5 rank cases;
  - Task 6 decline never run to success, and released references comparing 0 with 0;
  - Task 7 thin tool tests;
  - Task 9 paused and budget paths;
  - Task 10 gaps;
  - unused imports.
- **Edge cases with a safe outcome:**
  - the first WAL switch racing another process;
  - `record_answers` leaving `clear_checks` uncommitted if it raises;
  - `run()` masking the original error if its own logging fails;
  - an outbox item with no id logged as `outbox:`;
  - a cancel holding when there is no check set;
  - the sync not being interruptible.
- **Politeness extras:** no robots `Crawl-delay`, and the one-request-a-second gap is not shared across concurrent reads.
- **Benchmark scoring:** either-direction quote overlap.
- **`conftest` `setdefault(SELLBIRD_HOME)`:** fixed if cheap, because it can point tests at a developer's real Sellbird.
- **The preview digest:** an unkeyed hash, a typo guard. The docs must not call it tamper-proof.
- **Code tidiness:** a parameter shadowing a function, `record()` flattening text per item, and quote length checked before spacing is normalised.
- **For the security review (phase 5), not here:**
  - the site-family rule accepting a parent suffix;
  - page delimiters that page text can imitate.

### Done (fixed by later work)

- A confirmed fact now beats a newer extracted one.
- A release outranking a recheck is reworded in the previews.
- "Sixteen tools" and "four skills" in the docs.
- The shared-host lists are unified.
- The send-rule docs now match the code.
- A cancel now wins over a missing website.
- The `hunter_lead` 15,000-character cut is stated.
- `hunter@main` gets pinned in phase 6.
