# Facts and quotes

A fact is one thing a buyer said, taken from one conversation. Hunter cannot read a
conversation. Claude reads it and hands back what it found. Hunter's job is to refuse
anything that is not backed by the buyer's own words.

## What a fact is

Each fact has three parts.

| Part | Example |
|---|---|
| Type | `objection` |
| Value | `implementation complexity` |
| Quote | "Honestly, the implementation looks complex for a team our size." |

There are nine types.

| Type | What it means |
|---|---|
| `objection` | A reason the buyer gave for hesitating or saying no |
| `buying_reason` | A reason the buyer gave for wanting this |
| `pain` | A problem the buyer described having today |
| `competitor` | Another vendor or alternative the buyer named |
| `decision_criterion` | Something the buyer said the decision depends on |
| `buyer_role` | The job of the person who drove or blocked the decision |
| `buying_signal` | Something the buyer said that shows intent or timing |
| `feature_request` | Something the buyer asked the product to do |
| `strategy` | What the seller did that the buyer responded to, quoted from the conversation |

## The quote check

`hunter_record_facts` is the only tool that stores a fact from a conversation, and it runs
this check on every one. A fact is saved only when all four hold:

1. its type is one of the fact types;
2. its value is not empty;
3. its quote is at least 12 characters long;
4. its quote appears in the conversation's stored text.

`hunter_record_checks` also stores facts: answers to fit checks, read from a company's own
website. It runs the same quote check against the saved page; an answer whose quote is not
there is kept as unclear.

Before comparing, Hunter lower-cases both texts, turns curly quote marks into straight ones
and treats any run of spaces or line breaks as one space. Nothing else is forgiven. A quote
with a word changed, an ellipsis in the middle, or two passages joined together is refused.

A refused fact comes back with its reason, for example "The quote does not appear word for
word in the conversation." Claude is told to fix the quote from the text or drop the fact,
and never to reword a quote to make it pass.

### What the check does not do

- It proves the words are in the conversation. It does not prove the type and value are a
  fair reading of them. That judgement is Claude's, and you can overrule it (see below).
- Outside Slack it does not check who was speaking. Claude is told to record only what the
  buyer said, but Hunter cannot tell a buyer's line from a rep's. In a Slack thread it can,
  from the speaker labels (see below).
- How well an agent reads conversations has not been measured. The
  [benchmark](benchmark.md) tests the counting only.

## In a Slack thread

Each message in a thread starts with its speaker: a contact Hunter holds by name and their
company's domain, "someone at <domain>" for a known company, and "person 1", "person 2" for
anyone else, including your own team. For a Slack thread the check adds two rules:

- the quote must sit inside one message, not run across two;
- every type but `strategy` must quote a buyer's message, meaning a named contact or someone at a
  company. A line from "person N" can back only a `strategy`.

A fact that breaks the second rule is refused with a sentence such as "In a Slack thread, a
buyer fact must quote a message from someone at the buyer's company. This one is from person 1."
(with the speaker's label).

## Product docs

Hunter refuses every fact on a product doc: "A product doc is your own text, not a buyer's.
Hunter does not store buyer facts from it." Docs are never handed to Claude to read for facts.

## Values and the vocabulary

A value is a short label of two to four plain words. Hunter lower-cases it and removes
punctuation, so "Implementation-complexity" and "implementation complexity" are one value.

Counting only works if the same idea gets the same label every time. So each time Claude
asks for a conversation, Hunter sends the values already in use for each type, most used
first. Claude is told to reuse one whenever it fits and to make a new value only when none
does. Hunter does not merge two values that mean the same thing. If you see "pricing" and
"too expensive" as two rows, that is two labels for one idea.

## Where a fact attaches

A fact belongs to the deal its conversation is linked to. If the conversation is linked to
an account and no deal, it belongs to the account. If it is linked to nothing, it belongs to
the conversation itself and cannot be counted against an outcome. When a conversation is
later linked to a deal, its facts move to that deal.

A Slack thread's facts go to its deal, else its account, else a contact who wrote in it.
Feedback's go to its company, else its contact, never a deal.

The same type and value from the same conversation is stored once.

## Roles

A `buyer_role` fact may carry `contact`, an email address. If that contact is linked to the
conversation, to its deal or to its company, their `role` is set, with the conversation as its
source. A role that came from an import is never overwritten. Otherwise the fact is still
stored, and `role_not_set` in the result says why.

## Read and unread

- A conversation counts as read once at least one fact from it is saved, or once Claude
  sends an empty list to say it holds nothing worth recording.
- If every fact Claude sent was refused, the conversation stays unread and comes back.
- If a file's text changes on a later import, the conversation becomes unread again.

Unread conversations are listed as a gap in the status and the report, because their facts
are missing from every answer.

## Statuses, and correcting a fact

| Status | What it means |
|---|---|
| `extracted` | Read out of a conversation by a model, with a checked quote |
| `confirmed` | A person reviewed it and said it is right |
| `rejected` | A person reviewed it and said it is wrong. Kept, never counted |

If you tell Claude a fact is right or wrong, it calls `hunter_review_fact`. A rejected fact
stays in the record with its quote, so the decision can be traced, and it is left out of
every count. The review is written to the event log.

The ontology file also defines a fourth status, `observed`, for a fact copied straight from
a source record such as a CRM field. Nothing in this version writes it.

## Adding your own fact types

The types above live in `src/hunter/ontology.toml`. A file called `ontology.toml` in
Hunter's home folder is merged over it, so you can add a type without changing Hunter:

```toml
[facts]
budget_owner = "Who holds the budget."
```

A fact type added this way is accepted by the quote check and is compared like the others.
Editing that file is a job for a developer; there is no chat tool for it yet.

## Personal details

The reading skill tells Claude not to record names, phone numbers or other personal details
as values. A quote is copied as it stands, so if a buyer's sentence contains a name, the
stored quote contains it too. The quotes stay in Hunter's file on your computer unless you
approve a [Sellbird brief](outreach.md#the-brief), which contains some of them.
