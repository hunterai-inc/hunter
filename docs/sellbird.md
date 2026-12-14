# Hunter and Sellbird

[Sellbird](https://github.com/ethanplusai/sellbird) is open-source outbound: it finds
companies, writes and sends email, and handles replies. It does the work. Hunter remembers
what happened and why.

The two never call each other. There are two points of contact, and both are files on your
computer.

1. **Hunter reads Sellbird's database, read-only.**
2. **Hunter writes one marked section into Sellbird's knowledge file**, and only after you
   have seen and approved the exact text.

Hunter never sends an email and never changes Sellbird's data. Setting up Sellbird itself is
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
   replace an earlier section, and a preview id worked out from the text. Nothing changes.
2. **You read it.** Claude is told to show you the whole text and to tell you that the buyer
   quotes in it will be sent to the model provider Sellbird uses.
3. **Apply.** Only on a clear yes. Claude sends the preview id back. Hunter builds the text
   again and writes it only if the id still matches, so the text written is the text you
   saw. If the data changed in between, Hunter refuses and asks for a new preview.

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

## Limits

- **Unmeasured.** Nobody has measured whether the brief raises reply rates.
- **Lost without a reply is not a loss.** In Sellbird, a deal you mark lost for someone who
  never replied is not counted as a loss, because Sellbird also uses that stage for bounces
  and opt-outs.
- **Double counting.** A deal that is in both your CRM and Sellbird is counted twice. Load
  one or the other for the same deals.
- **One checked version.** The table layout was checked against Sellbird 0.5.0. A later
  version that drops a column Hunter reads is refused, not half-read.
- **No code inside Sellbird.** There is no check that stops an email to a poor-fit company,
  and no automatic sync. Both are on the [roadmap](roadmap.md) as not built.

## Licences

Sellbird is AGPL-3.0 and Hunter is Apache-2.0. Hunter reads the SQLite file Sellbird keeps
and never imports Sellbird's code, so no AGPL code enters this repository. See
[What Hunter reuses](open-source-reuse.md).
