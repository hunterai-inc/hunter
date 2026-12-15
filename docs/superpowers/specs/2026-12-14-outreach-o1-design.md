# Outreach, part O1: the first working loop — design

**Date:** 2026-12-14
**Status:** draft for the owner's review
**Project:** O, Hunter's own outreach, built on Sellbird's code. It has four parts, each with its
own spec, plan and build: **O1** the first working loop (this spec), O2 the learning loop, O3
replies (drafted answers and booking), O4 more mailboxes and sources (Outlook, SMTP and others).
O1 comes before the owner's real-data trial (phase 2 of project A), so the trial runs O1 on the
owner's real business. Project A's phases 3–6 follow the trial as planned.

## 1. Why

Hunter's brain learns why a business wins. Today it can only hand that to Sellbird: a brief for
Sellbird's agents to read and a send rule that holds poor fits. Sellbird decides who to email,
what to say and when. To make outreach clearly better, the brain has to make those decisions
itself.

O1 gives Hunter its own outreach. It finds companies, checks fit, has Claude write each email
and its follow-ups, gets the owner's approval, sends from the owner's Gmail and notices replies.
It does this with Sellbird's own code for the plumbing (finding companies and contacts, Gmail,
deliverability, sending windows, opt-out rules), used unchanged. Hunter writes the pipeline and
the decisions. It does not build a new outreach engine.

"Better" means four things, all measured on the owner's own trial:

1. **Better targets.** Contact companies that look like the ones the owner actually won, and
   skip poor fits, with a quoted reason for each.
2. **Better emails.** Each email is built from what the owner's buyers said in their own words
   and what that company's site shows.
3. **It learns.** Every reply, meeting and won or lost deal flows back into the brain. O1
   records all of it; O2 makes the next batch change because of it.
4. **Less of the owner's time.** One chat to review and approve a whole batch, emails and
   follow-ups together.

## 2. What "done" means

- On the owner's Mac, the owner sets up O1 in chat: Gmail connected, sending domain checked,
  limits and hours set.
- At least two real batches of 20–30 companies go from target to sent through O1.
- The log shows **zero** emails sent that were not approved, or whose text differs from the
  approved text, or that failed a send check. It shows **zero** emails to a person who had
  replied, bounced or opted out.
- The trial records the four measures in §9: fit share, reply and positive-reply rates, minutes
  per batch and per reply. Committed results are counts and timings only.
- Both test suites pass, plus the new `hunter-outreach` suite. No test sends a real email.
- The docs in §11 say what O1 does and what it changes, with no claim that cannot be checked.

## 3. Decisions the owner made

| Question | Decision |
|---|---|
| Who sends? | Hunter sends, but only what the owner approved, from the owner's own mailbox. |
| Use Sellbird's code? | Yes. Fuse it into how Hunter finds and contacts leads. Do not build a new engine. |
| License | Split. The brain (`hunter-ai`) stays Apache-2.0. The outreach package (`hunter-outreach`) is AGPL-3.0, because it is built on Sellbird's AGPL-3.0 code. A bundle containing both is AGPL-3.0 as a whole. |
| How the code is used | Hunter runs the steps. Its pipeline calls Sellbird's functions, unchanged and pinned. The brain makes every decision. |
| When it runs | Thinking (finding, fit checks, writing) happens in chat with Claude. A small background sender sends only approved emails at their times and watches for replies. |
| What "better" means | All four in §1. |
| Mailbox first | Google: Gmail and Google Workspace. |
| Where prospects come from | Both: companies Hunter finds with Sellbird's discovery code, and the owner's own lists (CSV or CRM export). |
| The Sellbird connector | Its fit checks, website reader and send rule move into `hunter-outreach`. The separate `hunter-sellbird` package is retired. |

## 4. Rules

**Kept, and binding on O1:**

- Nothing is sent without the owner's approval of that exact email. Approval happens in chat.
- Whenever Hunter is not sure, the email waits. Every send check fails closed: an error, a
  missing value or a timeout holds the email, never sends it.
- Customer data stays out of Git: names, addresses, emails, replies, quotes and website text.
  Committed trial results are counts and timings only.
