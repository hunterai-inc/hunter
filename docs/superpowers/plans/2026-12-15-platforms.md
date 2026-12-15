# Sub-project 5: working with other outbound and inbound tools — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner can import past results from Instantly, Smartlead, lemlist, Apollo, HubSpot sequences or a generic layout, and a file of inbound leads, from CSV files in chat; each becomes deals, people and companies labelled with their source, counted apart from Hunter's own sends; an opt-out or bounce found in an import stops Hunter's own emails; and the owner can export an approved GTM plan's leads and emails as a CSV in a named tool's upload layout, which Hunter then never sends itself.

**Architecture:** One new brain module, `src/hunter/platforms.py` (Apache-2.0), holds the layouts, the value tables, both imports, and the read side other modules use: `blocked`, `exported`, `history` and `contacted`. `ingest.import_path` hands it a file it recognises or a file named with kind `outbound` or `inbound`. `analyze` gains `counted_by_source` and a `source` filter. One new outreach module, `outreach/hunter_outreach/export.py` (AGPL-3.0), is the previewed `export_campaign` action. Check 2 in `sendcheck.py` and a step in each sender cycle (`sender.imported_stops`) turn imported opt-outs and bounces into stops through the paths Hunter's own opt-outs already use. No new tool, no new table, no new dependency.

**Tech Stack:** Python 3.11+, uv, SQLite (`json_extract`), standard-library `csv`, `json` and `re`, `mcp>=2,<3`, pytest (with `pytest-asyncio` in the outreach suite, as today), Sellbird at its pinned commit through `sb.py` only.

**Spec:** `docs/superpowers/specs/2026-12-15-platforms-design.md` (binding). Evidence: section 3 of `docs/research/2026-12-15-gtm-loop-evidence.md`.

## Global Constraints

- No model and no network in `src/hunter`. Every import runs there, from a file on the owner's computer. Export writes local files. `tests/test_no_network.py` keeps holding.
- Sellbird is reached only through `outreach/hunter_outreach/sb.py`. `src/hunter` never imports it.
- The tool lists are a contract and do not change: twenty-three brain tools (`tests/test_mcp.py`) and nineteen outreach tools (`outreach/tests/test_mcp.py`). The spec's "twenty-one and seventeen" predate the prediction and GTM tools. `hunter_import`, `hunter_win_loss` and `hunter_find_patterns` grow parameters; `export_campaign` is an outreach action, not a tool.
- Counting is code. Every number comes from `platforms`, `analyze`, `query` or outreach's `report`.
- The event log is append-only. New events: `platform_import` (counts only, logged only when something was new or changed), `do_not_contact_added` (once per address, ever), `campaign_exported` and `campaign_export_failed`.
- Imported history is labelled with its source and never mixed silently with Hunter's own sends: `plan.counts` and `predict.prospect_units` read only Hunter's own outreach events and are not changed; `hunter_find_patterns` and `hunter_win_loss` return `counted_by_source` every time.
- An unknown column, status, flag or outcome is reported with its count, never guessed. **Every vendor column name, status value and upload column is UNVERIFIED** and is marked so in code and docs. None is confirmed by public vendor docs in this plan.
- Opens and clicks are never read.
- Hunter writes nothing to another outbound tool and sends nothing through one. Hunter sends zero emails to anyone it exported.
- Customer data stays out of Git. Fixtures are invented, on `.example` domains and the free-mail domains Hunter already lists, under `tests/fixtures/platforms/`. No real export is committed, and the owner's in-chat trial (spec §2) records column names and counts only.
- The demo refuses every import and export, as it does today.
- Labels stay `strong`, `preliminary`, `no clear difference` and `insufficient data`. No "production ready", no "enterprise grade", no claim that another product lacks a feature. Marketing says import and export, never "integrates with", "syncs with", "runs" or "controls".
- The website never names Sellbird or Palantir.
- `uv run pytest -q` and `uv run --project outreach pytest -q outreach/tests` pass after every task. `uv run python bench/run.py --seeds 20` and `uv run python bench/predict/run.py --quick` print the same numbers as before Task 7 (timings aside).
- Never point `HUNTER_HOME` inside the checkout. Tests use the `con` fixture's temporary home.
- Commits start with `feat:`, `fix:` or `docs:`, are signed off (`git commit -s`), and end with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work happens on branch `revenue-engine` in this repository, and on the website repository's own `revenue-engine` branch for Task 13. No task pushes. Leave `docs/superpowers/` as it is.

## Review Focus

1. **An export saved by a European spreadsheet** (semicolons, a byte-order mark, Windows line endings) must import with the same counts as the comma file. Test in Task 3 (`test_an_export_saved_by_a_european_spreadsheet_imports_the_same`).
2. **An address in another case or with spaces** (`  Ben@NorthWind.example `) must be the same contact Hunter emailed, and its opt-out must stop the lower-case address. Test in Task 4 (`test_an_address_in_another_case_or_with_spaces_is_the_same_person`).
3. **A send date Hunter cannot read** (`3/2/2026 9:15 AM`) must be reported, and the row's readable status must still count it as sent. Test in Task 3 (`test_a_date_hunter_cannot_read_is_reported_and_the_status_still_counts`).
4. **One person in two campaigns of one file** must be one contact with two deals, counted once as a person and twice as people-in-campaigns. Test in Task 3 (`test_one_person_in_two_campaigns_is_one_contact_with_two_deals_and_counted_once`).
5. **Exporting the same plan twice** must find no lead the second time (the drafts were cancelled) and say why, never writing an empty file. Test in Task 11 (`test_exporting_the_same_plan_again_finds_no_lead_and_says_why`).

## Rulings this plan makes (spec silent, ambiguous or overtaken)

- **Export uses the real GTM plan object.** The spec allowed the saved target as a fallback; the plan object exists (`outreach/hunter_outreach/plan.py`). `plan_id` must be the approved plan (`plan.current`). A lead is one person's three drafts, still `pending_review`, logged by `outreach_draft` with `plan_version` equal to the current version and an arm that is live now (`plan.drafted_arms`, `plan.live`). The preview binds the plan's event id and version, so a new version or a retire makes the run refuse.
- **Imported history and the GTM loop.** The GTM spec lists "importing results from other outreach tools" as out of scope and rules nothing on it, so this plan keeps the loop as it is: `plan.counts` is not changed and reads only Hunter's own `outreach_sent`, reply, opt-out and bounce events. Imported history never enters an arm's counts, its alpha and beta, a split or a guardrail. Results of an exported plan, once imported, are shown beside the plan in `outreach_report`'s `sent_by_another_tool.exported_plans`, by plan version and arm, and never added to it. A test pins `plan.counts` unchanged after an import that includes an exported person (Task 9).
- **Imported history and predictions.** The prediction spec defines prospect units as people emailed from Hunter (outreach events) and deal units as every deal, with `source` (the deal key's prefix) as a feature. This plan follows it without change: imported sends never become prospect units (a test pins `predict.prospect_units` unchanged by imports, Task 7); imported deals enter deal units like Sellbird's (a replied outbound deal is open, a never-replied one has outcome `none` and is skipped, an inbound lead is won, lost or open), each carrying its source (`instantly`, `inbound` and so on), which is how they can be told apart or left out. The fields that restate an imported outreach result (`interested`, `bounced`, `unsubscribed`, `reply_step`, `steps_sent`) join `predict.OUTCOME_NAMES`, so the leakage guard excludes them (rule 1).
- **The opt-out path is Sellbird's suppression list plus check 2, not the outreach settings.** The owner's `do_not_contact` list in `outreach_settings` changes only through a `save_outreach_settings` preview, and the brain, where imports run, cannot reach Sellbird. So: the brain logs `do_not_contact_added` for each opt-out and keeps bounces in the stored rows; `platforms.blocked(con)` reads both. Check 2 (`sendcheck.person`) cancels an email to a blocked address through the new `sendcheck.stop_reason`. In every sender cycle, after the inbox is read and before any send, `sender.imported_stops` adds each blocked address to Sellbird's suppression list with `st.add_suppression(..., reason "opted_out" or "bounced", source "import:<tool>")` (the list Hunter's own opt-outs and bounces already use, which check 2's `is_suppressed` reads), and cancels approved emails to it with `sb.cancel_approved`, only while they are still approved.
- **An exported address is a stop too.** Spec §2 requires zero sends to anyone exported. `stop_reason` also returns "The address was exported to <tool> for plan <n>", so check 2 cancels, `imported_stops` cancels, and the approval preview leaves the person out. No one can override a stop or an export; only an imported reply can be overridden, by naming the address in `include` (approval and export).
- **Exported drafts are cancelled all or none, with a new `sb.cancel_drafts`.** They are `pending_review`, not approved, so `sb.cancel_approved` does not fit. `cancel_drafts` is its sibling in `sb.py`: one conditional `UPDATE`, rolled back unless every draft was still waiting.
- **The run order.** The action's `_apply` only records. The run is the action's hook, `export.after_run`: it checks the preview's binding again, writes the CSV, the sequence file and the do-not-contact file (the spec lists that file fourth; it is written with the other two, before the cancel, so a failure removes all three), cancels the drafts, then logs `campaign_exported`. Any failure before the cancel deletes the files written and logs `campaign_export_failed`.
- **Signatures.** A signature is groups of names; each group needs one column present. A group may hold the field's synonyms (Instantly's "Campaign" or "Campaign Name"). The spec's Apollo signature (Email + Sequence + Replied or Email Bounced) also matches a HubSpot sequences file with a Replied column, so Apollo is ruled out when "Enrollment status", HubSpot's own column, is present.
- **Matching** ignores case, spaces at either end, and `_` or `-` against a space. camelCase is not split, so `firstName` matches `firstname` but not `first name`.
- **Values beyond the spec's tables.** An auto-reply status overrides a replied flag (counted as a disagreement), because a reply count includes auto-replies. Interested, like meeting, counts only for someone who replied. A row with no status and no send date is not counted as sent. A row with an unreadable status is stored and counted under `unreadable`, and only its explicit bounce or unsubscribe flag is used, so a stop is never lost to an odd status. A column of reply text ("Reply Text", "Reply Body", "Reply Message") is ignored with the reason "reply text is not read in this version".
- **Non-email steps.** No column in §7 names a step's channel, so a LinkedIn or call row cannot be told apart from an email row; a channel column is reported as unknown, and the owner is asked.
- **Counts.** Outcome counts (`sent`, `replied`, `interested`, `meetings`, `bounced`, `unsubscribed`, `auto_replies`) are per person per campaign, one per possible deal; `people` counts distinct addresses. `steps_sent` is the highest step among sent rows; `reply_step` the lowest replied step.
- **Identities.** An outbound row is `<campaign slug>:<email>:<step>` under source `<tool>` and kind `outbound`; its deal is `<tool>:<campaign slug>:<email>`. An inbound row is `<email, else domain, else company name key>:<date>` under source and kind `inbound`; its deal is `inbound:<same>`. The stored payload keeps the row as read (`row`) and Hunter's reading of it (`read`), so an owner's new `outcomes` mapping changes the hash and updates the deal.
- **Inbound outcomes.** "nothing decided", "booked a meeting" and "no meeting" leave the deal `open`; an unreadable outcome leaves it unset. An explicit won column of "no" does not mean lost. A lead whose company already has a deal whose key does not start with `inbound:` counts towards the double-count warning.
- **Export folder.** The default `<workspace>/exports/` is created; a folder the owner names must exist. The do-not-contact file lists the owner's settings list, the outreach records' suppression list and `platforms.blocked`.
- **`include`** is a list of addresses on `approve_emails` and `export_campaign`, matched without case.
- **Not built here:** a status line in `hunter_status` for imports (the spec asks for none); the first build task the spec describes (checking names against a real export) is the owner's in-chat trial after Task 13, since no real export may enter the repository.

## Before you start

