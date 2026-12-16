# Need ranking

Fit checks ask whether a company could buy what you sell. Need ranking asks a second question:
does the company's own website show signs that it has the problem you solve? Among the companies
that fit, Hunter puts first the ones with that evidence, and shows every quote behind it.

It is a ranking with its evidence on show. It does not say a company will buy, and it does not
claim to raise your reply rate. Hunter counts how each tier replies to your own emails, and shows
you.

## Need signals

After your fit checks are saved, Claude reads your own site and your description and drafts 3 to
8 need signals. Each is one thing a visitor could see on a company's own website.

| Field | What it is |
|---|---|
| Question | One question the site can answer, ending with ?, 10 to 150 characters |
| Observable | What text on the site counts, 10 to 200 characters |
| Polarity | `need` (a sign of the problem) or `met` (a sign they already have it handled) |
| Points | For `need`: 3 for direct evidence of the problem, 2 for a condition that makes it likely, 1 for weak context. A `met` signal has 0 |
| Why | Why it suggests the need, in your words, 10 to 200 characters |

A set has 3 to 8 signals and at least one `need` signal. Claude also proposes at least one `met`
signal. A signal must be something a website can show: not missed calls, revenue or staff counts.

For example, for an AI receptionist offered to dental practices:

- "leave a message" or "if we miss your call" on the site (need, 3 points);
- a job ad for a receptionist (need, 3 points);
- "call us to schedule", with no booking link (need, 2 points);
- opening hours that end by 5 pm, or closed at weekends (need, 2 points);
- "24/7 answering service" (met);
- "book online" (met).

You see the signals in a preview, each with what counts as evidence and why, and save them with a
yes. The preview always says the level (see below). No email waits for need evidence unless you
also choose a level; but a company whose site must be read again to answer them has its fit
checked again in full, and its email waits for that (see "How a company is read").

Saving the signals again keeps what each company was found to show for every signal whose
question, observable and polarity are unchanged, so changing only the points or the level reads
nothing again. A new or changed signal is not checked until Claude reads the company again, and
the preview names those signals.

## How a company is read

When Claude checks a company's fit, it answers the need signals from the same saved pages, in the
same step. For each signal it gives a quote and the page it is on, or says it was not seen.
Hunter keeps a quote only if it is on a saved page of that company's own site, word for word, and
is at most 400 characters. Otherwise the signal stays not checked, with the reason. A reading
records only the signals Claude names: the others keep their earlier finding. A signal named twice
in one reading is refused, and nothing in that reading is recorded.

| State | Meaning |
|---|---|
| Evidenced | A quote shows the sign |
| Met | A quote says they already handle it |
| Not found | Claude read the pages and did not see it. Hunter shows this as "not seen on N pages", never as "they don't have it". N counts pages shown in full; a page over 15,000 characters is shown cut, and Hunter says so ("nor in the first 15,000 characters of 1 longer page") |
| Not checked | No answer, the site could not be read, the quote did not check out or is no longer on the page, or the signal was added or changed later |

Companies checked before you saved the signals come back once, so Claude can answer the signals.
Hunter reuses pages it read in the last 30 days, so this usually reads nothing new. When it must
read the site again, the fit is checked again too, because the pages its answers came from were
replaced: the company's email waits until the fit answers are recorded. A company that does not
fit is not asked.

A finding counts only while its quote is still on its page as Hunter saved it last. When the page
changes, or its text is cleared after 90 days, the signal goes back to not checked ("its quote is
no longer on a saved page of the company's own site") and the company comes back to be read again.

If you reject a quote, that signal goes back to not checked, and those words stay rejected for that
company on every page. A different quote, even on the same page, can still be recorded. Rejecting a
"need may already be met" quote never by itself lets email go: the company is Not checked enough,
and comes back to be read, until Claude reads it again for that signal and Hunter keeps the answer.
At `some` or `strong` its email waits until then. If you
confirm a quote, it is shown first whenever a reading sees the signal. A confirmed "need may already
be met" also stands when a later reading misses it, so it keeps the company held at `some` or
`strong`; a confirmed sign of need never outweighs a later reading. Either way a confirmed quote
counts only while it is on its page, and only while its signal asks the same question with the same
polarity: saving signals that change either sets aside every finding for that signal, confirmed
ones too, and the preview says so. Changing only the observable or the points keeps them. When a
confirmed quote is shown instead of the one Claude just gave, the result says so and returns
Claude's quote as `not_used`.

## Tiers

| Tier | When |
|---|---|
| Strong need evidence | Two or more signs seen, with different quotes, one of them worth 3 points |
| Some need evidence | At least one sign seen |
| No need evidence found | Nothing seen, with at least half the signals checked, at least one of them a sign of need |
| Not checked enough | Fewer than half the signals checked |
| Need may already be met | A `met` sign was seen. This comes first, whatever else was seen |

Leads are listed with the companies that fit first. Within each fit group the order is Strong, Some,
No need evidence found, Not checked enough, then Need may already be met. Then come the companies
with more signs seen, then those with more points. The number of signs counts before points, so
generous points cannot lift a company above one with more quotes. Signs backed by the same quote
(or quotes that share their words) count once. "Need may already be met" goes
last within its fit group. With the default level (`any`) its email is not held: a company with an
answering service may still switch.

## Choosing who gets email

By default need evidence only changes the order. When you save the signals you can choose a level:

| Level | Email goes to |
|---|---|
| `any` (the default) | Every company that fits. Need evidence holds nothing |
| `some` | Companies with Some or Strong need evidence |
| `strong` | Companies with Strong need evidence |

With `some` or `strong`, email to a company below the level waits, with the reason "Need evidence
below the level you chose" and its label. That includes a company whose need may already be met.
Saving new signals at that level holds email to every company not yet checked against them. A
company you released keeps getting email.

Saving the signals again without a level keeps the level you chose. When a save lowers it, the
preview says so; when it removes it (back to `any`), the preview says how many companies that fit
are waiting only for need evidence, and their email will go.

## In the emails

Claude may quote the evidence in a draft, for example: your site says "if we miss your call,
please leave a message". A sign that was not seen is never mentioned. A "met" quote is shown to
Claude only as a reason for care.

## Results

Once replies come in, `hunter_leads` shows interested-reply rates by tier, and for each signal
where it was seen against where it was not. "Not seen" holds only companies whose pages were read
for that signal without showing it; companies never checked against it are on neither side, and
are counted beside the comparison as "not checked". It counts companies, not people, because a tier
belongs to a company and colleagues at one company are not separate tries. A company is yes as soon
as anyone emailed there replied and the reply was sorted interested. It is no only when everyone
emailed there has a decided answer and none is yes; while anyone there is still open, the company
is left out. A person's answer is no when their reply is sorted not now or no, when they opt out, or
14 days after the last email with no answer. People who are not linked to a company are left out.
Each comparison has the usual label (strong, preliminary, no clear difference or insufficient
data), and a side under five companies gets no rate. Tiers are today's, not those at the time of sending. A difference in reply rates is
not a cause.

## What it does not do yet

- It reads only the company's own website. Job boards, map opening hours and structured data on
  pages are not read yet.
- It does not read reviews. Yelp's and Google's terms do not allow storing review text this way.
- It does not learn point values from your replies. Your points order the leads; the results by
  signal sit beside them.
- It does not test need ranking against fit alone. You see how each tier replies, not whether the
  ranking itself helped.