- CRM access stays read-only. O1 writes nothing to a CRM.
- Secrets live outside the repository. The Gmail permission lives in the operating system's
  keychain (§8). Paid-provider keys go in the same keychain.
- The crawler's user agent never carries the owner's details.
- Every email carries a way to opt out, and an opt-out is honoured at once and for good.
- Sellbird's code is never patched. It is installed at one pinned commit. Moving to a newer
  commit is a deliberate change, made only when the tests in §10 pass on it.
- Pushing, tagging and publishing need the owner's go-ahead at that moment.
- No claim of "production ready" or "enterprise grade". No claim that another product lacks a
  feature. The website never names Sellbird.

**Changed by this project:**

- "Hunter never sends anything itself" becomes "Hunter sends only what the owner approved, from
  the owner's mailbox". The roadmap's "Not planned: sending by Hunter itself" is removed.
- "Sellbird is never vendored" becomes "Sellbird is installed as a pinned dependency of
  `hunter-outreach`". It is still never copied into the repository and never patched.
- "Hunter makes no network calls and holds no keys" stays true of `hunter-ai`. It is not true of
  `hunter-outreach`, which reaches websites, search providers and Gmail, and holds the Gmail
  permission. Every place that makes the old claim says which package it covers.

## 5. How the parts fit

### Packages

- **`hunter-ai`** (Apache-2.0, unchanged in role): the brain, its chat tools, the reports.
- **`hunter-outreach`** (AGPL-3.0, new): depends on `hunter-ai` and on `sellbird` at the pinned
  commit `b9787e43dd06f75fb000b42aab8cd611fd93abb4`. It holds:
  - the moved connector code: fit checks, the website reader, the send rule;
  - the pipeline that connects the steps;
  - its own MCP server with the outreach chat tools (§6). It runs alongside Hunter's server in
    the same plugin, so a fault in outreach never takes down the brain;
  - the background sender (§7).
- **NOTICE and license files.** `hunter-outreach` carries the AGPL-3.0 text and a NOTICE
  crediting Sellbird and its authors, as Sellbird's license requires. The repository README
  says which package has which license.

### Two data files, both in Hunter's folder

- **The brain**, `hunter.db` as today: deals, facts, patterns, checks, targets and every
  decision with its reason. The event log stays append-only.
- **The outreach records**, in Sellbird's own database format and managed by Sellbird's own
  code (its `StateManager`), in a folder of Hunter's home: companies found, people, emails,
  sends, replies and opt-outs. Sellbird's finding and sending functions read and write this
  database, so it is used as Sellbird defines it. Hunter already reads this format, so every
  result flows into the brain.

### Sellbird code used, unchanged

| Step | Sellbird code |
|---|---|
| Find companies | `collectors.discover`: provider menu, `estimate_cost`, `run_discovery` with its budget check |
| Find people | `collectors.people`, `collectors.profile` |
| Find and grade an address | `integrations.email_finder.find_email` |
| Send and read Gmail | `integrations.gmail.GmailProvider` (takes a token source and a transport, so tests use a stand-in) |
| Sign in to Gmail | `integrations.gmail.run_auth_flow` (takes a `save` callback, so the token goes to the keychain) |
| Check the sending domain | `deliverability`: MX, SPF, DKIM, DMARC, domain age, blocklists, warm-up |
| Sending hours | `send_window`: the recipient's time zone and working hours |
| Do-not-contact | `gate.do_not_contact_match`, `gate.pre_send_check` |
| Email style and signature | `email_style.style_problems`, `integrations.signature` |
| Start at login | `desktop.login_item`, if it can be used on its own; if not, Hunter writes its own small login item |

The plan confirms each row against the pinned code before building on it. Where a row turns
out to need more of Sellbird's setup than this table shows, the plan says so and rules on it.
Sellbird's own agents (`scout`, `writer`, `sender`, `handler`) are not run: Hunter's pipeline
takes their place.

### New code

The pipeline, the outreach chat tools, the background sender loop, the keychain token source,
the links from each outreach record to the brain, and the measures in §9.