This plan was written and tried against `revenue-engine` at `b073e59` (the ontology build's Tasks 1 to 14 and its fixes). It runs after the ontology build has finished.

- [ ] **Step 1: Check the starting point**

Run:

```bash
git switch revenue-engine
git status --short
uv run pytest -q
uv run --project outreach pytest -q outreach/tests
```

Expected: a clean tree and both suites passing. If either suite fails, stop and tell the owner; this plan does not fix the ontology build.

**Shared files and merges by hand.** The ontology build changed `src/hunter/ingest.py`, `src/hunter/mcp_server.py`, `src/hunter/analyze.py` and every guide. This plan's edits to them are small and anchored on lines that build left in place:

- `ingest.import_path`: its signature gains `layout` and `outcomes`; one dispatch line goes right before `    if path.is_file():`; the folder loop gains three lines after its `for file in sorted(...)` line and four after `imported = [import_csv(...)]` (Task 6). If `import_path` has changed again, make the same four insertions by hand at those places.
- `mcp_server.py`: `hunter_import`, `hunter_win_loss` and `hunter_find_patterns` only (Tasks 6 and 7).
- `analyze.py`: `DEAL_SKIP`, the deal query in `deals`, `_overall`, and the first line of `win_loss` and `patterns` (Task 7).
- The guides (Task 12) gain new sections before stable headings (`## Sellbird` in `connecting-your-data.md`, `## What outreach does not do yet` in `outreach.md`) and one row or line in each table or list named; if a sentence quoted in a "replace" has moved, make the same change where it now is.

## File structure

```
src/hunter/
  platforms.py     new: layouts and detection; columns and values; outbound import; stops, history and exports;
                   inbound import; import_path
  ingest.py        import_path hands recognised files and kinds outbound and inbound to platforms
  analyze.py       DEAL_SKIP; counted_by_source; from_source; source on win_loss and patterns
  predict.py       OUTCOME_NAMES gains the imported outreach results
  mcp_server.py    hunter_import(layout, outcomes); hunter_win_loss and hunter_find_patterns(source)
outreach/hunter_outreach/
  sendcheck.py     stop_reason; check 2 cancels on it
  sender.py        imported_stops, in every cycle before any send
  batch.py         left_out; preview(include); also_contacted
  drafts.py        context: also_contacted
  report.py        measures: sent_by_another_tool (other_tools)
  export.py        new: export_campaign (selection, upload layouts, files, preview, run)
  sb.py            cancel_drafts
  registry.py      export in MODULES
  mcp_server.py    export_campaign in OUTREACH_ACTIONS; outreach_preview routes it; approve_emails include
tests/
  fixtures/platforms/   instantly.csv, smartlead.csv, lemlist.csv, apollo.csv, hubspot-sequences.csv,
                        generic-outbound.csv, inbound.csv
  test_platforms.py     new
outreach/tests/
  test_export.py        new
  test_sendcheck.py, test_sender.py, test_batch.py, test_drafts.py, test_report.py, test_counts.py   added tests
docs/*.md, skills/*/SKILL.md, CHANGELOG.md, AGENTS.md   Task 12
README.md, ../website/index.html, ../website/brand/index.html   Task 13
```

---

### Task 1: The layouts, the fixtures, and recognising another tool's export

**Files:**
- Create: `src/hunter/platforms.py`
- Create: `tests/fixtures/platforms/instantly.csv`, `smartlead.csv`, `lemlist.csv`, `apollo.csv`, `hubspot-sequences.csv`, `generic-outbound.csv`, `inbound.csv`
- Create: `tests/test_platforms.py`

**Spec:** §7 "How a layout is recognised" and "Header synonyms", §8 (the inbound layout), §14 (one fixture per layout; detection).

**Interfaces:**
- Consumes: `ingest.csv_dialect(path)`.
- Produces: `platforms.KINDS = ("outbound", "inbound")`; `TOOLS`; `LAYOUT_NAMES` (the five tools and `generic`); `TOOL_NAMES: dict[str, str]` (display names; `generic` is "another tool"); `OPENS`, `CLICKS` (reasons); `LAYOUTS: dict[str, {"columns": {field: [names]}, "ignored": {name: reason}, "signature": [[names]], "never"?: [names]}]`; `REQUIRED`; `INBOUND: dict[field, [names]]`; `norm(text) -> str`; `headers_of(path) -> list[str]`; `detect(headers) -> list[str]` (every matching layout); `claims(path) -> bool`.

Each fixture is invented and built to give known counts (Task 3 and Task 5 check them): sends, replies, interested, a meeting, a bounce, an unsubscribe, an auto-reply, a status Hunter cannot read, an unknown column, an opens column, a free-mail address and a row with no email.

- [ ] **Step 1: Write the fixtures**

Create `tests/fixtures/platforms/instantly.csv`:

```csv
Email,First Name,Last Name,Company Name,Website,Campaign,Step,Variant,Last Contacted,Reply Count,Lead Status,Interest Status,Bounced,Unsubscribed,Meeting Booked,Open Count,Click Count,Personalization,Industry
ana@brightledger.example,Ana,Avery,Brightledger,brightledger.example,Spring clinics,3,A,2026-03-10,0,Completed,0,0,0,0,4,0,Saw your clinic list,Healthcare
ben@northwind.example,Ben,Brook,Northwind Clinics,northwind.example,Spring clinics,1,A,2026-03-02,1,Interested,1,0,0,0,2,1,,Healthcare
cara@harbor.example,Cara,Cole,Harbor Health,harbor.example,Winter clinics,2,B,2026-11-05,1,Meeting Booked,1,0,0,1,3,0,,Healthcare
dev@cedar.example,Dev,Dunn,Cedar Care,cedar.example,Spring clinics,1,A,2026-03-02,0,Bounced,0,1,0,0,0,0,,Dental
eli@maple.example,Eli,Edge,Maple Dental,maple.example,Spring clinics,2,A,2026-03-05,0,Unsubscribed,0,0,1,0,1,0,,Dental
fay@oak.example,Fay,Ford,Oak Physio,oak.example,Spring clinics,1,B,2026-03-02,0,Out of Office,0,0,0,0,0,0,,Physio
gus@pine.example,Gus,Gale,Pine Vets,pine.example,Spring clinics,1,A,2026-03-02,0,Pending Review,0,0,0,0,0,0,,Vets
hal@gmail.com,Hal,Hart,Hart Consulting,,Spring clinics,1,A,2026-03-03,0,Contacted,0,0,0,0,1,0,,Consulting
,Ivy,Irons,Ivy Studio,ivy.example,Spring clinics,1,A,2026-03-03,0,Contacted,0,0,0,0,0,0,,Design
jo@birch.example,Jo,Jones,Birch Clinic,birch.example,Winter clinics,,,,0,Not yet contacted,0,0,0,0,0,0,,Healthcare
```

Create `tests/fixtures/platforms/smartlead.csv` (one row per step sent):

```csv
email,first_name,last_name,company_name,website,campaign_name,sequence_number,variant,sent_time,reply_time,lead_category,is_bounced,is_unsubscribed,open_count,click_count,lead_owner
ana@quill.example,Ana,Quinn,Quill Dental,quill.example,Spring clinics,1,A,2026-04-01T09:00:00,,,false,false,2,0,Sam
ana@quill.example,Ana,Quinn,Quill Dental,quill.example,Spring clinics,2,A,2026-04-04T09:00:00,2026-04-05T10:00:00,Interested,false,false,1,0,Sam
ben@reed.example,Ben,Reed,Reed Clinic,reed.example,Spring clinics,1,A,2026-04-01T09:00:00,,,false,false,0,0,Sam
ben@reed.example,Ben,Reed,Reed Clinic,reed.example,Spring clinics,2,B,2026-04-04T09:00:00,,,false,false,0,0,Sam
cy@sage.example,Cy,Sage,Sage Health,sage.example,Spring clinics,1,A,2026-04-01T09:00:00,,,true,false,0,0,Sam
di@teal.example,Di,Teal,Teal Physio,teal.example,Spring clinics,1,B,2026-04-01T09:00:00,2026-04-02T08:00:00,Not Interested,false,false,1,0,Sam
ed@umber.example,Ed,Umber,Umber Vets,umber.example,Spring clinics,1,A,2026-04-01T09:00:00,,Out Of Office,false,false,0,0,Sam
fe@vale.example,Fe,Vale,Vale Dental,vale.example,Spring clinics,1,A,2026-04-01T09:00:00,,Do Not Contact,false,true,0,0,Sam
go@wren.example,Go,Wren,Wren Clinic,wren.example,Spring clinics,1,A,2026-04-01T09:00:00,2026-04-03T11:00:00,Meeting Booked,false,false,3,1,Sam
hu@yahoo.com,Hu,Yates,Yates Care,,Spring clinics,1,A,2026-04-01T09:00:00,,,false,false,0,0,Sam
,Ix,Zed,Zed Labs,zed.example,Spring clinics,1,A,2026-04-01T09:00:00,,,false,false,0,0,Sam
jy@alder.example,Jy,Alder,Alder Clinic,alder.example,Spring clinics,1,A,2026-04-01T09:00:00,,Wrong Campaign,false,false,0,0,Sam
```

Create `tests/fixtures/platforms/lemlist.csv`:

```csv
email,firstName,lastName,companyName,companyDomain,campaignName,lastStep,sequenceStep,sentAt,replied,status,interested,bounced,unsubscribed,meetingBooked,emailsOpened,emailsClicked,icebreaker
ana@ash.example,Ana,Ash,Ash Dental,ash.example,Spring clinics,3,Intro,2026-05-10,false,completed,false,false,false,false,3,0,Loved your site
ben@bay.example,Ben,Bay,Bay Clinic,bay.example,Spring clinics,1,Intro,2026-05-02,true,interested,true,false,false,false,2,1,
cy@cove.example,Cy,Cove,Cove Health,cove.example,Spring clinics,2,Intro,2026-05-05,true,meeting booked,true,false,false,true,4,1,
di@dale.example,Di,Dale,Dale Physio,dale.example,Spring clinics,1,Intro,2026-05-02,false,bounced,false,true,false,false,0,0,
ed@elm.example,Ed,Elm,Elm Vets,elm.example,Spring clinics,2,Intro,2026-05-05,false,unsubscribed,false,false,true,false,1,0,
fe@fern.example,Fe,Fern,Fern Dental,fern.example,Spring clinics,1,Intro,2026-05-02,false,out of office,false,false,false,false,0,0,
go@hotmail.com,Go,Gill,Gill Care,,Spring clinics,1,Intro,2026-05-02,false,contacted,false,false,false,false,0,0,
,Hu,Holt,Holt Labs,holt.example,Spring clinics,1,Intro,2026-05-02,false,contacted,false,false,false,false,0,0,
ix@isle.example,Ix,Isle,Isle Clinic,isle.example,Spring clinics,1,Intro,2026-05-02,false,reviewed,false,false,false,false,0,0,
```

Create `tests/fixtures/platforms/apollo.csv`:

```csv
Email,First Name,Last Name,Company,Website,Sequence,Current Step,Template,Last Contacted,Replied,Sequence Status,Email Bounced,Unsubscribed,Meeting Booked,Email Open,Email Click,Lead Owner,Employees
ana@arch.example,Ana,Arch,Arch Dental,arch.example,Spring clinics,3,Intro A,2026-06-10,false,Finished,false,false,false,true,false,Sam,12
ben@beam.example,Ben,Beam,Beam Clinic,beam.example,Spring clinics,1,Intro A,2026-06-02,true,Interested,false,false,false,true,true,Sam,40
cy@cliff.example,Cy,Cliff,Cliff Health,cliff.example,Spring clinics,2,Intro B,2026-06-05,true,Meeting Booked,false,false,true,true,false,Sam,80
di@dune.example,Di,Dune,Dune Physio,dune.example,Spring clinics,1,Intro A,2026-06-02,false,Bounced,true,false,false,false,false,Sam,9
ed@edge.example,Ed,Edge,Edge Vets,edge.example,Spring clinics,2,Intro A,2026-06-05,false,Opted Out,false,true,false,true,false,Sam,15
fe@ford.example,Fe,Ford,Ford Dental,ford.example,Spring clinics,1,Intro B,2026-06-02,false,Auto Reply,false,false,false,false,false,Sam,22
go@icloud.com,Go,Gray,Gray Care,,Spring clinics,1,Intro A,2026-06-02,false,Active,false,false,false,false,false,Sam,5
,Hu,Hill,Hill Labs,hill.example,Spring clinics,1,Intro A,2026-06-02,false,Active,false,false,false,false,false,Sam,7
ix@inlet.example,Ix,Inlet,Inlet Clinic,inlet.example,Spring clinics,1,Intro A,2026-06-02,false,Snoozed,false,false,false,false,false,Sam,30
```

Create `tests/fixtures/platforms/hubspot-sequences.csv`:

```csv
Email,First name,Last name,Company name,Company domain,Sequence,Current step,Template,Enrolled at,Replied,Enrollment status,Bounced,Unsubscribed,Meeting booked,Opens,Clicks,Contact owner
ana@acre.example,Ana,Acre,Acre Dental,acre.example,Spring clinics,3,Intro,2026-07-01,No,Finished,No,No,No,2,0,Sam
ben@brim.example,Ben,Brim,Brim Clinic,brim.example,Spring clinics,1,Intro,2026-07-01,Yes,Replied,No,No,No,1,1,Sam
cy@cape.example,Cy,Cape,Cape Health,cape.example,Spring clinics,2,Intro,2026-07-01,Yes,Meeting Booked,No,No,Yes,3,0,Sam
di@dell.example,Di,Dell,Dell Physio,dell.example,Spring clinics,1,Intro,2026-07-01,No,Bounced,Yes,No,No,0,0,Sam
ed@east.example,Ed,East,East Vets,east.example,Spring clinics,2,Intro,2026-07-01,No,Unsubscribed,No,Yes,No,1,0,Sam
fe@fall.example,Fe,Fall,Fall Dental,fall.example,Spring clinics,1,Intro,2026-07-01,No,Out of office,No,No,No,0,0,Sam
go@outlook.com,Go,Gale,Gale Care,,Spring clinics,1,Intro,2026-07-01,No,In progress,No,No,No,0,0,Sam
,Hu,Hart,Hart Labs,hart.example,Spring clinics,1,Intro,2026-07-01,No,In progress,No,No,No,0,0,Sam
ix@isle2.example,Ix,Isle,Isle Two,isle2.example,Spring clinics,1,Intro,2026-07-01,No,Unenrolled manually,No,No,No,0,0,Sam
```

Create `tests/fixtures/platforms/generic-outbound.csv`:

```csv
email,first_name,last_name,company,domain,campaign,step,template,sent_date,replied,status,interested,bounced,unsubscribed,meeting,opens,clicks,notes
ana@aspen.example,Ana,Aspen,Aspen Dental,aspen.example,Spring clinics,3,Intro,2026-08-10,no,completed,no,no,no,no,3,0,met at a fair
ben@bluff.example,Ben,Bluff,Bluff Clinic,bluff.example,Spring clinics,1,Intro,2026-08-02,yes,interested,yes,no,no,no,2,1,
cy@crest.example,Cy,Crest,Crest Health,crest.example,Spring clinics,2,Intro,2026-08-05,yes,meeting booked,yes,no,no,yes,4,1,
di@delta.example,Di,Delta,Delta Physio,delta.example,Spring clinics,1,Intro,2026-08-02,no,bounced,no,yes,no,no,0,0,
ed@ember.example,Ed,Ember,Ember Vets,ember.example,Spring clinics,2,Intro,2026-08-05,no,unsubscribed,no,no,yes,no,1,0,
fe@flint.example,Fe,Flint,Flint Dental,flint.example,Spring clinics,1,Intro,2026-08-02,no,auto reply,no,no,no,no,0,0,
go@proton.me,Go,Grove,Grove Care,,Spring clinics,1,Intro,2026-08-02,no,sent,no,no,no,no,0,0,
,Hu,Hollow,Hollow Labs,hollow.example,Spring clinics,1,Intro,2026-08-02,no,sent,no,no,no,no,0,0,
ix@ivy2.example,Ix,Ivy,Ivy Two,ivy2.example,Spring clinics,1,Intro,2026-08-02,no,archived,no,no,no,no,0,0,
```

Create `tests/fixtures/platforms/inbound.csv`:

```csv
Created At,Company,Website,Work Email,First Name,Last Name,Job Title,Lead Source,Status,Employees,UTM Campaign
2026-09-01,Brightledger,brightledger.example,ana@brightledger.example,Ana,Avery,Clinic Manager,Demo form,Demo booked,40,spring
2026-09-02,Northwind Clinics,northwind.example,ben@northwind.example,Ben,Brook,Owner,Demo form,Closed won,120,spring
2026-09-03,Harbor Health,harbor.example,cara@harbor.example,Cara,Cole,Practice Manager,Pricing page,Closed lost,60,
2026-09-04,Cedar Care,cedar.example,dev@cedar.example,Dev,Dunn,Owner,Pricing page,Disqualified,8,
2026-09-05,Maple Dental,maple.example,eli@maple.example,Eli,Edge,Owner,Partner list,Pending review,15,
2026-09-06,Oak Physio,oak.example,,,,,Partner list,No show,25,
2026-09-07,Hart Consulting,,hal@gmail.com,Hal,Hart,Founder,Demo form,Working,3,
,Pine Vets,pine.example,gus@pine.example,Gus,Gale,Owner,Demo form,New,10,
2026-09-08,,,,,,,Demo form,New,,
2026-09-09,Birch Clinic,birch.example,jo@birch.example,Jo,Jones,Owner,Pricing page,Paid,30,
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_platforms.py`:

```python
import json
from pathlib import Path

import pytest
from conftest import DEALS, write_csv

from hunter import platforms

FIXTURES = Path(__file__).parent / "fixtures" / "platforms"
LAYOUT_FILES = {"instantly": "instantly.csv", "smartlead": "smartlead.csv", "lemlist": "lemlist.csv",
                "apollo": "apollo.csv", "hubspot": "hubspot-sequences.csv"}
# Headers of exports a CRM or form tool gives, with no outbound results in them.
CRM_HEADERS = [
    ["Record ID", "Deal Name", "Deal Stage", "Amount", "Close Date", "Associated Company", "Company Domain"],
    ["Record ID", "First Name", "Last Name", "Email", "Lead Status", "Lifecycle Stage", "Original Source"],
    ["Opportunity ID", "Opportunity Name", "StageName", "Amount", "CloseDate", "Account Name", "Lead Source"],
    ["Record ID", "Company name", "Company Domain Name", "Industry", "Number of Employees", "Country/Region"],
    ["Email", "Status", "Subject", "Comment", "Ticket ID", "Created"],
]


@pytest.mark.parametrize("layout, file", sorted(LAYOUT_FILES.items()))
def test_each_tool_s_fixture_is_detected_as_its_own_layout_and_no_other(layout, file):
    assert platforms.detect(platforms.headers_of(FIXTURES / file)) == [layout]
    assert platforms.claims(FIXTURES / file)


def test_the_generic_and_inbound_fixtures_match_no_signature():
    for file in ("generic-outbound.csv", "inbound.csv"):
        assert not platforms.claims(FIXTURES / file)


def test_no_crm_export_and_no_other_fixture_is_read_as_another_tool_s_export(tmp_path):
    from hunter import sample

    for headers in [*CRM_HEADERS, list(DEALS[0])]:
        assert platforms.detect(headers) == [], headers
    sample.generate(tmp_path / "sample")
    others = [p for p in (Path(__file__).parent / "fixtures").rglob("*.csv") if "platforms" not in p.parts]
    for path in [*(tmp_path / "sample").rglob("*.csv"), *others, write_csv(tmp_path / "deals.csv", DEALS)]:
        assert not platforms.claims(path), path


def test_matching_ignores_case_spaces_at_either_end_and_underscores_or_dashes():
    assert platforms.detect(["  EMAIL ", "lead-status", "campaign_name"]) == ["instantly"]
    assert platforms.norm(" Lead_Status ") == platforms.norm("lead-status") == "lead status"


def test_headers_that_match_two_layouts_are_reported_as_both():
    both = ["Email", "Lead Status", "Campaign", "lead_category", "campaign_name"]
    assert platforms.detect(both) == ["instantly", "smartlead"]


def test_a_hubspot_sequence_export_with_a_replied_column_is_not_also_read_as_apollo():
    assert platforms.detect(["Email", "Sequence", "Enrollment status", "Replied"]) == ["hubspot"]
    assert platforms.detect(["Email", "Sequence", "Replied"]) == ["apollo"]
```

- [ ] **Step 3: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL at collection with `ImportError: cannot import name 'platforms' from 'hunter'`.

- [ ] **Step 4: Write the implementation**

Create `src/hunter/platforms.py`:

```python
"""Other tools' exports: past outbound results and inbound leads, read from CSV files the owner downloaded.

A layout is one tool's column names and a signature that recognises its export. Every vendor column
name and status value here is UNVERIFIED: the research confirmed what each tool's API returns, not
the headers of its CSV export. A column, status or outcome Hunter does not know is reported, never
guessed. Imported history keeps its source and is never added to Hunter's own sends.
Nothing here calls a model or the network.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from . import ingest

KINDS = ("outbound", "inbound")
TOOLS = ("instantly", "smartlead", "lemlist", "apollo", "hubspot")
LAYOUT_NAMES = (*TOOLS, "generic")
TOOL_NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "apollo": "Apollo",
              "hubspot": "HubSpot sequences", "generic": "another tool", "inbound": "inbound leads"}
OPENS = "opens are not reliable"
CLICKS = "clicks are not used"

# UNVERIFIED: every vendor name below is a starting list, to be checked against a real export of each tool.
# A signature is groups of column names; each group must have one column present. "never" rules a layout out.
LAYOUTS = {
    "instantly": {
        "columns": {
            "email": ["Email"], "first_name": ["First Name"], "last_name": ["Last Name"], "company": ["Company Name"],
            "domain": ["Website", "Company Domain"], "campaign": ["Campaign", "Campaign Name"],
            "step": ["Step", "Last Step"], "template": ["Variant", "Step Variant"],
            "sent_date": ["Last Contacted", "Sent At"], "replied": ["Reply Count", "Replied"],
            "status": ["Lead Status", "Status"], "interested": ["Interest Status"], "bounced": ["Bounced"],
            "unsubscribed": ["Unsubscribed"], "meeting": ["Meeting Booked"],
        },
        "ignored": {"Open Count": OPENS, "Click Count": CLICKS},
        "signature": [["Email"], ["Lead Status"], ["Campaign", "Campaign Name"]],
    },
    "smartlead": {
        "columns": {
            "email": ["email", "Lead Email"], "first_name": ["first_name"], "last_name": ["last_name"],
            "company": ["company_name"], "domain": ["website", "company_url"], "campaign": ["campaign_name"],
            "step": ["sequence_number", "email_sequence_number"], "template": ["variant", "variant_id"],
            "sent_date": ["sent_time"], "replied": ["reply_time", "is_replied"],
            "status": ["lead_category", "category", "status"], "bounced": ["is_bounced"],
            "unsubscribed": ["is_unsubscribed"],
        },
        "ignored": {"open_count": OPENS, "click_count": CLICKS},
        "signature": [["email", "Lead Email"], ["lead_category"], ["campaign_name"]],
    },
    "lemlist": {
        "columns": {
            "email": ["email"], "first_name": ["firstName"], "last_name": ["lastName"], "company": ["companyName"],
            "domain": ["companyDomain", "companyUrl"], "campaign": ["campaignName"], "step": ["step", "lastStep"],
            "template": ["sequenceStep"], "sent_date": ["sentAt", "lastContactedDate"],
            "replied": ["replied", "emailsReplied"], "status": ["status", "state", "lastState"],
            "interested": ["interested"], "bounced": ["bounced", "emailsBounced"],
            "unsubscribed": ["unsubscribed", "emailsUnsubscribed"], "meeting": ["meetingBooked"],
        },
        "ignored": {"opened": OPENS, "emailsOpened": OPENS, "clicked": CLICKS, "emailsClicked": CLICKS},
        "signature": [["email"], ["campaignName"], ["status", "state"]],
    },
    "apollo": {
        "columns": {
            "email": ["Email"], "first_name": ["First Name"], "last_name": ["Last Name"], "company": ["Company"],
            "domain": ["Website"], "campaign": ["Sequence", "Sequence Name"], "step": ["Current Step"],
            "template": ["Template"], "sent_date": ["Last Contacted"], "replied": ["Replied"],
            "status": ["Sequence Status", "Stage"], "bounced": ["Email Bounced"], "unsubscribed": ["Unsubscribed"],
            "meeting": ["Demoed", "Meeting Booked"],
        },
        "ignored": {"Email Open": OPENS, "Email Click": CLICKS},
        "signature": [["Email"], ["Sequence", "Sequence Name"], ["Replied", "Email Bounced"]],
        "never": ["Enrollment status"],  # HubSpot's own column: its sequence exports also carry Email, Sequence and Replied
    },
    "hubspot": {
        "columns": {
            "email": ["Email", "Contact email"], "first_name": ["First name"], "last_name": ["Last name"],
            "company": ["Company name"], "domain": ["Company domain"], "campaign": ["Sequence", "Sequence name"],
            "step": ["Current step", "Step"], "template": ["Template"], "sent_date": ["Enrolled at", "Last email sent"],
            "replied": ["Replied"], "status": ["Enrollment status", "Status"], "bounced": ["Bounced"],
            "unsubscribed": ["Unsubscribed"], "meeting": ["Meeting booked"],
        },
        "ignored": {"Opens": OPENS, "Clicks": CLICKS},
        "signature": [["Email", "Contact email"], ["Sequence", "Sequence name"], ["Enrollment status"]],
    },
    "generic": {  # Hunter's own names, so not marked UNVERIFIED. Used only when named, or with kind outbound.
        "columns": {
            "email": ["email"], "first_name": ["first_name"], "last_name": ["last_name"], "company": ["company"],
            "domain": ["domain"], "campaign": ["campaign"], "step": ["step"], "template": ["template"],
            "sent_date": ["sent_date"], "replied": ["replied"], "status": ["status"], "interested": ["interested"],
            "bounced": ["bounced"], "unsubscribed": ["unsubscribed"], "meeting": ["meeting"],
        },
        "ignored": {"opens": OPENS, "clicks": CLICKS},
        "signature": [],
    },
}
REQUIRED = {"outbound": ("email",), "inbound": ("date",)}
# Inbound leads have one layout, Hunter's own: the names form tools and CRMs commonly use.
INBOUND = {
    "date": ["date", "created", "created at", "submitted at", "signup date", "create date"],
    "company": ["company", "company name", "organisation", "organization"],
    "domain": ["domain", "website", "company domain", "company website"],
    "email": ["email", "email address", "work email"],
    "name": ["name", "full name"], "first_name": ["first name"], "last_name": ["last name"],
    "title": ["job title", "title", "role"],
    "channel": ["channel", "source", "lead source", "utm_source", "form", "form name", "original source"],
    "outcome": ["outcome", "status", "lead status", "result"],
    "meeting": ["meeting", "meeting booked", "demo booked"],
    "won": ["won", "closed won", "customer"],
}


def norm(text) -> str:
    """A column name or a value as Hunter matches it: lower case, trimmed, and `_` or `-` read as a space."""
    return " ".join(re.sub(r"[_\-]+", " ", str(text or "")).lower().split())


def headers_of(path: Path) -> list[str]:
    """A CSV file's column names, with the separator it uses."""
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        return next(csv.reader(handle, ingest.csv_dialect(path)), [])


def detect(headers: list[str]) -> list[str]:
    """Every outbound layout whose signature these headers match. More than one means Hunter cannot tell."""
    have = {norm(h) for h in headers if h}
    found = []
    for name, layout in LAYOUTS.items():
        groups = layout["signature"]
        never = {norm(n) for n in layout.get("never", ())}
        if groups and all(have & {norm(n) for n in group} for group in groups) and not have & never:
            found.append(name)
    return found


def claims(path: Path) -> bool:
    """Whether a CSV file is another tool's outbound export: its headers match at least one layout's signature."""
    return path.suffix.lower() == ".csv" and path.is_file() and bool(detect(headers_of(path)))
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest -q tests/test_platforms.py && uv run pytest -q`
Expected: PASS. The regression test reads every other CSV under `tests/fixtures/` (the feedback fixtures among them), the sample company's generated exports and typical CRM headers, and none is claimed.

- [ ] **Step 6: Commit**

```bash
git add src/hunter/platforms.py tests/fixtures/platforms tests/test_platforms.py
git commit -s -m "feat: Recognise other outbound tools' exports by their columns, marked unverified

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Reading columns, flags and statuses

**Files:**
- Modify: `src/hunter/platforms.py` (append a section)
- Modify: `tests/test_platforms.py`

**Spec:** §7 "Columns" and "Values" (both tables), §14 (every value table row; an auto-reply and an unsubscribe are not replies; a meeting without a reply is not a meeting).

**Interfaces:**
- Consumes: Task 1's `norm`, `LAYOUTS`; `ingest.SYNONYMS`, `ingest.parse_date`, `ingest.parse_number`.
- Produces: `FLAGS = ("replied", "interested", "bounced", "unsubscribed", "meeting")`; `YES, NO = "yes", "no"`; `STATUS: dict[str, dict]` (a normalised status → its meaning: keys among the flags, `sent`, `auto_reply`); `EXTRA` (account and contact columns read through `ingest.SYNONYMS`); `NOT_READ` (reply text columns); `flag(value) -> "yes" | "no" | None`; `columns_of(fields, ignored, headers) -> {"fields": {field: header}, "extra": {header: (kind, field)}, "ignored": [{"column", "reason"}], "unknown": [header]}`; `_cell(cols, raw, field) -> str | None`; `_extra(cols, raw) -> (account props, title)`; `read_outbound(cols, raw) -> dict` with `email, first_name, last_name, company, domain, campaign, step (int|None), template, sent_date, sent (True|False|None), replied, interested, meeting, bounced, unsubscribed, auto_reply, unreadable, unread ([[what, value]]), disagree (int), account (dict), title`; `combine(reads) -> dict` with `sent, replied, interested, meeting, bounced, unsubscribed, auto_reply, unreadable, steps_sent, reply_step, template, first_sent, last_sent`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_platforms.py`:

```python
GENERIC = platforms.LAYOUTS["generic"]


def read(**cells):
    """One row of the generic layout, read; only the columns given exist in the file."""
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", *cells])
    return platforms.read_outbound(cols, {"email": "ana@aspen.example", **cells})


@pytest.mark.parametrize("value, expected", [
    ("yes", "yes"), ("TRUE", "yes"), ("1", "yes"), ("3", "yes"), ("2026-03-02", "yes"),
    ("no", "no"), ("false", "no"), ("0", "no"), ("", "no"), ("maybe", None),
])
def test_a_flag_is_yes_no_or_unreadable(value, expected):
    assert platforms.flag(value) == expected


@pytest.mark.parametrize("status, replied, interested, meeting", [
    (s, True, True, False) for s in ("interested", "positive", "meeting request", "hot")
] + [
    (s, True, True, True) for s in ("meeting booked", "meeting scheduled", "booked meeting", "demoed")
] + [
    (s, True, False, False) for s in ("not interested", "negative", "wrong person", "not now")
] + [
    (s, True, False, False) for s in ("replied", "completed with reply")
])
def test_each_reply_status_means_what_the_table_says(status, replied, interested, meeting):
    row = read(status=status)
    assert (row["sent"], row["replied"], row["interested"], row["meeting"]) == (True, replied, interested, meeting)


@pytest.mark.parametrize("status", ["out of office", "Auto-Reply", "automated_reply"])
def test_an_auto_reply_is_not_a_reply(status):
    row = read(status=status)
    assert row["auto_reply"] and row["sent"] and not row["replied"]


@pytest.mark.parametrize("status", ["unsubscribed", "do not contact", "opted out"])
def test_an_unsubscribe_is_never_a_reply(status):
    row = read(status=status, replied="yes")
    assert row["unsubscribed"] and not row["replied"] and row["disagree"] == 1


@pytest.mark.parametrize("status", ["bounced", "invalid", "bounce"])
def test_a_bounce_status_is_a_bounce(status):
    assert read(status=status)["bounced"]


@pytest.mark.parametrize("status, sent", [(s, True) for s in ("contacted", "active", "in progress", "completed", "finished", "sent")]
                         + [(s, False) for s in ("not yet contacted", "paused", "draft", "not started")])
def test_a_sending_status_says_whether_it_was_sent_and_never_that_they_replied(status, sent):
    row = read(status=status)
    assert row["sent"] is sent and not row["replied"] and not row["unreadable"]


def test_an_unknown_status_makes_the_row_unreadable_and_is_reported_as_written():
    row = read(status="Pending Review", replied="yes")
    assert row["unreadable"] and ["status", "Pending Review"] in row["unread"]
    assert platforms.combine([row])["unreadable"] and not platforms.combine([row])["replied"]


def test_a_meeting_without_a_reply_is_not_a_meeting_and_interest_needs_a_reply_too():
    row = read(replied="no", meeting="yes", interested="yes")
    assert not row["replied"] and not row["meeting"] and not row["interested"]


def test_an_explicit_flag_wins_over_the_status_and_the_disagreement_is_counted():
    row = read(status="interested", interested="no")
    assert row["replied"] and not row["interested"] and row["disagree"] == 1


def test_an_unreadable_flag_or_date_is_reported_and_left_empty():
    row = read(replied="sometimes", sent_date="last spring")
    assert ["replied", "sometimes"] in row["unread"] and ["sent date", "last spring"] in row["unread"]
    assert not row["replied"] and row["sent_date"] is None


def test_without_a_status_or_send_date_a_row_is_not_counted_as_sent():
    assert read()["sent"] is None and read(sent_date="")["sent"] is False and read(sent_date="2026-08-02")["sent"]


def test_columns_are_read_ignored_with_a_reason_or_unknown():
    spec = platforms.LAYOUTS["instantly"]
    cols = platforms.columns_of(spec["columns"], spec["ignored"], platforms.headers_of(FIXTURES / "instantly.csv"))
    assert cols["fields"]["email"] == "Email" and cols["fields"]["status"] == "Lead Status"
    assert cols["extra"] == {"Industry": ("account", "industry")}
    assert cols["ignored"] == [{"column": "Open Count", "reason": "opens are not reliable"},
                               {"column": "Click Count", "reason": "clicks are not used"}]
    assert cols["unknown"] == ["Personalization"]


def test_rows_per_step_and_one_row_per_person_give_the_same_person():
    per_step = [read(step="1", sent_date="2026-04-01", status="sent", template="A"),
                read(step="2", sent_date="2026-04-04", status="interested", template="B")]
    per_person = [read(step="2", sent_date="2026-04-04", status="interested", template="A")]
    a, b = platforms.combine(per_step), platforms.combine(per_person)
    assert (a["sent"], a["replied"], a["interested"], a["steps_sent"], a["reply_step"]) == (True, True, True, 2, 2)
    assert {k: a[k] for k in ("sent", "replied", "interested", "steps_sent", "reply_step")} == \
           {k: b[k] for k in ("sent", "replied", "interested", "steps_sent", "reply_step")}
    assert a["template"] == "A" and a["first_sent"] == "2026-04-01"


def test_a_reply_text_column_is_ignored_with_its_reason():
    cols = platforms.columns_of(GENERIC["columns"], GENERIC["ignored"], ["email", "Reply Text"])
    assert cols["ignored"] == [{"column": "Reply Text", "reason": "reply text is not read in this version"}]
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL with `AttributeError: module 'hunter.platforms' has no attribute 'columns_of'` (and `flag`, `combine`).

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/platforms.py`:

```python
# --- columns and values ------------------------------------------------------------------

FLAGS = ("replied", "interested", "bounced", "unsubscribed", "meeting")
YES, NO = "yes", "no"
# UNVERIFIED for every vendor: a status value -> what it says about the person.
STATUS: dict[str, dict] = {}
for _words, _meaning in (
    (("interested", "positive", "meeting request", "hot"), {"replied": True, "interested": True}),
    (("meeting booked", "meeting scheduled", "booked meeting", "demoed"), {"replied": True, "interested": True, "meeting": True}),
    (("not interested", "negative", "wrong person", "not now"), {"replied": True, "interested": False}),
    (("replied", "completed with reply"), {"replied": True}),
    (("out of office", "auto reply", "automated reply"), {"replied": False, "auto_reply": True}),
    (("unsubscribed", "do not contact", "opted out"), {"unsubscribed": True, "replied": False}),
    (("bounced", "invalid", "bounce"), {"bounced": True}),
    (("contacted", "active", "in progress", "completed", "finished", "sent"), {"sent": True}),
    (("not yet contacted", "paused", "draft", "not started"), {"sent": False}),
):
    STATUS.update(dict.fromkeys(_words, _meaning))
# Account and contact columns the brain already knows are read through ingest's own synonyms.
EXTRA = {
    **{norm(name): ("account", field) for field in ("industry", "employees", "country", "revenue")
       for name in ingest.SYNONYMS["account"][field]},
    **{norm(name): ("contact", "title") for name in ingest.SYNONYMS["contact"]["title"]},
}


# Columns this version never uses, whatever the tool: replies are counted, not read.
NOT_READ = {norm(n): "reply text is not read in this version" for n in ("Reply Text", "Reply Body", "Reply Message")}


def flag(value) -> str | None:
    """yes, no, or None when Hunter cannot read it. An empty cell is no: the column exists and holds nothing."""
    text = str(value or "").strip()
    word = norm(text)
    if word in ("", "no", "false"):
        return NO
    if word in ("yes", "true"):
        return YES
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return YES if float(text) > 0 else NO
    return YES if ingest.parse_date(text) else None


def columns_of(fields: dict[str, list[str]], ignored: dict[str, str], headers: list[str]) -> dict:
    """Where each column goes: read into a field, read as a company or person detail, ignored with its reason,
    or unknown. An unknown column stays in the stored row as it was and is never a field or a pattern."""
    names = {norm(n): field for field, listed in fields.items() for n in listed}
    skip = {**NOT_READ, **{norm(n): why for n, why in ignored.items()}}
    out: dict = {"fields": {}, "extra": {}, "ignored": [], "unknown": []}
    for header in headers:
        if not header:
            continue
        key = norm(header)
        field = names.get(key)
        if field and field not in out["fields"]:
            out["fields"][field] = header
        elif field:
            out["ignored"].append({"column": header, "reason": f"another column already gives {field.replace('_', ' ')}"})
        elif key in skip:
            out["ignored"].append({"column": header, "reason": skip[key]})
        elif key in EXTRA and EXTRA[key] not in out["extra"].values():
            out["extra"][header] = EXTRA[key]
        else:
            out["unknown"].append(header)
    return out


def _cell(cols: dict, raw: dict, field: str) -> str | None:
    """The row's value for a field, trimmed; None when the file has no column for it."""
    header = cols["fields"].get(field)
    return None if header is None else str(raw.get(header) or "").strip()


def _extra(cols: dict, raw: dict) -> tuple[dict, str]:
    account, title = {}, ""
    for header, (kind, field) in cols["extra"].items():
        value = str(raw.get(header) or "").strip()
        if not value:
            continue
        if kind == "contact":
            title = value
        else:
            account[field] = ingest.parse_number(value) if field in ("employees", "revenue") else value
    return account, title


def read_outbound(cols: dict, raw: dict) -> dict:
    """One row of an outbound export, read.

    An explicit flag column wins over the status column, and each disagreement is counted. An auto-reply or an
    unsubscribe is never a reply, and interested and meeting count only for someone who replied. A status Hunter
    cannot read makes the row unreadable: it is stored and counted, and only its explicit bounce or unsubscribe is used.
    """
    get = lambda field: _cell(cols, raw, field)
    unread: list[list[str]] = []
    step = re.search(r"\d+", get("step") or "")
    sent_text = get("sent_date") or ""
    sent_date = ingest.parse_date(sent_text)
    if sent_text and not sent_date:
        unread.append(["sent date", sent_text])
    status = get("status") or ""
    meaning = STATUS.get(norm(status), {}) if status else {}
    unreadable = bool(status) and norm(status) not in STATUS
    if unreadable:
        unread.append(["status", status])
    values, disagree = {}, 0
    for name in FLAGS:
        text = get(name)
        if text is None:
            continue
        got = flag(text)
        if got is None:
            unread.append([name, text])
            continue
        values[name] = got == YES
        if name in meaning and meaning[name] != values[name]:
            disagree += 1
    for name in FLAGS:
        if name not in values and name in meaning:
            values[name] = meaning[name]
    auto = bool(meaning.get("auto_reply"))
    replied = values.get("replied", False) and not auto and not values.get("unsubscribed", False)
    bounced, unsubscribed = values.get("bounced", False), values.get("unsubscribed", False)
    if replied or bounced or unsubscribed or auto:
        sent = True
    elif "sent" in meaning:
        sent = meaning["sent"]
    elif sent_date:
        sent = True
    else:  # no status and no send date: Hunter cannot tell, so the row is not counted as sent
        sent = False if "sent_date" in cols["fields"] else None
    account, title = _extra(cols, raw)
    return {
        "email": (get("email") or "").lower(), "first_name": get("first_name") or "", "last_name": get("last_name") or "",
        "company": get("company") or "", "domain": get("domain") or "", "campaign": get("campaign") or "",
        "step": int(step.group()) if step else None, "template": get("template") or "", "sent_date": sent_date,
        "sent": sent, "replied": replied, "interested": replied and values.get("interested", False),
        "meeting": replied and values.get("meeting", False), "bounced": bounced, "unsubscribed": unsubscribed,
        "auto_reply": auto, "unreadable": unreadable, "unread": unread, "disagree": disagree,
        "account": account, "title": title,
    }


def combine(reads: list[dict]) -> dict:
    """One person in one campaign, from every row read for them, so a file with a row per step and a file with a
    row per person give the same answer. An unreadable row counts only for its bounce or unsubscribe."""
    usable = [r for r in reads if not r["unreadable"]]
    sent_rows = [r for r in usable if r["sent"]]
    unsubscribed = any(r["unsubscribed"] for r in reads)
    replied_rows = [r for r in usable if r["replied"]] if not unsubscribed else []
    steps = [r["step"] for r in sent_rows if r["step"] is not None]
    dates = sorted(r["sent_date"] for r in sent_rows if r["sent_date"])
    first = min(sent_rows, key=lambda r: (r["step"] is None, r["step"] or 0), default={})
    return {
        "sent": bool(sent_rows), "replied": bool(replied_rows),
        "interested": any(r["interested"] for r in replied_rows), "meeting": any(r["meeting"] for r in replied_rows),
        "bounced": any(r["bounced"] for r in reads), "unsubscribed": unsubscribed,
        "auto_reply": any(r["auto_reply"] for r in usable), "unreadable": not usable,
        "steps_sent": max(steps) if steps else None,
        "reply_step": min((r["step"] for r in replied_rows if r["step"] is not None), default=None),
        "template": first.get("template") or "", "first_sent": dates[0] if dates else None,
        "last_sent": dates[-1] if dates else None,
    }
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/platforms.py tests/test_platforms.py
git commit -s -m "feat: Read another tool's flags and statuses, and report any value Hunter cannot read

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Importing outbound history: deals, people and companies, safe to repeat

**Files:**
- Modify: `src/hunter/platforms.py` (imports, one constant, a new section)
- Modify: `tests/test_platforms.py`

**Spec:** §7 (layout choice, the generic fallback, required columns), §10 (identity, what an outbound deal holds, the same file twice, kept apart), §13 (two layouts, missing column, skipped rows, merged rows, rollback), §14 (each fixture's counts; the same file twice; per-step and per-person; matched by email).

**Interfaces:**
- Consumes: Tasks 1 and 2; `ingest.put_source`, `upsert_object`, `add_link`, `resolve_account`, `remove_object`, `clear_props`, `norm_domain`, `slug`, `all_or_nothing`, `csv_dialect`; `store.log`.
- Produces: `UNNAMED = "unnamed"`; `_rows(path) -> (headers, rows)`; `_layout(path, headers, named) -> str` (raises naming both layouts); `_counted(unread) -> {what: {value: n}}`; `_latest(reads, field) -> str`; `stored(con, source, campaign, email) -> [(source record id, payload)]`; `rebuild(con, source, campaign, email) -> None`; `import_outbound(con, path, layout=None) -> dict` with `file, kind ("outbound"), layout, rows, skipped_no_email, merged_rows, new_or_changed, people, campaigns, sent, replied, interested, meetings, bounced, unsubscribed, auto_replies, disagreements, not_sent, unreadable_rows, unreadable, columns {read, ignored, unknown}, also_emailed_by_hunter` and, when it applies, `notes`. Deal props: `origin, sender, campaign, template, replied, meeting (only when replied), outcome ("open" or "none"), interested, unsubscribed, reply_step, steps_sent, first_sent`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_platforms.py`, replace:

```python
from pathlib import Path
```

with:

```python
import sqlite3
from pathlib import Path
```

Append to `tests/test_platforms.py`:

```python
# --- importing outbound history ---------------------------------------------------------

EXPECTED = {  # what each fixture was built to give
    "instantly.csv": dict(layout="instantly", rows=10, skipped_no_email=1, people=9, campaigns=2, sent=7, replied=2,
                          interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=1,
                          unreadable={"status": {"Pending Review": 1}}, unknown=["Personalization"], deals=6),
    "smartlead.csv": dict(layout="smartlead", rows=12, skipped_no_email=1, people=9, campaigns=1, sent=8, replied=3,
                          interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                          unreadable={"status": {"Wrong Campaign": 1}}, unknown=["lead_owner"], deals=7),
    "lemlist.csv": dict(layout="lemlist", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7, replied=2,
                        interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                        unreadable={"status": {"reviewed": 1}}, unknown=["icebreaker"], deals=6),
    "apollo.csv": dict(layout="apollo", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7, replied=2,
                       interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1, not_sent=0,
                       unreadable={"status": {"Snoozed": 1}}, unknown=["Lead Owner"], deals=6),
    "hubspot-sequences.csv": dict(layout="hubspot", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7,
                                  replied=2, interested=1, meetings=1, bounced=1, unsubscribed=1, auto_replies=1,
                                  not_sent=0, unreadable={"status": {"Unenrolled manually": 1}},
                                  unknown=["Contact owner"], deals=6),
    "generic-outbound.csv": dict(layout="generic", rows=9, skipped_no_email=1, people=8, campaigns=1, sent=7,
                                 replied=2, interested=2, meetings=1, bounced=1, unsubscribed=1, auto_replies=1,
                                 not_sent=0, unreadable={"status": {"archived": 1}}, unknown=["notes"], deals=6),
}


def deals(con, source):
    return {r["key"]: json.loads(r["props"]) for r in con.execute(
        "SELECT key, props FROM object WHERE type='deal' AND key LIKE ?", (f"{source}:%",))}


def snapshot(con):
    return {table: con.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in ("source_record", "object", "link", "event")}


@pytest.mark.parametrize("file", sorted(EXPECTED))
def test_each_fixture_imports_with_the_counts_it_was_built_to_give(con, file):
    want = dict(EXPECTED[file])
    out = platforms.import_outbound(con, FIXTURES / file, "generic" if file.startswith("generic") else None)
    assert len(deals(con, want["layout"])) == want.pop("deals")
    assert out["columns"]["unknown"] == want.pop("unknown")
    assert {k: out[k] for k in want} == want
    assert out["disagreements"] == 0 and out["merged_rows"] == 0
    assert all(i["reason"] in (platforms.OPENS, platforms.CLICKS) for i in out["columns"]["ignored"])


def test_a_replied_person_s_deal_is_built_like_hunter_s_own_and_a_silent_one_is_no_reply(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    got = deals(con, "instantly")
    ben, ana = got["instantly:spring_clinics:ben@northwind.example"], got["instantly:spring_clinics:ana@brightledger.example"]
    assert {k: ben[k] for k in ("origin", "sender", "campaign", "template", "replied", "interested", "meeting", "outcome",
                                "steps_sent", "first_sent")} == {
        "origin": "outbound", "sender": "instantly", "campaign": "Spring clinics", "template": "A", "replied": "yes",
        "interested": "yes", "meeting": "no", "outcome": "open", "steps_sent": 1, "first_sent": "2026-03-02"}
    assert ana["replied"] == "no" and ana["outcome"] == "none" and "meeting" not in ana and ana["steps_sent"] == 3
    assert got["instantly:winter_clinics:cara@harbor.example"]["meeting"] == "yes"
    name = con.execute("SELECT name FROM object WHERE key='instantly:spring_clinics:ben@northwind.example'").fetchone()[0]
    assert name == "Ben Brook at Northwind Clinics (Spring clinics, Instantly)"


def test_no_deal_for_a_bounce_an_unreadable_row_or_someone_never_sent_to(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    keys = set(deals(con, "instantly"))
    assert not {k for k in keys if k.endswith(("dev@cedar.example", "gus@pine.example", "jo@birch.example"))}


def test_companies_and_people_come_with_the_deals_and_a_free_mail_domain_makes_no_company(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    northwind = con.execute("SELECT props FROM object WHERE type='account' AND key='northwind.example'").fetchone()
    assert json.loads(northwind["props"])["industry"] == "Healthcare"
    assert not con.execute("SELECT 1 FROM object WHERE type='account' AND key='gmail.com'").fetchone()
    hal = con.execute("SELECT o.name, o.key FROM link l JOIN object c ON c.id=l.from_id JOIN object o ON o.id=l.to_id "
                      "WHERE l.type='contact_account' AND c.key='hal@gmail.com'").fetchone()
    assert hal["name"] == "Hart Consulting" and hal["key"] == "name:hart_consulting"


def test_the_same_file_twice_or_under_another_name_changes_nothing(con, tmp_path):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    before = snapshot(con)
    again = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    renamed = tmp_path / "instantly-export-december.csv"
    renamed.write_bytes((FIXTURES / "instantly.csv").read_bytes())
    platforms.import_outbound(con, renamed)
    assert again["new_or_changed"] == 0 and snapshot(con) == before


def test_one_changed_row_changes_one_deal_and_logs_one_event(con, tmp_path):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    events = con.execute("SELECT COUNT(*) FROM event WHERE type='platform_import'").fetchone()[0]
    changed = tmp_path / "instantly.csv"
    text = (FIXTURES / "instantly.csv").read_text()
    changed.write_text(text.replace("Spring clinics,3,A,2026-03-10,0,Completed", "Spring clinics,3,A,2026-03-10,1,Interested"))
    before = deals(con, "instantly")
    out = platforms.import_outbound(con, changed)
    after = deals(con, "instantly")
    assert out["new_or_changed"] == 1
    assert [k for k in after if after[k] != before[k]] == ["instantly:spring_clinics:ana@brightledger.example"]
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='platform_import'").fetchone()[0] == events + 1


def test_a_file_with_a_row_per_step_and_one_with_a_row_per_person_give_the_same_deal(con, tmp_path, monkeypatch):
    from hunter import store

    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    per_step = deals(con, "smartlead")["smartlead:spring_clinics:ana@quill.example"]
    one = tmp_path / "one.csv"
    lines = (FIXTURES / "smartlead.csv").read_text().splitlines()
    one.write_text("\n".join([lines[0], lines[2]]) + "\n")
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "other"))
    other = store.connect()
    platforms.import_outbound(other, one)
    per_person = deals(other, "smartlead")["smartlead:spring_clinics:ana@quill.example"]
    other.close()
    keep = ("replied", "interested", "meeting", "outcome", "steps_sent", "reply_step")
    assert {k: per_step[k] for k in keep} == {k: per_person[k] for k in keep}
    assert per_step["reply_step"] == 2 and per_step["first_sent"] == "2026-04-01"


def test_the_same_row_twice_in_one_file_is_merged_and_counted(con, tmp_path):
    doubled = tmp_path / "twice.csv"
    lines = (FIXTURES / "instantly.csv").read_text().splitlines()
    doubled.write_text("\n".join([*lines, lines[2]]) + "\n")
    assert platforms.import_outbound(con, doubled)["merged_rows"] == 1


def test_a_person_hunter_emailed_and_found_in_an_import_is_one_contact_with_two_deals(con):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Ben Brook at Northwind Clinics", "outcome": "none",
                                      "replied": "no", "contact_email": "ben@northwind.example"}], "sellbird")
    out = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert out["also_emailed_by_hunter"] == 1
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact' AND key='ben@northwind.example'").fetchone()[0] == 1
    linked = con.execute("SELECT d.key FROM link l JOIN object d ON d.id=l.from_id JOIN object c ON c.id=l.to_id "
                         "WHERE l.type='deal_contact' AND c.key='ben@northwind.example' ORDER BY d.key").fetchall()
    assert [r[0] for r in linked] == ["instantly:spring_clinics:ben@northwind.example", "sellbird:p1"]


def test_a_named_layout_without_its_email_column_imports_nothing_and_names_it(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [{"Lead Email Address": "a@b.example", "Campaign": "c", "Lead Status": "sent"}])
    with pytest.raises(ValueError, match=r"no email column for Instantly \(Email\).*Lead Email Address, Campaign, Lead Status"):
        platforms.import_outbound(con, path, "instantly")
    with pytest.raises(ValueError, match="no email column for the generic layout"):
        platforms.import_outbound(con, path)
    assert not con.execute("SELECT 1 FROM source_record").fetchone()


def test_a_file_that_matches_two_layouts_imports_nothing_and_names_both(con, tmp_path):
    path = write_csv(tmp_path / "both.csv", [{"Email": "a@b.example", "Lead Status": "sent", "Campaign": "c",
                                              "lead_category": "", "campaign_name": "c"}])
    with pytest.raises(ValueError, match="matches two layouts, Instantly and Smartlead"):
        platforms.import_outbound(con, path)
    assert platforms.import_outbound(con, path, "smartlead")["layout"] == "smartlead"


def test_an_import_that_fails_part_way_stores_nothing(con, monkeypatch):
    calls = []

    def broken(*args):
        calls.append(args)
        if len(calls) == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return real(*args)

    real = platforms.rebuild
    monkeypatch.setattr(platforms, "rebuild", broken)
    with pytest.raises(sqlite3.OperationalError):
        platforms.import_outbound(con, FIXTURES / "instantly.csv")
    assert not con.execute("SELECT 1 FROM source_record").fetchone()
    assert not con.execute("SELECT 1 FROM object").fetchone()


def test_a_file_with_no_reply_and_no_campaign_column_says_so(con, tmp_path):
    path = write_csv(tmp_path / "sends.csv", [{"email": "ana@aspen.example", "sent_date": "2026-08-02"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["sent"] == 1 and len(out["notes"]) == 2
    assert deals(con, "generic")["generic:unnamed:ana@aspen.example"]["replied"] == "no"


def test_a_date_hunter_cannot_read_is_reported_and_the_status_still_counts(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [{"email": "a@aspen.example", "campaign": "c", "status": "sent",
                                           "sent_date": "3/2/2026 9:15 AM"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["sent"] == 1 and out["unreadable"] == {"sent date": {"3/2/2026 9:15 AM": 1}}


def test_an_export_saved_by_a_european_spreadsheet_imports_the_same(con, tmp_path):
    text = (FIXTURES / "instantly.csv").read_text()
    europe = tmp_path / "instantly-excel.csv"
    europe.write_bytes(("﻿" + text.replace(",", ";").replace("\n", "\r\n")).encode("utf-8"))
    out = platforms.import_outbound(con, europe)
    want = {k: v for k, v in EXPECTED["instantly.csv"].items() if k not in ("deals", "unknown")}
    assert {k: out[k] for k in want} == want


def test_one_person_in_two_campaigns_is_one_contact_with_two_deals_and_counted_once(con, tmp_path):
    path = write_csv(tmp_path / "x.csv", [
        {"email": "a@aspen.example", "campaign": "Spring", "status": "interested"},
        {"email": "a@aspen.example", "campaign": "Winter", "status": "sent"}])
    out = platforms.import_outbound(con, path, "generic")
    assert (out["people"], out["campaigns"], out["sent"], out["replied"]) == (1, 2, 2, 1)
    assert set(deals(con, "generic")) == {"generic:spring:a@aspen.example", "generic:winter:a@aspen.example"}
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact'").fetchone()[0] == 1
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL with `AttributeError: module 'hunter.platforms' has no attribute 'import_outbound'` (and `rebuild`).

- [ ] **Step 3: Write the implementation**

In `src/hunter/platforms.py`, replace:

```python
import re
```

with:

```python
import json
import re
```

In `src/hunter/platforms.py`, replace:

```python

KINDS = ("outbound", "inbound")
```

with:

```python
from .store import log

KINDS = ("outbound", "inbound")
```

In `src/hunter/platforms.py`, replace:

```python
OPENS = "opens are not reliable"
```

with:

```python
UNNAMED = "unnamed"
OPENS = "opens are not reliable"
```

Append to `src/hunter/platforms.py`:

```python
# --- outbound history -------------------------------------------------------------------


def _rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle, dialect=ingest.csv_dialect(path))
        rows = [{k: v or "" for k, v in raw.items() if k is not None} for raw in reader]
        return list(reader.fieldnames or []), rows


