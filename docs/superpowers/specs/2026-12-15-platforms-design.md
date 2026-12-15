# Sub-project 5: working with other outbound and inbound tools — design

**Date:** 2026-12-15
**Status:** draft for the owner's review
**Project:** Hunter's execution layer. This spec covers how Hunter works beside the outbound tools
an owner already uses, and how it learns from the owner's inbound leads. Two specs are written
beside it: the adaptive GTM plan with segment × angle arms
(`2026-12-15-gtm-loop-design.md`) and predictions (`2026-12-15-prediction-design.md`). Neither
existed when this was written. §5 names the few points where this spec hands data to them, and
leaves each of them to rule on how it uses that data.
**Evidence:** section 3 of `docs/research/2026-12-15-gtm-loop-evidence.md`.

## 1. Why

The owner asked for an execution layer that "integrates with existing outbound platforms and
reverse engineers other outbound/inbound".

Most owners did not start with Hunter. They have months of campaigns in Instantly, Smartlead,
lemlist, Apollo or HubSpot sequences, and a stream of demo requests and signups. That history
says who replies, who books a meeting and who buys. Today Hunter cannot read any of it, except
Sellbird's. So the brain starts cold, and the GTM loop has to learn from a handful of new sends
what the owner's own files already show.

Some owners will also keep sending from the tool they pay for. Hunter should still be useful to
them: it can choose who to contact and write what to say, and hand that over as a file the tool
reads.

This spec does three things:

1. **Import past outbound results** from those tools' CSV exports: sends, replies, interested
   labels, bounces, unsubscribes and meetings, with the campaign, step and template.
2. **Import inbound leads** from a CSV: form fills, demo requests and signups, with what became
   of them.
3. **Export an approved GTM plan** as a CSV in a named tool's upload layout, so the owner can
   load it into that tool. Hunter sends nothing through that tool.

Everything is a file on the owner's computer. No keys, no live connection, no sends through
another product.

## 2. What "done" means

- Each of the six outbound layouts (§7) and the inbound layout (§8) imports its invented fixture
  and gives the counts the fixture was built to give.
- On the owner's Mac, in chat, the owner imports at least one real export from a tool they use
  and one real file of inbound leads. Every column is either read, ignored with its reason, or
  reported as unknown. None is guessed. Nothing from those files is committed.
- Importing the same file twice, or the same rows under a new file name, changes nothing: no
  new record, no changed object, no new event.
- A person who appears in an import and was also emailed by Hunter is one contact, matched by
  email.
- An unsubscribe found in an import stops Hunter's own sends to that address, proved by a test
  through the six send checks.
- `hunter_find_patterns` with goal `meeting` counts inbound leads, and its result says how many
  of the counted deals came from each source.
- The owner exports one approved plan in one tool's layout and uploads it to that tool by hand.
  The tool accepts the file. Any column the owner had to fix is recorded in the plan for this
  spec's build, and the layout is corrected.
- Hunter sends **zero** emails to anyone it exported.
- Both test suites pass. The tool-name contracts stay at twenty-one and seventeen tools.
- The docs in §15 say what this does, as import and export, with no claim that cannot be
  checked.

## 3. Rulings

These are the owner's rulings. Each says what it costs if it turns out to be wrong.

