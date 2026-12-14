# How Hunter differs

Researched in a browser on 2026-12-13 from each company's public site, pricing page and
documentation. Prices are as shown that day.

## The one-line difference

Palantir, Octave and Rox depend on people to model your business. Hunter's bet is that the
coding agent you already pay for can do it, from one plugin, on your machine.

## Against each competitor

| Competitor | What it is | Price seen | What Hunter does differently |
|---|---|---|---|
| **Palantir** (Foundry, AIP) | An ontology of any business, built by forward-deployed engineers | Enterprise contracts | One domain, revenue, with the ontology ready-made. Installed, not deployed. |
| **Rox** | A hosted revenue agent on the customer's data warehouse, for the Global 2000 | From $100/month; key features enterprise-only | Local and open source. No model of its own. v1 explains; it does not act. |
| **Octave** | A hosted GTM ontology that learns from calls and deals | Annual platform fee plus credits, by demo; "we build your instance" | Self-serve. The same idea as open files you own, with a quote behind every claim. |
| **Attio** | An AI CRM | $0 to $1,000/month; SQL over MCP on the top plan | Not a CRM. Sits on top of whichever one you have. Read-only SQL is free. |
| **Day AI**, **Lightfield**, **Clarify** | CRMs that build a "company brain" from email and meetings | Day AI $0 to $800/month; Lightfield $999 to $2,999/month | You do not move your CRM. Your data does not leave your machine. |
| **Gong**, **Common Room** | Revenue graphs over calls and buyer signals | Sales-led | Open, portable and inspectable down to the source row. |
| **Sellbird** | Open-source outbound: finds buyers, writes and sends email | Free (AGPL); hosted version announced | A partner, not a rival. Sellbird acts but its knowledge is fixed files and its fit score has fixed weights. Hunter reads Sellbird's results and hands back what the business's own deals show. |
| **Cognee**, **Onyx**, **Zep** | Open-source memory and search for agents, any domain | Free and paid tiers | They retrieve documents. Hunter counts outcomes: it knows what a deal is and whether it was won. |
| **Twenty**, **Krayin** | Open-source CRMs | Free | Not a CRM. |

## The six differentiators

1. **A plugin, not a deployment.** One install inside the agent you already use. No
   onboarding call, no instance built for you.
2. **No fact without a quote.** A model cannot store a claim unless the words are in the
   source. Enforced by code, checkable by anyone.
3. **It grades itself.** Deals close won or lost, so Hunter's patterns are tested against
   outcomes with a published benchmark. A general memory tool has no ground truth to test
   against.
4. **Counts, labels and limits.** Denominators on every number, a label on every pattern,
   and "insufficient data" where a competitor's dashboard would still draw a bar.
5. **Yours.** One SQLite file on your machine, Apache-2.0 code, no model key, no vendor
   holding your pipeline.
6. **It closes the loop with outbound.** Hunter reads what Sellbird did and what came of
   it, and hands back an approved brief that Sellbird's agents read. The products above
   either analyse or act; the ones that do both keep the loop inside their own hosted
   system.

## What Hunter does not have

No hosted product, no live CRM connection of its own, no outbound of its own (Sellbird does
that), no forecasting, no call recording, no permissions or team features, no compliance
certifications, and no customers. Rox, Octave, Attio and Gong each have most of these.

Two limits worth stating plainly. Fields that move together (an industry and a company size
that always appear together) all show up as patterns; Hunter does not untangle them. And
nobody has yet measured whether the Sellbird brief raises reply rates.

## Where the money would come from

Not built, and not promised: a paid setup engagement ("we build your revenue ontology with
you"), and a team tier with a shared ontology, permissions, single sign-on and audit logs,
which is what Rox and Attio gate behind their top plans.