def _layout(path: Path, headers: list[str], named: str | None) -> str:
    """The layout named, else the one whose signature matches, else generic. Two matches import nothing."""
    if named:
        if named not in LAYOUT_NAMES:
            raise ValueError(f"'{named}' is not a layout. Use one of: {', '.join(LAYOUT_NAMES)}.")
        return named
    found = detect(headers)
    if len(found) > 1:
        raise ValueError(f"{path.name} matches two layouts, {' and '.join(TOOL_NAMES[f] for f in found)}, so nothing "
                         "was imported. Ask which tool it came from, and import it again with layout.")
    return found[0] if found else "generic"


def _counted(values: list[list[str]]) -> dict[str, dict[str, int]]:
    """Unreadable values, by what they were meant to be and as written: {"status": {"Pending Review": 8}}."""
    out: dict[str, dict[str, int]] = {}
    for what, value in values:
        out.setdefault(what, {}).setdefault(value, 0)
        out[what][value] += 1
    return out


def _latest(reads: list[dict], field: str) -> str:
    return next((r[field] for r in reversed(reads) if r.get(field)), "")


def _person(con, source: str, src_id: int, email: str, reads: list[dict]) -> tuple[int, int | None]:
    """The contact (known by its email, as Hunter's own sends are) and its account."""
    domain = _latest(reads, "domain") or email.rpartition("@")[2]
    account_props: dict = {}
    for r in reads:
        account_props.update(r.get("account") or {})
    account = ingest.resolve_account(con, src_id, source, _latest(reads, "company") or None, domain, props=account_props)
    name = " ".join(filter(None, [_latest(reads, "first_name"), _latest(reads, "last_name")]))
    known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
    contact = ingest.upsert_object(con, "contact", email, name or (known["name"] if known else email),
                                   {"email": email, "title": _latest(reads, "title")}, src_id)
    if account:
        ingest.add_link(con, "contact_account", contact, account, src_id)
    return contact, account


def stored(con, source: str, campaign: str, email: str) -> list[tuple[int, dict]]:
    """Every stored row for one person in one campaign of one tool: (source record id, payload), oldest first."""
    prefix = f"{campaign}:{email}:"
    return [(r["id"], json.loads(r["payload"])) for r in con.execute(
        "SELECT id, payload FROM source_record WHERE source=? AND kind='outbound' AND substr(source_id, 1, ?)=? ORDER BY id",
        (source, len(prefix), prefix))]


def rebuild(con, source: str, campaign: str, email: str) -> None:
    """One person's deal for one campaign, built from every stored row with its key, as sellbird.py builds Hunter's own.

    A bounced address was never reached, and a person never sent to was never contacted: neither is a deal.
    """
    rows = stored(con, source, campaign, email)
    reads = [payload["read"] for _, payload in rows]
    person = combine(reads)
    key = f"{source}:{campaign}:{email}"
    if person["bounced"] or not person["sent"]:
        ingest.remove_object(con, "deal", key)
        return
    src_id = rows[-1][0]
    contact, account = _person(con, source, src_id, email, reads)
    name = " ".join(filter(None, [_latest(reads, "first_name"), _latest(reads, "last_name")])) or email
    where = _latest(reads, "company") or ingest.norm_domain(_latest(reads, "domain")) or "an unnamed company"
    campaign_name = _latest(reads, "campaign") or UNNAMED
    replied = person["replied"]
    props = {
        "origin": "outbound", "sender": source, "campaign": campaign_name, "template": person["template"],
        "replied": YES if replied else NO, "meeting": (YES if person["meeting"] else NO) if replied else None,
        "outcome": "open" if replied else "none", "interested": YES if person["interested"] else NO,
        "unsubscribed": YES if person["unsubscribed"] else NO, "reply_step": person["reply_step"],
        "steps_sent": person["steps_sent"], "first_sent": person["first_sent"],
    }
    deal = ingest.upsert_object(con, "deal", key, f"{name} at {where} ({campaign_name}, {TOOL_NAMES[source]})", props, src_id)
    if not replied:  # an import never clears a property, so a reply that no longer counts is cleared here
        ingest.clear_props(con, "deal", key, ("meeting", "reply_step"))
    if account:
        ingest.add_link(con, "deal_account", deal, account, src_id)
    ingest.add_link(con, "deal_contact", deal, contact, src_id)


def _emailed_by_hunter(con, emails: set[str]) -> int:
    """How many of these people Hunter's own outreach also emailed: they have a deal from its records."""
    return sum(bool(con.execute(
        "SELECT 1 FROM link l JOIN object d ON d.id=l.from_id JOIN object c ON c.id=l.to_id WHERE l.type='deal_contact'"
        " AND c.type='contact' AND c.key=? AND d.key LIKE 'sellbird:%' LIMIT 1", (email,)).fetchone()) for email in emails)


def import_outbound(con, path: str | Path, layout: str | None = None) -> dict:
    """Import one export of another tool's outbound results. Safe to repeat: a row known by its tool, campaign,
    email and step changes nothing when it has not changed, whatever the file is called. All or nothing."""
    path = Path(path)
    headers, raws = _rows(path)
    name = _layout(path, headers, layout)
    spec = LAYOUTS[name]
    cols = columns_of(spec["columns"], spec["ignored"], headers)
    if "email" not in cols["fields"]:
        raise ValueError(f"{path.name} has no email column for {TOOL_NAMES[name] if name != 'generic' else 'the generic layout'} "
                         f"({', '.join(spec['columns']['email'])}), so nothing was imported. Its columns are: "
                         f"{', '.join(h for h in headers if h)}.")
    counts = {"rows": len(raws), "skipped_no_email": 0, "merged_rows": 0, "new_or_changed": 0}
    merged: dict[tuple, tuple[dict, dict]] = {}
    for raw in raws:
        row = read_outbound(cols, raw)
        if "@" not in row["email"]:
            counts["skipped_no_email"] += 1
            continue
        ident = (ingest.slug(row["campaign"]) or UNNAMED, row["email"], row["step"])
        if ident in merged:  # the same row twice in one file: the later values fill in the earlier ones
            counts["merged_rows"] += 1
            raw = {**merged[ident][0], **{k: v for k, v in raw.items() if str(v).strip()}}
            row = read_outbound(cols, raw)
        merged[ident] = (raw, row)
    people: dict[tuple, list[dict]] = {}
    for (campaign, email, _), (_, row) in merged.items():
        people.setdefault((campaign, email), []).append(row)
    with ingest.all_or_nothing(con):
        changed = set()
        for (campaign, email, step), (raw, row) in merged.items():
            _, new = ingest.put_source(con, name, "outbound", f"{campaign}:{email}:{'' if step is None else step}",
                                       {"layout": name, "row": raw, "read": row}, source_ts=row["sent_date"])
            if new:
                counts["new_or_changed"] += 1
                changed.add((campaign, email))
        for campaign, email in sorted(changed):
            rebuild(con, name, campaign, email)
        summary = [combine(reads) for reads in people.values()]
        reads = [row for _, row in merged.values()]
        counts.update(
            people=len({email for _, email in people}), campaigns=len({campaign for campaign, _ in people}),
            sent=sum(p["sent"] for p in summary), replied=sum(p["replied"] for p in summary),
            interested=sum(p["interested"] for p in summary), meetings=sum(p["meeting"] for p in summary),
            bounced=sum(p["bounced"] for p in summary), unsubscribed=sum(p["unsubscribed"] for p in summary),
            auto_replies=sum(p["auto_reply"] for p in summary), disagreements=sum(r["disagree"] for r in reads),
            not_sent=sum(not p["sent"] and not p["unreadable"] for p in summary),
            unreadable_rows=sum(r["unreadable"] for r in reads),
        )
        if counts["new_or_changed"]:
            log(con, "platform_import", "hunter", kind="outbound", layout=name, **counts)
    result = {"file": path.name, "kind": "outbound", "layout": name, **counts,
              "unreadable": _counted([u for r in reads for u in r["unread"]]),
              "columns": {"read": list(cols["fields"].values()) + list(cols["extra"]), "ignored": cols["ignored"],
                          "unknown": cols["unknown"]},
              "also_emailed_by_hunter": _emailed_by_hunter(con, {email for _, email in people})}
    notes = []
    if "replied" not in cols["fields"] and "status" not in cols["fields"]:
        notes.append("This file has no reply or status column, so its rows count as sends only.")
    if "campaign" not in cols["fields"]:
        notes.append(f"This file has no campaign column, so its rows are under the campaign '{UNNAMED}'. Two such files "
                     "are merged person by person.")
    if notes:
        result["notes"] = notes
    return result
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q tests/test_platforms.py && uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/platforms.py tests/test_platforms.py
git commit -s -m "feat: Import another tool's outbound results as deals, people and companies, safe to repeat

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Do-not-contact from imports, bounces, history and exports

**Files:**
- Modify: `src/hunter/platforms.py`
- Modify: `tests/test_platforms.py`

**Spec:** §5 (`history`, `blocked`; what the other two specs receive), §9 "Results coming back", §10 (`do_not_contact_added` once per address), §11 (privacy and do-not-contact).

**Interfaces:**
- Consumes: Task 3's `import_outbound`, `combine`, `_latest`.
- Produces: `_stops(con, source, reads) -> int`; `import_outbound` results gain `do_not_contact_added`; `blocked(con) -> {address: {"reason": "opted_out" | "bounced", "source": tool}}`; `why(entry) -> str` ("opted out in Instantly's results"); `exported(con) -> {email: [{"tool", "plan", "version", "arm", "day"}]}` read from `campaign_exported` events (payload `plan, version, layout, files, preview_id, leads: [{"email", "arm"}]`, logged by Task 11); `history(con) -> [{"source", "campaign", "email", "sent", "replied", "interested", "meeting", "bounced", "unsubscribed", "steps_sent", "template", "first_sent", "last_sent", "via_export": None | {"tool", "plan", "version", "arm"}}]`; `contacted(con) -> {email: [{"tool", "campaign", "first_sent", "replied"}]}`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_platforms.py`:

```python
# --- stops, history and exports -----------------------------------------------------------


def test_an_unsubscribe_goes_on_do_not_contact_once_however_often_it_is_imported(con, tmp_path):
    first = platforms.import_outbound(con, FIXTURES / "instantly.csv")
    renamed = tmp_path / "again.csv"
    renamed.write_bytes((FIXTURES / "instantly.csv").read_bytes())
    again = platforms.import_outbound(con, renamed)
    assert (first["do_not_contact_added"], again["do_not_contact_added"]) == (1, 0)
    logged = [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type='do_not_contact_added'")]
    assert logged == [{"value": "eli@maple.example", "kind": "address", "source": "instantly", "reason": "opted_out"}]


def test_blocked_holds_every_opt_out_and_bounce_with_its_tool(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    assert platforms.blocked(con) == {
        "eli@maple.example": {"reason": "opted_out", "source": "instantly"},
        "fe@vale.example": {"reason": "opted_out", "source": "smartlead"},
        "dev@cedar.example": {"reason": "bounced", "source": "instantly"},
        "cy@sage.example": {"reason": "bounced", "source": "smartlead"},
    }
    assert platforms.why(platforms.blocked(con)["dev@cedar.example"]) == "bounced in Instantly's results"


def test_an_unsubscribe_or_bounce_with_an_unreadable_status_still_stops_the_address(con, tmp_path):
    path = write_csv(tmp_path / "odd.csv", [
        {"email": "kim@kite.example", "campaign": "c", "status": "archived", "unsubscribed": "yes", "bounced": "no"},
        {"email": "lee@lark.example", "campaign": "c", "status": "archived", "unsubscribed": "no", "bounced": "yes"}])
    platforms.import_outbound(con, path, "generic")
    assert set(platforms.blocked(con)) == {"kim@kite.example", "lee@lark.example"}


def test_history_is_one_row_per_person_per_campaign_and_never_hunter_s_own_sends(con):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Someone", "replied": "yes", "contact_email": "x@y.example"}],
                       "sellbird")
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    rows = platforms.history(con)
    assert {r["source"] for r in rows} == {"smartlead"} and len(rows) == 9
    ana = next(r for r in rows if r["email"] == "ana@quill.example")
    assert (ana["sent"], ana["replied"], ana["steps_sent"], ana["via_export"]) == (True, True, 2, None)


def exported_on(con, ts, layout, leads):
    """A campaign_exported event on a given day, as export_campaign logs one."""
    payload = {"plan": 3, "version": 1, "layout": layout, "files": [], "preview_id": "1-x",
               "leads": [{"email": email, "arm": arm} for email, arm in leads]}
    con.execute("INSERT INTO event(ts, type, actor, payload) VALUES (?, 'campaign_exported', 'chat', ?)",
                (ts, json.dumps(payload)))
    con.commit()


def test_results_after_an_export_are_linked_to_its_plan_and_arm(con):
    exported_on(con, "2026-04-01T08:00:00Z", "smartlead", [("ana@quill.example", "arm-1"), ("ben@reed.example", "arm-2")])
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    by = {r["email"]: r["via_export"] for r in platforms.history(con)}
    assert by["ana@quill.example"] == {"tool": "smartlead", "plan": 3, "version": 1, "arm": "arm-1"}
    assert by["ben@reed.example"] == {"tool": "smartlead", "plan": 3, "version": 1, "arm": "arm-2"}
    assert by["di@teal.example"] is None


def test_results_from_another_tool_or_sent_before_the_export_are_not_linked(con):
    exported_on(con, "2026-04-01T08:00:00Z", "instantly", [("ana@quill.example", "arm-1")])
    exported_on(con, "2026-05-01T08:00:00Z", "smartlead", [("ben@reed.example", "arm-2")])
    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    assert all(r["via_export"] is None for r in platforms.history(con))


def test_contacted_lists_who_another_tool_emailed(con):
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    got = platforms.contacted(con)
    assert got["ben@northwind.example"] == [{"tool": "Instantly", "campaign": "Spring clinics",
                                             "first_sent": "2026-03-02", "replied": True}]
    assert "jo@birch.example" not in got


def test_an_address_in_another_case_or_with_spaces_is_the_same_person(con, tmp_path):
    from hunter import ingest

    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Ben", "replied": "no", "contact_email": "ben@northwind.example"}],
                       "sellbird")
    path = write_csv(tmp_path / "x.csv", [{"email": "  Ben@NorthWind.example ", "campaign": "c", "status": "unsubscribed"}])
    out = platforms.import_outbound(con, path, "generic")
    assert out["also_emailed_by_hunter"] == 1 and "ben@northwind.example" in platforms.blocked(con)
    assert con.execute("SELECT COUNT(*) FROM object WHERE type='contact'").fetchone()[0] == 1
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL with `KeyError: 'do_not_contact_added'` and `AttributeError: module 'hunter.platforms' has no attribute 'blocked'` (and `history`, `contacted`).

- [ ] **Step 3: Write the implementation**

In `src/hunter/platforms.py`, replace:

```python
        counts.update(
```

with:

```python
        counts["do_not_contact_added"] = _stops(con, name, reads)
        counts.update(
```

In `src/hunter/platforms.py`, replace:

```python
        if counts["new_or_changed"]:
```

with:

```python
        if counts["new_or_changed"] or counts["do_not_contact_added"]:
```

Append to `src/hunter/platforms.py`:

