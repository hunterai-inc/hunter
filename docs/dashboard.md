# Dashboard

Hunter's dashboard shows outreach and your deals in one place. Where your Claude app shows interactive views (MCP
Apps), it opens inside the chat, with a button to make it full screen. Elsewhere it opens in Claude's browser pane.
Both read the same records the chat reads, look the same, and change nothing until you press **Confirm**. Each comes
in light and dark: inside Claude it follows the app's theme, in the browser pane your computer's.

## Opening it

Say "open the Hunter dashboard" (or "show me my leads", "let me approve the emails"). Claude calls
`outreach_dashboard`.

- **Inside Claude.** When the Claude app says it can show MCP Apps, the answer is the dashboard itself, in the chat,
  and a few lines of text with what waits for you. There is nothing to start, no port and no sign-in link: every
  click in the view goes to Hunter as a call only the view is meant to make (one of four app-only tools, which a chat
  app that follows MCP Apps does not show Claude's model). Hunter refuses those calls from a chat app that did not
  say it can show views. Hiding them from the model is the chat app's job, not Hunter's: see "If a chat app shows
  the view's tools to Claude" below.
- **In the browser pane.** Everywhere else (Claude Code, in the terminal or in the desktop app's Code tab), or when you ask for the browser,
  Claude starts the dashboard on this computer if it is not running and opens a sign-in link in its browser pane. The
  link works once, within two minutes. Opening it signs that pane in for 12 hours. You can also open the link in
  your own browser on this computer.

If a chat app shows the view but does not pass its clicks on to Hunter, the view says so after a few seconds and
offers to ask Claude to open the dashboard in the browser pane instead.

The sign-in link is an approval capability: whoever drives the signed-in pane can approve emails, save settings and
need signals, and resume sending there. Claude's instructions tell it never to press **Confirm**, **Approve** or
**Resume** itself, but that is an instruction, not a lock. So `outreach_dashboard` is marked like `outreach_run`: a
chat app that asks before consequential tools asks before it opens the dashboard. There is one dashboard per
workspace; asking again reuses it.

"What's waiting for me?" shows a small card in the chat (`outreach_show_today`): emails to approve, replies to sort,
today's sends against today's limit, how many emails the sender is holding (when any are), and the top three leads
by need. Its **Open dashboard** button opens the dashboard: a link in the browser pane, or, where the app shows the
dashboard itself, a message asking Claude to open it. A chat app that shows no cards gives the same as text.

## Where it has been checked

- The view inside Claude has been checked in a stand-in host (a test page that frames it as a chat app does, with
  scripts only and no same origin) against Hunter's real outreach server: every page, full screen, a theme change,
  Ask Claude and approving emails through **Confirm**. It makes no request of any kind. A stand-in host is not a
  Claude app: what follows says where it has, and has not, been seen in one.
- The Claude Code terminal shows no MCP Apps. There, "open the Hunter dashboard" always opens the browser pane.
- The desktop app's Code tab loads the plugin and shows MCP App views, but it did not pass the view's clicks on to
  Hunter (checked on 2026-12-16 with Claude Code 2.1.347): Hunter's log showed `outreach_dashboard` and no call from
  the view. So when Claude Code starts Hunter (it sets `CLAUDECODE=1`), "open the Hunter dashboard" opens the
  browser pane, even where the view could be shown. If a view still says it cannot reach Hunter, it shows what the
  chat app answered, or that it answered nothing. The today card's text answer always works.
- Cowork loads the plugin's servers when the session runs on this computer. Whether it shows the view, and passes its
  clicks on, has not been tested.
- The browser-pane dashboard has been checked on macOS only. Where Python has no POSIX file locks (Windows), Claude
  says the dashboard is not available on this computer yet, and every other outreach tool still works.
- Claude Desktop's chat does not load a plugin's own servers, and the Hunter desktop extension holds only Hunter's
  brain, not outreach. So the chat in Claude Desktop does not show the dashboard yet: use the Code tab, or the
  browser pane.
- To check it yourself in the Code tab: say "open the Hunter dashboard". It should open in the browser pane beside
  the chat; click **Accounts** in its sidebar (the page should change); open **Sequences**, select an email and press
  **Approve**, then **Cancel** in the dialog (nothing is approved). In another chat app that shows the view, check
  the view the same way. Then ask Claude to list the tools of Hunter's outreach server: none of them may start with
  `hunter_app_`. If one does, that chat app shows the view's tools to Claude; read the next section.

### If a chat app shows the view's tools to Claude

The four app-only tools are marked `visibility: ["app"]`, which tells the chat app to keep them from its model. Hunter
cannot check that it does: a call from the view and a call from the model arrive the same way. If a chat app lists
them to Claude anyway, this is what still holds:

- The three that change something (`hunter_app_preview`, `hunter_app_run`, `hunter_app_pause`) are marked
  destructive, so a chat app that asks before consequential tools asks you before Claude's call goes through.
- `hunter_app_run` needs the action named, and runs only a preview `hunter_app_preview` made. A preview made in chat
  is refused there (it runs only through `outreach_run`, after you said yes in chat), and `outreach_run` refuses a
  preview the dashboard made. So an approval is never recorded as the dashboard's unless the dashboard's preview was
  run, and never as yours (`you`) unless chat's was.
- Every preview is still single-use, bound to the exact emails, recipients and times it showed, and the sender still
  runs its six send checks on each email.

What does not hold: Claude could make a view preview and run it without the dialog ever being on your screen,
recorded as `dashboard (in Claude)`. That is no more than Claude can do in chat with `outreach_run`, which its
instructions say to run only after your yes. Check the Sequences pages and the outreach status, which show every
approval and who made it.

## The pages

| Page | What it shows | What you can do there |
|---|---|---|
| Home | Four numbers: pipeline (open deals' value and count), win rate (won of decided; under 5 decided the rate reads "—" and says "too few for a rate"), won, and overdue deals. Then the top five leads by need, each with the quote that goes with its tier (a need sign seen for Strong or Some, the words that say the need may already be met for that tier, a dash otherwise). Then three cards: Needs you, with your next step in plain words; Today, with today's sends against the limit; Insights, the strongest win and loss patterns with their labels | Pipeline and Overdue open Opportunities; a lead opens its company; a row in Needs you opens the page that needs you |
| Outbound | The approved plan: its plan groups with their counts, chance and label, the segments, the angles, the caveat, and Hunter's suggestions in plain words; every company search and list import | Write what to look for next; it goes to Claude |
| Sequences: Outgoing | A strip with Gmail, today's sends against the limit, and how many emails are held. A To do card: emails to approve, replies to sort, and "Scheduled, next 7 days", which starts with "Due now" (emails whose earliest time is today or has passed). Every email waiting for approval, grouped by company with its need tier, and its plan group when it has one. The "Earliest send" column names your sending zone once; a time already passed reads "As soon as approved", and the email's sheet and the approval dialog say the same, with the time it had. Each row shows the subject; opening it reads that one email whole in a sheet over the page | Approve selected emails, at most 50 at once (more are approved in steps; the dialog shows each one in full) |
| Sequences: Held | Approved emails the sender is holding, each with its company and the reason (for example, the email before it has not been sent) | Open one to see it and its company (ask Claude to cancel one) |
| Sequences: Replies | Replies waiting to be sorted, as text labelled "Their reply, as received" (the oldest 200, saying how many wait in all when there are more), and the ones sorted | Sorting stays in chat in this version |
| Sequences: Reports | Contacted, and the reply, interested, opt-out and bounce rates, each with its count ("3 of 40 contacted"); each plan group's reply rate from Hunter, with the caveat; results by angle; need results by tier and by signal: companies emailed with a decided answer, how many were interested, the rate with its denominator, the same for the rest, and the label. With nobody contacted yet it says so once. How each rate is counted is behind an (i) button | — |
| Accounts | The companies found, ranked: fit first, then need evidence ("N of M seen", counting need signals only; a sign that the need may already be met is shown apart). One row of controls: search, the fit chips (a Fit menu in a narrow view), Need and Columns. A thin bar shows the need tiers of the companies in view. A row opens the company: its fit checks and need evidence with quotes and links, its people, emails, replies, pages read and history | Search, filter by fit and need tier, and choose which columns show |
| People | Everyone found, newest first, 50 a page, with company, title, address grade, and whether they were emailed and replied. Hunter filters (All, Emailed, Replied, Address not checked) and searches (name, company or address) over everyone; each filter's count is over everyone. A row opens the person's company when Hunter has a page for it; a row without one stays plain | — |
| Opportunities | Open deals with stage, value, close date, and Hunter's estimated chance with its interval, tier and label, or "Not enough data"; how many are open and how many are past their close date. A row opens the deal's company when Hunter has a page for it (a company outreach found); a deal imported from a CRM alone stays a plain row | Show only the overdue deals |
| Setup | Four tabs. Checklist: the setup steps, how many are done and where to do each, and the cold email checklist. Sending, as four cards in order. Connect your mailbox: sign in with Google or Microsoft, or use Other email with an app password; a card named Set up Google sign-in (or Microsoft) shows the steps to make your own sign-in app, about 5 minutes and no approval from Google or Microsoft. Sending details, mostly filled in from the mailbox, with the time zone and currency as lists. The sending domain's check, run on its own. Start sending, with one status (paused, "Not sending yet" with the first missing step, or "Sending is on"). Passwords are typed only in the dashboard window, never in chat. Need signals. Fit checks | Connect or disconnect a mailbox; save sending settings and need signals; pause and resume sending |

The sidebar names the workspace: your sending name from the settings, or "Your workspace" before they are saved.
The invented company of the demo reads "Demo — invented data". It never shows the workspace id. The bell beside it
counts what needs you, the same number as the Needs you badge on Home: each email to approve, each reply to sort,
each held email, and 1 for a missing setup step, on whichever page the dashboard opens. Pressing it opens Home with
Needs you in view.

Amounts carry a currency only when you choose one in the sending settings (a three-letter code such as USD);
otherwise they are plain numbers, said as a value ("value of 3 open deals", "Value (as imported)"). Dates and
times are in the time zone saved in the sending settings. The daily limit takes digits only: "1e1", "20.0" or "+20"
is refused before any preview. ⌘K (Ctrl K) searches pages and companies.

A rate with too few behind it is never shown. A big number reads "—" with its count beside it; a table gives the
count alone, such as "2 of 6". Hunter counts every number over the whole set, not over the rows a page was sent.

## What it can change

Four things, each the same way the chat does them: approving emails, saving the sending settings, saving need
signals, and resuming sending. The dashboard asks Hunter for a preview, shows its sentence of what will happen (for a
batch, every email in it, who is left out and why, and the split between the plan's groups), and runs it only when
**Confirm** is pressed. One approval covers at most 50 emails; Hunter refuses more, and the page says so before you
try: with more selected, Approve keeps its count but does not approve, and a line under the filter bar, in view at
every width, says how many to untick. Making the preview changes nothing: the only thing it stores is the preview itself, which
binds what Confirm runs. (The plan's guardrails run in the sender's cycle, not when the approve dialog opens.) A
preview works once and for 30 minutes, and only where it was made: the view's in the view, the pane's in the pane,
chat's in chat.

Hunter cannot tell who pressed Confirm, so it does not record it as yours. A run from the browser pane is logged with
the actor `dashboard (pane)`, and a run from the view inside Claude with `dashboard (in Claude)`; approved emails
carry the same mark in the outreach records, where chat's approvals are marked `you`. The sender sends all three, and
holds any of them whose text, recipient or time changed after the approval.

**Pause sending** acts at once, as "pause outreach" does in the chat, on the workspace the sender sends from. It shows
only once something can send: Gmail connected, the settings saved and the sender started.

If Hunter does not answer a change in time, the dashboard says it may have gone through, and reads the page again so
you can check before you try again.

Everything else stays in chat: changing the fit checks, making a plan, finding companies and people, drafting, and sorting replies.

Whoever drives the pane can press **Confirm**. Claude's instructions say never to press **Confirm**, **Approve** or
**Resume** in the dashboard itself: those clicks are yours. Nothing but that instruction stops it, so check what was
confirmed: the Sequences pages and the outreach status show every approval.

## Sign-in and safety

- Inside Claude there is no server, port or sign-in: the view is one self-contained page that the chat app runs in
  its sandbox, and it reaches Hunter only through four app-only tools (`hunter_app_page`, `hunter_app_preview`,
  `hunter_app_run`, `hunter_app_pause`). Chat apps that follow MCP Apps should never show those tools to Claude's
  model, and Hunter leaves them (and the view itself) out of the lists, and refuses the tools, for a chat app that did
  not say it can show views. A preview is still single-use, bound to what it showed, and run only where it was made.
  The view's content policy allows no fetch, image, script, style or font from outside; like any page, it cannot
  stop the frame from being sent to another address, which the chat app's own frame policy normally prevents.
- The view can post a message to the chat only when you press an **Ask Claude** button. A company's name in such a
  message is in curly quotes, marked as outside text.
- It listens on `127.0.0.1` only, port 5577 or the next free one up to 5599. It answers only to `localhost` and
  loopback addresses (such as `127.0.0.1` and `[::1]`), and refuses requests from other sites.
- Every request except the page itself, its files, its icon and its id check needs a session. Sessions come only
  from one-use sign-in codes, which only Hunter's own outreach process can make, with a token kept in
  `<workspace>/outreach/dashboard-token` (readable by your user account only). That token makes sign-in codes and
  nothing else: it cannot preview or confirm a change.
- Removing the token file signs every tab out: the running dashboard notices at its next request, or within a
  minute, and stops. The next "open the Hunter dashboard" makes a new token and a new dashboard.
- One dashboard per workspace: while one runs it holds `<workspace>/outreach/dashboard.lock`, and a second one
  exits at once.
- Before Hunter asks a dashboard for a sign-in code or stops it, the dashboard must answer a fresh random challenge
  with a proof made from that token, its own port and its id. Another program on the port, or one that passes the
  challenge on to a dashboard on another port, cannot make that proof and never sees the token.
- Text from websites, replies, imports and Wikidata is shown as text, never run as part of the page, with a short
  label saying where it came from, such as "Their reply, as received".
- It stops by itself after two hours with no signed-in request. Its address is in `<workspace>/outreach/dashboard.json` and
  what it prints in `<workspace>/outreach/dashboard.log`.

Like any program on your computer, it does not protect against other software already running as your user
account, which can read your files directly.
