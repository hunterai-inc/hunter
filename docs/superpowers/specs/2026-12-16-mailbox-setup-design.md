# Mailbox setup in the dashboard: design

Date: 2026-12-16. Branch: `mailbox-setup`. Version after: 0.2.0.

## Why

The owner tried to set up outreach and was told to:
- send six settings in chat;
- make a Google Cloud project;
- turn on the Gmail API;
- create a Desktop app OAuth client;
- download its file.

The files already in their Downloads were the wrong type. The owner's verdict: "this is still too difficult. it should be seamless and also not just gmail. instead of doing it in chat, it should be automatic through the dashboard."

## What the owner decided

1. **"Register both".** Hunter AI registers its own Google OAuth app and its own Microsoft Entra app, once, under Hunter AI's accounts. Pilots then click "Sign in with Google" or "Sign in with Microsoft". No pilot makes a Google Cloud client.
2. **"In the plugin code".** Google's desktop client ID and client secret ship in the public repo.
   - This is an explicit exception to "secrets live outside the repo".
   - Google says an installed app's client secret is not confidential.
   - Microsoft's app is a public client and has no secret.
3. **"Yes, build that".** The four sending steps move fully into the dashboard:
   - connect a mailbox;
   - save the sending details;
   - check the domain;
   - start sending.

   Fit checks and the plan keep their "Ask Claude" button. Running Claude in the background for them is a later, separate project.
4. **"Approve, then build it all".** Spec, plan and build run without stopping. Rulings are recorded below. Work stops before any push and before the owner's own Google and Microsoft registration.

## What the owner sees

The Setup page's checklist tab becomes a guided "Get ready to send" flow. It has four cards in order. A card is open while it is the first one not done; done cards collapse to one line, each with a Change link.

1. **Connect your mailbox.** Three buttons:
   - **Sign in with Google.** Hunter's local process opens Google's sign-in in the owner's default browser. The card shows "Waiting for you to sign in in your browser…" and checks every 2 seconds. On success it shows "Connected as you@company.com".
   - **Sign in with Microsoft.** The same flow, with Microsoft's sign-in.
   - **Other email.** A small form: email address and app password.
     - A link goes to that provider's "make an app password" page when Hunter knows it.
     - Hunter finds the server settings, tests sending and reading, and only then keeps the password.
     - If it cannot find the settings, the form shows host and port fields, prefilled where it can.
   - While Hunter's own app IDs are empty, the Google and Microsoft buttons are disabled with the note "Not available in this version yet." Other email still works.
2. **Your sending details.**
   - The name and address come from the mailbox. The address is fixed to the connected mailbox.
   - The time zone comes from the browser.
   - The daily limit is 20; the hours are 09:00 to 17:00.
   - The owner types a postal address.
   - Save goes through the existing preview and Confirm for `save_outreach_settings`.
3. **Sending domain.**
   - The domain check runs on its own right after the settings are saved, and again when the owner clicks Check again.
   - Each fail or info shows its plain fix (`how_to_fix`).
4. **Start sending.**
   - Preview and Confirm of `start_sender`, now allowed in the dashboard.
   - **Resume** (`resume_outreach`) is already allowed.

Fit checks and the plan stay as rows with "Ask Claude" buttons below the four cards.

## Architecture

### Mailbox kinds (new module `outreach/hunter_outreach/mailbox.py`)

One place knows which mailbox is connected and builds its sender.

- **The connection record.** The latest `mailbox_connected` or `mailbox_disconnected` event in Hunter's store.
  - Its payload: `{"kind": "google"|"microsoft"|"smtp", "address", "display_name", "client": "builtin"|"own"}`.
  - For `smtp` it also carries the public server settings: host, port, IMAP host and port, user name. It never carries the password.
- **Secrets stay in the keychain**, under service `hunter-outreach`:
  - Google token: `gmail-token:<address>` (unchanged).
  - Microsoft token: `microsoft-token:<address>`.
  - Password mailbox: `smtp-password:<address>`.
  - An own Google client: `gmail-client` (unchanged, for owners who connected with their own file).
