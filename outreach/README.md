# hunter-outreach

Hunter's outreach. It finds companies, checks each one's fit from its own website, has
Claude draft each email and two follow-ups, and sends only what the owner approved, from
the owner's own Gmail. A small background sender sends approved emails at their times and
notices replies, bounces and opt-outs.

It is built on [Sellbird](https://github.com/ethanplusai/sellbird)'s code, installed at one
pinned commit and never modified. It is licensed AGPL-3.0-only, like Sellbird. The brain
(`hunter-ai`, in the parent folder) stays Apache-2.0. See [NOTICE](NOTICE).

Unlike the brain, this package reaches the network (company websites, search providers and
Gmail) and holds the Gmail permission, in this computer's keychain.

Tests: `uv run --project outreach pytest -q outreach/tests`
