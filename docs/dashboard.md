# Dashboard

Hunter's dashboard shows outreach and your deals in one place, beside the chat. It runs on this computer only,
reads the same records the chat reads, and changes nothing until you press **Confirm**.

## Opening it

Say "open the Hunter dashboard" (or "show me my leads", "let me approve the emails"). Claude calls
`outreach_dashboard`, which starts the dashboard if it is not running and gives Claude a sign-in link to open in its
browser pane. The link works once, within two minutes. Opening it signs that pane in for 12 hours. You can also
open the link in your own browser on this computer.

"What's waiting for me?" shows a small card in the chat (`outreach_show_today`): emails to approve, replies to sort,
emails held, today's sends against today's limit, and the top three leads by need. Its **Open dashboard** button asks
Claude's app to open the dashboard. A chat app that shows no cards gives the same as text.

Where the card has been checked: it has not been confirmed that the card's buttons work in Claude Code. The text
answer always works there, and "open the Hunter dashboard" always opens the dashboard.

## The pages

| Page | What it shows | What you can do there |
|---|---|---|
| Home | Pipeline (open deals' value and count), win rate (won of decided, or "not enough data" under 5 decided), won, overdue deals; what needs you; today's sends and limit; the top five leads by need with one quote; the strongest win and loss patterns with their labels | Follow a link to the page that needs you |
| Outbound | The approved plan: segments, angles, each arm's counts, chance and label, the caveat; every company search and list import; lines to ask Claude | Copy a line into the chat |
| Sequences: Outgoing | Every email waiting for approval, grouped by company, with its arm and the company's need tier | Approve selected emails |
| Sequences: Replies | Replies waiting to be sorted, as text, and the ones sorted | Sorting stays in chat in this version |
| Sequences: Reports | Contacted, and the reply, interested, opt-out and bounce rates, each with its denominator; the same by plan arm, with the caveat; results by angle; need results by tier | — |
| Accounts | The companies found, ranked: fit first, then need evidence. Filter by fit and need tier; the sidebar search finds a name or domain. A row opens the company: its fit checks and need evidence with quotes and links, its people, emails, replies, pages read and history | — |
| People | Everyone found, with company, title, address grade, and whether they were emailed and replied | — |
| Opportunities | Open deals with stage, value, close date, and Hunter's estimated chance with its interval, tier and label, or "not enough data" | — |
| Setup | The setup steps and where to do each; the sending settings; Gmail; the sending domain's last check; need signals; fit checks; sending on or paused | Save sending settings and need signals; pause and resume sending |

The sidebar names the workspace. The invented company of the demo reads "Demo — invented data".

## What it can change

Four things, each the same way the chat does them: approving emails, saving the sending settings, saving need
signals, and resuming sending. The dashboard asks Hunter for a preview, shows its sentence of what will happen (for a
batch, every email in it, who is left out and why, and the split between the plan's arms), and runs it only when you
press **Confirm**. The run is recorded as yours (`owner-dashboard`). A preview works once and for 30 minutes.

**Pause sending now** acts at once, as "pause outreach" does in the chat, on the workspace the sender sends from.

Everything else stays in chat: connecting Gmail (it needs the sign-in file from Google Cloud), checking the sending
domain, changing the fit checks, making a plan, finding companies and people, drafting, and sorting replies.

Claude's instructions say never to press **Confirm**, **Approve** or **Resume** in the dashboard itself: those
clicks are yours. The pane is your session, so check what you confirm.

## Sign-in and safety

- It listens on `127.0.0.1` only, port 5577 or the next free one up to 5599. It answers only to the names
  `127.0.0.1`, `localhost` and `[::1]`, and refuses requests from other sites.
- Every request except the page itself needs a session. Sessions come only from one-use sign-in codes, which only
  Hunter's own outreach process can make, with a token kept in `<workspace>/outreach/dashboard-token` (readable by
  your user account only).
- Before Hunter asks a dashboard for a sign-in code or stops it, the dashboard must answer a fresh random challenge
  with a proof made from that token, its own port and its id. Another program on the port, or one that passes the
  challenge on to a dashboard on another port, cannot make that proof and never sees the token.
- Text from websites, replies, imports and Wikidata is shown as text, never run as part of the page.
- It stops by itself after two hours with no request. Its address is in `<workspace>/outreach/dashboard.json` and
  what it prints in `<workspace>/outreach/dashboard.log`.

Like any program on your computer, it does not protect against other software already running as your user
account, which can read your files directly.