| # | Ruling | Cost if wrong |
|---|---|---|
| 1 | **"Reverse engineer" means learning from results the owner already has.** It covers (a) importing past outbound results from other tools and (b) importing inbound leads with their outcomes. It does not mean copying other products, or scraping other companies' campaigns. | If the owner meant studying other companies' public outbound, this builds the wrong thing first. Nothing here would be thrown away; that would be a separate spec, and most ways of doing it run into the terms listed in section 2 of the evidence note. |
| 2 | **Version 1 is CSV both ways. No API sends.** | The owner moves files by hand: an export from the tool to load results, and an upload to the tool to send. Results reach the loop only as often as the owner exports them. If the owner expected Hunter to drive those tools live, this disappoints. Adding read-only API import later reuses the same records, so nothing is rebuilt. |
| 3 | **Import** the campaign or lead exports of Instantly, Smartlead, lemlist, Apollo and HubSpot sequences, plus a generic layout, recognised by header synonyms like the existing ingest. Bring in sends, replies, interested labels, bounces, unsubscribes and meetings, with campaign, step and template where present. **Ignore opens.** Label imported history with its source, and never mix it silently with Hunter's own sends. | The research could not confirm the vendors' CSV column names (§7). The first real export may not be recognised, and the build must fix the synonyms from it. Ignoring opens loses a weak signal. Some mail apps load images on their own and others block them, so an open says little about the person. |
| 4 | **Inbound.** A CSV of inbound leads (date, company, domain, person, channel or source, outcome) becomes accounts and contacts from the source `inbound`, and counts in patterns such as "who books a meeting". | An inbound lead that also became a deal in the CRM is counted twice when asking who buys. Hunter warns when it sees this (§8) but does not merge the two. |
| 5 | **Export.** For an approved GTM plan, Hunter writes a CSV of the approved leads and the approved sequence text, in the upload layout of a named tool (Instantly, Smartlead and lemlist first, plus the generic layout), to a file on the owner's computer, approved through a preview. Hunter sends nothing through those tools. | Once the file leaves Hunter, the six send checks no longer apply. The other tool decides when to send, and an opt-out it receives reaches Hunter only when the owner imports results. §9 lists what Hunter does to narrow that gap; it cannot close it. |
| 6 | **Read-only API import** for Smartlead and lemlist is deferred to a later version. | An owner with a lot of history exports it by hand once per tool. That is a few minutes of work. |
| 7 | **Privacy.** Imported files hold personal data. They stay outside Git, the usual storage rules apply, and an opt-out or unsubscribe found in an import goes on do-not-contact, which Hunter's own sends honour. | Hunter stores more personal data than before, in the same place and under the same rules. The cost is small; the benefit is that a person who said no elsewhere is not emailed by Hunter. |
| 8 | **MCP.** Extend the brain's import tool for the platform kinds. Add one previewed outreach action for export. | If `hunter_import` grows too many modes, Claude may pick the wrong one. Detection (§7) and a result that names the layout it used make that visible at once. |
| 9 | **Marketing.** When this ships, "other outbound tools" moves from Coming next into the Execution layer, worded as import and export, never as live control of those tools. | Small. The wording matches what is built. The cost appears only if the words drift toward "integrates with" or "syncs with", which would claim a live connection that does not exist. |

**Why API import waits (ruling 6).**

- **Keys.** The brain holds no keys, and that is a rule worth keeping. API import would live in
  `hunter-outreach` and add one more secret per tool to the keychain. Smartlead takes its key in
  the query string, where it can end up in logs and error messages.
- **Terms.** The evidence note could not confirm, for any of the five vendors, that their terms
  allow this use of their API. Apollo's limits on reusing its own contact data are also
  unconfirmed. A CSV the owner downloads from their own account raises fewer questions.
- **Maintenance.** Five APIs, each with its own versions, limits and shapes. lemlist's v1 is
  already deprecated. The evidence note found sequence totals, not per-person results, in
  Apollo's API, and no documented reply outcomes in HubSpot's. A CSV layout changes less often, and when it does the import says
  which column it did not recognise.

## 4. Rules

**Kept, and binding here:**

- `src/hunter` makes no network call and calls no model. Every import in this spec runs there.
- Counting is code. Every number the owner sees comes from a query.
- The event log is append-only.
- Customer data stays out of Git: names, addresses, emails, campaign names, form answers. Tests
  use invented fixtures on `.example` domains. Committed trial results are counts and timings only.
- Hunter writes nothing to a CRM, and nothing to another outbound tool. Export writes a file;
  the owner decides whether to upload it.
- Hunter sends only what the owner approved, through the six send checks. Nothing exported is
  ever also sent by Hunter.
- An unknown column, status or outcome is reported, never guessed.
- Labels stay `strong`, `preliminary`, `no clear difference` and `insufficient data`.
- No claim of "production ready" or "enterprise grade". No claim that another product lacks a
  feature.

**Changed by this project:** none. The roadmap's "Working with outbound tools other than
Sellbird" moves from Not built to built, as import and export.

## 5. How the parts fit

### Modules

- **`src/hunter/platforms.py`** (new, brain, Apache-2.0). The layouts, their header synonyms and
  value tables, and the import of outbound history and inbound leads. It reuses `ingest`'s
  helpers: `put_source`, `upsert_object`, `resolve_account`, `norm_domain`, `parse_date`,
  `csv_dialect`, `refuse_in_demo`. It also answers two questions for other modules:
  `history(con)`, the imported touches as rows, and `blocked(con)`, the addresses and domains
  imports put on do-not-contact or marked bounced.
- **`src/hunter/ingest.py`** (changed). `import_path` asks `platforms.detect` first, then falls
  back to today's `detect_kind`. A file that matches no platform layout is read exactly as
  today.
- **`src/hunter/analyze.py`** (changed). `DEAL_SKIP` gains the fields that restate an outreach
  result (`interested`, `bounced`, `unsubscribed`, `reply_step`), so they never become patterns.
  `win_loss` and `patterns` return a count of the deals they used by source, and take an
  optional `source` filter (§12).
- **`outreach/hunter_outreach/export.py`** (new, AGPL-3.0). The `export_campaign` action: its
  preview, its run and the upload layouts. Registered in `registry.MODULES`.
- **`outreach/hunter_outreach/sendcheck.py`** (changed). Check 2 also cancels an email whose
  address or domain is in `platforms.blocked(con)`.