- **`connected(s)`** replaces `setup.connected`. It is true when the record's address equals the saved settings' address and the kind's secret loads from the keychain.
- **Migration.** An existing Gmail setup has no record. It counts as `google` with `client: "own"` when `gmail-client` and the token exist, so 0.1.x owners keep sending.
- **`provider(s)`** returns a Sellbird `MailProvider`, or None. It replaces `setup.gmail`:
  - `google`: `GmailProvider`, with Hunter's own client or the owner's.
  - `microsoft`: `MicrosoftProvider`, with Hunter's Microsoft client ID and the `common` tenant.
  - `smtp`: `HunterImap`, below.
- **Hunter's app IDs** are constants in `mailbox.py`: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`. They are empty until the owner registers.

### Signing in (Google, Microsoft)

- `mailbox.sign_in(kind)` runs Sellbird's `run_auth_flow` in a thread.
  - Google uses Hunter's client; Microsoft uses tenant `common`.
  - There is no `expected_address`.
  - A `save` callback holds the token in memory. After the flow, Hunter reads the address with the provider's `authorized_address`, stores the token under that address, forgets any old `gmail-client` (so the built-in client is used), and logs `mailbox_connected`.
- Only one sign-in runs at a time. A second request while one is waiting is refused with "A sign-in is already waiting in your browser."
- The job's state is one of `idle`, `waiting`, `connected`, `failed`, with a sentence. It is kept in memory in the dashboard process.
- **The display name.** Microsoft reads it from Graph `/me` `displayName`. Google reads it from Gmail `users/me/settings/sendAs`, the entry marked `isPrimary` (allowed under `gmail.modify`). On any error it is blank.
- The owner's existing route, `outreach_connect_gmail` with their own client file, stays for chat. It logs a `mailbox_connected` record with `client: "own"`.

### Other email (password)

`mailbox.find_servers(address)` returns `{smtp_host, smtp_port, imap_host, imap_port, provider_name, app_password_url}`, or None. It tries, in order:

1. A small built-in table for the common providers:
   - gmail.com and googlemail.com;
   - icloud.com, me.com and mac.com;
   - yahoo.com;
   - fastmail.com;
   - zoho.com;
   - aol.com;
   - outlook.com, hotmail.com and live.com. These answer "use Sign in with Microsoft", because Microsoft turned passwords off.
2. Thunderbird's public autoconfig list: `https://autoconfig.thunderbird.net/v1.1/<domain>`.
3. The MX records' base domain against the same table and list. For example, an MX at `aspmx.l.google.com` means Google Workspace, so app password, Gmail servers. An MX at `*.mail.protection.outlook.com` means "use Sign in with Microsoft".

Only the domain is sent, never the address. The request uses Hunter's generic user agent.

`mailbox.connect_password(address, password, servers)` then:
- logs in over SMTP and checks the IMAP inbox, using `HunterImap.test_connection`;
- on success, puts the password in the keychain, then logs `mailbox_connected`;
- on failure, keeps nothing and answers with Sellbird's plain reason (`imap_problem`), for example "needs an app password".

### HunterImap (password-mailbox sending and reading)

`HunterImap` is a subclass of Sellbird's `SmtpImapProvider` with three changes:

- **`get_replies`** reads INBOX messages from the last 7 days with `SEARCH SINCE` and fetches them with `BODY.PEEK[]`. It never sets `\Seen`, so the owner's mail stays unread. Each message's `provider_id` is its IMAP UID with the folder's UIDVALIDITY. Hunter's reply handling already copes with seeing a message again, because Gmail and Microsoft also re-read 7 days.
- **`confirm_read`**: nothing to do. There is no cursor.
- **`thread_senders(thread_ref, to_email, since)`** is the follow-up guard. It searches INBOX for:
  - messages whose `In-Reply-To` or `References` header holds the first email's Message-ID;
  - messages `FROM` the recipient `SINCE` the day the first email went out.

  It returns the lower-cased From addresses. If it cannot search, it raises, and the follow-up waits. This is the same rule as Gmail.

### The sender

`sender.py` stops assuming Gmail:

- **`cycle()`** takes `mailbox.provider(s)`. Its pause sentence becomes "The mailbox is not connected, or its sign-in was lost. Connect it again in the dashboard's Setup."
- **`_thread_hold`** asks `mailbox.thread_senders(provider, item, first)`:
  - Gmail: the existing `sb.thread_senders`.
  - Microsoft: Graph `GET /me/messages?$filter=conversationId eq '<id>'&$select=from`, paged.
  - Password mailbox: `HunterImap.thread_senders`.
  - Any error means the follow-up waits.
- **The `email_sent` log** records the kind (`gmail`, `microsoft`, `smtp`) instead of always "gmail".
- **Names.** The `gmail_errors` setting key and the `gmail_error` event keep their names, so existing data reads the same. The owner-facing sentences say "the mailbox".

### Dashboard

New routes are signed-in pane only, using `_pane_only`, the same as preview and run. Each answers through `answer`.

| Route | Does |
|---|---|
| `POST /api/mailbox/sign-in` `{kind}` | Starts a Google or Microsoft sign-in job and returns its state. |
| `GET /api/mailbox/sign-in` | The job's state. |
| `POST /api/mailbox/servers` `{address}` | `find_servers`. |
| `POST /api/mailbox/password` `{address, password, smtp_host?, smtp_port?, imap_host?, imap_port?}` | `connect_password`. The password goes from the request to the test, then to the keychain. It is never logged, returned, or put in a preview. |
| `POST /api/mailbox/disconnect` | Forgets the kind's secret and logs `mailbox_disconnected`. The owner can then connect another. |
| `POST /api/domain/check` | `setup.check_domain`. |

Other dashboard changes:
- `ALLOWED` gains `start_sender`.
- After a Confirm of `save_outreach_settings`, the page calls `/api/domain/check` on its own.
- `api.setup_page` returns a `mailbox` object instead of `gmail`:
  - `{kind, address, display_name, connected, google_available, microsoft_available}`;
  - plus `sign_in`, the job's state.

  `SETUP_STEPS` becomes:
  - `mailbox` "Connect your mailbox";
  - `settings` "Your sending details";
  - `domain` "Sending domain";
  - `sender_started` "Start sending";
  - `checks` "Fit checks", which stays Ask Claude;
  - `target` "A plan or a target", which stays Ask Claude.
- **The in-chat MCP Apps view** has no browser-pane session. There, the mailbox card shows "Connect your mailbox in the dashboard window" and a button that asks Claude to open the dashboard.
  - Passwords are never typed into the in-chat view: its tool calls pass through the chat app.
  - The pane is where Claude Code shows the dashboard anyway (0.1.2).

### Settings

- `save_outreach_settings` now refuses an address that differs from the connected mailbox's: "Connect that mailbox first, in the dashboard's Setup." This only applies while a mailbox is connected. With none, it accepts any address, as today, so chat setup keeps working.
- In the dashboard, `outreach_status`'s step `gmail` is renamed `mailbox`. The status keeps a `gmail` key with the same value for one version, so older skills reading it still work.
- `report.owner_next` and the `mailbox` step's `next` line say: "Open the dashboard (say “open the Hunter dashboard”) and use Setup → Connect your mailbox." They no longer mention Google Cloud.

### Words for Claude

- The `hunter-outreach` skill's "Set up once" sends the owner to the dashboard's Setup for steps 1 to 3. It keeps the chat path, with the owner's own Google file, only as a fallback for an owner who asks.
- `docs/setup-outreach.md` is rewritten around the dashboard. It keeps an "Own Google client (advanced)" section.

## Errors: nothing fails open

| Situation | What happens |
|---|---|
| No keychain | Refused before any sign-in opens, using the existing `keychain.Unavailable` sentence. |
| The sign-in is cancelled, times out, or Google or Microsoft returns an error | The job is `failed` with a sentence. Nothing is kept. |
| The password test fails | Nothing is kept. The sentence comes from `imap_problem`. |
| The token is lost later | `connected` is false, sending pauses with the sentence above, and the Setup card reopens. |
| The thread cannot be read | That follow-up waits, with its reason. |
| Autoconfig is unreachable | The manual host and port fields show. Nothing is guessed silently. |
| The address is on Microsoft 365 | The page says to use Sign in with Microsoft, and the password form is not submitted. |

## Testing

All tests come first and run offline.

