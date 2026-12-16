# Dashboard

Hunter's dashboard shows outreach and your deals in one place, beside the chat. It runs on this computer only,
reads the same records the chat reads, and changes nothing until you press **Confirm**.

It has been checked on macOS only. Where Python has no POSIX file locks (Windows), Claude says the dashboard is not
available on this computer yet, and every other outreach tool still works.

## Opening it

Say "open the Hunter dashboard" (or "show me my leads", "let me approve the emails"). Claude calls
`outreach_dashboard`, which starts the dashboard if it is not running and gives Claude a sign-in link to open in its
browser pane. The link works once, within two minutes. Opening it signs that pane in for 12 hours. You can also
open the link in your own browser on this computer.

The link is an approval capability: whoever drives the signed-in pane can approve emails, save settings and need
signals, and resume sending there. Claude's instructions tell it never to press **Confirm**, **Approve** or
**Resume** itself, but that is an instruction, not a lock. So `outreach_dashboard` is marked like `outreach_run`: a
chat app that asks before consequential tools asks before it opens the dashboard. There is one dashboard per
workspace; asking again reuses it.

"What's waiting for me?" shows a small card in the chat (`outreach_show_today`): emails to approve, replies to sort,
today's sends against today's limit, how many emails the sender is holding (when any are), and the top three leads
by need. Its **Open dashboard** button asks
Claude's app to open the dashboard. A chat app that shows no cards gives the same as text.

Where the card has been checked: it has not been confirmed that the card's buttons work in Claude Code. The text
answer always works there, and "open the Hunter dashboard" always opens the dashboard.

## The pages

| Page | What it shows | What you can do there |
|---|---|---|
| Home | Pipeline (open deals' value and count), win rate (won of decided, or "not enough data" under 5 decided), won, overdue deals; what needs you, and your next step in plain words; today's sends and limit; the top five leads by need, each with the quote that goes with its tier (a need sign seen for Strong or Some, the words that say the need may already be met for that tier, none otherwise); the strongest win and loss patterns with their labels | Follow a link to the page that needs you |
| Outbound | The approved plan: segments, angles, each arm's counts, chance and label, the caveat; every company search and list import; lines to ask Claude | Copy a line into the chat |
| Sequences: Outgoing | Every email waiting for approval, grouped by company, with its arm and the company's need tier | Approve selected emails |
| Sequences: Held | Approved emails the sender is holding, each with its company and the reason (for example, the email before it has not been sent) | — (ask Claude to cancel one) |
| Sequences: Replies | Replies waiting to be sorted, as text, and the ones sorted | Sorting stays in chat in this version |
| Sequences: Reports | Contacted, and the reply, interested, opt-out and bounce rates, each with its denominator; the same by plan arm, with the caveat; results by angle; need results by tier and by signal: companies emailed with a decided answer, how many were interested, the rate with its denominator, the same for the rest, and the label | — |
| Accounts | The companies found, ranked: fit first, then need evidence ("N of M need signs seen", counting need signs only; a sign that the need may already be met is shown apart). Filter by fit and need tier; the sidebar search finds a name or domain. A row opens the company: its fit checks and need evidence with quotes and links, its people, emails, replies, pages read and history | — |
| People | Everyone found, with company, title, address grade, and whether they were emailed and replied | — |
| Opportunities | Open deals with stage, value, close date, and Hunter's estimated chance with its interval, tier and label, or "not enough data" | — |
| Setup | The setup steps and where to do each; the sending settings; Gmail; the sending domain's last check; need signals; fit checks; sending on or paused | Save sending settings and need signals; pause and resume sending |

The sidebar names the workspace. The invented company of the demo reads "Demo — invented data".

## What it can change

Four things, each the same way the chat does them: approving emails, saving the sending settings, saving need
signals, and resuming sending. The dashboard asks Hunter for a preview, shows its sentence of what will happen (for a
batch, every email in it, who is left out and why, and the split between the plan's arms), and runs it only when
**Confirm** is pressed. Making the preview changes nothing: the only thing it stores is the preview itself, which
binds what Confirm runs. (The plan's guardrails run in the sender's cycle, not when the approve dialog opens.) A
preview works once and for 30 minutes.

Hunter cannot tell who pressed Confirm in a pane, so it does not record it as yours. The run is logged with the
actor `dashboard (pane)`, and approved emails are marked `dashboard (pane)` in the outreach records, where chat's
approvals are marked `you`. The sender sends both.

**Pause sending now** acts at once, as "pause outreach" does in the chat, on the workspace the sender sends from.

Everything else stays in chat: connecting Gmail (it needs the sign-in file from Google Cloud), checking the sending
domain, changing the fit checks, making a plan, finding companies and people, drafting, and sorting replies.

Whoever drives the pane can press **Confirm**. Claude's instructions say never to press **Confirm**, **Approve** or
**Resume** in the dashboard itself: those clicks are yours. Nothing but that instruction stops it, so check what was
confirmed: the Sequences pages and the outreach status show every approval.

## Sign-in and safety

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
- Text from websites, replies, imports and Wikidata is shown as text, never run as part of the page.
- It stops by itself after two hours with no signed-in request. Its address is in `<workspace>/outreach/dashboard.json` and
  what it prints in `<workspace>/outreach/dashboard.log`.

Like any program on your computer, it does not protect against other software already running as your user
account, which can read your files directly.
