---
name: hunter-onboard
description: Set up Hunter with a business's sales data. Use when the person wants to connect, plug in, import or load their CRM, HubSpot, Salesforce, exports, call transcripts, emails, Slack channels, product docs, customer feedback, another outbound tool's results (Instantly, Smartlead, lemlist, Apollo, HubSpot sequences), inbound leads or Sellbird into Hunter, asks to "set up Hunter", or asks to see a demo.
---

# Set up Hunter with a business's data

The person is probably not technical. Never ask them to open a terminal, run a command or
edit a file. You do those things with Hunter's tools, and you tell them in plain words what
happened.

1. Call `hunter_status` and read its `next` line. If the demo is on (`demo` is true) and
   they want to load their own data, call `hunter_demo` with action `stop` first.
2. If they only want to see what Hunter does, call `hunter_demo` and walk them through the
   summary. Say clearly that the company is invented.
3. Otherwise ask what they have, and load it in whichever of these ways fits:
   - **Files.** CSV exports of deals, companies and contacts, and call or email transcripts
     (`.md` or `.txt`). Call `hunter_import` with the file or folder.
   - **A connector they have already added to Claude** (HubSpot, a CRM, a help desk).
     Pull the records with that connector's own tools and pass them to `hunter_add_records`,
     at most 200 per call, keeping each record's own field names and id. After the last
     batch, compare `total_from_this_source` with the count the connector reports, and tell
     the person if they differ. For more than about 2,000 records, suggest an export file.
   - **Call recordings.** Hunter takes transcripts as files, not as connector records. Ask the
     person to download them from their call recorder as `.md` or `.txt` files into one folder,
     then call `hunter_import` with that folder.
   - **Slack.** Ask which channels to import, and their own email domains. Say that Hunter
     never imports direct messages. Preview `set_slack_channels` with `hunter_preview_action`,
     show its sentence, and run it only after a clear yes. Then call `hunter_import` on the
     export (the `.zip` or its folder), or pass messages from their Slack connector with
     `hunter_add_records`, kind `slack_message`, from those channels only. If a channel is
     about one deal, name it as that channel's `deal`: only then can what was said there count
     against that deal's outcome.
   - **Product docs.** Call `hunter_import` with the folder, `kind` `product_doc` and `product`
     set to what the docs are about. For a PDF it lists, read the PDF yourself and pass its text
     with `hunter_add_records`, kind `product_doc`. Say that docs never count as what a buyer said.
   - **Customer feedback.** Call `hunter_import` on the CSV. If it comes back under
     `not_imported` with its `headers`, ask the person which column holds the score and which
     the text, then import it again with `columns`, such as
     `{"score": "How likely are you to recommend us?", "text": "Why?"}`. From a help desk or
     survey connector, pass records with kind `feedback`, each with its own id.
   - **Another outbound tool's results** (Instantly, Smartlead, lemlist, Apollo, HubSpot
     sequences). Ask them to export the campaign or its leads as CSV, then call `hunter_import`
     with the file. Read back the layout the result names. For every column under `unknown`
     and every value under `unreadable`, ask what it is; never guess. If two layouts match, ask
     which tool it came from and import again with `layout`; for a tool Hunter does not list,
     use `kind` `outbound` with `layout` `generic`. Say that opens are never read, and that
     anyone who unsubscribed or bounced is now on do-not-contact.
   - **Inbound leads** (form fills, demo requests, signups). Call `hunter_import` with `kind`
     `inbound`. For each outcome under `unreadable`, ask what it means, then import again with
     `outcomes`, such as `{"pending review": "nothing decided"}`. Read out the `warning` about
     companies that may be counted twice.
   - **Sellbird.** Call `hunter_connect_sellbird`. If it cannot find Sellbird, ask where
     Sellbird is installed and pass that folder.
4. Call `hunter_status` again. Report in plain words:
   - how many deals, and how many are won, lost and open;
   - how many accounts, contacts and conversations;
   - every gap it lists, with what fixes it.
5. For each file under `not_imported`, ask what it holds, then import it again alone with
   `kind` set to `deal`, `account` or `contact`.
6. For conversations that are not linked, explain the fix: a first line in the file such as
   `deal: <the deal's name>`. Add those lines yourself only if the person tells you which
   deal each file belongs to. Never guess a link.
7. If there are fewer than about 20 closed deals, say that patterns will mostly come back as
   "insufficient data" until there are more.

Then offer the next step: reading the conversations (`hunter-read-calls`).

Hunter never writes to a CRM. Only the outreach skill sends email, and only what the person approved.
