# Known issues

These are problems Hunter has and has not fixed. Each line says what you would see and
whether it could make cold email go out when it should not. For every item here the answer is
no. A problem that could do that is fixed, not listed.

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

- **When two different deal exports are imported, "rows skipped on import" counts only the
  later file's skipped rows.** The number in the report's data gaps can be too low. Cold
  email: no. The number is only shown.

## Sellbird

- **`sellbird connect` asks for a yes at its own prompt.** Hunter has no flag to answer it in
  advance, so you or Claude answer it when it runs. Cold email: no. It happens during setup,
  before any company is checked.

## Politeness when reading websites

- **Hunter does not obey a robots.txt `Crawl-delay`.** It leaves one second between its own
  requests to a site, which can be shorter than a delay the site asks for. Cold email: no.

## The benchmark

- **The check benchmark (`bench/checks`) scores a quote as matching when it overlaps the true
  quote in either direction.** A quote that is much longer or shorter than the true one can
  still score as right, so the measured numbers can read a little high. Cold email: no. That
  benchmark grades the same prompt the connector uses to answer checks, and it never decides a
  send.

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
  to success, released references that compare 0 with 0, thin tool tests, the paused and
  budget paths of checking, and some unused imports. Cold email: no. These are untested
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
  Cold email: no. A yes or no must still quote the page word for word, and Hunter never sends
  email itself.
