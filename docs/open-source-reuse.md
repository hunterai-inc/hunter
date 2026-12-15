# What Hunter reuses, and what it only learned from

| Project | Licence | How Hunter uses it |
|---|---|---|
| [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) | MIT | A dependency. Runs the MCP server. |
| [career-ops](https://github.com/career-ops-hq/career-ops) | MIT | Pattern only: system files separate from user data, and skills as the interface. No code copied. |
| [Graphiti](https://github.com/getzep/graphiti) | Apache-2.0 | Pattern only: a fact is a first-class record that points back to the episode it came from. No code copied. |
| [Sellbird](https://github.com/ethanplusai/sellbird) | AGPL-3.0 | A pinned dependency of `hunter-outreach` (AGPL-3.0-only), installed at commit `b9787e43dd06f75fb000b42aab8cd611fd93abb4` and never patched or copied. Hunter's code reaches it only through `outreach/hunter_outreach/sb.py`. The brain, `hunter-ai`, never imports it: `src/hunter/sellbird.py` reads the SQLite file Sellbird keeps and writes one approved section into its knowledge file, so no AGPL code enters the Apache-2.0 package. The modules Hunter calls are listed below. |
| [Twenty](https://github.com/twentyhq/twenty) | AGPL-3.0 | Read for how a CRM models objects. No code copied. |
| `attio-mcp` (npm) | Apache-2.0 | Its shipped package was inspected with [REA](https://github.com/morluto/rea) to see how a CRM exposes itself over MCP: about 45 record-level tools. Hunter chose the opposite: question-shaped tools, 21 in the brain and 17 in outreach. |

Considered and not used: dlt's HubSpot source (Apache-2.0). It is installed by copying
source files into a project, and v1 needs no live connection. It is the first choice for
the later HubSpot spec.

### Sellbird modules `hunter-outreach` calls

| Step | Sellbird code |
|---|---|
| Find companies | `collectors.discover`: the provider menu, `estimate_cost` and `run_discovery` with its budget check |
| Find people | `collectors.people` and `collectors.profile` |
| Find and grade an address | `integrations.email_finder.find_email` |
| Send and read Gmail | `integrations.gmail.GmailProvider` |
| Sign in to Gmail | `integrations.gmail.run_auth_flow`, with a `save` callback so the token goes to the keychain |
| Check the sending domain | `deliverability`: MX, SPF, DKIM, DMARC, domain age, blocklists |
| Sending hours | `send_window` |
| Do-not-contact and the pre-send check | `gate.do_not_contact_match` and `gate.pre_send_check` |
| Email style and signature | `email_style.style_problems` and `integrations.signature` |
| Records and approval | `state.StateManager`, including its approval step for emails |

Sellbird's own agents (`scout`, `writer`, `sender`, `handler`) are not run. Hunter's pipeline
takes their place. See [NOTICE](../outreach/NOTICE) for the credit and the license.

Closed products (Rox, Octave, Attio, Day AI, Lightfield, Gong, Common Room, Palantir) were
studied only through their public sites and documentation.

Sellbird's table layout was checked at commit `b9787e4` (version 0.5.0): an empty database
was built from the `MIGRATIONS` list in its `sellbird/state.py`, without running Sellbird's
code, and Hunter read it and a few rows inserted into it without error.
