# How Hunter differs

Researched in a browser on 2026-12-13 from each company's public site, pricing page and
documentation. Prices are as shown that day. This page describes what each product said
about itself, and what Hunter does. It makes no claim about what another product lacks: check
their sites for that.

## The one-line difference

Some revenue ontologies are built for a company by engineers or a setup service. Hunter's bet
is that the agent you already pay for can do the modelling, from one plugin, on your machine.

## Products in the same space

| Product | What it is, from its own site | Price seen | What Hunter does |
|---|---|---|---|
| **Palantir** (Foundry, AIP) | An ontology of any business, built with forward-deployed engineers | Enterprise contracts | One domain, revenue, with the ontology ready-made. Installed as a plugin. |
| **Rox** | A hosted revenue agent on the customer's data warehouse, for the Global 2000 | From $100/month | Runs locally and is open source. Hunter has no model of its own. It finds companies like your wins and sends only the email you approved, from your own Gmail. |
| **Octave** | A hosted GTM ontology that learns from calls and deals | Annual platform fee plus credits, by demo; its site says "we build your instance" | Self-serve. The same idea as open files you own, with a quote behind every claim. |
| **Attio** | An AI CRM | $0 to $1,000/month | Not a CRM. Sits on top of whichever one you have, and offers read-only SQL in every install. |
| **Day AI**, **Lightfield**, **Clarify** | CRMs that build a "company brain" from email and meetings | Day AI $0 to $800/month; Lightfield $999 to $2,999/month | Works beside the CRM you have. Your data is stored on your machine. |
| **Gong**, **Common Room** | Revenue graphs over calls and buyer signals | Sales-led | Open source, with every number traceable to the source row. |
| **Sellbird** | Open-source outbound: finds buyers, writes and sends email | Free (AGPL-3.0-only); hosted version announced | Hunter's outreach is built on Sellbird's code, installed at one pinned commit (`b9787e4`). Hunter adds what the business's own deals show, and can read an existing Sellbird's results. |
| **Cognee**, **Onyx**, **Zep** | Open-source memory and search for agents, any domain | Free and paid tiers | Narrower: Hunter knows what a deal is and whether it was won, and it counts. |
| **Twenty**, **Krayin** | Open-source CRMs | Free | Not a CRM. |

## What Hunter is built around

1. **A plugin.** One install inside the agent you already use.
2. **No fact without a quote.** A model cannot store a claim unless the words are in the
   source. Enforced by code, checkable by anyone.
3. **It grades itself.** Deals close won or lost, so Hunter's patterns are tested against
   outcomes with a published benchmark. That is possible because the domain is narrow.
4. **Counts, labels and limits.** Denominators on every number, a label on every pattern,
   and "insufficient data" where a chart would otherwise show a rate from two deals.
5. **Yours.** SQLite files on your machine, open-source code (the brain Apache-2.0, outreach
   AGPL-3.0-only), no model key, no vendor holding your pipeline.
6. **It closes the loop with outbound.** Hunter finds companies like your wins, drafts the
   emails with you and sends only what you approved, from your own Gmail. Replies are sorted
   in chat, and reply rates are counted by angle, source and fit check. With an existing
   Sellbird, Hunter can instead hand back an approved brief that Sellbird's agents read.

## What Hunter does not have

No hosted product, no live CRM connection of its own, no mailbox other than Gmail, no revenue
forecast (it gives estimated chances; see [Estimated chances](prediction.md)), no call
recording, no permissions or team features, and no compliance certifications. No company has
used it yet.

Two limits worth stating plainly. Fields that move together (an industry and a company size
that always appear together) all show up as patterns; Hunter does not untangle them. And
nobody has yet measured whether the Sellbird brief raises reply rates.

## Where the money would come from

Not built, and not promised: a paid setup engagement ("we build your revenue ontology with
you"), and a team tier with a shared ontology, permissions, single sign-on and audit logs.