- **`outreach/hunter_outreach/batch.py`** (changed). The approval preview leaves out drafts that
  were exported.

### Where the data goes

All of it goes into the workspace's `hunter.db` under `HUNTER_HOME`, as today:

- **Source records**: each imported row, as read, with its source (`instantly`, `smartlead`,
  `lemlist`, `apollo`, `hubspot`, `generic` or `inbound`).
- **Objects**: accounts, contacts and deals, built from those rows (§10).
- **Events**: one `platform_import` event per import that changed something, one
  `do_not_contact_added` event per new opt-out, and one `campaign_exported` event per export.

Export writes one CSV and one plain sequence file to a folder on the owner's computer (§9).

### What the other two specs receive

- **The GTM loop** gets `platforms.history(con)`: one row per person per campaign, with source,
  campaign, template, steps sent, replied, interested, meeting, bounced and unsubscribed, and
  dates. Each row says whether it came from a plan Hunter exported. Hunter's own sends stay in
  the `outreach_sent` events, where they are today. The two are never added together by this
  spec. The GTM spec rules whether history informs an arm's starting counts, and how a plan's
  exported sends count toward its arm.
- **Predictions** get the same rows and the inbound deals. The prediction spec rules how they are
  used. This spec only guarantees that every row carries its source and can be left out.

## 6. What the owner does in chat

The sample is invented. The company is Brightledger, at `brightledger.example`.

**Bringing in past outbound.**

> **Owner:** I've been running cold email in Instantly since spring. Here's the export, it's in
> Downloads: instantly-leads.csv.
>
> **Claude** calls `hunter_import` with the path and kind `outbound`.
>
> **Claude:** I read it as an Instantly export. 1,240 rows: 1,180 people across 4 campaigns.
> 1,152 were sent at least one email, 41 replied, 17 were marked interested, 6 booked a
> meeting, 28 bounced and 9 unsubscribed. I left out the open counts, because opens are not
> reliable. Two columns I didn't recognise: "Personalization" and "Lead Owner". I kept them as
> they were in the stored rows but didn't use them. The 9 who unsubscribed are now on your
> do-not-contact list, so Hunter's own outreach won't email them. 12 of these people were also
> emailed by Hunter; they're matched by email address.
>
> **Owner:** Who replies, then?
>
> **Claude** calls `hunter_find_patterns` with goal `replied`.
>
> **Claude:** These counts come from 1,124 people Instantly reached (the 28 bounces are left out)
> and 64 Hunter emailed. One difference is labelled preliminary: companies of 11 to 50 people
> replied 19 times out of 310, and the rest 27 times out of 878. That is a difference in counts,
> not a cause.

**Bringing in inbound.**

> **Owner:** And here are our demo requests from the website form, demo-requests.csv.
>
> **Claude** calls `hunter_import` with kind `inbound`.
>
> **Claude:** 212 inbound leads from 3 channels: the demo form, the pricing page and a partner
> list. 74 booked a meeting, 31 are marked won and 19 lost. 8 rows had an outcome I couldn't
> read, "pending review", so I left their outcome empty; tell me what it means and I'll read
> them again. 5 of these companies already have deals from your HubSpot export. When you ask who
> buys, those 5 may be counted twice.

**Exporting a plan to another tool.**

> **Owner:** I'd rather keep sending from Instantly. Can you give me the next batch for it?
>
> **Claude** calls `outreach_preview` with action `export_campaign`, the plan's id and layout
> `instantly`.
>
> **Claude:** Here's what the file will hold. 24 companies from plan 3, arm "clinic chains ×
> no-show cost": the person, the address and all three emails for each, word for word. I left
> out 3 people: two unsubscribed in your Instantly history, and one replied there in October.
> The file goes to your Hunter folder, in exports/instantly-plan3-2026-12-15.csv, with a
> sequence file that shows how to set up the three steps in Instantly. Hunter won't send any of
> these emails itself. Once Instantly sends them, its own sending rules apply, not Hunter's
> checks. Shall I write it?
>
> **Owner:** Yes.
>
> **Claude** calls `outreach_run` with the preview id.
>
> **Claude:** Done. Upload the CSV in Instantly as a new lead list, and paste the three steps from
> the sequence file. When replies come in, export the campaign from Instantly and give it to me,
> so the results count for this plan.

## 7. Reading other tools' exports

### How a layout is recognised

1. If the owner or Claude names the layout, that layout is used. Its required columns must be
   present, or nothing is imported and the missing ones are named.
2. Otherwise each layout's **signature** is checked: a set of column names, all of which must be
   present. A signature always includes at least one column that no CRM export uses for the same
   thing, so a HubSpot deals export or a Salesforce export is never read as outbound history. A
   test runs every existing fixture through detection and proves each is read as before.
3. If two layouts match, nothing is imported and both are named, so the owner can say which tool
   it came from.