```python
# --- stops, history and exports: what outreach and the other modules read ------------------


def _stops(con, source: str, reads: list[dict]) -> int:
    """Put each address that unsubscribed or opted out in an import on do-not-contact, for good. Logged once per
    address, ever, however often the file is imported. Hunter's own sends honour it at check 2."""
    added = 0
    for email in sorted({r["email"] for r in reads if r["unsubscribed"]}):
        if not con.execute("SELECT 1 FROM event WHERE type='do_not_contact_added' AND json_extract(payload, '$.value')=?",
                           (email,)).fetchone():
            log(con, "do_not_contact_added", "hunter", value=email, kind="address", source=source, reason="opted_out")
            added += 1
    return added


def blocked(con) -> dict[str, dict]:
    """Addresses other tools' exports stopped: {address: {"reason": "opted_out" or "bounced", "source": tool}}.

    An opt-out comes from a do_not_contact_added event; a bounce from a stored row. An opt-out wins over a bounce.
    """
    out: dict[str, dict] = {}
    for r in con.execute("SELECT payload FROM event WHERE type='do_not_contact_added' ORDER BY id"):
        p = json.loads(r["payload"])
        out.setdefault(p["value"], {"reason": "opted_out", "source": p["source"]})
    for r in con.execute("SELECT source, payload FROM source_record WHERE kind='outbound' AND "
                         "json_extract(payload, '$.read.bounced') ORDER BY id"):
        out.setdefault(json.loads(r["payload"])["read"]["email"], {"reason": "bounced", "source": r["source"]})
    return out


def why(entry: dict) -> str:
    """A stop in words, for check 2 and the previews."""
    tool = TOOL_NAMES.get(entry["source"], entry["source"])
    return f"opted out in {tool}'s results" if entry["reason"] == "opted_out" else f"bounced in {tool}'s results"


def exported(con) -> dict[str, list[dict]]:
    """Every address Hunter exported to another tool: {email: [{tool, plan, version, arm, day}]}."""
    out: dict[str, list[dict]] = {}
    for r in con.execute("SELECT ts, payload FROM event WHERE type='campaign_exported' ORDER BY id"):
        p = json.loads(r["payload"])
        for lead in p["leads"]:
            out.setdefault(lead["email"], []).append({"tool": p["layout"], "plan": p["plan"], "version": p["version"],
                                                      "arm": lead["arm"], "day": r["ts"][:10]})
    return out


def history(con) -> list[dict]:
    """Imported touches, one row per person per campaign per tool. Never Hunter's own sends, which stay in the
    outreach_sent events. via_export names the plan and arm when Hunter exported the person to that tool and a
    send date in the results is on or after the export's day; the send still counts as that tool's, not Hunter's."""
    sent_to = exported(con)
    groups: dict[tuple, list[dict]] = {}
    for r in con.execute("SELECT source, source_id, payload FROM source_record WHERE kind='outbound' ORDER BY id"):
        campaign, rest = r["source_id"].split(":", 1)
        groups.setdefault((r["source"], campaign, rest.rsplit(":", 1)[0]), []).append(json.loads(r["payload"])["read"])
    out = []
    for (source, campaign, email), reads in sorted(groups.items()):
        p = combine(reads)
        link = next((e for e in sent_to.get(email, []) if e["tool"] == source and p["last_sent"]
                     and p["last_sent"] >= e["day"]), None)
        out.append({"source": source, "campaign": _latest(reads, "campaign") or UNNAMED, "email": email,
                    **{k: p[k] for k in ("sent", "replied", "interested", "meeting", "bounced", "unsubscribed",
                                         "steps_sent", "template", "first_sent", "last_sent")},
                    "via_export": {k: link[k] for k in ("tool", "plan", "version", "arm")} if link else None})
    return out


def contacted(con) -> dict[str, list[dict]]:
    """Who another tool emailed, by address: [{tool, campaign, first_sent, replied}], for 'also contacted by'."""
    out: dict[str, list[dict]] = {}
    for h in history(con):
        if h["sent"]:
            out.setdefault(h["email"], []).append({"tool": TOOL_NAMES[h["source"]], "campaign": h["campaign"],
                                                   "first_sent": h["first_sent"], "replied": h["replied"]})
    return out
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/platforms.py tests/test_platforms.py
git commit -s -m "feat: An opt-out found in an import goes on do-not-contact once; history and exports for the other modules

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Inbound leads

**Files:**
- Modify: `src/hunter/platforms.py` (a section before `# --- stops, history and exports`)
- Modify: `tests/test_platforms.py`

**Spec:** §4 ruling on inbound, §8 (the layout, outcomes, where inbound counts, double counting), §10 (inbound identity), §12 (`outcomes` onto the fixed meanings only), §13.

**Interfaces:**
- Consumes: Tasks 1 to 3 (`columns_of`, `_cell`, `_extra`, `flag`, `_rows`, `_counted`); `ingest.norm_name`, `ingest.norm_domain`, `ingest.resolve_account`, `ingest.put_source`, `ingest.upsert_object`, `ingest.add_link`.
- Produces: `MEANINGS = ("booked a meeting", "nothing decided", "no meeting", "won", "lost")`; `OUTCOMES: dict[str, str]`; `DOUBLE_COUNT`; `_mapping(outcomes) -> {value: meaning}` (refuses a meaning outside `MEANINGS`); `read_inbound(cols, raw, mapping) -> dict` with `date, email, domain, company, name, title, channel, meeting ("yes" | "no" | None), outcome ("won" | "lost" | "open" | None), account, unread`; `import_inbound(con, path, outcomes=None) -> dict` with `file, kind ("inbound"), layout ("inbound"), rows, skipped, merged_rows, new_or_changed, leads, meetings, won, lost, also_deals_elsewhere, channels, unreadable, columns` and, when they apply, `warning` and `next`. Deal props: `origin ("inbound"), channel, create_date, meeting, outcome`; never `replied`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_platforms.py`:

```python
# --- inbound leads ------------------------------------------------------------------------


def test_the_inbound_fixture_imports_with_the_counts_it_was_built_to_give(con):
    out = platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert {k: out[k] for k in ("rows", "leads", "skipped", "meetings", "won", "lost", "also_deals_elsewhere")} == {
        "rows": 10, "leads": 8, "skipped": 2, "meetings": 2, "won": 2, "lost": 1, "also_deals_elsewhere": 0}
    assert out["channels"] == {"Demo form": 3, "Pricing page": 3, "Partner list": 2}
    assert out["unreadable"] == {"outcome": {"Pending review": 1}} and "outcomes" in out["next"]
    assert out["columns"]["unknown"] == ["UTM Campaign"] and "Employees" in out["columns"]["read"]
    assert len(deals(con, "inbound")) == 8


@pytest.mark.parametrize("value, meeting, outcome", [
    *[(v, "yes", "open") for v in ("meeting booked", "demo booked", "meeting held", "demo held", "no show")],
    *[(v, None, "open") for v in ("qualified", "sales accepted", "new", "open", "in progress", "working")],
    *[(v, "no", "open") for v in ("disqualified", "not a fit", "no response", "spam", "junk")],
    *[(v, None, "won") for v in ("won", "closed won", "customer", "paid")],
    *[(v, None, "lost") for v in ("lost", "closed lost", "churned")],
    ("pending review", None, None),
])
def test_each_inbound_outcome_means_what_the_table_says(value, meeting, outcome):
    cols = platforms.columns_of(platforms.INBOUND, {}, ["date", "email", "outcome"])
    lead = platforms.read_inbound(cols, {"date": "2026-09-01", "email": "a@b.example", "outcome": value}, {})
    assert (lead["meeting"], lead["outcome"]) == (meeting, outcome)


def test_an_explicit_meeting_or_won_column_wins_and_won_does_not_imply_a_meeting():
    cols = platforms.columns_of(platforms.INBOUND, {}, ["date", "email", "outcome", "meeting booked", "won"])
    row = {"date": "2026-09-01", "email": "a@b.example", "outcome": "demo booked", "meeting booked": "no", "won": "yes"}
    lead = platforms.read_inbound(cols, row, {})
    assert (lead["meeting"], lead["outcome"]) == ("no", "won")
    signup = platforms.read_inbound(cols, {"date": "2026-09-01", "email": "a@b.example", "outcome": "paid"}, {})
    assert (signup["meeting"], signup["outcome"]) == (None, "won")


def test_an_inbound_deal_has_its_origin_channel_date_and_outcome_and_no_replied_field(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    got = deals(con, "inbound")
    ana = got["inbound:ana@brightledger.example:2026-09-01"]
    assert {k: ana[k] for k in ("origin", "channel", "create_date", "meeting", "outcome")} == {
        "origin": "inbound", "channel": "Demo form", "create_date": "2026-09-01", "meeting": "yes", "outcome": "open"}
    assert "replied" not in ana and "outcome" not in got["inbound:eli@maple.example:2026-09-05"]
    assert got["inbound:oak.example:2026-09-06"]["meeting"] == "yes"
    assert got["inbound:hal@gmail.com:2026-09-07"]["outcome"] == "open"


def test_the_owner_s_meaning_for_an_unreadable_outcome_is_read_on_the_next_import(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    again = platforms.import_inbound(con, FIXTURES / "inbound.csv", {"Pending review": "lost"})
    assert again["new_or_changed"] == 1 and again["unreadable"] == {}
    assert deals(con, "inbound")["inbound:eli@maple.example:2026-09-05"]["outcome"] == "lost"


def test_a_meaning_outside_the_fixed_list_is_refused(con):
    with pytest.raises(ValueError, match="'maybe later' is not a meaning Hunter reads"):
        platforms.import_inbound(con, FIXTURES / "inbound.csv", {"Pending review": "maybe later"})


def test_an_inbound_file_without_a_date_column_imports_nothing(con, tmp_path):
    path = write_csv(tmp_path / "leads.csv", [{"Email": "a@b.example", "Company": "B"}])
    with pytest.raises(ValueError, match="has no column for a date"):
        platforms.import_inbound(con, path)


def test_the_same_inbound_file_twice_changes_nothing(con):
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    before = snapshot(con)
    assert platforms.import_inbound(con, FIXTURES / "inbound.csv")["new_or_changed"] == 0 and snapshot(con) == before


def test_a_lead_whose_company_already_has_a_crm_deal_is_flagged_as_maybe_counted_twice(con, tmp_path):
    from hunter import ingest

    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", [
        {"Record ID": "9", "Deal Name": "Northwind renewal", "Deal Stage": "Closed Won", "Company Domain": "northwind.example"}]))
    out = platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert out["also_deals_elsewhere"] == 1 and "counted twice" in out["warning"]
    assert platforms.import_inbound(con, FIXTURES / "inbound.csv")["also_deals_elsewhere"] == 1
    northwind = con.execute("SELECT COUNT(*) FROM link WHERE type='deal_account' AND to_id="
                            "(SELECT id FROM object WHERE type='account' AND key='northwind.example')").fetchone()[0]
    assert northwind == 2  # not merged: one deal in two sources is two deals
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL with `AttributeError: module 'hunter.platforms' has no attribute 'import_inbound'` (and `read_inbound`).

- [ ] **Step 3: Write the implementation**

In `src/hunter/platforms.py`, replace:

```python
# --- stops, history and exports: what outreach and the other modules read ------------------
```

with:

```python
# --- inbound leads ------------------------------------------------------------------------

MEANINGS = ("booked a meeting", "nothing decided", "no meeting", "won", "lost")
OUTCOMES = {
    **dict.fromkeys(("meeting booked", "demo booked", "meeting held", "demo held", "no show"), "booked a meeting"),
    **dict.fromkeys(("qualified", "sales accepted", "new", "open", "in progress", "working"), "nothing decided"),
    **dict.fromkeys(("disqualified", "not a fit", "no response", "spam", "junk"), "no meeting"),
    **dict.fromkeys(("won", "closed won", "customer", "paid"), "won"),
    **dict.fromkeys(("lost", "closed lost", "churned"), "lost"),
}
DOUBLE_COUNT = ("{n} of these companies already have deals from another source, such as a CRM export. When you ask "
                "who buys, those may be counted twice: one deal in two sources is two deals.")


def _mapping(outcomes: dict | None) -> dict[str, str]:
    """The owner's meanings for outcome values Hunter could not read, onto the fixed meanings only."""
    out = {}
    for value, meaning in (outcomes or {}).items():
        if norm(meaning) not in MEANINGS:
            raise ValueError(f"'{meaning}' is not a meaning Hunter reads. Use one of: {', '.join(MEANINGS)}.")
        out[norm(value)] = norm(meaning)
    return out


def read_inbound(cols: dict, raw: dict, mapping: dict[str, str]) -> dict:
    """One inbound lead, read. An explicit meeting or won column wins over the outcome. A won lead does not
    imply a meeting: self-serve signups can buy without one."""
    get = lambda field: _cell(cols, raw, field) or ""
    unread: list[list[str]] = []
    date_text = get("date")
    date = ingest.parse_date(date_text)
    if date_text and not date:
        unread.append(["date", date_text])
    outcome = get("outcome")
    meaning = (mapping.get(norm(outcome)) or OUTCOMES.get(norm(outcome))) if outcome else None
    if outcome and not meaning:
        unread.append(["outcome", outcome])
    meeting = {"booked a meeting": YES, "no meeting": NO}.get(meaning)
    result = {"won": "won", "lost": "lost"}.get(meaning, "open" if meaning else None)
    for field in ("meeting", "won"):
        text = _cell(cols, raw, field)
        if text is None or not text.strip():
            continue
        got = flag(text)
        if got is None:
            unread.append([field, text])
        elif field == "meeting":
            meeting = got
        elif got == YES:
            result = "won"
    name = get("name") or " ".join(filter(None, [get("first_name"), get("last_name")]))
    account, title = _extra(cols, raw)
    return {"date": date, "email": get("email").lower() if "@" in get("email") else "", "domain": ingest.norm_domain(get("domain")),
            "company": get("company"), "name": name, "title": get("title") or title, "channel": get("channel"),
            "meeting": meeting, "outcome": result, "account": account, "unread": unread}


def _inbound_deal(con, ident: str, src_id: int, lead: dict) -> None:
    """The lead as a deal with origin inbound, and its company and person."""
    domain = lead["domain"] or lead["email"].rpartition("@")[2]
    account = ingest.resolve_account(con, src_id, "inbound", lead["company"] or None, domain, props=lead["account"])
    who = lead["name"] or lead["email"] or lead["company"] or lead["domain"]
    where = lead["company"] or lead["domain"] or "an unnamed company"
    channel = lead["channel"]
    props = {"origin": "inbound", "channel": channel, "create_date": lead["date"], "meeting": lead["meeting"],
             "outcome": lead["outcome"]}
    deal = ingest.upsert_object(con, "deal", f"inbound:{ident}", f"{who} at {where} (inbound{', ' + channel if channel else ''})",
                                props, src_id)
    if account:
        ingest.add_link(con, "deal_account", deal, account, src_id)
    if lead["email"]:
        known = con.execute("SELECT name FROM object WHERE type='contact' AND key=?", (lead["email"],)).fetchone()
        contact = ingest.upsert_object(con, "contact", lead["email"], lead["name"] or (known["name"] if known else lead["email"]),
                                       {"email": lead["email"], "title": lead["title"]}, src_id)
        ingest.add_link(con, "deal_contact", deal, contact, src_id)
        if account:
            ingest.add_link(con, "contact_account", contact, account, src_id)


def import_inbound(con, path: str | Path, outcomes: dict | None = None) -> dict:
    """Import one file of inbound leads: form fills, demo requests, signups. Each lead becomes a deal with origin
    inbound, known by its email (or domain, or company) and date. Safe to repeat. All or nothing.

    outcomes maps values Hunter could not read onto its fixed meanings, such as {"pending review": "nothing decided"}.
    """
    path = Path(path)
    mapping = _mapping(outcomes)
    headers, raws = _rows(path)
    cols = columns_of(INBOUND, {}, headers)
    missing = [what for what, fields in (("a date", ("date",)), ("an email, website or company", ("email", "domain", "company")))
               if not any(f in cols["fields"] for f in fields)]
    if missing:
        raise ValueError(f"{path.name} has no column for {' or '.join(missing)}, so nothing was imported. Its columns are: "
                         f"{', '.join(h for h in headers if h)}.")
    counts = {"rows": len(raws), "skipped": 0, "merged_rows": 0, "new_or_changed": 0}
    merged: dict[str, tuple[dict, dict]] = {}
    for raw in raws:
        lead = read_inbound(cols, raw, mapping)
        key = lead["email"] or lead["domain"] or ingest.norm_name(lead["company"])
        if not lead["date"] or not key:
            counts["skipped"] += 1
            continue
        ident = f"{key}:{lead['date']}"
        if ident in merged:
            counts["merged_rows"] += 1
            raw = {**merged[ident][0], **{k: v for k, v in raw.items() if str(v).strip()}}
            lead = read_inbound(cols, raw, mapping)
        merged[ident] = (raw, lead)
    elsewhere = set()
    with ingest.all_or_nothing(con):
        for ident, (raw, lead) in merged.items():
            src_id, new = ingest.put_source(con, "inbound", "inbound", ident, {"row": raw, "read": lead}, source_ts=lead["date"])
            if new:
                _inbound_deal(con, ident, src_id, lead)
            counts["new_or_changed"] += new
            other = con.execute(  # the lead's company already has a deal from another source
                "SELECT l.to_id FROM object i JOIN link l ON l.from_id=i.id AND l.type='deal_account' JOIN link m ON "
                "m.to_id=l.to_id AND m.type='deal_account' JOIN object d ON d.id=m.from_id WHERE i.type='deal' AND "
                "i.key=? AND d.key NOT LIKE 'inbound:%' LIMIT 1", (f"inbound:{ident}",)).fetchone()
            if other:
                elsewhere.add(other[0])
        leads = [lead for _, lead in merged.values()]
        channels: dict[str, int] = {}
        for lead in leads:
            channels[lead["channel"] or "none given"] = channels.get(lead["channel"] or "none given", 0) + 1
        counts.update(leads=len(leads), meetings=sum(l["meeting"] == YES for l in leads),
                      won=sum(l["outcome"] == "won" for l in leads), lost=sum(l["outcome"] == "lost" for l in leads),
                      also_deals_elsewhere=len(elsewhere))
        if counts["new_or_changed"]:
            log(con, "platform_import", "hunter", kind="inbound", layout="inbound", **counts)
    result = {"file": path.name, "kind": "inbound", "layout": "inbound", **counts, "channels": channels,
              "unreadable": _counted([u for _, lead in merged.values() for u in lead["unread"]]),
              "columns": {"read": list(cols["fields"].values()) + list(cols["extra"]), "ignored": cols["ignored"],
                          "unknown": cols["unknown"]}}
    if elsewhere:
        result["warning"] = DOUBLE_COUNT.format(n=len(elsewhere))
    if result["unreadable"].get("outcome"):
        result["next"] = ("Ask the owner what each unreadable outcome means, then import the file again with outcomes, "
                          f"for example {{\"pending review\": \"nothing decided\"}}. Meanings: {', '.join(MEANINGS)}.")
    return result


# --- stops, history and exports: what outreach and the other modules read ------------------
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/platforms.py tests/test_platforms.py
git commit -s -m "feat: Import inbound leads with their outcomes, and warn when a company may be counted twice

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: `hunter_import` reads other tools' results and inbound leads

**Files:**
- Modify: `src/hunter/platforms.py` (append `import_path`)
- Modify: `src/hunter/ingest.py` (`import_path` only)
- Modify: `src/hunter/mcp_server.py` (`hunter_import` only)
- Modify: `tests/test_platforms.py`

**Spec:** §5 (`import_path` asks platforms first, then falls back), §7 steps 1 to 4, §12 (`kind` outbound and inbound, `layout`, `outcomes`), §13 (the demo refuses).

**Interfaces:**
- Consumes: Tasks 1 to 5. `ingest.import_path(con, path, kind=None, product=None, columns=None)` as the ontology build left it.
- Produces: `platforms.import_path(con, path, kind=None, layout=None, outcomes=None) -> {"imported": [result], "not_imported": [], "conversations": None}`; `ingest.import_path(con, path, kind=None, product=None, columns=None, layout=None, outcomes=None)`; a folder's recognised tool exports are imported after its CRM files and listed in `imported` with `kind` `outbound`, or under `not_imported` with the two-layouts reason; `mcp_server.hunter_import(path, kind="", product="", columns=None, layout="", outcomes=None)`. The tool list is unchanged.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_platforms.py`:

```python
# --- through hunter_import --------------------------------------------------------------


def test_hunter_import_recognises_a_tool_s_export_on_its_own_and_names_the_layout(con, tmp_path):
    from hunter import ingest

    out = ingest.import_path(con, FIXTURES / "instantly.csv")
    assert out["imported"][0]["layout"] == "instantly" and out["imported"][0]["kind"] == "outbound"
    generic = ingest.import_path(con, FIXTURES / "generic-outbound.csv", "outbound")
    assert generic["imported"][0]["layout"] == "generic"
    inbound = ingest.import_path(con, FIXTURES / "inbound.csv", "inbound", outcomes={"pending review": "nothing decided"})
    assert inbound["imported"][0]["leads"] == 8 and inbound["imported"][0]["unreadable"] == {}


def test_without_a_kind_a_file_no_layout_recognises_is_read_as_today(con):
    from hunter import ingest

    out = ingest.import_path(con, FIXTURES / "generic-outbound.csv")
    assert out["imported"][0]["kind"] != "outbound"


def test_a_folder_holding_a_crm_export_and_two_tools_exports_reads_each_one(con, tmp_path):
    from hunter import ingest

    folder = tmp_path / "exports"
    folder.mkdir()
    write_csv(folder / "deals.csv", DEALS)
    for name in ("instantly.csv", "smartlead.csv"):
        (folder / name).write_bytes((FIXTURES / name).read_bytes())
    write_csv(folder / "both.csv", [{"Email": "a@b.example", "Lead Status": "sent", "Campaign": "c",
                                     "lead_category": "", "campaign_name": "c"}])
    out = ingest.import_path(con, folder)
    assert [(i["file"], i["kind"]) for i in out["imported"]] == [("deals.csv", "deal"), ("instantly.csv", "outbound"),
                                                                  ("smartlead.csv", "outbound")]
    assert out["not_imported"][0]["file"] == "both.csv" and "two layouts" in out["not_imported"][0]["reason"]


@pytest.mark.parametrize("kwargs, message", [
    ({"kind": "deal", "layout": "instantly"}, "go with kind outbound or inbound"),
    ({"kind": "outbound", "outcomes": {"x": "won"}}, "outcomes go with kind inbound"),
    ({"kind": "inbound", "layout": "instantly"}, "layout goes with kind outbound"),
])
def test_layout_and_outcomes_go_with_their_own_kind(con, kwargs, message):
    from hunter import ingest

    with pytest.raises(ValueError, match=message):
        ingest.import_path(con, FIXTURES / "instantly.csv", **kwargs)


def test_kind_outbound_needs_one_csv_file(con):
    from hunter import ingest

    with pytest.raises(ValueError, match="Give one .csv file with kind outbound or inbound"):
        ingest.import_path(con, FIXTURES, "outbound")


def test_the_demo_refuses_every_import_of_another_tool_s_results(con):
    from hunter import ingest

    ingest.import_rows(con, "account", [{"_id": "s1", "name": "Sample Co"}], "sample")
    with pytest.raises(ValueError, match="The demo is on"):
        ingest.import_path(con, FIXTURES / "instantly.csv")


def test_the_import_tool_takes_layout_and_outcomes():
    import inspect

    from hunter import mcp_server

    params = inspect.signature(mcp_server.hunter_import).parameters
    assert {"layout", "outcomes"} <= set(params)
    doc = " ".join(mcp_server.hunter_import.__doc__.split())
    assert "kind outbound" in doc and "kind inbound" in doc and "Opens are never read" in doc
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL: `TypeError: import_path() got an unexpected keyword argument 'outcomes'`, the folder test reading `instantly.csv` as contacts, and the tool test missing `layout`.

- [ ] **Step 3: Write the implementation**

Append to `src/hunter/platforms.py`:

```python
def import_path(con, path: str | Path, kind: str | None = None, layout: str | None = None,
                outcomes: dict | None = None) -> dict:
    """One CSV of another tool's results (kind outbound, or recognised by its headers) or of inbound leads (kind
    inbound), in the shape ingest.import_path returns."""
    path = Path(path)
    if kind not in (None, *KINDS):
        raise ValueError("layout and outcomes go with kind outbound or inbound.")
    if not path.is_file() or path.suffix.lower() != ".csv":
        raise ValueError("Give one .csv file with kind outbound or inbound. In a folder, other tools' exports are "
                         "recognised by their columns.")
    if kind == "inbound" or (kind is None and outcomes):
        if layout:
            raise ValueError("layout goes with kind outbound. Inbound leads have one layout, Hunter's own.")
        result = import_inbound(con, path, outcomes)
    else:
        if outcomes:
            raise ValueError("outcomes go with kind inbound.")
        result = import_outbound(con, path, layout)
    return {"imported": [result], "not_imported": [], "conversations": None}
```

In `src/hunter/ingest.py`, replace:

```python
def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None, columns: dict | None = None) -> dict:
    """Import one CSV, a folder of CSV exports and conversation files, a Slack export, or product docs (kind product_doc).

    columns names the header for each of Hunter's names in one CSV, and wins over the synonyms.
    """
```

with:

```python
def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None, columns: dict | None = None,
                layout: str | None = None, outcomes: dict | None = None) -> dict:
    """Import one CSV, a folder of CSV exports and conversation files, a Slack export, or product docs (kind product_doc).

    columns names the header for each of Hunter's names in one CSV, and wins over the synonyms. Another outbound
    tool's export is recognised by its headers, or read with kind outbound (and layout); a file of inbound leads is
    read with kind inbound (and outcomes). See platforms.py.
    """
    from . import platforms  # here, not at the top: platforms imports this module
```

In `src/hunter/ingest.py`, replace:

```python
    if path.is_file():
```

with:

```python
    if kind in platforms.KINDS or layout or outcomes or (not kind and not columns and platforms.claims(path)):
        return platforms.import_path(con, path, kind, layout, outcomes)
    if path.is_file():
```

In `src/hunter/ingest.py`, replace:

```python
    found, not_imported = [], []
    for file in sorted(p for p in path.rglob("*.csv") if not any(part.startswith(".") for part in p.relative_to(path).parts)):
```

with:

```python
    found, not_imported, later = [], [], []
    for file in sorted(p for p in path.rglob("*.csv") if not any(part.startswith(".") for part in p.relative_to(path).parts)):
        if platforms.claims(file):  # another tool's export: read after the CRM's files, so its companies match theirs
            later.append(file)
            continue
```

In `src/hunter/ingest.py`, replace:

```python
    has_text = any(p.suffix.lower() in (".md", ".txt") for p in path.rglob("*") if p.is_file())
```

with:

```python
    for file in later:
        try:
            imported.append(platforms.import_outbound(con, file))
        except ValueError as error:  # two layouts match: that file waits for the owner to name its tool
            not_imported.append({"file": file.name, "reason": str(error)})
    has_text = any(p.suffix.lower() in (".md", ".txt") for p in path.rglob("*") if p.is_file())
```

In `src/hunter/mcp_server.py`, replace:

```python
def hunter_import(path: str, kind: str = "", product: str = "", columns: dict | None = None) -> dict:
    """Import a CSV export; a folder of CSV exports and conversation files (.md, .txt); a Slack export (its .zip or
    folder, after set_slack_channels); or the company's own product docs.
```

with:

```python
def hunter_import(path: str, kind: str = "", product: str = "", columns: dict | None = None, layout: str = "",
                  outcomes: dict | None = None) -> dict:
    """Import a CSV export; a folder of CSV exports and conversation files (.md, .txt); a Slack export (its .zip or
    folder, after set_slack_channels); the company's own product docs; another outbound tool's results; or inbound leads.