## 6. What the owner does in chat

Each step that changes anything shows a preview first and needs the owner's yes, using
Hunter's existing preview-then-run mechanism.

1. **Set up once.** "Set up outreach." Hunter:
   - opens the Google sign-in in the browser (§8);
   - asks for the sender name, signature and postal address. The footer of every email
     carries the postal address, as cold email law in many places requires;
   - checks the sending domain with Sellbird's deliverability code and explains any fix in
     plain words. A domain with no SPF or DMARC record cannot send until fixed;
   - sets a daily limit that starts low and rises slowly, and the sending hours;
   - shows a short plain checklist of cold email rules. It is not legal advice.
2. **Choose a target.** Hunter proposes who to look for, from what the owner's wins have in
   common: the kind of company, its size, where it is, and 3–8 fit checks. Each part shows its
   counts and quotes. The owner edits it and approves it.
3. **Find companies.** "Find 30 companies like that." Hunter shows the provider and Sellbird's
   cost estimate, the owner approves the spend, and Sellbird's discovery runs. Free sources
   (OpenStreetMap, free search tiers) are offered first. Or "use this list": the owner hands
   over a CSV or CRM export, which Hunter imports as prospects.
4. **Check fit.** For each company, Hunter reads the site with its own website reader. Claude
   answers each fit check from those pages, in chat, with a quote. Hunter accepts an answer only
   if its quote is on a saved page of that company's own site, as today. Companies are ranked.
   Poor fits are held with their reason.
5. **Find the person.** Sellbird's people code finds a contact and its email finder grades the
   address. Only addresses Sellbird grades as deliverable, or that the company publishes on its
   own site, can be emailed. Anything else is held with its reason.
6. **Write.** Claude drafts each email and two follow-ups, in chat. Each draft must use:
   - what that company's own site says, quoted;
   - what the owner's buyers said, quoted from the brain;
   - the angle behind similar won deals.
   Hunter saves a draft only if every quote it cites exists where it says, and Sellbird's style
   and signature checks pass. Each draft lists its sources.
7. **Approve.** One preview shows the batch: who, why, every email and follow-up, and when each
   goes. The owner approves all of it, some of it, or asks for changes. The preview id covers
   every recipient, text and time in it. Only what that preview showed can be approved.
8. **Check in.** "How's outreach going?" shows sent, queued, held (with reasons), bounced,
   opted out and replied. Claude reads each new reply with the owner and sorts it: interested,
   not now, no, or out of office. The sort goes into the brain as a fact with its quote.

Pausing is always one sentence: "pause outreach" stops every send at once, and "resume
outreach" starts it again.

## 7. The background sender

- A small process on the owner's computer, started at login. About once a minute it sends the
  approved emails whose time has come, and reads the owner's inbox for replies and bounces on
  the threads it started. It has no AI model and makes no new decision.
- **Before every send, all six must hold, or the email is held with the reason:**
  1. The text, recipient and time match the approved preview, by fingerprint.
  2. The person has not replied, bounced, opted out or been put on do-not-contact.
  3. It is inside the recipient's working hours, and under the day's limit and ramp.
  4. The company still passes the send rule (its fit, from a reading that is not too old), and
     Sellbird's own pre-send check passes.
  5. The email carries the opt-out line and the postal address.
  6. Gmail is connected, as the same address the owner approved.
- **A reply, bounce or opt-out** cancels that person's remaining follow-ups at once. An opt-out
  also puts the address on do-not-contact for good.
- **It pauses itself** when bounces pass a safe level, Gmail errors repeat, or the sign-in is
  lost, and says why the next time the owner asks.
- **When the computer is off**, nothing is sent. An email whose time passed waits for the next
  sending window, and is never sent outside working hours to catch up.
- **Every send, hold and cancel** is written to the brain's event log with its reason.

## 8. Gmail sign-in and secrets