4. If none matches, the file is read as today (deal, account or contact). With kind `outbound`
   or `inbound` given and no layout matching, the **generic** layout is tried, and its required
   columns must be present.

Matching ignores case, spaces at either end, and the difference between a space, `_` and `-`.

### Columns

Every column in a file ends up in exactly one of three groups, and the result lists the last two
by name:

- **read**: matched to a field below;
- **ignored, with a reason**: opens, clicks and similar (`opens are not reliable`), and columns
  this version does not use, such as reply text (§16);
- **unknown**: kept in the stored row as it was, not turned into a field or a pattern dimension,
  and reported.

Account and contact columns the brain already knows (industry, employees, country, job title)
are read through `ingest.SYNONYMS`, so they group deals as they do today.

### Header synonyms

**Every vendor column name below is UNVERIFIED.** The evidence note confirmed what each tool's
API returns, not the headers of its CSV exports. The names are a starting list. The build's
first task is to check them against a real export from each tool, from an account the owner or
a tester holds, and against the vendors' help pages. The exports themselves are never committed;
only the column names are recorded. The generic layout's names are Hunter's own, so they are
not marked.

| Field | Instantly | Smartlead | lemlist | Apollo | HubSpot sequences | Generic |
|---|---|---|---|---|---|---|
| email (required) | Email | email, Lead Email | email | Email | Email, Contact email | email |
| first name | First Name | first_name | firstName | First Name | First name | first_name |
| last name | Last Name | last_name | lastName | Last Name | Last name | last_name |
| company | Company Name | company_name | companyName | Company | Company name | company |
| domain | Website, Company Domain | website, company_url | companyDomain, companyUrl | Website | Company domain | domain |
| campaign | Campaign, Campaign Name | campaign_name | campaignName | Sequence, Sequence Name | Sequence, Sequence name | campaign |
| step | Step, Last Step | sequence_number, email_sequence_number | step, lastStep | Current Step | Current step, Step | step |
| template or variant | Variant, Step Variant | variant, variant_id | sequenceStep | Template | Template | template |
| sent date | Last Contacted, Sent At | sent_time | sentAt, lastContactedDate | Last Contacted | Enrolled at, Last email sent | sent_date |
| replied | Reply Count, Replied | reply_time, is_replied | replied, emailsReplied | Replied | Replied | replied |
| status (a value table, below) | Lead Status, Status | lead_category, category, status | status, state, lastState | Sequence Status, Stage | Enrollment status, Status | status |
| interested | Interest Status | (from status) | interested | (from status) | (from status) | interested |
| bounced | Bounced | is_bounced | bounced, emailsBounced | Email Bounced | Bounced | bounced |
| unsubscribed | Unsubscribed | is_unsubscribed | unsubscribed, emailsUnsubscribed | Unsubscribed | Unsubscribed | unsubscribed |
| meeting | Meeting Booked | (from status) | meetingBooked | Demoed, Meeting Booked | Meeting booked | meeting |
| ignored: opens and clicks | Open Count, Click Count | open_count, click_count | opened, clicked, emailsOpened, emailsClicked | Email Open, Email Click | Opens, Clicks | opens, clicks |
| **signature** | Email + Lead Status + Campaign | email + lead_category + campaign_name | email + campaignName + one of status, state | Email + Sequence + one of Replied, Email Bounced | Email + Sequence + Enrollment status | none: used only when named, or as the fallback in step 4 |

Two notes from the evidence that shape this:

- **Apollo**: its API gives sequence totals only. Whether its CSV gives per-person sequence
  results is UNVERIFIED. If it does not, the Apollo layout imports nothing and says so; totals
  without people cannot be matched to accounts or counted in patterns.
- **HubSpot**: its Sequences API documents enrollments but no reply outcomes. Whether an
  enrollment export carries replies is UNVERIFIED. If it does not, HubSpot rows count as sends
  only, and the result says replies were not in the file.

### Values

A flag column (replied, bounced, unsubscribed, interested, meeting) is **yes** when it holds
`yes`, `true`, `1`, a count above zero, or a date. It is **no** when it holds `no`, `false`,
`0`, or is empty in a file where the column exists. Anything else is unknown, and reported with
how many rows held it.

A status column is read through this table. Matching ignores case and the difference between a
space, `_` and `-`. The value names are UNVERIFIED for every vendor and are checked with the
column names.

| Status values | Means |
|---|---|
| interested, positive, meeting request, hot | replied, interested |
| meeting booked, meeting scheduled, booked meeting, demoed | replied, interested, meeting |
| not interested, negative, wrong person, not now | replied, not interested |
| replied, completed with reply | replied |
| out of office, auto reply, automated reply | **not** a reply. Auto-replies are left out, as the evidence's benchmarks do. |
| unsubscribed, do not contact, opted out | unsubscribed, **not** a reply |
| bounced, invalid, bounce | bounced |
| contacted, active, in progress, completed, finished, sent | sent, no reply yet |
| not yet contacted, paused, draft, not started | not sent |
| anything else | unknown: the row is stored, counted under `unreadable_status`, and not counted as sent, replied or not replied |

