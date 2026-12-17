# Privacy and data

This page says where your data is kept, what Hunter can read and write, and what leaves
your computer. It separates two things that are easy to blur: what **Hunter** does, and
what **Claude** does when it uses Hunter.

## The short version

- Hunter keeps everything in one folder on your computer.
- The brain (`hunter-ai`) makes no network calls, calls no model and holds no keys. The
  outreach package (`hunter-outreach`) reaches company websites, the search providers you approve,
  Google's sign-in and Gmail, and a few public services; [the full list](#what-hunter-outreach-reaches-stores-and-keeps)
  is below. It holds the Gmail permission in this computer's keychain. Hunter sends no usage
  data. The only email it sends is one you approved.
- Claude is a hosted model. Whatever Claude reads through Hunter to answer you, such as a
  transcript, goes to Anthropic in the same way as anything else in your chat.
- Hunter writes outside its own folder in three cases, each after your yes: one marked section
  in an existing Sellbird's knowledge file; export files, if you name a folder for them; and, on
  a Mac, one login item (`~/Library/LaunchAgents/ai.hunter.outreach.plist`) when you start the
  sender. Outreach also sends the emails you approved, from your Gmail.

## Where your files live

Hunter's home folder is `~/.hunter`. Set the `HUNTER_HOME` environment variable to use
another folder. It is outside any repository on purpose.

```text
~/.hunter/
  active                      the name of the workspace in use
  outreach-sender.json        which workspace the background sender sends from
  ontology.toml               optional: your own types, merged over Hunter's
  default/                    your workspace
    hunter.db                 everything Hunter knows, in one SQLite file
    reports/                  win-loss-<date>.html and .txt
    sellbird-backups/         copies of Sellbird's knowledge file, taken before each write
    outreach/data/sellbird.db the outreach records: companies, people, emails, sends, replies
    outreach/sender.log       the sender's log, readable by your user account only
    outreach/dashboard.json   the dashboard's address and process, readable by your user account only
    outreach/dashboard-token  the token that makes dashboard sign-in links, readable by your user account only
    outreach/dashboard.log    what the dashboard printed
    exports/                  files you exported for another outbound tool
  demo/                       the invented company, kept apart from yours
    hunter.db
    sample/                   the invented exports and calls
    reports/
```

A folder appears only once something needs it. The `active` file is written when the demo is
started or stopped.

Which workspace is used, first match wins:

1. the `HUNTER_WORKSPACE` environment variable;
2. the name saved in `active`;
3. `default`.

**To start again,** delete the workspace folder. **To remove everything,** delete the home
folder. Outside it, three things may be left: a section you applied to Sellbird's knowledge file,
which Hunter can remove for you; export files in a folder you named; and, on a Mac, the sender's
login item. To remove the login item, pause outreach, then delete
`~/Library/LaunchAgents/ai.hunter.outreach.plist`.

## What Hunter reads

| What | How |
|---|---|
| The CSV and text files you point it at | Read once, at import. The rows and the full text of each conversation are copied into Hunter's database |
| Records Claude passes from a connector | Stored as they arrive. Hunter never contacts the connector and never sees its key |
| A Slack export | Only the channels you named. `users.json` is read in memory and nothing from it is stored. A zip is read in place, never extracted |
| Slack messages Claude passes | Only the channels you named. Any field but the seven Hunter takes (`channel`, `channel_id`, `ts`, `thread_ts`, `text`, `author_email`, `channel_type`) is dropped |
| Product docs | The text. The HTML of a page is not kept |
| Feedback files | Only the columns that map. The rest are dropped |
| Sellbird's database | A copy is opened read-only. Sellbird's folder is left as it was |
| Sellbird's `skills/product_knowledge.md` | Read only when you preview, apply or remove a brief |

Hunter does not scan your computer. It reads a path only when a tool is called with it, or,
for Sellbird, the default folder for your system.

## What Hunter writes

