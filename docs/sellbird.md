# Hunter and Sellbird

[Sellbird](https://github.com/ethanplusai/sellbird) is open-source outbound: it finds
companies, writes and sends email, and handles replies. It does the work. Hunter remembers
what happened and why.

Without the connector, the two never call each other. There are two points of contact, and
both are files on your computer.

1. **Hunter reads Sellbird's database, read-only.**
2. **Hunter writes one marked section into Sellbird's knowledge file**, and only after you
   have seen and approved the exact text.

Hunter never sends an email and, without the connector, never changes Sellbird's data. With
[the hunt](#the-hunt), Hunter's connector runs inside Sellbird. Sellbird calls it on each
heartbeat and before each cold email. The connector keeps what it learns in Hunter's own
folder. When it asks Claude, it goes through Sellbird's own runtime, and Sellbird records that
usage in its own database, as it does for its own calls. Before a cold email, the connector
gives Sellbird an answer, hold or cancel, and Sellbird acts on it. Setting up Sellbird itself is
a technical job; see its own documentation.

## The loop

1. Sellbird emails people. Some reply, some book meetings, and you mark deals won or lost.
2. Hunter reads those results, together with your CRM and calls, and counts what separates
   the people who reply and buy from the people who do not.
3. Hunter drafts a short brief: the strong patterns, and what buyers said in their own
   words. You read it. If you approve it, Hunter writes it into the knowledge file every
   Sellbird agent reads.

The brief changes what Sellbird says, not who it emails. Whether it improves reply rates has
not been measured. A fair check is to compare the reply rate before and after.

## Reading Sellbird's results

Say "Connect Hunter to Sellbird". Claude calls `hunter_connect_sellbird`.

**Finding the folder.** Hunter looks for the folder that holds `data/sellbird.db`: the path
you give, else the `SELLBIRD_HOME` environment variable, else the per-user default for your
system.

| | Default folder |
|---|---|
| macOS | `~/Library/Application Support/sellbird` |
| Windows | `%APPDATA%\sellbird` |
| Linux | `~/.local/share/sellbird` (or `$XDG_DATA_HOME/sellbird`) |

If Sellbird runs from a checkout, tell Claude where that folder is.

**Reading without touching.** Hunter copies the database file to a temporary folder and
opens the copy read-only. Sellbird's own folder is left exactly as it was, with no helper
files added. A test checks this.

**Checking the layout.** Before importing, Hunter checks that the four tables it reads
(`companies`, `prospects`, `conversations`, `observations`) have the columns it needs. If
one is missing, it stops, names the version it was checked against (0.5.0) and imports
nothing.

### How Sellbird's records map

| In Sellbird | In Hunter |
|---|---|
| A company | An account, with its name, domain, industry, size and location |
| A signal observed for a company | A yes or no property on the account, such as `signal_hiring_role`. The latest observation wins |
| A person with an email address | A contact |
| A person who was contacted | A deal, one per person, named "person at company" |
| A reply thread with at least one message from the prospect | A conversation linked to that deal, with lines marked `Buyer:` and `Rep:` |

The rules for a person:

- **Contacted.** Their status is one of contacted, replied, interested, accepted_offer,
  meeting, not_interested, opted_out or lost, or their stage is past `new`. Anyone else is
  not a deal. A bounced address is never a deal.
- **Replied** is yes when their status says they answered, their stage has moved on, or a
  thread holds a message from them. An opt-out is never a reply.
- **Meeting** is recorded only for people who replied: yes when the stage is meeting booked,
  proposal or won, or the status is meeting.
- **Outcome.** Won when the stage is won. Lost when the stage is lost and they had replied.
  Open when they replied and nothing is decided. A person who never replied has no sales
  outcome.

Each deal also carries the stage, the deal value, the lead source, and the person's
seniority and department, so you can group by them.

### Running it again

The sync is safe to repeat, and repeating it is how new replies get in.

- An address that bounces after an earlier sync stops being a deal.
- Someone who replied and later opted out is no longer counted for meetings.
- A thread with a new message from the buyer becomes unread again, so Claude reads it again.

### Asking outbound questions

| Question | What Claude calls |
|---|---|
| Who replies? | `hunter_find_patterns` with goal `replied` |
| Who books a meeting? | the same with goal `meeting` |
| Who buys? | the same with goal `won` |

Two things to keep in mind. Someone emailed recently counts as "did not reply" until they
answer. And Sellbird cannot see a deal close, so someone has to mark won and lost in
Sellbird before Hunter can count them.

## The brief

Say "Give Sellbird what Hunter learned". Claude calls `hunter_sellbird_brief`.

### What is in it

The brief is built by code, not written by a model. It holds:

- for each goal (who buys, who books a meeting, who replies), up to six patterns labelled
  **strong**, each as counts with both denominators;
- for buying reasons, objections, pains and competitors, up to five values that came up in
  at least two deals, each with how many won and lost deals it appeared in and one buyer
  quote, cut to 240 characters.

It opens with a fixed note that tells Sellbird's agents the counts are real, that a pattern
is not a proven cause, and never to repeat one buyer's words to another buyer as a
quotation.

If there is no strong pattern and nothing buyers said in two or more deals, the brief is
empty and Hunter says so. Nothing is written.

### Preview, approve, apply

1. **Preview.** Hunter returns the exact text, the file it would change, whether it would
   replace an earlier section, and a preview id worked out from the text and from Sellbird's
   knowledge file as it is now. Nothing changes.
2. **You read it.** Claude is told to show you the whole text and to tell you that the buyer
   quotes in it will be sent to the model provider Sellbird uses.
3. **Apply.** Only on a clear yes. Claude sends the preview id back. Hunter builds the text
   again and writes it only if the id still matches, so the text written is the text you
   saw. The id covers both the text and the knowledge file as it was when previewed. If
   either changed in between, Hunter refuses and asks for a new preview.

When it applies, Hunter:

- saves a copy of the file as it was, in its own folder, under
  `sellbird-backups/product_knowledge-001.md`, `-002.md` and so on;
- puts the section between two markers, `<!-- hunter:start -->` and `<!-- hunter:end -->`,
  replacing an earlier section or adding it at the end of the file;
- logs the event with the file, the preview id and the backup path.

**Remove.** "Take Hunter's section out of Sellbird" removes everything between the markers
and leaves the rest of the file.

### What Hunter will not do to that file

- It never creates it. If Sellbird has not been taught your product yet, there is no
  `skills/product_knowledge.md`, and Hunter says to do that step in Sellbird first.
- It never guesses at a damaged section. If the two markers do not match up, Hunter stops
  and asks you to fix the file by hand.
- It never lets imported text close the section early. Comment markers are stripped from
  every line of the brief.
- It writes nothing else outside its own folder. This file is the only one.

Retraining Sellbird on a website rewrites the knowledge file and removes Hunter's section.
Apply the brief again afterwards.

## The hunt

With Hunter's connector installed, Sellbird runs Hunter inside it.

1. **You choose the checks.** Three to eight questions a company's own website can answer, such
   as "Is booking done by phone only, with no online booking?". Each is a must-have or a
   nice-to-have.
2. **Each heartbeat, Hunter checks up to five new companies.** It reads the home page and up
   to five pages that look like booking, contact, team, hours, services or prices, and asks
   Claude through Sellbird's own runtime. Every yes or no must quote one of those pages word for
   word; otherwise the answer is unclear.
3. **Before every cold email, Sellbird asks Hunter.** A company that meets every must-have goes on
   to Sellbird's normal approval, or straight out if Sellbird is on autopilot. A company you
   cancelled in Hunter is cancelled. Any other waits in Sellbird's Outbox with the reason, such as "Doesn't fit: Does the practice
   have more than one dentist?". You release or cancel it.
4. **Replies are counted against the checks.** Hunter compares reply rates and suggests changes,
   which you accept or decline.

Saving new checks pauses cold email until every company has been checked again. Accepting a
suggestion to drop a check or make it a nice-to-have keeps each company's last reading, so no
company waits because of the change. A company already waiting for a recheck, or never
checked, still waits. A lead you released keeps getting cold email. Replies to people who
wrote back are never held.

A company's email goes only when Hunter checked that company's own website. These always wait:

- a person with no company in Sellbird;
- a company with no website, or only a page on a shared host such as sites.google.com,
  facebook.com, instagram.com, linktr.ee or yelp.com;
- a company Hunter matched to another one with the same name, when the website Hunter checked
  is the other company's.

Releasing does not change this. If Sellbird changes a company's website, Hunter checks the
new one, and the company's email waits until then. A lead you released keeps getting cold email.

### Who sends, and who approves

Hunter itself never sends anything and never writes to a CRM. Sellbird sends the email.

- Sellbird asks for your approval before each email by default.
- If you turn on autopilot (approval off), cold email to companies that pass Hunter's checks
  goes without asking.
- The send rule can only stop or delay a cold email, never send one.

### How a website is read

- Up to six pages, one request a second, a 10 second limit on each whole request, and 2 MB a
  page. Web pages only.
- Hunter obeys robots.txt for every site it reads, including a site a redirect leads to. If
  robots.txt cannot be loaded (a server error, a network error or a timeout), the site is not
  read. If it is missing (a 4xx answer), there are no rules.
- Hunter follows redirects itself, at most three, and only within the company's site: its
  domain or its subdomains, never its parent. A home page that sends visitors to another site is not read.
- The request names Hunter and its repository, never you.

### How a heartbeat goes

- Up to five new companies a heartbeat. New companies stop starting after 40 seconds, and the
  whole step stops at 100 seconds.
- Only the first company of a heartbeat gets the full 100 seconds. If it is still running at
  100 seconds it is recorded as unclear, with the reason "Hunter could not finish checking this
  company in time", and waits for your recheck. A later company that is still running at 100
  seconds gets no reading and is first in line on the next heartbeat.
- If one company goes wrong, its answers are recorded as unclear: "Hunter could not check this
  company (<error type>)". It waits for your recheck, and the others are still checked. An
  error inside one company's check, including a timeout inside it, affects that company only.
- If Hunter cannot bring Sellbird's results in, it logs that and goes on with what it already
  has.
- If Claude does not reply, checking pauses and says so in `hunter_leads`.

### When something is wrong

- If the send rule itself fails, Sellbird holds the email.
- On a Sellbird version Hunter was not tested against (anything but 0.5.0), every cold email is
  held. Replies still go.

## Limits

- **Unmeasured.** Nobody has measured whether the brief raises reply rates.
- **Lost without a reply is not a loss.** In Sellbird, a deal you mark lost for someone who
  never replied is not counted as a loss, because Sellbird also uses that stage for bounces
  and opt-outs.
- **Double counting.** A deal that is in both your CRM and Sellbird is counted twice. Load
  one or the other for the same deals.
- **One checked version.** The table layout was checked against Sellbird 0.5.0. A later
  version that drops a column Hunter reads is refused, not half-read.
- **Brief and sync.** The brief is still applied only when you say so. Hunter's own heartbeat
  step brings Sellbird's results in for the hunt; see [The hunt](#the-hunt).

## Licences

Sellbird is AGPL-3.0 and Hunter is Apache-2.0. Hunter reads the SQLite file Sellbird keeps
and never imports Sellbird's code, so no AGPL code enters this repository. See
[What Hunter reuses](open-source-reuse.md).

The connector, `hunter-sellbird`, is Apache-2.0 and runs inside Sellbird's process. Apache-2.0 code may be combined with AGPL-3.0 code; anyone distributing the two together does so under the AGPL. This is the project's reading, not legal advice, and it will be checked with a lawyer before the first release that includes the connector.