Explicit flag columns win over the status column when both are present and disagree, and the
disagreement is counted in the result. The rules match how `sellbird.py` reads Sellbird's
results: an unsubscribe is never a reply, and a meeting counts only for someone who replied.

## 8. Inbound leads

An inbound file is one row per lead: a form fill, a demo request, a signup or a list from a
partner. It is read with kind `inbound`. There is one layout, Hunter's own, with synonyms for the
names form tools and CRMs commonly use. These are Hunter's choices, not a vendor's, so they are
not marked UNVERIFIED; a column outside the list is reported.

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

A row needs a date and at least one of email, domain or company, or it is skipped and counted.

**Outcomes.** The outcome column is read through a fixed table. An explicit `meeting` or `won`
column wins over it.

| Outcome values | Means |
|---|---|
| meeting booked, demo booked, meeting held, demo held, no show | booked a meeting (a no-show still booked) |
| qualified, sales accepted | nothing decided |
| disqualified, not a fit, no response, spam, junk | no meeting |
| won, closed won, customer, paid | won |
| lost, closed lost, churned | lost |
| new, open, in progress, working | nothing decided |
| anything else | unknown: reported with its count, outcome left empty. The owner can say what it means and import the file again with a mapping (§12). |

A won lead does not imply a meeting. Self-serve signups can buy without one, so `meeting` is set
only from a meeting value or column.

**Where inbound counts.** Each lead becomes a deal with `origin: inbound`, its `channel`, and
`meeting` and `outcome` when known. Inbound deals carry no `replied` field, so they never enter
"who replies". They do enter "who books a meeting" and, when won or lost, "who buys".

**Double counting.** When an inbound lead's account already has a deal from another source, such
as a CRM export, the result says how many, and that those may be counted twice when asking who
buys. Hunter does not merge them. This is today's limit, "one deal in two sources is two deals",
and the docs say so in the same words.

## 9. Export

### The action

`export_campaign` is one outreach action, previewed with `outreach_preview` and run with
`outreach_run`, like the others. Inputs: `plan_id`, `layout` (`instantly`, `smartlead`,
`lemlist` or `generic`), and an optional `folder`.

It needs the GTM spec's plan object. If export is built before that, `plan_id` is replaced by
the saved target, and nothing else in this section changes.

**Who goes in.** The leads of that plan that are ready: they passed the fit checks, have an
address Hunter may email (the same rule as check 2), and have three saved drafts not yet
approved for Hunter's own sender. Left out, each with its reason:

- on the owner's do-not-contact list, Sellbird's suppression list, or `platforms.blocked`;
- bounced, unsubscribed, or replied in any imported history, or in Hunter's own records;
- already emailed by Hunter, or already exported;
- any field that starts with `=`, `+`, `-` or `@`. A spreadsheet can run such a cell as a
  formula. Changing the text would break the approval, so the lead is held instead;
- any text that contains `{{` or `}}`, which the tool would read as a variable.

**The preview** shows every lead, its arm, its address and all three emails word for word, the
reasons for anyone left out, the file names, and the will_happen sentence. It says plainly that
once the other tool sends, Hunter's send checks do not apply. Its preview id covers the plan
version, the layout, the folder, and every recipient and text, as `batch.py` does for approval.
If anything changes before the run, or a lead is newly blocked, the run refuses and asks for a
new preview. It never drops or adds a lead on its own.

**The run** does four things:

1. Writes the CSV and a plain-text sequence file.
2. Cancels those drafts in Hunter's own outbox, with the reason "exported to <tool>". Hunter's
   sender can then never send them too.
3. Logs a `campaign_exported` event: plan, version, layout, file paths, preview id, and for each
   lead its email and arm.
4. Writes a third small file, the do-not-contact list (addresses and domains), for the owner to
   load into the tool's own blocklist. The preview says this file holds personal data too.

### Upload layouts

Each email's text goes into its own column, as a custom variable on the lead. The sequence file
shows the owner how to make the three steps in the tool, each one only the variables, so every
lead gets the text that was approved for it. The column names and the variable syntax are
**UNVERIFIED** for all three vendors and are checked in the same first task as §7.

| | Instantly | Smartlead | lemlist | Generic |
|---|---|---|---|---|
| Lead columns | email, first_name, last_name, company_name, website | email, first_name, last_name, company_name, website | email, firstName, lastName, companyName, companyDomain | email, first_name, last_name, company, domain |
| Email columns | hunter_subject_1 … 3, hunter_body_1 … 3 | the same | the same | step_1_subject … step_3_body |
| Tracking columns | hunter_plan, hunter_arm | the same | the same | plan, arm |
| Variable syntax in the sequence file | `{{hunter_body_1}}` | `{{hunter_body_1}}` | `{{hunter_body_1}}` | none: each step is written out per lead |
| Step gaps | from the plan's sequence (today days 0, 3 and 7) | the same | the same | step_n_day columns |

