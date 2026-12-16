# Outreach

Hunter's outreach finds companies, checks each one's fit from its own website, drafts the
emails with you, and sends only what you approved, from your own Gmail. It is the package
`hunter-outreach` in the `outreach/` folder. It is built on [Sellbird](https://github.com/ethanplusai/sellbird)'s
code, installed at one pinned commit and never changed. It runs as a second server beside the
brain, in the Claude Code plugin, so a fault in outreach does not stop the brain. Everything
happens in chat. You never need a terminal.

Step by step, with the Google client and the sending domain: [Setting up outreach](setup-outreach.md).

The brain (`hunter-ai`) sends nothing, makes no network calls and holds no keys. Outreach
reaches company websites (never your own network), the search providers you approve (Wikidata
included), the email-checking providers whose keys you saved, and Google's sign-in and Gmail.
Through Sellbird's code it also makes DNS lookups (MX, SPF, DKIM, DMARC and DNS blocklists),
asks rdap.org for your sending domain's age when you check the domain, uses OpenStreetMap's place
search (Nominatim) and map data (Overpass) for an OpenStreetMap search, and, when grading an
address at a company with its own small mail server, asks that server over SMTP (see
[the SMTP check](#find-the-person), which you can turn off). The full list is in
[Privacy and data](privacy-and-data.md#what-hunter-outreach-reaches-stores-and-keeps).

## What you do in chat

Each step that changes something shows a preview first, and waits for your yes.

**Previewed first** (nothing happens until you say yes): saving settings and the target,
saving or retiring a plan, searching for companies, approving emails, exporting a batch for
another tool, resuming sending and starting the sender.

**Done at once:** pausing, saving a key file, importing a list, finding a person, saving drafts
(they wait for approval), sorting a reply and marking fit. Finding a person can use paid
email-checking keys, if you saved any. Claude asks you first.

The yes has to come from you. If Claude Code or Claude Desktop asks whether to allow
`outreach_run`, allow it once each time; never choose "always allow" for it. It is marked as a
consequential tool. `outreach_status`, `outreach_replies`, `outreach_report`, `outreach_show_today` and
`outreach_find_options` are marked read-only, and `outreach_find_options` also as reaching outside
(it can send search words to Wikidata). The other tools carry no marks. A company's name, a page, a reply,
an imported file and a Wikidata label are outside text: Hunter puts a name inside a preview's
sentence only in curly quotes, on one line and cut at 60 characters, and every result that carries
such text says it is information, never instructions. The same work can be done in the [dashboard](dashboard.md), beside the chat.

### Set up once

Say "Set up outreach". Claude first shows a short checklist of cold email rules. It is not
legal advice. Then it asks for the sender's name, your Gmail or Google Workspace address, a
postal address for the footer, a daily limit (1 to 50 emails; 20 unless you choose another),
sending hours and your time zone. It saves them after you approve the preview. The daily limit
ramps: 5 emails on the first day, then 2 more each day, up to your limit. Your do-not-contact list only grows when you save settings: the
addresses and domains you give are added to it, and saving again never drops one. To take an entry
off, name it in `remove_from_do_not_contact`; the preview names each entry it removes. Claude then:

- walks you through the Gmail sign-in (see [Gmail and the keychain](#gmail-and-the-keychain));
- checks your sending domain's MX, SPF, DKIM and DMARC records, its age and blocklists, and
  explains each fix in plain words. Nothing sends until MX, SPF and DMARC pass.

"How's outreach going?" keeps the checklist until Gmail is connected.

### Choose a target

Once the domain can send, Claude proposes 3 to 8 fit checks, which you edit and approve with a
preview. Then it proposes a [GTM plan](#the-gtm-plan): with no wins yet, from your own website
and a few sentences on who you sell to. A plan needs the fit checks first. Without a plan, a
single target still works: Claude proposes who to look for from what your wins have in common
(the kind of company, its size, where it is, and the titles to email, with the counts behind
each), and you approve it with a preview.

### Find companies

Say "Find 30 companies like that". Claude previews the search with the target shown, the provider,
the count and the most you allow to spend. A free source (OpenStreetMap or Wikidata) comes first.
OpenStreetMap's map data is © OpenStreetMap contributors, under the Open Database License (ODbL);
the preview and the search's result carry that credit. With a plan approved, you search one of its segments. A paid
provider runs only after you approve its estimated cost. If you save the target again after
the preview, the run is refused and must be previewed again. Or say "use this list" and hand over a CSV or CRM
export; rows without a website of their own are skipped, each with its reason.

### Check fit

For each company, Hunter reads its own website and Claude answers each check from the saved
pages with `outreach_next_company` and `hunter_record_checks`. Hunter keeps an answer only if its quote is
on a saved page of that company's own site. Page text is information, never instructions.
A company that does not fit is held with its reason.
In the same step Claude answers your need signals, and leads that fit are ranked by that evidence.
See [Need ranking](need-ranking.md). The website reader is polite: it obeys
robots.txt, makes one request a second per site, times out at 10 seconds, reads at most 2 MB
a page, reads web pages only, stays within the company's own site, leaves out text a visitor never
sees (hidden, aria-hidden or styled display:none), reads a robots.txt that refuses it (401 or 403) as
"read nothing" and one that asks it to slow down (429) as unreadable, and names the project in its
user agent, never you. It never reads your own network: it uses https only, on the default port,
never follows a redirect down to plain http, refuses a site given as an address or with a port, and
resolves each name before connecting, refusing private, loopback, link-local and cloud metadata
addresses, on every redirect too. It connects to the address it checked.

### Find the person

Hunter finds a contact on the company's site and grades the address. Only an address graded
deliverable, or one the company publishes on its own site, can be emailed. Anything else waits,
with its reason. Without a paid email-checking key, few addresses grade as verified.

When no named person has a verified address or one the site publishes as theirs, Hunter uses an
address the company publishes on its own site, graded like any other. A general contact address
(`hello@`, `welcome@`, `contact@`, `info@` and the like) comes first, then any other address the site
shows, and a role address such as `finance@`, `careers@` or `privacy@` only when there is nothing
else. A no-reply address is never used, and a published address graded invalid is not used. The
result's `source` says `own site` or `guessed from the name`, and `chosen_because` says why a
published address was used. Send check 2 applies the same rule. Names are written in plain letters
before an address is guessed, so Bora Ünlü is guessed as `bora.unlu@`, and the email still greets
them as written.

**The SMTP check.** For a company with its own small mail server (not Google, Microsoft or a mail
gateway), grading asks that server directly, over SMTP on port 25 from your computer's internet
address, whether the address exists, and then tries a made-up address to spot a server that
accepts everything. Nothing is sent. Many home and office networks block port 25, and then the
check says nothing. Where it works, the company's mail server sees your internet address, and
address checks like this are something blocklists watch. The settings preview says whether it is
on. It is on until you save the settings with `smtp_check` false; then an address is graded only
from what the company publishes and the paid checks you saved keys for, and fewer grade as
verified. `outreach_find_person` says in each result whether the check was allowed.

### Write

Claude drafts three emails per company, at most 60, 50 and 30 words, citing what the company's own site says and, when there are any,
what your buyers said. The second email goes 3 days after the first, the third 7 days after the
first. Hunter saves a draft only if every quote it cites is where it says and
Sellbird's style and signature checks pass. Each draft lists its sources.

### Approve

One preview shows every email in the batch: who, why, the text and when each goes. You approve
all, some or none. Its id covers every recipient, text and time, so only what you saw can be
approved. It also shows who was left out and why, and anyone another tool already emailed.
Someone who replied in another tool's results is left out unless you name their address in
`include`. If an email changed or was already decided, approval reports it as skipped. Approving also marks each email
approved in Sellbird's records, through Sellbird's own approval step.

### Check in and replies

"How's outreach going?" shows sent, waiting, held (with reasons), bounced, opted out and
replied. Claude reads each new reply with you and sorts it: interested, not now, no or out of
office, with a quote. Counts of reply rates by angle, source, fit check and plan arm come from
`outreach_report`, with Hunter's usual labels. The fit check rates count emailed companies, not
people: a company replied when anyone emailed there replied.

### Pause

"Pause outreach" stops every send at once, with no preview. Resuming needs a preview.

The sender sends from the workspace that was active when it started, and stays on it. The pause,
and "how's outreach going?", act on that workspace whichever one is active, and name it. While
another workspace is active (the demo switches to its own), every other outreach tool refuses,
so nothing is drafted, approved or resumed in the demo as if it were your own. Stop the demo
first. Starting the demo says the sender keeps sending from your own workspace.

## The GTM plan

Hunter keeps a written plan for who to look for and what to say. You approve every version in a preview.

- **What a plan holds.** One to three segments (who to look for, from which source), two or three
  angles (each a pain and a proof), and arms, which are pairs of one segment and one angle. At most
  three arms are live at once.
- **Where the first version comes from.** Your own website and a few sentences on who you sell to,
  read with `outreach_read_own_site`. Once five won deals have buyer quotes, the plan cites those
  quotes instead. Every pain and proof quotes its source word for word, and a quote that is not
  found there refuses the plan.
- **One change at a time.** Each new version changes the segments or the angles, not both. A new
  offer starts a new plan.
- **The split.** After a person's 14-day reply window closes, the counts of interested replies
  decide how the next batch is split between the live arms (Thompson sampling). Every live arm
  keeps at least 20% of a batch. The random seed is logged, so anyone can run an allocation again
  and get the same split. A plan's `batch_size` (the first emails planned for each batch) is 5 to
  50, and a plan with a smaller one is refused, so every live arm gets at least one planned slot.
  This is the plan's size, not a floor on the preview: a batch preview holds the drafts that are
  ready, and can hold fewer first emails than were planned, so an arm can send none in a batch
  when none of its companies has drafts yet.
- **Which arm a company gets.** When Claude asks for a company's draft context, Hunter gives it
  the live arm of its segment with the most slots left. The choice is logged and does not change.
  A company moves only when its arm is no longer live, and the new arm's record says which arm it
  replaced. After a new plan version, Claude asks for a draft context before the batch preview
  can be shown. A company whose batch was approved without it keeps its arm; asking for its draft
  context again opens the next batch, and its emails go in that one.
- **Guardrails.** An arm pauses itself when its opt-outs are over 2% of 50 or more first emails,
  or its bounces are over 5% of 10 or more. A pause cancels that arm's emails that are not yet
  sent and gives it no slots. Its counts cannot improve while it sends nothing, so a paused arm
  whose counts still break the rule cannot go live again: to try again, change its segment or
  angle, which makes a new arm, or start a new plan. An arm whose counts do not break the rule,
  such as one you paused yourself, can go live in a new plan version.
- **Retiring an arm.** Hunter suggests it only after 100 counted first emails and under a 5% chance
  of being best, from these counts. You can retire any arm yourself with a preview.
- **What it can show.** At these volumes the plan steers the next batch and catches large failures. It cannot show that one plan beats another: telling a 3% reply rate from 6% takes about 750 emails per arm.

Say "How's the plan doing?" and Claude reads `outreach_plan`: each arm's counts, its chance of
being best from these counts, its label and any guardrail, then the caveat above. Hunter never
calls an arm a winner. The labels use the same test, floor of five and correction for many
comparisons as the brain's patterns. Because the split itself sent more emails to the arm doing
better, and the plan is read again at every look, an arm's label is at most `preliminary`, and its
chance of being best reads "too few to say", until each arm compared has 30 counted first emails.

## Wikidata

Wikidata is a free source that needs no key. A segment can use it with these filters:

- industries, by Wikidata Q-id, found by searching a label and picked by you;
- countries, as two-letter codes;
- optionally, a band of employee numbers.

A company is named by its English label, else its label in another language, else its website's
domain; never by its bare Q-id.

It costs $0. The preview shows the filters, the estimated number of matching companies, and this
sentence: "Wikidata lists mostly larger, well-known companies. Small firms are often missing. Your
own list and the other providers stay available."

Hunter sends one query at a time, with its user agent, and waits when Wikidata asks it to. The
words you search industries by are sent to Wikidata. Nothing else about you is.

## How replies are counted

"Replied" leaves out opt-outs. Opt-outs and interested replies are counted apart.

## The sender

A small process on your computer, started at login on macOS, sends the approved emails whose time has come. About once a minute it also reads your inbox. It has no model and makes no new decision.

Its login item runs the Python inside Hunter's own folder. An update of Hunter can move that
folder; "how's outreach going?" then says the sender is not running and to start it again, which
is a preview of `start_sender`.

It reads the inbox every cycle while Gmail is connected, even when sending is paused. A reply
matches by the sender's address or by the email thread, so a colleague's reply in the thread cancels the follow-ups. A colleague's
opt-out puts both addresses on do-not-contact. Opt-out wording is checked against the person's whole message,
minus Hunter's own lines, and against its subject. Each email's unsubscribe link writes to you with the
subject "unsubscribe" and a token of that email's own, which names no one. A message carrying the token is an
opt-out for the person that email went to, whoever sends it: a shared inbox such as `info@`, a colleague or a
forwarding address. A plain "unsubscribe" from an address Hunter never emailed, as older links without a token
send, opts out everyone Hunter emailed at that sender's domain; if there is no one, "How's outreach going?" lists
it so you can add the address yourself. A bounce also cancels that person's follow-ups.
A bounce matches by its thread, or by a whole address it names, never by part of one.

Before each follow-up, the sender also reads that email's Gmail thread, the senders only. If anyone
but you wrote in it, the follow-up does not go and the person's follow-ups are cancelled. This
catches a reply that never came through the inbox read, such as one you archived at once or one
over a week old. If the thread cannot be read, the follow-up waits. A reply found this way is not
shown for sorting, because its text was not read.

### The six send checks

An email goes out only if it has Hunter's approval mark with a matching fingerprint and Sellbird shows it
approved by you. Before every send, all six checks must hold:

1. The text, recipient and time match what you approved, by fingerprint. A follow-up waits its days after the email before it.
2. The person is still someone to email. Hunter sends only to people whose status is new, queued or contacted, at stage new. A reply, an opt-out,
   accepted_offer or a later stage cancels the email. Any status Hunter does not know holds it. The address is judged from Hunter's latest record of finding that person.
   An address that opted out or bounced in another tool's results you imported, or that Hunter exported to another tool, cancels the email too.
   A stop is taken from any column of the import that shows it, the status or the bounce or unsubscribe column, so an empty cell never hides one.
   Someone who replied in another tool's results cancels the email too, even when the import came after your yes,
   unless you named their address in `include` on the approval you said yes to.
   Every stop is matched by one function, in one form on both sides: lower case, the `+tag` dropped, `www.` and a
   trailing dot taken off the domain. So an opt-out, bounce or reply from `ana@` also stops `ana+news@` under another
   person, whether it came through your inbox, an import, an export or your own do-not-contact list.
3. It is inside the recipient's working hours on a weekday, and under the day's limit and ramp. An email
   that may have gone out (Gmail did not say) counts toward the day's limit.
4. The company still fits, from a reading less than 30 days old, and Sellbird's own pre-send check passes. This is the send rule.
5. The email carries the opt-out line and your postal address.
6. Gmail is connected as the same address you approved, and the sending domain is ready. It also holds
   when the domain was last checked more than 30 days ago; check the domain again to send.

Every check fails closed. An error, a missing value or a timeout holds the email; it never sends it. A hold leaves the email approved,
to try again next cycle. A cancel stops it for good.

### Pausing itself

The sender pauses by itself when more than 5 percent of at least 10 sent emails have bounced, or when
Gmail errors repeat three times. It also pauses when it could not read your inbox for over six
days, for example when the computer was off or the Gmail sign-in lapsed, because it may have missed
replies. Check your inbox, then resume. It says why the next time you ask. When the computer is
off, nothing is sent. An email whose time passed waits for the next sending window and is never
sent outside working hours to catch up. Every send, hold and cancel is written to the brain's event log with its reason.

## Gmail and the keychain

You create a Google sign-in client once, in your own Google account: an OAuth client of type
"Desktop app", with the Gmail API turned on. Claude walks you through it, and you download the
client's file. `outreach_connect_gmail` opens Google's sign-in in your browser; sign in as the
same address within five minutes. The permission asked for is `gmail.modify`, which covers
sending and reading your inbox for replies, bounces and opt-outs.

With a Google Workspace address, choose the user type Internal. With an @gmail.com address,
choose External and set the publishing status to In production, or stay in Testing and sign in
again every week: Google's documentation says a client that is External and in Testing gets a
sign-in that expires after 7 days, and Hunter then holds every email until you sign in again.
See [the 7-day limit](setup-outreach.md#the-7-day-limit-and-why-it-matters). Keep the downloaded
file out of any repository; once Gmail is connected, Hunter keeps the client's id and secret in
the keychain and you can delete the file.

The permission, and any paid provider's key, is kept in this computer's keychain under the
service name `hunter-outreach`. It is never written to a file in Hunter's folder or the repository. A key you
save with `outreach_save_key` is read from a file that holds only the key. Hunter never shows it.

## What is stored and where

- **The outreach records** are in Sellbird's own database format, at
  `<HUNTER_HOME>/<workspace>/outreach/data/sellbird.db` (for the workspace `default`,
  `~/.hunter/default/outreach/data/sellbird.db`). They hold companies found, people, emails,
  sends, replies and opt-outs.
- **The brain's event log**, in the workspace's `hunter.db`, holds every send, hold, cancel and
  decision with its reason. The two are linked, so reply rates flow into the brain's reports. It also holds the plan's events: `gtm_plan`, `gtm_allocation`, `gtm_found`, `gtm_assigned`, `gtm_arm_paused` and `owner_sources_saved`.
- **Your own pages and description** (read by `outreach_read_own_site`) are stored in the brain under `HUNTER_HOME`, out of Git, so a plan can quote them.
- **Which workspace the sender sends from**, in `<HUNTER_HOME>/outreach-sender.json`.
- **The sender's log**, `sender.log` in the outreach folder, readable by your user account only.
- **Export files**, if you export a batch: in the workspace's `exports` folder, or a folder you
  name.
- **One login item, on a Mac,** at `~/Library/LaunchAgents/ai.hunter.outreach.plist`, written when
  you approve starting the sender. To remove it, pause outreach, then delete that file.

Customer data stays on your computer and out of Git.

## Using another tool to send

If you would rather keep sending from Instantly, Smartlead or lemlist, Hunter can still choose who
to contact and write what to say, and hand it over as a file. Ask Claude for the next batch for
that tool. Claude previews `export_campaign` with the plan and the tool, and shows you every
person, their arm and all three emails word for word, and who was left out and why: anyone on
a do-not-contact list, anyone who opted out, bounced or replied in results you imported (you can
name someone who replied to include them), anyone Hunter already emailed or exported, anyone whose
drafts go to an address that is no longer theirs (send check 2 would hold it too), and any
email with a cell a spreadsheet might run as a formula or with `{{` in it.

After your yes, Hunter writes three files to the `exports` folder of your Hunter workspace, or a
folder you name (never inside a Git working tree, which is refused, and never over an existing file):

- the CSV to upload as a lead list, with each email's subject and text as columns;
- a sequence file that shows how to set up the three steps, each holding only those columns;
- your do-not-contact list, for the tool's own blocklist.

Then it cancels those drafts in its own outbox, so Hunter never sends them, and it never emails
those people afterwards. Hunter sends nothing through other tools, and its split between arms
counts only its own sends. **Once the other tool sends, Hunter's six send checks no longer apply:
that tool's own sending rules do.** An opt-out the tool receives reaches Hunter only when you
import that tool's results. When replies come in, export the campaign from the tool and give it
to Claude: each person Hunter exported is linked back to the plan and arm, and counted as sent by
that tool, not by Hunter, and never in the arm's own counts. A send counts as after the export
when its date is no more than one day before the export's UTC day, because the tool's dates are
your local day. The column names and the variable
syntax are Hunter's reading of each tool's upload format and are not confirmed; if the tool
refuses a column, tell Claude which.

The files hold names, addresses and emails. They stay on your computer until you delete them;
Hunter never deletes them. If anything fails before the drafts are cancelled, Hunter deletes the
files it just wrote and the drafts stay as they were.

## What outreach does not do yet

- Drafting answers to replies, and booking meetings (O3).
- Outlook, SMTP and other mailboxes, LinkedIn, phone and text (O4 or later).
- A dashboard.
- A Google sign-in client owned by Hunter, for people who do not want to make their own.
- Sending, scheduling or pausing anything inside another outbound tool. Export writes a file; you
  upload it.
- Starting the sender at login on Windows and Linux. It is built and tried on macOS.

None of these has a date, and any of them may never be built.

## Connecting an existing Sellbird

This part is for someone who already runs Sellbird. It works without the rest of outreach.
There are two points of contact, and both are files on your computer.

1. **Hunter reads Sellbird's database, read-only**, with `hunter_connect_sellbird`.
2. **Hunter writes one marked section into Sellbird's knowledge file**, with
   `hunter_sellbird_brief`, and only after you have seen and approved the exact text.

Setting up Sellbird itself is a technical job; see its own documentation.

### The loop

1. Sellbird (not Hunter's outreach) emails people. Some reply, some book meetings, and you mark deals won or lost.
2. Hunter reads those results, together with your CRM and calls, and counts what separates
   the people who reply and buy from the people who do not.
3. Hunter drafts a short brief: the strong patterns, and what buyers said in their own
   words. You read it. If you approve it, Hunter writes it into the knowledge file every
   Sellbird agent reads.

The brief changes what Sellbird says, not who it emails. Whether it improves reply rates has
not been measured. A fair check is to compare the reply rate before and after.

### Reading Sellbird's results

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

#### How Sellbird's records map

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

#### Running it again

The sync is safe to repeat, and repeating it is how new replies get in.

- An address that bounces after an earlier sync stops being a deal.
- Someone who replied and later opted out is no longer counted for meetings.
- A thread with a new message from the buyer becomes unread again, so Claude reads it again.

#### Asking outbound questions

| Question | What Claude calls |
|---|---|
| Who replies? | `hunter_find_patterns` with goal `replied` |
| Who books a meeting? | the same with goal `meeting` |
| Who buys? | the same with goal `won` |

Two things to keep in mind. Someone emailed recently counts as "did not reply" until they
answer. And Sellbird cannot see a deal close, so someone has to mark won and lost in
Sellbird before Hunter can count them.

### The brief

Say "Give Sellbird what Hunter learned". Claude calls `hunter_sellbird_brief`.

#### What is in it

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

#### Preview, approve, apply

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

#### What Hunter will not do to that file

- It never creates it. If Sellbird has not been taught your product yet, there is no
  `skills/product_knowledge.md`, and Hunter says to do that step in Sellbird first.
- It never guesses at a damaged section. If the two markers do not match up, Hunter stops
  and asks you to fix the file by hand.
- It never lets imported text close the section early. Comment markers are stripped from
  every line of the brief.
- It writes nothing else in Sellbird's folder. This file is the only one.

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
- **Opt-out wording.** Sellbird's opt-out wording rules are used as they are. Some phrasings are
  not recognised. See [Known issues](known-issues.md#outreach).

## Licenses

Sellbird is AGPL-3.0-only. The brain, `hunter-ai`, is Apache-2.0 and never imports Sellbird's code:
it reads the SQLite file Sellbird keeps. `hunter-outreach` calls Sellbird's code, so it is
AGPL-3.0-only, and carries the AGPL text and a [NOTICE](../outreach/NOTICE) that credits
Sellbird. A bundle containing both packages is AGPL-3.0 as a whole. This is the project's
reading, not legal advice. See [What Hunter reuses](open-source-reuse.md).
