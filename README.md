# Hunter

**The open-source Palantir for revenue.** Palantir sends engineers. Hunter is a plugin.

Hunter gives Claude a model of how your company wins and loses deals. You plug in your
deal data, your calls and your outbound. Claude reads the conversations and builds the
model on your computer: accounts, deals, and what buyers said, each fact with a
word-for-word quote. Then you ask questions in chat and get counts, not guesses.

> **Status: early.** Everything below is built and tested. No company has used Hunter yet,
> and no release is published yet: the install steps work once the first release is out.
> See [Honesty](#honesty) for what Hunter will and will not claim.

![The win/loss report](docs/screenshots/report.png)

## Install

**Claude Desktop.** Open the `hunter.mcpb` file from this repository's
[releases](https://github.com/hunterai-inc/hunter/releases). Claude installs it, and there
is nothing else to set up.

**Claude Code.**

```text
/plugin marketplace add hunterai-inc/hunter
/plugin install hunter@hunter
```

The Claude Code plugin needs [uv](https://docs.astral.sh/uv/) on the machine.

## Use it

Everything happens in chat. To see it on an invented company first, say:

```text
Show me the Hunter demo.
```

With your own data:

```text
You:    Set up Hunter with the exports in my Downloads folder.
Claude: Imported 212 deals (61 won, 94 lost, 57 open), 140 companies and 38 call
        transcripts. 4 transcripts are not linked to a deal. Want me to read the calls?
You:    Yes.
Claude: Read 38 conversations and recorded 96 facts. Hunter refused 3 because my quote
        was not word for word; I dropped those.
You:    Why are we losing deals?
Claude: One strong pattern. "Implementation complexity" came up in 21 deals with calls,
        and 19 of those were lost, against 9 lost of 17 elsewhere. Here are three of the
        quotes, with the call each came from. It is a difference in counts, not a proven
        cause: 38 calls is a small sample.
```

The numbers in that example are illustrative. Yours come from your data.

## Plug in what you have

| What you have | How it gets in | Good for |
|---|---|---|
| Export files (CSV) and call or email transcripts | Tell Claude where they are | Large exports. 20,000 deals imported in about 2 seconds and were analysed in under 1 second on a laptop; nothing larger has been measured. |
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. Hunter holds no keys. | Hundreds of records |
| [Sellbird](https://github.com/ethanplusai/sellbird) on the same computer | Hunter reads Sellbird's database, read-only | Everything Sellbird has done |

HubSpot and Salesforce column names are recognised. Other columns are kept and become
things you can group by.

## Works with Sellbird

Sellbird is open-source outbound: it finds companies, writes and sends email, and handles
replies. It does the work; Hunter remembers what happened and why.

1. Sellbird emails people. Some reply, some book meetings, and you mark deals won or lost.
2. Hunter reads those results, together with your CRM and calls, and counts what separates
   the people who reply and buy from the people who do not.
3. Hunter drafts a short brief: the strong patterns, and what buyers said in their own
   words. You read it. If you approve it, Hunter writes it into the knowledge file every
   Sellbird agent reads.

Hunter never sends an email and never changes Sellbird's data. The brief changes what
Sellbird says, not who it emails, and whether it improves reply rates has not been measured.
Setting up Sellbird itself is a technical job; see its own documentation.

## How it works

| Layer | What it holds | The rule code enforces |
|---|---|---|
| Source records | Your rows and files, as imported | Importing the same file twice changes nothing |
| Objects and links | Accounts, contacts, deals, conversations | Every property names the record it came from |
| Facts | What buyers said | Refused unless the quote is in the source, word for word |
| Event log | What was imported, read and decided | Append-only |

Everything lives in one SQLite file under `~/.hunter/`, outside any repository. Hunter has
no model of its own and makes no network calls. Your agent does the reading and reasoning on
the plan you already have; Hunter holds the data, enforces the rules and does the counting.

Claude talks to Hunter through sixteen tools: status, ontology, import, add records, connect
Sellbird, search, get, win/loss, find patterns, next conversation, record facts, review a
fact, report, Sellbird brief, demo, and read-only SQL.

## Honesty

- **Counts, with denominators.** "19 of 21", never a bare percentage.
- **Small groups get no rate.** Fewer than five closed deals is "insufficient data".
- **Every pattern has a label.** Strong, preliminary, or no clear difference. Hunter tests
  many comparisons at once and corrects for that.
- **A pattern is not a cause.** Hunter says what differs, not why.
- **No fact without a quote.** A model cannot add a claim that the source does not contain.
- **Not measured is not zero.** The report lists what is missing: unread conversations,
  unlinked files, skipped rows.
- **Synthetic is labelled synthetic.**

## Benchmark

`bench/run.py` builds invented companies with four planted patterns and many fields that
have no effect, then checks what the analysis finds. Over 50 companies:

| Planted pattern | Found, labelled strong | Found, strong or preliminary |
|---|---|---|
| Industry: logistics wins more | 40 of 50 | 49 of 50 |
| Company size: 1-10 wins less | 43 of 50 | 47 of 50 |
| Objection: implementation complexity | 49 of 50 | 50 of 50 |
| Buying reason: faster quoting | 50 of 50 | 50 of 50 |

Of 1450 comparisons on values with no planted effect, 38 were labelled strong. 25 of
those were other industries, sizes, objections or reasons, which differ from the rest by
construction. The other 13 were on fields with no planted pattern at all, 9 of them on
country, which by chance can line up with a planted industry in a company of 60 accounts.
Hunter does not untangle fields that move together.

This measures the counting and statistics only. It does not measure how well an agent reads
conversations. Full output and caveats: [bench/RESULTS.md](bench/RESULTS.md).

## Not built yet

- A check inside Sellbird that stops an email to a poor-fit company.
- Scoring or ranking new prospects.
- Writing anything back to a CRM.
- Shared team workspaces.
- Matching one deal across two sources. A deal that is in both your CRM and Sellbird is
  counted twice, so load one or the other for the same deals.

Known limits: Hunter compares deals as if each were independent, and does not untangle
fields that move together. In Sellbird, a deal you mark lost for someone who never replied
is not counted as a loss, because Sellbird also uses that stage for bounces and opt-outs.

The Claude Desktop extension file is built and its server starts from the unpacked file.
It has not yet been installed in Claude Desktop by a real user.

## Development

```bash
uv sync
uv run pytest -q
uv run python bench/run.py --seeds 50
uv run python scripts/build_bundle.py   # writes dist/hunter.mcpb
```

Design: [docs/superpowers/specs/2026-12-13-hunter-v1-design.md](docs/superpowers/specs/2026-12-13-hunter-v1-design.md).
How Hunter compares: [docs/COMPETITION.md](docs/COMPETITION.md).

## License

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
