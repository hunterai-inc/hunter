# Known issues

These are problems Hunter has and has not fixed. Each line says what you would see and
whether it could make cold email go out when it should not. For almost every item here the
answer is no. The reply limits under Outreach say what they could do, and what to do about
them. A problem that could do that without a way around it is fixed, not listed.

Where an item says it is for the security review, that review has not been done yet.

## Reading dates and numbers

- **A date such as 01/02/2026 is read month first (US order).** A European export with
  day-first dates where the day is 12 or less gets the day and month swapped. Dates written
  2026-02-01 are always right. Cold email: no. Dates are not used by the send rule.
- **A number with one separator and exactly three digits after it ("1.500" or "1,500") is
  read as thousands, so 1500.** An amount really written with three decimals would read 1,000
  times too large. "0.500" and "0,500" are read as decimals, so 0.5. Cold email: no. Amounts are
  not used by the send rule.

## Importing

- **A Slack author with no email in either route is "person N".** No buyer fact can come from
  their messages. The import result counts buyer-side messages, so a zero shows at once. Cold
  email: no.
- **"person N" numbers restart when a later import carries only part of a thread.** New unknown
  authors are numbered after the highest number already stored, so one person can get two
  numbers in one thread. Cold email: no.
- **Slack's export layout is not a published format.** Hunter reads the layout it was tested on
  and lists any day file it cannot read under `not_imported`. Cold email: no.
- **A feedback row with no id whose text is edited comes in as a new row.** The result counts new
  rows, so a jump is visible. Cold email: no.
- **A contacts CSV with both a text-like column (Comments, Description) and a Title or Subject
  column is read as feedback.** Import it with `kind` set to `contact`. Cold email: no.
- **When two different deal exports are imported, "rows skipped on import" counts only the
  later file's skipped rows.** The number in the report's data gaps can be too low. Cold
  email: no. The number is only shown.

- **Other tools' column and status names are unconfirmed.** None has been checked against a real
  export. An unknown column or status is reported with its count, never guessed, so the first real
  file may show columns under `unknown` until the layout is corrected. Cold email: no.
- **Some auto-replies get through.** Tools differ on whether an auto-reply counts as a reply.
  Hunter drops the ones a status names; a reply count alone cannot show one. Cold email: no.
- **LinkedIn and call steps cannot be told from email steps.** No known column names a step's
  channel, so such rows count as sends. A channel column is reported as unknown. Cold email: no.
- **An inbound lead that is also a CRM deal is two deals.** The import says how many companies
  this may affect; Hunter does not merge them. Cold email: no.


## Outreach

- **Wikidata lists mostly larger, well-known companies.** Small firms are often missing, and a change to how Wikidata records industries or staff numbers would shrink results without an error. Cold email: no. Your own list and the other providers stay available.
- **At the volumes outreach runs at, the GTM plan cannot rank plans or angles.** At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per approach. Cold email: no.
- **The Claude Desktop extension file is the brain only.** Outreach needs the Claude Code
  plugin. Cold email: no. Without the outreach server, nothing is sent.
- **Starting the sender at login works on macOS only.** On other systems the owner would have to
  start the sender another way. Cold email: no. A sender that is not running sends nothing.
- **After the plugin is updated, the sender's login item can point at the old copy.** The login
  item runs the Python inside the plugin's own folder. If an update moves that folder, the sender
  stops until it is started again. `outreach_status` reads the login item and says to start the
  sender again when its Python is gone or is not the one the server runs on; it does not watch
  for this between check-ins. Cold email: no. A sender that is not running sends nothing; after
  six days without an inbox read, sending pauses itself.