| What | Where |
|---|---|
| Its database | The workspace folder |
| Reports | `reports/` in the workspace |
| Backups of Sellbird's knowledge file | `sellbird-backups/` in the workspace |
| The demo's invented files | `sample/` in the demo workspace |
| One marked section | Sellbird's `skills/product_knowledge.md`, only with the id of a text you previewed |
| Export files for another outbound tool | `exports/` in the workspace, or a folder you name, never inside a Git working tree, and only after you approved the preview |
| The sender's login item, on a Mac | `~/Library/LaunchAgents/ai.hunter.outreach.plist`, only after you approved starting the sender. To remove it, pause outreach, then delete the file |
| Which workspace the sender sends from | `outreach-sender.json` in the home folder, when the sender is started |

It never writes to a CRM. It never changes the files you import. It never changes an existing
Sellbird's database. Outreach keeps its own records in Sellbird's database format, in the
workspace's `outreach` folder, and its decisions in the brain's event log.

Outreach sends email only after you approve it, through six checks that hold the email whenever
Hunter is unsure. See [Outreach](outreach.md#the-six-send-checks).

## What `hunter-outreach` reaches, stores and keeps

**What it reaches:**

- **Company websites.** Only the website of a company outreach found, up to six pages, obeying
  its robots.txt, one request a second. The request uses the user agent `HunterBot`, which names
  Hunter's repository and never you. It never reaches your own network or computer: a name that
  resolves to a private, loopback, link-local or cloud metadata address is refused, on every
  redirect too, and only https on the default port is read.
- **Search providers.** OpenStreetMap's place search (Nominatim) and map data (Overpass) are used
  first; the map data is © OpenStreetMap contributors (ODbL). A paid provider is used only after
  you approve the spend. Every search is shown in a preview first.
- **Wikidata.** Its public query service at query.wikidata.org, only for a plan segment you approved: one query at a time, with the HunterBot user agent, never your name, address or domain. Wikidata's data is CC0; nothing from it is committed.
- **Email-checking providers**, only if you saved their keys. Each person found can use one paid
  check, and Claude asks you first.
- **Google's sign-in and Gmail.** To send the emails you approved, and to read your inbox about
  once a minute for replies, bounces and opt-outs. Before each follow-up it also reads who wrote
  in that email's thread. The permission asked for is `gmail.modify`. Google's endpoints are accounts.google.com, oauth2.googleapis.com and gmail.googleapis.com. The
  Google client is your own: either its id and secret pasted into the dashboard or a file you
  downloaded; Hunter keeps its id and secret in the keychain, and you can delete the file after
  connecting.
- **Microsoft's sign-in and Microsoft Graph.** login.microsoftonline.com and graph.microsoft.com,
  only if you connect a Microsoft mailbox, through your own sign-in app. They send the emails you
  approved and read your inbox for replies, bounces and opt-outs, as Gmail does. Hunter keeps the
  sign-in in the keychain.
- **Thunderbird's public mail-settings list.** autoconfig.thunderbird.net, when you connect other
  email: Hunter sends only the domain of your address (the part after the `@`), never the address,
  to learn your provider's mail servers.
- **A DNS lookup of your own email domain.** An MX lookup, to recognise Google or Microsoft mail
  when you type your address.
- **Your own mail provider's servers, for a password mailbox.** The SMTP and IMAP servers of the
  address you connect with an app password, to send and to read replies, with your own login. The
  password is kept in the keychain and appears in no event, preview or log.
- **A company's own mail server, from your internet address.** When Hunter grades a person's
  address at a company with its own small mail server, it asks that server over SMTP on port 25
  whether the address exists, and tries a made-up address to spot one that accepts everything.
  Nothing is sent, but the company's mail server sees your computer's internet address. It is on
  until you save the outreach settings with `smtp_check` false, and the settings preview says
  which. **To turn it off,** say "turn off the SMTP check": Claude previews the settings with
  `smtp_check` false. See [Outreach](outreach.md#find-the-person).
- **DNS and a few public services, through Sellbird's code.** DNS lookups for mail records and
  DNS blocklists, rdap.org for your sending domain's age, and OpenStreetMap's Nominatim and
  Overpass for an OpenStreetMap search. These requests carry Sellbird's user agent where they
  send one, never your name or address.

**What it stores:**

- The outreach records file, at `<HUNTER_HOME>/<workspace>/outreach/data/sellbird.db`: companies,
  people, emails, sends, replies and opt-outs.
- Your own website's pages and your description of who you sell to, as records in the brain under `HUNTER_HOME`, so a plan can quote them.
- The brain's event log, in the workspace's `hunter.db`: each send, hold, cancel and decision, with its reason.

**What it keeps in the keychain:** your mailbox sign-in (Google or Microsoft) or app password, your own sign-in app's id and secret, and any paid keys, in the macOS keychain
under the service name `hunter-outreach`. They are never in a file.

The dashboard listens on 127.0.0.1 only. It answers this computer's browsers, with a one-use sign-in link, and sends nothing anywhere. See [Dashboard](dashboard.md).

## What leaves your computer

**From the brain: nothing.** There is no code in `src/hunter` that opens a network connection.
There is no telemetry, no crash reporting and no update check.

**From the prediction benchmark, for developers only.** `bench/predict/data.py` downloads one
public dataset, UCI Bank Marketing, when a developer runs that benchmark by hand. It is checked
against a pinned SHA-256 and kept outside the checkout. It is not part of the brain, and nothing
you install runs it.

**From outreach:** the requests listed above, and the emails you approved. Two more things happen:

- **Prospects' public web pages are saved.** The page text is saved under `HUNTER_HOME` and
  cleared after 90 days.
- **Those pages go to Claude**, in chat, with your checks, when Claude answers them. They are part of
  your chat like anything else Claude reads.

**Through Claude: what Claude reads.** Hunter returns tool results to Claude, and Claude is a
hosted model. When Claude reads a conversation to record facts, the text of that conversation
is part of your chat and is handled by Anthropic under the terms of your Claude plan. The
same goes for counts, quotes and anything else a tool returns. Hunter does not change this
and cannot. If a transcript must not go to a model provider, do not ask Claude to read it.

**Through a connector: that is between Claude and the connector.** When Claude pulls records
from HubSpot, the request is made by the connector you added to Claude, not by Hunter.

**Through Sellbird: the brief.** If you approve a brief, the buyer quotes in it sit in a
file that Sellbird's agents read, and so they are sent to whichever model provider Sellbird
uses. The preview tells Claude to say so before you decide.

**At install: the dependency.** Hunter has one runtime dependency, the Model Context
Protocol Python SDK. It is downloaded, with its own dependencies, when Hunter is installed or
first started. That download is done by `uv` or by Claude Desktop, not by Hunter's code.

## Slack

Slack holds what people say when they think only their team is reading. The rule is: store the
text needed to check quotes, from the channels you named, and nothing else.

**Stored, in `hunter.db` in the workspace:**

- the approved channel list (names, the account or deal named, the start date, your own domains);
- for each thread: the channel id and name, and each message's `ts`, speaker label, side and text.
  Before a message's text is stored, a mention of a person (`<@U…>`) becomes that author's
  speaker label in the thread, or "@someone"; an email address, bare or in a mail link, becomes
  its domain; and a channel reference becomes `#name`;
- links to accounts, deals and contacts Hunter already held;
- for feedback: the subject, text, score, type and date of each row;
- for product docs: the text, title, date and file name;
- facts with their quotes;
- in the event log: imports and actions with counts, the approved channel names, and a line for
  each forget. Never a message's text or a person's name.

**Never stored:**

- direct messages and group direct messages, from either route;
- channels you did not name, and messages before the `since` date;
- Slack user profiles: names, titles, photos, phone numbers, time zones, status;
- Slack user ids, and email addresses (read in memory to match a known contact, then dropped),
  including those written inside a message's text.
  Authors are remembered only as a hash, keyed by a secret held in the workspace that the SQL
  tool cannot read, different in every thread;
- files, attachments, images, reactions, edit history, bot and join messages;
- feedback columns that do not map;
- the HTML of product docs.

Reading a thread or a ticket sends its text into the chat, like any conversation. If a channel must not reach a model provider, do not name it.

## Forgetting a source

Ask Claude to forget a Slack channel, or a source and kind (`slack_thread`, `feedback`,
`product_doc`, `outbound` or `inbound`). Claude previews `forget_source`, which counts what will
go, and runs it after your yes. It deletes the records, the conversations built from them, their
links, every fact quoting them and any role they set. For another tool's outbound rows (the
source is the tool, such as `instantly`) or inbound leads (the source is `inbound`), it also
deletes the deals built from them and any person or company known only from them, and clears
what they set on a person or company that stays. An opt-out or bounce they showed stays on the
do-not-contact list, so Hunter never emails that address. It logs one line with the counts, and
rewrites the database file so the deleted text is not left in it. If clearing the file fails,
Hunter says so and tries again the next time it opens. A channel is also taken off the approved
list.

Forgetting does not change files Hunter wrote earlier. A quote may still be in the win/loss
reports in the workspace's `reports/` folder (or a folder you wrote a report to), in Sellbird's
knowledge file (`skills/product_knowledge.md` in Sellbird's folder) if you applied the brief, and
in its copies in `sellbird-backups/`. The preview and the result name each of these that exists.
Write the report again and preview the brief again, or remove it, to drop the quote; delete old
reports and backups yourself. Copies outside Hunter, such as the export zip itself, are yours to
delete too.

## Other tools' exports and inbound leads

An export from another outbound tool, or a file of inbound leads, stays where you keep it; Hunter
does not copy the file. Its rows are stored in `hunter.db` as Hunter read them, with the tool they
came from: only the values Hunter reads (the address, name, company, campaign, step, send date
and the reply, meeting and stop results), and only the names of the other columns, never their
cells. So a reply, a message, a phone number or a free-text answer is never stored, whatever its
column is called. Opens and clicks are not read. A value Hunter could not read is reported in the
import's result and not stored.

An unsubscribe or opt-out found in an import puts that address on do-not-contact for good, logged
once with the tool's name. Hunter's own emails to it are cancelled, and at the next send cycle it
goes on outreach's own do-not-contact list, the one Hunter's own opt-outs use. A bounce found in an
import does the same. Someone who replied in an import is left out of your approvals and exports
unless you name them.

An export for another tool writes three files: the leads with their emails, a sequence file, and
your do-not-contact list. They hold personal data. They go to the workspace's `exports` folder or
a folder you name, never inside a Git working tree, and an existing file is never overwritten.
Each file is created readable by your user account only. A folder you name that a sync service
such as iCloud Drive or Dropbox copies leaves this computer with it.
Hunter never deletes them; delete them when you are done. Once the other tool sends, its own rules
apply, not Hunter's send checks. Whether each tool's terms allow this use of its exports is not
confirmed; this is Hunter's reading, not legal advice, and you are responsible for the data you
import and export.

## What is stored about people

Hunter stores what your exports contain: company names and domains, contact names, email
addresses and job titles, deal names and amounts, and the full text of the conversations you
import. Quotes are copied word for word, so a name spoken in a quote is stored in the quote.

The reading skill tells Claude not to record names, phone numbers or other personal details
as fact values.

You are responsible for having the right to hold this data, as you are for the CRM it came
from. Hunter has no permissions, no user accounts and no encryption of its own. Anyone who
can read your home folder can read the database.

## The event log

Hunter logs imports, conversations read, facts reviewed, Sellbird syncs, briefs written
or removed, the channel list you approved, one line for each forget, and every outreach send, hold, cancel and decision. The log is append-only: the database refuses updates and deletes on that table.
It is a record for you, kept in the same file. It is not sent anywhere.
Each estimate on new data adds one `backtest` event, holding counts and scores only: no names, values or quotes.

## The demo

The demo company is invented. Its names are made up and its domains end in `.example`. It
lives in its own workspace, and while it is on Hunter refuses real imports, Sellbird and the
brief, so the two never mix.

## What has and has not been checked

- The tests use a temporary home folder.
- A test checks that reading Sellbird leaves no files behind in its folder, and another that
  backups are kept in Hunter's own folder.
- A test checks that the SQL tool refuses anything other than a SELECT.
- The dashboard's sign-in and page rules are tested. Whether the today card's buttons work in Claude Code has not been confirmed; the text answer does.
- No outside security review has been done. No company has used Hunter yet.

To report a security problem, see [SECURITY.md](../SECURITY.md).
