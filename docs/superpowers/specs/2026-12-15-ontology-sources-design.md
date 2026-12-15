# Sub-project 4: a wider Revenue Ontology, with Slack, product docs and feedback — design

**Date:** 2026-12-15
**Status:** draft for the owner's review
**Project:** sub-project 4. It widens the Revenue Ontology in the brain (`hunter-ai`). It adds one
object, three fact types and three new sources: Slack, product docs and customer feedback.
`hunter-outreach` does not change.

## 1. Why

Hunter learns why a business wins from its deals and what its buyers said. Today "what buyers
said" means call and email files, Sellbird threads and CRM rows. A lot of what buyers say lands
somewhere else:

- in Slack, in shared channels with customers and in the team's own deal channels;
- in support tickets, NPS answers, surveys and reviews.

And what the company sells is not in the ontology at all. The GTM plan (Outreach O2, not built)
needs it most when there are few deals to learn from: on a cold start, the product's own docs are
the only proof and positioning there is.

This sub-project lets those sources in, keeps every rule that makes Hunter's answers checkable,
and keeps the seller's own words out of the buyer evidence.

## 2. What "done" means

- The owner, in chat, can load:
  - a Slack workspace export, and Slack messages Claude pulls with the owner's own Slack
    connector, from the channels the owner named and no others;
  - a folder of product docs (Markdown, plain text, HTML), and doc text Claude passes in;
  - a feedback CSV (tickets, NPS or survey answers, reviews), and feedback records from a
    connector.
- Each becomes interactions of its own kind, linked by the rules in §6–§8, with counts of what
  was linked, left unlinked, cut or refused.
- Claude reads Slack threads and feedback into facts with the existing quote check. The three
  new fact types work like the six old ones.
- `hunter_find_patterns`, `hunter_win_loss` and `fact_tallies` give the same result, byte for
  byte, with or without product docs loaded. A test proves it.
- No direct message or group direct message is ever stored. A test proves it on the database
  file's bytes.
- The owner can forget a Slack channel or a feedback source in one previewed step, and the
  text is gone from the database file afterwards.
- The tool list stays at twenty-one names.
- `uv run pytest -q` passes. `bench/run.py --seeds 20` prints the same numbers as before.
- The docs in §16 say what changed, with no claim that cannot be checked.

## 3. Rulings

The owner made these. Each carries what it costs if it turns out wrong.