```

In `src/hunter/mcp_server.py`, replace:

```python
    """
    with closing(store.connect()) as con:
        return ingest.import_path(con, path, kind or None, product or None, columns or None)
```

with:

```python
    kind outbound reads an export of past campaigns from another tool (Instantly, Smartlead, lemlist, Apollo or HubSpot
    sequences are recognised by their columns; layout names the tool when two match, or generic). kind inbound reads
    form fills, demo requests and signups; outcomes maps values Hunter could not read onto booked a meeting, nothing
    decided, no meeting, won or lost, for example {"pending review": "nothing decided"}. The result names the layout
    used and every column it did not read. Opens are never read.
    """
    with closing(store.connect()) as con:
        return ingest.import_path(con, path, kind or None, product or None, columns or None, layout or None, outcomes or None)
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS, `tests/test_mcp.py` included: still twenty-three tools.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/platforms.py src/hunter/ingest.py src/hunter/mcp_server.py tests/test_platforms.py
git commit -s -m "feat: hunter_import reads other tools' results and inbound leads, by their columns or by kind

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Counts by source in patterns, and imported results kept out of estimated chances

**Files:**
- Modify: `src/hunter/analyze.py`
- Modify: `src/hunter/predict.py` (`OUTCOME_NAMES` only)
- Modify: `src/hunter/mcp_server.py` (`hunter_win_loss`, `hunter_find_patterns`)
- Modify: `tests/test_platforms.py`

**Spec:** §2 (goal `meeting` counts inbound and says how many deals came from each source), §5 (`DEAL_SKIP`, `counted_by_source`, `source`), §8 "Where inbound counts", §10 "Kept apart", §12; and this plan's ruling on predictions.

**Interfaces:**
- Consumes: Tasks 3 to 5.
- Produces: `analyze.deals` rows gain `source` (the deal key before its first `:`); `analyze.counted_by_source(all_deals) -> {source: decided deals}`; `analyze.from_source(all_deals, source) -> list` (raises "No deal came from 'x'. Sources: …"); `win_loss(con, dimension=None, min_n=5, goal="won", source=None)` and `patterns(con, min_n=5, goal="won", source=None)`, each result with `counted_by_source`; `DEAL_SKIP` gains `interested, bounced, unsubscribed, reply_step, steps_sent, first_sent`; `predict.OUTCOME_NAMES` gains `interested, bounced, unsubscribed, reply_step, steps_sent`; `hunter_win_loss(dimension="", goal="won", source="")`, `hunter_find_patterns(min_deals=5, goal="won", source="")`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_platforms.py`:

```python
# --- patterns, predictions and the plan's counts -------------------------------------------


def test_who_books_a_meeting_counts_inbound_leads_and_says_how_many_came_from_each_source(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    meeting = analyze.patterns(con, goal="meeting")
    assert meeting["counted_by_source"] == {"inbound": 3, "instantly": 2}
    assert meeting["won"] + meeting["lost"] == 5


def test_who_replies_leaves_inbound_leads_out(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    replied = analyze.win_loss(con, goal="replied")
    assert replied["counted_by_source"] == {"instantly": 6} and (replied["won"], replied["lost"]) == (2, 4)


def test_the_source_filter_counts_one_source_only_and_an_unknown_source_is_refused(con, tmp_path):
    from hunter import analyze, ingest

    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    everything = analyze.win_loss(con)
    assert everything["counted_by_source"] == {"inbound": 3, "csv": 2}
    only = analyze.patterns(con, source="inbound")
    assert only["counted_by_source"] == {"inbound": 3} and (only["won"], only["lost"]) == (2, 1)
    with pytest.raises(ValueError, match="No deal came from 'lemlist'. Sources: csv, inbound."):
        analyze.win_loss(con, source="lemlist")


def test_an_imported_outreach_result_is_never_a_pattern_dimension(con):
    from hunter import analyze

    platforms.import_outbound(con, FIXTURES / "smartlead.csv")
    dims = set(analyze.win_loss(con, goal="replied")["dimensions"])
    assert {"campaign", "template", "sender", "origin"} <= dims
    assert not dims & {"interested", "unsubscribed", "reply_step", "steps_sent", "first_sent"}


def test_imported_sends_never_become_prospects_for_estimated_chances(con):
    from hunter import predict

    before = predict.prospect_units(con, "2026-12-15")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    assert predict.prospect_units(con, "2026-12-15") == before


def test_an_imported_deal_carries_its_source_into_estimated_chances_and_no_outreach_result(con):
    from hunter import predict

    platforms.import_inbound(con, FIXTURES / "inbound.csv")
    platforms.import_outbound(con, FIXTURES / "instantly.csv")
    units, _ = predict.deal_units(con, predict.today())
    sources = {f.value for u in units for f in u.features if f.name == "source"}
    assert sources == {"inbound", "instantly"}
    excluded, _ = predict.guard(units)
    assert {"interested", "unsubscribed", "steps_sent"} <= {e["dimension"] for e in excluded}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_platforms.py`
Expected: FAIL with `KeyError: 'counted_by_source'`, `TypeError: patterns() got an unexpected keyword argument 'source'`, `interested` among the dimensions, and the guard not excluding `interested`. The prospect test already passes: it pins today's behaviour.

- [ ] **Step 3: Write the implementation**

In `src/hunter/analyze.py`, replace:

```python
DEAL_SKIP = {"name", "stage", "outcome", "amount", "close_date", "create_date", "replied", "meeting"}
```

with:

```python
DEAL_SKIP = {"name", "stage", "outcome", "amount", "close_date", "create_date", "replied", "meeting",
             # an outreach result restated, kept on imported deals for the loop and the reports (platforms.py)
             "interested", "bounced", "unsubscribed", "reply_step", "steps_sent", "first_sent"}
```

In `src/hunter/analyze.py`, replace:

```python
    for r in con.execute("SELECT id, name, props FROM object WHERE type='deal' ORDER BY id"):
```

with:

```python
    for r in con.execute("SELECT id, key, name, props FROM object WHERE type='deal' ORDER BY id"):
```

In `src/hunter/analyze.py`, replace:

```python
            "id": r["id"], "name": r["name"], "outcome": _result(props, goal),
```

with:

```python
            "id": r["id"], "name": r["name"], "source": r["key"].split(":", 1)[0], "outcome": _result(props, goal),
```

In `src/hunter/analyze.py`, replace:

```python
        "closed": won + lost, "win_rate": _rate(won, lost),
    }
```

with:

```python
        "closed": won + lost, "win_rate": _rate(won, lost),
        "counted_by_source": counted_by_source(all_deals),
    }


def counted_by_source(all_deals: list[dict]) -> dict[str, int]:
    """How many of the compared deals came from each source, such as hubspot, sellbird, instantly or inbound."""
    out: dict[str, int] = {}
    for deal in all_deals:
        if deal["outcome"] in DECIDED:
            out[deal["source"]] = out.get(deal["source"], 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def from_source(all_deals: list[dict], source: str | None) -> list[dict]:
    """Only the deals from one source, when one is named. Imported history is never mixed in silently."""
    if not source:
        return all_deals
    known = sorted({d["source"] for d in all_deals})
    if source not in known:
        raise ValueError(f"No deal came from '{source}'. Sources: {', '.join(known) or 'none yet'}.")
    return [d for d in all_deals if d["source"] == source]
```

In `src/hunter/analyze.py`, replace:

```python
def win_loss(con, dimension: str | None = None, min_n: int = MIN_N, goal: str = "won") -> dict:
    """Counts for a goal, overall or grouped by one dimension. 'won' counts deals where the goal happened."""
    all_deals = deals(con, goal)
```

with:

```python
def win_loss(con, dimension: str | None = None, min_n: int = MIN_N, goal: str = "won", source: str | None = None) -> dict:
    """Counts for a goal, overall or grouped by one dimension. 'won' counts deals where the goal happened."""
    all_deals = from_source(deals(con, goal), source)
```

In `src/hunter/analyze.py`, replace:

```python
def patterns(con, min_n: int = MIN_N, goal: str = "won") -> dict:
    """Every value that separates deals where the goal happened from deals where it did not."""
    all_deals = deals(con, goal)
```

with:

```python
def patterns(con, min_n: int = MIN_N, goal: str = "won", source: str | None = None) -> dict:
    """Every value that separates deals where the goal happened from deals where it did not."""
    all_deals = from_source(deals(con, goal), source)
```

In `src/hunter/predict.py`, replace:

```python
OUTCOME_NAMES = {"outcome", "stage", "close_date", "replied", "meeting", "is_closed", "is_closed_won"}
```

with:

```python
OUTCOME_NAMES = {"outcome", "stage", "close_date", "replied", "meeting", "is_closed", "is_closed_won",
                 "interested", "bounced", "unsubscribed", "reply_step", "steps_sent"}  # an imported outreach result
```

In `src/hunter/mcp_server.py`, replace:

```python
def hunter_win_loss(dimension: str = "", goal: str = "won") -> dict:
```

with:

```python
def hunter_win_loss(dimension: str = "", goal: str = "won", source: str = "") -> dict:
```

In `src/hunter/mcp_server.py`, replace:

```python
    dimension first to see which dimensions exist.
    """
    with closing(store.connect()) as con:
        return analyze.win_loss(con, dimension or None, goal=goal)


@tool
def hunter_find_patterns(min_deals: int = 5, goal: str = "won") -> dict:
    """Everything that separates deals where a goal happened from deals where it did not.

    goal is won (default: who buys), meeting (who books a meeting) or replied (who writes back; needs
    outreach results such as Sellbird's). Each pattern has counts, denominators and a label.
    """
    with closing(store.connect()) as con:
        return analyze.patterns(con, min_deals, goal)
```

with:

```python
    dimension first to see which dimensions exist. counted_by_source says how many compared deals came from each
    source (a CRM, sellbird for Hunter's own outreach, another tool such as instantly, or inbound): say it every
    time. source counts one source only.
    """
    with closing(store.connect()) as con:
        return analyze.win_loss(con, dimension or None, goal=goal, source=source or None)


@tool
def hunter_find_patterns(min_deals: int = 5, goal: str = "won", source: str = "") -> dict:
    """Everything that separates deals where a goal happened from deals where it did not.

    goal is won (default: who buys), meeting (who books a meeting) or replied (who writes back; needs
    outreach results, such as Sellbird's or another tool's imported export). Each pattern has counts, denominators
    and a label. counted_by_source says how many compared deals came from each source: say it every time. source
    counts one source only.
    """
    with closing(store.connect()) as con:
        return analyze.patterns(con, min_deals, goal, source or None)
```

- [ ] **Step 4: Run the tests and the benchmarks**

Run:

```bash
uv run pytest -q
uv run python bench/run.py --seeds 20
uv run python bench/predict/run.py --quick
```

Expected: PASS, and both benchmarks print the same numbers as before this task apart from timings (no benchmark deal has a key from another tool, and none has the new skipped fields). Keep the printed output for Task 12.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/analyze.py src/hunter/predict.py src/hunter/mcp_server.py tests/test_platforms.py
git commit -s -m "feat: Patterns say how many deals came from each source, and can count one source only

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: An opt-out or bounce found in an import stops Hunter's own emails

**Files:**
- Modify: `outreach/hunter_outreach/sendcheck.py`
- Modify: `outreach/hunter_outreach/sender.py`
- Modify: `outreach/tests/test_sendcheck.py`, `outreach/tests/test_sender.py`

**Spec:** §2 (an unsubscribe found in an import stops Hunter's own sends, proved through the six send checks), §5 (`sendcheck.py` check 2), §11, §14 "Do-not-contact"; this plan's ruling on the opt-out path.

**Interfaces:**
- Consumes: `platforms.blocked`, `platforms.why`, `platforms.exported`, `platforms.TOOL_NAMES`; `sb.cancel_approved(st, item_id, reason) -> bool`; Sellbird's `st.add_suppression(kind, value, reason, source) -> bool` and `st.is_suppressed(email)`; `actions.record_decision`.
- Produces: `sendcheck.stop_reason(con, email) -> str` ("The address opted out in Instantly's results", "The address bounced in Instantly's results", "The address was exported to Instantly for plan 3", or ""); check 2 cancels on it; `sender.imported_stops(con, st) -> {"suppressed": n, "cancelled": n}`, run in every cycle right after the inbox is read.

- [ ] **Step 1: Write the failing tests**

Append to `outreach/tests/test_sendcheck.py`:

```python
def import_results(con, tmp_path, status, **flags):
    """Another tool's export naming Ana, imported into the brain as hunter_import would."""
    from hunter import platforms

    path = tmp_path / "results.csv"
    names = ["unsubscribed", "bounced"]
    path.write_text("email,campaign,status," + ",".join(names) + "\n"
                    f"ana@lakeview.example,Spring,{status}," + ",".join(flags.get(n, "no") for n in names) + "\n")
    return platforms.import_outbound(con, path, "generic")


async def test_check_2_cancels_an_email_to_an_address_that_opted_out_in_another_tool_s_results(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address opted out in another tool's results")


async def test_check_2_cancels_an_email_to_an_address_that_bounced_in_another_tool_s_results(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "bounced", bounced="yes")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address bounced in another tool's results")


async def test_check_2_cancels_an_email_to_an_address_hunter_exported_to_another_tool(con):
    from hunter.store import log

    _, ids = await sendable(con)
    log(con, "campaign_exported", "chat", plan=1, version=1, layout="instantly", files=[], preview_id="1-x",
        leads=[{"email": "ana@lakeview.example", "arm": "arm-1"}])
    con.commit()
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == (
        "cancel", "The address was exported to Instantly for plan 1")


async def test_another_tool_s_send_or_reply_alone_does_not_cancel_hunter_s_email(con, tmp_path):
    _, ids = await sendable(con)
    import_results(con, tmp_path, "interested")
    assert await sendcheck.check_all(await ctx_for(con), item(ids[0])) == ("send", "")
```

Append to `outreach/tests/test_sender.py`:

```python
async def test_an_imported_opt_out_cancels_approved_emails_before_any_send_and_goes_on_do_not_contact(con, tmp_path):
    from hunter import platforms

    await sendable(con)
    path = tmp_path / "instantly-results.csv"
    path.write_text("email,campaign,status,unsubscribed\nana@lakeview.example,Spring,unsubscribed,yes\n")
    platforms.import_outbound(con, path, "generic")
    platforms.import_outbound(con, path, "generic")
    gmail = StandInGmail()
    out = await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    assert gmail.sent == [] and out["sent"] == 0 and statuses() == {1: "cancelled", 2: "cancelled", 3: "cancelled"}
    st = await sb.state()
    assert await st.is_suppressed("ana@lakeview.example") == "opted_out"
    assert events(con, "do_not_contact_added") == 1
    reasons = {r["error"] for r in sb.rows("SELECT error FROM outbox")}
    assert reasons == {"The address opted out in another tool's results"}


async def test_an_imported_bounce_cancels_approved_emails_only_while_they_are_still_approved(con, tmp_path):
    from hunter import platforms

    _, ids = await sendable(con)
    st = await sb.state()
    await st.update_outbox_item(ids[0], status="sent", sent_at=NOW.isoformat(timespec="seconds"))
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,bounced\nana@lakeview.example,Spring,bounced,yes\n")
    platforms.import_outbound(con, path, "generic")
    done = await sender.imported_stops(con, st)
    assert done == {"suppressed": 1, "cancelled": 2} and statuses() == {1: "sent", 2: "cancelled", 3: "cancelled"}
    assert await st.is_suppressed("ana@lakeview.example") == "bounced"
    assert await sender.imported_stops(con, st) == {"suppressed": 0, "cancelled": 0}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_sendcheck.py outreach/tests/test_sender.py`
Expected: FAIL: check 2 returns `("send", "")` for the imported opt-out, bounce and export, the cycle sends Ana's email, and `sender` has no `imported_stops`.

- [ ] **Step 3: Write the implementation**

In `outreach/hunter_outreach/sendcheck.py`, replace:

```python
from hunter import checks
```

with:

```python
from hunter import checks, platforms
```

In `outreach/hunter_outreach/sendcheck.py`, replace:

```python
    found = ctx.con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.prospect')=?"
```

with:

```python
    stopped = stop_reason(ctx.con, item["to_email"])
    if stopped:
        return "cancel", stopped
    found = ctx.con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.prospect')=?"
```

In `outreach/hunter_outreach/sendcheck.py`, replace:

```python


async def timing(ctx: Context, item: dict) -> tuple[str, str]:
```

with:

```python


def stop_reason(con, email: str) -> str:
    """Why another tool's results, or an export, stop Hunter emailing this address; "" when nothing does.

    An opt-out or bounce found in an import (platforms.blocked), or an address Hunter exported to another tool,
    which then sends to it under its own rules: Hunter never sends to it too.
    """
    address = str(email or "").strip().lower()
    stops = platforms.blocked(con)
    entry = stops.get(address) or stops.get(address.rpartition("@")[2])
    if entry:
        return f"The address {platforms.why(entry)}"
    sent = platforms.exported(con).get(address)
    if sent:
        return f"The address was exported to {platforms.TOOL_NAMES.get(sent[0]['tool'], sent[0]['tool'])} for plan {sent[0]['plan']}"
    return ""


async def timing(ctx: Context, item: dict) -> tuple[str, str]:
```

In `outreach/hunter_outreach/sender.py`, replace:

```python
from hunter import actions, checks, store
```

with:

```python
from hunter import actions, checks, platforms, store
```

In `outreach/hunter_outreach/sender.py`, replace:

```python
            if not await _guarded(con, st, now):  # the plan's guardrails could not run: nothing is sent
```

with:

```python
            await imported_stops(con, st)
            if not await _guarded(con, st, now):  # the plan's guardrails could not run: nothing is sent
```

In `outreach/hunter_outreach/sender.py`, replace:

```python


async def reply(con, st, p, sent: list[dict], message, s: dict) -> bool:
```

with:

```python


async def imported_stops(con, st) -> dict:
    """Stops found in other tools' exports. Each opt-out or bounce goes on the outreach records' do-not-contact list
    (Sellbird's suppression list, which check 2 reads), and Hunter's approved emails to that address, or to an
    address it exported, are cancelled, each only while it is still approved."""
    stops = platforms.blocked(con)
    added = cancelled = 0
    for address, entry in stops.items():
        if "@" in address:
            added += await st.add_suppression("address", address, entry["reason"], f"import:{entry['source']}")
    for row in sb.rows("SELECT id, to_email FROM outbox WHERE status='approved' AND campaign_id LIKE 'hunter:%'"):
        reason = sendcheck.stop_reason(con, row["to_email"])
        if reason and await sb.cancel_approved(st, row["id"], reason):
            actions.record_decision(con, "cancel_email", f"outbox:{row['id']}", reason=reason)
            cancelled += 1
    return {"suppressed": added, "cancelled": cancelled}


async def reply(con, st, p, sent: list[dict], message, s: dict) -> bool:
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run --project outreach pytest -q outreach/tests`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/sendcheck.py outreach/hunter_outreach/sender.py outreach/tests/test_sendcheck.py outreach/tests/test_sender.py
git commit -s -m "feat: An opt-out or bounce found in an import, or an export, stops Hunter's own emails to that address

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: The approval preview, the draft context and the report keep other tools apart

**Files:**
- Modify: `outreach/hunter_outreach/batch.py`
- Modify: `outreach/hunter_outreach/drafts.py` (`context` only)
- Modify: `outreach/hunter_outreach/report.py` (`measures`, and `other_tools` after it)
- Modify: `outreach/hunter_outreach/mcp_server.py` (`outreach_preview`'s `approve_emails` branch and docstring)
- Modify: `outreach/tests/test_batch.py`, `outreach/tests/test_drafts.py`, `outreach/tests/test_report.py`, `outreach/tests/test_counts.py`

**Spec:** §5 (`batch.py`: the approval preview leaves out exported drafts), §10 "Kept apart" (the report's separate lines; "also contacted by <tool> on <date>" in the draft context and the approval preview), §11 (an imported reply keeps the person out by default; the owner may name them), and this plan's ruling on the GTM loop.

**Interfaces:**
- Consumes: Task 8's `sendcheck.stop_reason`; `platforms.history`, `platforms.contacted`, `platforms.TOOL_NAMES`; `plan.counts`.
- Produces: `batch.left_out(con, rows, include=()) -> (rows kept, [{"to", "reason"}])`; `batch.preview(con, item_ids=None, include=())` returns `left_out` and, per email, `also_contacted`; with nothing left it raises "There are no drafts to approve. Left out: …"; `drafts.context` returns `also_contacted`; `report.other_tools(con) -> {"by_tool": {tool name: {sent, replied, interested, meetings, bounced, opted_out}}, "exported_plans": [{"tool", "plan_version", "arm", …the same counts}], "note"}`; `report.measures` gains `sent_by_another_tool`; `outreach_preview` passes `inputs["include"]` to `batch.preview`.

- [ ] **Step 1: Write the failing tests**

Append to `outreach/tests/test_batch.py`:

```python
def import_results(con, tmp_path, status, **flags):
    """Another tool's export naming Ana, imported into the brain as hunter_import would."""
    from hunter import platforms

    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date,unsubscribed\n"
                    f"ana@lakeview.example,Spring,{status},2026-10-01,{flags.get('unsubscribed', 'no')}\n")
    platforms.import_outbound(con, path, "generic")


async def test_a_draft_to_someone_who_opted_out_in_another_tool_is_left_out_and_cannot_be_included(con, tmp_path):
    await drafted(con)
    import_results(con, tmp_path, "unsubscribed", unsubscribed="yes")
    with pytest.raises(ValueError, match="ana@lakeview.example: The address opted out in another tool's results"):
        batch.preview(con, include=["ana@lakeview.example"])


async def test_someone_who_replied_in_another_tool_is_left_out_unless_the_owner_names_them(con, tmp_path):
    _, ids = await drafted(con)
    import_results(con, tmp_path, "interested")
    with pytest.raises(ValueError, match="replied in another tool's results \\(Spring\\). Name them in include"):
        batch.preview(con)
    shown = batch.preview(con, include=["Ana@Lakeview.example"])
    assert [e["id"] for e in shown["emails"]] == ids and shown["left_out"] == []
    assert shown["emails"][0]["also_contacted"] == [{"tool": "another tool", "campaign": "Spring",
                                                     "first_sent": "2026-10-01", "replied": True}]


async def test_a_draft_to_someone_only_emailed_by_another_tool_is_shown_with_that_contact(con, tmp_path):
    _, ids = await drafted(con)
    import_results(con, tmp_path, "sent")
    shown = batch.preview(con)
    assert [e["id"] for e in shown["emails"]] == ids and shown["left_out"] == []
    assert shown["emails"][0]["also_contacted"][0]["replied"] is False
```

Append to `outreach/tests/test_drafts.py`:

```python
async def test_the_draft_context_says_who_else_contacted_the_person(con, tmp_path):
    from hunter import platforms

    account, _ = await prepared(con)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana@lakeview.example,Spring,sent,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    assert drafts.context(con, account)["also_contacted"] == [
        {"tool": "another tool", "campaign": "Spring", "first_sent": "2026-10-01", "replied": False}]
```

Append to `outreach/tests/test_report.py`:

```python
async def test_sends_by_another_tool_are_a_separate_line_and_never_added_to_hunter_s_own(con, tmp_path):
    from hunter import platforms

    await sendable(con)
    gmail = StandInGmail()
    await sender.cycle(gmail=gmail, now=NOW, sleep=no_sleep)
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nzed@zinc.example,Spring,interested,2026-10-01\n"
                    "yan@yew.example,Spring,sent,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    out = report.measures(con)
    assert out["contacted"] == 1 and out["replied"] == 0
    assert out["sent_by_another_tool"]["by_tool"] == {"another tool": {"sent": 2, "replied": 1, "interested": 1,
                                                                       "meetings": 0, "bounced": 0, "opted_out": 0}}
    assert "never added" in out["sent_by_another_tool"]["note"]
```

Append to `outreach/tests/test_counts.py`:

```python
async def test_imported_history_never_changes_an_arm_s_counts_even_for_a_person_hunter_exported(con, tmp_path):
    from hunter import platforms
    from hunter_outreach import report

    _, v = await approved_plan(con)
    arm = v["arms"][0]["id"]
    await first_sent(con, arm, "p1", "2026-11-01T15:00:00")
    before = plan.counts(con, v)
    log(con, "campaign_exported", "chat", plan=v["plan"], version=v["version"], layout="generic", files=[],
        preview_id="1-x", leads=[{"email": "ana@haulier9.example", "arm": arm}])
    con.commit()
    path = tmp_path / "results.csv"
    path.write_text("email,campaign,status,sent_date\nana@haulier9.example,Plan 1,interested,2099-01-01\n"
                    "p1@people.example,Spring,unsubscribed,2026-10-01\n")
    platforms.import_outbound(con, path, "generic")
    assert plan.counts(con, v) == before
    linked = report.other_tools(con)["exported_plans"]
    assert linked == [{"tool": "another tool", "plan_version": "1.1", "arm": arm, "sent": 1, "replied": 1,
                       "interested": 1, "meetings": 0, "bounced": 0, "opted_out": 0}]
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_batch.py outreach/tests/test_drafts.py outreach/tests/test_report.py outreach/tests/test_counts.py`
Expected: FAIL: `preview() got an unexpected keyword argument 'include'`, `KeyError: 'also_contacted'`, `KeyError: 'sent_by_another_tool'`, and `report` has no `other_tools`. The `plan.counts` assertion in the last test already holds: it pins today's behaviour.

- [ ] **Step 3: Write the implementation**

In `outreach/hunter_outreach/batch.py`, replace:

```python
from hunter import actions
```

with:

```python
from hunter import actions, platforms
```

In `outreach/hunter_outreach/batch.py`, replace:

```python
def preview(con, item_ids=None) -> dict:
```

with:

```python
def left_out(con, rows: list[dict], include=()) -> tuple[list[dict], list[dict]]:
    """(drafts kept, people left out with the reason). Left out: an address another tool's results stopped or that
    Hunter exported, which no one can override; and someone who replied in another tool's results, unless the
    owner named their address in include."""
    from . import sendcheck

    named = {str(e).strip().lower() for e in include or ()}
    replied = {h["email"]: h for h in platforms.history(con) if h["replied"]}
    keep, left = [], {}
    for r in rows:
        email = str(r["to_email"]).strip().lower()
        why = sendcheck.stop_reason(con, email)
        if not why and email in replied and email not in named:
            h = replied[email]
            why = (f"They replied in {platforms.TOOL_NAMES[h['source']]}'s results ({h['campaign']}). Name them in "
                   "include to approve these emails anyway")
        if why:
            left.setdefault(email, why)
        else:
            keep.append(r)
    return keep, [{"to": email, "reason": why} for email, why in left.items()]


def preview(con, item_ids=None, include=()) -> dict:
```

In `outreach/hunter_outreach/batch.py`, replace:

```python
    rows = drafts(item_ids)
```

with:

```python
    rows, left = left_out(con, drafts(item_ids), include)
    if left and not rows:
        raise ValueError("There are no drafts to approve. Left out:\n- " + "\n- ".join(f"{x['to']}: {x['reason']}" for x in left))
```

In `outreach/hunter_outreach/batch.py`, replace:

```python
    emails = []
```

with:

```python
    elsewhere = platforms.contacted(con)
    emails = []
```

In `outreach/hunter_outreach/batch.py`, replace:

```python
                       "sources": why.get("sources", []), "arm": bound.get(r["id"])})
    if v and rows:
        emails.sort(key=lambda e: (e["arm"] or "", e["id"]))
        return {**shown, "emails": emails, "split": _split(con, v, inputs, rows), "caveat": plan.CAVEAT}
    return {**shown, "emails": emails}
```

with:

```python
                       "sources": why.get("sources", []), "arm": bound.get(r["id"]),
                       "also_contacted": elsewhere.get(str(r["to_email"]).strip().lower(), [])})
    if v and rows:
        emails.sort(key=lambda e: (e["arm"] or "", e["id"]))
        return {**shown, "emails": emails, "left_out": left, "split": _split(con, v, inputs, rows), "caveat": plan.CAVEAT}
    return {**shown, "emails": emails, "left_out": left}
```

In `outreach/hunter_outreach/drafts.py`, replace:

```python
from hunter import analyze, checks, facts, ingest
```

with:

```python
from hunter import analyze, checks, facts, ingest, platforms
```

In `outreach/hunter_outreach/drafts.py`, replace:

```python
    }
```

with:

```python
        "also_contacted": platforms.contacted(con).get(str(person["email"]).strip().lower(), []),
    }
