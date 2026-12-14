# hunter-sellbird

A Sellbird extension. Sellbird loads it at start-up. Each heartbeat it brings Sellbird's
results into Hunter, reads a few pages of each new company's website, asks Claude through
Sellbird's own runtime to answer Hunter's checks, and records the answers. Before every cold
email, its send rule asks Hunter whether the company fits; if not, the email waits.

It is the only part of Hunter that reads the web or calls a model. See
[docs/sellbird.md](../docs/sellbird.md) and [docs/privacy-and-data.md](../docs/privacy-and-data.md).

Licence: Apache-2.0. Sellbird is AGPL-3.0 and is installed separately, unmodified.