- For the trial, the owner creates a Google sign-in client once in their own Google account
  (Sellbird's documented setup: a "Desktop app" OAuth client). Hunter walks through it in chat.
- Sellbird's sign-in asks for the `gmail.modify` permission, which covers sending and reading
  replies. The token is saved through `run_auth_flow`'s `save` callback into the operating
  system's keychain, and read back through a token source passed to `GmailProvider`. It is never
  written to a file in Hunter's folder or the repository.
- A one-click sign-in for the public needs a Google client owned by Hunter and Google's review
  of that permission. That is a later decision, outside O1.

## 9. Records, learning and the trial measures

- **Every email is saved with its reasons:** the target and fit answers that chose it, the
  buyer quotes and site facts it used, its angle, its send time, and later its outcome (reply
  sort, meeting, won or lost deal). These are facts in the brain, linked to the outreach record.
- **O1 reports** reply rate by angle, by fit check and by source, with counts and Hunter's usual
  strong and preliminary labels. O2 uses the same records to change the next batch.
- **The trial measures** (counts only):
  - fit share: of the companies contacted, how many the owner marks as a real fit;
  - reply rate and positive-reply rate, against the owner's past outreach if the owner has
    those numbers;
  - minutes per batch, from "find" to "approve";
  - minutes per reply handled.
  The trial tools gain these measures. Nothing with a name, address or quote is committed.

## 10. Testing

- No test sends a real email or makes a real paid search. Tests use:
  - a stand-in Gmail, through `GmailProvider`'s transport;
  - invented companies on `.example` domains, served by a local stand-in web server;
  - a stand-in for Claude's answers and drafts.
- **Each send check** has a test that makes it fail and proves the email is held. A test makes
  each check raise an error and proves the email is held too.
- **Clock tests:** sending windows across time zones, the daily limit and ramp, nothing sent to
  catch up overnight, and follow-ups cancelled by a reply, a bounce and an opt-out.
- **Approval binding:** changing any recipient, text or time after the preview makes approval
  fail.
- **Sellbird pin canary:** a test that fails if the pinned Sellbird no longer has a function
  Hunter calls, with the same parameters.
- **Keychain:** the token never appears in Hunter's folder; a missing token holds every send.
- The moved connector tests move with their code and keep passing.

## 11. Docs that change

- `README.md`: what outreach does, that Hunter sends only approved emails, which package has
  which license, and that `hunter-outreach` makes network calls and holds the Gmail permission.
- `docs/roadmap.md`: outreach moves from "Not planned" to built; O2–O4 listed as not built.
- `docs/privacy-and-data.md`: what `hunter-outreach` reaches (websites, search providers,
  Gmail), what it stores and where, and the keychain.
- `docs/sellbird.md` becomes the outreach guide; the retired connector's setup is removed.
- `docs/known-issues.md` and `CHANGELOG.md`.
- The website (separate repository): the "no network calls, holds no keys" wording, if present,
  says it covers the brain only. The site does not name Sellbird.

## 12. Not in O1

- Drafting answers to replies, and booking meetings (O3).
- Automatic learning that changes the next batch (O2).
- Outlook, SMTP and other mailboxes; LinkedIn, phone and text (O4 or later).
- The dashboard (project B).
- A Hunter-owned Google sign-in client for the public.
- Windows and Linux start-at-login for the sender: O1 is built and tried on macOS, the owner's
  system. Project A's phase 4 covers the other systems.

## 13. Risks

- **Sellbird's functions are not a published API.** They can change between commits. The pin
  and the canary test (§10) catch that; moving the pin is deliberate.
- **Sellbird's database layer may need more of Sellbird's setup** than §5 shows (settings,
  folders). The plan's first task confirms it against the pinned code.
- **Deliverability.** A new domain sending cold email can land in spam or be blocked. Low
  limits, a slow ramp and the domain check reduce this; they cannot remove it.
- **Cold email law differs by country.** Hunter shows a checklist and enforces opt-outs, the
  postal address and the opt-out line. It does not decide what is lawful for the owner.
- **Token cost.** Checking and writing for 30 companies in chat uses a lot of Claude's context.
  The tools hand Claude one company at a time to keep each step small.
- **Name.** "Hunter" is also the name of a well-known email-finding service, which Sellbird's
  email finder can call. Worth a naming check before marketing.