```

In `outreach/hunter_outreach/report.py`, replace:

```python
from hunter import analyze, checks
```

with:

```python
from hunter import analyze, checks, platforms
```

In `outreach/hunter_outreach/report.py`, replace:

```python
            "plans": plans(con)}
```

with:

```python
            "plans": plans(con), "sent_by_another_tool": other_tools(con)}


OTHER_TOOLS = ("Sent by another tool, from the results you imported, not by Hunter. These counts are never added to "
               "Hunter's own above, nor to a plan arm's counts or its split.")


def other_tools(con) -> dict:
    """Imported history, kept apart from Hunter's own sends: by tool, and by plan arm for the people Hunter exported."""
    by_tool, by_arm = {}, {}
    for h in platforms.history(con):
        if not h["sent"]:
            continue
        rows = [by_tool.setdefault(platforms.TOOL_NAMES[h["source"]], Counter())]
        if h["via_export"]:
            x = h["via_export"]
            rows.append(by_arm.setdefault((x["tool"], x["plan"], x["version"], x["arm"]), Counter()))
        for counted in rows:
            counted.update(sent=1, replied=h["replied"], interested=h["interested"], meetings=h["meeting"],
                           bounced=h["bounced"], opted_out=h["unsubscribed"])
    keys = ("sent", "replied", "interested", "meetings", "bounced", "opted_out")
    return {"by_tool": {tool: {k: c[k] for k in keys} for tool, c in sorted(by_tool.items())},
            "exported_plans": [{"tool": platforms.TOOL_NAMES[t], "plan_version": f"{p}.{v}", "arm": arm, **{k: c[k] for k in keys}}
                               for (t, p, v, arm), c in sorted(by_arm.items())],
            "note": OTHER_TOOLS}
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
    draft waiting), resume_outreach, start_sender, save_plan (segments, check_set, offer, angles, arms, batch_size,
```

with:

```python
    draft waiting; include: addresses the owner named to approve although they replied in another tool's results),
    resume_outreach, start_sender, save_plan (segments, check_set, offer, angles, arms, batch_size,
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
            return batch.preview(con, (inputs or {}).get("item_ids") or None)
```

with:

```python
            return batch.preview(con, (inputs or {}).get("item_ids") or None, (inputs or {}).get("include") or ())
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run --project outreach pytest -q outreach/tests`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/batch.py outreach/hunter_outreach/drafts.py outreach/hunter_outreach/report.py outreach/hunter_outreach/mcp_server.py outreach/tests/test_batch.py outreach/tests/test_drafts.py outreach/tests/test_report.py outreach/tests/test_counts.py
git commit -s -m "feat: Approval leaves out people another tool stopped, and the report keeps other tools' sends apart

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Export, part 1: who goes in, and the files in each tool's layout

**Files:**
- Create: `outreach/hunter_outreach/export.py`
- Create: `outreach/tests/test_export.py`

**Spec:** §9 "Who goes in", "Upload layouts", "Where the file goes"; §13 (Git folder, existing file); §14 "Export" (each layout's exact headers and cell values; who is left out; formula and `{{`; Git folder; no overwrite).

**Interfaces:**
- Consumes: `plan.current`, `plan.drafted_arms`, `plan.live`, `plan.arm_name`; `batch.fingerprint`; `people.address_ok`; `checks.gate`; `sendcheck.stop_reason`, `sendcheck.STOPPED`; `settings.current`; `sb.rows`, `sb.do_not_contact_match`; `platforms.history`, `platforms.blocked`, `platforms.TOOL_NAMES`; `ingest.norm_domain`; `store.workspace_dir`.
- Produces: `export.LAYOUTS = ("instantly", "smartlead", "lemlist", "generic")`; `NAMES`; `UPLOAD` (UNVERIFIED for the vendors); `CHANGED`; `select(con, version, include=()) -> (leads, left_out)` where a lead is `{"prospect", "email", "first_name", "last_name", "company", "domain", "arm", "arm_name", "items", "fingerprints", "emails": [{"step", "subject", "body"}]}` and each left-out person is `{"to", "company", "reason"}`; `headers(layout) -> list[str]`; `table(layout, version, leads) -> str`; `sequence_text(layout, version, leads, day) -> str`; `do_not_contact(con) -> list[str]`; `folder_for(given) -> Path`; `file_names(folder, layout, plan_id, day) -> {"csv", "sequence", "do_not_contact": Path}`; `today() -> str`.

- [ ] **Step 1: Write the failing tests**

Create `outreach/tests/test_export.py`:

```python
import csv
import io
import sqlite3

import pytest
from conftest import DRAFTED_AT, approved_plan, arm_emails, planned_company, save_settings

from hunter import platforms
from hunter.store import log
from hunter_outreach import drafts, export, plan, sb


async def planned_draft(con, n=1):
    """Under the approved plan: a company that fits, its person, and three saved drafts on its arm. (account, arm)."""
    account, url = await planned_company(con, name=f"Haulier {n} Ltd", domain=f"haulier{n}.example",
                                         email=f"ana@haulier{n}.example")
    arm = drafts.context(con, account)["arm"]
    out = await drafts.save(con, account, arm_emails(url, arm), now=DRAFTED_AT)
    assert out["saved"], out
    return account, arm


def import_results(con, tmp_path, email, status, **flags):
    path = tmp_path / f"results-{status}.csv"
    path.write_text("email,campaign,status,sent_date,unsubscribed\n"
                    f"{email},Spring,{status},2026-10-01,{flags.get('unsubscribed', 'no')}\n")
    platforms.import_outbound(con, path, "generic")


def edit(item_id, **fields):
    raw = sqlite3.connect(sb.db_path())
    for name, value in fields.items():
        raw.execute(f"UPDATE outbox SET {name}=? WHERE id=?", (value, item_id))
    raw.commit()
    raw.close()


# --- who goes in -------------------------------------------------------------------------------


async def test_a_lead_is_one_person_s_three_waiting_drafts_on_a_live_arm(con):
    _, v = await approved_plan(con)
    _, arm = await planned_draft(con)
    leads, left = export.select(con, plan.current(con))
    assert left == [] and len(leads) == 1
    lead = leads[0]
    assert (lead["email"], lead["company"], lead["domain"], lead["arm"]) == (
        "ana@haulier1.example", "Haulier 1 Ltd", "haulier1.example", arm["id"])
    assert [e["step"] for e in lead["emails"]] == [1, 2, 3] and len(lead["fingerprints"]) == 3
    assert lead["arm_name"] == plan.arm_name(v, next(a for a in v["arms"] if a["id"] == arm["id"]))


async def test_people_another_tool_stopped_or_who_replied_there_are_left_out_with_the_reason(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con, 1)
    await planned_draft(con, 2)
    import_results(con, tmp_path, "ana@haulier1.example", "unsubscribed", unsubscribed="yes")
    import_results(con, tmp_path, "ana@haulier2.example", "interested")
    leads, left = export.select(con, plan.current(con))
    assert leads == []
    assert [x["reason"] for x in left] == [
        "the address opted out in another tool's results",
        "they replied in another tool's results (Spring); name them in include to export them anyway"]
    leads, left = export.select(con, plan.current(con), include=["ANA@haulier2.example"])
    assert [l["email"] for l in leads] == ["ana@haulier2.example"] and len(left) == 1


async def test_someone_already_exported_or_on_a_do_not_contact_list_is_left_out(con):
    await approved_plan(con)
    await planned_draft(con, 1)
    await planned_draft(con, 2)
    await planned_draft(con, 3)
    log(con, "campaign_exported", "chat", plan=1, version=1, layout="lemlist", files=[], preview_id="1-x",
        leads=[{"email": "ana@haulier1.example", "arm": "arm-x"}])
    con.commit()
    save_settings(con, do_not_contact=["haulier2.example"])
    st = await sb.state()
    await st.add_suppression("address", "ana@haulier3.example", "manual", "owner")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and [x["reason"] for x in left] == [
        "the address was exported to lemlist for plan 1", "the address is on your do-not-contact list",
        "the address is on do-not-contact in the outreach records"]


@pytest.mark.parametrize("field, before, reason", [
    ("subject", "=HYPERLINK(1) ", "may run as a formula"),
    ("subject", "+44 ", "may run as a formula"),
    ("body", "{{first_name}}, ", "{{ or }}"),
])
async def test_a_formula_cell_or_a_variable_holds_the_lead_and_its_text_is_never_changed(con, field, before, reason):
    await approved_plan(con)
    await planned_draft(con)
    row = sb.rows("SELECT * FROM outbox WHERE step=2")[0]
    item, value = row["id"], before + row[field]
    edit(item, **{field: value})
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and reason in left[0]["reason"]
    assert sb.rows("SELECT * FROM outbox WHERE id=?", (item,))[0][field] == value


async def test_emails_without_the_current_opt_out_line_are_held(con):
    await approved_plan(con)
    await planned_draft(con)
    save_settings(con, opt_out_line="Write back with the word stop and we will not email you again.")
    leads, left = export.select(con, plan.current(con))
    assert leads == [] and "opt-out line or postal address" in left[0]["reason"]


async def test_drafts_from_another_plan_version_or_with_no_plan_are_not_leads(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    other = {**v, "version": v["version"] + 1}
    assert export.select(con, other) == ([], [])


# --- the files -------------------------------------------------------------------------------


def test_each_layout_s_columns_are_exact():
    assert export.headers("instantly") == [
        "email", "first_name", "last_name", "company_name", "website", "hunter_subject_1", "hunter_subject_2",
        "hunter_subject_3", "hunter_body_1", "hunter_body_2", "hunter_body_3", "hunter_plan", "hunter_arm"]
    assert export.headers("smartlead") == export.headers("instantly")
    assert export.headers("lemlist")[:5] == ["email", "firstName", "lastName", "companyName", "companyDomain"]
    assert export.headers("generic") == [
        "email", "first_name", "last_name", "company", "domain", "step_1_subject", "step_1_body", "step_1_day",
        "step_2_subject", "step_2_body", "step_2_day", "step_3_subject", "step_3_body", "step_3_day", "plan", "arm"]


async def test_the_csv_holds_each_approved_word_and_keeps_line_breaks_in_quoted_cells(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    leads, _ = export.select(con, v)
    for layout in export.LAYOUTS:
        rows = list(csv.DictReader(io.StringIO(export.table(layout, v, leads))))
        assert len(rows) == 1
        body = "step_1_body" if layout == "generic" else "hunter_body_1"
        assert rows[0][body] == leads[0]["emails"][0]["body"] and "\n" in rows[0][body]
    generic = list(csv.DictReader(io.StringIO(export.table("generic", v, leads))))[0]
    assert (generic["step_1_day"], generic["step_2_day"], generic["step_3_day"], generic["plan"]) == ("0", "3", "7", "1.1")


async def test_the_sequence_file_holds_only_variables_for_a_tool_and_every_step_for_the_generic_layout(con):
    await approved_plan(con)
    await planned_draft(con)
    v = plan.current(con)
    leads, _ = export.select(con, v)
    vendor = export.sequence_text("instantly", v, leads, "2026-12-15")
    assert "Body: {{hunter_body_1}}" in vendor and "Step 2, on day 3" in vendor and "not confirmed" in vendor
    assert leads[0]["emails"][0]["body"] not in vendor
    generic = export.sequence_text("generic", v, leads, "2026-12-15")
    assert all(e["body"] in generic for e in leads[0]["emails"]) and "{{" not in generic
    assert "its own sending rules apply, not Hunter's send checks" in generic


def test_a_folder_inside_a_git_working_tree_is_refused(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    (tmp_path / "repo" / "out").mkdir()
    with pytest.raises(ValueError, match="inside a Git working tree"):
        export.folder_for(str(tmp_path / "repo" / "out"))
    with pytest.raises(ValueError, match="There is no folder at"):
        export.folder_for(str(tmp_path / "nowhere"))


def test_the_default_folder_is_the_workspace_s_exports_folder(con):
    from hunter import store

    assert export.folder_for(None) == (store.workspace_dir() / "exports").resolve()


def test_an_existing_file_is_never_overwritten(tmp_path):
    first = export.file_names(tmp_path, "instantly", 3, "2026-12-15")
    assert first["csv"].name == "instantly-plan3-2026-12-15.csv"
    first["sequence"].write_text("an earlier export")
    second = export.file_names(tmp_path, "instantly", 3, "2026-12-15")
    assert second["csv"].name == "instantly-plan3-2026-12-15-2.csv"
    assert second["do_not_contact"].name == "instantly-plan3-2026-12-15-2-do-not-contact.csv"


async def test_the_do_not_contact_file_lists_every_address_and_domain_hunter_will_not_email(con, tmp_path):
    save_settings(con, do_not_contact=["rival.example"])
    st = await sb.state()
    await st.add_suppression("address", "ann@ash.example", "opted_out", "reply")
    import_results(con, tmp_path, "bo@birch.example", "unsubscribed", unsubscribed="yes")
    assert export.do_not_contact(con) == ["ann@ash.example", "bo@birch.example", "rival.example"]
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_export.py`
Expected: FAIL at collection with `ImportError: cannot import name 'export' from 'hunter_outreach'`.

- [ ] **Step 3: Write the implementation**

Create `outreach/hunter_outreach/export.py`:

```python
"""Exporting an approved plan's leads and emails as a file another outbound tool can upload.

Hunter sends nothing through that tool and nothing to the people it exports. The preview binds every lead
and every word; the run writes the files, then cancels those drafts in Hunter's own outbox, all of them or
none. Once the other tool sends, its own sending rules apply, not Hunter's six send checks. Every upload
column name and the variable syntax below are UNVERIFIED for each vendor: they are checked against a
real upload in the trial.
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

from hunter import checks, ingest, platforms, store

from . import batch, people, plan, sb, sendcheck, settings

LAYOUTS = ("instantly", "smartlead", "lemlist", "generic")
NAMES = {"instantly": "Instantly", "smartlead": "Smartlead", "lemlist": "lemlist", "generic": "the generic layout"}
STEPS = (1, 2, 3)
FORMULA = ("=", "+", "-", "@")  # a spreadsheet may run a cell that starts with one of these as a formula
VENDOR = {"subject": "hunter_subject_{}", "body": "hunter_body_{}", "day": None, "tracking": ("hunter_plan", "hunter_arm")}
UPLOAD = {  # UNVERIFIED for all three vendors
    "instantly": {"lead": ("email", "first_name", "last_name", "company_name", "website"), **VENDOR},
    "smartlead": {"lead": ("email", "first_name", "last_name", "company_name", "website"), **VENDOR},
    "lemlist": {"lead": ("email", "firstName", "lastName", "companyName", "companyDomain"), **VENDOR},
    "generic": {"lead": ("email", "first_name", "last_name", "company", "domain"), "subject": "step_{}_subject",
                "body": "step_{}_body", "day": "step_{}_day", "tracking": ("plan", "arm")},
}
CHANGED = "Something changed after this export was shown: a lead, an email, the plan or the folder. Preview it again."


# --- who goes in -------------------------------------------------------------------------


def _version(con, plan_id) -> dict:
    v = plan.current(con)
    if not v:
        raise ValueError("There is no approved plan to export. Approve one with save_plan first.")
    if str(plan_id).strip() != str(v["plan"]):
        raise ValueError(f"Plan {plan_id} is not the approved plan. The approved plan is plan {v['plan']}.")
    return v


def _cells(lead: dict) -> list[str]:
    return [lead["email"], lead["first_name"], lead["last_name"], lead["company"], lead["domain"],
            *[part for e in lead["emails"] for part in (e["subject"], e["body"])]]


def _address_ok(con, person: dict) -> str:
    """The same rule as check 2: Hunter's latest find of this person says the address may be emailed."""
    found = con.execute("SELECT payload FROM event WHERE type='person_found' AND json_extract(payload, '$.prospect')=?"
                        " ORDER BY id DESC LIMIT 1", (person["id"],)).fetchone()
    if not found:
        return "Hunter has no record of finding this person"
    latest = json.loads(found["payload"])
    if not latest.get("sendable"):
        return latest.get("reason") or "the address is not safe to email"
    ok, why = people.address_ok(person["email"], person["email_status"], latest.get("source"))
    return "" if ok else why


def _why_not(con, s: dict, lead: dict, person: dict, stops: dict, include: set[str]) -> str:
    """Why a lead stays out of the file, or "" when it may go in. Nothing is changed to make it fit."""
    email = lead["email"]
    if sorted(e["step"] for e in lead["emails"]) != list(STEPS):
        return "it does not have all three drafts waiting"
    verdict, reason = checks.gate(con, person.get("company_id") or "")
    if verdict != "send":
        return f"its company does not pass the fit checks now ({reason})"
    if person.get("status") in sendcheck.STOPPED or person.get("status") == "accepted_offer":
        return f"the person's status in Hunter's records is {str(person['status']).replace('_', ' ')}"
    if person.get("email_status") == "invalid":
        return "the address bounced when Hunter emailed it"
    unsafe = _address_ok(con, person)
    if unsafe:
        return unsafe
    if sb.do_not_contact_match(email, s["do_not_contact"]):
        return "the address is on your do-not-contact list"
    if sb.do_not_contact_match(email, stops["suppressed"]):
        return "the address is on do-not-contact in the outreach records"
    stopped = sendcheck.stop_reason(con, email)
    if stopped:
        return stopped[0].lower() + stopped[1:]
    if person["id"] in stops["emailed"]:
        return "Hunter already emailed this person"
    replied = stops["replied"].get(email)
    if replied and email not in include:
        return (f"they replied in {platforms.TOOL_NAMES[replied['source']]}'s results ({replied['campaign']}); name them "
                "in include to export them anyway")
    if any(s["opt_out_line"] not in e["body"] or s["postal_address"] not in e["body"] for e in lead["emails"]):
        return "its emails lack the opt-out line or postal address now in your settings; draft them again"
    if any(str(c).lstrip().startswith(FORMULA) for c in _cells(lead)):
        return "a field starts with =, +, - or @, which a spreadsheet may run as a formula; Hunter does not change approved text"
    if any("{{" in str(c) or "}}" in str(c) for c in _cells(lead)):
        return "its text contains {{ or }}, which the other tool would read as a variable"
    return ""


def select(con, v: dict, include=()) -> tuple[list[dict], list[dict]]:
    """(leads ready to export, people left out with the reason). A lead is one person's three drafts, waiting for
    approval, on a live arm of this plan version."""
    s = settings.current(con)
    version = f"{v['plan']}.{v['version']}"
    drafted, live = plan.drafted_arms(con), {a["id"]: a for a in plan.live(con, v)}
    rows = sb.rows("SELECT * FROM outbox WHERE campaign_id LIKE 'hunter:%' ORDER BY campaign_id, step")
    waiting: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        mark = drafted.get(f"outbox:{r['id']}") or {}
        if r["status"] == "pending_review" and mark.get("plan_version") == version and mark.get("arm") in live:
            waiting[r["campaign_id"]].append({**r, "arm": mark["arm"]})
    persons = {p["id"]: p for p in sb.rows(
        "SELECT p.id, p.first_name, p.last_name, p.email, p.email_status, p.status, p.company_id, c.name AS company, "
        "c.domain FROM prospects p LEFT JOIN companies c ON c.id=p.company_id")}
    stops = {"suppressed": [r["value"] for r in sb.rows("SELECT value FROM suppressions")],
             "emailed": {r["prospect_id"] for r in rows if r["status"] in ("approved", "sending", "sent", "failed")},
             "replied": {h["email"]: h for h in platforms.history(con) if h["replied"]}}
    named = {str(e).strip().lower() for e in include or ()}
    leads, left = [], []
    for campaign, items in sorted(waiting.items()):
        person = persons.get(items[0]["prospect_id"], {"id": items[0]["prospect_id"]})
        email = str(items[0]["to_email"]).strip().lower()
        lead = {"prospect": person["id"], "email": email, "first_name": person.get("first_name") or "",
                "last_name": person.get("last_name") or "", "company": person.get("company") or "",
                "domain": ingest.norm_domain(person.get("domain")) or "", "arm": items[0]["arm"],
                "arm_name": plan.arm_name(v, live[items[0]["arm"]]), "items": [r["id"] for r in items],
                "fingerprints": [batch.fingerprint(r) for r in items],
                "emails": [{"step": r["step"], "subject": r["subject"], "body": r["body"]} for r in items]}
        why = _why_not(con, s, lead, person, stops, named)
        if why:
            left.append({"to": email, "company": lead["company"], "reason": why})
        else:
            leads.append(lead)
    return leads, left


# --- the files ----------------------------------------------------------------------------


def headers(layout: str) -> list[str]:
    u = UPLOAD[layout]
    if u["day"]:
        steps = [u[part].format(n) for n in STEPS for part in ("subject", "body", "day")]
    else:
        steps = [u["subject"].format(n) for n in STEPS] + [u["body"].format(n) for n in STEPS]
    return [*u["lead"], *steps, *u["tracking"]]


def table(layout: str, v: dict, leads: list[dict]) -> str:
    """The upload CSV. Bodies keep their line breaks inside quoted cells, as standard CSV allows."""
    days = dict(zip(v["sequence"]["steps"], v["sequence"]["days"]))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(headers(layout))
    for lead in leads:
        by = {e["step"]: e for e in lead["emails"]}
        if UPLOAD[layout]["day"]:
            steps = [x for n in STEPS for x in (by[n]["subject"], by[n]["body"], days[n])]
        else:
            steps = [by[n]["subject"] for n in STEPS] + [by[n]["body"] for n in STEPS]
        writer.writerow([lead["email"], lead["first_name"], lead["last_name"], lead["company"], lead["domain"], *steps,
                         f"{v['plan']}.{v['version']}", lead["arm_name"]])
    return out.getvalue()


def sequence_text(layout: str, v: dict, leads: list[dict], day: str) -> str:
    """How to set the three steps up in the tool. Each vendor step holds only the variables, so every lead gets
    the text approved for it; the generic layout writes each lead's steps out."""
    days = dict(zip(v["sequence"]["steps"], v["sequence"]["days"]))
    tool = NAMES[layout]
    lines = [f"Hunter plan {v['plan']}.{v['version']}: {len(leads)} leads for {tool}, exported {day}.", ""]
    if layout != "generic":
        lines += ["Make one campaign with three email steps. In each step put only the two variables shown, so every",
                  "lead gets the subject and text approved for them. Each text already ends with your postal address",
                  "and opt-out line.", ""]
        for n in STEPS:
            lines += [f"Step {n}, on day {days[n]}", "Subject: {{" + UPLOAD[layout]["subject"].format(n) + "}}",
                      "Body: {{" + UPLOAD[layout]["body"].format(n) + "}}", ""]
        lines += [f"These column names and the {{{{variable}}}} syntax are Hunter's reading of {tool}'s upload format.",
                  f"They are not confirmed. If {tool} refuses a column, tell Claude which one."]
    else:
        lines += ["Each lead's three emails are written out below and in the CSV's step columns.", ""]
        for lead in leads:
            lines.append(f"{lead['email']} ({lead['company'] or lead['domain']}), {lead['arm_name']}")
            for e in sorted(lead["emails"], key=lambda e: e["step"]):
                lines += [f"Step {e['step']}, on day {days[e['step']]}", f"Subject: {e['subject']}", e["body"], ""]
    lines += ["", f"Once {tool} sends these emails, its own sending rules apply, not Hunter's send checks. An opt-out it",
              f"receives reaches Hunter only when you import {tool}'s results."]
    return "\n".join(lines) + "\n"


def do_not_contact(con) -> list[str]:
    """Every address and domain Hunter will not email, for the tool's own blocklist."""
    s = settings.current(con) or {}
    values = {*s.get("do_not_contact", []), *(r["value"] for r in sb.rows("SELECT value FROM suppressions")),
              *platforms.blocked(con)}
    return sorted(str(v).strip().lower() for v in values if str(v).strip())


def folder_for(given: str | None) -> Path:
    """The export folder: the workspace's exports/, or one the owner names. Never inside a Git working tree."""
    path = Path(given).expanduser() if given else store.workspace_dir() / "exports"
    if not given:
        path.mkdir(parents=True, exist_ok=True)
    path = path.resolve()
    if not path.is_dir():
        raise ValueError(f"There is no folder at {path}. Name a folder that exists, such as your Desktop.")
    for place in (path, *path.parents):
        if (place / ".git").exists():
            raise ValueError(f"{path} is inside a Git working tree ({place}), so the file could end up in a repository. "
                             "Name another folder, such as your Desktop.")
    if not os.access(path, os.W_OK):
        raise ValueError(f"Hunter cannot write to {path}. Name another folder.")
    return path


def file_names(folder: Path, layout: str, plan_id: int, day: str) -> dict[str, Path]:
    """The three files' names. An existing file is never overwritten: the next free -2, -3 and so on is used."""
    for n in range(1, 1000):
        base = f"{layout}-plan{plan_id}-{day}" + (f"-{n}" if n > 1 else "")
        names = {"csv": folder / f"{base}.csv", "sequence": folder / f"{base}-sequence.txt",
                 "do_not_contact": folder / f"{base}-do-not-contact.csv"}
        if not any(p.exists() for p in names.values()):
            return names
    raise ValueError(f"{folder} already holds 999 exports of this plan today. Name another folder.")


def today() -> str:
    return date.today().isoformat()
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run --project outreach pytest -q outreach/tests`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/export.py outreach/tests/test_export.py
git commit -s -m "feat: Choose an approved plan's leads to export and write them in each tool's upload layout

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Export, part 2: `export_campaign`, previewed and run

**Files:**
- Modify: `outreach/hunter_outreach/export.py` (append the action)
- Modify: `outreach/hunter_outreach/sb.py` (`cancel_drafts`)
- Modify: `outreach/hunter_outreach/registry.py`
- Modify: `outreach/hunter_outreach/mcp_server.py` (`OUTREACH_ACTIONS`, `outreach_preview`)
- Modify: `outreach/tests/test_export.py`

**Spec:** §6 (the chat), §9 "The action", "The preview", "The run", "Results coming back", §12 (an action, not a tool), §13 (every export row), §14 "Export" and "Results coming back", "Contracts".

**Interfaces:**
- Consumes: Task 10; `actions.preview(con, name, target_id, inputs)`, `actions.run`; `registry.HOOKS` (run by `outreach_run` after the action); `plan.guard`, `plan.retire_preview`; `ingest.refuse_in_demo`; `store.log`.
- Produces: `sb.cancel_drafts(st, item_ids, reason) -> bool` (all or none); `export.bind(con, inputs) -> (bound inputs, leads, left_out, version)` with bound inputs `plan_id, version, event, layout, folder, include, leads: [{"prospect", "email", "arm", "items", "fingerprints"}]`; `export.preview(con, inputs) -> {preview_id, action, target, will_happen, leads, left_out, files, personal_data}`; `export.write(con, inputs, preview_id) -> {"written": True, "files", "leads", "drafts_cancelled", "next"} | {"written": False, "error", "next"}`; `export.after_run(con, done)`; `export.ACTIONS = {"export_campaign": (_describe, _apply)}`, `export.HOOKS`; event `campaign_exported` with `plan, version, layout, files, preview_id, leads: [{"email", "arm"}]`, read by `platforms.exported` (Task 4). Outreach inputs: `plan_id`, `layout`, `folder` (optional), `include` (optional).

- [ ] **Step 1: Write the failing tests**

Append to `outreach/tests/test_export.py`:

```python
# --- the action ---------------------------------------------------------------------------------


def out_folder(tmp_path):
    """A folder of the owner's for the export, apart from the test's Hunter folder."""
    folder = tmp_path / "Desktop"
    folder.mkdir(exist_ok=True)
    return folder


async def run_export(con, preview):
    from hunter import actions

    done = actions.run(con, preview["preview_id"], "test")
    return await export.after_run(con, done)


def statuses():
    return [r["status"] for r in sb.rows("SELECT status FROM outbox ORDER BY id")]


async def test_the_preview_shows_every_lead_and_word_and_says_hunter_s_checks_stop_at_the_file(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    lead = shown["leads"][0]
    assert lead["to"] == "ana@haulier1.example" and [e["step"] for e in lead["emails"]] == [1, 2, 3]
    body = sb.rows("SELECT body FROM outbox WHERE step=1")[0]["body"]
    assert lead["emails"][0]["body"] == body
    said = shown["will_happen"]
    assert "This writes 1 leads from plan 1 version 1 in Instantly's upload layout" in said
    assert "cancels their 3 drafts in Hunter's own outbox" in said and "not Hunter's six send checks" in said
    assert "personal data" in said and shown["files"]["csv"].endswith("instantly-plan1-" + export.today() + ".csv")
    assert statuses() == ["pending_review"] * 3 and not list(out_folder(tmp_path).iterdir())


async def test_the_run_writes_three_files_cancels_the_drafts_and_logs_the_export(con, tmp_path):
    await approved_plan(con)
    _, arm = await planned_draft(con)
    out = await run_export(con, export.preview(con, {"plan_id": 1, "layout": "smartlead", "folder": str(out_folder(tmp_path))}))
    assert out["written"] and out["leads"] == 1 and out["drafts_cancelled"] == 3
    files = sorted(p.name for p in out_folder(tmp_path).iterdir())
    day = export.today()
    assert files == [f"smartlead-plan1-{day}-do-not-contact.csv", f"smartlead-plan1-{day}-sequence.txt",
                     f"smartlead-plan1-{day}.csv"]
    rows = list(csv.DictReader((out_folder(tmp_path) / f"smartlead-plan1-{day}.csv").open(newline="")))
    assert rows[0]["email"] == "ana@haulier1.example" and rows[0]["hunter_plan"] == "1.1"
    assert statuses() == ["cancelled"] * 3
    assert {r["error"] for r in sb.rows("SELECT error FROM outbox")} == {"exported to Smartlead"}
    logged = con.execute("SELECT payload FROM event WHERE type='campaign_exported'").fetchall()
    assert len(logged) == 1 and '"leads": [{"email": "ana@haulier1.example", "arm": "' + arm["id"] in logged[0][0]


async def test_after_the_export_hunter_never_sends_to_that_person(con, tmp_path):
    from hunter_outreach import batch, sendcheck

    await approved_plan(con)
    await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    with pytest.raises(ValueError, match="There are no drafts to approve"):
        batch.preview(con)
    assert sendcheck.stop_reason(con, "ana@haulier1.example") == "The address was exported to Instantly for plan 1"
    assert batch.left_out(con, [{"to_email": "ana@haulier1.example"}])[1][0]["reason"].startswith("The address was exported")


@pytest.mark.parametrize("change", ["draft", "blocked", "plan", "git"])
async def test_anything_changed_after_the_preview_makes_the_run_refuse_and_write_nothing(con, tmp_path, change):
    from hunter import actions

    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
    if change == "draft":
        edit(sb.rows("SELECT id FROM outbox WHERE step=3")[0]["id"], subject="A new subject")
    elif change == "blocked":
        import_results(con, tmp_path, "ana@haulier1.example", "unsubscribed", unsubscribed="yes")
    elif change == "plan":
        actions.run(con, plan.retire_preview(con)["preview_id"], "test")
    else:
        (out_folder(tmp_path) / ".git").mkdir()
    with pytest.raises(ValueError):
        actions.run(con, shown["preview_id"], "test")
    assert statuses() == ["pending_review"] * 3
    assert not [p for p in out_folder(tmp_path).iterdir() if p.suffix in (".csv", ".txt")]


async def test_a_failure_after_writing_removes_the_files_and_leaves_the_drafts_as_they_were(con, tmp_path, monkeypatch):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "lemlist", "folder": str(out_folder(tmp_path))})

    async def broken(*args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sb, "cancel_drafts", broken)
    out = await run_export(con, shown)
    assert not out["written"] and "database is locked" in out["error"]
    assert list(out_folder(tmp_path).iterdir()) == [] and statuses() == ["pending_review"] * 3
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='campaign_export_failed'").fetchone()[0] == 1
    assert not con.execute("SELECT 1 FROM event WHERE type='campaign_exported'").fetchone()


async def test_cancelling_the_drafts_is_all_or_none(con):
    await approved_plan(con)
    await planned_draft(con)
    st = await sb.state()
    ids = [r["id"] for r in sb.rows("SELECT id FROM outbox ORDER BY id")]
    await st.approve_outbox(ids[0])
    assert not await sb.cancel_drafts(st, ids, "exported to Instantly")
    assert statuses() == ["approved", "pending_review", "pending_review"]


async def test_the_run_never_overwrites_a_file_already_there(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    shown = export.preview(con, {"plan_id": 1, "layout": "generic", "folder": str(out_folder(tmp_path))})
    (out_folder(tmp_path) / f"generic-plan1-{export.today()}.csv").write_text("the owner's own file")
    out = await run_export(con, shown)
    assert out["files"]["csv"].endswith(f"generic-plan1-{export.today()}-2.csv")
    assert (out_folder(tmp_path) / f"generic-plan1-{export.today()}.csv").read_text() == "the owner's own file"


async def test_export_refuses_without_settings_a_plan_a_layout_or_a_ready_lead(con, tmp_path):
    with pytest.raises(ValueError, match="Save the outreach settings first"):
        export.preview(con, {"plan_id": 1, "layout": "instantly"})
    await approved_plan(con)
    save_settings(con)
    with pytest.raises(ValueError, match="layout is one of: instantly, smartlead, lemlist, generic"):
        export.preview(con, {"plan_id": 1, "layout": "apollo"})
    with pytest.raises(ValueError, match="Plan 2 is not the approved plan"):
        export.preview(con, {"plan_id": 2, "layout": "instantly"})
    with pytest.raises(ValueError, match="No lead of plan 1 is ready to export"):
        export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})


async def test_the_demo_refuses_an_export(con):
    from hunter import ingest

    await approved_plan(con)
    await planned_draft(con)
    ingest.import_rows(con, "account", [{"_id": "s1", "name": "Sample Co"}], "sample")
    with pytest.raises(ValueError, match="The demo is on"):
        export.preview(con, {"plan_id": 1, "layout": "instantly"})


async def test_the_tool_s_results_imported_later_are_linked_to_the_plan_and_arm(con, tmp_path):
    await approved_plan(con)
    _, arm = await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    results = tmp_path / "instantly-results.csv"
    results.write_text("Email,Campaign,Lead Status,Last Contacted\n"
                       f"ana@haulier1.example,Plan 1 haulage,Interested,{export.today()}\n")
    platforms.import_outbound(con, results)
    row = next(h for h in platforms.history(con) if h["email"] == "ana@haulier1.example")
    assert row["via_export"] == {"tool": "instantly", "plan": 1, "version": 1, "arm": arm["id"]}
    assert row["source"] == "instantly"


def test_outreach_preview_lists_export_campaign_and_the_tool_list_is_unchanged():
    from hunter_outreach import mcp_server, registry

    assert "export_campaign" in mcp_server.OUTREACH_ACTIONS and "export_campaign" in registry.HOOKS
    doc = " ".join(mcp_server.outreach_preview.__doc__.split())
    assert "export_campaign (plan_id, layout: instantly, smartlead, lemlist or generic, folder, include)" in doc
    assert len(mcp_server.TOOLS) == 19


async def test_exporting_the_same_plan_again_finds_no_lead_and_says_why(con, tmp_path):
    await approved_plan(con)
    await planned_draft(con)
    await run_export(con, export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))}))
    with pytest.raises(ValueError, match="No lead of plan 1 is ready to export"):
        export.preview(con, {"plan_id": 1, "layout": "instantly", "folder": str(out_folder(tmp_path))})
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_export.py`
Expected: FAIL with `AttributeError: module 'hunter_outreach.export' has no attribute 'preview'` (and `after_run`, `sb.cancel_drafts`), and `export_campaign` missing from `OUTREACH_ACTIONS`.

- [ ] **Step 3: Write the implementation**

In `outreach/hunter_outreach/export.py`, replace:

```python
from hunter import checks, ingest, platforms, store
```

with:

```python
from hunter import actions, checks, ingest, platforms, store
from hunter.store import log
```

Append to `outreach/hunter_outreach/export.py`:

```python
# --- the action: preview, then run -------------------------------------------------------------

TOOL = {**NAMES, "generic": "the other tool"}
PERSONAL = ("The three files hold names, addresses and emails: personal data. They stay on this computer until you "
            "delete them; Hunter never deletes them.")


def bind(con, inputs: dict) -> tuple[dict, list[dict], list[dict], dict]:
    """What a preview binds: the plan version, the layout, the folder, the addresses named in include, and every
    lead's drafts with their fingerprints. Returns (bound inputs, leads, people left out, the plan version)."""
    ingest.refuse_in_demo(con)
    inputs = inputs if isinstance(inputs, dict) else {}
    if not settings.current(con):
        raise ValueError("Save the outreach settings first: every exported email carries the opt-out line and the "
                         "postal address from them.")
    layout = str(inputs.get("layout") or "")
    if layout not in LAYOUTS:
        raise ValueError(f"layout is one of: {', '.join(LAYOUTS)}. For Apollo or HubSpot sequences, use generic.")
    v = _version(con, inputs.get("plan_id"))
    folder = folder_for(inputs.get("folder") or None)
    include = sorted({str(e).strip().lower() for e in inputs.get("include") or ()})
    leads, left = select(con, v, include)
    if not leads:
        why = "".join(f"\n- {x['to']}: {x['reason']}" for x in left)
        raise ValueError(f"No lead of plan {v['plan']} is ready to export. A lead needs three saved drafts on a live arm, "
                         "not yet approved for Hunter's own sender." + (f" Left out:{why}" if why else ""))
    bound = {"plan_id": v["plan"], "version": v["version"], "event": v["event"], "layout": layout,
             "folder": str(folder), "include": include,
             "leads": [{k: lead[k] for k in ("prospect", "email", "arm", "items", "fingerprints")} for lead in leads]}
    return json.loads(json.dumps(bound)), leads, left, v


def _sentence(bound: dict, names: dict[str, Path]) -> str:
    n, tool = len(bound["leads"]), TOOL[bound["layout"]]
    where = "Hunter's generic layout" if bound["layout"] == "generic" else f"{tool}'s upload layout"
    return (f"This writes {n} leads from plan {bound['plan_id']} version {bound['version']} in {where} to "
            f"{bound['folder']}: {names['csv'].name}, {names['sequence'].name}, which shows how to set up the three "
            f"steps, and {names['do_not_contact'].name}, your do-not-contact list for {tool}'s own blocklist. Then it "
            f"cancels their {3 * n} drafts in Hunter's own outbox, so Hunter's sender never sends them. Hunter sends "
            f"nothing to these people and nothing through {tool}. Once {tool} sends them, its own sending rules apply, "
            f"not Hunter's six send checks, and an opt-out {tool} receives reaches Hunter only when you import its "
            f"results. {PERSONAL}")


def preview(con, inputs: dict) -> dict:
    """The export preview: every lead with its arm, address and three emails word for word, who was left out and
    why, the file names and the will_happen sentence. Its id covers all of it."""
    bound, leads, left, v = bind(con, inputs)
    shown = actions.preview(con, "export_campaign", 0, bound)
    names = file_names(Path(bound["folder"]), bound["layout"], v["plan"], today())
    return {**shown, "leads": [{"to": lead["email"], "person": " ".join(filter(None, [lead["first_name"], lead["last_name"]])),
                                "company": lead["company"], "arm": lead["arm_name"],
                                "emails": sorted(lead["emails"], key=lambda e: e["step"])} for lead in leads],
            "left_out": left, "files": {k: str(p) for k, p in names.items()}, "personal_data": PERSONAL}


def _describe(con, target_id, inputs):
    bound, _, _, v = bind(con, inputs)
    if bound != inputs:
        raise ValueError(CHANGED)
    return "outreach:export", _sentence(bound, file_names(Path(bound["folder"]), bound["layout"], v["plan"], today()))


def _apply(con, target_id, inputs, actor):
    return {"export": {"plan": inputs["plan_id"], "version": inputs["version"], "layout": inputs["layout"],
                       "leads": len(inputs["leads"])}}


async def write(con, inputs: dict, preview_id: str) -> dict:
    """Write the three files, then cancel the drafts, all of them or none. If anything fails before the drafts are
    cancelled, the files just written are deleted, the failure is logged and the drafts stay as they were: Hunter
    never leaves a file whose leads it might still send."""
    layout, written = inputs["layout"], []
    try:
        bound, leads, _, v = bind(con, inputs)
        if bound != inputs:
            raise ValueError(CHANGED)
        day = today()
        names = file_names(Path(bound["folder"]), layout, v["plan"], day)
        texts = {"csv": table(layout, v, leads), "sequence": sequence_text(layout, v, leads, day),
                 "do_not_contact": "email_or_domain\n" + "".join(f"{x}\n" for x in do_not_contact(con))}
        for key, path in names.items():
            with path.open("x", encoding="utf-8", newline="") as handle:  # "x": never over a file that appeared meanwhile
                written.append(path)
                handle.write(texts[key])
        st = await sb.state()
        if not await sb.cancel_drafts(st, [i for lead in leads for i in lead["items"]], f"exported to {TOOL[layout]}"):
            raise ValueError("A draft was approved, edited or cancelled while the files were written.")
    except Exception as error:
        for path in written:
            path.unlink(missing_ok=True)
        log(con, "campaign_export_failed", "hunter", plan=inputs["plan_id"], version=inputs["version"], layout=layout,
            preview_id=preview_id, error=f"{type(error).__name__}: {error}")
        con.commit()
        return {"written": False, "error": str(error),
                "next": "Nothing was exported, and the drafts are as they were. Preview the export again."}
    log(con, "campaign_exported", "chat", plan=v["plan"], version=v["version"], layout=layout,
        files=[str(p) for p in names.values()], preview_id=preview_id,
        leads=[{"email": lead["email"], "arm": lead["arm"]} for lead in leads])
    con.commit()
    tool = TOOL[layout]
    return {"written": True, "files": {k: str(p) for k, p in names.items()}, "leads": len(leads),
            "drafts_cancelled": sum(len(lead["items"]) for lead in leads),
            "next": (f"Upload {names['csv'].name} in {tool} as a new lead list, set up the three steps from "
                     f"{names['sequence'].name}, and load {names['do_not_contact'].name} into its blocklist. When "
                     f"replies come in, export the campaign from {tool} and import it here with hunter_import, so the "
                     "results count for this plan.")}


async def after_run(con, done: dict) -> dict:
    """After the owner's yes: the run itself, with the inputs and preview id the action event recorded."""
    row = con.execute("SELECT payload FROM event WHERE type='action' AND json_extract(payload, '$.action')="
                      "'export_campaign' AND json_extract(payload, '$.error') IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    ran = json.loads(row["payload"])
    return await write(con, ran["inputs"], ran["preview_id"])


ACTIONS = {"export_campaign": (_describe, _apply)}
HOOKS = {"export_campaign": after_run}
```

In `outreach/hunter_outreach/sb.py`, replace:

```python
def rows(sql: str, params: tuple = (), workspace: str | None = None) -> list[dict]:
```

with:

```python
async def cancel_drafts(st: StateManager, item_ids, reason: str) -> bool:
    """Cancel drafts still waiting for review, all of them or none. False, with nothing changed, when one of them is
    no longer waiting (approved, edited away or cancelled meanwhile)."""
    ids = list(item_ids)
    if not ids:
        return False
    async with st._connect() as db:
        cursor = await db.execute(
            f"UPDATE outbox SET status='cancelled', error=?, updated_at=? WHERE status='pending_review' AND id IN "
            f"({','.join('?' * len(ids))})",
            (reason, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), *ids))
        if cursor.rowcount != len(ids):
            await db.rollback()
            return False
        await db.commit()
        return True


def rows(sql: str, params: tuple = (), workspace: str | None = None) -> list[dict]:
```

In `outreach/hunter_outreach/registry.py`, replace:

```python
from . import batch, find, login, plan, sender, settings, target

MODULES = [settings, target, find, batch, sender, login, plan]
```

with:

```python
from . import batch, export, find, login, plan, sender, settings, target

MODULES = [settings, target, find, batch, sender, login, plan, export]
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
from . import batch, drafts, find, fit, keychain, owner, people, plan, registry, replies, report, sb, sender, setup
```

with:

```python
from . import batch, drafts, export, find, fit, keychain, owner, people, plan, registry, replies, report, sb, sender, setup
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
                    "start_sender", "save_plan", "retire_plan")
