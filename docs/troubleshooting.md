# Troubleshooting

Hunter's errors are plain sentences. Most of them say what to do. This page lists the ones
you are most likely to see, by what Claude tells you, and what fixes each.

No company has used it yet, so this list comes from the code and the
tests, not from support requests. If you hit something that is not here, please
[open an issue](https://github.com/hunterai-inc/hunter/issues/new/choose) and leave out real
names, email addresses and company data.

## Installing

**The Claude Desktop extension file is not on the releases page.** No release is published
yet. The file can be built from a checkout by a developer; see
[CONTRIBUTING.md](../CONTRIBUTING.md).

**The Claude Code plugin is installed but Hunter's tools do not appear.** The plugin starts
its servers with [uv](https://docs.astral.sh/uv/), and outreach also needs git. Both have to be
installed on the computer, once. This needs a terminal command; say to Claude Code: "Install uv
and git on this computer for Hunter", and approve each command it shows. On a Mac, git may open
Apple's own install window; let it finish. Then quit Claude Code and open it again. The first
start can take a few minutes while Hunter's parts download. See
[Before you start](setup-outreach.md#before-you-start-uv-and-git).

**Hunter's tools appear but the outreach tools do not.** The outreach server downloads
Sellbird's code the first time it starts, which needs git and the network. Ask Claude to check
that git is installed, then quit Claude Code and open it again.

## Loading files

**"Could not tell whether ... holds deals, accounts or contacts."** The column names gave
Hunter nothing to go on. Tell Claude what the file holds, and it imports it again with the
kind set.

**"Nothing found at ..."** The path does not exist. Check the folder name and give Claude the
full path.

**"Give a .csv export, or a folder holding exports and conversation files."** A single file
has to be a `.csv`. Spreadsheet files such as `.xlsx` are not read. Export to CSV first.

**Every deal is open.** Hunter could not tell won from lost. It reads a closed flag, an
`Outcome` column, or a stage name with "won" or "lost" in it. See
[how a deal's outcome is decided](connecting-your-data.md#how-a-deals-outcome-is-decided).

**Rows were skipped on import.** Those rows had no id, email, domain or name, so Hunter could
not tell them apart on a later import. Export again with the record id column included.

**A CSV in a hidden folder was not imported.** Hunter imports every CSV in the folder and its
subfolders, except in folders whose names start with a dot.

**A date came out wrong.** A date with slashes is read month first, so `03/04/2026` is
4 March. Export dates as `2026-03-04` to be safe.

**A deal shows up twice.** The same deal came from two sources, for example your CRM and
Sellbird. Hunter does not match one deal across two sources. Load one or the other for the
same deals.

**"Send at most 200 records per call."** This is a message for Claude, which then sends the
rest in further calls. For thousands of records, an export file is quicker.

## Conversations

**Conversations are "not linked".** The file does not say which deal it belongs to. Add a
first line such as `deal: Northwind renewal`, using the deal's name or record id. Tell Claude
which deal each file belongs to and it can add the lines.

**A conversation names a deal and still is not linked.** Two deals share that name, so Hunter
links to neither. Use the record id.

**A fact was refused: "The quote does not appear word for word in the conversation."** This
is Hunter working as intended. Claude should copy the quote again from the text, or drop the
fact.

**A fact was refused: "The quote must be at least 12 characters, copied from the
conversation."** The quote was too short to be evidence. A full sentence or clause is needed.

**A fact is wrong.** Tell Claude which one. It marks the fact rejected. The fact stays in the
record and is left out of every count.

**The same idea shows up under two labels.** Hunter does not merge values. Ask Claude to
reuse the existing label when it reads the remaining conversations. There is no tool yet to
rename a value across facts already stored.

## Answers

**Everything is "insufficient data".** A value needs at least five closed deals before it
gets a rate. With fewer than about 20 closed deals in all, most groups fall below that.

**"No closed deals yet, so there is nothing to compare."** Only won and lost deals are
compared. Import deals that have closed.

**"Nothing is recorded yet for the goal 'replied'."** The goals `replied` and `meeting` need
outreach results: Hunter's own outreach, another outbound tool's results you imported, or a
connected Sellbird. A CRM export alone does not have them.

**No pattern passed.** That is a real answer. It means no difference in the data was large
enough, given how many comparisons were made.

**An objection has no pattern even though it came up a lot.** Facts are compared only across
deals whose conversations have been read. Check the status for unread conversations.

**"Query refused: ... Only a single SELECT is allowed."** The SQL tool is read-only by
design.

**"The query took too long (over 5 seconds) and was stopped."** Ask a narrower question.

## The demo

**"The demo is on, and its company is invented."** Hunter refuses real imports, Sellbird and
the brief while the demo is on. Say "Turn the Hunter demo off".

**"The demo cannot start while HUNTER_WORKSPACE is set."** A developer setting is pinning the
workspace. Unset the `HUNTER_WORKSPACE` environment variable.

## Sellbird

**"Could not find Sellbird's data on this computer."** Tell Claude the folder Sellbird is
installed in, the one that holds `data/sellbird.db`.

**"This Sellbird stores its data differently from the version Hunter was checked against
(0.5.0)."** A column Hunter reads is missing. Nothing was imported. Please open an issue and
name your Sellbird version.

**"Could not read Sellbird's database."** The file could not be opened as a database.
Nothing was imported.

**"Sellbird has not been taught your product yet."** There is no
`skills/product_knowledge.md` in Sellbird's folder. Do that step in Sellbird first. Hunter
adds to that file and never creates it.

**"Nothing is strong enough to tell Sellbird yet."** The brief needs at least one strong
pattern, or something buyers said in two or more deals.

**"The brief has changed since it was previewed."** The data changed between the preview and
the approval, so the text would differ from what you read. Ask for a new preview.

**"Hunter's section in Sellbird's knowledge file is damaged."** The start and end markers do
not match. Open the file, delete the two marker lines and the lines between them, and ask
again. Hunter will not guess.

**Hunter's section disappeared from Sellbird.** Retraining Sellbird on a website rewrites the
knowledge file. Apply the brief again.

## Outreach

**Every email says "Hunter has no checks yet".** Choose the checks in chat ("set up the hunt").

**An email says "Waiting to be checked" for a long time.** Fit is checked in chat. Ask Claude to
check the next company: it calls `outreach_next_company`, then `hunter_record_checks`.

**Outreach tools do not appear.** The outreach server comes with the Claude Code plugin. The
Claude Desktop extension file holds the brain only.

**Nothing is sending.** Ask Claude "how's outreach going?". `outreach_status` lists every held
email with its reason, and says if sending is paused. A hold names the send check that failed.
A sender that has not been started sends nothing; Claude can preview starting it.

**Sending paused itself.** It does so when more than 5 percent of at least 10 sent emails
bounced, when Gmail errors repeated three times, or when your inbox could not be read for over
six days. The reason is shown the next time you ask. Resuming needs a preview.

**Nothing is sending after Hunter was updated.** The sender started at login may still point at
the old copy of Hunter. "How's outreach going?" says so and asks to start the sender again. Say
yes to the preview of `start_sender`, which points the login item at the current copy.

**The Mac asks to let the sender use the keychain.** Allow it. After an update it may ask once
more. If you refuse, the sender cannot read the Gmail permission and holds every email.

**Gmail says it is not connected.** Ask Claude to connect Gmail again. Sign in as the same
address you saved in the settings, within five minutes. If this happens about a week after you
connected, your Google sign-in client is still in "Testing", and Google ends its sign-in after
7 days. See [the 7-day limit](setup-outreach.md#the-7-day-limit-and-why-it-matters).

**A search was refused.** If you save the target again after the preview, the run is refused. Ask
Claude to preview the search again.

**"Couldn't confirm: there is no website of its own to check".** Sellbird has no website for
this company, or only a page on a shared host such as sites.google.com or facebook.com. Hunter
cannot check it, so its cold email waits, even if you release it. Give Claude the company's
own website, for example in a list you import, or leave the company out.

**"Couldn't confirm: it was matched to another company with the same name".** Hunter matched
this company to another one with the same name, and the website it checked is the other
company's. So this company's cold email waits.

**"Couldn't confirm: Sellbird has no company for this person".** Sellbird has this person
without a company, for example from an import of people or an inbound lead. Give Claude the
person's company and its website, for example in a list you import, or leave the person out.

**A company's answers all say "There was no readable text on the website".** Hunter read the
site but found no text on it. Ask Claude to recheck it later.

**"Couldn't read the website: ...".** Hunter could not read the company's website, so its cold
email waits. The reason after the colon says why:

- "the website could not be reached": no answer came, or it took longer than 10 seconds.
- "the website redirects too many times": the address sends visitors on through more than 3 redirects.
- "the website answered with status N": the site replied with an error, such as 404 or 403.
- "the page is not a web page, or is larger than 2 MB": Hunter reads only web pages up to 2 MB.
- "its robots.txt could not be read": the site's rules for robots did not load, so Hunter does not read it.
- "its robots.txt asks robots not to read it": the site asks robots to stay out.
- "the website sends visitors to another site": the address moves to a different domain, which Hunter does not read.
- "it shows almost no text without JavaScript": the page fills in its words with a script, which Hunter does not run.

**A company's answers all say Hunter could not check it.** Something went wrong while reading
that one company. The others were checked. Ask Claude to recheck it.

## Starting again

Your data is in `~/.hunter`, or the folder named by `HUNTER_HOME`. Deleting a workspace
folder inside it removes that workspace. See
[Privacy and data](privacy-and-data.md#where-your-files-live).
