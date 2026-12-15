# Connecting your data

There are three ways to get data into Hunter. You can use more than one. In every case you
ask Claude in chat, and Claude calls the tool.

| What you have | How it gets in | Good for |
|---|---|---|
| Export files (CSV) and call or email transcripts | Tell Claude where they are | Large exports. 20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop; nothing larger has been measured. |
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. The brain holds no keys. | Hundreds of records |
| [Sellbird](https://github.com/ethanplusai/sellbird) on the same computer | Hunter reads Sellbird's database, read-only | Everything Sellbird has done |

Slack, your product docs and customer feedback come in the same two ways: a file or folder Claude points `hunter_import` at, or records Claude passes from a connector you added to Claude. See [Slack](#slack), [Product docs](#product-docs) and [Customer feedback](#customer-feedback).

Hunter never writes to a CRM, and it has no live connection of its own to one.

## Export files

Say something like "Set up Hunter with the exports in the Sales exports folder on my Desktop". Claude calls
`hunter_import` with a file or a folder.

**One file.** It must be a `.csv`. Hunter detects whether it separates columns with `,`, `;` or a tab, and reads
amounts written either way (`12,000.50` or `12.000,50`) and dates that carry a timezone.

**A folder.** Hunter imports every `.csv` in the folder and its subfolders, accounts first, then
deals, then contacts. Hidden folders, whose names start with a dot, are skipped for `.csv` files
only. It also imports every `.md` and `.txt` file in the folder and its
subfolders as a conversation, hidden folders included. Every text file
under the folder is treated as a conversation, so point Hunter at a folder that holds only
exports and transcripts.

### How Hunter tells what a CSV holds

It looks at the column names:

1. a feedback text column together with a score, a subject, or a ticket, response or review id, and no close date or stage column other than `Status`, means **feedback**. An amount, deal owner, create date or close date column means deals instead, unless the file has a ticket, response or review id column;
2. otherwise a stage column or a close date column means **deals**;
3. otherwise, if any column name ends with `?`, the file is a survey and is listed with its columns;
4. otherwise an email column means **contacts**;
5. otherwise a domain, industry or name column means **accounts**.

If none of those match, the file is listed under `not_imported` with its column names, and nothing is guessed.
Tell Claude what the file holds and it imports it again with `kind` set to `deal`, `account`, `contact` or `feedback`, or with `columns` naming which column is which.

### Columns Hunter recognises

Matching ignores upper and lower case. These are the HubSpot and Salesforce names, plus
common hand-made ones.

**Deals**

| Hunter's name | Column names it recognises |
|---|---|
| id | Record ID, Deal ID, ID, hs_object_id, Opportunity ID |
| name | Deal Name, dealname, Name, Opportunity Name, Opportunity |
| stage | Deal Stage, dealstage, Stage, Status, StageName |
| amount | Amount, Deal Amount, Value, ACV, Amount in company currency |
| close_date | Close Date, closedate, Closed Date |
| create_date | Create Date, createdate, Created Date, Created, CreatedDate |
| owner | Deal Owner, Owner, hubspot_owner_id, Rep |
| lead_source | Original Source, Lead Source, Source, Deal Source, Original Traffic Source |
| lost_reason | Closed Lost Reason, closed_lost_reason, Lost Reason, Loss Reason |
| won_reason | Closed Won Reason, closed_won_reason, Won Reason |
| the deal's company | Associated Company, Associated Company (Primary), Company, Account, Company Name, Account Name |
| the company's domain | Company Domain, Company Domain Name, Domain, Website |
| the company's id | Associated Company ID, Company ID, Account ID, AccountId |
| the deal's contact | Associated Contact Email, Contact Email, Email |
| closed flags | hs_is_closed_won, Is Closed Won, IsWon, hs_is_closed, Is Closed, IsClosed |
| product | Product, Product Name, Products |

A product column makes a product for each name (several in one cell are split on `;`) and links the deal to it. Products become something you can group deals by.

**Accounts**

| Hunter's name | Column names it recognises |
|---|---|
| id | Record ID, Company ID, ID, hs_object_id, Account ID |
| name | Company name, Name, Account Name, Company |
| domain | Company Domain Name, Domain, Website, Website URL |
| industry | Industry |
| employees | Number of Employees, numberofemployees, Employees, Size, Headcount |
| country | Country, Country/Region |
| revenue | Annual Revenue, AnnualRevenue, Revenue |

**Contacts**

| Hunter's name | Column names it recognises |
|---|---|
| id | Record ID, Contact ID, ID, hs_object_id |
| email | Email, Email Address |
| first_name, last_name | First Name, firstname, Last Name, lastname |
| name | Name, Full Name |
| title | Job Title, jobtitle, Title |
| the contact's company | Company Name, Company, Associated Company |
| the company's domain | Company Domain, Company Domain Name, Website |
| the company's id | Associated Company ID, Company ID |
| role | Role, Contact Role, Buying Role |

**Any other column is kept.** Its name is tidied (lower case, with underscores), and it
becomes something you can group deals by. A column called `Segment` becomes the dimension
`segment`.

### How a deal's outcome is decided

Every deal is won, lost or open.

1. A column named `Outcome` holding won, lost or open is used as it is.
2. Otherwise the export's closed flags decide, when one of them is true: closed and won is
   **won**, closed and not won is **lost**.
3. Otherwise the stage name decides: a stage with "won" in it is **won**, and one with
   "lost" in it is **lost**.
4. Anything else is **open**. Open deals are never counted as losses.

If your stages are named differently, for example "Signed" and "Dead", every deal comes in
as open. Hunter has no setting that maps stage names yet. The fix today is an export that
carries a closed flag, an `Outcome` column, or stage names Hunter can read.

### Dates, amounts and sizes

- Dates are read in these forms: `2026-10-12`, `2026-10-12T14:30:00`, `2026-10-12 14:30`,
  `10/12/2026`, `10/12/26` and `Oct 12, 2026`. HubSpot's millisecond timestamps are read
  too. A date with slashes is tried month first, so `03/04/2026` is read as 4 March. A date
  in no known form is left empty.
- Amounts drop currency signs and commas: `$12,000.00` becomes 12000. Deals are also given
  an amount band: under 10k, 10k-50k, 50k-100k, or 100k+.
- An account's employee count gives it a size band: 1-10, 11-50, 51-200, 201-1000 or 1001+.

### What makes a row the same row next time

A row is known by its record id. Without one, Hunter uses its email, then its domain, then
its name together with its create date. A row with none of these is skipped, and the count
of skipped rows is shown in the status and the report.

- The same export under a new file name adds nothing. Rows are known by their own ids, not
  by the file they came in.
- A row that changed updates its deal, account or contact.
- An import never clears a value. If a column is empty in a later export, the earlier value
  stays.
- Two deals with the same name and no id are kept as two deals.
- A contact row with no email address is skipped.

## Call and email transcripts

A conversation is a `.md` or `.txt` file. Hunter stores its whole text. To link it to a deal
or an account, start the file with one or more of these lines:

```text
deal: Northwind renewal
account: northwind.example
date: 2026-10-12
type: call
title: Pricing call with the operations lead

Rep: Thanks for making the time today.
Buyer: Honestly, the implementation looks complex for a team our size.
```

- `deal` is the deal's name or its record id.
- `account` is the company's website domain.
- `date`, `type` and `title` are optional.
- Hunter reads these lines from the top of the file and stops at the first line that is not
  one of them. It looks at no more than the first eight lines.

A file with no such lines is still imported and can still be read. It is listed as "not
linked", and what the buyer said in it cannot be counted against a deal's outcome until it
is linked. Claude can add the lines for you once you tell it which deal each file belongs
to. It is told never to guess.

Other things worth knowing:

- If two deals share a name, a file that names that deal links to neither. Use the record
  id.
- A conversation imported before its deal is linked on the next import, once the deal
  exists.
- A file is known by its folder and its name, so `notes.md` in two different folders stays
  two conversations.
- A symbolic link to a file outside the folder is not read. It is listed under `not_imported`.
  A link to a file inside the folder is read.
- If a file's text changes, it becomes unread again.

Hunter does not record calls and does not transcribe audio. It reads text files.

## Records from a connector

If you have added a connector to Claude, such as HubSpot, Slack or a help desk, Claude can pull
records with that connector's own tools and pass them to Hunter with `hunter_add_records`.
Hunter never talks to the connector and never sees its key.

- Claude sends at most 200 records per call. Hunter refuses more.
- Each call names the kind (`deal`, `account`, `contact`, `slack_message`, `product_doc` or `feedback`) and the source, such as
  `hubspot`.
- Call and meeting transcripts are not taken as records. Download them from the call recorder as `.md` or `.txt` files into one folder and import the folder.
- Field names are mapped the same way as CSV columns. Records in HubSpot's API shape, with
  the fields nested under `properties`, are understood.
- Each result gives the running total Hunter holds for that source. Claude is told to
  compare it with the connector's own count and to tell you if they differ.
- If no record had a stage or a closed flag, the result carries a warning that every deal
  counts as open.

This route suits hundreds of records. The onboarding skill suggests an export file for more
than about 2,000.

## Slack

**Name the channels first.** Nothing from Slack is stored until you approve a channel list.
Claude previews the action `set_slack_channels` with `hunter_preview_action`. Each channel has
a `name` (without `#`) and, if you want, an `account` (its domain or name, matched exactly to
an account Hunter already holds), a `deal` (its name or record id) and a `since` date. The
action also takes `team_domains`, your own email domains: a person at one of them is never the
buyer. Hunter will not import until `team_domains` is set. The preview reads, for example:
"Hunter will import 3 Slack channels: ext-northwind (northwind.example), ext-blueharbor and
deals, from 2026-01-01. Direct messages and group messages are never imported." Your yes runs
it. The newest list wins, and a channel dropped from it is not deleted: the result says so and
points to `forget_source` (see [Forgetting a source](privacy-and-data.md#forgetting-a-source)).
Direct messages and any name starting `mpdm-` are refused.

**Route 1: the export.** Claude calls `hunter_import` on the `.zip` Slack gives you, or its
unzipped folder. Hunter knows it is a Slack export by `channels.json` at its top.

- Only the named channels are opened. Direct messages and group direct messages never are, even
  if you name one.
- `users.json` is read in memory to match authors to contacts by email address. Nothing from it
  is stored.
- A zip is read in place and never extracted. A member over 20 MB uncompressed is not read, the
  members read together are capped at 500 MB, and every member is read into memory.
- A folder export refuses every symbolic link, whether it points inside the folder or outside.
- Exports on some Slack plans hold public channels only, so private channels then come through
  the connector.
- Slack's export layout is not a published format. A day file Hunter cannot read is listed under
  `not_imported`.

**Route 2: the connector.** Claude passes messages from your own Slack connector with
`hunter_add_records`, kind `slack_message`. Each record has `channel`, `channel_id`, `ts`,
`thread_ts`, `text`, `author_email` and `channel_type`. A message from a direct message or from a
channel that is not on your list is refused and counted under `refused_channel`. Any other field
is dropped before anything is stored. The source is always `slack`, so both routes fill the same
threads.

**Threads.** A message with its replies is one conversation. A channel's messages outside
threads on one day (UTC) are one conversation. An edited message replaces the old text and makes
the thread unread again. Files, attachments, reactions, joins, leaves and bot messages are never
read.

**Speaker labels.** Each message starts with who said it, decided from the author's email
address, which is then forgotten:

```text
[Dana Reyes, northwind.example] We need this live before our Q3 peak.
[person 1] Understood. I'll send the rollout plan today.
```

- A contact Hunter holds is shown by name and their company's domain.
- Someone at a known company's domain is shown as "someone at <domain>".
- Anyone else, and anyone at your own domains, is "person 1", "person 2", numbered within
  that thread. Hunter does not tell a teammate from a guest, so these are not the buyer. A
  contact whose company in your CRM is your own is on your team too, even with a personal
  address such as Gmail, and is never linked to the thread.

**Inside the text.** A mention of a person becomes their speaker label in that thread, such as
`@person 1`, or `@someone` if they did not write in it. An email address becomes its domain, so
`lee@northwind.example` reads `northwind.example`. A channel reference becomes `#name`. Quotes are
checked against this text.

**Facts after linking.** Each import links the thread again. A contact link that no longer holds,
such as someone now known to be on your team, is dropped. The thread's facts move to its deal, else
its company, else a contact, else stay on the thread: the same place reading would put them.

**Linking.** Hunter tries four steps in order, and the first that finds exactly one company wins:

1. the channel's `account` and `deal` from your list;
2. the domains of the buyer-side authors, if they all belong to one account;
3. the channel's name: an account's domain without its last part, or its name, as whole words
   (`ext-northwind` matches Northwind; `northwinds` does not). A name shorter than 4 characters
   never links a channel on its own;
4. an account domain written in full in the thread's text.

A step that finds two companies stops the search, and the thread is counted as ambiguous. Hunter
never creates an account, contact or deal from Slack. Naming a channel's `deal` is the one way
what was said in Slack can count against that deal's outcome.

**The cap.** A thread is stored up to 300 messages or 30,000 characters. The thread gets
`cut_at` (the messages kept) and the result counts `threads_cut`. One message over 30,000
characters is cut at that length and marked `[cut]`.

**The result** counts `messages`, `threads`, `new_or_changed`, `linked`, `unlinked`, `ambiguous`,
`threads_cut`, `buyer_messages` (so a zero shows at once if no author could be matched),
`before_since`, `refused_channel`, the channels opened, and the channels you named that the export
does not hold.

## Product docs

Claude calls `hunter_import` with the folder, `kind` set to `product_doc` and `product` set to
what the docs are about.

- Hunter reads `.md`, `.txt`, `.html` and `.htm` files in the folder and its subfolders. Hidden
  folders are left out. A link to a file outside the folder is refused.
- A `product:`, `title:` or `date:` line at the top of a `.md` or `.txt` file sets that value.
- HTML is stored as text, with scripts, styles and navigation removed.
- A PDF or other file is listed under `not_imported` with "Hunter does not read PDFs. Ask Claude
  to pass this file's text." A file over 2 MB is listed too.
- Claude can pass a doc's text with `hunter_add_records`, kind `product_doc`: each record has
  `id`, `title`, `text`, `product` and `date`.

A product doc is your own text. It is linked only to its product, it is never handed to Claude to
read for buyer facts, and nothing in it counts in your win and loss patterns.

## Customer feedback

Claude calls `hunter_import` on a CSV, or on a folder, where Hunter detects it. Matching ignores
upper and lower case.

| Hunter's name | Column names it recognises |
|---|---|
| id | ID, Ticket ID, Response ID, Review ID |
| text | Comment, Comments, Feedback, Review, Response, Message, Body, Description |
| subject | Subject, Title, Summary |
| score | Score, NPS, NPS Score, Rating, CSAT, Stars |
| feedback_type | Type, Channel, Feedback Type |
| date | Date, Created, Created At, Submitted At, Response Date |
| email | Email, Email Address, Requester Email, Customer Email |
| the company's name | Company, Company Name, Organization, Account |
| the company's domain | Domain, Website, Company Domain |
| product | Product, Product Name |

A survey tool often puts the question in the header, so nothing matches and the file is listed
with its headers. Claude then asks which column is which and imports again with `columns`, for
example `{"score": "How likely are you to recommend us to a friend?", "text": "What could we do
better?"}`. `columns` works for any single CSV, and it wins over the names above.

- **Stored:** the subject and the text; the score, the type and the date. The email address is
  used to link and is not stored. Other columns are dropped and named under `columns_not_kept`. A
  row with no text is kept for its score and never read.
- **Linking:** to a contact by email; else to a company by domain (unless it is free mail); else by
  company name; and to a product if the product column names one that exists. It links only to
  what Hunter already holds.
- **Identity:** a row's own id; without one, a hash of its date, email or company, and text, under a
  short hash of the file's headers. A tool that changes its columns brings its rows in again, and
  the result counts new rows, so a jump is visible.
- A lead or account export is not mistaken for feedback.

Feedback facts sit on the company, and never in won-vs-lost patterns. See
[Patterns and statistics](patterns-and-statistics.md#which-text-counts).

## Sellbird

See [Outreach](outreach.md#connecting-an-existing-sellbird).

## After loading

Claude calls `hunter_status` and tells you what is loaded and what is missing. The gaps it
can report:

| Gap | What it means | What fixes it |
|---|---|---|
| Conversations not read | Their facts are missing from every answer | Ask Claude to read them |
| Conversations not linked | The file has no `deal:` line Hunter could match and no `account:` line | Add a `deal:` or `account:` line |
| Deals without an account | The deal row named no company | An export with a company name, domain or id |
| Possible duplicate accounts | One company name under more than one domain | Check whether they are one company |
| Rows skipped on import | The row had no id, email, domain or name | An export that includes a record id |
| Slack threads not linked | No rule matched exactly one company | Name the channel's account or deal in the channel list |
| Feedback not linked | No contact, domain or company name matched | Import the contacts or companies first, then the feedback again |

With fewer than about 20 closed deals, most patterns come back as "insufficient data".

## Limits

- **One deal in two sources is two deals.** Hunter does not match a deal in your CRM to the
  same deal in Sellbird. Load one or the other for the same deals.
- **No live sync.** To update, import a fresh export or ask Claude to pull the connector
  again.
- **Nothing is written back.** Hunter does not change your CRM, your files or Sellbird's
  data.
- **The demo blocks real imports.** While the demo is on, Hunter refuses to load real data.
  Ask Claude to turn the demo off first.