```

with:

```python
                    "start_sender", "save_plan", "retire_plan", "export_campaign")
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
    spend_cap, and new_plan true to start a new plan; see plan_rules in outreach_find_options) and retire_plan.
    Show will_happen, and for approve_emails every email and the split, before running it."""
```

with:

```python
    spend_cap, and new_plan true to start a new plan; see plan_rules in outreach_find_options), retire_plan and
    export_campaign (plan_id, layout: instantly, smartlead, lemlist or generic, folder, include), which writes the
    approved plan's leads and emails as a file for another tool to send and cancels those drafts in Hunter.
    Show will_happen, and for approve_emails and export_campaign every email in it, before running it."""
```

In `outreach/hunter_outreach/mcp_server.py`, replace:

```python
        if action == "approve_emails":
```

with:

```python
        if action == "export_campaign":
            await plan.guard(con)  # an arm a guardrail pauses now is left out of the export
            return export.preview(con, inputs or {})
        if action == "approve_emails":
```

- [ ] **Step 4: Run both suites**

Run:

```bash
uv run --project outreach pytest -q outreach/tests
uv run pytest -q
```

Expected: PASS. `outreach/tests/test_mcp.py` still lists nineteen tools; the unknown-action error now names `export_campaign` too.

- [ ] **Step 5: Commit**

```bash
git add outreach/hunter_outreach/export.py outreach/hunter_outreach/sb.py outreach/hunter_outreach/registry.py outreach/hunter_outreach/mcp_server.py outreach/tests/test_export.py
git commit -s -m "feat: export_campaign writes an approved plan for another tool, cancels those drafts, and sends nothing

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: The guides, the skills, the changelog and the README's tool tables

**Files:**
- Modify: `docs/connecting-your-data.md`, `docs/outreach.md`, `docs/tools.md`, `docs/privacy-and-data.md`, `docs/roadmap.md`, `docs/known-issues.md`
- Modify: `skills/hunter-onboard/SKILL.md`, `skills/hunter-outreach/SKILL.md`, `skills/hunter-analyze/SKILL.md`
- Modify: `AGENTS.md`, `CHANGELOG.md`, `README.md` (the tools tables only)

**Spec:** §15. Docs follow the code; no claim that cannot be checked; every vendor name stays marked UNVERIFIED.

**Interfaces:**
- Consumes: the names, results and sentences of Tasks 1 to 11.
- Produces: the headings `## Results from other outbound tools` and `## Inbound leads` in `docs/connecting-your-data.md`, and `## Using another tool to send` in `docs/outreach.md` (anchor `#using-another-tool-to-send`, which Task 13 links to).

- [ ] **Step 1: `docs/connecting-your-data.md`**

Replace:

```markdown
Slack, your product docs and customer feedback come in the same two ways: a file or folder Claude points `hunter_import` at, or records Claude passes from a connector you added to Claude. See [Slack](#slack), [Product docs](#product-docs) and [Customer feedback](#customer-feedback).
```

with:

```markdown
Slack, your product docs and customer feedback come in the same two ways: a file or folder Claude points `hunter_import` at, or records Claude passes from a connector you added to Claude. See [Slack](#slack), [Product docs](#product-docs) and [Customer feedback](#customer-feedback).

Past campaigns from another outbound tool (Instantly, Smartlead, lemlist, Apollo or HubSpot sequences), and a file of inbound leads, come in as CSV files too. See [Results from other outbound tools](#results-from-other-outbound-tools) and [Inbound leads](#inbound-leads).
```

Insert before the line `## Sellbird`:

```markdown
## Results from other outbound tools

Export a campaign or its leads from the tool, as CSV, and ask Claude to import the file. Hunter
brings in who was sent what, who replied, who was marked interested, who booked a meeting, who
bounced and who unsubscribed, with the campaign, the step and the template. It never reads opens
or clicks: some mail apps load images on their own and others block them, so an open says little
about the person. Nothing goes back to the tool, and Hunter holds no key for it.

### How Hunter tells which tool a file came from

1. If you or Claude name the tool (`layout`), Hunter uses that layout. Without its email column,
   nothing is imported and the result names the column.
2. Otherwise Hunter checks each layout's signature: columns that must all be there, including one
   no CRM export uses for the same thing. A CRM export is read as it always was.
3. If two layouts match, nothing is imported and both are named. Say which tool it was.
4. If none matches, the file is read as a CRM export. With `kind` `outbound`, Hunter tries its
   own generic layout, and imports nothing if the file has no email column.

Matching ignores case, spaces at either end, and the difference between a space, `_` and `-`.
In a folder of exports, each file is recognised on its own; another tool's file is read after
the CRM's, so its companies match.

### Columns

**Every vendor column name here is UNVERIFIED.** It is Hunter's reading of each tool's export,
not checked against a real file yet. A column Hunter does not know is never guessed: it stays in
the stored row as it was, and the result lists it under `unknown`. Opens, clicks and reply text
are listed under `ignored`, each with its reason. Industry, employees, country and job title
columns are read with the names in [Columns Hunter recognises](#columns-hunter-recognises).

| Field | Instantly | Smartlead | lemlist | Apollo | HubSpot sequences | Generic |
|---|---|---|---|---|---|---|
| email (required) | Email | email, Lead Email | email | Email | Email, Contact email | email |
| first name | First Name | first_name | firstName | First Name | First name | first_name |
| last name | Last Name | last_name | lastName | Last Name | Last name | last_name |
| company | Company Name | company_name | companyName | Company | Company name | company |
| domain | Website, Company Domain | website, company_url | companyDomain, companyUrl | Website | Company domain | domain |
| campaign | Campaign, Campaign Name | campaign_name | campaignName | Sequence, Sequence Name | Sequence, Sequence name | campaign |
| step | Step, Last Step | sequence_number, email_sequence_number | step, lastStep | Current Step | Current step, Step | step |
| template | Variant, Step Variant | variant, variant_id | sequenceStep | Template | Template | template |
| sent date | Last Contacted, Sent At | sent_time | sentAt, lastContactedDate | Last Contacted | Enrolled at, Last email sent | sent_date |
| replied | Reply Count, Replied | reply_time, is_replied | replied, emailsReplied | Replied | Replied | replied |
| status | Lead Status, Status | lead_category, category, status | status, state, lastState | Sequence Status, Stage | Enrollment status, Status | status |
| interested | Interest Status | (from status) | interested | (from status) | (from status) | interested |
| bounced | Bounced | is_bounced | bounced, emailsBounced | Email Bounced | Bounced | bounced |
| unsubscribed | Unsubscribed | is_unsubscribed | unsubscribed, emailsUnsubscribed | Unsubscribed | Unsubscribed | unsubscribed |
| meeting | Meeting Booked | (from status) | meetingBooked | Demoed, Meeting Booked | Meeting booked | meeting |
| ignored | Open Count, Click Count | open_count, click_count | opened, clicked, emailsOpened, emailsClicked | Email Open, Email Click | Opens, Clicks | opens, clicks |
| signature | Email + Lead Status + Campaign (or Campaign Name) | email + lead_category + campaign_name | email + campaignName + status or state | Email + Sequence + Replied or Email Bounced, and no Enrollment status | Email + Sequence + Enrollment status | none: named, or with kind `outbound` |

Apollo's API gives sequence totals only; whether its CSV gives one row per person is UNVERIFIED.
Without an email column, nothing is imported. HubSpot documents no reply outcome for sequence
enrollments; a file without a reply or status column counts its rows as sends only, and says so.

### Values

A flag (replied, interested, bounced, unsubscribed, meeting) is yes for `yes`, `true`, a number
above zero or a date; no for `no`, `false`, `0` or an empty cell. Anything else is reported with
how many rows held it. A flag column wins over the status column, and each disagreement is
counted. A status is read through this table (the values are UNVERIFIED for every tool):

| Status | Means |
|---|---|
| interested, positive, meeting request, hot | replied, interested |
| meeting booked, meeting scheduled, booked meeting, demoed | replied, interested, meeting |
| not interested, negative, wrong person, not now | replied, not interested |
| replied, completed with reply | replied |
| out of office, auto reply, automated reply | **not** a reply, even when a reply column says yes |
| unsubscribed, do not contact, opted out | unsubscribed, **not** a reply |
| bounced, invalid, bounce | bounced |
| contacted, active, in progress, completed, finished, sent | sent, no reply yet |
| not yet contacted, paused, draft, not started | not sent |
| anything else | unreadable: the row is stored and counted, and only its own bounce or unsubscribe column is used |

Interested and a meeting count only for someone who replied. A row with no status and no send
date is not counted as sent.

### What each person becomes

One person in one campaign is one deal, named "person at company (campaign, tool)", with
`origin` outbound, `sender` the tool, the campaign and template, `replied`, `meeting` (only after
a reply), and `outcome` open after a reply or none without one, as Hunter's own outreach deals
are. A bounced address gets no deal. A person is one contact, known by email, so someone in an
import whom Hunter also emailed is one contact with a deal for each. The result says how many
people Hunter also emailed.

An unsubscribe or opt-out goes on do-not-contact for good, and Hunter's own emails to that
address are cancelled. A bounce does the same. See [Privacy and data](privacy-and-data.md#other-tools-exports-and-inbound-leads).

Importing the same file again, or the same rows under another file name, changes nothing. A row
that changed, such as a reply since the last export, updates its deal. A file without a campaign
column puts everyone under the campaign "unnamed", and two such files are merged person by person.

## Inbound leads

A file of form fills, demo requests or signups, one row per lead, comes in with `kind` `inbound`.
These are Hunter's own column names, not a vendor's:

| Field | Column names it recognises |
|---|---|
| date (required) | date, created, created at, submitted at, signup date, create date |
| company | company, company name, organisation, organization |
| domain | domain, website, company domain, company website |
| email | email, email address, work email |
| name | name, full name, or first name with last name |
| title | job title, title, role |
| channel | channel, source, lead source, utm_source, form, form name, original source |
| outcome | outcome, status, lead status, result |
| meeting | meeting, meeting booked, demo booked |
| won | won, closed won, customer |

A row needs a date and an email, website or company; otherwise it is skipped and counted.

| Outcome | Means |
|---|---|
| meeting booked, demo booked, meeting held, demo held, no show | booked a meeting (a no-show still booked) |
| qualified, sales accepted, new, open, in progress, working | nothing decided |
| disqualified, not a fit, no response, spam, junk | no meeting |
| won, closed won, customer, paid | won |
| lost, closed lost, churned | lost |
| anything else | reported with its count, and the outcome left empty |

A meeting or won column wins over the outcome. A won lead does not mean a meeting: self-serve
signups can buy without one. When the result lists an outcome Hunter could not read, tell Claude
what it means; Claude imports the file again with `outcomes`, such as
`{"pending review": "nothing decided"}`, onto the meanings above only.

Each lead becomes a deal with `origin` inbound and its channel. Inbound deals have no `replied`,
so they never count in "who replies". They count in "who books a meeting" and, once won or lost,
in "who buys". When a lead's company already has a deal from another source, such as a CRM
export, the result says how many, because those may be counted twice. One deal in two sources is
two deals.
```

Replace:

```markdown
- **One deal in two sources is two deals.** Hunter does not match a deal in your CRM to the
  same deal in Sellbird. Load one or the other for the same deals.
```

with:

```markdown
- **One deal in two sources is two deals.** Hunter does not match a deal in your CRM to the
  same deal in Sellbird. Load one or the other for the same deals. An inbound lead that is also
  a CRM deal is counted twice when you ask who buys; the import says how many companies this
  may affect.
- **Other tools' column names are unconfirmed.** Hunter's names for Instantly, Smartlead,
  lemlist, Apollo and HubSpot exports have not been checked against a real file. A column it
  does not know is reported, not guessed.
```

- [ ] **Step 2: `docs/outreach.md`**

Replace:

```markdown
   accepted_offer or a later stage cancels the email. Any status Hunter does not know holds it. The address is judged from Hunter's latest record of finding that person.
```

with:

