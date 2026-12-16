# What Hunter reuses, and what it only learned from

| Project | Licence | How Hunter uses it |
|---|---|---|
| [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) | MIT | A dependency. Runs the MCP server. |
| [career-ops](https://github.com/career-ops-hq/career-ops) | MIT | Pattern only: system files separate from user data, and skills as the interface. No code copied. |
| [Graphiti](https://github.com/getzep/graphiti) | Apache-2.0 | Pattern only: a fact is a first-class record that points back to the episode it came from. No code copied. |
| [Sellbird](https://github.com/ethanplusai/sellbird) | AGPL-3.0-only | A pinned dependency of `hunter-outreach` (AGPL-3.0-only), installed at commit `b9787e43dd06f75fb000b42aab8cd611fd93abb4` and never patched. Four pieces of its dashboard code are adapted into `hunter-outreach` (also AGPL-3.0-only), each named below and in its file's header. Hunter's code reaches it only through `outreach/hunter_outreach/sb.py`. The brain, `hunter-ai`, never imports it: `src/hunter/sellbird.py` reads the SQLite file Sellbird keeps and writes one approved section into its knowledge file, so no AGPL code enters the Apache-2.0 package. The modules Hunter calls are listed below. |
| [Twenty](https://github.com/twentyhq/twenty) | AGPL-3.0 | Read for how a CRM models objects. No code copied. |
| `attio-mcp` (npm) | Apache-2.0 | Its shipped package was inspected with [REA](https://github.com/morluto/rea) to see how a CRM exposes itself over MCP: about 45 record-level tools. Hunter chose the opposite: question-shaped tools, 23 in the brain and 21 in outreach. |

Considered and not used: dlt's HubSpot source (Apache-2.0). It is installed by copying
source files into a project, and v1 needs no live connection. It is the first choice for
the later HubSpot spec.

### Sellbird modules `hunter-outreach` calls

| Step | Sellbird code |
|---|---|
| Find companies | `collectors.discover`: the provider menu, `estimate_cost` and `run_discovery` with its budget check |
| Find people | `collectors.people` (`find_people`, and `emails_on_page` for addresses a page publishes) and `collectors.profile` |
| Find and grade an address | `integrations.email_finder.find_email` |
| Send and read Gmail | `integrations.gmail.GmailProvider` |
| Sign in to Gmail | `integrations.gmail.run_auth_flow`, with a `save` callback so the token goes to the keychain |
| Check the sending domain | `deliverability`: MX, SPF, DKIM, DMARC, domain age, blocklists |
| Sending hours | `send_window` |
| Do-not-contact and the pre-send check | `gate.do_not_contact_match` and `gate.pre_send_check` |
| Email style and signature | `email_style.style_problems` and `integrations.signature` |
| Records and approval | `state.StateManager`, including its approval step for emails, and Sellbird's models (`Company`, `Prospect`, `Conversation`, `Message`) |
| Reading replies | `integrations.mail_provider` (`InboundMessage`, `MailIdentity`, `strip_quoted_reply`), and from `agents.handler` the `OurText` type and its opt-out wording function `_opt_out_reason`, a private function |
| Signals | `signals.seed_signal_catalog` |
| Settings | `config` |

Sellbird's own agents (`scout`, `writer`, `sender`, `handler`) are not run. Hunter's pipeline
takes their place. Two pieces of the handler's module are called: its opt-out wording function
and the type that tells a reply's words from the quoted email. See [NOTICE](../outreach/NOTICE) for the credit and the license.

### Sellbird code adapted into `hunter-outreach`

From Sellbird at commit `b9787e43dd06f75fb000b42aab8cd611fd93abb4` (AGPL-3.0-only):

| Hunter file | Adapted from | What was kept |
|---|---|---|
| `outreach/hunter_outreach/dashboard/auth.py` | `sellbird/dashboard_auth.py` | The loopback Host check, the same-origin check, bearer tokens compared in constant time, the owner-only token file, one-use pane codes and sessions, the security headers. Removed: the agent token, the cross-origin card route, Windows branches; the Content-Security-Policy allows no inline script or style |
| `outreach/hunter_outreach/dashboard/web/auth.js` | `sellbird/web/auth.js` | Taking the code from the fragment, swapping it once for a session, `authFetch` |
| `outreach/hunter_outreach/dashboard/web/card.html` and `dashboard/cards.py` | `sellbird/web/card.html` and `sellbird/mcp_cards.py` | The MCP Apps message bridge, node-by-node rendering, the versioned `ui://` address and the inlined font |
| `outreach/hunter_outreach/dashboard/web/bridge.js` | `sellbird/web/card.html` | The dashboard view's message bridge: requests with pending ids and a timeout, notifications, the handler that takes only the parent window's JSON-RPC 2.0 answers, and the `ui/initialize` payload. The rest of the file is Hunter's |

The fonts Geist and Geist Mono are copied from Sellbird's package; they are by Vercel under the SIL Open Font License
1.1, whose text ships beside them in `dashboard/web/fonts/OFL.txt`.

## Data sources

| Source | Licence | How Hunter uses it |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Open Database License (ODbL) 1.0. Credit: "© OpenStreetMap contributors" | Outreach's default free company search, through Sellbird's discovery: its map data, and its place search (Nominatim), at most one request a second. |
| [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) | CC0 1.0 (structured data) | Outreach's second free company search, through its public query service, one query at a time. |
| [UCI Bank Marketing](https://doi.org/10.24432/C5K306) | CC BY 4.0 | The prediction benchmark only, downloaded by hand by a developer. Moro, S., Rita, P., and Cortez, P. (2014). *Bank Marketing* [Dataset]. UCI Machine Learning Repository. Hunter drops the `duration` column and derives dates from row order. See [bench/predict/README.md](../bench/predict/README.md#licence-and-attribution). |

Closed products (Rox, Octave, Attio, Day AI, Lightfield, Gong, Common Room, Palantir) were
studied only through their public sites and documentation.

Sellbird's table layout was checked at commit `b9787e4` (version 0.5.0): an empty database
was built from the `MIGRATIONS` list in its `sellbird/state.py`, without running Sellbird's
code, and Hunter read it and a few rows inserted into it without error.
