# The dashboard inside Claude, redesigned — design

**Date:** 2026-12-16
**Status:** built without a review gate, as the owner asked earlier ("do whatever you need, without my
permission"). Rulings are in §8, each with what it costs if wrong.
**Evidence:** `docs/research/2026-12-16-mcp-apps.md` (what MCP Apps can do in each Claude host).
**Visual spec:** `.superpowers/next/rox-style-design-spec.md` in the working tree (measured from the
CRM screenshots the owner shared; it is a working file and is not committed, because it names the
product it was measured from).
**Replaces:** the look of `2026-12-15-dashboard-design.md` §5, and its delivery (§2–§3) where a host can
show MCP Apps.

## 1. Why

The owner saw the first dashboard and said it "looks like vibecoded slop": no icons, a cold black
palette, tiny capital headings, monospace numbers, bare empty states. They want it to look like the
CRM screenshots they shared, and to be "a proper mcp plugin/server instead of a terminal command".
They chose open-core: the free plugin shows the dashboard inside Claude; a paid hosted Hunter Cloud
comes later.

## 2. What the owner gets

- Saying "open the Hunter dashboard" shows the dashboard **inside Claude**, in the chat, with a
  fullscreen button, wherever the host shows MCP Apps (Claude Desktop's chat with the Hunter
  extension; Claude's Code tab shows MCP App views, clicks there are being confirmed). Nothing to
  start, no port, no sign-in link.
- Where the host does not show MCP Apps (the Claude Code terminal, or a host that shows the view but
  does not pass its clicks on), the same tool falls back to today's local dashboard in the browser
  pane, and the text answer always carries the facts.
- Both look the same: the page design in the visual spec — warm charcoal, a 200 px sidebar with
  Lucide icons, page headers with a coloured icon tile, pill and underline tabs, stat cards and widget
  cards with a menu, dotted empty states with a title, a line and a button, dense tables with sticky
  headers, ⌘K search, the workspace footer. It follows the host's light or dark theme (dark by
  default; a light palette derived from the same scale).

## 3. One front end, two transports

The pages (`web/`) talk to Hunter only through one function, `call(name, params)`:

- **In Claude (MCP App):** `call` sends `tools/call` to the host for the app-only tools in §4,
  over the MCP Apps postMessage bridge (`ui/initialize`, host context and theme, tool results).
- **In the browser pane (fallback):** `call` maps the same names to today's `/api/...` routes with the
  pane session.

The page code is identical in both. A test runs every page against a fake bridge and a fake fetch.

The MCP App page is one self-contained resource, `ui://hunter/dashboard?v=<hash>`
(`text/html;profile=mcp-app`): `index.html` with the CSS, the scripts, the Lucide icon sprite and the
Geist fonts inlined at serve time by Python (no build tool, no network, no CDN). Its content policy
allows no outside requests.

## 4. Tools

- `outreach_dashboard(page)` (model-visible, the same name as today): when the client declared MCP
  Apps support, it answers with a text summary and the page's data, and names
  `_meta.ui.resourceUri`; otherwise it starts or reuses the local dashboard and returns its one-use
  link, as today.
- App-only tools (`_meta.ui.visibility = ["app"]`, never shown to the model; the server refuses them
  unless the client declared MCP Apps support):
  - `hunter_app_page(name, params)`: the same data the `/api/<page>` routes return.
  - `hunter_app_preview(action, inputs)`: the four allow-listed previews, as `/api/preview`.
  - `hunter_app_run(preview_id)`: as `/api/run`, with actor `dashboard (in Claude)`; approved emails
    carry `approved_by` `dashboard (in Claude)`, which the sender accepts like the pane's mark.
  - `hunter_app_pause()`: as `/api/pause`.
- `outreach_show_today` stays as it is.
- The tool list contract: 21 model-visible outreach tools, plus 4 app-only tools, listed separately
  in `outreach/tests/test_mcp.py`, `AGENTS.md` and `docs/tools.md`.

Claude does not ask the user before a view calls its own server's tools, so the dashboard's own
Confirm dialog, showing the preview's sentence and every email, stays the consent step. Previews stay
single-use and bound to what they show.

## 5. Look

Implement the visual spec in full: tokens, the 23 components, each page's layout and its acceptance
checklist. Hunter's own name and mark (`docs/brand/`) replace the original's; Lucide icons (ISC) are
bundled with their licence; nothing names or copies the original product. Honesty rules hold on every
page: every share as "X of Y", the five need-tier labels verbatim, "—" below 5 for a rate, estimates
with interval, tier and label, no pages for features Hunter does not have.

## 6. Tests

- Server: the resource MIME and URI; `outreach_dashboard` with and without client MCP Apps support;
  app-only tools hidden from the model's list in metadata and refused for a client without MCP Apps;
  each app tool returns what its route returns; run records `dashboard (in Claude)`; the sender
  accepts that mark and still holds an email whose text changed.
- Front end: every page renders against a fake bridge and a fake fetch (node); no innerHTML-family
  sinks; the inlined page makes no outside request; light and dark tokens both defined.
- End to end: the fallback dashboard in the browser pane on the seed data, every page, screenshots
  beside the owner's reference screenshots for a design review; and a stand-in MCP Apps host (a
  small page that frames the resource and answers the bridge) that clicks through every page and a
  Confirm.
- Host checks the owner runs (documented): in Claude Desktop's chat with the extension and in the Code
  tab — the view renders, a sidebar click loads a page, Confirm works.

## 7. Docs

`docs/dashboard.md` (inside Claude first, the fallback second, where each is checked), `docs/tools.md`,
`AGENTS.md`, README Dashboard section and screenshots, CHANGELOG, `SECURITY.md` (app-only tools; no
port where the view is used), `outreach/NOTICE` (Lucide licence).

## 8. Rulings

1. **Keep the local dashboard as the fallback.** The Claude Code terminal shows no MCP Apps and the
   Code tab's clicks are unconfirmed; without the fallback the owner's own setup could lose the
   dashboard. Cost if wrong: a port and sign-in links remain for those hosts.
2. **Follow the host's light or dark theme,** dark by default. Claude's guidelines ask apps to support
   both. Cost if wrong: a light palette nobody asked for.
3. **No Chat, Automations, Meetings, Templates or Add-widget.** Hunter has none of them. Cost if wrong:
   a shorter sidebar than the reference.
4. **Outbound's composer and "Ask Claude" send the text to the chat** inside Claude (`ui/message`) and
   copy it in the browser pane. Cost if wrong: one extra paste in the pane.
5. **App-only tools are refused for clients that did not declare MCP Apps support,** so a model in a
   host without views can never reach them. Cost if wrong: none.
6. **The visual spec stays a working file,** uncommitted, because it names the product it was measured
   from. Cost if wrong: a later redesign re-measures.