- `mailbox.py`:
  - the connection record, including migration from 0.1.x;
  - `connected` for each kind;
  - `provider` for each kind;
  - `sign_in` with a fake `run_auth_flow` and `authorized_address`;
  - `find_servers` with a fake HTTP client and fake MX answers: table hit, autoconfig hit, MX to Google, MX to Microsoft, nothing found;
  - `connect_password`: success, and failure that keeps nothing.
- `HunterImap` against a fake `imaplib.IMAP4_SSL`:
  - it uses `BODY.PEEK[]` and `SINCE`, never `UNSEEN` and never `\Seen`;
  - `thread_senders` finds a reply by header and by sender, and raises when the search fails.
- Microsoft thread senders with an `httpx.MockTransport`.
- `sender.cycle` and `_thread_hold` with a fake provider of each kind. The existing Gmail tests stay green.
- Dashboard routes:
  - pane only (403 otherwise);
  - the password never appears in any response or event;
  - one sign-in at a time;
  - `start_sender` preview and run allowed;
  - the domain check route.
- `test_dashboard_render.py`: the four cards, Google and Microsoft disabled while the IDs are empty, and the in-chat view's "connect in the dashboard window".
- Settings refuse an address that differs from the connected mailbox.
- Both full suites pass, `claude plugin validate .` passes, and a click-through runs in the browser pane with a fake password-mailbox server.

## Rulings (decided without asking; cost if wrong)

1. **Connect the mailbox before saving settings**, so the details can be prefilled. Chat setup keeps working in either order. *Cost if wrong:* the card order changes. Small.
2. **Password-mailbox reading never marks mail read.** It re-reads 7 days and relies on Hunter's existing de-duplication. Sellbird's provider marked mail seen, which would hide replies from the owner, and could lose an opt-out if Hunter stopped mid-read. *Cost if wrong:* more IMAP traffic than needed. Small.
3. **Passwords are typed only in the browser-pane dashboard**, never in the in-chat view, because the view's calls pass through the chat app. *Cost if wrong:* owners in Claude's chat tab need one extra click to open the pane.
4. **One mailbox per workspace.** Sellbird's several-inbox rotation is not used. *Cost if wrong:* a later project adds rotation.
5. **No preview and Confirm for connecting a mailbox.** Signing in, or typing a password only the owner knows, is itself the owner's act, as in Sellbird. *Cost if wrong:* Claude driving the pane could click Sign in, but Google's or Microsoft's page still needs the owner.
6. **Hunter's app IDs are constants**, empty until the owner registers. Filling them in is a code change and a version bump. *Cost if wrong:* a per-owner override is added later.
7. **The Thunderbird autoconfig lookup sends the domain only.** Owners on a custom domain can type the servers instead. *Cost if wrong:* the domain is visible to Mozilla's server. The owner's address is never sent.

## Not in this project

- Fit checks and the plan in the dashboard (background Claude).
- Several sending inboxes.
- Google's app verification (the CASA assessment).
- Microsoft publisher verification.
- The owner's registration itself: a guided walkthrough after the build.

## The owner's registration (after the build)

**Google Cloud**, under Hunter AI's account:
1. Create a project.
2. Turn on the Gmail API.
3. Set up the consent screen as External, with app name "Hunter", the support email, the website and privacy policy links, and the scope `gmail.modify`. Publish it to Production, so sign-ins do not expire after 7 days. It stays unverified, with a 100-user cap.
4. Create an OAuth client of type Desktop app.
5. Put its ID and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

**Microsoft Entra:**
1. Create a new registration with "Accounts in any organizational directory and personal Microsoft accounts".
2. Add the platform "Mobile and desktop applications" with redirect `http://localhost:8766`.
3. Allow public client flows.
4. Add the delegated permissions `Mail.ReadWrite`, `Mail.Send`, `User.Read` and `offline_access`.
5. Put its Application ID in `MICROSOFT_CLIENT_ID`.

Then bump the version and push, on the owner's go-ahead.

Two of these steps need things outside the code:
- Google's consent screen in Production needs a privacy policy page on the website. Writing it is part of the walkthrough.
- A Google Workspace or Microsoft 365 admin can block unverified apps for their organization. Pilots in such organizations use Other email, or ask their admin.
