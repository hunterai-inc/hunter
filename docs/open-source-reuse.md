# What Hunter reuses, and what it only learned from

| Project | Licence | How Hunter uses it |
|---|---|---|
| [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) | MIT | A dependency. Runs the MCP server. |
| [career-ops](https://github.com/career-ops-hq/career-ops) | MIT | Pattern only: system files separate from user data, and skills as the interface. No code copied. |
| [Graphiti](https://github.com/getzep/graphiti) | Apache-2.0 | Pattern only: a fact is a first-class record that points back to the episode it came from. No code copied. |
| [Sellbird](https://github.com/ethanplusai/sellbird) | AGPL-3.0 | Hunter works with it and copies none of it. `src/hunter/sellbird.py` reads the SQLite file Sellbird keeps and writes one approved section into its knowledge file; it never imports Sellbird's code, so no AGPL code enters this Apache-2.0 repository. Its source was read to learn the table layout, the knowledge files its agents load, and its extension interface (for a later send check). |
| [Twenty](https://github.com/twentyhq/twenty) | AGPL-3.0 | Read for how a CRM models objects. No code copied. |
| `attio-mcp` (npm) | Apache-2.0 | Its shipped package was inspected with [REA](https://github.com/morluto/rea) to see how a CRM exposes itself over MCP: about 45 record-level tools. Hunter chose the opposite: sixteen question-shaped tools. |

Considered and not used: dlt's HubSpot source (Apache-2.0). It is installed by copying
source files into a project, and v1 needs no live connection. It is the first choice for
the later HubSpot spec.

Closed products (Rox, Octave, Attio, Day AI, Lightfield, Gong, Common Room, Palantir) were
studied only through their public sites and documentation.

Sellbird's table layout was checked at commit `b9787e4` (version 0.5.0): an empty database
was built from the `MIGRATIONS` list in its `sellbird/state.py`, without running Sellbird's
code, and Hunter read it and a few rows inserted into it without error.