Bodies keep their line breaks inside quoted cells, as standard CSV allows. Whether each tool
keeps them on upload is UNVERIFIED and checked in the trial. Every body carries the opt-out line
and postal address from the outreach settings, as Hunter's own emails do. Export refuses until
those settings are saved.

### Where the file goes

By default, `<HUNTER_HOME>/<workspace>/exports/`. The owner may name another folder, such as the
Desktop. Hunter refuses any folder inside a Git working tree, found by a `.git` folder above it,
so an export cannot land in a repository by mistake. An existing file is never overwritten; the
new one gets `-2`, `-3` and so on.

### Results coming back

When the owner later imports that tool's results, each row whose email is in a
`campaign_exported` event, with a send date after the export, is linked to that plan and arm.
`history(con)` marks it `via_export` with the tool's name. It still counts as sent by that tool,
not by Hunter.

## 10. Records and dedup

### Identity

| What | Known by |
|---|---|
| An outbound row | source, campaign, email, and step when the file has one |
| An outbound deal (one per person per campaign) | `<source>:<campaign slug>:<email>` |
| An inbound row and its deal | `inbound:<email>:<date>`, or `inbound:<domain>:<date>` without an email |
| A contact | its email, lower case, as today. This is how a person imported and contacted by Hunter becomes one contact |
| An account | `ingest.resolve_account`, as today: id, then domain, then name. Free-mail domains never make an account |

A file without a campaign column puts each person's rows under the campaign `unnamed`, and the
result warns that two such files will be merged per person.

### What an outbound deal holds

Built like the deals `sellbird.py` makes for Hunter's own outreach, so patterns read them the
same way:

- name "person at company (campaign, tool)";
- `origin: outbound`, `sender: <tool>`, `campaign`, `template` (of the first step);
- `replied` yes or no; `meeting` yes or no only when replied; `outcome` none without a reply,
  open with one;
- `interested`, `reply_step`, `steps_sent` and the first send date, kept for the loop and the
  reports but skipped by the pattern finder;
- a person whose address bounced gets no deal, as in `sellbird.py`. The bounce is kept in the
  stored rows and in `blocked`.

A deal is rebuilt from every stored row with its key on each import, so a file holding one row
per step and a file holding one row per person give the same deal.

### The same file twice

- `put_source` skips a row whose content hash has not changed. An unchanged row changes no
  object.
- A row that changed, for example a reply since the last export, updates its deal.
- A `platform_import` event is logged only when something was new or changed, as the Sellbird
  sync already does. A repeated import adds no event.
- `do_not_contact_added` is logged once per address or domain, ever.
- Rows are known by their own identity, not by the file name, so a renamed export adds nothing.
- An import never clears a value it does not hold, as today.

### Kept apart

- Imported touches are deals and source records with their source. Hunter's own sends are the
  `outreach_sent` events and the `sellbird:` deals, as today.
- `hunter_find_patterns` and `hunter_win_loss` say how many deals each source gave to the count,
  every time. The owner can pass a source to count only that source.
- `outreach_report` keeps "sent by Hunter" and "sent by another tool" as separate lines.
- A person in both is one contact with two or more deals, one per source and campaign. Hunter's
  draft context and approval preview show "also contacted by <tool> on <date>", so the owner
  sees it before approving.

## 11. Privacy and do-not-contact

- An import file stays where the owner keeps it. Hunter does not copy it. Its rows are stored in
  `hunter.db` under `HUNTER_HOME`, which is outside the repository, under the same rules as
  every other import.
- Export files go to the workspace's `exports/` folder or a folder the owner names, never inside
  a Git working tree. Hunter never deletes them; the docs tell the owner they hold personal data.
- An unsubscribe or opt-out in any import adds the address to do-not-contact, for good, with a
  `do_not_contact_added` event naming the source. Hunter's own sends honour it at check 2, which
  cancels the email. The approval and export previews leave the person out.
- An imported bounce marks the address bounced. Check 2 cancels Hunter's emails to it, as it does
  for a bounce Hunter saw itself.
- An imported reply (an auto-reply is not one) keeps that person out of exports and out of
  Hunter's approval preview by default, listed with the reason. It is not do-not-contact: if the
  owner names that person, they can be included. Opt-outs and bounces cannot be overridden this
  way.
- The demo refuses every import and export, as it does today.
- Nothing here reaches the network. Import is in the brain; export writes local files.

## 12. MCP tools

