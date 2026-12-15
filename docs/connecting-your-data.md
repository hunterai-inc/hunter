# Connecting your data

There are three ways to get data into Hunter. You can use more than one. In every case you
ask Claude in chat, and Claude calls the tool.

| What you have | How it gets in | Good for |
|---|---|---|
| Export files (CSV) and call or email transcripts | Tell Claude where they are | Large exports. 20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop; nothing larger has been measured. |
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. The brain holds no keys. | Hundreds of records |
| [Sellbird](https://github.com/ethanplusai/sellbird) on the same computer | Hunter reads Sellbird's database, read-only | Everything Sellbird has done |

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

1. a stage column or a close date column means **deals**;
2. otherwise an email column means **contacts**;
3. otherwise a domain, industry or name column means **accounts**.

If none of those match, the file is listed under `not_imported` and nothing is guessed.
Tell Claude what the file holds and it imports it again with `kind` set to `deal`, `account`
or `contact`.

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
- If a file's text changes, it becomes unread again.

Hunter does not record calls and does not transcribe audio. It reads text files.

## Records from a connector

If you have added a connector to Claude, such as HubSpot or a call recorder, Claude can pull
records with that connector's own tools and pass them to Hunter with `hunter_add_records`.
Hunter never talks to the connector and never sees its key.

- Claude sends at most 200 records per call. Hunter refuses more.
- Each call names the kind (`deal`, `account` or `contact`) and the source, such as
  `hubspot`.
- Field names are mapped the same way as CSV columns. Records in HubSpot's API shape, with
  the fields nested under `properties`, are understood.
- Each result gives the running total Hunter holds for that source. Claude is told to
  compare it with the connector's own count and to tell you if they differ.
- If no record had a stage or a closed flag, the result carries a warning that every deal
  counts as open.

This route suits hundreds of records. The onboarding skill suggests an export file for more
than about 2,000.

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