```markdown
   accepted_offer or a later stage cancels the email. Any status Hunter does not know holds it. The address is judged from Hunter's latest record of finding that person.
   An address that opted out or bounced in another tool's results you imported, or that Hunter exported to another tool, cancels the email too.
```

Insert before the line `## What outreach does not do yet`:

```markdown
## Using another tool to send

If you would rather keep sending from Instantly, Smartlead or lemlist, Hunter can still choose who
to contact and write what to say, and hand it over as a file. Ask Claude for the next batch for
that tool. Claude previews `export_campaign` with the plan and the tool, and shows you every
person, their arm and all three emails word for word, and who was left out and why: anyone on
a do-not-contact list, anyone who opted out, bounced or replied in results you imported (you can
name someone who replied to include them), anyone Hunter already emailed or exported, and any
email with a cell a spreadsheet might run as a formula or with `{{` in it.

After your yes, Hunter writes three files to the `exports` folder of your Hunter workspace, or a
folder you name (never inside a Git working tree, and never over an existing file):

- the CSV to upload as a lead list, with each email's subject and text as columns;
- a sequence file that shows how to set up the three steps, each holding only those columns;
- your do-not-contact list, for the tool's own blocklist.

Then it cancels those drafts in its own outbox, so Hunter never sends them, and it never emails
those people afterwards. **Once the other tool sends, Hunter's six send checks no longer apply:
that tool's own sending rules do.** An opt-out the tool receives reaches Hunter only when you
import that tool's results. When replies come in, export the campaign from the tool and give it
to Claude: each person Hunter exported is linked back to the plan and arm, and counted as sent by
that tool, not by Hunter, and never in the arm's own counts. The column names and the variable
syntax are Hunter's reading of each tool's upload format and are not confirmed; if the tool
refuses a column, tell Claude which.

The files hold names, addresses and emails. They stay on your computer until you delete them;
Hunter never deletes them. If anything fails before the drafts are cancelled, Hunter deletes the
files it just wrote and the drafts stay as they were.
```

Replace:

```markdown
- A Google sign-in client owned by Hunter, for people who do not want to make their own.
```

with:

```markdown
- A Google sign-in client owned by Hunter, for people who do not want to make their own.
- Sending, scheduling or pausing anything inside another outbound tool. Export writes a file; you
  upload it.
```

- [ ] **Step 3: `docs/tools.md`**

In the `hunter_import` section, replace:

```markdown
Import a CSV export; a folder of CSV exports and conversation files (`.md`, `.txt`); a Slack export (its `.zip` or
folder, after `set_slack_channels`); or the company's own product docs. Safe to repeat: unchanged rows are skipped.
```

with:

```markdown
Import a CSV export; a folder of CSV exports and conversation files (`.md`, `.txt`); a Slack export (its `.zip` or
folder, after `set_slack_channels`); the company's own product docs; another outbound tool's results; or a file of
inbound leads. Safe to repeat: unchanged rows are skipped.
```

Replace:

```markdown
| `columns` | empty | For one CSV: Hunter's names mapped to its headers, such as `{"score": "NPS", "text": "Why?"}` |
```

with:

```markdown
| `columns` | empty | For one CSV: Hunter's names mapped to its headers, such as `{"score": "NPS", "text": "Why?"}` |
| `kind` `outbound` or `inbound` | | One CSV of another tool's past campaigns, or of inbound leads. A tool's export is also recognised without it |
| `layout` | empty | With `outbound`: `instantly`, `smartlead`, `lemlist`, `apollo`, `hubspot` or `generic`, when two layouts match or none does |
| `outcomes` | empty | With `inbound`: meanings for outcome values Hunter could not read, onto `booked a meeting`, `nothing decided`, `no meeting`, `won` or `lost` |
```

Replace:

```markdown
| `product_docs` | For product docs: `files`, `new_or_changed`, `by_product` |
```

with:

```markdown
| `product_docs` | For product docs: `files`, `new_or_changed`, `by_product` |

For another tool's results, each entry in `imported` has `kind` `outbound`, `layout`, `rows`, `people`, `campaigns`,
`sent`, `replied`, `interested`, `meetings`, `bounced`, `unsubscribed`, `auto_replies`, `not_sent`, `disagreements`,
`skipped_no_email`, `merged_rows`, `new_or_changed`, `do_not_contact_added`, `also_emailed_by_hunter`, `unreadable`
(values Hunter could not read, by what they were and as written, with counts), `columns` (`read`, `ignored` with
reasons, `unknown`) and sometimes `notes`. Outcome counts are per person per campaign. For inbound leads: `kind`
`inbound`, `rows`, `leads`, `skipped`, `channels`, `meetings`, `won`, `lost`, `also_deals_elsewhere`, `unreadable`,
`columns`, and `warning` and `next` when they apply. Every vendor column name is unconfirmed; see
[Connecting your data](connecting-your-data.md#results-from-other-outbound-tools).
```

Replace:

```markdown
| `goal` | `won` | `won` (who buys), `meeting` (who books a meeting) or `replied` (who writes back) |
```

with:

```markdown
| `goal` | `won` | `won` (who buys), `meeting` (who books a meeting) or `replied` (who writes back) |
| `source` | empty | Count deals from one source only, such as `hubspot`, `sellbird`, `instantly` or `inbound` |
```

Replace:

```markdown
| `won`, `lost`, `open`, `closed`, `win_rate` | The overall counts. `won` counts deals where the goal happened |
```

with:

```markdown
| `won`, `lost`, `open`, `closed`, `win_rate` | The overall counts. `won` counts deals where the goal happened |
| `counted_by_source` | How many of the compared deals came from each source. Imported history is never mixed in silently: say it every time |
```

Replace:

```markdown
| `goal` | `won` | `won`, `meeting` or `replied` |

Returns the overall counts and `dimensions`.
```

with:

```markdown
| `goal` | `won` | `won`, `meeting` or `replied` |
| `source` | empty | Count deals from one source only |

Returns the overall counts, `counted_by_source` and `dimensions`.
```

In the `outreach_preview` section, replace:

```markdown
| `action` | `save_outreach_settings`, `save_target`, `save_plan`, `retire_plan`, `find_companies`, `approve_emails`, `resume_outreach` or `start_sender` |
```

with:

```markdown
| `action` | `save_outreach_settings`, `save_target`, `save_plan`, `retire_plan`, `find_companies`, `approve_emails`, `resume_outreach`, `start_sender` or `export_campaign` |
```

Replace:

```markdown
| `approve_emails` | `item_ids`; empty for every draft waiting. With a plan, it also binds the split: each arm's share and slots. |
```

with:

```markdown
| `approve_emails` | `item_ids`; empty for every draft waiting. With a plan, it also binds the split: each arm's share and slots. `include`: addresses to approve although they replied in another tool's results. People another tool's results stopped, or Hunter exported, are left out with the reason (`left_out`); each email shows `also_contacted`. |
| `export_campaign` | `plan_id`, `layout` (`instantly`, `smartlead`, `lemlist` or `generic`), `folder` (optional), `include` (optional). Shows every lead and email, `left_out` with reasons and the `files`. The run writes the CSV, a sequence file and a do-not-contact file, cancels those drafts, and returns `written`, `files`, `leads`, `drafts_cancelled` and `next`, or `written` false with the `error` when nothing was exported. |
```

Replace:

```markdown
check and by plan arm, with Hunter's labels (`measures`), the plans tried (`plans`), and the
```

with:

```markdown
check and by plan arm, with Hunter's labels (`measures`), sends by other tools from imported results, kept
apart, by tool and by exported plan arm (`measures.sent_by_another_tool`), the plans tried (`plans`), and the
```

- [ ] **Step 4: `docs/privacy-and-data.md`**

Replace:

```markdown
| One marked section | Sellbird's `skills/product_knowledge.md`, only with the id of a text you previewed |
```

with:

```markdown
| One marked section | Sellbird's `skills/product_knowledge.md`, only with the id of a text you previewed |
| Export files for another outbound tool | `exports/` in the workspace, or a folder you name, never inside a Git working tree, and only after you approved the preview |
```

Insert before the line `## What is stored about people`:

```markdown
## Other tools' exports and inbound leads

An export from another outbound tool, or a file of inbound leads, stays where you keep it; Hunter
does not copy the file. Its rows are stored in `hunter.db`, as read, under the same rules as every
other import, with the tool they came from. Opens and clicks are not read.

An unsubscribe or opt-out found in an import puts that address on do-not-contact for good, logged
once with the tool's name. Hunter's own emails to it are cancelled, and at the next send cycle it
goes on outreach's own do-not-contact list, the one Hunter's own opt-outs use. A bounce found in an
import does the same. Someone who replied in an import is left out of your approvals and exports
unless you name them.

An export for another tool writes three files: the leads with their emails, a sequence file, and
your do-not-contact list. They hold personal data. They go to the workspace's `exports` folder or
a folder you name, never inside a Git working tree, and an existing file is never overwritten.
Hunter never deletes them; delete them when you are done. Once the other tool sends, its own rules
apply, not Hunter's send checks. Whether each tool's terms allow this use of its exports is not
confirmed; this is Hunter's reading, not legal advice, and you are responsible for the data you
import and export.
```

- [ ] **Step 5: `docs/roadmap.md`**

Replace:

```markdown
- **Outreach O2:** a GTM plan that adapts to your results, and Wikidata as a free company source. Tested with stand-ins for the owner's site, Wikidata, Gmail and Claude; not yet run on a real pilot.
```

with:

```markdown
- **Outreach O2:** a GTM plan that adapts to your results, and Wikidata as a free company source. Tested with stand-ins for the owner's site, Wikidata, Gmail and Claude; not yet run on a real pilot.
- **Working with other outbound tools, as CSV import and export.** Past results from Instantly, Smartlead, lemlist, Apollo, HubSpot sequences or a generic layout, inbound leads, and an approved plan exported for Instantly, Smartlead, lemlist or a generic layout. Tested on invented files in each layout; no real export from any tool has been read and no file has been uploaded to one yet, and every vendor column name is unconfirmed.
```

Replace:

```markdown
- Working with outbound tools other than Sellbird.
```

with:

```markdown
- Reading other outbound tools' results through their APIs. Their CSV exports are imported today.
- Exporting for Apollo and HubSpot sequences in their own upload layouts. The generic layout covers them.
```

- [ ] **Step 6: `docs/known-issues.md`**

Insert before the line `## Outreach` (the heading, the first line that is exactly that):

```markdown
- **Other tools' column and status names are unconfirmed.** None has been checked against a real
  export. An unknown column or status is reported with its count, never guessed, so the first real
  file may show columns under `unknown` until the layout is corrected. Cold email: no.
- **Some auto-replies get through.** Tools differ on whether an auto-reply counts as a reply.
  Hunter drops the ones a status names; a reply count alone cannot show one. Cold email: no.
- **LinkedIn and call steps cannot be told from email steps.** No known column names a step's
  channel, so such rows count as sends. A channel column is reported as unknown. Cold email: no.
- **An inbound lead that is also a CRM deal is two deals.** The import says how many companies
  this may affect; Hunter does not merge them. Cold email: no.

```

Insert before the line `## Politeness when reading websites`:

```markdown
- **Exported emails leave Hunter's checks.** Once another tool sends them, its own rules apply. A
  person who opts out there is protected in Hunter only after you import that tool's results. The
  do-not-contact file and the preview's words narrow this; they do not close it. Cold email: yes,
  through the other tool.

```

- [ ] **Step 7: The skills**

In `skills/hunter-onboard/SKILL.md`, replace:

```markdown
   - **Sellbird.** Call `hunter_connect_sellbird`. If it cannot find Sellbird, ask where
     Sellbird is installed and pass that folder.
```

with:

```markdown
   - **Another outbound tool's results** (Instantly, Smartlead, lemlist, Apollo, HubSpot
     sequences). Ask them to export the campaign or its leads as CSV, then call `hunter_import`
     with the file. Read back the layout the result names. For every column under `unknown`
     and every value under `unreadable`, ask what it is; never guess. If two layouts match, ask
     which tool it came from and import again with `layout`; for a tool Hunter does not list,
     use `kind` `outbound` with `layout` `generic`. Say that opens are never read, and that
     anyone who unsubscribed or bounced is now on do-not-contact.
   - **Inbound leads** (form fills, demo requests, signups). Call `hunter_import` with `kind`
     `inbound`. For each outcome under `unreadable`, ask what it means, then import again with
     `outcomes`, such as `{"pending review": "nothing decided"}`. Read out the `warning` about
     companies that may be counted twice.
   - **Sellbird.** Call `hunter_connect_sellbird`. If it cannot find Sellbird, ask where
     Sellbird is installed and pass that folder.
```

In `skills/hunter-outreach/SKILL.md`, insert before the line `## Pause`:

```markdown
## Another tool sends

When the owner wants to keep sending from Instantly, Smartlead or lemlist: preview
`export_campaign` with the plan's `plan_id` and the `layout`. Show every lead and all three
emails, who was left out and why, and the file names. Say, in these words, that once that tool
sends, its own sending rules apply, not Hunter's send checks, and that the files hold personal
data. Run it only after a clear yes. Then tell the owner to upload the CSV as a new lead list,
set up the three steps from the sequence file, and load the do-not-contact file into the tool's
blocklist. After the campaign has run, ask for its results export and import it with
`hunter_import`, so the results count for the plan. Never say Hunter runs, controls or syncs
with the other tool.

```

In `skills/hunter-analyze/SKILL.md`, replace:

```markdown
   goals need outreach results, such as a connected Sellbird. In every result, `won` counts
   the deals where the goal happened; use the result's `positive` and `negative` words.
```

with:

```markdown
   goals need outreach results, such as a connected Sellbird or another tool's imported
   export. In every result, `won` counts the deals where the goal happened; use the result's
   `positive` and `negative` words. Always say how many counted deals came from each source
   (`counted_by_source`), such as "from 1,124 people Instantly reached and 64 Hunter emailed".
   If the person wants one source only, pass `source`.
```

- [ ] **Step 8: `AGENTS.md`, `CHANGELOG.md` and the README's tool tables**

In `AGENTS.md`, replace:

```markdown
- `src/hunter/` is the engine. One module, one job: `store`, `ingest`, `facts`, `analyze`,
  `predict`, `query`, `sample`, `report`, `sellbird`, `checks`, `actions`, `mcp_server`, `cli`.
```

with:

```markdown
- `src/hunter/` is the engine. One module, one job: `store`, `ingest`, `platforms`, `facts`, `analyze`,
  `predict`, `query`, `sample`, `report`, `sellbird`, `checks`, `actions`, `mcp_server`, `cli`.
```

In `CHANGELOG.md`, replace:

```markdown
## [Unreleased]

### Added

```

with:

```markdown
## [Unreleased]

### Added

- Working with other outbound tools, as CSV import and export (sub-project 5). `hunter_import`
  reads past results exported from Instantly, Smartlead, lemlist, Apollo, HubSpot sequences or a
  generic layout (`kind` `outbound`, `layout`), recognised by their columns, and files of
  inbound leads (`kind` `inbound`, `outcomes`). Every vendor column name is unconfirmed; an
  unknown column or value is reported, never guessed, and opens are never read. Imported people
  become deals labelled with their tool, matched to Hunter's own contacts by email.
  `hunter_find_patterns` and `hunter_win_loss` return `counted_by_source` and take `source`. An
  opt-out or bounce found in an import goes on do-not-contact and cancels Hunter's own emails to
  that address. A new outreach action, `export_campaign`, writes an approved plan's leads and
  emails as a CSV for Instantly, Smartlead, lemlist or a generic layout, with a sequence file and
  a do-not-contact file, and cancels those drafts: Hunter sends nothing through another tool and
  never emails anyone it exported. `outreach_report` keeps other tools' sends on their own line.
  The tool lists stay at twenty-three and nineteen.

```

In `README.md`, replace:

```markdown
| `hunter_import` | Imports a CSV export, a folder of exports and conversation files, a Slack export, product docs or a feedback file. Safe to repeat. |
```

with:

```markdown
| `hunter_import` | Imports a CSV export, a folder of exports and conversation files, a Slack export, product docs, a feedback file, another outbound tool's results or inbound leads. Safe to repeat. |
```

Replace:

```markdown
| `hunter_find_patterns` | Everything that separates deals where a goal happened from deals where it did not, with counts and a label. |
| `hunter_win_loss` | Counts for a goal, overall or grouped by one dimension such as industry or objection. |
```

with:

```markdown
| `hunter_find_patterns` | Everything that separates deals where a goal happened from deals where it did not, with counts, a label and how many deals came from each source. |
| `hunter_win_loss` | Counts for a goal, overall or grouped by one dimension such as industry or objection, and how many deals came from each source. |
```

Replace:

```markdown
| `outreach_preview` | Says what an outreach action will do and returns its preview id. |
```

with:

```markdown
| `outreach_preview` | Says what an outreach action will do and returns its preview id. One action exports an approved plan as a file for another outbound tool. |
```

Replace:

```markdown
| `outreach_report` | Replied (opt-outs left out), opted out and interested, by angle, source, fit check and plan arm, with Hunter's labels, and the trial's counts. |
```

with:

```markdown
| `outreach_report` | Replied (opt-outs left out), opted out and interested, by angle, source, fit check and plan arm, with Hunter's labels, other tools' sends on their own line, and the trial's counts. |
```

- [ ] **Step 9: Check the docs**

Run:

```bash
grep -rn -i "integrates with\|syncs with\|production ready\|enterprise grade" docs/*.md skills README.md CHANGELOG.md
grep -n "twenty-one\|seventeen" README.md docs/tools.md AGENTS.md
uv run pytest -q
uv run --project outreach pytest -q outreach/tests
uv run python bench/run.py --seeds 20
```

Expected: the first two commands print nothing new from this task (any line they print was there before Task 1); both suites pass; the benchmark prints the numbers already in `bench/RESULTS.md` (the README's benchmark section is unchanged). `grep -n "^## Using another tool to send" docs/outreach.md` prints the heading Task 13's links point at.

- [ ] **Step 10: Commit**

```bash
git add docs/connecting-your-data.md docs/outreach.md docs/tools.md docs/privacy-and-data.md docs/roadmap.md docs/known-issues.md skills AGENTS.md CHANGELOG.md README.md
git commit -s -m "docs: Other tools' results and inbound leads in, approved plans out as files, in the guides and skills

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: The marketing gate: the README and the website

Run this task only after Tasks 1 to 12 are committed and both suites pass: "other outbound tools" moves out of "not built" only once it is built.

**Files:**
- Modify: `README.md`
- Modify (separate repository): `/Users/avibedi/Desktop/hunter/website/index.html`, `/Users/avibedi/Desktop/hunter/website/brand/index.html`

**Spec:** §3 ruling 9, §15 "The website". Worded as import and export, never as live control; the website never names Sellbird or Palantir. No push, in either repository.

**Interfaces:**
- Consumes: the heading `## Using another tool to send` from Task 12 (`docs/outreach.md#using-another-tool-to-send`).
- Produces: README and website wording only.

- [ ] **Step 1: The README**

In `README.md`, replace:

```markdown
| Execution | **Steer an existing Sellbird** |
```

with:

```markdown
| Execution | **Work beside the outbound tool you already use** | Hunter imports the results you export from Instantly, Smartlead, lemlist, Apollo or HubSpot sequences, and your inbound leads, and learns from them. It can export an approved plan's leads and emails as a file for Instantly, Smartlead or lemlist; you upload it. Hunter sends nothing through those tools and never emails anyone it exported. | [Outreach](docs/outreach.md#using-another-tool-to-send) |
| Execution | **Steer an existing Sellbird** |
```

(Only the start of that row is shown: keep the rest of the Sellbird row as it is. If the row has changed, insert the new row right above it.)

In `README.md`, under `## Not built yet`, replace:

```markdown
- Working with outbound tools other than Sellbird.
```

with:

```markdown
- Reading other outbound tools' results through their APIs, or sending through those tools.
  Their CSV exports are imported, and approved plans exported as files, today.
```

Run: `grep -n -i "integrates with\|syncs with\|outbound tools other than" README.md`
Expected: nothing.

- [ ] **Step 2: Commit the README**

```bash
git add README.md
git commit -s -m "docs: Other outbound tools join the Execution layer in the README, as import and export

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 3: The website's branch**

Run:

```bash
cd /Users/avibedi/Desktop/hunter/website
git status --short
git switch revenue-engine
grep -n "loop__step" index.html
```

Expected: a clean tree before the switch (if it is not, stop and ask the owner), then on `revenue-engine`. At the time of writing (`e7b4080`), "Coming next" holds one item, "More outbound tools".

- [ ] **Step 4: The Execution layer row**

In `/Users/avibedi/Desktop/hunter/website/index.html`, replace:

```html
                  <span class="row__title">Execution. A GTM plan that adapts to your results.</span>
                  <span class="row__meta"><span>Splits each batch between two or three ways of doing it and tilts the next one towards what gets interested replies. At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per arm.</span><span class="label label--ink">Layer 3</span></span>
                </a>
              </li>
```

with:

```html
                  <span class="row__title">Execution. A GTM plan that adapts to your results.</span>
                  <span class="row__meta"><span>Splits each batch between two or three ways of doing it and tilts the next one towards what gets interested replies. At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per arm.</span><span class="label label--ink">Layer 3</span></span>
                </a>
              </li>
              <li>
                <a class="row" href="https://github.com/hunterai-inc/hunter/blob/main/docs/outreach.md#using-another-tool-to-send">
                  <span class="row__title">Execution. Beside the outbound tool you already use.</span>
                  <span class="row__meta"><span>Or exports the approved leads and emails as a file for Instantly, Smartlead or lemlist, and learns from the results you import from them. Hunter sends nothing through those tools.</span><span class="label label--ink">Layer 3</span></span>
                </a>
              </li>
```

- [ ] **Step 5: "Coming next" loses "More outbound tools"**

In `/Users/avibedi/Desktop/hunter/website/index.html`, delete the list item whose name is "More outbound tools":

```html
            <li class="loop__step" data-blade="1"><!--svg:mark--><span class="loop__name display">More outbound tools</span><span class="state state--plain">Use Hunter with other outbound tools</span></li>
```

(its `data-blade` number may differ).

- **If other items are left**, renumber `data-blade` on them so they run 1, 2, … with no gap, set the lede's count word to the number left ("These two come next. Neither is built yet, and neither has a date." for two; "This one comes next. It is not built yet, and has no date." for one), and change the count word in the comment "Coming next: the heading and the list of …" in `src/styles/sections.css` to match.
- **If no item is left** (the case at `e7b4080`), an empty list says nothing, so remove the section: delete everything from the comment block that starts `Coming next: not built yet, and no dates` through the `</section>` that closes `<section class="pair-sec next" id="next" …>`; delete the three links to it in `index.html` (`<a href="#next">Coming next</a>` in the top navigation, `<a href="#next" style="--i: 4">Coming next</a>` in the mobile menu, and `<a href="#next">Coming next</a>` in the footer); and in `/Users/avibedi/Desktop/hunter/website/brand/index.html` delete `<a href="../#next">Coming next</a>`. Leave `src/styles/sections.css` and `src/scripts/motion.ts` as they are: the styles match nothing, and the script checks for the list before it animates it.

- [ ] **Step 6: Check the site**

Run:

```bash
cd /Users/avibedi/Desktop/hunter/website
grep -rn -i "sellbird\|palantir\|production ready\|enterprise grade\|integrates with\|syncs with" index.html brand src
grep -n "#next\|More outbound tools\|data-blade" index.html brand/index.html
npm run build
```

Expected: the first command prints nothing; the second prints nothing when the section was removed (or only the renumbered items and the remaining links when items are left); the build finishes with no TypeScript error. Open `dist/index.html` (or `npm run preview`) and look at the Execution rows and, if it is still there, "Coming next".

- [ ] **Step 7: Commit the website (no push)**

```bash
cd /Users/avibedi/Desktop/hunter/website
git add index.html brand/index.html src/styles/sections.css
git commit -s -m "docs: Other outbound tools move from Coming next into the Execution layer, as import and export

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Tell the owner the website commit is on `revenue-engine`, unpushed, and published only with their go-ahead.

- [ ] **Step 8: The owner's trial, in chat (spec §2)**

This is not code. With the owner, in chat: import at least one real export from a tool they use and one real file of inbound leads; read back every column as read, ignored with its reason, or unknown; export one approved plan in one layout and let the owner upload it by hand. Record only column names, counts and which upload columns the tool refused, in a new plan for this spec's follow-up; never the file. Each confirmed vendor name then loses its UNVERIFIED mark in `platforms.LAYOUTS`, `export.UPLOAD`, the fixtures and `docs/connecting-your-data.md`, in a `fix:` commit with its own test.

---

## Self-review

**Spec coverage.** §1 and §3 rulings 1 to 9: import (Tasks 1 to 6), inbound (Task 5), export (Tasks 10 and 11), API import deferred (Task 12 roadmap), privacy and do-not-contact (Tasks 4, 8, 12), MCP (Tasks 6, 7, 11), marketing (Task 13). §2 "done": each layout's fixture and counts (Tasks 1, 3, 5); the owner's real files (Task 13 Step 8); the same file twice and renamed (Tasks 3, 5); one contact by email (Task 3); an unsubscribe stops Hunter's sends through the six checks (Task 8); goal `meeting` counts inbound with counts by source (Task 7); export and upload by hand (Tasks 11, 13); zero emails to anyone exported (Tasks 8, 9, 11); both suites and the tool counts (every task; the counts are twenty-three and nineteen, which the spec's numbers predate); docs (Task 12). §4 rules: Global Constraints. §5 modules and data: Tasks 1 to 11; `history` and the two other specs: Rulings, Tasks 4, 7, 9. §6: Tasks 6, 7, 11 and the skills in Task 12. §7: Tasks 1 to 3. §8: Task 5. §9: Tasks 10, 11 (results coming back: Tasks 4 and 11). §10: Tasks 3, 4, 9. §11: Tasks 4, 8, 9, 11, 12. §12: Tasks 6, 7, 11. §13: every row has a test (Tasks 3, 5, 6, 10, 11). §14: the fixtures and tests named there (Tasks 1 to 11). §15: Task 12, and Task 13 for the website. §16: nothing out of scope is built. §17: the risks are stated in Task 12's guides.

**Placeholder scan.** No step says "add appropriate", "similar to" or "TBD". Code steps show the code; doc steps give the text.

**Type consistency.** `read_outbound`'s keys are what `combine`, `rebuild`, `blocked` (`$.read.bounced`, `read.email`) and `history` read. `blocked` returns `{address: {"reason", "source"}}`, used by `why`, `sendcheck.stop_reason`, `sender.imported_stops` and `export.do_not_contact`. `campaign_exported`'s payload (`plan`, `version`, `layout`, `files`, `preview_id`, `leads: [{"email", "arm"}]`) is written by `export.write` (Task 11) and read by `platforms.exported` (Task 4) and tests that log it by hand. `history` rows (`source`, `campaign`, `email`, `sent`, `replied`, `interested`, `meeting`, `bounced`, `unsubscribed`, `via_export`) are read by `contacted`, `batch.left_out`, `export.select` and `report.other_tools`. `analyze.deals` rows gain `source`, used by `counted_by_source` and `from_source`. `ingest.import_path(con, path, kind, product, columns, layout, outcomes)` matches `hunter_import`'s call.

**Review Focus.** Each of the five lines has its test in its owning task (Tasks 3, 4, 3, 3, 11). Checked and left out of the five: a file with a byte-order mark alone (covered by the European test), a CRM contacts export with Email and Lead Status (Task 1's regression test), and an owner naming a folder that does not exist (Task 10's test).

**Tried.** Tasks 1 to 11 were applied, in order and exactly as written, to a copy of `revenue-engine` at `b073e59`; both suites passed at every task boundary (brain 543, 594, 615, 623, 655, 664, 670, 670, 670, 670, 670 tests; outreach 471 through Task 7, then 477, 483, 498, 513). The plan's own code blocks were applied by a script, step by step, to check this, and `bench/run.py --seeds 20` and `bench/predict/run.py --quick` printed the same numbers before and after Task 7, timings aside. Tasks 12 and 13 change only text and were not run there.