**`hunter_import`, extended (brain).** `kind` gains two values, `outbound` and `inbound`, and the
tool gains one optional parameter, `layout` (`instantly`, `smartlead`, `lemlist`, `apollo`,
`hubspot` or `generic`), plus an optional `outcomes` mapping for inbound values Hunter could not
read (for example `{"pending review": "nothing decided"}`). The mapping is only accepted onto the
fixed meanings in §8.

*Why extend rather than add a tool:* the owner's sentence is the same, "import this file", and
Claude should not have to choose between two import tools. A folder of exports can then hold a
CRM export and an Instantly export side by side, and each is detected. The tool count stays at
twenty-one.

**`hunter_win_loss` and `hunter_find_patterns`, extended (brain).** Each result gains
`counted_by_source`. Each tool gains an optional `source` filter. *Why:* imported history must
never be mixed silently with Hunter's own results. This makes the mix visible every time, and
lets the owner leave a source out.

**`export_campaign`, a new outreach action (outreach).** Previewed with `outreach_preview` and
run with `outreach_run`. *Why an action, not a tool:* it changes something (it writes files and
cancels drafts), so it must go through preview-then-run, and every other change in outreach does
the same. *Why in outreach, not the brain:* the drafts, the do-not-contact list and the
suppression list live in the outreach records, which the brain does not touch. The outreach tool
count stays at seventeen.

`hunter_add_records` is unchanged. Its kinds stay deal, account and contact in this version.

## 13. Error handling

Every error is a sentence the owner can read, through the existing `plain_errors`. Nothing is
half-imported: an import that fails part-way rolls back, as one transaction.

| What happens | What Hunter does |
|---|---|
| No file at the path, or not a `.csv` | Says so, as today |
| No layout matches, and none was named | Reads the file as today. With kind `outbound` or `inbound`, tries generic, and if its required columns are missing, imports nothing and lists the columns it found |
| Two layouts match | Imports nothing and names both |
| A named layout's required column is missing | Imports nothing and names the column |
| Unknown columns | Imports the rest, lists them by name, keeps them in the stored rows only |
| Unknown status, flag or outcome value | Leaves that field empty for those rows and reports each value with its count |
| A row with no email (outbound), or no date and no email, domain or company (inbound) | Skips it and counts it |
| Flag and status disagree | The flag wins; the count is reported |
| A date in no known form | Left empty and counted |
| The same identity twice in one file | Merged by the rules in §10; the count of merged rows is reported |
| The demo is on | Refuses, as today |
| Export: plan not approved, or no lead ready | Refuses and says which |
| Export: outreach settings not saved | Refuses: every body needs the opt-out line and postal address |
| Export: anything changed after the preview | Refuses and asks for a new preview |
| Export: folder inside a Git working tree, or not writable | Refuses and names the folder |
| Export: file already there | Writes a new name; never overwrites |
| Export: the run fails after writing the file but before cancelling the drafts | Deletes the file it just wrote and logs the failure. The drafts stay as they were. Hunter does not leave a file whose leads it might still send |

## 14. Testing

Every fixture is invented: made-up people, `.example` domains, campaign names like "Spring
clinics". No test reaches the network. The brain's tests go in `tests/test_platforms.py`, one
file for the new module as `AGENTS.md` asks; the export tests go in
`outreach/tests/test_export.py`.

- **One fixture per layout**: `tests/fixtures/platforms/` holds `instantly.csv`, `smartlead.csv`,
  `lemlist.csv`, `apollo.csv`, `hubspot-sequences.csv`, `generic-outbound.csv` and
  `inbound.csv`. Each is built from the §7 and §8 tables and holds known counts: sends, replies,
  interested, meetings, bounces, unsubscribes, an auto-reply, an unknown status, an unknown
  column, an opens column, a free-mail address, and a row with no email. When the build
  confirms a vendor's real column names, the fixture is changed to match. A test checks every
  count.
- **Detection**: each fixture is detected as its own layout. Every existing CRM fixture is still
  read as deal, account or contact. A file built to match two layouts is refused.
- **Values**: every row of the §7 and §8 value tables, one test each. An auto-reply is not a
  reply. An unsubscribe is not a reply. A meeting without a reply is not a meeting.
- **The same file twice**: no new source record, no changed object, no new event. The same rows
  under a new name: the same. One row changed: one deal changes and one event is logged.
- **Per-step and per-person files** for the same people give the same deals.
- **Matched by email**: a person emailed by Hunter (through the existing Sellbird stand-in) and
  present in an import is one contact with two deals.
- **Do-not-contact**: an imported unsubscribe makes check 2 cancel a queued Hunter email; an
  imported bounce does the same. Each is logged once, however often the file is imported.
- **Patterns**: goal `meeting` counts inbound deals; goal `replied` leaves them out;
  `counted_by_source` is right; the `source` filter leaves the others out. The double-count
  warning fires for an inbound lead whose account has a CRM deal.