| Ruling | Cost if wrong |
|---|---|
| **One new object, `product`** (what the company sells), with links `deal_product` and `interaction_product`. | If products need versions, plans or prices, they live as properties for now and a later change splits them. Small: products are few and keyed by name. |
| **Three new fact types:** `buying_signal` (something showing intent or timing), `feature_request`, and `strategy` (what the seller did that the buyer responded to, quoted from the conversation). | Values spread across nine types instead of six, so each group is smaller and more groups come back "insufficient data". If a type proves useless it can be left unread; facts already stored stay. |
| **Decision-makers are not a new object.** They are contacts with a `role` property, plus the existing `buyer_role` fact, with the role linked to the contact when it is known. | If buying committees need their own analysis (who was in the room on won deals), a later change must build it from contact roles. Nothing stored now is lost. |
| **Every new fact type keeps the word-for-word quote rule.** | None to trust. Some true facts that were only implied are not stored. |
| **Slack comes in two ways:** a workspace export folder (the standard JSON export), and messages Claude passes from the owner's Slack connector. | Two routes to test. If one goes unused, its code is dead weight. |
| **Only the channels the owner names. Direct messages are never imported.** | Buyer words in DMs are missed. An owner who wants them must paste them into a conversation file. |
| **A thread becomes one interaction of kind `slack_thread`.** It links to an account when a known domain or account name matches exactly; otherwise it stays unlinked and is counted. | Exact matching misses threads a person would link at a glance. They are counted, so the owner sees how many. |
| **Hunter stores the text it needs for quotes, and nothing else.** No user profiles, and no emails beyond what links a contact. | Claude cannot tell who said what beyond the speaker labels in §6. Some context is lost. |
| **Product docs:** Markdown, plain text and HTML files; no PDF parsing (Claude can pass a PDF's text). | A PDF-only docs folder needs Claude to pass each file's text, one record each. Slower for the owner. |
| **Product docs become `product_doc` interactions linked to a product.** They are proof and positioning for the GTM plan's cold start, and never buyer evidence in won-vs-lost patterns. | Seller claims that match what buyers later said cannot be counted against outcomes. That is the point. |
| **Customer feedback** comes from a CSV mapped with header synonyms, the way `ingest` maps exports. It becomes `feedback` interactions linked to an account or contact. A score such as NPS is a property. | Survey tools put the question in the header. Synonyms miss those, so the owner names the columns once (§8). |
| **Pattern safety.** Analysis never mixes seller-written text with buyer evidence. The interaction kinds that count as buyer evidence are stated exactly (§9). | If a kind is put on the wrong side, patterns are wrong. The test in §15 fixes the sides in code. |
| **MCP.** Extend the existing tools with the new kinds. No parallel tools unless that is cleaner. Update `tools.md`, `connecting-your-data.md` and the skills. | The import tools grow parameters. If Claude picks them wrong, it gets a plain error and tries again. |
| **Marketing.** When this ships, Slack, product docs and feedback move from "Coming next" into the Ontology layer. | None, as long as it moves only after it ships. |

### Decisions this spec adds

The rulings leave these open. Each is a choice the owner can reverse in review.

| Decision | Why | Cost if wrong |
|---|---|---|
| **A fourth new link, `interaction_contact`.** | The feedback ruling links feedback to a contact, and no link type does that today. Slack threads use it too, for authors who are known contacts. | One more link type. None, if the owner accepts it. |
| **Messages outside threads are grouped by channel and day.** A thread with replies is one interaction. A channel's top-level messages with no replies, on one day (UTC), make one interaction, also of kind `slack_thread`. | One interaction per lone message would make thousands of tiny reads in a busy channel. | A day can mix several topics, so one day's facts attach to one account only if that day links to one. |
| **"Account name matched exactly" applies to channel names, not free text.** Domains are matched in text too. | A company name such as "Bolt" or "Notion" appears in ordinary sentences. A channel named `ext-northwind` is meant as a label. | Threads that name a customer only in the text stay unlinked. They are counted. |
| **In a Slack thread, a buyer fact must quote a buyer's message.** Every fact type except `strategy` must quote one message whose author is on the buyer's side (§6). | Slack is the one source where Hunter knows who wrote each line. Without this, a teammate's summary ("they said budget is frozen") would count as the buyer's own words: the mixing the pattern-safety ruling forbids. | Internal deal channels yield few buyer facts. Their text is still stored, searchable and linked, and `strategy` can come from any message. |
| **The owner can tie a channel to a deal,** in the channel list (§6). | A thread linked only to an account puts its facts on the account, and account facts never reach won-vs-lost patterns. Without this, nothing from Slack could be counted against an outcome. | A channel that covers two deals over time ties all its threads to one. The owner picks channels that are about one deal, or leaves `deal` empty. |
| **Feedback and Slack link only to accounts, contacts, deals and products that already exist.** They never create one. | A review site or a shared channel would otherwise fill the ontology with companies nobody sold to. | Feedback that comes before its account is imported links on the next import of that feedback, not by itself. |
| **Feedback keeps only the columns it maps.** Other columns are dropped and named in the result. | Ticket exports carry phone numbers, addresses and agent notes. | A column the owner wanted grouped by is lost until they name it in `columns`. |
| **Deletion goes through the existing preview and run tools,** as a new action `forget_source`. | Deleting is the one step that cannot be undone. It belongs on the path that already needs a preview and a yes. | None; the tool list does not grow. |

## 4. Rules

**Kept, and binding here:**

- No model and no network in `src/hunter`. A Slack export is read from disk. A Slack connector is
  Claude's, not Hunter's: Hunter sees only the records Claude passes, and never a token.
- Counting is code. Every number comes from `analyze` or `query`.
- No fact without a quote. `facts.py` stays the only module that stores facts. The Slack
  buyer-side rule lives in `facts.record`. No new path stores a fact.
- The event log is append-only. Import events hold counts, never message text or people's
  names.
- Company data stays out of Git. Fixtures are invented, on `.example` domains.
- Hunter writes nothing to Slack, a CRM, a help desk or any file it imports.
- No terminal for users. Every step happens in chat.
- No claim of "production ready" or "enterprise grade". No claim that another product lacks a
  feature.

**Changed by this sub-project:**

- "Six fact types" becomes nine, in the docs and the README.
- `.html` files are read, but only when the owner imports them as product docs. A folder import
  without a kind treats `.md` and `.txt` as conversations, as today, and still ignores `.html`.

## 5. How the parts fit

### The ontology file

`src/hunter/ontology.toml` gains:

```toml
[objects.product]
description = "Something the company sells."
key = "normalised name"

[objects.interaction]
description = "A call, meeting, email, note, Slack thread, product doc or piece of customer feedback. Its text is what facts quote."
key = "source and record id"

[links]
deal_product = { from = "deal", to = "product", description = "The deal is for this product." }
interaction_product = { from = "interaction", to = "product", description = "The text is about this product." }
interaction_contact = { from = "interaction", to = "contact", description = "This person wrote or took part in it." }

[facts]
buying_signal = "Something the buyer said that shows intent or timing."
feature_request = "Something the buyer asked the product to do."
strategy = "What the seller did that the buyer responded to."

# What each kind of interaction is. Set by the importer, never by a file's own header.
[interaction_kinds]
conversation = "A call, meeting, email or note, from a file, a connector or Sellbird. Buyer evidence."
slack_thread = "A Slack thread, or one day of a channel's messages outside threads. Buyer evidence."
feedback = "A support ticket, NPS or survey answer, or review. Buyer evidence, after the sale."
product_doc = "The company's own text about what it sells. Never buyer evidence."
```

The `[interaction_kinds]` table is description only. Which kinds count as buyer evidence is fixed
in code (§9), so a user's own `ontology.toml` cannot move `product_doc` across.

### Interactions gain a `kind`

Every interaction object gets a `kind` property set by the importer: `conversation`,
`slack_thread`, `product_doc` or `feedback`. An interaction with no `kind` (everything stored
before this change) is a `conversation`. The existing `type` property (`call`, `email` and so on,
from a file's `type:` line) stays a free label. A file that says `type: product_doc` is still a
conversation.

Source records use the kinds `interaction` (conversations, unchanged), `slack_thread`,
`product_doc` and `feedback`.

### Contacts gain a `role`

- A contacts CSV or connector record can carry it. New synonyms: `role`, `contact role`,
  `buying role`.
- When Claude records a `buyer_role` fact and knows whose role it is, it adds `"contact"` (an
  email address) to the fact. If that contact is linked to the interaction's deal or account, or
  to the interaction itself, Hunter sets the contact's `role` to the fact's value. The property's
  source is the interaction's source record, so `hunter_get` shows where it came from.
- A role from an import is never overwritten by one read from a conversation.
- If the contact is not linked, the fact is still stored and the result says why the role was
  not set.

### Products

- A deal row's product column (new deal synonyms: `product`, `product name`, `products`) creates
  or finds a product by normalised name and links the deal to it. Several products in one cell
  are split on `;`.
- `analyze.deals` adds the linked products as the deal dimension `product`, so "deals for the
  Route Planner win more" can be tested like any other dimension.
- A product doc import names its product (§7).

### Modules

| Module | Change |
|---|---|
| `ingest.py` | Slack export reader, Slack records, product docs, feedback CSV and records, product links, `columns`, contact `role`, the linking rules |
| `facts.py` | New types through the ontology. Refuse facts on a `product_doc`. The Slack buyer-side rule. `contact` on `buyer_role`. `next_conversation` skips product docs and takes an optional kind |
| `analyze.py` | Count a fact only when its interaction is buyer evidence (§9). Products as a dimension |
| `query.py` | Status: interactions by kind, unlinked threads and feedback, product docs |
| `actions.py` | Two actions: `set_slack_channels` and `forget_source` |
| `mcp_server.py` | The parameter changes in §10 |
| `ontology.toml` | §5 |

No new module. No new runtime dependency: JSON, zip, CSV and HTML are read with Python's
standard library.

## 6. Slack

### Naming the channels

Nothing from Slack is stored until the owner approves a channel list. Claude previews the action
`set_slack_channels`. Its inputs are a list of channels, each:

| Field | Meaning |
|---|---|
| `name` | The channel name, without `#` |
| `account` | Optional. The account this channel is about: its domain or its name, matched exactly to an account Hunter already holds |
| `deal` | Optional. The deal this channel is about: its name or record id |
| `since` | Optional. Ignore messages before this date |

The action also takes `team_domains`, the owner's own email domains (for example
`lanternfly.example`). An author at one of them is never on the buyer's side, even if the CRM
holds the owner's own company as an account.

The preview's sentence reads, for example: "Hunter will import 3 Slack channels: ext-northwind
(northwind.example), ext-blueharbor and deals, from 2026-01-01. Direct messages and group
messages are never imported." The owner's yes runs it. The list is stored as that action's
event; the newest list wins. Running it again with a different list replaces it. A channel
dropped from the list is not deleted: the result says so and offers `forget_source`.

Preview refuses a name that starts with `mpdm-` and any name that is not a plain channel name.

### Route (a): the workspace export

`hunter_import` with a path to the export, either the `.zip` Slack gives or its unzipped folder.
Hunter knows it is a Slack export by `channels.json` at its top. It then:

1. Refuses if there is no approved channel list, with: "Name the Slack channels to import
   first."
2. Reads `channels.json` (public channels) and `groups.json` (private channels, if present) to
   find each approved channel's id and folder.
3. Reads `dms.json` and `mpims.json` only to know which folders to skip. A folder listed there,
   or whose name starts with `D` followed by an id, or with `mpdm-`, is never opened, even if
   its name is on the approved list.
4. Opens only the approved channels' day files (`<channel>/<YYYY-MM-DD>.json`).
5. Reads `users.json` in memory, only to turn an author's id into an email address for linking.
   Nothing from it is stored.
6. A zip is read in place. Nothing is extracted to disk.

Messages are skipped when they have a subtype for joins, leaves, topic or purpose changes, or
bots, or when they have no text. Files, attachments and reactions are never read.

### Route (b): records from the owner's Slack connector

`hunter_add_records` with `kind` `slack_message`. Each record:

| Field | Required | Meaning |
|---|---|---|
| `channel` | yes | The channel name |
| `channel_id` | yes | Slack's id for the channel |
| `ts` | yes | The message's own timestamp, as Slack gives it |
| `thread_ts` | no | The thread it belongs to; absent for a message outside threads |
| `text` | yes | The message text |
| `author_email` | no | The author's email address, if the connector gives it |
| `channel_type` | no | Slack's channel type, if the connector gives it |

The source is always `slack`, whatever Claude passes, so the export and the connector fill the
same threads. A record is refused, and counted, when its channel is not on the approved list,
when its `channel_type` is `im` or `mpim`, or when its `channel_id` starts with `D`. Any other
field Claude passes (names, avatars, profile fields) is dropped before anything is stored.

### Threads and their text

- A message with replies, and its replies, make one interaction. Its record id is
  `<channel_id>/<thread_ts>`.
- A channel's messages outside threads on one day (UTC) make one interaction. Its id is
  `<channel_id>/day/<YYYY-MM-DD>`.
- Messages are ordered by `ts`. A message seen again with the same `ts` and new text replaces the
  old text: that is an edit.
- The stored record holds, per message: `ts`, the speaker label, the side, and the text. The
  interaction's text is those messages, one after the other:

  ```text
  [Dana Reyes, northwind.example] We need this live before our Q3 peak.
  [person 1] Understood. I'll send the rollout plan today.
  ```

- **Speaker labels**, decided from the author's email address and then forgotten:
  - a contact Hunter already holds: the contact's name and the account's domain;
  - an address whose domain is a known account's domain: `someone at <domain>`;
  - anyone else, and anyone at a `team_domains` domain: `person 1`, `person 2`, numbered within
    that one thread.
- **Side:** `buyer` for the first two, `unknown` for the third. Hunter has no "team" side,
  because without profiles it cannot tell a teammate from a guest.
- The title is `#<channel>, <date>`. No person's name goes in a title.

### Linking

Tried in order. The first step that finds exactly one match wins. A step that finds more than
one stops the search: the thread stays unlinked and is counted as ambiguous.

1. The approved list's `account` and `deal` for the channel.
2. The buyer-side authors' domains: if they all belong to one account, that account.
3. The channel name: an account whose domain without its last part (`northwind` for
   `northwind.example`), or whose normalised name, appears as whole words in the channel name.
   `ext-northwind` matches Northwind. `northwinds` does not.
4. The thread's text: an account domain written in full, as a whole word.

A thread linked to a deal links to that deal's account too. Known contacts who wrote in the
thread are linked with `interaction_contact`. Linking runs on every import, so a thread imported
before its account links once the account exists and the thread is imported again. Hunter never
creates an account, contact or deal from Slack.

### Reading Slack into facts

`hunter_next_conversation` hands out a thread like any conversation, with its speaker labels.
`hunter_record_facts` then checks, for a `slack_thread` only:

- the quote must sit inside one message, not run across two;
- for every type but `strategy`, that message's side must be `buyer`.

A refused fact says why: "In a Slack thread, a buyer fact must quote a message from someone at
the buyer's company. This one is from person 1."

### The size cap

A thread is stored up to 300 messages or 30,000 characters of text, whichever comes first.
Messages past the cap are not stored. The interaction gets `cut_at` (the number of messages
kept), and the import result counts `threads_cut`. One message longer than 30,000 characters is
cut at that length and marked `[cut]`. Quotes are checked against what was stored.

## 7. Product docs

### Route (a): files

`hunter_import` with `kind` `product_doc`, a path to one file or a folder, and `product`, the
product's name. Hunter reads `.md`, `.txt`, `.html` and `.htm` files in the folder and its
subfolders, hidden folders excluded.

- HTML is turned into text with Python's own HTML parser. Script, style and navigation elements
  are dropped. The text is stored; the HTML is not.
- A file may start with a `product:` line, which overrides `product` for that file, and the
  existing optional `title:` and `date:` lines.
- A `.pdf` or any other file type is listed under `not_imported` with: "Hunter does not read
  PDFs. Ask Claude to pass this file's text."
- A file over 2 MB is listed under `not_imported`.

### Route (b): records

`hunter_add_records` with `kind` `product_doc`. Each record has `id`, `title`, `text`, `product`,
and optionally `date`. This is how a PDF's text gets in: Claude reads the PDF and passes its
text.

### What a product doc is for

- It links to its product with `interaction_product`. It never links to a deal, an account or a
  contact.
- It never enters the reading queue and is never a "conversation not read".
- `hunter_record_facts` refuses any fact on it: "A product doc is your own text, not a buyer's.
  Hunter does not store buyer facts from it."
- `hunter_get` on a product lists its docs; `hunter_get` on a doc returns its text.
  `hunter_search` finds them.
- The GTM plan (Outreach O2) will read them for proof and positioning when there are too few
  deals to learn from. When it quotes one, it uses `facts.quote_problem` against the doc's
  stored text, so the same word-for-word rule holds. Until then Claude reads them on request.

## 8. Customer feedback

### Route (a): a CSV

`hunter_import` with a CSV and `kind` `feedback`, or a folder, where Hunter detects it. New
synonyms:

| Hunter's name | Column names it recognises |
|---|---|
| id | ID, Ticket ID, Response ID, Review ID |
| text | Comment, Comments, Feedback, Review, Response, Message, Body, Description |
| subject | Subject, Title, Summary |
| score | Score, NPS, NPS Score, Rating, CSAT, Stars |
| feedback_type | Type, Channel, Feedback Type |
| date | Date, Created, Created At, Submitted At, Response Date |
| email | Email, Email Address, Requester Email, Customer Email |
| account_name | Company, Company Name, Organization, Account |
| account_domain | Domain, Website, Company Domain |
| product | Product, Product Name |

**Detection.** A CSV with a text column and one of score, subject or a ticket or response id,
and no stage or close date column, is feedback. This check runs before the contact check, so a
feedback file with an email column is not read as contacts.

**Naming columns.** A survey tool often puts the question in the header ("How likely are you to
recommend us to a friend?"). Then nothing matches, and the result lists the file's headers under
`not_imported`. Claude asks the owner which column is which and imports again with `columns`,
for example `{"score": "How likely are you to recommend us to a friend?", "text": "What could
we do better?"}`. `columns` works for any CSV kind, and it wins over the synonyms.

### Route (b): records

`hunter_add_records` with `kind` `feedback`, from a help desk or survey connector. Field names
are mapped with the same synonyms. Each record needs its own id.

### What is stored

- One interaction per row, of kind `feedback`. Its text is the subject and the text, nothing
  else.
- Properties: `score` (a number, through `parse_number`), `feedback_type`, `date`.
- Columns that do not map are dropped and named in the result under `columns_not_kept`. The email
  address is used to link and is not stored on the interaction.
- A row with no text is still stored, for its score, but is not put in the reading queue.

### Linking

Exact, to objects that exist, first match wins:

1. the email address, to a known contact (`interaction_contact`), and that contact's account;
2. the domain column, or the email's domain unless it is a free-mail domain, to a known account;
3. the company name, normalised, to a known account;
4. the product column, to a known product (`interaction_product`), in addition to the above.

Anything else stays unlinked and is counted.

### Where feedback facts go

A feedback fact attaches to the account (or, with no account, the contact), never to a deal.
Feedback comes from customers, so almost all of it is from won deals. Counted against outcomes,
every feature request would look like it "wins more" by construction. So feedback facts show in
`hunter_get` and in `fact_tallies` under "not a deal", and never in won-vs-lost patterns.

## 9. Pattern safety

**Buyer evidence** is exactly these interaction kinds: `conversation`, `slack_thread` and
`feedback`. **`product_doc` is never buyer evidence.** The set is a constant in `analyze.py`,
not read from `ontology.toml`.

Four fences hold this:

1. **Import.** A product doc links only to a product, so its text is about no deal or account.
2. **Reading.** A product doc never enters the reading queue, and `facts.record` refuses any fact
   on it.
3. **Counting.** `analyze.deals`, `analyze.patterns`, `analyze.win_loss` and `fact_tallies` count
   a fact only when the interaction behind its source record is buyer evidence. This catches a
   fact that reached a product doc by any path, now or later. "Calls read" counts only
   buyer-evidence interactions.
4. **Speaker.** Within Slack, buyer fact types must quote a buyer's message (§6).

What reaches won-vs-lost patterns, then:

| Source | Reaches patterns? |
|---|---|
| A conversation linked to a deal | Yes, as today |
| A Slack thread linked to a deal (through the channel's `deal`) | Yes |
| A Slack thread linked to an account only | No. Its facts sit on the account, as a conversation's do today |
| Feedback | No (§8) |
| A product doc | Never |

## 10. MCP tools

No tool is added. Twenty-one names stay twenty-one.

| Tool | Change |
|---|---|
| `hunter_import` | `kind` also takes `product_doc` and `feedback`. A Slack export is detected by `channels.json`. New parameters: `product` (for product docs) and `columns` (a header for each Hunter name, any CSV) |
| `hunter_add_records` | `kind` also takes `slack_message`, `product_doc` and `feedback`. The 200-per-call limit and `total_from_this_source` stay |
| `hunter_next_conversation` | New optional `kind`: `conversation`, `slack_thread` or `feedback`, to read one kind first. Never returns a product doc |
| `hunter_record_facts` | A `buyer_role` fact may carry `contact`. The new types and the Slack rule apply |
| `hunter_preview_action` / `hunter_run_action` | New actions `set_slack_channels` and `forget_source` |
| `hunter_status` | Interactions by kind; unlinked threads and feedback; Slack channels approved |

**Why no parallel tools.** Every new source is either a file or records Claude passes, the same
two shapes the import tools already take. Their safety (the demo refusal, the 200-record limit,
repeat-safe imports, counts in the result) is already in those paths. A separate `hunter_slack`
would copy it, grow the list Claude has to choose from, and move the contract test. Approving
channels and forgetting data both change what Hunter holds, so they belong on the one path that
already needs a preview and a yes.

## 11. The owner's chat flow

The owner sells route-planning software as Lanternfly (`lanternfly.example`). Their CRM is
already loaded. Every name below is invented.

> **Owner:** Can Hunter read our Slack? The customer channels and #deals.
>
> **Claude:** Yes. Hunter only takes the channels you name, and never direct messages. Which
> channels? I can see ext-northwind, ext-blueharbor, deals and random.
>
> **Owner:** The two ext ones and deals. Since January.
>
> **Claude** *(previews `set_slack_channels`)***:** Hunter will import 3 Slack channels:
> ext-northwind (northwind.example), ext-blueharbor and deals, from 2026-01-01. Direct messages
> and group messages are never imported. OK?
>
> **Owner:** Yes. The export is in Downloads.
>
> **Claude** *(runs it, then `hunter_import` on the zip)***:** Done. 3 channels, 412 threads.
> 268 are linked to an account, 139 are not, and 5 match more than one account. 2 threads were
> very long and were cut at 300 messages. Nothing from 41 other channels or any direct message
> was read. The 139 unlinked are mostly in #deals. Want to tell me which customer some of them
> are about?
>
> **Owner:** Not now. Also load our product docs, the "docs" folder on the Desktop. They're for
> Route Planner. And this NPS export.
>
> **Claude** *(`hunter_import` with `kind` product_doc and `product` Route Planner)***:** 18 docs
> stored for Route Planner, 1 PDF skipped. Shall I pass the PDF's text? They're kept apart from
> what buyers said: they never count in your win and loss patterns.
>
> **Claude** *(`hunter_import` on the NPS file)***:** I couldn't tell which column is which. The
> headers are "Respondent", "How likely are you to recommend Lanternfly?" and "Why?". Score is
> the second and the text is "Why?"?
>
> **Owner:** Right.
>
> **Claude** *(imports again with `columns`)***:** 230 answers. 191 linked to an account, 39 not.
> "Respondent" wasn't kept. Shall I start reading? Slack first.
>
> *(Claude reads with `hunter_next_conversation` kind slack_thread and `hunter_record_facts`.)*
>
> **Claude:** 412 threads read. 96 facts saved. 14 refused: 11 quoted a teammate's message as
> the buyer's, 3 didn't match the text. New: 23 buying signals, 9 feature requests, 17
> strategies. They sit on accounts, so you'll see them on each customer, but they don't count
> in your win and loss patterns. To count a channel against a deal, tell me which deal it is.
>
> **Owner:** Actually, drop #deals. Too much internal noise.
>
> **Claude** *(previews `forget_source`)***:** Hunter will delete 152 threads from #deals and the
> 21 facts quoted from them, and take #deals off the channel list. This cannot be undone. The
> log keeps one line saying it happened, with these counts. OK?
>
> **Owner:** Yes.

## 12. Records and identity

Re-importing the same file, export or records changes nothing. This is the existing rule:
`put_source` keys a record by source, kind and id, and skips it when its content hash is
unchanged.

| What | Source | Record id |
|---|---|---|
| Slack thread | `slack` | `<channel_id>/<thread_ts>` |
| Slack day outside threads | `slack` | `<channel_id>/day/<YYYY-MM-DD>` |
| Product doc file | `product_docs` | `<folder>/<file name>`, as for conversations |
| Product doc record | the source Claude names | the record's own id |
| Feedback CSV row | `feedback` | the row's id, else a hash of its date, email or company, and text; prefixed by a short hash of the file's sorted headers |
| Feedback record | the source Claude names | the record's own id |
| Product | (object) | normalised name |

What follows from it:

- **Export, then connector,** fills the same threads, because both use source `slack` and the
  channel id. A message seen through both is stored once.
- **A newer export** of the same channels adds new threads and new replies. A thread whose
  messages changed becomes unread again, as a changed file does today.
- **Next month's feedback export** from the same tool updates the same rows, because its headers
  are the same. If the tool changes its columns, rows come in again as new. The result says how
  many were new, so a jump is visible.
- **A feedback row with no id** whose text is edited comes in as a new row. Ids avoid this.
- **A renamed Slack channel** keeps its id, so its threads stay the same threads. The approved
  list is matched by name, so the owner approves the new name.
- Linking is retried on every import, as for conversations today.

## 13. Privacy

Slack holds what people say when they think only their team is reading. The rule is: store the
text needed to check quotes, from the channels the owner named, and nothing else.

**Stored, in `hunter.db` in the workspace:**

- the approved channel list (names, ids, the account or deal named, the start date);
- for each thread: the channel id and name, each message's `ts`, speaker label, side and text;
- links to accounts, deals and contacts Hunter already held;
- for feedback: the subject, text, score, type and date of each row;
- for product docs: the text, title, date and file name;
- facts with their quotes, as today;
- in the event log: imports and actions with counts, the approved channel names, and a line
  for each forget. Never a message's text or a person's name.

**Never stored:**

- direct messages and group direct messages, from either route;
- channels the owner did not name, and messages before the `since` date;
- Slack user profiles: names, titles, photos, phone numbers, time zones, status;
- Slack user ids, and email addresses (read in memory to link a known contact, then dropped);
- files, attachments, images, reactions, edit history, bot and join messages;
- feedback columns that do not map;
- the HTML of product docs.

**What goes to Claude.** Reading a thread or a ticket sends its text into the chat, like any
conversation today. The privacy guide says so for Slack in plain words: if a channel must not
reach a model provider, do not name it.

**Deleting.** `forget_source` takes either a Slack channel name, or a source and kind (for
example `feedback` from one file's source, or a connector's source name). Its preview counts what
will go. Running it:

1. deletes the source records, the interactions built from them, their links, and every fact
   whose source record is one of them;
2. clears any contact `role` whose source was one of those records;
3. takes a Slack channel off the approved list;
4. logs one `forget` event with the counts;
5. checkpoints the write-ahead log and runs `VACUUM`, so the deleted text does not stay in the
   file's free pages.

Copies outside Hunter (a Time Machine backup, the export zip itself) are the owner's to delete.
The guide says so. Deleting the workspace folder still removes everything.

## 14. Error handling

Every error is a sentence the owner can read, through `plain_errors`, as today. A Slack, product doc
or feedback import that fails part-way stores nothing from that call.

| What goes wrong | What Hunter does |
|---|---|
| A folder or zip with no `channels.json` given as a Slack export | Not a Slack export. If `kind` was not set, it is imported as a folder, as today. A zip is refused: "This zip is not a Slack export: it has no channels.json." |
| `channels.json` or `users.json` not valid JSON | Refused: "The export's channels.json could not be read. Export it from Slack again." Nothing stored |
| A day file not valid JSON, or not a list | That file is listed under `not_imported` with the reason. The rest is imported |
| A message with no `ts` | Skipped and counted |
| A zip member over 20 MB uncompressed | Skipped, listed under `not_imported`. The zip is never extracted |
| An approved channel missing from the export | Listed under `channels_not_found`. Not an error |
| No approved channel list | Refused: "Name the Slack channels to import first." |
| A connector record from a direct message or an unapproved channel | Refused and counted under `refused_channel`, with the channel name. The rest of the call is imported |
| A thread over 300 messages or 30,000 characters | Cut at the cap, `cut_at` set, counted under `threads_cut` (§6) |
| A feedback CSV whose columns cannot be told | Listed under `not_imported` with its headers. Claude asks the owner and imports again with `columns` |
| `columns` naming a header the file lacks | Refused, naming the header and listing the ones the file has |
| A feedback CSV with no text column and no score column | Refused: nothing to store |
| A product doc import with no `product` and no `product:` line | Refused: "Name the product these docs are about." |
| A `.pdf` or other file in a docs folder, or a file over 2 MB | Listed under `not_imported` with the reason |
| A fact on a product doc | Refused with the reason in §7 |
| A buyer fact quoting a non-buyer Slack message, or spanning two messages | Refused with the reason in §6 |
| A `contact` on `buyer_role` that is not linked | The fact is stored. `role_not_set` gives the reason |
| The demo is on | Refused, as every real import is today |

## 15. Testing

All fixtures are invented, under `tests/fixtures/`, on `.example` domains. No real export, CSV
or doc is ever committed.

**Fixtures:**

- `tests/fixtures/slack_export/`: `channels.json` (ext-northwind, ext-blueharbor, deals,
  random), `groups.json`, `users.json` with invented people, `dms.json` with a `D…` folder,
  `mpims.json` with an `mpdm-…` folder, and day files with threads, replies, lone messages, an
  edit, a bot message, a join message and one malformed file. The DM, group DM, random channel
  and `users.json` profile fields each carry a unique sentinel phrase. Tests build the zip from
  this folder at run time, so no binary is committed.
- `tests/fixtures/feedback/`: `tickets.csv` (synonym headers), `nps.csv` (question headers),
  `reviews.csv` (no ids), `unknown.csv` (nothing maps).
- `tests/fixtures/product_docs/`: a Markdown doc, an HTML doc with a script and a nav block, a
  text doc with a `product:` line, all containing phrases a buyer might also say.

**Tests:**

- **DMs never imported.** Import the export with every channel name approved, including the DM
  and group DM folder names, then search the bytes of `hunter.db` and its WAL for the sentinels:
  none is found. The same through `hunter_add_records` with `im` and `mpim` records and `D…`
  ids. `set_slack_channels` refuses an `mpdm-` name.
- **Only named channels.** The random channel's sentinel is not in the file.
- **No profiles, no emails.** The `users.json` sentinels and the authors' email addresses are not
  in the file, except a contact's address that was imported as a contact before.
- **Linking rules,** one test each: the channel's named account, the authors' domain, the channel
  name as whole words (and `northwinds` not matching), a full domain in text, a company name in
  text not linking, two matches staying unlinked as ambiguous, and no account, contact or deal
  ever created by Slack or feedback. Feedback by email, domain and name.
- **Quote checks.** Each new fact type is stored with a true quote and refused with a changed
  one. In Slack: a buyer fact quoting a buyer message is stored; quoting `person 1` is refused;
  quoting across two messages is refused; `strategy` quoting `person 1` is stored. An author at a
  `team_domains` domain is `person N` even when an account has that domain.
- **`buyer_role` and contacts.** A linked contact gets `role`, with the interaction as its
  source; an unlinked one does not, and the fact is still stored; an imported role is not
  overwritten.
- **Seller text kept out of patterns.** Load the invented company, take `patterns`, `win_loss`
  for every dimension and `fact_tallies`, then import the product docs and try to record facts on
  them, and insert a fact on a product doc directly through SQL. All three results are
  unchanged, byte for byte. The product docs are not in `unread` or in the status's unread
  count.
- **Feedback stays out of won-vs-lost.** Feedback facts on accounts of won deals do not change
  `patterns`.
- **Idempotency.** Importing each fixture twice gives zero `new_or_changed` the second time. The
  same thread through the export and then the connector is one interaction. An edited message
  updates its thread and makes it unread.
- **Errors.** Every row of §14 has a test.
- **The cap.** A thread of 400 generated messages is cut at 300 with `cut_at` and counted.
- **Forget.** After `forget_source`, the channel's sentinels and its facts are gone from the
  database bytes, the channel is off the list, and one `forget` event holds the counts.
- **Tools.** `tests/test_mcp.py` still lists twenty-one names. The new parameters reach their
  functions.
- **No network.** The existing check that `src/hunter` opens no connection covers the new code.
- **Benchmark.** `analyze` changes, so `bench/run.py --seeds 20` is run and its numbers reported
  as printed. They should not move, since the benchmark has no product docs or feedback.

## 16. Docs that change

- `docs/connecting-your-data.md`: sections for Slack (naming channels, both routes, linking,
  labels, the cap), product docs and feedback, with the new synonym tables and `columns`.
- `docs/tools.md`: the parameter changes in §10 and the two new actions.
- `docs/facts-and-quotes.md`: nine types; the Slack buyer-side rule; no facts from product docs;
  `contact` on `buyer_role`.
- `docs/patterns-and-statistics.md`: which interaction kinds are buyer evidence (§9), and why
  feedback never reaches won-vs-lost.
- `docs/privacy-and-data.md`: §13, in its own Slack section, and how to forget.
- `docs/how-it-works.md`: the product object, the interaction kinds, nine fact types.
- `skills/hunter-onboard`: the three new sources, the channel list first, `columns` for unknown
  feedback layouts, PDFs through their text.
- `skills/hunter-read-calls`: the three new types, the speaker labels, the Slack rule,
  `contact` on `buyer_role`, reading one kind first.
- `skills/hunter-analyze`: that Slack threads linked only to an account, and all feedback, are
  not in won-vs-lost patterns, and why.
- `README.md`: "Slack, product docs and customer feedback as sources" leaves "Not built yet";
  "six fact types" becomes nine; the import rows in the tools table.
- `docs/roadmap.md`: the same item moves from "Not built" to "Built, not yet tried by anyone".
- `CHANGELOG.md` and `docs/known-issues.md`.
- **The website** (separate repository), once this ships: "More sources" leaves "Coming next",
  whose wording goes from four items to three, and the Ontology layer row names Slack, product
  docs and customer feedback alongside exports and transcripts. Published only with the owner's
  go-ahead at that moment.

## 17. Not in scope

- A live Slack connection held by Hunter, a Slack app or bot, or any write to Slack.
- Direct messages, in any form.
- Slack files and attachments, Slack Canvases, Huddles and their transcripts.
- PDF, Word or slide parsing. Claude passes their text.
- Crawling a product docs website. Docs come from files or from Claude.
- NPS or score analysis (averages, trends, score against outcome). The score is stored, and
  `hunter_sql` can count it.
- Lifting account-level facts to the account's deals for patterns.
- A buying-committee object or analysis.
- Using product docs in the GTM plan. That is Outreach O2; this sub-project stores them.
- Transcripts from a call-recorder connector through `hunter_add_records`. The onboarding skill
  mentions call recorders, but `hunter_add_records` takes no conversation kind today. That gap is
  noted, not closed here.
- Matching one Slack thread to one email thread about the same deal.

## 18. Risks

- **Slack is sensitive.** A channel named by mistake puts a team's private talk in the database
  and, once read, in the chat. The approval preview names every channel, and `forget_source`
  removes it. Hunter cannot stop the owner from naming the wrong channel.
- **The export format is not a published contract.** Slack can change its export layout. The
  reader fails loudly on what it cannot parse rather than guessing, and the fixtures pin what was
  tested.
- **Export coverage depends on the Slack plan.** Exports on some plans hold public channels only.
  Private channels then come only through the connector. The guide says so without naming
  which plans, since that can change.
- **Speaker sides rest on email addresses.** If neither route gives an author's email, every
  message is `person N` and no buyer fact can come from Slack. The import result counts
  buyer-side messages, so the owner sees it at once.
- **Exact linking leaves many threads unlinked,** above all in internal channels. Linking a
  channel to an account or deal in the approved list fixes a whole channel at once.
- **Reading cost.** Thousands of threads and tickets cost a lot of Claude's context and the
  owner's time. Reading one kind first, the `since` date and the cap help. Counts are only as
  complete as the reading: the status shows how many are unread.
- **Nine fact types dilute counts.** More types means smaller groups. Labels stay honest: small
  groups say "insufficient data".
- **Feedback skews to customers.** Feedback is kept out of won-vs-lost for that reason. Any
  later analysis of feedback must say it describes customers, not prospects.
- **Content-hashed feedback ids.** Rows with no id that are edited come back as new rows. The
  result counts new rows, so a jump is visible.