- **A Google sign-in client left in "Testing" stops working after 7 days.** This is Google's
  documented behaviour for an External client in Testing. Cold email: no. Every email waits until
  you sign in again. See [Setting up outreach](setup-outreach.md#the-7-day-limit-and-why-it-matters).
- **Sellbird's discovery reads a `.env` file found above its installed folder, if one exists
  there.** That is Sellbird's own behaviour, and Hunter does not change it. A stray file could
  supply a key you did not mean to use. Cold email: no. It affects finding companies, not sending.
- **Without a paid email-checking key, few addresses grade as verified.** Most addresses Hunter
  can email are then ones the company publishes on its own site. Cold email: no. An address
  Hunter is unsure of waits.
- **After an update, the macOS keychain may ask once to let the sender read the Gmail
  permission.** Allow it, or the sender cannot send. Cold email: no. A refusal holds every email.
- **A reply in a new Gmail thread can be missed.** Before every follow-up, Hunter reads the
  thread it started and holds the follow-up if anyone but you wrote in it, even a reply you
  archived or one over a week old. If the inbox goes unread for over six days, sending pauses
  itself. A reply in a new thread is found only by the inbox read, by the person's address. So a
  colleague who writes from another address in a new thread is not matched, and a reply in a new
  thread that you archive before the sender's next read (about a minute) is not seen. Cold email:
  the person's follow-ups are not cancelled by it, so one could still go out on schedule. If you
  see such a reply, ask Claude to pause outreach.
- **A reply found only by reading the thread is not read for its words.** Hunter reads only who
  wrote in the thread. It cancels the follow-ups and counts the reply, but the reply is not shown
  for sorting, and opt-out wording in it is not checked. Cold email: no more emails in that
  sequence go to the person, but the address is not added to do-not-contact. Read the reply in
  Gmail, and add the address to your do-not-contact list if they asked to stop.
- **Some opt-out phrasings are not recognised.** Hunter uses Sellbird's opt-out wording rules
  as they are. A phrase such as "remove us from your list" is not read as an opt-out. Such a
  reply still cancels that person's follow-ups, but the address is not added to do-not-contact.
  Cold email: that address could be written to again if it is found again later. Add it to your
  do-not-contact list in the outreach settings.

- **A company's published address reaches whoever reads it.** When no named person's address can
  be confirmed, Hunter emails the general address the company publishes on its own site
  (`hello@`, `contact@`, `info@`). Someone else may read it first, and a published address can be
  stale. Cold email: yes, to the company's own published inbox; a bounce cancels the follow-ups.
- **A name with no Latin letters gives no guessed address.** Names are folded to plain letters
  before an address is guessed (Ünlü becomes Unlu), but a name written only in, say, Cyrillic or
  Chinese has none left, so Hunter guesses nothing for that person and falls back to the company's
  published address. Cold email: no.
- **Exported emails leave Hunter's checks.** Once another tool sends them, its own rules apply. A
  person who opts out there is protected in Hunter only after you import that tool's results. The
  do-not-contact file and the preview's words narrow this; they do not close it. Cold email: yes,
  through the other tool.


## Politeness when reading websites

- **Hunter does not obey a robots.txt `Crawl-delay`.** It leaves one second between its own
  requests to a site, which can be shorter than a delay the site asks for. Cold email: no.

## Estimated chances

- **Fields with no date are taken as known from the day a deal opened.** A CRM field filled in
  during a deal, on open deals too, passes every guard rule, and makes the replay look better
  than live estimates, because past months are scored with today's final values. Each result
  lists the undated fields it used. Cold email: no.
- **The amount is the value at close.** Hunter keeps one amount per deal, so a decided deal's
  amount band is its final amount, not what it was while the deal was open. Cold email: no.
- **For segment rates, a decided deal's fact types are taken as of its close, and an open deal's
  as of today.** Long, lost deals hold more facts, so a fact type can look worse than it is. The
  model's training rows at several ages reduce this, and the replay measures it. Cold email: no.
- **A segment rate's interval is a little too narrow**, because it treats the fitted pull toward
  the overall rate as exact. Cold email: no.
- **`backtested` can happen by chance.** The label needs the lower end of a 90% interval above 0,
  a one-sided 95% bound, so about 1 in 20 histories with no real signal could still be labelled
  `backtested`. The label is worked out again each day, so it can change from one day to the
  next. Cold email: no.
- **Queued follow-ups are not visible to estimates.** A person emailed is counted as no 14 days
  after their last sent email, even while a follow-up waits in the queue. Cold email: no.
- **The calibration table counts predictions, not deals.** A deal scored in several months can
  appear in more than one of its rows. Cold email: no.
- **The guard's name rule leaves out some ordinary fields.** Any field whose name says outcome,
  won, lost, closed, closedwon, closedlost, probability, forecast, weighted, projected or lifecycle is excluded, so a name such as
  `forecasting_tool_used` is left out of patterns and estimates too. For estimates, so is a field
  with a value such as customer, churned or won, even when it describes something else.
  Excluding is the safe side for a leakage guard, and each one is listed with its reason. Cold
  email: no.
- **Reply estimates need volume.** Until 20 people emailed from Hunter have a decided answer,
  `hunter_predict` with kind `prospect` says "Not enough data". Cold email: no.

## The benchmark

- **The check benchmark (`outreach/bench/checks`) scores a quote as matching when it overlaps the
  true quote in either direction.** A quote that is much longer or shorter than the true one can
  still score as right, so the measured numbers can read a little high. Cold email: no. That
  benchmark grades a fixed prompt (`judge.py`, beside it), not the reading Claude does in chat
  with the skill, and it never decides a send.

## The preview id

- **Preview ids are unkeyed hashes.** There are two: the Sellbird brief's preview id, and the
  action preview id that guards actions such as `save_checks` and `release_lead`. Each guards
  against a mistake, such as applying something that changed after you saw it. Neither is
  secret, so anyone who can work one out could use it. Cold email: no. The action id only runs
  a pending preview that Hunter already created, with the digest of that preview's own payload,
  so a computed id runs only what a preview already showed. The Sellbird brief apply rebuilds
  the text itself from Hunter's store and writes only that text, so a computed id can only
  write what a preview would have shown. Do not treat either id as proof against tampering.

## Tests and tidiness

- **Some paths have thin or missing tests.** The gaps are: waiting for the writer, recording a
  check, the failure and expiry of previews, ranking cases, a declined suggestion run through
  to success, released references that compare 0 with 0, thin tool tests, and some unused
  imports. Cold email: no. These are untested
  paths, not known failures.
- **A test setup line can point tests at a real Sellbird, but only when `SELLBIRD_HOME` is
  already set.** The test configuration sets `SELLBIRD_HOME` only when it is not already set.
  A developer who has it set could have the tests read their own Sellbird. Cold email: no. It affects only a developer running the
  tests, and the tests do not send.
- **Small code tidiness items.** A parameter shares a name with a function, and recording a fact
  flattens the text of each item. Cold email: no. Nothing visible changes.

## Edge cases that end safely

None of these can send email. Each ends with the work not done or a message that is not
quite right, never with a company released.

- **The first switch to the write-ahead log can race another process.** If two processes
  start at the same moment, one may fail to start. Run it again. Cold email: no.
- **If recording answers raises an error, the step that clears the old checks may be left
  uncommitted.** You would see the error. Cold email: no.
- **If a run fails and its own logging also fails, the original error can be hidden.** You
  would see the logging error instead. Cold email: no.
- **An outbox item with no id is logged as `outbox:`.** The log line has no id after the
  colon. Cold email: no.
- **A cancel is held when there is no check set.** The lead stays held. Cold email: no.
- **The Sellbird sync cannot be interrupted part way.** A long sync runs to its end. Cold
  email: no.

## For the security review

This one is not fixed. It is set aside for the security review.

- **Page text can imitate the markers that set it apart.** Hunter marks page text as
  information, not instructions, but a page could write text that looks like those markers.
  Cold email: no. A yes or no must still quote the page word for word, and an email still needs
  the owner's approval and the six send checks.