- **Export**: each layout's exact headers and cell values; the preview leaves out blocked,
  replied, already emailed and already exported people with their reasons; a formula character
  or `{{` holds the lead; changing a draft, the plan or the folder after the preview makes the
  run refuse; the drafts are cancelled and the sender never sends them; a Git folder is refused;
  an existing file is not overwritten; a failure after writing removes the file.
- **Results coming back**: an import of the exported tool's results links each row to its plan
  and arm, and marks it `via_export`.
- **Contracts**: the tool lists stay at twenty-one and seventeen names; `outreach_preview`
  lists `export_campaign`.

## 15. Docs that change

- `docs/connecting-your-data.md`: a section "Results from other outbound tools", with the
  detection rules, the §7 synonym and value tables (UNVERIFIED marks kept until confirmed), and
  what is ignored; a section "Inbound leads" with the §8 tables; the limits updated with the
  double-count warning.
- `docs/outreach.md`: a section "Using another tool to send", for export, saying in plain words
  that Hunter's checks stop at the file and that results come back by import. "What O1 does not
  do" loses nothing; a short line says what export does not do.
- `docs/tools.md`, and the README's tools tables: `hunter_import`'s new kinds, `layout` and
  `outcomes`;
  `counted_by_source` and `source` on the two pattern tools; `export_campaign` in the outreach
  actions.
- `docs/privacy-and-data.md`: imported rows, export files and their folder, the Git-folder
  refusal, and do-not-contact from imports.
- `docs/roadmap.md`: "Working with outbound tools other than Sellbird" moves to built, worded as
  CSV import and export. "Reading those tools' results through their APIs" is added under Not
  built.
- `docs/known-issues.md`: unconfirmed column names, auto-replies some tools may count, and
  double counting.
- `AGENTS.md`: `platforms` in the module list.
- `CHANGELOG.md`.
- **Skills.** `hunter-onboard`: other tools' exports and inbound files as a fourth way in, and
  what to do with unknown columns and values (ask, never guess). `hunter-outreach`: the export
  flow, the warning to show, and asking for results after the campaign runs. `hunter-analyze`:
  say how many deals came from each source when reporting a pattern.
- **The website** (separate repository). The "More outbound tools" item leaves Coming next, and
  the intro there says three come next. Layer 3, Execution, gains words like: "Or exports the
  approved leads and emails as a file for Instantly, Smartlead or lemlist, and learns from the
  results you import from them." It never says Hunter runs, controls or syncs with those tools.
  The brand page's copy of that section changes the same way.

## 16. Not in scope

- Reading results through any tool's API (ruling 6).
- Sending, scheduling, pausing or changing anything inside another tool. Writing lead statuses
  back to it.
- Reply text from exports. Replies are counted, not read. Reading them as conversations, with
  quoted facts, can follow once a real export shows whether the text is whole.
- Opens and clicks.
- LinkedIn, call and other non-email steps in multichannel tools. Their rows are counted as
  ignored.
- Live or scheduled re-import. The owner exports and imports when they choose.
- Merging one deal across two sources.
- Export for Apollo and HubSpot sequences. The generic layout covers them until a real upload is
  checked.
- Studying other companies' campaigns, or copying other products (ruling 1).

## 17. Risks

- **Unconfirmed columns.** Every vendor column and status name here is UNVERIFIED. The first
  real file may not be recognised. The generic layout, the named-layout option and the
  unknown-column report keep this from failing silently, and the build's first task checks the
  names.
- **Layouts change.** A vendor can rename a column at any time. The import then reports it as
  unknown rather than misreading it, and a fixture fixes it.
- **Different meanings of "reply".** Tools differ on whether auto-replies count, and the evidence
  shows their published rates are not comparable. Hunter reads labels where they exist and drops
  auto-replies it can see. Some will still get through.
- **History is not the market.** Past campaigns show who those campaigns reached, with that
  targeting and those words. A pattern in history is a difference in counts within that history.
- **Double counting.** One person in several campaigns counts once per campaign, and an inbound
  lead may also be a CRM deal. Hunter reports both; it does not correct them.
- **Outside the checks.** Exported emails are sent under the other tool's rules. A person who
  opts out there after the export is protected in Hunter only once the owner imports results.
  The do-not-contact file and the preview's wording narrow this. They do not close it.
- **Terms.** Whether each vendor's terms allow this use of exports is UNVERIFIED, as is Apollo's
  limit on reusing its contact data. The docs say this is the project's reading, not legal
  advice, and that the owner is responsible for the data they import and export.
- **Personal data in loose files.** Export files sit on the owner's computer until the owner
  deletes them. Hunter says so in the preview and the docs.
- **Formula cells.** A CSV opened in a spreadsheet can run a cell as a formula. Export holds such
  leads; import stores every value as text and never evaluates it.
- **Detection regressions.** Checking platform layouts before today's detection could change how
  an existing CRM file is read. Signatures need a column no CRM uses for the same thing, and a
  test runs every existing fixture.
