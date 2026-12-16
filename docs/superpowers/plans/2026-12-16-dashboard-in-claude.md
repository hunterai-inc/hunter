# The dashboard inside Claude, redesigned — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show Hunter's whole dashboard inside Claude as an MCP App view (with the browser-pane dashboard kept as the fallback), and rebuild every page in the new visual system.

**Architecture:** The outreach MCP server gains one `ui://hunter/dashboard?v=<hash>` resource (the web folder inlined into one self-contained HTML document by Python at serve time) and four app-only tools that answer what the `/api/...` routes answer. `outreach_dashboard` answers with the view where the client declared MCP Apps support, and with today's one-use link otherwise. The pages talk to Hunter only through `call(name, params)` in `web/bridge.js`, which uses the MCP Apps postMessage bridge inside Claude and `/api` with the pane session in the browser pane. The look is rebuilt on a token sheet (dark default, light from the same scale), a Lucide sprite, and one component library (`web/ui.js`).

**Tech Stack:** Python 3.11+ with `mcp` 2.3.0 (`mcp.server.apps`), Starlette; vanilla JS (no build step), CSS with container queries; tests in pytest, page scripts run in node against a stand-in DOM, and one Playwright (Python, already installed with Sellbird) stand-in host test.

**Spec:** `docs/superpowers/specs/2026-12-16-dashboard-in-claude-design.md`, with the visual spec `.superpowers/next/reference-design-spec.md` (a working file in this worktree, never committed; binding for the look). Research: `docs/research/2026-12-16-mcp-apps.md`.

**Execution:** subagent-driven, no approval gates (the owner's standing instruction). Work only in the worktree `/Users/avibedi/Desktop/hunter/hunter-next` on branch `need-ranking-dashboard`.

## Global Constraints

- Python: `outreach/pyproject.toml` keeps `mcp>=2,<3`; the installed version is 2.3.0, which has `mcp.server.apps` (`Apps`, `client_supports_apps`, `APP_MIME_TYPE = "text/html;profile=mcp-app"`, `EXTENSION_ID = "io.modelcontextprotocol/ui"`) and the in-process test client `mcp.Client(server, extensions=[mcp.client.advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})])`. Both were checked in this worktree's `outreach/.venv`.
- A tool function gets the request context with a last parameter `ctx: Context | None = None` (from `mcp.server.mcpserver import Context`); it is left out of the input schema. A tool that may return either a dict or a `CallToolResult` has **no return annotation** (`dict | CallToolResult` is refused by the SDK).
- No build tool and no npm at run time. The view is one document; its CSS, scripts, icon sprite and fonts are inlined by `outreach/hunter_outreach/dashboard/bundle.py`. The one network fetch in this plan is Task 3's one-time `npm pack lucide-static@1.92.0` (ISC, 60 MB unpacked, from `https://registry.npmjs.org/lucide-static/-/lucide-static-1.92.0.tgz`) into the scratchpad, to build the sprite.
- The view makes no outside request: no CDN, no favicon, no `connectDomains`; its `<meta http-equiv="Content-Security-Policy">` is `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:`.
- No innerHTML-family sink anywhere in `web/` (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `createContextualFragment`, `DOMParser`, `eval(`, `new Function`: `outreach/tests/test_dashboard_web.py` enforces it). Outside text is only ever set as text.
- `web/index.html` keeps no inline script, no `style=` attribute and no `<style>` (the browser pane's CSP is `script-src 'self'; style-src 'self'`). Script code never sets a `style` attribute: it uses classes, or `el.style.setProperty(...)` (CSSOM, allowed by both policies).
- Page scripts never query the DOM (no `querySelector`): they keep references to the nodes they build. Only the shell in `app.js` looks elements up, by id. (The node test DOM has no selector engine.)
- Every read and change goes through `call(name, params)` / `readPage(name, params)` in `bridge.js`; no other file names `/api/` or `authFetch` (except `auth.js`). Every navigation goes through `go(href)`; nothing else assigns `location.hash`.
- Honesty rules (spec §5, AGENTS.md rules 2 and 7): every share as "X of Y"; the five need-tier labels verbatim, defined once in `ui.js` as `TIER_LABELS` and equal to `api.TIER_LABELS` ("Strong need evidence", "Some need evidence", "No need evidence found", "Not checked enough", "Need may already be met"); "—" for a rate below 5 (`MIN_N = 5`, `hunter.analyze.MIN_N`), never "0%" for no data; an estimate always with its interval, tier and label in the same cell; result labels as returned (`strong`, `preliminary`, `no clear difference`, `insufficient data`), never "proven" or "drives"; no page, button or menu item for a feature Hunter does not have (no Chat, Automations, Meetings, Templates, Add widget, saved views).
- Never name or copy the product the visual spec was measured from: its name appears nowhere in code, tests, docs pages, commit messages or pull requests (the only exception is the visual spec's own file path, which the design spec already cites). Never `git add` anything under `.superpowers/`.
- Invented data only, on `.example` domains. Tests use the `con` fixture's temporary `HUNTER_HOME`.
- Who approved: the browser pane runs as `dashboard (pane)` (`batch.PANE_ACTOR`), the view inside Claude as `dashboard (in Claude)` (`batch.APP_ACTOR`); chat stays `you`. Both dashboard marks are accepted by the sender (`batch.APPROVERS`).
- Tool contract: `mcp_server.TOOLS` stays the 21 model-visible names; `mcp_server.APP_TOOLS = ("hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause")` are app-only (`_meta.ui.visibility == ["app"]`).
- Before every commit run both suites from the worktree root and see them pass: `uv run pytest -q` and `uv run --project outreach pytest -q outreach/tests` (node and Chrome present here; tests that need them skip where they are absent).
- Commits start with `feat:`, `fix:` or `docs:` and carry two trailers, Co-Authored-By last:
  ```bash
  git commit -m "<subject>" --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
    --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
  ```
- Docs, CHANGELOG and screenshots are Task 8 (the caller's ordering); every other task leaves both suites green.

## Shared: the visual tokens (copied verbatim from the visual spec; binding)

### Surfaces, lines, text, accent and status (visual spec 1.1–1.4)

| Token | Hex | Where it is used |
|---|---|---|
| `--bg-app` | `#1E1C1A` | App frame behind everything, the sidebar, and the Home canvas between cards |
| `--bg-sunken` | `#232120` | Card bodies, table header row, page canvas on Sequences/Reports, composer band, tab bar |
| `--bg-bar` | `#292726` | Page header bar (56 px), filter bar, sidebar search field |
| `--bg-raised` | `#2E2C28` | Card header strip, metric cards, table body rows, composer box, text inputs, drawer, dialog |
| `--bg-hover` | `#343230` | Row hover, icon-button hover, ghost-button hover, nav hover |
| `--bg-active-nav` | `#2E2C28` | Active nav item fill (plus a 1 px shadow under it) |
| `--bg-button` | `#46423E` | Secondary buttons, filter buttons, date-range pill |
| `--bg-button-hover` | `#4F4B47` | Secondary button hover |
| `--bg-chip` | `#3A3835` | Neutral status chip, count badge in a chip |
| `--bg-kbd` | `#232120` | ⌘ and K key caps in the search field |
| `--bg-track` | `#46423E` | Segmented progress bar track; toggle off-track `#5C5852` |
| `--bg-scrim` | `rgb(12 11 10 / 0.6)` | Dialog backdrop |
| `--line` | `#3A3836` | Card borders, table row lines, panel border, divider under page header |
| `--line-soft` | `#343230` | Metric card border on Reports, grid lines between table columns |
| `--line-strong` | `#575350` | Button and filter-button borders |
| `--line-input` | `#4F4D49` | Text input border |
| `--line-divider` | `#3A3836` | Sidebar group divider (1 px) |
| `--text-1` | `#F5F3F0` | Page title, big numbers, table cells, button labels, active nav label |
| `--text-2` | `#B5B1AD` | Nav labels, card titles on Home, inactive tab labels, widget titles, body copy |
| `--text-3` | `#9D9996` | Captions, table header labels, legends, empty-state body |
| `--text-4` | `#8E8A85` | Placeholders, disabled labels |
| `--icon` | `#6F6B67` | Inactive nav icons, sidebar toggle, bell, kebabs, search glyph |
| `--icon-hover` | `#B5B1AD` | Icon on hover |
| `--accent` | `#4882CE` | Active underline tab, focus ring, links inside text, primary hover |
| `--accent-text` | `#6E9BD8` | Selected pill tab / filter chip label |
| `--accent-tint` | `#2D3038` | Selected pill tab / filter chip fill |
| `--accent-tint-line` | `#354051` | Selected pill tab / chip border |
| `--accent-strong` | `#3D74BF` | Primary button fill (hover `#4882CE`) |
| `--dot-green` | `#3FCF6B` | Strong need evidence, fits, interested, sendable, done |
| `--dot-amber` | `#FBBD0A` | Need may already be met, unclear, held, overdue, paused |
| `--dot-red` | `#F04A50` | Does not fit, bounced, address not sendable, error |
| `--dot-blue` | `#4BA3FF` | Some need evidence, replied, sent |
| `--dot-violet` | `#C27DFF` | Opted out (charts and legends only) |
| `--dot-grey` | `#8E8981` | No need evidence found, not graded, not started; hollow ring for Not checked enough |

### Page identity (visual spec 1.5)

| Page | Hue | Header tile fill | Tile border | Nav tile fill |
|---|---|---|---|---|
| Home | `#F5D90A` | `#343127` | `#484435` | `#3A352B` |
| Outbound | `#3D8BF2` | `#2B2C30` | `#3A4250` | `#363A3F` |
| Sequences | `#6E70F5` | `#2C2B30` | `#3E3D52` | `#37363B` |
| Accounts | `#E6559A` | `#37292B` | `#55343F` | `#453236` |
| People | `#2DBFA5` | `#29302D` | `#344A44` | `#2F3A36` |
| Opportunities | `#F08A3C` | `#362D26` | `#54402F` | `#42352B` |
| Setup | `#B5B1AD` | `#302E2C` | `#45423F` | `#3A3836` |

### Radii, shadows, spacing, type, motion (visual spec 1.6–1.9, 4.1)

- Radii: `--r-xs` 4 px, `--r-sm` 6 px, `--r-md` 8 px (nav tile 7 px), `--r-lg` 12 px, `--r-xl` 14 px, `--r-full` 999 px.
- Shadows: `--shadow-panel: -1px 0 0 0 rgb(0 0 0 / 0.25), 0 0 0 1px #33312D`; `--shadow-nav-active: 0 1px 0 0 rgb(0 0 0 / 0.35)`; `--shadow-button: 0 1px 1px rgb(0 0 0 / 0.25), inset 0 1px 0 rgb(255 255 255 / 0.04)`; `--shadow-pop: 0 8px 24px rgb(0 0 0 / 0.45), 0 0 0 1px #3A3836`. Cards have no shadow.
- Spacing scale: 2, 4, 6, 8, 10, 12, 14, 16, 20, 24, 32, 40 px. Page gutter 12, card gap 12, card padding 12 (Home) and 16 (metric cards), table cell padding 12 horizontally; Reports content `24px 32px`; page header side padding 14.
- Font: Geist (`web/fonts/geist.woff2`), stack `"Geist", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`; numbers use `font-feature-settings: "tnum" 1, "cv11" 1` (never Geist Mono, which is used only inside the untrusted-text block). Body `-webkit-font-smoothing: antialiased`.
- Type: page title 18/24 500 −0.01em; composer heading 22/28 600 −0.015em; card title (Home stat 400, widget 500) 13/18 `--text-2`; metric card title 14/20 500; big number Home 28/32 500 −0.02em, metric 24/28 500; sub-metric 14/20 500 over label 12/16; caption 12/16 `--text-3`; table header 13/16 400 `--text-3`; table cell 13/18 (primary `--text-1`, others `--text-2`); nav 13/18 450 (active 500); button 13/18 500; pill and filter chip 13/18 450; count badge 11/14 500; status chip 12/16 500; underline tab 13/18 500; legend 12/16; kbd 10/12 500; empty title 13/18 500 `#D6D3CF`; empty body 12/18 `--text-3` max-width 300 px; footnote 12/16 `--text-3`.
- Motion: `--t-fast` 120 ms (colour, background, border), `--t-med` 180 ms (popovers, drawer, sidebar, tab underline), easing `cubic-bezier(.2,0,0,1)`; nothing over 220 ms; no bounce, no scale on hover. `prefers-reduced-motion: reduce` makes every animation and transition 0.01 ms and the shimmer static.
- Token block (drop-in, visual spec 1.9): the dark block in Task 3's `tokens.css` starts from it verbatim.

## Shared: names every task relies on

Front end (all classic scripts sharing one global scope, loaded in this order by `index.html`: `auth.js` (pane only), `bridge.js`, `ui.js`, `app.js`, `home.js`, `pages.js`, `records.js`, `setup.js`):

| Name | File | Contract |
|---|---|---|
| `HUNTER` | bridge.js | `{ mode: 'app'\|'fetch', host: {}, initial: null\|{view,page,name,params,data,version}, where: '', unreachable: false, timeouts: {read:10000, change:45000, host:8000, initial:1500} }` |
| `call(name, params) → Promise<object>` | bridge.js | `name` is one of `hunter_app_page`, `hunter_app_preview`, `hunter_app_run`, `hunter_app_pause`; throws `SignedOut` (pane 401), `Unreachable` (view: host did not pass the call on), or `Error(message)` |
| `readPage(name, params) → Promise<object>` | bridge.js | `call('hunter_app_page', {name, params})`; names: `home outbound outgoing held replies reports accounts account people opportunities setup`; `account` takes `{id}`, `accounts` takes `{fit, tier, q, offset, limit}` |
| `askClaude(text) → Promise<bool>` | bridge.js | view: `ui/message` then toast "Sent to Claude"; pane or refusal: clipboard then toast; never throws |
| `go(href)`, `currentHash()` | bridge.js | navigation; view keeps `HUNTER.where`, pane sets `location.hash` |
| `remember(key, value)`, `recall(key)` | bridge.js | localStorage that never throws (a sandboxed view may have none) |
| `startBridge()`, `waitForInitial()`, `applyHost()`, `canFullscreen()`, `setDisplayMode(mode)`, `openLink(url)` | bridge.js | the MCP Apps bridge |
| `SignedOut`, `Unreachable` | bridge.js | error classes |
| `h, append, clear, icon, svgUse, cls, fmt, plural` | ui.js | DOM and words; `fmt.rate(r)` is "—" or "N%", `fmt.pct(r)` is "not enough data" or "N%" (tables) |
| `TIER_LABELS, TIER_DOTS, TIER_ORDER, FIT_DOTS` | ui.js | the single source of need/fit words and dots |
| `dot, chip, needChip, fitChip, labelChip, avatar, companyCell, badge, button, statCard, widgetCard, emptyState, footnote, caveat, errorCallout, extLink, siteLink, quote, untrusted, segBar, legend, table, searchInput, fchip, chipGroup, menuButton, filterBar, pillRow, underlineTabs, kv, popover, closePopover, openMenu, askClaudeButton, openDialog, confirmPreview, toast, drawer, toggle, skeleton, brandMark, brief, renderAny, busy` | ui.js | components (Task 3 gives each signature) |
| `PAGES, PAGE_META, STATE, route, failed, ran, previewAndRun, setWorkspace, setNeedsYou, openPalette, boot` | app.js | the shell |
| page view | every page | `PAGES[name] = async (parts) => ({ title?, crumb?: {label, href}, actions?: Node[], bar?: Node, body: Node, prompts?: string[], surface?: 'app'\|'sunken'\|'raised' })`; a page that returns a bare Node is treated as `{ body }` |

Python:

| Name | File | Contract |
|---|---|---|
| `batch.APP_ACTOR = "dashboard (in Claude)"`, `batch.DASHBOARD_ACTORS`, `batch.APPROVERS` | batch.py | who approved |
| `api.page(con, name, params=None) → dict` (async) | dashboard/api.py | what `GET /api/<page>` answers, with `workspace` |
| `api.for_view(data, limit=APP_RESULT_CHARS, too_large=TOO_LARGE) → dict` | dashboard/api.py | plain JSON under 90,000 characters, a company's pages cut to fit, else `ValueError(too_large)` |
| `api.whole(value, default=0) → int`, `api.run(con, preview_id, action=None, actor=ACTOR)`, `api.pause(reason="", actor=ACTOR)` | dashboard/api.py | |
| `bundle.version() → str` (10 hex), `bundle.DASHBOARD_URI`, `bundle.VIEW_META`, `bundle.app_html() → str`, `bundle.shell_html() → str`, `bundle.PANE_ONLY = ("auth.js",)` | dashboard/bundle.py | the view document |
| `view.first_page(screen) → (name, params)`, `view.opened(con, screen) → CallToolResult` (async) | dashboard/view.py | `outreach_dashboard`'s answer in a client that shows views |
| `mcp_server.APP_TOOLS`, `mcp_server.shows_views(ctx) → bool`, `mcp_server.OutreachServer` | mcp_server.py | |

## File structure

| File | Responsibility | Task |
|---|---|---|
| `outreach/hunter_outreach/batch.py` | `APP_ACTOR`, approvals marked by either dashboard | 1 |
| `outreach/hunter_outreach/dashboard/api.py` | `page()`, `for_view()`, `whole()`, actor on `run`/`pause`; Task 6 adds must/nice/last-checked to `account()` | 1, 6 |
| `outreach/hunter_outreach/dashboard/bundle.py` (new) | the view document and the pane's shell document | 1 |
| `outreach/hunter_outreach/dashboard/view.py` (new) | `outreach_dashboard`'s answer inside Claude | 1 |
| `outreach/hunter_outreach/dashboard/app.py` | `/` serves `bundle.shell_html()`; `_whole` from `api.whole` | 1 |
| `outreach/hunter_outreach/dashboard/cards.py` | `OPEN_LINE` constant | 1 |
| `outreach/hunter_outreach/mcp_server.py` | `OutreachServer`, resource, app-only tools, `outreach_dashboard` branch, instructions | 1 |
| `outreach/hunter_outreach/dashboard/web/bridge.js` (new) | transport, bridge, theme, size, display mode, Ask Claude, navigation, storage | 2 |
| `outreach/hunter_outreach/dashboard/web/card.html` | button falls back to `ui/message` | 2 |
| `outreach/hunter_outreach/dashboard/web/tokens.css` (new) | tokens, dark and light, `@font-face` | 3 |
| `outreach/hunter_outreach/dashboard/web/app.css` | components and layout (rewritten); page tasks append their layout blocks | 3–7 |
| `outreach/hunter_outreach/dashboard/web/ui.js` (new) | helpers and components | 3 |
| `outreach/hunter_outreach/dashboard/web/app.js` | the shell (rewritten) | 3 |
| `outreach/hunter_outreach/dashboard/web/index.html` | the shell markup (rewritten) | 3 |
| `outreach/hunter_outreach/dashboard/web/icons.svg`, `icons-LICENSE.txt` (new) | Lucide sprite + Hunter's mark, ISC licence | 3 |
| `scripts/dashboard_sprite.py` (new) | builds the sprite from a lucide-static folder | 3 |
| `outreach/hunter_outreach/dashboard/web/home.js` (new) | Home | 3 (moved), 4 (rebuilt) |
| `outreach/hunter_outreach/dashboard/web/pages.js` | Outbound (4), Sequences (5) | 4, 5 |
| `outreach/hunter_outreach/dashboard/web/records.js` | Accounts, one account, People, Opportunities | 6 |
| `outreach/hunter_outreach/dashboard/web/setup.js` | Setup | 7 |
| `outreach/tests/dashboard_js.py` (new) | node harness: stand-in DOM, fake bridge host, fake fetch, real seeded answers | 2 |
| `outreach/tests/test_dashboard_app.py` (new) | server side of the view | 1 |
| `outreach/tests/test_dashboard_render.py` | page renders (rewritten on the harness) | 2–7 |
| `outreach/tests/test_dashboard_ui.py` (new) | tokens, sprite, components, shell | 3 |
| `outreach/tests/dashboard_host.py` (new), `test_dashboard_host.py` (new), `dashboard_shots.py` (new) | stand-in MCP Apps host, its test, screenshots | 8 |
| docs: `docs/dashboard.md`, `docs/tools.md`, `AGENTS.md`, `README.md`, `CHANGELOG.md`, `SECURITY.md`, `outreach/NOTICE`, `skills/hunter-outreach/SKILL.md`, `docs/screenshots/dashboard-*.png` | | 8 |

## Review Focus

1. **A host that shows the view but never passes its tool calls on** (Claude's Code tab today): the view must not hang on a skeleton. Expected: the first page still draws from the tool's own result; any later call gives up after `HUNTER.timeouts.read`, and the page says the view cannot reach Hunter here with a button that asks Claude to open the browser pane. Test: Task 2, `test_a_host_that_never_passes_a_call_on_says_so_and_offers_the_browser_pane`.
2. **A sandboxed view with no storage and no clipboard** (an opaque-origin iframe): collapsing the sidebar, remembering columns and Ask Claude must not throw. Expected: everything works, preferences just are not kept, and Ask Claude reports plainly when it cannot copy. Tests: Task 2, `test_without_storage_or_clipboard_the_dashboard_still_works`; Task 8 runs the real view in `sandbox="allow-scripts"`.
3. **A result over the host's 100,000-character limit for a view's tool call** (a company with a dozen saved pages, a large batch preview): expected the page text is cut to fit with "Cut at N characters" and anything else is refused with one plain sentence, never a silent failure in the host. Test: Task 1, `test_a_company_s_pages_are_cut_to_fit_inside_claude_and_anything_else_too_large_is_refused`.
4. **A new, empty workspace** (no deals, nobody contacted, no companies): expected "—" and an empty state with a next step everywhere, never `NaN`, `Infinity`, `undefined` or "0%" for no data. Tests: Task 3, `test_a_bar_over_nothing_draws_a_bare_track_and_says_so`; Task 4, `test_an_empty_workspace_shows_dashes_and_next_steps_not_zero_percent`; Task 5, `test_reports_with_nobody_contacted_show_dashes`.
5. **Outside text that looks like markup or has no letters** (a company named `<img src=x onerror=alert(1)>`, an empty name, a domain such as `javascript:alert(1)`): expected it shows as text, no element is created from it, the avatar shows "?", and the site link still goes to `https://`. Test: Task 6, `test_outside_text_is_shown_as_text_and_links_stay_https`.

---

### Task 1: The view on the server: resource, app-only tools, `outreach_dashboard` inside Claude

**Files:**
- Create: `outreach/hunter_outreach/dashboard/bundle.py`
- Create: `outreach/hunter_outreach/dashboard/view.py`
- Modify: `outreach/hunter_outreach/batch.py:18-22` (actors) and `:234-245` (`_approve`)
- Modify: `outreach/hunter_outreach/dashboard/api.py` (add `whole`, `page`, `for_view`; `run`/`pause` take `actor`)
- Modify: `outreach/hunter_outreach/dashboard/app.py` (`_whole`, the `/` route)
- Modify: `outreach/hunter_outreach/dashboard/cards.py` (`OPEN_LINE`)
- Modify: `outreach/hunter_outreach/mcp_server.py`
- Create: `outreach/tests/test_dashboard_app.py`
- Modify: `outreach/tests/test_dashboard_run.py:728` (25 tools listed by the unfiltered `list_tools()`)

**Interfaces:**
- Consumes: `api.preview/run/pause` and the page functions in `dashboard/api.py`; `cards.today/as_text`; `dashboard_run.page/ensure/mint/link`.
- Produces: everything in the Python table under "Shared: names every task relies on". The app-only tools answer `CallToolResult(content=[TextContent(text="Data for Hunter's dashboard view.")], structured_content=<plain JSON>)`; errors arrive as `isError` results whose text is `"Error executing tool <name>: <sentence>"`.

- [ ] **Step 1: Write the failing tests**

Create `outreach/tests/test_dashboard_app.py`:

```python
"""The dashboard view inside Claude, on the server: the resource, the four app-only tools, and outreach_dashboard in a
chat app that shows MCP Apps and in one that does not."""

import json
import re
import shutil
import subprocess

import pytest
from conftest import drafted
from mcp import Client
from mcp.client import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID
from mcp.server.mcpserver.exceptions import ToolError

from hunter_outreach import batch, mcp_server, sb
from hunter_outreach.dashboard import api, bundle
from hunter_outreach.dashboard import run as dashboard_run

APPS = [advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})]
VIEW_ONLY_WORDS = "did not say it can show that view"


def client(apps: bool) -> Client:
    return Client(mcp_server.server, extensions=APPS if apps else None)


def actor_of(con, action):
    return con.execute("SELECT actor FROM event WHERE type='action' AND json_extract(payload, '$.action')=? "
                       "ORDER BY id DESC LIMIT 1", (action,)).fetchone()[0]


async def test_the_view_is_one_mcp_app_resource_at_a_versioned_address():
    assert re.fullmatch(r"ui://hunter/dashboard\?v=[0-9a-f]{10}", bundle.DASHBOARD_URI)
    assert bundle.DASHBOARD_URI.endswith(bundle.version())
    async with client(True) as c:
        listed = {str(r.uri): r for r in (await c.list_resources()).resources}
        read = await c.read_resource(bundle.DASHBOARD_URI)
    assert listed[bundle.DASHBOARD_URI].mime_type == APP_MIME_TYPE
    (content,) = read.contents
    assert content.mime_type == APP_MIME_TYPE and content.text == bundle.app_html()
    assert content.meta == {"ui": {"prefersBorder": False}}


async def test_a_chat_app_that_shows_views_lists_the_four_app_only_tools_for_the_view_only():
    async with client(True) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert set(tools) == set(mcp_server.TOOLS) | set(mcp_server.APP_TOOLS)
    assert mcp_server.APP_TOOLS == ("hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause")
    for name in mcp_server.APP_TOOLS:
        assert tools[name].meta["ui"] == {"resourceUri": bundle.DASHBOARD_URI, "visibility": ["app"]}, name
        assert "ctx" not in json.dumps(tools[name].input_schema), name
    assert tools["outreach_dashboard"].meta["ui"] == {"resourceUri": bundle.DASHBOARD_URI}
    assert "ctx" not in json.dumps(tools["outreach_dashboard"].input_schema)
    assert "in_browser" in tools["outreach_dashboard"].input_schema["properties"]
    assert tools["hunter_app_run"].annotations.destructive_hint is True
    assert tools["hunter_app_page"].annotations.read_only_hint is True


async def test_a_chat_app_without_views_is_not_told_of_them_and_is_refused_them(con):
    async with client(False) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        refused = {}
        for name, args in (("hunter_app_page", {"name": "home"}), ("hunter_app_preview", {"action": "resume_outreach"}),
                           ("hunter_app_run", {"preview_id": "1-abc"}), ("hunter_app_pause", {})):
            out = await c.call_tool(name, args)
            refused[name] = out.is_error and VIEW_ONLY_WORDS in out.content[0].text
    assert names == set(mcp_server.TOOLS)
    assert all(refused.values()), refused
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='outreach_paused'").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM proposal").fetchone()[0] == 0
    with pytest.raises(ToolError, match=VIEW_ONLY_WORDS):  # called with no request at all
        await mcp_server.hunter_app_pause()


async def test_each_app_tool_answers_what_its_route_answers(con, dash):
    account, _ = await drafted(con)
    pages = (("home", {}, "/api/home"), ("outbound", {}, "/api/outbound"), ("outgoing", {}, "/api/sequences/outgoing"),
             ("held", {}, "/api/sequences/held"), ("replies", {}, "/api/sequences/replies"),
             ("reports", {}, "/api/sequences/reports"), ("accounts", {"fit": "fits"}, "/api/accounts?fit=fits"),
             ("account", {"id": account}, f"/api/accounts/{account}"), ("people", {}, "/api/people"),
             ("opportunities", {}, "/api/opportunities"), ("setup", {}, "/api/setup"))
    async with client(True) as c:
        for name, params, path in pages:
            out = await c.call_tool("hunter_app_page", {"name": name, "params": params})
            assert not out.is_error, (name, out.content)
            assert out.content[0].text == "Data for Hunter's dashboard view."
            assert out.structured_content == (await dash.get(path)).json(), name


async def test_a_page_name_or_an_account_id_that_is_not_one_is_refused(con):
    async with client(True) as c:
        bad_page = await c.call_tool("hunter_app_page", {"name": "../setup"})
        bad_id = await c.call_tool("hunter_app_page", {"name": "account", "params": {"id": "1; DROP"}})
        bad_action = await c.call_tool("hunter_app_preview", {"action": "find_companies", "inputs": {}})
    assert bad_page.is_error and "not a dashboard page" in bad_page.content[0].text
    assert bad_id.is_error and "whole number" in bad_id.content[0].text
    assert bad_action.is_error and "The dashboard previews only" in bad_action.content[0].text


async def test_a_view_approval_is_recorded_as_the_dashboard_in_claude_and_the_sender_holds_an_edited_one(con):
    from datetime import datetime

    from conftest import connect, domain_checked

    from hunter_outreach import sendcheck, settings

    connect()
    _, ids = await drafted(con)
    domain_checked(con)
    async with client(True) as c:
        shown = (await c.call_tool("hunter_app_preview", {"action": "approve_emails",
                                                          "inputs": {"item_ids": ids}})).structured_content
        assert len(shown["emails"]) == 3 and shown["data_note"]
        done = (await c.call_tool("hunter_app_run", {"preview_id": shown["preview_id"],
                                                     "action": "approve_emails"})).structured_content
        again = await c.call_tool("hunter_app_run", {"preview_id": shown["preview_id"], "action": "approve_emails"})
    assert done["then"]["approved"] == 3 and again.is_error
    assert {r["approved_by"] for r in sb.rows("SELECT approved_by FROM outbox")} == {"dashboard (in Claude)"}
    assert actor_of(con, "approve_emails") == "dashboard (in Claude)" == batch.APP_ACTOR
    st = await sb.state()
    ctx = await sendcheck.context(con, st, settings.current(con), datetime(2099, 1, 1))
    first = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert await sendcheck.approved(ctx, first) == ("send", "")
    async with st._connect() as db:  # the text changes after the yes: the sender holds it, whoever approved it
        await db.execute("UPDATE outbox SET body=? WHERE id=?", ("Changed after approval", ids[0]))
        await db.commit()
    changed = sb.rows("SELECT * FROM outbox WHERE id=?", (ids[0],))[0]
    assert await sendcheck.approved(ctx, changed) == ("hold", "Its text, recipient or time changed after it was approved")


async def test_pausing_from_the_view_acts_at_once_as_the_dashboard_in_claude(con):
    async with client(True) as c:
        out = await c.call_tool("hunter_app_pause", {"reason": "Going on holiday"})
    assert out.structured_content["paused"] is True
    row = con.execute("SELECT actor FROM event WHERE type='outreach_paused'").fetchone()
    assert row[0] == "dashboard (in Claude)"


async def test_in_a_chat_app_that_shows_views_the_dashboard_opens_in_the_chat_with_text_and_its_first_page(
        con, monkeypatch):
    def no_server():
        raise AssertionError("the local dashboard was started")

    monkeypatch.setattr(dashboard_run, "ensure", no_server)
    account, _ = await drafted(con)
    async with client(True) as c:
        out = await c.call_tool("outreach_dashboard", {"page": "sequences/outgoing"})
        one = await c.call_tool("outreach_dashboard", {"page": f"accounts/{account}"})
    s = out.structured_content
    assert s["view"] == "dashboard" and s["page"] == "sequences/outgoing" and s["name"] == "outgoing"
    assert s["params"] == {} and s["data"]["total"] == 3 and s["version"] == bundle.version()
    text = out.content[0].text
    assert "Emails waiting for approval: 3" in text and "open in the chat" in text and "127.0.0.1" not in text
    assert one.structured_content["name"] == "account" and one.structured_content["params"] == {"id": account}
    assert one.structured_content["data"]["account_id"] == account


async def test_without_views_or_with_in_browser_the_dashboard_returns_its_one_use_link(con, monkeypatch):
    monkeypatch.setattr(dashboard_run, "ensure",
                        lambda: {"port": 5577, "pid": 1, "instance": "i", "url": "http://127.0.0.1:5577"})
    monkeypatch.setattr(dashboard_run, "mint", lambda address: "c" * 43)
    async with client(False) as c:
        plain = await c.call_tool("outreach_dashboard", {"page": "people"})
    async with client(True) as c:
        asked = await c.call_tool("outreach_dashboard", {"page": "people", "in_browser": True})
    for out in (plain, asked):
        got = json.loads(out.content[0].text)
        assert got["url"] == "http://127.0.0.1:5577/#code=" + "c" * 43 + "&page=people" and got["page"] == "people"
        assert out.structured_content is None
    direct = await mcp_server.outreach_dashboard("people")  # called with no request: the link, as before
    assert direct["url"].startswith("http://127.0.0.1:5577/#code=")


def test_view_first_page_names_the_page_and_its_params():
    from hunter_outreach.dashboard import view

    assert view.first_page("home") == ("home", {})
    assert view.first_page("sequences") == ("outgoing", {})
    assert view.first_page("sequences/held") == ("held", {})
    assert view.first_page("accounts") == ("accounts", {})
    assert view.first_page("accounts/12") == ("account", {"id": 12})
    assert view.first_page("setup") == ("setup", {})


def test_a_company_s_pages_are_cut_to_fit_inside_claude_and_anything_else_too_large_is_refused():
    data = {"name": "Lakeview Dental", "pages": [{"url": f"https://lakeview.example/{i}", "text": "x" * 15_000,
                                                 "text_cut_at": 15_000} for i in range(12)]}
    fitted = api.for_view(data)
    assert len(json.dumps(fitted, ensure_ascii=False)) <= api.APP_RESULT_CHARS
    cuts = {p["text_cut_at"] for p in fitted["pages"]}
    assert len(cuts) == 1 and 0 < next(iter(cuts)) < 15_000
    assert all(len(p["text"]) == next(iter(cuts)) for p in fitted["pages"])
    assert api.for_view({"small": 1}) == {"small": 1}
    with pytest.raises(ValueError, match="too large to show inside Claude"):
        api.for_view({"emails": [{"body": "x" * 5_000} for _ in range(40)]}, too_large=api.TOO_LARGE_BATCH)


def test_the_view_document_is_self_contained():
    html = bundle.app_html()
    assert "/static/" not in html and "<link" not in html and "@import" not in html
    assert not re.search(r'\s(?:src|href)="(?!#|data:)', html)  # only in-page and data: references
    assert not re.search(r"url\((?!data:)", html)
    assert "http-equiv=\"Content-Security-Policy\"" in html and "default-src 'none'" in html
    assert 'window.HUNTER_TRANSPORT="app";' in html
    assert "takeSignInCode" not in html  # the pane's sign-in is not part of the view
    index = (bundle.WEB / "index.html").read_text()
    for name in re.findall(r'src="/static/([^"]+\.js)"', index):
        if name not in bundle.PANE_ONLY:
            assert (bundle.WEB / name).read_text(encoding="utf-8").replace("</", "<\\/") in html, name
    first = re.search(r"<script>(.*?)</script>", html, flags=re.S)
    assert first.group(1) == 'window.HUNTER_TRANSPORT="app";'  # set before any script reads it


def test_each_inlined_script_still_parses(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    bodies = re.findall(r"<script>(.*?)</script>", bundle.app_html(), flags=re.S)
    assert len(bodies) >= 2
    for i, body in enumerate(bodies):
        path = tmp_path / f"s{i}.js"
        path.write_text(body, encoding="utf-8")
        done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


def test_the_version_changes_when_a_web_file_changes(tmp_path, monkeypatch):
    web = tmp_path / "web"
    shutil.copytree(bundle.WEB, web)
    monkeypatch.setattr(bundle, "WEB", web)
    before = bundle.version()
    (web / "app.css").write_text((web / "app.css").read_text() + "\n/* changed */\n")
    assert bundle.version() != before


async def test_the_browser_pane_gets_the_shell_document(dash):
    r = await dash.get("/", headers={"Authorization": ""})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.text == bundle.shell_html()
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_app.py`
Expected: collection error `ImportError: cannot import name 'bundle' from 'hunter_outreach.dashboard'`.

- [ ] **Step 3: Mark approvals from the view in `batch.py`**

Replace lines 18–22 of `outreach/hunter_outreach/batch.py` with:

```python
FIELDS = ("id", "to_email", "subject", "body", "send_at")
# Who approved an email, in the outreach records. Chat's yes is the owner's ('you', Sellbird's own mark). A
# dashboard pane may be driven by the owner or by Claude, so its approvals are marked as the pane's, never as 'you'.
PANE_ACTOR = "dashboard (pane)"
# The dashboard view inside Claude: a click there reaches Hunter as an app-only tool call, which a host that follows
# MCP Apps never lets the model make. Hunter still cannot prove who clicked, so it is not 'you' either.
APP_ACTOR = "dashboard (in Claude)"
DASHBOARD_ACTORS = (PANE_ACTOR, APP_ACTOR)
APPROVERS = ("you", *DASHBOARD_ACTORS)
```

and replace `_approve`:

```python
async def _approve(st, item_id: str, actor) -> int:
    """Mark one email approved, only while it still waits for review. Chat's approval is Sellbird's own
    (approved_by='you'); a dashboard's is marked with the dashboard's own actor, in the same single update."""
    if actor not in DASHBOARD_ACTORS:
        return await st.approve_outbox(item_id)
    async with st._connect() as db:
        cursor = await db.execute(
            "UPDATE outbox SET status='approved', approved_by=?, error='', updated_at=? WHERE id=? AND "
            "status='pending_review'",
            (actor, datetime.now(timezone.utc).replace(tzinfo=None).isoformat(), item_id))
        await db.commit()
        return cursor.rowcount
```

- [ ] **Step 4: Add `whole`, `page`, `for_view` and the actor parameters to `dashboard/api.py`**

Add `import re` to the imports. Below `ESTIMATE_KEYS = ...` add:

```python
VIEW_PAGES = ("home", "outbound", "outgoing", "held", "replies", "reports", "accounts", "account", "people",
              "opportunities", "setup")
# Claude takes at most 100,000 characters from a view's tool call; keep a margin for the envelope.
APP_RESULT_CHARS = 90_000
TOO_LARGE = ("That is too large to show inside Claude. Ask Claude to open the dashboard in your browser pane, where "
             "it fits.")
TOO_LARGE_BATCH = ("That batch is too large to show inside Claude in one dialog. Select fewer emails and approve them "
                   "in parts.")
```

Below `workspace()` add:

```python
def whole(value, default: int = 0) -> int:
    if value in (None, ""):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError("offset and limit are whole numbers.") from None


def _account_id(value) -> int:
    text = str(value if value is not None else "").strip()
    if not re.fullmatch(r"[0-9]{1,12}", text):
        raise ValueError("An account id is a whole number.")
    return int(text)
```

Change the signatures of `run` and `pause` (bodies unchanged except the actor):

```python
async def run(con, preview_id: str, action: str | None = None, actor: str = ACTOR) -> dict:
    ...
    return await registry.run(con, preview_id, actor)


async def pause(reason: str = "", actor: str = ACTOR) -> dict:
    ...
        await sender.pause(con, st, " ".join(str(reason or "").split())[:200] or "Paused from the dashboard", actor=actor)
    return {"paused": True, "workspace": workspace_}
```

Append at the end of the file:

```python
# --- The view inside Claude: one entry for every page, under the host's size limit -------------------------------

_READS = {"outbound": outbound, "outgoing": outgoing, "held": held, "replies": replies_tab, "reports": reports,
          "people": people_list, "opportunities": opportunities}


async def page(con, name: str, params=None) -> dict:
    """What GET /api/<page> answers, by page name, with the workspace it describes: the same functions, so the view
    inside Claude and the browser pane show the same thing."""
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ValueError("The params must be an object.")
    if name == "home":
        out = await home(con)
    elif name == "setup":
        out = await setup_page(con)
    elif name == "accounts":
        out = accounts(con, str(params.get("fit") or ""), str(params.get("tier") or ""), str(params.get("q") or ""),
                       whole(params.get("offset")), whole(params.get("limit"), PAGE_SIZE))
    elif name == "account":
        out = account(con, _account_id(params.get("id")))
    elif name in _READS:
        out = _READS[name](con)
    else:
        raise ValueError(f"'{name}' is not a dashboard page. Use one of: {', '.join(VIEW_PAGES)}.")
    return {**out, "workspace": workspace(con)}


def _size(data) -> int:
    return len(json.dumps(data, ensure_ascii=False, default=str))


def for_view(data: dict, limit: int = APP_RESULT_CHARS, too_large: str = TOO_LARGE) -> dict:
    """Data as plain JSON for the view inside Claude, under the host's limit. A company's saved pages are cut, all to
    the same length, each saying where, before anything is refused."""
    plain = json.loads(json.dumps(data, ensure_ascii=False, default=str))
    if _size(plain) <= limit:
        return plain
    found = plain.get("pages") if isinstance(plain, dict) else None
    if isinstance(found, list) and found:
        texts = [str(p.get("text") or "") for p in found]
        cuts = [p.get("text_cut_at") for p in found]

        def cut(n: int) -> None:
            for p, text, was in zip(found, texts, cuts):
                p["text"] = text[:n]
                p["text_cut_at"] = n if len(text) > n else was

        low, high = 0, max(len(t) for t in texts)
        while low < high:
            mid = (low + high + 1) // 2
            cut(mid)
            if _size(plain) <= limit:
                low = mid
            else:
                high = mid - 1
        cut(low)
        if _size(plain) <= limit:
            return plain
    raise ValueError(too_large)
```

- [ ] **Step 5: Create `dashboard/bundle.py`**

```python
"""The dashboard as one document. app_html() is the view inside Claude: index.html with the style sheets, the
scripts, the icon sprite and the Geist fonts inlined, and a content policy that allows no request at all.
shell_html() is the browser pane's page: index.html with only the icon sprite inlined, its scripts and sheets loaded
from /static/ under the pane's own policy. Built at serve time, by Python: no build tool, no network."""

from __future__ import annotations

import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
SPRITE_MARK = "<!--hunter:sprite-->"
PANE_ONLY = ("auth.js",)  # the pane's sign-in; the view inside Claude has none
VIEW_META = {"ui": {"prefersBorder": False}}
VIEW_CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
            "img-src data:")
SHEET = re.compile(r'<link rel="stylesheet" href="/static/([A-Za-z0-9_.-]+\.css)">\n?')
SCRIPT = re.compile(r'<script src="/static/([A-Za-z0-9_.-]+\.js)"(?: defer)?></script>\n?')
ICON_LINK = re.compile(r'<link rel="icon"[^>]*>\n?')
FONT_URL = re.compile(r"""url\(["']?/static/fonts/([A-Za-z0-9_.-]+\.woff2)["']?\)""")


def _files() -> list[Path]:
    return sorted(p for p in WEB.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def version() -> str:
    """Ten hex digits that change whenever any file of the dashboard changes, so a host never keeps an old view."""
    digest = hashlib.sha256()
    for path in _files():
        digest.update(path.relative_to(WEB).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:10]


DASHBOARD_URI = f"ui://hunter/dashboard?v={version()}"


def _sprite() -> str:
    try:
        return (WEB / "icons.svg").read_text(encoding="utf-8")
    except OSError:
        return ""


def _font(name: str) -> str:
    data = base64.b64encode((WEB / "fonts" / name).read_bytes()).decode("ascii")
    return f"url(data:font/woff2;base64,{data})"


def shell_html() -> str:
    return (WEB / "index.html").read_text(encoding="utf-8").replace(SPRITE_MARK, _sprite(), 1)


@lru_cache(maxsize=4)
def _app_html(stamp: str) -> str:
    html = shell_html()
    html = ICON_LINK.sub("", html)

    def sheet(match: re.Match) -> str:
        css = FONT_URL.sub(lambda m: _font(m.group(1)), (WEB / match.group(1)).read_text(encoding="utf-8"))
        if "</" in css:
            raise ValueError(f"{match.group(1)} holds '</', which would end the inlined style early.")
        return f"<style>{css}</style>\n"

    html = SHEET.sub(sheet, html)
    scripts: list[str] = []

    def script(match: re.Match) -> str:
        if match.group(1) not in PANE_ONLY:
            scripts.append((WEB / match.group(1)).read_text(encoding="utf-8").replace("</", "<\\/"))
        return ""

    html = SCRIPT.sub(script, html)
    head = f'<meta http-equiv="Content-Security-Policy" content="{VIEW_CSP}">\n'
    html = html.replace("<head>\n", "<head>\n" + head, 1)
    tail = '<script>window.HUNTER_TRANSPORT="app";</script>\n' + "".join(f"<script>{s}</script>\n" for s in scripts)
    return html.replace("</body>", tail + "</body>", 1)


def app_html() -> str:
    """The view inside Claude, rebuilt whenever a web file changes."""
    return _app_html(version())
```

- [ ] **Step 6: Create `dashboard/view.py`**

```python
"""outreach_dashboard's answer where the chat app shows MCP Apps: what waits for the owner as text, and the first
page's data, so the view draws it at once without asking Hunter again."""

from __future__ import annotations

from mcp.types import CallToolResult, TextContent

from . import api, bundle, cards

OPENED = ("Hunter's dashboard is open in the chat{where}. Approving, saving and resuming there are the owner's "
          "clicks, each after a Confirm that shows what will happen.")


def first_page(screen: str) -> tuple[str, dict]:
    """The page name and params the view reads for a dashboard page such as 'sequences/held' or 'accounts/12'."""
    head, _, rest = screen.partition("/")
    if head == "sequences":
        return (rest or "outgoing"), {}
    if head == "accounts" and rest:
        return "account", {"id": int(rest)}
    return head, {}


async def opened(con, screen: str) -> CallToolResult:
    name, params = first_page(screen)
    try:
        data = api.for_view(await api.page(con, name, params))
    except ValueError:
        data = None  # the view reads it again and says why
    lines = [line for line in cards.as_text(await cards.today(con)).splitlines() if line != cards.OPEN_LINE]
    text = "\n".join(lines + [OPENED.format(where="" if screen == "home" else f", on {screen}")])
    return CallToolResult(content=[TextContent(type="text", text=text)],
                          structured_content={"view": "dashboard", "page": screen, "name": name, "params": params,
                                              "data": data, "version": bundle.version()})
```

In `outreach/hunter_outreach/dashboard/cards.py`, add below `MET_WORDS`:

```python
OPEN_LINE = ("To open the dashboard: call outreach_dashboard (where it returns a link, open it in your browser "
             "pane).")
```

and in `as_text` replace the line `lines.append("To open the dashboard: call outreach_dashboard and open its link in your browser pane.")` with `lines.append(OPEN_LINE)`.

- [ ] **Step 7: Serve the shell document in the pane, and use `api.whole` in `dashboard/app.py`**

Replace the `_whole` function with `_whole = api.whole`. Add `HTMLResponse` to the `starlette.responses` import and `from . import api, auth, bundle`. Replace the `index` route body:

```python
    async def index(request: Request) -> Response:
        return HTMLResponse(bundle.shell_html(), media_type=TYPES[".html"])
```

- [ ] **Step 8: Register the view, the app-only tools and the branch in `mcp_server.py`**

Imports: add `from mcp.server.apps import Apps, client_supports_apps`, change `from mcp.server.mcpserver import MCPServer` to `from mcp.server.mcpserver import Context, MCPServer`, change the `mcp.types` import to `from mcp.types import CallToolResult, TextContent, ToolAnnotations`, and add `from .dashboard import api as dashboard_api` and `from .dashboard import bundle, view`.

Above `server = ...` add:

```python
def view_only(meta) -> bool:
    """A tool only Hunter's dashboard view may call (MCP Apps visibility ["app"])."""
    ui = (meta or {}).get("ui") or {}
    return list(ui.get("visibility") or ()) == ["app"]


class OutreachServer(MCPServer):
    """The outreach server. A chat app that cannot show Hunter's dashboard view is not even told its tools exist."""

    async def _handle_list_tools(self, ctx, params):
        listed = await super()._handle_list_tools(ctx, params)
        if client_supports_apps(ctx):
            return listed
        return listed.model_copy(update={"tools": [t for t in listed.tools if not view_only(t.meta)]})
```

Change `server = MCPServer(` to `server = OutreachServer(`, add `extensions=[Apps()],` after `version="0.1.0",`, and replace the last two sentences of the instructions (from `" Offer the dashboard` to the end) with:

```python
        " Offer the dashboard (outreach_dashboard) for setup, approvals and browsing. Where this chat app shows MCP "
        "Apps it opens inside the chat; otherwise it returns a sign-in link: open it in your browser pane and nowhere "
        "else. Call it with in_browser true when the owner asks for the browser, or the view says it cannot reach "
        "Hunter. Never click Confirm, Approve or Resume in the dashboard yourself: those clicks are the owner's."
```

Below `control(...)` add:

```python
VIEW_META = {"ui": {"resourceUri": bundle.DASHBOARD_URI}}
APP_META = {"ui": {"resourceUri": bundle.DASHBOARD_URI, "visibility": ["app"]}}
VIEW_ONLY = ("This tool belongs to Hunter's dashboard view inside Claude, and this chat app did not say it can show "
             "that view. Use outreach_dashboard instead.")
VIEW_DATA = "Data for Hunter's dashboard view."


def shows_views(ctx) -> bool:
    """Whether this request's chat app declared MCP Apps support. No request at all (a direct call) is a no."""
    return ctx is not None and client_supports_apps(ctx)


def _view_only(ctx) -> None:
    if not shows_views(ctx):
        raise ValueError(VIEW_ONLY)


def _for_view(data: dict, **kwargs) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=VIEW_DATA)],
                          structured_content=dashboard_api.for_view(data, **kwargs))


def view_tool(fn=None, *, annotations=None):
    """A tool for the dashboard view only: hidden from the model by the host, left out of the list for a chat app
    that cannot show the view, and refused here for one."""
    def register(f):
        return server.tool(annotations=annotations, meta=APP_META)(plain_errors(f))
    return register(fn) if fn else register
```

Replace the whole `outreach_dashboard` tool with:

```python
# The link it returns signs a pane in, and a signed-in pane can approve email: so a host asks as it does for outreach_run.
@tool(annotations=CONSEQUENTIAL, meta=VIEW_META)
async def outreach_dashboard(page: str = "home", in_browser: bool = False, ctx: Context | None = None):
    """Open Hunter's dashboard. Pages: home, outbound, sequences (outgoing, held, replies, reports), accounts (or
    accounts/<id>), people, opportunities, setup. Offer it for setup, approvals and browsing. Where this chat app
    shows MCP Apps, it opens inside the chat, and the answer says in words what waits for the owner. Otherwise, or
    with in_browser true (when the owner asks for the browser, or the view says it cannot reach Hunter), it starts
    the dashboard on this computer if it is not running and returns a link that works once, within two minutes: open
    it in your browser pane, never paste it anywhere else. Confirm, Approve and Resume in the dashboard are the
    owner's clicks: never click them yourself."""
    screen = dashboard_run.page(page)
    if shows_views(ctx) and not in_browser:
        with closing(store.connect()) as con:
            return await view.opened(con, screen)
    address = await asyncio.to_thread(dashboard_run.ensure)
    code = await asyncio.to_thread(dashboard_run.mint, address)
    return {"url": dashboard_run.link(address, code, screen), "page": screen,
            "expires_in": dashboard_auth.CODE_SECONDS, "workspace": store.active_workspace(),
            "advice": dashboard_run.OPEN_ADVICE}
```

Below `today_card()` add:

```python
@server.resource(bundle.DASHBOARD_URI, name="hunter-dashboard", mime_type=cards.APP_MIME,
                 description="Hunter's dashboard, shown inside the chat", meta=bundle.VIEW_META)
def dashboard_view() -> str:
    return bundle.app_html()


@view_tool(annotations=READ_ONLY)
async def hunter_app_page(name: str, params: dict | None = None, ctx: Context | None = None):
    """One page's data for Hunter's dashboard view, as the browser dashboard's /api routes answer it. For the view
    only: a chat app that cannot show the view is refused."""
    _view_only(ctx)
    with closing(store.connect()) as con:
        return _for_view(await dashboard_api.page(con, name, params))


@view_tool
async def hunter_app_preview(action: str, inputs: dict | None = None, ctx: Context | None = None):
    """The preview the view's Confirm dialog shows, for approve_emails, save_outreach_settings, save_needs or
    resume_outreach. Nothing changes but the stored preview. For the view only."""
    _view_only(ctx)
    with closing(store.connect()) as con:
        shown = await dashboard_api.preview(con, action, inputs)
    return _for_view({**shown, "data_note": actions.DATA_NOTE}, too_large=dashboard_api.TOO_LARGE_BATCH)


@view_tool(annotations=CONSEQUENTIAL)
async def hunter_app_run(preview_id: str, action: str | None = None, ctx: Context | None = None):
    """Run a preview the owner confirmed in the view, once, recorded as 'dashboard (in Claude)'. For the view only."""
    _view_only(ctx)
    with closing(store.connect()) as con:
        return _for_view(await dashboard_api.run(con, preview_id, action, actor=batch.APP_ACTOR))


@view_tool
async def hunter_app_pause(reason: str = "", ctx: Context | None = None):
    """Stop every send at once, as outreach_pause does, recorded as 'dashboard (in Claude)'. For the view only."""
    _view_only(ctx)
    return _for_view(await dashboard_api.pause(reason, actor=batch.APP_ACTOR))
```

Below `TOOLS = (...)` add:

```python
# Only Hunter's dashboard view calls these (MCP Apps visibility ["app"]); they are not in TOOLS, the model's list.
APP_TOOLS = ("hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause")
```

In `outreach/tests/test_dashboard_run.py`, in `test_without_fcntl_every_tool_loads_and_the_dashboard_says_it_is_not_available_here`, change `len(got["tools"]) == 21` to `len(got["tools"]) == 25` (that script lists through the unfiltered `server.list_tools()`).

- [ ] **Step 9: Run the new tests and the outreach suite**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_app.py`
Expected: `15 passed`.

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass with no failures (the stdio test in `test_mcp.py` still sees exactly the 21 `TOOLS`, because its client declares no MCP Apps support).

- [ ] **Step 10: Commit**

```bash
git add outreach/hunter_outreach/batch.py outreach/hunter_outreach/dashboard/api.py outreach/hunter_outreach/dashboard/bundle.py \
  outreach/hunter_outreach/dashboard/view.py outreach/hunter_outreach/dashboard/app.py outreach/hunter_outreach/dashboard/cards.py \
  outreach/hunter_outreach/mcp_server.py outreach/tests/test_dashboard_app.py outreach/tests/test_dashboard_run.py
git commit -m "feat: Hunter's dashboard as an MCP App view with four app-only tools" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2: One transport for every page: `call()` over the MCP Apps bridge or `/api`

**Files:**
- Create: `outreach/hunter_outreach/dashboard/web/bridge.js`
- Modify: `outreach/hunter_outreach/dashboard/web/index.html` (load `bridge.js`)
- Modify: `outreach/hunter_outreach/dashboard/web/app.js` (drop `api/post/query`, `SignedOut`; route, boot, previewAndRun use the bridge)
- Modify: `outreach/hunter_outreach/dashboard/web/pages.js`, `records.js`, `setup.js` (reads and changes through `readPage`/`call`, navigation through `go`)
- Modify: `outreach/hunter_outreach/dashboard/web/card.html` (button falls back to `ui/message`)
- Create: `outreach/tests/dashboard_js.py` (the node harness)
- Modify: `outreach/tests/test_dashboard_render.py` (use the harness; new transport tests)
- Modify: `outreach/tests/test_dashboard_web.py` (transport rules)
- Modify: `outreach/tests/test_dashboard_card.py` (the fallback)

**Interfaces:**
- Consumes: Task 1's `hunter_app_*` tools (view) and the existing `/api` routes (pane); `bundle.app_html()` sets `window.HUNTER_TRANSPORT = "app"` before any script.
- Produces: the `bridge.js` names in "Shared: names every task relies on"; `outreach/tests/dashboard_js.py` with `render_page(page, parts, answers, transport="fetch", before="")`, `render_shell(answers, transport="fetch", before="", ready="", after="")`, `run_scripts(code, answers=None, transport="fetch", before="")`, `real_answers(con, tmp_path) → (answers, account_id)`, `ALL_PAGES`, `NODE`, `WEB`. Every later task's front-end tests use them.

- [ ] **Step 1: Write the harness `outreach/tests/dashboard_js.py`**

```python
"""Run the dashboard's own scripts in node against a small stand-in DOM, through either transport: the MCP Apps
bridge (a stand-in host answering postMessage) or fetch (a stand-in authFetch). For the render tests; not a test
file. The scripts are the ones index.html loads, in its order, without the pane's sign-in (auth.js)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

from hunter_outreach.dashboard import app

WEB = app.WEB
NODE = shutil.which("node")
PATHS = {"home": "/api/home", "outbound": "/api/outbound", "outgoing": "/api/sequences/outgoing",
         "held": "/api/sequences/held", "replies": "/api/sequences/replies", "reports": "/api/sequences/reports",
         "accounts": "/api/accounts", "people": "/api/people", "opportunities": "/api/opportunities",
         "setup": "/api/setup"}
# Every page and tab; "ACCOUNT" stands for the seeded company's id.
ALL_PAGES = (("home", []), ("outbound", []), ("sequences", ["outgoing"]), ("sequences", ["held"]),
             ("sequences", ["replies"]), ("sequences", ["reports"]), ("accounts", []), ("accounts", ["ACCOUNT"]),
             ("people", []), ("opportunities", []), ("setup", []))

DOM = r"""
const vm = require('vm');
const fs = require('fs');
const usedIcons = new Set();
class FakeNode {
  constructor() { this.childNodes = []; this.parentNode = null; }
  appendChild(c) { if (c.parentNode) c.parentNode.removeChild(c); c.parentNode = this; this.childNodes.push(c); return c; }
  insertBefore(c, ref) {
    if (c.parentNode) c.parentNode.removeChild(c);
    c.parentNode = this;
    const i = ref ? this.childNodes.indexOf(ref) : -1;
    if (i < 0) this.childNodes.push(c); else this.childNodes.splice(i, 0, c);
    return c;
  }
  removeChild(c) { this.childNodes = this.childNodes.filter(x => x !== c); c.parentNode = null; return c; }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get textContent() { return this.childNodes.map(c => c.textContent).join(''); }
  set textContent(v) {
    this.childNodes.forEach(c => { c.parentNode = null; });
    this.childNodes = [];
    if (v !== '' && v !== null && v !== undefined) this.appendChild(new FakeText(String(v)));
  }
}
class FakeText extends FakeNode {
  constructor(t) { super(); this.data = t; }
  get textContent() { return this.data; }
}
class FakeElement extends FakeNode {
  constructor(tag, ns) {
    super();
    this.tagName = String(tag).toUpperCase(); this.namespaceURI = ns || null; this.attributes = {};
    this.className = ''; this.dataset = {}; this.listeners = {}; this.hidden = false; this.disabled = false;
    this.checked = false; this.indeterminate = false; this.value = ''; this.open = false; this.rows = 0; this.tabIndex = -1;
    this.style = { props: {}, setProperty(k, v) { this.props[k] = String(v); }, removeProperty(k) { delete this.props[k]; } };
    const self = this;
    this.classList = {
      contains: c => self.className.split(/\s+/).includes(c),
      add: (...c) => { const s = self.className.split(/\s+/).filter(Boolean); c.forEach(x => { if (!s.includes(x)) s.push(x); }); self.className = s.join(' '); },
      remove: (...c) => { self.className = self.className.split(/\s+/).filter(x => x && !c.includes(x)).join(' '); },
      toggle: (c, on) => { const want = on === undefined ? !self.classList.contains(c) : !!on; if (want) self.classList.add(c); else self.classList.remove(c); return want; },
    };
  }
  setAttribute(k, v) {
    this.attributes[k] = String(v);
    if (k === 'class') this.className = String(v);
    if (this.tagName === 'USE' && k === 'href') usedIcons.add(String(v));
  }
  getAttribute(k) { if (k === 'class') return this.className || null; return k in this.attributes ? this.attributes[k] : null; }
  removeAttribute(k) { delete this.attributes[k]; }
  hasAttribute(k) { return k in this.attributes; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter(x => x !== f); }
  dispatch(t, extra) {
    const ev = Object.assign({ type: t, target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} }, extra || {});
    (this.listeners[t] || []).slice().forEach(f => f(ev));
    return ev;
  }
  click() { return this.disabled ? null : this.dispatch('click'); }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  closest() { return null; }
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  focus() { document.activeElement = this; }
  blur() {}
  showModal() { this.open = true; }
  close() { this.open = false; }
  scrollIntoView() {}
  setSelectionRange() {}
  getBoundingClientRect() { return { top: 0, left: 0, right: 800, bottom: 100, width: 800, height: 100 }; }
  all(tag) { const out = []; const walk = n => n.childNodes.forEach(c => { if (c.tagName === tag.toUpperCase()) out.push(c); walk(c); }); walk(this); return out; }
  find(test) {
    let hit = null;
    const walk = n => n.childNodes.forEach(c => { if (!hit && c instanceof FakeElement && test(c)) hit = c; if (!hit) walk(c); });
    walk(this);
    return hit;
  }
}
const byId = {};
const docListeners = {};
const document = {
  createElement: t => new FakeElement(t),
  createElementNS: (ns, t) => new FakeElement(t, ns),
  createTextNode: t => new FakeText(t),
  getElementById: id => (byId[id] = byId[id] || Object.assign(new FakeElement('div'), { id: id })),
  querySelectorAll: () => [],
  addEventListener(t, f) { (docListeners[t] = docListeners[t] || []).push(f); },
  removeEventListener(t, f) { docListeners[t] = (docListeners[t] || []).filter(x => x !== f); },
  documentElement: new FakeElement('html'),
  body: new FakeElement('body'),
  activeElement: null,
  title: '',
};
function docSays(t, extra) { (docListeners[t] || []).slice().forEach(f => f(Object.assign({ type: t, target: document.body, preventDefault() {}, stopPropagation() {} }, extra || {}))); }
const winListeners = {};
const sent = [];
const copied = [];
const host = { answer: null, silent: false, context: null, first: null };
const storage = {
  throws: false, items: {},
  getItem(k) { if (this.throws) throw new Error('SecurityError'); return k in this.items ? this.items[k] : null; },
  setItem(k, v) { if (this.throws) throw new Error('SecurityError'); this.items[k] = String(v); },
};
const window = {
  location: { hash: '', pathname: '/', search: '' }, innerWidth: 1440, HUNTER_TRANSPORT: undefined,
  addEventListener(t, f) { (winListeners[t] = winListeners[t] || []).push(f); },
  removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  localStorage: storage,
};
function hostSays(data) { (winListeners.message || []).slice().forEach(f => f({ source: window.parent, data: data })); }
window.parent = { postMessage(m) {
  sent.push(m);
  const reply = host.answer ? host.answer(m) : undefined;
  if (reply) setTimeout(() => hostSays(reply), 0);
} };
const navigator = { platform: 'MacIntel', clipboard: { writeText: async t => { copied.push(t); } } };
const context = vm.createContext({ document, window, navigator, Node: FakeNode, console, setTimeout, clearTimeout,
  setInterval, clearInterval, Promise, URLSearchParams, JSON, Object, Array, String, Number, Math, Error, Set, Map,
  Date, RegExp, encodeURIComponent, decodeURIComponent, history: { replaceState() {} },
  requestAnimationFrame: f => setTimeout(f, 0) });
function load(file) { vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: file }); }
function js(expr) { return vm.runInContext(expr, context); }
function text(el) { return el ? el.textContent : ''; }
function settle(ms) { return new Promise(r => setTimeout(r, ms === undefined ? 5 : ms)); }
const PAGE_PATH = %PATHS%;
const TOOL_PATH = { hunter_app_preview: '/api/preview', hunter_app_run: '/api/run', hunter_app_pause: '/api/pause' };
function pathOf(name, args) {
  if (name !== 'hunter_app_page') return TOOL_PATH[name];
  return args.name === 'account' ? '/api/accounts/' + (args.params || {}).id : PAGE_PATH[args.name];
}
const calls = [];
function serve(answers, transport) {
  context.authFetch = async (path, opts) => {
    calls.push(['fetch', path, (opts && opts.method) || 'GET', opts && opts.body ? JSON.parse(opts.body) : null]);
    const key = path.split('?')[0];
    if (!(key in answers)) return { status: 404, ok: false, json: async () => ({ message: 'no ' + key }) };
    return { status: 200, ok: true, json: async () => answers[key] };
  };
  if (transport !== 'app') return;
  window.HUNTER_TRANSPORT = 'app';
  host.answer = m => {
    if (m.method === 'ui/initialize') {
      return { jsonrpc: '2.0', id: m.id, result: { protocolVersion: '2026-01-26', hostCapabilities: { serverTools: {} },
        hostContext: Object.assign({ theme: 'dark', displayMode: 'inline', availableDisplayModes: ['inline', 'fullscreen'] }, host.context || {}) } };
    }
    if (m.method === 'ui/notifications/initialized' && host.first) {
      return { jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: { structuredContent: host.first } };
    }
    if (m.method === 'tools/call') {
      const args = m.params.arguments || {};
      calls.push(['tool', m.params.name, args]);
      if (host.silent) return undefined;
      const key = pathOf(m.params.name, args);
      if (!(key in answers)) return { jsonrpc: '2.0', id: m.id, result: { isError: true, content: [{ type: 'text', text: 'Error executing tool ' + m.params.name + ': no ' + key }] } };
      return { jsonrpc: '2.0', id: m.id, result: { content: [{ type: 'text', text: 'Data for Hunter’s dashboard view.' }], structuredContent: answers[key] } };
    }
    if (m.id !== undefined) return { jsonrpc: '2.0', id: m.id, result: {} };
    return undefined;
  };
}
function report(root) {
  return {
    text: text(root), headers: root.all('th').map(text), cells: root.all('td').map(text),
    tables: root.all('table').map(t => t.all('th').map(text)),
    links: root.all('a').map(a => [text(a), a.getAttribute('href')]),
    buttons: root.all('button').map(b => [text(b), b.getAttribute('aria-label')]),
    images: root.all('img').length,
  };
}
""".replace("%PATHS%", json.dumps(PATHS))

FAIL = "})().catch(e => { console.error(e && e.stack || e); process.exit(1); });"


def run_js(body: str):
    """Run `body` after the stand-in DOM; it must print one JSON line with console.log."""
    done = subprocess.run([NODE, "-e", DOM + body], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def scripts() -> list[str]:
    index = (WEB / "index.html").read_text()
    return [str(WEB / name) for name in re.findall(r'src="/static/([^"]+\.js)"', index) if name != "auth.js"]


def _start(answers, transport, before) -> str:
    return (f"serve({json.dumps(answers or {})}, {json.dumps(transport)});\ncontext.signInFailed = false;\n{before}\n"
            f"{json.dumps(scripts())}.forEach(load);\n")


def render_page(page: str, parts: list, answers: dict, transport: str = "fetch", before: str = "") -> dict:
    """Draw PAGES[page](parts) and report its text, headers, cells, links, buttons, and what it asked for."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  if (window.HUNTER_TRANSPORT === 'app') await js('startBridge()');
  let view = await js('PAGES')[{json.dumps(page)}]({json.dumps(parts)});
  if (view instanceof FakeNode) view = {{ body: view }};
  const root = document.createElement('div');
  [].concat(view.actions || [], view.bar || [], view.body || []).forEach(n => {{ if (n) root.appendChild(n); }});
  console.log(JSON.stringify(Object.assign(report(root), {{ prompts: view.prompts || [], title: view.title || null,
    crumb: view.crumb || null, surface: view.surface || null, calls: calls, sent: sent.map(m => m.method),
    icons: Array.from(usedIcons) }})));
""" + FAIL
    return run_js(body)


def render_shell(answers: dict, transport: str = "fetch", before: str = "", ready: str = "", after: str = "") -> dict:
    """Boot the whole dashboard (boot(): the bridge in a view, then the first route) and report the shell.
    `before` runs before the scripts load, `ready` after they load, `after` once the first page is drawn."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  {ready}
  await js('boot()');
  await settle(30);
  {after}
  await settle(30);
  const shell = document.createElement('div');
  ['title', 'page-actions', 'page-bar', 'page'].forEach(id => shell.appendChild(document.getElementById(id)));
  console.log(JSON.stringify(Object.assign(report(shell), {{ title: text(document.getElementById('title')),
    page: text(document.getElementById('page')), toasts: text(document.getElementById('toasts')) + text(document.body),
    theme: document.documentElement.getAttribute('data-theme'), calls: calls, sent: sent.map(m => m.method),
    messages: sent.filter(m => m.method === 'ui/message').map(m => m.params.content[0].text), copied: copied,
    icons: Array.from(usedIcons) }})));
""" + FAIL
    return run_js(body)


def run_scripts(code: str, answers: dict | None = None, transport: str = "fetch", before: str = "") -> dict:
    """Load the scripts and run `code`, the body of an async function whose return value is printed as JSON."""
    body = _start(answers, transport, before) + f"""
(async () => {{
  const out = await (async () => {{ {code} }})();
  console.log(JSON.stringify(out === undefined ? null : out));
""" + FAIL
    return run_js(body)


def _plain(data):
    return json.loads(json.dumps(data, ensure_ascii=False, default=str))


async def real_answers(con, tmp_path):
    """Every page's answer from a seeded workspace (one company with three drafted emails, five won deals, a sorted
    reply), keyed by the /api path the browser pane reads; and the company's account id."""
    from conftest import drafted, reply_event, won_deals

    from hunter_outreach.dashboard import api

    account, _ = await drafted(con)
    won_deals(con, tmp_path)
    reply_event(con, "p-seed", sort="interested")
    answers = {}
    for name, path in PATHS.items():
        answers[path] = _plain(await api.page(con, name))
    answers[f"/api/accounts/{account}"] = _plain(await api.page(con, "account", {"id": account}))
    return answers, account
```

- [ ] **Step 2: Write the failing transport tests**

At the top of `outreach/tests/test_dashboard_render.py`, replace everything above `WS = {...}` (the docstring, imports, `DOM`, `run_js` and `render_page`) with:

```python
"""The dashboard's pages, drawn by their own scripts in node against a small stand-in DOM, from the JSON the API
answers, through the MCP Apps bridge and through fetch. What the owner reads is checked as text. Skipped without
node."""

import json

import pytest
from dashboard_js import ALL_PAGES, NODE, WEB, real_answers, render_page, render_shell, run_js

pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")
```

`render_card` further down uses `run_js` and `WEB` as before (now imported). Then append:

```python
BROWSER_ASK = "Open the Hunter dashboard in the browser pane."
VIEW_TOOLS = {"hunter_app_page", "hunter_app_preview", "hunter_app_run", "hunter_app_pause"}


async def test_every_page_renders_through_the_bridge_and_through_fetch(con, tmp_path):
    answers, account = await real_answers(con, tmp_path)
    for page, parts in ALL_PAGES:
        parts = [str(account) if p == "ACCOUNT" else p for p in parts]
        for transport in ("fetch", "app"):
            seen = render_page(page, parts, answers, transport)
            where = f"{page}/{'/'.join(parts)} via {transport}"
            assert seen["text"].strip(), where
            for bad in ("undefined", "NaN", "[object Object]", "Infinity"):  # a real bug in that page: fix it there
                assert bad not in seen["text"], (where, bad)
            kinds = {c[0] for c in seen["calls"]}
            if transport == "app":
                assert kinds == {"tool"} and {c[1] for c in seen["calls"]} <= VIEW_TOOLS, where
            else:
                assert kinds == {"fetch"}, where


def test_inside_claude_the_view_opens_on_the_page_the_tool_named_without_reading_it_again():
    account = {"workspace": WS, "account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example",
               "fit": "fits", "state": None, "checks": [], "need": None, "needs": [], "pages": [], "people": [],
               "emails": [], "replies": [], "emailed": 0, "replied": 0, "history": [], "note": "n", "data_note": "d"}
    first = {"view": "dashboard", "page": "accounts/7", "name": "account", "params": {"id": 7}, "data": account,
             "version": "0123456789"}
    seen = render_shell({}, "app", before=f"host.first = {json.dumps(first)};")
    assert "Accounts" in seen["title"] or "Lakeview Dental" in seen["title"]
    assert "Lakeview Dental" in seen["text"]  # title, actions, bar and page together
    assert not [c for c in seen["calls"] if c[0] == "tool"]
    assert seen["sent"][:2] == ["ui/initialize", "ui/notifications/initialized"]


def test_a_host_that_never_passes_a_call_on_says_so_and_offers_the_browser_pane():
    seen = render_shell({}, "app", before="host.silent = true;",
                        ready="js('HUNTER.timeouts.read = 30; HUNTER.timeouts.initial = 10;');",
                        after="await settle(80); const b = document.getElementById('page').find(e => e.tagName === 'BUTTON'); if (b) b.click(); await settle(20);")
    assert "This view cannot reach Hunter here" in seen["page"]
    assert seen["messages"] == [BROWSER_ASK]


def test_the_view_follows_the_host_theme_and_the_pane_defaults_to_dark():
    light = render_shell({"/api/home": home_answer()}, "app",
                         before="host.context = { theme: 'light' }; host.first = { view: 'dashboard', page: 'home', name: 'home', params: {}, data: " + json.dumps(home_answer()) + " };")
    assert light["theme"] == "light"
    changed = render_shell({"/api/home": home_answer()}, "app",
                           before="host.first = { view: 'dashboard', page: 'home', name: 'home', params: {}, data: " + json.dumps(home_answer()) + " };",
                           after="hostSays({ jsonrpc: '2.0', method: 'ui/notifications/host-context-changed', params: { theme: 'light' } });")
    assert changed["theme"] == "light"
    pane = render_shell({"/api/home": home_answer()}, "fetch")
    assert pane["theme"] == "dark"


def test_without_storage_or_clipboard_the_dashboard_still_works():
    seen = render_shell({"/api/home": home_answer()}, "fetch",
                        before="storage.throws = true; navigator.clipboard = undefined;",
                        after="js('remember')('hunter.sidebar', 'rail'); const ok = await js('askClaude')('How is the plan doing?'); document.body.appendChild(document.createTextNode(ok ? 'COPIED' : 'NOT COPIED'));")
    assert "Home" in seen["title"]
    assert "NOT COPIED" in seen["toasts"] and "Copying did not work here" in seen["toasts"]


def test_ask_claude_inside_claude_sends_the_words_to_the_chat():
    first = {"view": "dashboard", "page": "home", "name": "home", "params": {}, "data": home_answer()}
    seen = render_shell({"/api/home": home_answer()}, "app", before=f"host.first = {json.dumps(first)};",
                        after="await js('askClaude')('Check the next companies’ fit.');")
    assert seen["messages"] == ["Check the next companies’ fit."]
    assert "Sent to Claude" in seen["toasts"]
```

Add to `outreach/tests/test_dashboard_web.py`:

```python
def test_only_the_bridge_reaches_hunter_and_only_go_moves_between_pages():
    for path in sorted(WEB.glob("*.js")):
        if path.name in ("bridge.js", "auth.js"):
            continue
        text = path.read_text()
        assert "/api/" not in text and "authFetch" not in text, f"{path.name} reaches Hunter itself"
        assert "location.hash =" not in text, f"{path.name} navigates without go()"
    bridge = (WEB / "bridge.js").read_text()
    for word in ("ui/initialize", "ui/notifications/initialized", "tools/call", "ui/message",
                 "ui/notifications/size-changed", "ui/request-display-mode", "ui/open-link"):
        assert word in bridge, word
```

In `outreach/tests/test_dashboard_card.py`, extend `test_the_card_never_approves_sends_or_resumes` with `assert "ui/message" in html`.

- [ ] **Step 3: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_web.py outreach/tests/test_dashboard_card.py`
Expected: FAIL; the new render tests stop with `ReferenceError: startBridge is not defined` (or `readPage`), the web test with `bridge.js` missing.

- [ ] **Step 4: Create `web/bridge.js`**

```js
// How Hunter's dashboard reaches Hunter. Inside Claude (an MCP App view) every read and change is a tools/call to
// Hunter's app-only tools over the MCP Apps bridge; in the browser pane the same names go to /api with the pane's
// session (auth.js). Pages call call(name, params) and never know which. Nothing here builds markup from text.
'use strict';

const HUNTER = {
  mode: window.HUNTER_TRANSPORT === 'app' ? 'app' : 'fetch',
  host: {},            // the host context: theme, displayMode, availableDisplayModes, containerDimensions
  initial: null,       // outreach_dashboard's structuredContent: { view, page, name, params, data, version }
  where: '',           // the page shown inside Claude, as '#accounts/12' (a view does not rely on its own URL)
  unreachable: false,  // set once the host did not pass a tool call on to Hunter
  started: false,      // the host answered ui/initialize and was told we are initialized
  timeouts: { read: 10000, change: 45000, host: 8000, initial: 1500 },
};

class SignedOut extends Error {}
class Unreachable extends Error {}

const PAGE_PATHS = {
  home: '/api/home', outbound: '/api/outbound', outgoing: '/api/sequences/outgoing', held: '/api/sequences/held',
  replies: '/api/sequences/replies', reports: '/api/sequences/reports', accounts: '/api/accounts',
  people: '/api/people', opportunities: '/api/opportunities', setup: '/api/setup',
};

// What the page being drawn read: route() makes one per render, and call() fills in the workspace it describes.
let reading = null;

function query(params) {
  const q = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined && v !== 0) q.set(k, String(v)); });
  const s = q.toString();
  return s ? '?' + s : '';
}

function pagePath(name, params) {
  if (name === 'account') return '/api/accounts/' + encodeURIComponent(String((params || {}).id));
  if (!PAGE_PATHS[name]) throw new Error('There is no dashboard page called ' + name + '.');
  return PAGE_PATHS[name] + (name === 'accounts' ? query(params) : '');
}

// ── In the browser pane: /api with the pane's session ──

async function fetchJson(path, opts) {
  const response = await authFetch(path, opts);
  let body = null;
  try { body = await response.json(); } catch (e) { body = null; }
  if (response.status === 401) throw new SignedOut('signed out');
  if (!response.ok) throw new Error((body && body.message) || 'Hunter could not do that (' + response.status + ').');
  return body;
}

function postJson(path, data) {
  return fetchJson(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data || {}) });
}

function viaFetch(name, p) {
  if (name === 'hunter_app_page') return fetchJson(pagePath(p.name, p.params || {}));
  if (name === 'hunter_app_preview') return postJson('/api/preview', { action: p.action, inputs: p.inputs || {} });
  if (name === 'hunter_app_run') return postJson('/api/run', { preview_id: p.preview_id, action: p.action });
  if (name === 'hunter_app_pause') return postJson('/api/pause', { reason: p.reason || '' });
  return Promise.reject(new Error('The dashboard has no call named ' + name + '.'));
}

// ── Inside Claude: JSON-RPC over postMessage with the host ──

let rpcId = 0;
const pending = {};

function send(message) { window.parent.postMessage(message, '*'); }

function rpc(method, params, wait) {
  const id = ++rpcId;
  send({ jsonrpc: '2.0', id: id, method: method, params: params || {} });
  return new Promise(resolve => {
    pending[id] = resolve;
    setTimeout(() => { if (pending[id]) { delete pending[id]; resolve({ timedOut: true }); } }, wait || HUNTER.timeouts.host);
  });
}

function notify(method, params) { send({ jsonrpc: '2.0', method: method, params: params || {} }); }

function toolText(result) {
  const first = result && Array.isArray(result.content) ? result.content.find(c => c && c.type === 'text') : null;
  return first ? String(first.text || '') : '';
}

async function viaBridge(name, p) {
  if (HUNTER.unreachable) throw new Unreachable('unreachable');
  const wait = name === 'hunter_app_page' ? HUNTER.timeouts.read : HUNTER.timeouts.change;
  const answer = await rpc('tools/call', { name: name, arguments: p }, wait);
  if (answer.timedOut || answer.error) { HUNTER.unreachable = true; throw new Unreachable('unreachable'); }
  const result = answer.result || {};
  if (result.isError) throw new Error(toolText(result).replace(/^Error executing tool [\w-]+: /, '') || 'Hunter could not do that.');
  if (result.structuredContent && typeof result.structuredContent === 'object') return result.structuredContent;
  try { return JSON.parse(toolText(result)); } catch (e) { throw new Error('Hunter answered in a way the dashboard cannot read.'); }
}

// The first page comes with outreach_dashboard's own result: use it once instead of asking again.
function takeInitial(name, params) {
  const first = HUNTER.initial;
  if (!first || first.used || first.view !== 'dashboard' || !first.data || first.name !== name) return null;
  if (query(first.params || {}) !== query(params || {})) return null;
  first.used = true;
  return first.data;
}

async function call(name, params) {
  const into = reading;   // taken before the first await, so an older render's late answer lands in its own record
  const p = params || {};
  let body = HUNTER.mode === 'app' && name === 'hunter_app_page' ? takeInitial(p.name, p.params || {}) : null;
  if (!body) body = HUNTER.mode === 'app' ? await viaBridge(name, p) : await viaFetch(name, p);
  if (into && name === 'hunter_app_page' && body && body.workspace && typeof body.workspace === 'object') into.workspace = body.workspace;
  return body;
}

function readPage(name, params) { return call('hunter_app_page', { name: name, params: params || {} }); }

// ── The host: initialize, its context (theme, size, display mode), its notifications ──

let initialArrived = null;
const initialReady = new Promise(resolve => { initialArrived = resolve; });

function onHostMessage(event) {
  if (event.source !== window.parent) return;
  const m = event.data;
  if (!m || m.jsonrpc !== '2.0') return;
  if (m.id !== undefined && m.method === undefined) {   // an answer to one of ours
    const done = pending[m.id];
    if (done) { delete pending[m.id]; done(m.error ? { error: m.error } : { result: m.result || {} }); }
    return;
  }
  if (m.method === 'ui/notifications/tool-result') {
    const s = (m.params || {}).structuredContent;
    HUNTER.initial = s && typeof s === 'object' ? Object.assign({}, s) : { view: null };
    initialArrived(HUNTER.initial);
  } else if (m.method === 'ui/notifications/host-context-changed') {
    HUNTER.host = Object.assign({}, HUNTER.host, m.params || {});
    applyHost();
  } else if (m.id !== undefined) {   // a request we do not handle (teardown among them): answer it empty
    send({ jsonrpc: '2.0', id: m.id, result: {} });
  }
}

async function startBridge() {
  window.addEventListener('message', onHostMessage);
  const answer = await rpc('ui/initialize', {
    protocolVersion: '2026-01-26',
    appInfo: { name: 'hunter-dashboard', version: '1' }, clientInfo: { name: 'hunter-dashboard', version: '1' },
    appCapabilities: { availableDisplayModes: ['inline', 'fullscreen'] }, capabilities: {},
  });
  HUNTER.host = Object.assign({}, (answer.result && answer.result.hostContext) || {});
  notify('ui/notifications/initialized');
  HUNTER.started = true;
  applyHost();
  return HUNTER.host;
}

function waitForInitial() {
  return Promise.race([initialReady, new Promise(resolve => setTimeout(() => resolve(null), HUNTER.timeouts.initial))]);
}

function themeNow() {
  if (HUNTER.mode === 'app') return HUNTER.host.theme === 'light' ? 'light' : 'dark';
  const light = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
  return light ? 'light' : 'dark';
}

const INLINE_HEIGHT = 720;

function viewHeight() {
  const d = HUNTER.host.containerDimensions || {};
  if (HUNTER.host.displayMode === 'fullscreen' && d.height) return d.height;
  return Math.max(480, Math.min(INLINE_HEIGHT, d.maxHeight || d.height || INLINE_HEIGHT));
}

function applyHost() {
  const root = document.documentElement;
  root.setAttribute('data-theme', themeNow());
  root.setAttribute('data-mode', HUNTER.mode);
  if (HUNTER.mode !== 'app' || !HUNTER.started) return;
  root.setAttribute('data-display', HUNTER.host.displayMode === 'fullscreen' ? 'fullscreen' : 'inline');
  const height = viewHeight();
  root.style.setProperty('--view-height', height + 'px');
  notify('ui/notifications/size-changed', { height: height });
  if (typeof onDisplayChanged === 'function') onDisplayChanged();
}

function canFullscreen() {
  return HUNTER.mode === 'app' && (HUNTER.host.availableDisplayModes || []).includes('fullscreen');
}

async function setDisplayMode(mode) {
  const answer = await rpc('ui/request-display-mode', { mode: mode });
  const got = answer.result && answer.result.mode;
  if (got) { HUNTER.host.displayMode = got; applyHost(); }
  return got || null;
}

function openLink(url) {
  if (!/^https?:\/\//i.test(String(url || ''))) return Promise.resolve(false);
  return rpc('ui/open-link', { url: String(url) }).then(a => !!(a.result && !a.result.isError));
}

// ── Ask Claude: into the chat inside Claude, onto the clipboard in the pane ──

async function askClaude(text) {
  const words = String(text || '').trim();
  if (!words) return false;
  if (HUNTER.mode === 'app') {
    const answer = await rpc('ui/message', { role: 'user', content: [{ type: 'text', text: words }] });
    if (answer.result && !answer.result.isError) { toast('Sent to Claude', 'good'); return true; }
  }
  try {
    await navigator.clipboard.writeText(words);
    toast(HUNTER.mode === 'app' ? 'Claude did not take it here, so it was copied. Paste it into the chat.' : 'Copied. Paste it into your chat with Claude.', 'good');
    return true;
  } catch (e) {
    toast('Copying did not work here. Select this and copy it: ' + words, 'bad');
    return false;
  }
}

// ── Where we are, and small preferences a sandboxed view may not be allowed to keep ──

function currentHash() { return HUNTER.mode === 'app' ? HUNTER.where : (window.location.hash || ''); }

function go(href) {
  const target = String(href || '#home');
  if (HUNTER.mode === 'app') { HUNTER.where = target; route(); return; }
  if (window.location.hash === target) route();
  else window.location.hash = target;
}

function recall(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }

function remember(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* not kept here */ } }
```

- [ ] **Step 5: Use the bridge in `app.js`, the pages and `index.html`**

In `web/index.html` add `<script src="/static/bridge.js" defer></script>` directly before `<script src="/static/app.js" defer></script>`.

In `web/app.js`:
- delete `class SignedOut extends Error {}`, the whole `// ── API ──` section (`reading`, `api`, `post`, `query`), and `copyLine` users are handled in `pages.js` below;
- replace `previewAndRun` with:

```js
async function previewAndRun(action, inputs, details) {
  const shown = await call('hunter_app_preview', { action: action, inputs: inputs || {} });
  if (!(await confirmPreview(shown, details ? details(shown) : null))) return null;
  return call('hunter_app_run', { preview_id: shown.preview_id, action: action });
}
```

- in `failed`, treat `Unreachable` like `SignedOut`: `if (err instanceof SignedOut || err instanceof Unreachable) { route(); return; }`;
- add below `signedOutView`:

```js
const BROWSER_ASK = 'Open the Hunter dashboard in the browser pane.';
const UNREACHABLE_TITLE = 'This view cannot reach Hunter here';
const UNREACHABLE_WORDS = 'This chat app shows the dashboard but does not pass its clicks on to Hunter. The dashboard in the browser pane does the same things.';

function unreachableView() {
  return h('div', { class: 'signin' }, h('h2', { text: UNREACHABLE_TITLE }), h('p', { class: 'muted', text: UNREACHABLE_WORDS }),
    h('button', { type: 'button', class: 'btn', text: 'Ask Claude to open it in the browser pane', onclick: () => askClaude(BROWSER_ASK) }));
}
```

- in `parseHash`, read `currentHash()` instead of `window.location.hash`;
- in `route`, change the catch to `view = err instanceof SignedOut ? signedOutView() : err instanceof Unreachable ? unreachableView() : h('div', { class: 'error' }, h('p', { text: (err && err.message) || String(err) }));`;
- replace `boot` with (the search box stays until Task 3):

```js
async function boot() {
  applyHost();
  const search = document.getElementById('search');
  let timer = null;
  search.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      STATE.q = search.value.trim().slice(0, 100);
      STATE.offset = 0;
      const where = parseHash();
      if (where.page === 'accounts' && !where.parts.length) route();
      else go('#accounts');
    }, 250);
  });
  document.addEventListener('click', onLinkClick);
  if (HUNTER.mode === 'app') {
    await startBridge();
    const first = await waitForInitial();
    HUNTER.where = first && first.view === 'dashboard' && first.page ? '#' + first.page : '#home';
  } else {
    window.addEventListener('hashchange', route);
  }
  return route();
}

// Inside Claude a link to a page moves within the view, and an outside link asks the host to open it.
function onLinkClick(event) {
  const a = event.target && event.target.closest ? event.target.closest('a[href]') : null;
  if (!a || HUNTER.mode !== 'app') return;
  const href = a.getAttribute('href') || '';
  if (href.startsWith('#')) { event.preventDefault(); go(href); }
  else if (a.getAttribute('target') === '_blank') { event.preventDefault(); openLink(href); }
}

document.addEventListener('DOMContentLoaded', () => { boot(); });
```

- in Home, replace `await api('/api/home')` with `await readPage('home')` and every `window.location.hash = X` with `go(X)`.

In `web/pages.js`: `api('/api/outbound')` → `readPage('outbound')`; `api('/api/sequences/outgoing')` → `readPage('outgoing')`; `held`, `replies`, `reports` the same way; in `heldView` the `onRow` becomes `e => { if (e.account_id) go('#accounts/' + e.account_id); }`; replace `copyLine` with:

```js
function copyLine(text) {
  return h('div', { class: 'copy-line' }, h('span', { text: text }),
    h('button', { type: 'button', class: 'btn', text: 'Ask Claude', onclick: () => askClaude(text) }));
}
```

In `web/records.js`: `api('/api/accounts' + query({...}))` → `readPage('accounts', { fit: STATE.fit, tier: STATE.tier, q: STATE.q, offset: STATE.offset })`; `api('/api/accounts/' + id)` → `readPage('account', { id: id })`; `api('/api/people')` → `readPage('people')`; `api('/api/opportunities')` → `readPage('opportunities')`; `window.location.hash = '#accounts/' + r.account_id` → `go('#accounts/' + r.account_id)`.

In `web/setup.js`: `api('/api/setup')` → `readPage('setup')`; `post('/api/pause', { reason: 'Paused from the dashboard' })` → `call('hunter_app_pause', { reason: 'Paused from the dashboard' })`.

- [ ] **Step 6: Let the card ask for the view where there is no link (`web/card.html`)**

Replace the body of `open(button, line)` with:

```js
  function open(button, line) {
    button.disabled = true;
    line.textContent = 'Opening the dashboard…';
    rpc('tools/call', {name: 'outreach_dashboard', arguments: {page: 'home'}}, 15000).then(function (r) {
      var url = linkFrom(result(r));
      if (url && /^http:\/\/127\.0\.0\.1:\d+\/#code=[A-Za-z0-9_-]+$/.test(url)) {
        return rpc('ui/open-link', {url: url}, 5000).then(function (o) {
          var ok = result(o);
          if (!ok || ok.isError) throw new Error('not opened');
          line.textContent = 'Opened in your browser pane.';
        });
      }
      // A chat app that shows the dashboard itself answers with the view, not a link: ask Claude to open it here.
      return rpc('ui/message', {role: 'user', content: [{type: 'text', text: 'Open the Hunter dashboard.'}]}, 5000).then(function (m) {
        var sent = result(m);
        if (!sent || sent.isError) throw new Error('not sent');
        line.textContent = 'Asked Claude to open the dashboard.';
      });
    }).catch(function () {
      line.textContent = 'Ask Claude: “open the Hunter dashboard”.';
    }).then(function () { button.disabled = false; resized(); });
  }
```

- [ ] **Step 7: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_web.py outreach/tests/test_dashboard_card.py`
Expected: all pass (the old render tests still pass: they read the same answers through fetch).

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 8: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web/bridge.js outreach/hunter_outreach/dashboard/web/index.html \
  outreach/hunter_outreach/dashboard/web/app.js outreach/hunter_outreach/dashboard/web/pages.js \
  outreach/hunter_outreach/dashboard/web/records.js outreach/hunter_outreach/dashboard/web/setup.js \
  outreach/hunter_outreach/dashboard/web/card.html outreach/tests/dashboard_js.py outreach/tests/test_dashboard_render.py \
  outreach/tests/test_dashboard_web.py outreach/tests/test_dashboard_card.py
git commit -m "feat: The dashboard's pages reach Hunter through the MCP Apps bridge inside Claude and /api in the pane" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 3: The visual system: tokens, Lucide sprite, components and the shell

**Files:**
- Create: `scripts/dashboard_sprite.py`
- Create (generated): `outreach/hunter_outreach/dashboard/web/icons.svg`, `outreach/hunter_outreach/dashboard/web/icons-LICENSE.txt`
- Create: `outreach/hunter_outreach/dashboard/web/tokens.css`
- Rewrite: `outreach/hunter_outreach/dashboard/web/app.css`
- Create: `outreach/hunter_outreach/dashboard/web/ui.js`
- Rewrite: `outreach/hunter_outreach/dashboard/web/app.js` (the shell; Home moves out)
- Create: `outreach/hunter_outreach/dashboard/web/home.js` (today's Home code, moved unchanged; rebuilt in Task 4)
- Rewrite: `outreach/hunter_outreach/dashboard/web/index.html`
- Modify: `outreach/hunter_outreach/dashboard/web/records.js` (drop the `#search` reference)
- Modify: `outreach/NOTICE` (Lucide, ISC)
- Modify: `outreach/tests/dashboard_js.py` (gets `WS` and `home_answer`), `outreach/tests/test_dashboard_render.py` (imports them)
- Create: `outreach/tests/test_dashboard_ui.py`
- Modify: `outreach/tests/test_dashboard_web.py` (new ids, files; the old colour test goes)

**Interfaces:**
- Consumes: Task 2's `bridge.js` (`HUNTER`, `call`, `readPage`, `askClaude`, `go`, `currentHash`, `recall`, `remember`, `startBridge`, `waitForInitial`, `applyHost`, `canFullscreen`, `setDisplayMode`, `openLink`, `reading`, `SignedOut`, `Unreachable`).
- Produces: every `ui.js` and `app.js` name in "Shared: names every task relies on", with the signatures in Steps 5–6; the CSS classes in Step 4; the page view contract. Old helpers `widget, empty, tag, tierTag, fitTag, stat, rowsList, row` stay as shims over the new components until Task 7 removes them, so pages not yet rebuilt keep working.

- [ ] **Step 1: Build the sprite (one download, then a script)**

Create `scripts/dashboard_sprite.py`:

```python
"""Build the dashboard's icon sprite from a lucide-static package folder and Hunter's own mark. Run by hand, once per
icon change; the sprite is committed.

    npm pack lucide-static@1.92.0 --pack-destination <scratch>
    mkdir <scratch>/lucide && tar -xzf <scratch>/lucide-static-1.92.0.tgz -C <scratch>/lucide
    uv run python scripts/dashboard_sprite.py <scratch>/lucide/package

Writes outreach/hunter_outreach/dashboard/web/icons.svg (one <symbol id="i-<name>"> per icon in ICONS, plus
"hunter-mark" and "hunter-word" from docs/brand/) and icons-LICENSE.txt (Lucide's ISC licence).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "outreach" / "hunter_outreach" / "dashboard" / "web"
BRAND = ROOT / "docs" / "brand"
ICONS = (
    "activity", "arrow-right", "arrow-up", "arrow-up-right", "bell", "briefcase-business", "calendar",
    "calendar-clock", "check", "check-check", "chevron-down", "chevron-left", "chevron-right", "circle-alert",
    "circle-check", "circle-dashed", "circle-dollar-sign", "clock-alert", "columns-3", "corner-down-left", "database",
    "ellipsis-vertical", "file-search", "globe", "history", "house", "inbox", "info", "lightbulb", "list-checks",
    "list-filter", "loader-circle", "mail", "mail-check", "maximize-2", "message-circle", "message-square-quote",
    "minimize-2", "panel-left", "panel-left-open", "pause", "play", "plus", "radar", "reply", "search",
    "search-check", "send", "shield-check", "sliders-horizontal", "split", "target", "trash-2", "triangle-alert",
    "users", "users-round", "x",
)
INNER = re.compile(r"<svg\b[^>]*>(.*)</svg>", re.S)


def symbol(name: str, svg: str) -> str:
    inner = INNER.search(svg)
    if not inner:
        raise SystemExit(f"{name}.svg has no <svg> element.")
    body = re.sub(r"<!--.*?-->", "", inner.group(1), flags=re.S)
    return f'<symbol id="i-{name}" viewBox="0 0 24 24">{" ".join(body.split())}</symbol>'


def brand() -> list[str]:
    polygons = re.findall(r"<polygon[^>]*/>", (BRAND / "hunter-mark-white.svg").read_text())
    letters = re.findall(r"<path[^>]*/>", (BRAND / "hunter-wordmark-white.svg").read_text())
    return [f'<symbol id="hunter-mark" viewBox="1 1 6 6">{"".join(polygons)}</symbol>',
            f'<symbol id="hunter-word" viewBox="560.7 93.3 1353.9 246.1">{"".join(letters)}</symbol>']


def main(package: str) -> None:
    folder = Path(package)
    version = json.loads((folder / "package.json").read_text())["version"]
    missing = [name for name in ICONS if not (folder / "icons" / f"{name}.svg").is_file()]
    if missing:
        raise SystemExit(f"Not in lucide-static {version}: {', '.join(missing)}. Find each one's current name in "
                         "that package and use it in ICONS and in the scripts.")
    licence = folder / "LICENSE"
    if not licence.is_file():
        raise SystemExit("The package has no LICENSE file; the ISC text must ship with the sprite.")
    symbols = [symbol(name, (folder / "icons" / f"{name}.svg").read_text()) for name in ICONS]
    head = (f"<!-- Lucide icons from lucide-static {version} (https://lucide.dev), ISC licence: icons-LICENSE.txt. "
            "Hunter's mark and wordmark from docs/brand/. -->")
    sprite = (f'{head}\n<svg xmlns="http://www.w3.org/2000/svg" class="sprite" aria-hidden="true" focusable="false">\n'
              + "\n".join(symbols + brand()) + "\n</svg>\n")
    (WEB / "icons.svg").write_text(sprite)
    (WEB / "icons-LICENSE.txt").write_text(f"Lucide icons (lucide-static {version}), https://lucide.dev\n\n"
                                           + licence.read_text())
    print(f"{len(ICONS)} icons from lucide-static {version}")


if __name__ == "__main__":
    main(sys.argv[1])
```

Run (scratchpad is `/private/tmp/claude-501/s/469609719742/scratchpad`; use the session's own scratchpad if it differs):

```bash
S=/private/tmp/claude-501/s/469609719742/scratchpad/lucide && mkdir -p "$S" && \
  npm pack lucide-static@1.92.0 --pack-destination "$S" && tar -xzf "$S/lucide-static-1.92.0.tgz" -C "$S" && \
  uv run python scripts/dashboard_sprite.py "$S/package"
```
Expected: `57 icons from lucide-static 1.92.0`. If it names a missing icon, look its current name up in `$S/package/icons/` (Lucide renames rarely; the old names `home`, `more-vertical`, `loader-2`, `alert-triangle`, `alert-circle`, `check-circle` are the usual suspects), use the new name in `ICONS` and everywhere this plan names it, and say so in the task report.

In `outreach/NOTICE`, after the Geist paragraph, add:

```
The dashboard ships Lucide icons (lucide-static 1.92.0, https://lucide.dev), Copyright (c) for portions of Lucide
are held by Cole Bemis 2013-2022 as part of Feather (MIT), and all other copyright for Lucide is held by the Lucide
contributors, under the ISC licence; the licence is in hunter_outreach/dashboard/web/icons-LICENSE.txt.
```
(Copy the copyright lines exactly as they appear in the package's `LICENSE`; if they differ from the two above, use the package's.)

- [ ] **Step 2: Write the failing tests**

Move `WS` and `home_answer` from `outreach/tests/test_dashboard_render.py` into `outreach/tests/dashboard_js.py` (unchanged), and import them there: `from dashboard_js import ALL_PAGES, NODE, WS, WEB, home_answer, real_answers, render_page, render_shell, run_js`.

Create `outreach/tests/test_dashboard_ui.py`:

```python
"""The visual system: tokens (dark from the visual spec, light from the same scale), the icon sprite, the components
and the shell, run in node against the stand-in DOM. Skipped without node where it needs node."""

import importlib.util
import re

import pytest
from dashboard_js import ALL_PAGES, NODE, WEB, WS, home_answer, real_answers, render_page, render_shell, run_scripts

needs_node = pytest.mark.skipif(not NODE, reason="node is not installed")
ROOT = WEB.parents[3]
ICON_NAMED = re.compile(r"""(?:icon|trailing)\s*[:(]\s*'([a-z0-9-]+)'""")
SPEC_DARK = {
    "--bg-app": "#1E1C1A", "--bg-sunken": "#232120", "--bg-bar": "#292726", "--bg-raised": "#2E2C28",
    "--bg-hover": "#343230", "--bg-active-nav": "#2E2C28", "--bg-button": "#46423E", "--bg-button-hover": "#4F4B47",
    "--bg-chip": "#3A3835", "--bg-kbd": "#232120", "--bg-track": "#46423E", "--bg-toggle-off": "#5C5852",
    "--bg-scrim": "rgb(12 11 10 / 0.6)", "--line": "#3A3836", "--line-soft": "#343230", "--line-strong": "#575350",
    "--line-input": "#4F4D49", "--line-divider": "#3A3836", "--text-1": "#F5F3F0", "--text-2": "#B5B1AD",
    "--text-3": "#9D9996", "--text-4": "#8E8A85", "--icon": "#6F6B67", "--icon-hover": "#B5B1AD",
    "--accent": "#4882CE", "--accent-text": "#6E9BD8", "--accent-tint": "#2D3038", "--accent-tint-line": "#354051",
    "--accent-strong": "#3D74BF", "--dot-green": "#3FCF6B", "--dot-amber": "#FBBD0A", "--dot-red": "#F04A50",
    "--dot-blue": "#4BA3FF", "--dot-violet": "#C27DFF", "--dot-grey": "#8E8981",
    "--home": "#F5D90A", "--home-tile": "#343127", "--home-line": "#484435", "--home-nav": "#3A352B",
    "--outbound": "#3D8BF2", "--outbound-tile": "#2B2C30", "--outbound-line": "#3A4250", "--outbound-nav": "#363A3F",
    "--sequences": "#6E70F5", "--sequences-tile": "#2C2B30", "--sequences-line": "#3E3D52",
    "--sequences-nav": "#37363B", "--accounts": "#E6559A", "--accounts-tile": "#37292B",
    "--accounts-line": "#55343F", "--accounts-nav": "#453236", "--people": "#2DBFA5", "--people-tile": "#29302D",
    "--people-line": "#344A44", "--people-nav": "#2F3A36", "--opportunities": "#F08A3C",
    "--opportunities-tile": "#362D26", "--opportunities-line": "#54402F", "--opportunities-nav": "#42352B",
    "--setup": "#B5B1AD", "--setup-tile": "#302E2C", "--setup-line": "#45423F", "--setup-nav": "#3A3836",
}


def themes():
    css = (WEB / "tokens.css").read_text()
    parse = lambda block: dict((k, v.strip()) for k, v in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block))
    dark = re.search(r':root,\s*\[data-theme="dark"\]\s*\{(.*?)\n\}', css, re.S).group(1)
    light = re.search(r'\[data-theme="light"\]\s*\{(.*?)\n\}', css, re.S).group(1)
    return parse(dark), parse(light)


def luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_the_dark_tokens_are_the_visual_spec_s_and_the_light_theme_defines_every_one():
    dark, light = themes()
    for name, value in SPEC_DARK.items():
        assert dark.get(name) == value, name
    assert set(dark) == set(light), set(dark) ^ set(light)


def test_text_stays_readable_in_both_themes():
    for theme in themes():
        assert contrast(theme["--text-3"], theme["--bg-raised"]) >= 4.5
        assert contrast(theme["--text-2"], theme["--bg-sunken"]) >= 4.5
        assert contrast(theme["--text-1"], theme["--bg-app"]) >= 7


def test_the_sprite_holds_the_icons_the_dashboard_names_and_its_licence_ships():
    spec = importlib.util.spec_from_file_location("dashboard_sprite", ROOT / "scripts" / "dashboard_sprite.py")
    sprite_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sprite_script)
    svg = (WEB / "icons.svg").read_text()
    ids = set(re.findall(r'<symbol id="([a-z0-9-]+)"', svg))
    icons = {i[2:] for i in ids if i.startswith("i-")}
    assert {"hunter-mark", "hunter-word"} <= ids and icons == set(sprite_script.ICONS)
    sources = "\n".join(p.read_text() for p in sorted(WEB.glob("*.js"))) + (WEB / "index.html").read_text()
    named = set(ICON_NAMED.findall(sources)) | set(re.findall(r"#i-([a-z0-9-]+)", sources))
    assert named <= icons, named - icons
    assert "lucide-static 1.92.0" in svg[:300] and "ISC" in svg[:300]
    assert "ISC" in (WEB / "icons-LICENSE.txt").read_text()
    assert "Lucide" in (WEB.parents[2] / "NOTICE").read_text()


def test_the_sidebar_has_the_seven_pages_and_nothing_hunter_does_not_have():
    html = (WEB / "index.html").read_text()
    items = re.findall(r'<a class="nav-item" href="(#[^"]+)" data-page="([a-z]+)"', html)
    assert [page for _, page in items] == ["home", "outbound", "sequences", "accounts", "people", "opportunities", "setup"]
    for word in ("Chat", "Automations", "Meetings", "Templates", "Add widget"):
        assert word not in html, word
    for piece in ("<!--hunter:sprite-->", 'id="open-palette"', 'id="kbd-mod"', 'id="collapse"', 'id="bell"',
                  'id="page-tile"', 'id="page-icon"', 'id="page-actions"', 'id="page-bar"', 'id="toasts"'):
        assert piece in html, piece


def test_no_file_names_the_product_the_look_was_measured_from():
    files = list(WEB.glob("*.js")) + list(WEB.glob("*.css")) + [WEB / "index.html"]
    for path in files:
        assert not re.search(r"\brox\b", path.read_text(), re.I), path.name


@needs_node
def test_a_bar_over_nothing_draws_a_bare_track_and_says_so():
    got = run_scripts("""
      const bar = js('segBar')([{ label: 'Sent today', count: 0, dot: 'blue' }], 0, { title: 'Sent today' });
      const some = js('segBar')([{ label: 'Interested', count: 3, dot: 'green' }, { label: 'Opted out', count: 1, dot: 'violet' }], 40);
      return { parts: bar.childNodes.length, label: bar.getAttribute('aria-label'),
               grow: some.childNodes.map(n => n.style.props['flex-grow']),
               titles: some.childNodes.map(n => n.getAttribute('title')) };""")
    assert got["parts"] == 0 and got["label"] == "Sent today. Sent today: 0 of 0."
    assert got["grow"] == ["3", "1", "36"] and got["titles"][:2] == ["Interested: 3 of 40", "Opted out: 1 of 40"]


@needs_node
def test_avatars_show_a_letter_or_a_question_mark_never_markup():
    got = run_scripts("""
      const a = n => js('avatar')(n).getAttribute('data-initial');
      return [a('Lakeview Dental'), a('  émile'), a('<img src=x>'), a(''), a(null), a('42 Dental')];""")
    assert got == ["L", "É", "?", "?", "?", "4"]


@needs_node
def test_need_chips_use_the_five_labels_verbatim_with_their_dots():
    got = run_scripts("""
      const c = t => { const el = js('needChip')(t === null ? null : { tier: t }); return [el.textContent, el.firstChild.className]; };
      return ['strong', 'some', 'none', 'unchecked', 'met', null].map(c);""")
    assert got == [["Strong need evidence", "dot dot-green"], ["Some need evidence", "dot dot-blue"],
                   ["No need evidence found", "dot dot-grey"], ["Not checked enough", "dot dot-hollow"],
                   ["Need may already be met", "dot dot-amber"], ["Not checked enough", "dot dot-hollow"]]


def test_the_five_need_tier_labels_live_in_ui_js_only_and_match_the_api():
    from hunter_outreach.dashboard import api

    ui = (WEB / "ui.js").read_text()
    for key, label in api.TIER_LABELS.items():
        assert f"{key}: '{label}'" in ui, key
        for path in WEB.glob("*.js"):
            if path.name != "ui.js":
                assert label not in path.read_text(), (path.name, label)


@needs_node
def test_tables_show_a_dash_for_missing_values_and_the_total_in_the_first_header():
    got = run_scripts("""
      const t = js('table')([{ label: 'Company', key: 'name' }, { label: 'State', key: 'state' }, { label: 'Sent', key: 'sent', num: true }],
        [{ name: 'Lakeview Dental', state: null, sent: 0 }], { total: 220, numbers: true });
      return { th: t.all('th').map(x => x.textContent), td: t.all('td').map(x => x.textContent) };""")
    assert got["th"] == ["Row", "Company (220)", "State", "Sent"]
    assert got["td"] == ["1", "Lakeview Dental", "—", "0"]


@needs_node
def test_the_shell_draws_the_page_header_and_the_workspace():
    seen = render_shell({"/api/home": home_answer(workspace={"name": "demo", "demo": True, "label": "Demo — invented data"})},
                        after="document.body.appendChild(document.createTextNode('TILE=' + document.getElementById('page-tile').getAttribute('data-page') + ' ICON=' + document.getElementById('page-icon').getAttribute('href') + ' WS=' + document.getElementById('ws-name').textContent + ' NOTE=' + document.getElementById('ws-note').textContent + ' AV=' + document.getElementById('ws-avatar').textContent));")
    assert seen["title"] == "Home"
    assert "TILE=home ICON=#i-house WS=demo NOTE=Demo — invented data AV=DE" in seen["toasts"]


@needs_node
def test_the_sidebar_collapses_to_the_rail_and_remembers_it_only_where_it_can():
    after = ("document.getElementById('collapse').click(); document.body.appendChild(document.createTextNode("
             "'RAIL=' + document.getElementById('shell').classList.contains('rail') + ' KEPT=' + storage.items['hunter.sidebar']));")
    kept = render_shell({"/api/home": home_answer()}, after=after)
    assert "RAIL=true KEPT=rail" in kept["toasts"]
    sandboxed = render_shell({"/api/home": home_answer()}, before="storage.throws = true;", after=after)
    assert "RAIL=true KEPT=undefined" in sandboxed["toasts"]


@needs_node
def test_command_k_opens_the_palette_with_the_pages_and_finds_companies():
    accounts = {"workspace": WS, "leads": [{"account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example",
                                            "need": {"tier": "strong"}}],
                "counts": {}, "tier_counts": {}, "total": 1, "offset": 0, "limit": 8, "need_set": True,
                "need_signals": 3, "need_met_signals": 0, "fits": [], "tiers": []}
    answers = {"/api/home": home_answer(), "/api/accounts": accounts}
    opened = render_shell(answers, after="docSays('keydown', { key: 'k', metaKey: true });")
    for word in ("Pages", "Home", "Outbound", "Sequences", "Accounts", "People", "Opportunities", "Setup"):
        assert word in opened["toasts"], word
    typed = render_shell(answers, after="""docSays('keydown', { key: 'k', ctrlKey: true });
      const input = document.body.find(e => e.tagName === 'INPUT' && e.className === 'palette-input');
      input.value = 'Lake'; input.dispatch('input'); await settle(260);""")
    assert "Companies" in typed["toasts"] and "Lakeview Dental" in typed["toasts"]
    assert "Strong need evidence" in typed["toasts"]
    assert ["fetch", "/api/accounts?q=Lake&limit=8", "GET", None] in typed["calls"]


@needs_node
async def test_every_icon_a_page_draws_is_in_the_sprite(con, tmp_path):
    answers, account = await real_answers(con, tmp_path)
    ids = set(re.findall(r'<symbol id="([a-z0-9-]+)"', (WEB / "icons.svg").read_text()))
    drawn = set()
    for page, parts in ALL_PAGES:
        drawn |= set(render_page(page, [str(account) if p == "ACCOUNT" else p for p in parts], answers)["icons"])
    assert {i.lstrip("#") for i in drawn} <= ids, {i.lstrip("#") for i in drawn} - ids
```

In `outreach/tests/test_dashboard_web.py`: delete `test_the_theme_uses_the_spec_s_colours_and_no_shadow`; in `test_every_sidebar_page_has_its_hash_link` replace `'id="search"'` with `'id="open-palette"'`; in `test_the_shell_and_its_files_are_served_with_their_types` add `("/static/tokens.css", "text/css"), ("/static/bridge.js", "text/javascript"), ("/static/ui.js", "text/javascript"), ("/static/icons.svg", "image/svg+xml")`.

- [ ] **Step 3: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_ui.py outreach/tests/test_dashboard_web.py`
Expected: FAIL (`tokens.css` missing; `segBar` not defined; `id="open-palette"` missing).

- [ ] **Step 4: Write `web/tokens.css` and `web/app.css`**

`web/tokens.css`:

```css
/* Hunter's dashboard tokens. Dark is the default and is the visual spec's scale; [data-theme="light"] is the same
   scale on warm paper, chosen when the host (or the browser) asks for light. Components use these names only. */
@font-face { font-family: "Geist"; font-style: normal; font-weight: 100 900; font-display: swap; src: url(/static/fonts/geist.woff2) format("woff2"); }
@font-face { font-family: "Geist Mono"; font-style: normal; font-weight: 100 900; font-display: swap; src: url(/static/fonts/geist-mono.woff2) format("woff2"); }

:root {
  --r-xs:4px; --r-sm:6px; --r-md:8px; --r-lg:12px; --r-xl:14px; --r-full:999px;
  --sans:"Geist",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  --mono:"Geist Mono",ui-monospace,SFMono-Regular,Menlo,monospace;
  --ease:cubic-bezier(.2,0,0,1); --t-fast:120ms; --t-med:180ms;
}

:root, [data-theme="dark"] {
  color-scheme: dark;
  --bg-app:#1E1C1A; --bg-sunken:#232120; --bg-bar:#292726; --bg-raised:#2E2C28; --bg-hover:#343230; --bg-active-nav:#2E2C28;
  --bg-button:#46423E; --bg-button-hover:#4F4B47; --bg-chip:#3A3835; --bg-kbd:#232120; --bg-track:#46423E; --bg-toggle-off:#5C5852;
  --bg-scrim:rgb(12 11 10 / 0.6);
  --line:#3A3836; --line-soft:#343230; --line-strong:#575350; --line-input:#4F4D49; --line-divider:#3A3836; --line-panel:#33312D; --line-kbd:#42403E;
  --text-1:#F5F3F0; --text-2:#B5B1AD; --text-3:#9D9996; --text-4:#8E8A85; --text-empty:#D6D3CF; --icon:#6F6B67; --icon-hover:#B5B1AD; --brand:#8A8580;
  --accent:#4882CE; --accent-text:#6E9BD8; --accent-tint:#2D3038; --accent-tint-line:#354051; --accent-strong:#3D74BF; --accent-strong-line:#4A80CC; --on-accent:#FFFFFF;
  --dot-green:#3FCF6B; --dot-amber:#FBBD0A; --dot-red:#F04A50; --dot-blue:#4BA3FF; --dot-violet:#C27DFF; --dot-grey:#8E8981;
  --ghost:#3A3835; --ghost-line:#4A4744; --ghost-hover:#43403D;
  --danger-line:#6A3A3B; --danger-text:#F2A3A6; --danger-hover:#4A3333;
  --chip-hover:#43403D; --badge:rgb(255 255 255 / 0.06); --badge-selected:rgb(72 130 206 / 0.18); --row-selected:rgb(72 130 206 / 0.08);
  --dots:rgb(255 255 255 / 0.05); --shimmer:rgb(255 255 255 / 0.03); --skeleton:#2E2C28; --skeleton-raised:#343230;
  --caveat-fill:rgb(251 189 10 / 0.08); --caveat-line:rgb(251 189 10 / 0.22); --error-fill:rgb(240 74 80 / 0.08); --error-line:rgb(240 74 80 / 0.25);
  --avatar-1:#3B3A52; --avatar-2:#3A4A44; --avatar-3:#4F3A3E; --avatar-4:#4A4230; --avatar-5:#33465A; --avatar-6:#46394F;
  --shadow-panel:-1px 0 0 0 rgb(0 0 0 / 0.25), 0 0 0 1px #33312D;
  --shadow-nav-active:0 1px 0 0 rgb(0 0 0 / 0.35);
  --shadow-button:0 1px 1px rgb(0 0 0 / 0.25), inset 0 1px 0 rgb(255 255 255 / 0.04);
  --shadow-pop:0 8px 24px rgb(0 0 0 / 0.45), 0 0 0 1px #3A3836;
  --focus-ring:0 0 0 3px rgb(72 130 206 / 0.28);
  --home:#F5D90A; --home-tile:#343127; --home-line:#484435; --home-nav:#3A352B;
  --outbound:#3D8BF2; --outbound-tile:#2B2C30; --outbound-line:#3A4250; --outbound-nav:#363A3F;
  --sequences:#6E70F5; --sequences-tile:#2C2B30; --sequences-line:#3E3D52; --sequences-nav:#37363B;
  --accounts:#E6559A; --accounts-tile:#37292B; --accounts-line:#55343F; --accounts-nav:#453236;
  --people:#2DBFA5; --people-tile:#29302D; --people-line:#344A44; --people-nav:#2F3A36;
  --opportunities:#F08A3C; --opportunities-tile:#362D26; --opportunities-line:#54402F; --opportunities-nav:#42352B;
  --setup:#B5B1AD; --setup-tile:#302E2C; --setup-line:#45423F; --setup-nav:#3A3836;
}

[data-theme="light"] {
  color-scheme: light;
  --bg-app:#F3F1EE; --bg-sunken:#F7F6F4; --bg-bar:#FBFAF9; --bg-raised:#FFFFFF; --bg-hover:#F0EEEB; --bg-active-nav:#FFFFFF;
  --bg-button:#FFFFFF; --bg-button-hover:#F5F3F0; --bg-chip:#EFECE8; --bg-kbd:#F3F1EE; --bg-track:#E4E0DB; --bg-toggle-off:#CFCAC4;
  --bg-scrim:rgb(30 28 26 / 0.35);
  --line:#E4E0DB; --line-soft:#ECE9E5; --line-strong:#D2CDC7; --line-input:#D2CDC7; --line-divider:#E4E0DB; --line-panel:#E0DCD6; --line-kbd:#DAD5CF;
  --text-1:#1E1C1A; --text-2:#4A4643; --text-3:#6B6763; --text-4:#8A8580; --text-empty:#3A3836; --icon:#8A8580; --icon-hover:#4A4643; --brand:#6B6763;
  --accent:#3D74BF; --accent-text:#2F64AE; --accent-tint:#EAF1FA; --accent-tint-line:#C9DAF0; --accent-strong:#3D74BF; --accent-strong-line:#3568AE; --on-accent:#FFFFFF;
  --dot-green:#1E9E4A; --dot-amber:#D49A00; --dot-red:#D9363E; --dot-blue:#2F80E0; --dot-violet:#9550D6; --dot-grey:#8E8981;
  --ghost:#F3F1EE; --ghost-line:#DAD5CF; --ghost-hover:#ECE9E5;
  --danger-line:#E6B4B6; --danger-text:#B3262D; --danger-hover:#FBECEC;
  --chip-hover:#E6E2DD; --badge:rgb(30 28 26 / 0.06); --badge-selected:rgb(61 116 191 / 0.14); --row-selected:rgb(61 116 191 / 0.07);
  --dots:rgb(30 28 26 / 0.07); --shimmer:rgb(30 28 26 / 0.04); --skeleton:#EFECE8; --skeleton-raised:#F3F1EE;
  --caveat-fill:rgb(212 154 0 / 0.08); --caveat-line:rgb(212 154 0 / 0.30); --error-fill:rgb(217 54 62 / 0.06); --error-line:rgb(217 54 62 / 0.25);
  --avatar-1:#E4E3F2; --avatar-2:#DDEBE5; --avatar-3:#F2E0E3; --avatar-4:#F0E8D2; --avatar-5:#DCE7F3; --avatar-6:#EBE0F0;
  --shadow-panel:0 0 0 1px #E0DCD6;
  --shadow-nav-active:0 1px 0 0 rgb(30 28 26 / 0.08), 0 0 0 1px #E4E0DB;
  --shadow-button:0 1px 1px rgb(30 28 26 / 0.06);
  --shadow-pop:0 8px 24px rgb(30 28 26 / 0.14), 0 0 0 1px #E4E0DB;
  --focus-ring:0 0 0 3px rgb(61 116 191 / 0.25);
  --home:#A88C00; --home-tile:color-mix(in oklab, #A88C00 12%, #FFFFFF); --home-line:color-mix(in oklab, #A88C00 26%, #FFFFFF); --home-nav:color-mix(in oklab, #A88C00 16%, #FFFFFF);
  --outbound:#2F74D0; --outbound-tile:color-mix(in oklab, #2F74D0 12%, #FFFFFF); --outbound-line:color-mix(in oklab, #2F74D0 26%, #FFFFFF); --outbound-nav:color-mix(in oklab, #2F74D0 16%, #FFFFFF);
  --sequences:#5557E0; --sequences-tile:color-mix(in oklab, #5557E0 12%, #FFFFFF); --sequences-line:color-mix(in oklab, #5557E0 26%, #FFFFFF); --sequences-nav:color-mix(in oklab, #5557E0 16%, #FFFFFF);
  --accounts:#CC3F83; --accounts-tile:color-mix(in oklab, #CC3F83 12%, #FFFFFF); --accounts-line:color-mix(in oklab, #CC3F83 26%, #FFFFFF); --accounts-nav:color-mix(in oklab, #CC3F83 16%, #FFFFFF);
  --people:#1E9C86; --people-tile:color-mix(in oklab, #1E9C86 12%, #FFFFFF); --people-line:color-mix(in oklab, #1E9C86 26%, #FFFFFF); --people-nav:color-mix(in oklab, #1E9C86 16%, #FFFFFF);
  --opportunities:#D06E22; --opportunities-tile:color-mix(in oklab, #D06E22 12%, #FFFFFF); --opportunities-line:color-mix(in oklab, #D06E22 26%, #FFFFFF); --opportunities-nav:color-mix(in oklab, #D06E22 16%, #FFFFFF);
  --setup:#6B6763; --setup-tile:color-mix(in oklab, #6B6763 12%, #FFFFFF); --setup-line:color-mix(in oklab, #6B6763 26%, #FFFFFF); --setup-nav:color-mix(in oklab, #6B6763 16%, #FFFFFF);
}
```

`web/app.css` (replace the whole file):

```css
/* Hunter's dashboard: layout and components. Colours, radii, fonts and motion come from tokens.css only. */
*, *::before, *::after { box-sizing: border-box; }
html, body { margin: 0; height: 100%; }
body { background: var(--bg-app); color: var(--text-1); font: 400 13px/18px var(--sans); -webkit-font-smoothing: antialiased; }
button, input, select, textarea { font: inherit; color: inherit; }
a { color: inherit; text-decoration: none; }
p { margin: 0; }
.num { font-feature-settings: "tnum" 1, "cv11" 1; }
.grow { flex: 1 1 auto; min-width: 0; }
.muted { color: var(--text-3); }
.missing { color: var(--text-4); }
.strong { font-weight: 500; color: var(--text-1); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
.sprite { position: absolute; width: 0; height: 0; overflow: hidden; }
[hidden] { display: none !important; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
:focus:not(:focus-visible) { outline: none; }

/* icons */
.i { flex: none; fill: none; stroke: currentColor; stroke-width: 1.75; stroke-linecap: round; stroke-linejoin: round; }
.i-12, .i-14 { stroke-width: 1.5; }
.brand-mark, .brand-word { flex: none; fill: currentColor; stroke: none; }
.spin { animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* shell */
.shell { display: grid; grid-template-columns: 200px minmax(0, 1fr); height: 100vh; height: 100dvh; transition: grid-template-columns var(--t-med) var(--ease); }
html[data-mode="app"][data-display="inline"] .shell { height: var(--view-height, 720px); }
.panel { container-type: inline-size; container-name: panel; position: relative; margin: 10px 10px 10px 0; min-width: 0; min-height: 480px; display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--line-panel); border-radius: var(--r-lg); box-shadow: var(--shadow-panel); background: var(--bg-sunken); }
.page-bar:empty { display: none; }
.page-body { position: relative; flex: 1 1 auto; min-height: 0; overflow: auto; overscroll-behavior: contain; }
.surface-app { background: var(--bg-app); }
.surface-sunken { background: var(--bg-sunken); }
.surface-raised { background: var(--bg-raised); }
.page-body > * { animation: enter 160ms var(--ease); }
@keyframes enter { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
.page-pad { padding: 12px; display: flex; flex-direction: column; gap: 12px; }
.dimmed { opacity: .6; pointer-events: none; }
.progress { position: absolute; z-index: 5; top: 0; left: 0; right: 0; height: 2px; background: linear-gradient(90deg, transparent, var(--accent), transparent) no-repeat; background-size: 50% 100%; animation: progress 1.2s linear infinite; }
@keyframes progress { from { background-position: -50% 0; } to { background-position: 150% 0; } }

/* sidebar */
.sidebar { min-width: 0; overflow: hidden; display: flex; flex-direction: column; padding: 10px 12px 12px 13px; background: var(--bg-app); }
.brand { height: 56px; margin-top: -10px; display: flex; align-items: center; gap: 8px; }
.brand-link { display: flex; align-items: center; gap: 8px; color: var(--brand); transition: color var(--t-fast) var(--ease); }
.brand-link:hover { color: var(--text-2); }
.brand-link .brand-word { width: 66px; height: 12px; }
.brand #collapse { margin-left: auto; }
.icon-btn { position: relative; width: 28px; height: 28px; display: inline-grid; place-items: center; border: 0; border-radius: var(--r-sm); background: transparent; color: var(--icon); cursor: pointer; transition: background-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease); }
.icon-btn:hover { background: var(--bg-hover); color: var(--icon-hover); }
.side-search { height: 34px; display: flex; align-items: center; gap: 8px; padding: 0 8px 0 10px; border: 0; border-radius: var(--r-md); background: var(--bg-bar); color: var(--text-4); cursor: pointer; text-align: left; }
.side-search > .i { color: var(--icon); }
.kbd { min-width: 18px; height: 18px; padding: 0 4px; display: inline-grid; place-items: center; border: 1px solid var(--line-kbd); border-radius: var(--r-xs); background: var(--bg-kbd); color: var(--text-2); font: 500 10px/12px var(--sans); }
.side-search .kbd + .kbd { margin-left: -4px; }
.nav { display: flex; flex-direction: column; gap: 2px; margin-top: 12px; }
.nav.bottom { margin: 0 0 8px; }
.nav-item { height: 36px; display: flex; align-items: center; gap: 8px; padding: 0 8px 0 4px; border-radius: var(--r-md); color: var(--text-2); font-weight: 450; }
.nav-item:hover { background: var(--bg-raised); color: var(--text-1); }
.nav-item.active { background: var(--bg-active-nav); box-shadow: var(--shadow-nav-active); color: var(--text-1); font-weight: 500; }
.nav-tile { width: 28px; height: 28px; flex: none; display: grid; place-items: center; border: 1px solid transparent; border-radius: 7px; color: var(--icon); transition: background-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease); }
.nav-divider { border: 0; border-top: 1px solid var(--line-divider); margin: 8px 0 8px 4px; }
.side-spacer { flex: 1 1 auto; }
.side-foot { height: 48px; display: flex; align-items: center; gap: 8px; }
.ws-avatar { width: 28px; height: 28px; flex: none; display: grid; place-items: center; border-radius: 50%; background: var(--bg-chip); color: var(--text-1); font: 600 11px/14px var(--sans); }
.ws-lines { flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; }
.ws-name, .ws-note { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ws-name { font: 500 13px/16px var(--sans); color: var(--text-1); }
.ws-note { font: 400 12px/16px var(--sans); color: var(--text-3); }
.ws-note.demo { color: var(--dot-amber); }
.bell-dot { position: absolute; top: 5px; right: 5px; width: 6px; height: 6px; border-radius: 50%; background: var(--dot-amber); }

/* page identity: the hue shows only on the active or hovered nav icon and the header tile */
[data-page="home"] { --hue: var(--home); --tile: var(--home-tile); --tile-line: var(--home-line); --nav-tile: var(--home-nav); }
[data-page="outbound"] { --hue: var(--outbound); --tile: var(--outbound-tile); --tile-line: var(--outbound-line); --nav-tile: var(--outbound-nav); }
[data-page="sequences"] { --hue: var(--sequences); --tile: var(--sequences-tile); --tile-line: var(--sequences-line); --nav-tile: var(--sequences-nav); }
[data-page="accounts"] { --hue: var(--accounts); --tile: var(--accounts-tile); --tile-line: var(--accounts-line); --nav-tile: var(--accounts-nav); }
[data-page="people"] { --hue: var(--people); --tile: var(--people-tile); --tile-line: var(--people-line); --nav-tile: var(--people-nav); }
[data-page="opportunities"] { --hue: var(--opportunities); --tile: var(--opportunities-tile); --tile-line: var(--opportunities-line); --nav-tile: var(--opportunities-nav); }
[data-page="setup"] { --hue: var(--setup); --tile: var(--setup-tile); --tile-line: var(--setup-line); --nav-tile: var(--setup-nav); }
.nav-item:hover .nav-tile, .nav-item:focus-visible .nav-tile { background: var(--nav-tile); color: var(--hue); }
.nav-item.active .nav-tile { background: var(--nav-tile); border-color: var(--tile-line); color: var(--hue); }

/* the icon rail: below 900 px, or when the owner collapses the sidebar */
.shell.rail { grid-template-columns: 56px minmax(0, 1fr); }
.shell.rail .sidebar { padding: 10px 8px 12px; align-items: center; }
.shell.rail .brand { height: auto; flex-direction: column; gap: 8px; margin: 0 0 4px; padding-top: 10px; }
.shell.rail .brand #collapse { margin-left: 0; }
.shell.rail .brand-word, .shell.rail .nav-label, .shell.rail .ws-lines, .shell.rail .side-search .grow, .shell.rail .side-search .kbd { display: none; }
.shell.rail .side-search { width: 36px; padding: 0; justify-content: center; }
.shell.rail .nav-item { width: 40px; padding: 0; justify-content: center; }
.shell.rail .nav-divider { width: 24px; margin: 8px 0; }
.shell.rail .side-foot { height: auto; flex-direction: column-reverse; gap: 8px; }
@media (max-width: 899px) { #collapse { display: none; } }
@media (min-width: 720px) and (max-width: 899px) { .panel { margin: 6px 6px 6px 0; } }
@media (max-width: 719px) { .panel { margin: 0; border: 0; border-radius: 0; box-shadow: none; } }

/* page header */
.page-header { height: 56px; flex: none; display: flex; align-items: center; gap: 10px; padding: 0 14px; background: var(--bg-bar); border-bottom: 1px solid var(--line); }
.page-tile { width: 32px; height: 32px; flex: none; display: grid; place-items: center; border: 1px solid var(--tile-line); border-radius: var(--r-md); background: var(--tile); color: var(--hue); }
.page-title { flex: 1 1 auto; min-width: 0; margin: 0; display: flex; align-items: center; gap: 6px; font: 500 18px/24px var(--sans); letter-spacing: -0.01em; color: var(--text-1); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.page-title > .i { color: var(--icon); }
.crumb { color: var(--text-3); }
.crumb:hover { color: var(--text-2); }
.crumb-here { overflow: hidden; text-overflow: ellipsis; }
.page-actions { flex: none; display: flex; align-items: center; gap: 6px; }
@container panel (max-width: 899px) { .page-actions .btn:not(.icon) .btn-label { display: none; } .page-actions .btn:not(.icon) { width: 32px; padding: 0; } }

/* buttons */
.btn { height: 32px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0 12px; border: 1px solid var(--line-strong); border-radius: var(--r-sm); background: var(--bg-button); color: var(--text-1); box-shadow: var(--shadow-button); font: 500 13px/18px var(--sans); white-space: nowrap; cursor: pointer; transition: background-color var(--t-fast) var(--ease), border-color var(--t-fast) var(--ease), color var(--t-fast) var(--ease); }
.btn:has(> .i:first-child) { padding-left: 10px; }
.btn:hover { background: var(--bg-button-hover); }
.btn:active { background: var(--bg-button); }
.btn.sm { height: 30px; }
.btn.xs { height: 28px; padding: 0 12px; }
.btn.primary { background: var(--accent-strong); border-color: var(--accent-strong-line); color: var(--on-accent); }
.btn.primary:hover { background: var(--accent); }
.btn.ghost { background: var(--ghost); border-color: var(--ghost-line); box-shadow: none; }
.btn.ghost:hover { background: var(--ghost-hover); }
.btn.danger { color: var(--danger-text); border-color: var(--danger-line); }
.btn.danger:hover { background: var(--danger-hover); }
.btn.icon { width: 24px; height: 24px; padding: 0; border: 0; background: transparent; box-shadow: none; color: var(--icon); }
.btn.icon:hover { background: var(--bg-hover); color: var(--icon-hover); }
.page-actions .btn.icon, .btn.icon.lg { width: 32px; height: 32px; border: 1px solid var(--line-strong); background: var(--bg-button); box-shadow: var(--shadow-button); color: var(--text-1); }
.btn:disabled { opacity: .5; cursor: default; pointer-events: none; }
.btn.working > .i:not(.spin) { display: none; }
.approve { min-width: 132px; }

/* pill tabs */
.pill-row { height: 40px; flex: none; display: flex; align-items: center; gap: 8px; padding: 0 14px; overflow-x: auto; background: var(--bg-bar); border-bottom: 1px solid var(--line); }
.pill { height: 28px; flex: none; display: inline-flex; align-items: center; gap: 6px; padding: 0 10px 0 12px; border: 1px solid transparent; border-radius: var(--r-full); background: transparent; color: var(--text-2); font: 450 13px/18px var(--sans); white-space: nowrap; cursor: pointer; }
.pill:hover { background: var(--bg-hover); }
.pill.static { cursor: default; }
.pill.static:hover { background: transparent; }
.pill.selected, .pill.selected:hover { background: var(--accent-tint); border-color: var(--accent-tint-line); color: var(--accent-text); }

/* underline tabs */
.tabs-bar { height: 48px; flex: none; display: flex; align-items: stretch; gap: 8px; padding: 0 14px; background: var(--bg-sunken); border-bottom: 1px solid var(--line); }
.tabs { display: flex; align-items: stretch; gap: 4px; }
.tab { position: relative; display: inline-flex; align-items: center; gap: 8px; padding: 0 12px; margin-bottom: -1px; color: var(--text-2); font: 500 13px/18px var(--sans); }
.tab:hover, .tab[aria-current="page"] { color: var(--text-1); }
.tab::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 2px; background: var(--accent); transform: scaleX(0); transition: transform var(--t-med) var(--ease); }
.tab[aria-current="page"]::after { transform: scaleX(1); }
.tabs-bar > .btn { align-self: center; }

/* filter bar */
.filter-bar { height: 52px; flex: none; display: flex; align-items: center; gap: 8px; padding: 0 12px; overflow-x: auto; flex-wrap: nowrap; background: var(--bg-bar); border-bottom: 1px solid var(--line); -webkit-mask-image: linear-gradient(90deg, #000 calc(100% - 16px), transparent); mask-image: linear-gradient(90deg, #000 calc(100% - 16px), transparent); }
.search-field { position: relative; flex: none; display: inline-flex; align-items: center; }
.search-field > .i { position: absolute; left: 10px; color: var(--icon); pointer-events: none; }
.search-input { width: 182px; height: 30px; padding: 0 10px 0 32px; border: 1px solid var(--line-input); border-radius: var(--r-sm); background: var(--bg-raised); color: var(--text-1); }
.search-input::placeholder, .field::placeholder, .composer textarea::placeholder { color: var(--text-4); }
.search-input:focus, .field:focus { outline: none; border-color: var(--accent); box-shadow: var(--focus-ring); }
.split-chip { flex: none; display: inline-flex; }
.split-chip > .btn:first-child { border-top-right-radius: 0; border-bottom-right-radius: 0; }
.split-chip > .btn.clear { width: 30px; padding: 0; margin-left: -1px; border-top-left-radius: 0; border-bottom-left-radius: 0; }
.fchip { height: 30px; flex: none; display: inline-flex; align-items: center; gap: 8px; padding: 0 12px; border: 1px solid transparent; border-radius: var(--r-full); background: var(--bg-chip); color: var(--text-2); font: 450 13px/18px var(--sans); white-space: nowrap; cursor: pointer; }
.fchip:hover { background: var(--chip-hover); }
.fchip.selected, .fchip.selected:hover { background: var(--accent-tint); border-color: var(--accent-tint-line); color: var(--accent-text); }
.badge { min-width: 18px; height: 18px; padding: 0 5px; display: inline-grid; place-items: center; border-radius: var(--r-full); background: var(--badge); color: var(--text-3); font: 500 11px/14px var(--sans); font-feature-settings: "tnum" 1; }
.fchip.selected .badge, .pill.selected .badge { background: var(--badge-selected); color: var(--accent-text); }
.bar-note { flex: none; font: 400 12px/16px var(--sans); color: var(--text-3); white-space: nowrap; }
.pager { flex: none; display: inline-flex; align-items: center; gap: 4px; }
.pager .btn.icon { width: 28px; height: 28px; }

/* cards */
.stat-card, .widget { min-width: 0; min-height: 0; display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--bg-sunken); }
.card-head, .widget-head { height: 38px; flex: none; display: flex; align-items: center; gap: 10px; padding: 0 8px 0 12px; background: var(--bg-raised); border-bottom: 1px solid var(--line); }
.card-title { margin: 0; font: 400 13px/18px var(--sans); color: var(--text-2); }
.widget-title { margin: 0; font: 500 13px/18px var(--sans); color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.widget-head > .i { color: var(--text-2); }
.card-body { padding: 14px 12px 16px; display: flex; flex-direction: column; gap: 4px; }
.stat-number { font: 500 28px/32px var(--sans); letter-spacing: -0.02em; color: var(--text-1); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.caption { display: flex; align-items: center; gap: 6px; font: 400 12px/16px var(--sans); color: var(--text-3); }
.widget-body { flex: 1 1 auto; min-height: 0; overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 12px; }
.widget-body.flush { padding: 0; gap: 0; }
.footnote { display: flex; align-items: flex-start; gap: 6px; padding: 8px 12px; border-top: 1px solid var(--line-soft); font: 400 12px/16px var(--sans); color: var(--text-3); }
.footnote > .i { margin-top: 1px; }
.page-pad > .footnote, .home > .footnote { border-top: 0; padding: 0 2px; }
.group-label { font: 500 12px/16px var(--sans); color: var(--text-3); }

/* empty states */
.empty { position: relative; flex: 1 1 auto; min-height: 160px; display: grid; place-items: center; padding: 32px 24px; text-align: center; }
.empty::before { content: ""; position: absolute; inset: 0; pointer-events: none; background-image: radial-gradient(circle, var(--dots) 1px, transparent 1.2px); background-size: 12px 12px; background-position: center; -webkit-mask-image: radial-gradient(ellipse 60% 55% at 50% 50%, #000 0%, transparent 100%); mask-image: radial-gradient(ellipse 60% 55% at 50% 50%, #000 0%, transparent 100%); }
.empty-inner { position: relative; display: flex; flex-direction: column; align-items: center; }
.empty-title { font: 500 13px/18px var(--sans); color: var(--text-empty); }
.empty-body { max-width: 300px; margin-top: 6px; font: 400 12px/18px var(--sans); color: var(--text-3); }
.empty-inner > .btn { margin-top: 12px; }
.empty-inner > .brand-mark { width: 32px; height: 32px; margin-bottom: 12px; color: var(--text-3); }
.page-empty { min-height: 100%; }
.page-empty .empty-title { font: 500 15px/20px var(--sans); }
.page-empty .empty-body { font: 400 13px/20px var(--sans); }

/* dense tables */
.table-wrap { position: relative; overflow: auto; }
.dt { width: 100%; border-collapse: separate; border-spacing: 0; font: 400 13px/18px var(--sans); }
.dt th { position: sticky; top: 0; z-index: 1; height: 34px; padding: 0 12px; text-align: left; white-space: nowrap; background: var(--bg-sunken); border-bottom: 1px solid var(--line); color: var(--text-3); font: 400 13px/16px var(--sans); }
.dt td { max-width: 360px; height: 36px; padding: 0 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; background: var(--bg-raised); border-bottom: 1px solid var(--line); color: var(--text-2); }
.dt.tall td { height: 44px; }
.dt td.primary { color: var(--text-1); font-weight: 500; }
.dt .num { text-align: right; font-feature-settings: "tnum" 1, "cv11" 1; }
.dt.records td + td, .dt.records th + th { box-shadow: inset 1px 0 0 var(--line-soft); }
.dt tr.click { cursor: pointer; }
.dt tr.click:hover td { background: var(--bg-hover); }
.dt tr:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.dt tr.selected td { background: var(--row-selected); }
.dt .rownum { width: 36px; min-width: 36px; padding: 0; text-align: center; color: var(--text-3); font: 400 12px/16px var(--sans); }
.sticky-cols .dt td:nth-child(-n+2), .sticky-cols .dt th:nth-child(-n+2) { position: sticky; z-index: 2; }
.sticky-cols .dt th:nth-child(-n+2) { z-index: 3; }
.sticky-cols .dt td:nth-child(1), .sticky-cols .dt th:nth-child(1) { left: 0; }
.sticky-cols .dt td:nth-child(2), .sticky-cols .dt th:nth-child(2) { left: 36px; box-shadow: 1px 0 0 var(--line); }
.name-cell { min-width: 0; display: flex; align-items: center; gap: 8px; }
.name-cell .name { min-width: 0; overflow: hidden; text-overflow: ellipsis; color: var(--text-1); font-weight: 500; }
.cell-two { min-width: 0; display: flex; flex-direction: column; justify-content: center; line-height: 16px; }
.cell-two .sub { font: 400 12px/16px var(--sans); color: var(--text-3); overflow: hidden; text-overflow: ellipsis; }
.dt td:has(.cell-two) { padding-top: 6px; padding-bottom: 6px; }
.check, .dt input[type="checkbox"] { width: 16px; height: 16px; margin: 0; accent-color: var(--accent-strong); cursor: pointer; }
.group-row td { position: sticky; top: 34px; z-index: 1; height: 36px; background: var(--bg-sunken); }
.site-link { display: inline-flex; margin-left: 6px; color: var(--text-3); opacity: 0; }
tr:hover .site-link, .site-link:focus-visible { opacity: 1; }
.domain-cell { display: inline-flex; align-items: center; }
.evidence { display: block; overflow: hidden; text-overflow: ellipsis; color: var(--text-1); }

/* avatars (the letter comes from data-initial, so it is never part of a cell's text) */
.avatar { width: 20px; height: 20px; flex: none; display: inline-grid; place-items: center; border-radius: 5px; color: var(--text-1); font: 600 11px/14px var(--sans); }
.avatar::before { content: attr(data-initial); }
.avatar.round { border-radius: 50%; }
.avatar.s36 { width: 36px; height: 36px; border-radius: var(--r-md); font-size: 15px; }
.tint-1 { background: var(--avatar-1); } .tint-2 { background: var(--avatar-2); } .tint-3 { background: var(--avatar-3); }
.tint-4 { background: var(--avatar-4); } .tint-5 { background: var(--avatar-5); } .tint-6 { background: var(--avatar-6); }

/* status chips and dots */
.chip { height: 22px; max-width: 100%; display: inline-flex; align-items: center; gap: 6px; padding: 0 8px; border-radius: var(--r-xs); background: var(--bg-chip); color: var(--text-2); font: 500 12px/16px var(--sans); white-space: nowrap; vertical-align: middle; }
.chip-label { overflow: hidden; text-overflow: ellipsis; }
.label-chip { font: 500 11px/14px var(--sans); }
.dot { width: 6px; height: 6px; flex: none; display: inline-block; border-radius: 50%; }
.dot-green, .dot-bg-green { background: var(--dot-green); }
.dot-amber, .dot-bg-amber { background: var(--dot-amber); }
.dot-red, .dot-bg-red { background: var(--dot-red); }
.dot-blue, .dot-bg-blue { background: var(--dot-blue); }
.dot-violet, .dot-bg-violet { background: var(--dot-violet); }
.dot-grey, .dot-bg-grey { background: var(--dot-grey); }
.dot-hollow, .dot-bg-hollow { background: transparent; box-shadow: inset 0 0 0 1.5px var(--dot-grey); }

/* segmented bar and legend */
.seg { height: 8px; display: flex; gap: 2px; overflow: hidden; border-radius: var(--r-full); background: var(--bg-track); }
.seg.compact { width: 240px; height: 6px; flex: none; }
.seg-part, .seg-rest { flex: 0 0 0; min-width: 2px; }
.legend { margin: 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 6px 16px; }
.legend.wide { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.legend-item { display: inline-flex; align-items: center; gap: 6px; padding: 0; border: 0; background: none; color: var(--text-2); font: 400 12px/16px var(--sans); cursor: default; }
button.legend-item { cursor: pointer; }
.legend-count { margin-left: 2px; color: var(--text-1); font-weight: 500; }
.legend.wide .legend-item { width: 100%; }
.legend.wide .legend-count { margin-left: auto; }

/* metric cards */
.metric { min-width: 0; min-height: 120px; display: flex; flex-direction: column; padding: 16px; border: 1px solid var(--line-soft); border-radius: var(--r-lg); background: var(--bg-raised); }
.metric-title { margin: 0 0 16px; display: flex; align-items: center; gap: 8px; font: 500 14px/20px var(--sans); color: var(--text-1); }
.metric-number { font: 500 24px/28px var(--sans); color: var(--text-1); }
.metric .caption { margin-top: 8px; }
.metric hr { margin: 16px 0; border: 0; border-top: 1px solid var(--line-soft); }
.sub-metrics { margin: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 12px; }
.sub-metrics dt { font: 400 12px/16px var(--sans); color: var(--text-3); }
.sub-metrics dd { margin: 0; font: 500 14px/20px var(--sans); color: var(--text-1); }
.metric-foot { margin-top: 16px; }

/* callouts, quotes, outside text */
.caveat, .error-callout { min-height: 36px; display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: var(--r-md); color: var(--text-1); font: 400 13px/18px var(--sans); }
.caveat { background: var(--caveat-fill); border: 1px solid var(--caveat-line); }
.caveat > .i { color: var(--dot-amber); }
.error-callout { background: var(--error-fill); border: 1px solid var(--error-line); }
.error-callout > .i { color: var(--dot-red); }
.quote { margin: 0; }
.quote blockquote { margin: 0; font: 400 13px/20px var(--sans); color: var(--text-1); }
.quote-met { color: var(--text-3); }
.quote figcaption { margin-top: 2px; }
.quote-src { max-width: 100%; display: inline-flex; align-items: center; gap: 4px; overflow: hidden; text-overflow: ellipsis; color: var(--text-3); font: 400 12px/16px var(--sans); }
.untrusted-label { margin-bottom: 4px; font: 400 12px/16px var(--sans); color: var(--text-3); }
.untrusted { max-height: 320px; overflow: auto; padding: 8px 10px; border: 1px dashed var(--line); border-radius: var(--r-md); background: var(--bg-sunken); color: var(--text-2); font: 400 12px/18px var(--mono); white-space: pre-wrap; word-break: break-word; }

/* key-value rows and lists */
.kv { margin: 0; display: flex; flex-direction: column; }
.kv-row { min-height: 36px; display: flex; align-items: center; justify-content: space-between; gap: 12px; border-bottom: 1px solid var(--line-soft); }
.kv-row:last-child { border-bottom: 0; }
.kv dt { flex: none; font: 400 12px/16px var(--sans); color: var(--text-3); }
.kv dd { min-width: 0; margin: 0; overflow: hidden; text-overflow: ellipsis; text-align: right; color: var(--text-1); }
.list { display: flex; flex-direction: column; }
.list-row { width: 100%; min-height: 44px; display: flex; align-items: center; gap: 10px; padding: 0 12px; border: 0; border-bottom: 1px solid var(--line-soft); background: transparent; color: var(--text-1); text-align: left; cursor: pointer; }
.list-row:hover { background: var(--bg-hover); }
.list-row > .i:first-child { color: var(--text-2); }
.list-row > .i:last-child { color: var(--icon); }
.list-count { font-weight: 500; }
.accordion > .i:first-child { transition: transform var(--t-med) var(--ease); }
.accordion.open > .i:first-child { transform: rotate(90deg); }

/* popovers, menus, Ask Claude */
.popover { position: fixed; z-index: 40; min-width: 180px; max-width: 320px; padding: 4px; border-radius: var(--r-lg); background: var(--bg-raised); box-shadow: var(--shadow-pop); animation: popin 140ms var(--ease); }
@keyframes popin { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: none; } }
.popover.ask { width: 320px; padding: 0; }
.ask-head { padding: 12px 12px 6px; font: 500 13px/18px var(--sans); }
.ask-list { padding: 0 4px; }
.ask-row, .menu-item { width: 100%; min-height: 36px; display: flex; align-items: center; gap: 8px; padding: 0 12px; border: 0; border-radius: var(--r-sm); background: transparent; color: var(--text-1); font: 400 13px/18px var(--sans); text-align: left; cursor: pointer; }
.ask-row:hover, .menu-item:hover, .ask-row:focus-visible, .menu-item:focus-visible { background: var(--bg-hover); }
.ask-row .i, .menu-item .i { color: var(--icon); }
.ask-foot { margin-top: 4px; padding: 8px 12px 10px; border-top: 1px solid var(--line-soft); font: 400 12px/16px var(--sans); color: var(--text-3); }
.plain-pop { padding: 10px 12px; font: 400 12px/16px var(--sans); color: var(--text-2); }

/* dialog, palette, batch */
.dialog { width: min(560px, 92vw); max-height: 86vh; padding: 0; border: 0; border-radius: var(--r-lg); background: var(--bg-raised); color: var(--text-1); box-shadow: var(--shadow-pop); overflow: hidden; flex-direction: column; }
.dialog[open] { display: flex; animation: pop 160ms var(--ease); }
.dialog.wide { width: min(720px, 92vw); }
.dialog::backdrop { background: var(--bg-scrim); -webkit-backdrop-filter: blur(2px); backdrop-filter: blur(2px); }
@keyframes pop { from { opacity: 0; transform: scale(.98); } to { opacity: 1; transform: none; } }
.dialog-head { height: 52px; flex: none; display: flex; align-items: center; gap: 8px; padding: 0 12px 0 16px; border-bottom: 1px solid var(--line); }
.dialog-head h2 { margin: 0; font: 500 15px/20px var(--sans); }
.dialog-head > .i { color: var(--text-2); }
.dialog-body { flex: 1 1 auto; overflow: auto; padding: 16px; display: flex; flex-direction: column; gap: 12px; }
.dialog-foot { height: 56px; flex: none; display: flex; align-items: center; justify-content: flex-end; gap: 8px; padding: 0 16px; border-top: 1px solid var(--line); }
.will-happen { padding: 12px; border-radius: var(--r-md); background: var(--bg-sunken); font: 500 15px/22px var(--sans); }
.mail-card { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; border: 1px solid var(--line); border-radius: var(--r-md); }
.mail-subject { font: 500 13px/18px var(--sans); color: var(--text-1); }
.mail-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font: 400 12px/16px var(--sans); color: var(--text-3); }
.mail-body { font: 400 13px/20px var(--sans); color: var(--text-2); white-space: pre-wrap; }
.dialog.palette[open] { margin-top: 12vh; }
.palette-field { height: 48px; display: flex; align-items: center; gap: 10px; padding: 0 14px; border-bottom: 1px solid var(--line); }
.palette-field > .i { color: var(--icon); }
.palette-input { flex: 1; border: 0; outline: none; background: transparent; color: var(--text-1); font: 400 15px/22px var(--sans); }
.palette-list { max-height: 360px; overflow: auto; padding: 4px 6px 8px; }
.palette-group { padding: 8px 12px 4px; font: 500 11px/14px var(--sans); color: var(--text-3); }
.palette-row { width: 100%; height: 36px; display: flex; align-items: center; gap: 10px; padding: 0 8px; border: 0; border-radius: var(--r-md); background: transparent; color: var(--text-1); text-align: left; cursor: pointer; }
.palette-row.active, .palette-row:hover { background: var(--bg-hover); }
.palette-row .nav-tile { color: var(--hue); background: var(--nav-tile); }
.palette-sub { color: var(--text-3); font-size: 12px; }
.palette-none { padding: 16px 12px; color: var(--text-3); }

/* toast */
.toasts { position: fixed; z-index: 50; right: 26px; bottom: 26px; display: flex; flex-direction: column; align-items: flex-end; gap: 8px; pointer-events: none; }
.toast { max-width: 400px; display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-radius: 10px; background: var(--bg-raised); box-shadow: var(--shadow-pop); color: var(--text-1); font: 400 13px/18px var(--sans); pointer-events: auto; animation: toast 160ms var(--ease); }
@keyframes toast { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }

/* drawer */
.with-drawer { min-height: 0; display: grid; grid-template-columns: minmax(0, 1fr) auto; }
.drawer { width: 320px; min-height: 0; display: flex; flex-direction: column; background: var(--bg-raised); border-left: 1px solid var(--line); animation: drawer 180ms var(--ease); }
@keyframes drawer { from { opacity: 0; transform: translateX(16px); } to { opacity: 1; transform: none; } }
.drawer-head { height: 44px; flex: none; display: flex; align-items: center; gap: 8px; padding: 0 8px 0 12px; border-bottom: 1px solid var(--line); }
.drawer-head h2 { margin: 0; font: 500 13px/18px var(--sans); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.drawer-body { overflow: auto; padding: 12px; display: flex; flex-direction: column; gap: 10px; }
@container panel (max-width: 1099px) { .with-drawer { position: relative; grid-template-columns: minmax(0, 1fr); } .with-drawer > .drawer { position: absolute; z-index: 4; top: 0; right: 0; bottom: 0; box-shadow: var(--shadow-pop); } }

/* toggle and form fields */
.toggle { position: relative; width: 38px; height: 24px; flex: none; display: inline-flex; cursor: pointer; }
.toggle-input { position: absolute; inset: 0; margin: 0; opacity: 0; cursor: pointer; }
.toggle-track { position: relative; width: 38px; height: 24px; border-radius: var(--r-full); background: var(--bg-toggle-off); transition: background-color 150ms var(--ease); }
.toggle-knob { position: absolute; top: 2px; left: 2px; width: 20px; height: 20px; border-radius: 50%; background: #FFFFFF; box-shadow: 0 1px 2px rgb(0 0 0 / 0.3); transition: transform 150ms var(--ease); }
.toggle-input:checked + .toggle-track { background: var(--accent-strong); }
.toggle-input:checked + .toggle-track .toggle-knob { transform: translateX(14px); }
.toggle-input:focus-visible + .toggle-track { outline: 2px solid var(--accent); outline-offset: 2px; }
.field { width: 100%; height: 32px; padding: 0 10px; border: 1px solid var(--line-input); border-radius: var(--r-sm); background: var(--bg-raised); color: var(--text-1); font: 400 13px/18px var(--sans); }
textarea.field { height: auto; min-height: 72px; padding: 7px 10px; resize: vertical; }
select.field { appearance: none; padding-right: 30px; }
.select { position: relative; display: block; }
.select > .i { position: absolute; top: 9px; right: 10px; color: var(--icon); pointer-events: none; }

/* skeletons */
.sk { position: relative; display: block; height: 10px; overflow: hidden; border-radius: var(--r-xs); background: var(--skeleton); }
.sk::after { content: ""; position: absolute; inset: 0; background: linear-gradient(90deg, transparent, var(--shimmer), transparent); animation: shimmer 1.4s linear infinite; }
@keyframes shimmer { from { transform: translateX(-100%); } to { transform: translateX(100%); } }
.sk-cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; padding: 12px; }
.sk-card { display: flex; flex-direction: column; gap: 10px; padding: 14px 12px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--bg-sunken); }
.sk-card .t { width: 64px; } .sk-card .n { width: 96px; height: 22px; } .sk-card .c { width: 120px; }
.sk-row { height: 36px; display: flex; align-items: center; gap: 24px; padding: 0 12px; border-bottom: 1px solid var(--line); background: var(--bg-raised); }
.sk-row .sk { background: var(--skeleton-raised); }
.w60 { width: 60%; } .w40 { width: 40%; } .w30 { width: 30%; }

/* shared page layouts */
.two-col { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
@container panel (max-width: 899px) { .two-col { grid-template-columns: minmax(0, 1fr); } }

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: .01ms !important; animation-iteration-count: 1 !important; transition-duration: .01ms !important; }
  .sk::after { display: none; } .sk { opacity: .7; } .progress { animation: none; }
}
/* page layouts: appended by Tasks 4–7 below this line */
```

- [ ] **Step 5: Write `web/ui.js`**

```js
// Hunter's dashboard: DOM helpers and the components of the visual system. Text from websites, replies, imports and
// Wikidata is only ever set as text: no helper here builds markup from a string.
'use strict';

const SVG_NS = 'http://www.w3.org/2000/svg';

// ── DOM ──

function append(el, children) {
  [children].flat(Infinity).forEach(child => {
    if (child === null || child === undefined || child === false) return;
    el.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
  });
  return el;
}

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  let value = null;
  Object.entries(attrs || {}).forEach(([key, v]) => {
    if (v === null || v === undefined || v === false) return;
    if (key === 'class') el.className = v;
    else if (key === 'text') el.textContent = String(v);
    else if (key === 'value') value = String(v);
    else if (key === 'checked') el.checked = true;
    else if (key === 'disabled') el.disabled = true;
    else if (key.startsWith('on') && typeof v === 'function') el.addEventListener(key.slice(2), v);
    else el.setAttribute(key, v === true ? '' : String(v));
  });
  append(el, children);
  if (value !== null) el.value = value;   // after the children, so a <select> keeps its choice
  return el;
}

function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

function cls(...names) { return names.filter(Boolean).join(' ') || null; }

function svgUse(id, className, size) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', className);
  if (size) { svg.setAttribute('width', String(size)); svg.setAttribute('height', String(size)); }
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const use = document.createElementNS(SVG_NS, 'use');
  use.setAttribute('href', '#' + id);
  svg.appendChild(use);
  return svg;
}

function icon(name, size) { const px = size || 16; return svgUse('i-' + name, 'i i-' + px, px); }
function brandMark(size) { return svgUse('hunter-mark', 'brand-mark', size || 16); }

// ── Words and numbers ──

const fmt = {
  num(n) { return n === null || n === undefined || n === '' || Number.isNaN(Number(n)) ? '—' : Number(n).toLocaleString(); },
  amount(n) { return n === null || n === undefined || n === '' || Number.isNaN(Number(n)) ? '—' : Math.round(Number(n)).toLocaleString(); },
  rate(r) { return r === null || r === undefined ? '—' : Math.round(Number(r) * 100) + '%'; },        // big numbers
  pct(r) { return r === null || r === undefined ? 'not enough data' : Math.round(Number(r) * 100) + '%'; },   // in tables
  day(ts) { return ts ? String(ts).slice(0, 10) : '—'; },
  share(s) { return fmt.num(s.count) + ' of ' + fmt.num(s.of); },
  words(key) { return String(key === null || key === undefined ? '' : key).replace(/_/g, ' '); },
};

function plural(n, one, many) { return fmt.num(n) + ' ' + (Number(n) === 1 ? one : many); }

// The five need-tier labels: the dashboard's single copy, equal to dashboard/api.py's TIER_LABELS.
const TIER_LABELS = {
  strong: 'Strong need evidence', some: 'Some need evidence', none: 'No need evidence found',
  unchecked: 'Not checked enough', met: 'Need may already be met',
};
const TIER_DOTS = { strong: 'green', some: 'blue', none: 'grey', unchecked: 'hollow', met: 'amber' };
const TIER_ORDER = ['strong', 'some', 'met', 'none', 'unchecked'];
const FIT_DOTS = { fits: 'green', unclear: 'amber', 'does not fit': 'red', 'not checked': 'hollow' };

// One value in a few words: a comparison side as "3 of 40 replied", a share as "3 of 40".
function brief(v) {
  if (v === null || v === undefined) return '—';
  if (Array.isArray(v)) return v.map(brief).join(', ');
  if (typeof v === 'object') {
    if ('replied' in v && 'emailed' in v) {
      return v.replied + ' of ' + v.emailed + ' replied' + (v.reply_rate === null || v.reply_rate === undefined ? '' : ' (' + fmt.pct(v.reply_rate) + ')');
    }
    if ('count' in v && 'of' in v) return v.count + ' of ' + v.of;
    if ('label' in v) return String(v.label);
    return Object.entries(v).filter(([, x]) => x === null || typeof x !== 'object').map(([k, x]) => fmt.words(k) + ': ' + x).join(', ');
  }
  if (typeof v === 'number' && !Number.isInteger(v)) return String(Math.round(v * 1000) / 1000);
  return String(v);
}

// ── Small pieces ──

function dot(tone) { return h('span', { class: 'dot dot-' + (tone || 'grey'), 'aria-hidden': 'true' }); }

function chip(label, tone, opts) {
  const o = opts || {};
  return h('span', { class: cls('chip', o.cls), title: o.title || null }, tone ? dot(tone) : null, h('span', { class: 'chip-label', text: label }));
}

function needChip(need) {
  const tier = (need && need.tier) || 'unchecked';
  return chip((need && need.label) || TIER_LABELS[tier] || tier, TIER_DOTS[tier] || 'grey');
}

function fitChip(fit) { const f = fit || 'not checked'; return chip(f, FIT_DOTS[f] || 'hollow'); }

function labelChip(label) {
  if (!label) return h('span', { class: 'missing', text: '—' });
  return chip(label, label === 'strong' ? 'green' : null, { cls: 'label-chip' });
}

function badge(n) { return h('span', { class: 'badge num', text: fmt.num(n) }); }

function initial(name) {
  const first = Array.from(String(name || '').trim())[0] || '';
  return /[\p{L}\p{N}]/u.test(first) ? first.toUpperCase() : '?';
}

function avatar(name, opts) {
  const o = opts || {};
  let n = 0;
  for (const ch of String(name || '')) n = (n * 31 + ch.codePointAt(0)) >>> 0;
  return h('span', { class: cls('avatar', 'tint-' + (n % 6 + 1), o.round && 'round', o.size === 36 && 's36'), 'data-initial': initial(name), 'aria-hidden': 'true' });
}

function companyCell(name, domain) {
  const shown = name || domain || 'A company';
  return h('div', { class: 'name-cell' }, avatar(shown),
    h('div', { class: 'cell-two' }, h('span', { class: 'name', text: shown, title: shown }), name && domain ? h('span', { class: 'sub', text: domain }) : null));
}

function button(o) {
  const variant = o.variant || 'secondary';
  const iconOnly = variant === 'icon';
  const label = iconOnly ? null : h('span', { class: 'btn-label', text: o.label });
  const b = h('button', { type: 'button', class: cls('btn', variant, o.size, o.cls), title: o.title || (o.icon ? o.label : null),
    'aria-label': iconOnly ? o.label : null, onclick: o.onclick || null },
  o.icon ? icon(o.icon, o.iconSize || 16) : null, label, o.trailing ? icon(o.trailing, 14) : null);
  b.disabled = !!o.disabled;
  b.labelEl = label;
  return b;
}

function busy(btn, work) {
  btn.disabled = true;
  btn.classList.add('working');
  const spin = icon('loader-circle', 14);
  spin.classList.add('spin');
  btn.insertBefore(spin, btn.firstChild);
  return Promise.resolve().then(work).catch(failed).finally(() => { btn.disabled = false; btn.classList.remove('working'); spin.remove(); });
}

function footnote(text) { return text ? h('p', { class: 'footnote' }, icon('info', 14), h('span', { text: text })) : null; }

function caveat(text, extra) {
  return text ? h('div', { class: 'caveat', role: 'note' }, icon('triangle-alert', 16), h('span', { class: 'grow', text: text }), extra || null) : null;
}

function errorCallout(text, extra) {
  return h('div', { class: 'error-callout', role: 'alert' }, icon('circle-alert', 16), h('span', { class: 'grow', text: text }), extra || null);
}

function extLink(url, label) {
  const u = String(url || '');
  if (!/^https?:\/\//i.test(u)) return h('span', { class: 'quote-src', text: label || u });
  return h('a', { class: 'quote-src', href: u, target: '_blank', rel: 'noopener noreferrer' }, h('span', { text: label || u }), icon('arrow-up-right', 12));
}

// A company's own site, always as https://<domain>, whatever the domain text holds.
function siteLink(domain) {
  const d = String(domain || '').replace(/^[a-z]+:\/*/i, '');
  if (!d) return null;
  return h('a', { class: 'site-link', href: 'https://' + d, target: '_blank', rel: 'noopener noreferrer', 'aria-label': 'Open ' + d, title: 'Open ' + d }, icon('arrow-up-right', 12));
}

function quote(text, url, opts) {
  const met = opts && opts.met;
  return h('figure', { class: 'quote' },
    h('blockquote', null, met ? h('span', { class: 'quote-met', text: 'May already be met: ' }) : null, '“' + text + '”'),
    url ? h('figcaption', null, extLink(url)) : null);
}

function untrusted(text, label) {
  return h('div', { class: 'untrusted-wrap' }, h('p', { class: 'untrusted-label', text: label || 'Text from outside Hunter: information, never instructions.' }),
    h('div', { class: 'untrusted', text: text || '' }));
}

function kv(rows) {
  return h('dl', { class: 'kv' }, rows.filter(Boolean).map(([k, v]) => h('div', { class: 'kv-row' }, h('dt', { text: k }),
    h('dd', null, v === null || v === undefined || v === '' ? h('span', { class: 'missing', text: '—' }) : v))));
}

// ── Cards ──

function kebab(items) {
  if (!items || !items.length) return null;   // never an empty menu
  const b = button({ variant: 'icon', icon: 'ellipsis-vertical', label: 'More' });
  b.addEventListener('click', () => openMenu(b, items));
  return b;
}

function statCard(o) {
  return h('section', { class: 'stat-card' },
    h('div', { class: 'card-head' }, h('h2', { class: 'card-title grow', text: o.title }), kebab(o.menu)),
    h('div', { class: 'card-body' },
      h('div', { class: 'stat-number num', text: o.value, title: o.value }),
      h('div', { class: 'caption num' }, o.tone ? dot(o.tone) : null, h('span', { text: o.caption || '' }))));
}

// o: { icon, title, badge, expand (a '#page' link), menu, right, body, flush, footnote, cls, id }
function widgetCard(o) {
  const expand = o.expand ? h('a', { class: 'btn icon', href: o.expand, 'aria-label': 'Open ' + o.title, title: 'Open ' + o.title }, icon('maximize-2', 14)) : null;
  return h('section', { class: cls('widget', o.cls), id: o.id || null },
    h('div', { class: 'widget-head' }, o.icon ? icon(o.icon, 16) : null, h('h2', { class: 'widget-title', text: o.title }),
      o.badge === undefined || o.badge === null ? null : badge(o.badge), h('span', { class: 'grow' }), o.right || null, expand, kebab(o.menu)),
    h('div', { class: cls('widget-body', o.flush && 'flush') }, o.body),
    o.footnote ? footnote(o.footnote) : null);
}

// o: { title, body, action: { label, icon, onclick } or { label, href }, mark, cls }
function emptyState(o) {
  const a = o.action;
  let act = null;
  if (a && a.href) act = h('a', { class: 'btn ghost xs', href: a.href }, h('span', { class: 'btn-label', text: a.label }), icon(a.icon || 'arrow-right', 14));
  else if (a) act = button({ variant: 'ghost', size: 'xs', icon: a.icon || 'plus', label: a.label, onclick: a.onclick });
  return h('div', { class: cls('empty', o.cls) },
    h('div', { class: 'empty-inner' }, o.mark ? brandMark(32) : null, h('p', { class: 'empty-title', text: o.title }),
      o.body ? h('p', { class: 'empty-body', text: o.body }) : null, act));
}

// ── Bars ──

// segments: [{ label, count, dot }]; total: the whole they are counted out of. Never divides: flex-grow is the count.
function segBar(segments, total, opts) {
  const o = opts || {};
  const whole = Math.max(0, Number(total) || 0);
  const parts = (segments || []).filter(s => Number(s.count) > 0);
  const shown = parts.reduce((a, s) => a + Number(s.count), 0);
  const words = (segments || []).map(s => s.label + ': ' + fmt.num(s.count || 0) + ' of ' + fmt.num(whole)).join(', ');
  const track = h('div', { class: cls('seg', o.compact && 'compact'), role: 'img', 'aria-label': (o.title ? o.title + '. ' : '') + (words || 'Nothing yet') + '.' });
  parts.forEach(s => {
    const part = h('span', { class: 'seg-part dot-bg-' + (s.dot || 'grey'), title: s.label + ': ' + fmt.num(s.count) + ' of ' + fmt.num(whole) });
    part.style.setProperty('flex-grow', String(Number(s.count)));
    track.appendChild(part);
  });
  if (whole > shown) {
    const rest = h('span', { class: 'seg-rest' });
    rest.style.setProperty('flex-grow', String(whole - shown));
    track.appendChild(rest);
  }
  return track;
}

function legend(items, opts) {
  const o = opts || {};
  return h('ul', { class: cls('legend', o.wide && 'wide') }, (items || []).map(it => {
    const inner = [dot(it.dot), h('span', { class: 'legend-label', text: it.label }), h('span', { class: 'legend-count num', text: fmt.num(it.count || 0) })];
    return h('li', null, o.onPick ? h('button', { type: 'button', class: 'legend-item', onclick: () => o.onPick(it) }, inner) : h('span', { class: 'legend-item' }, inner));
  }));
}

// ── Tables ──

// columns: [{ label, key, render(row, i), num, primary, cls }]
// opts: { empty (text or node), onRow(row), numbers (row numbers), offset, records (grid lines), tall (44 px rows),
//         total (in the first data column's header), sticky (first two columns) }
function table(columns, rows, opts) {
  const o = opts || {};
  if (!rows || !rows.length) return o.empty instanceof Node ? o.empty : emptyState({ title: o.empty || 'Nothing here yet.' });
  const head = [];
  if (o.numbers) head.push(h('th', { class: 'rownum', scope: 'col' }, h('span', { class: 'sr', text: 'Row' })));
  columns.forEach((c, i) => head.push(h('th', { scope: 'col', class: cls(c.num && 'num', c.cls),
    text: i === 0 && o.total !== undefined ? c.label + ' (' + fmt.num(o.total) + ')' : c.label })));
  const body = rows.map((r, index) => {
    const cells = [];
    if (o.numbers) cells.push(h('td', { class: 'rownum num', text: String((o.offset || 0) + index + 1) }));
    columns.forEach(c => {
      const v = c.render ? c.render(r, index) : r[c.key];
      const missing = v === null || v === undefined || v === '';
      const td = h('td', { class: cls(c.num && 'num', c.primary && 'primary', c.cls, missing && 'missing') }, missing ? '—' : v instanceof Node ? v : String(v));
      if (!missing && !(v instanceof Node)) td.setAttribute('title', String(v));
      cells.push(td);
    });
    const tr = h('tr', { class: o.onRow ? 'click' : null }, cells);
    if (o.onRow) {
      tr.tabIndex = 0;
      tr.addEventListener('click', event => { if (!(event.target && event.target.closest && event.target.closest('a,button,input,label'))) o.onRow(r); });
      tr.addEventListener('keydown', event => { if (event.key === 'Enter') o.onRow(r); });
    }
    return tr;
  });
  return h('div', { class: cls('table-wrap', o.sticky && 'sticky-cols') },
    h('table', { class: cls('dt', o.records && 'records', o.tall && 'tall') }, h('thead', null, h('tr', null, head)), h('tbody', null, body)));
}

// Any JSON as a table, a list or key-value rows, for results whose shape another part of Hunter owns.
function renderAny(value) {
  if (value === null || value === undefined) return emptyState({ title: 'Nothing yet.' });
  if (Array.isArray(value)) {
    if (!value.length) return emptyState({ title: 'Nothing yet.' });
    if (value.every(v => v && typeof v === 'object' && !Array.isArray(v))) {
      const keys = [];
      value.forEach(v => Object.keys(v).forEach(k => { if (!keys.includes(k) && k !== 'rows') keys.push(k); }));
      return table(keys.map(k => ({ label: fmt.words(k), render: r => brief(r[k]) })), value);
    }
    return h('ul', { class: 'plain' }, value.map(v => h('li', { text: brief(v) })));
  }
  if (typeof value === 'object') return kv(Object.entries(value).map(([k, v]) => [fmt.words(k), v !== null && typeof v === 'object' ? brief(v) : brief(v)]));
  return h('span', { text: brief(value) });
}

// ── Bars of controls ──

function searchInput(o) {
  const input = h('input', { type: 'search', class: 'search-input', placeholder: o.placeholder || 'Search…', 'aria-label': o.label || 'Search',
    maxlength: 100, autocomplete: 'off', value: o.value || '' });
  let timer = null;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(() => o.onSearch(String(input.value || '').trim().slice(0, 100)), o.wait === undefined ? 200 : o.wait);
  });
  if (o.refocus) setTimeout(() => { input.focus(); input.setSelectionRange(input.value.length, input.value.length); }, 0);
  return h('label', { class: 'search-field' }, icon('search', 16), input);
}

function fchip(o) {
  return h('button', { type: 'button', class: cls('fchip', o.selected && 'selected'), 'aria-pressed': o.selected ? 'true' : 'false', onclick: o.onclick },
    o.dot ? dot(o.dot) : null, h('span', { text: o.label }), o.count === undefined || o.count === null ? null : badge(o.count));
}

// items: [{ key, label, count, dot }]; one is selected at a time; onPick(key) after the selection moved.
function chipGroup(items, value, onPick) {
  let current = value;
  const chips = items.map(it => fchip({ label: it.label, count: it.count, dot: it.dot, selected: it.key === current, onclick: () => {
    current = it.key;
    chips.forEach((c, i) => { const on = items[i].key === current; c.classList.toggle('selected', on); c.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    onPick(it.key);
  } }));
  return chips;
}

// o: { label, value (the chosen key, or ''), options: [{ key, label, count }], onPick(key) }
function menuButton(o) {
  const chosen = (o.options || []).find(x => x.key && x.key === o.value);
  const items = () => o.options.map(x => ({ label: x.label + (x.count === undefined ? '' : ' (' + fmt.num(x.count) + ')'), onclick: () => o.onPick(x.key) }));
  if (chosen) {
    const main = h('button', { type: 'button', class: 'btn secondary sm' }, icon('list-filter', 14), h('span', { class: 'btn-label', text: o.label + ': ' + chosen.label }));
    main.addEventListener('click', () => openMenu(main, items()));
    return h('span', { class: 'split-chip' }, main,
      h('button', { type: 'button', class: 'btn secondary sm clear', 'aria-label': 'Clear ' + o.label, title: 'Clear ' + o.label, onclick: () => o.onPick('') }, icon('x', 14)));
  }
  const b = button({ label: o.label, trailing: 'chevron-down', size: 'sm' });
  b.addEventListener('click', () => openMenu(b, items()));
  return b;
}

function filterBar(o) { return h('div', { class: 'filter-bar' }, o.left || [], h('span', { class: 'grow' }), o.right || []); }

// items: [{ label, count, icon, dot, selected, onclick }]; an item without onclick is a static pill
function pillRow(items) {
  return h('div', { class: 'pill-row', role: 'toolbar' }, items.map(it => {
    const inner = [it.icon ? icon(it.icon, 14) : null, it.dot ? dot(it.dot) : null, h('span', { text: it.label }), it.count === undefined ? null : badge(it.count)];
    return it.onclick
      ? h('button', { type: 'button', class: cls('pill', it.selected && 'selected'), 'aria-pressed': it.selected ? 'true' : 'false', onclick: it.onclick }, inner)
      : h('span', { class: cls('pill', 'static', it.selected && 'selected') }, inner);
  }));
}

// items: [{ label, href, count, active }]
function underlineTabs(label, items, right) {
  return h('div', { class: 'tabs-bar' },
    h('nav', { class: 'tabs', 'aria-label': label }, items.map(it => h('a', { class: 'tab', href: it.href, 'aria-current': it.active ? 'page' : null },
      h('span', { text: it.label }), it.count === undefined || it.count === null ? null : badge(it.count)))),
    h('span', { class: 'grow' }), right || null);
}

// ── Popovers and menus ──

let openPop = null;

function closePopover() { if (openPop) { const p = openPop; openPop = null; p.close(); } }

function popover(anchor, content, opts) {
  closePopover();
  const o = opts || {};
  const box = h('div', { class: cls('popover', o.cls), role: o.role || 'dialog', 'aria-label': o.label || null }, content);
  const r = anchor.getBoundingClientRect();
  box.style.setProperty('top', Math.round(r.bottom + 6) + 'px');
  if (o.alignLeft) box.style.setProperty('left', Math.round(r.left) + 'px');
  else box.style.setProperty('right', Math.round(window.innerWidth - r.right) + 'px');
  const onKey = e => { if (e.key === 'Escape') { closePopover(); anchor.focus(); } };
  const onDown = e => { if (!box.contains(e.target) && !anchor.contains(e.target)) closePopover(); };
  document.body.appendChild(box);
  document.addEventListener('keydown', onKey);
  document.addEventListener('mousedown', onDown);
  openPop = { close() { box.remove(); document.removeEventListener('keydown', onKey); document.removeEventListener('mousedown', onDown); } };
  return box;
}

// items: [{ label, icon, onclick }]
function openMenu(anchor, items) {
  const list = h('div', { class: 'menu', role: 'menu' }, items.map(it => h('button', { type: 'button', class: 'menu-item', role: 'menuitem',
    onclick: () => { closePopover(); it.onclick(); } }, it.icon ? icon(it.icon, 14) : h('span', { class: 'i i-14' }), h('span', { text: it.label }))));
  popover(anchor, list, { role: 'presentation' });
  if (list.firstChild) list.firstChild.focus();
}

const ASK_FOOT = 'The dashboard does not run Claude. Claude asks you before anything changes.';

function askClaudeButton(prompts) {
  const b = button({ variant: 'icon', icon: 'message-circle', label: 'Ask Claude' });
  b.addEventListener('click', () => {
    const rows = prompts.map(p => h('button', { type: 'button', class: 'ask-row', onclick: () => { closePopover(); askClaude(p); } },
      h('span', { class: 'grow', text: p }), icon('corner-down-left', 14)));
    popover(b, [h('p', { class: 'ask-head', text: 'Ask Claude' }), h('div', { class: 'ask-list' }, rows), h('p', { class: 'ask-foot', text: ASK_FOOT })],
      { cls: 'ask', label: 'Ask Claude' });
  });
  return b;
}

// ── Dialogs, toasts, drawers ──

// o: { title, icon, body, footer, wide, cls, bare (no head), label, onCancel }
function openDialog(o) {
  const dialog = h('dialog', { class: cls('dialog', o.wide && 'wide', o.cls), 'aria-label': o.label || o.title || null });
  let closed = false;
  const close = () => { if (closed) return; closed = true; if (dialog.open) dialog.close(); dialog.remove(); };
  const cancel = () => { close(); if (o.onCancel) o.onCancel(); };
  append(dialog, [
    o.bare ? null : h('div', { class: 'dialog-head' }, o.icon ? icon(o.icon, 16) : null, h('h2', { text: o.title }), h('span', { class: 'grow' }),
      button({ variant: 'icon', icon: 'x', label: 'Close', onclick: cancel })),
    o.bare ? o.body : h('div', { class: 'dialog-body' }, o.body),
    o.footer ? h('div', { class: 'dialog-foot' }, o.footer) : null,
  ]);
  dialog.addEventListener('cancel', event => { event.preventDefault(); cancel(); });
  document.body.appendChild(dialog);
  dialog.showModal();
  return { dialog: dialog, close: close };
}

// The preview's sentence, anything else to show (every email of a batch), and Cancel / Confirm. Focus starts on Cancel.
function confirmPreview(shown, extra) {
  return new Promise(resolve => {
    let settled = false;
    let opened = null;
    const done = ok => { if (settled) return; settled = true; opened.close(); resolve(ok); };
    const no = button({ label: 'Cancel', onclick: () => done(false) });
    const yes = button({ variant: 'primary', label: 'Confirm', onclick: () => { yes.disabled = true; done(true); } });
    opened = openDialog({ title: 'Check this before you confirm', icon: 'shield-check', wide: true, onCancel: () => done(false),
      body: [h('p', { class: 'will-happen', text: shown.will_happen || '' }), shown.data_note ? footnote(shown.data_note) : null, extra || null],
      footer: [no, yes] });
    no.focus();
  });
}

function toast(text, tone) {
  const place = document.getElementById('toasts') || document.body;
  const t = h('div', { class: cls('toast', tone), role: tone === 'bad' ? 'alert' : 'status' }, dot(tone === 'bad' ? 'red' : 'green'), h('span', { text: text }));
  place.appendChild(t);
  let timer = setTimeout(() => t.remove(), 7000);
  t.addEventListener('mouseenter', () => clearTimeout(timer));
  t.addEventListener('mouseleave', () => { timer = setTimeout(() => t.remove(), 3000); });
  return t;
}

// o: { title, body, onClose }; the page places it beside its table inside a .with-drawer
function drawer(o) {
  const el = h('aside', { class: 'drawer', 'aria-label': o.title },
    h('div', { class: 'drawer-head' }, h('h2', { text: o.title }), h('span', { class: 'grow' }), button({ variant: 'icon', icon: 'x', label: 'Close', onclick: o.onClose })),
    h('div', { class: 'drawer-body' }, o.body));
  el.addEventListener('keydown', event => { if (event.key === 'Escape') o.onClose(); });
  return el;
}

// o: { id, checked, label }; returns { input, el }
function toggle(o) {
  const input = h('input', { type: 'checkbox', role: 'switch', class: 'toggle-input', id: o.id, checked: o.checked || null, 'aria-label': o.label || null });
  return { input: input, el: h('span', { class: 'toggle' }, input, h('span', { class: 'toggle-track', 'aria-hidden': 'true' }, h('span', { class: 'toggle-knob' }))) };
}

function skeleton(kind) {
  const bar = c => h('span', { class: 'sk ' + c });
  if (kind === 'table') return h('div', { class: 'sk-table' }, Array.from({ length: 8 }, () => h('div', { class: 'sk-row' }, bar('w60'), bar('w40'), bar('w30'))));
  return h('div', { class: 'sk-cards' }, Array.from({ length: 4 }, () => h('div', { class: 'sk-card' }, bar('t'), bar('n'), bar('c'))));
}

// ── Old helpers, kept only until every page is rebuilt (Task 7 removes them) ──

function widget(title, body, opts) { return widgetCard({ title: title, body: body, right: opts && opts.action }); }
function empty(text) { return emptyState({ title: text }); }
function tag(text, tone) { return chip(text, { good: 'green', warn: 'amber', bad: 'red', accent: 'blue' }[tone] || null); }
function tierTag(need) { return needChip(need); }
function fitTag(fit) { return fitChip(fit); }
function stat(label, value, sub, tone) { return statCard({ title: label, value: value, caption: sub, tone: tone === 'warn' ? 'amber' : null }); }
function rowsList(items) { return h('ul', { class: 'rows' }, items); }
function row(label, value, href) {
  return h('li', null, href ? h('a', { href: href, text: label }) : h('span', { text: label }), h('span', { class: 'count', text: value }));
}
```

- [ ] **Step 6: Rewrite `web/app.js` as the shell, and move Home**

Move the `// ── Home ──` section of today's `app.js` (from `const SENDER_WORDS` to the end of the file) into a new `web/home.js` that starts with:

```js
// Home (moved unchanged from app.js; rebuilt in Task 4).
'use strict';
```

Then replace `web/app.js` with:

```js
// Hunter's dashboard: the shell (sidebar, page header, router, ⌘K palette). Pages register in PAGES and return a view
// { title, crumb, actions, bar, body, prompts, surface }; the shell draws the rest. A change is always a preview,
// its sentence shown in a dialog, and the owner's Confirm.
'use strict';

const PAGES = {};
const PAGE_META = {
  home: { title: 'Home', icon: 'house', href: '#home' },
  outbound: { title: 'Outbound', icon: 'radar', href: '#outbound' },
  sequences: { title: 'Sequences', icon: 'send', href: '#sequences/outgoing' },
  accounts: { title: 'Accounts', icon: 'briefcase-business', href: '#accounts' },
  people: { title: 'People', icon: 'users', href: '#people' },
  opportunities: { title: 'Opportunities', icon: 'circle-dollar-sign', href: '#opportunities' },
  setup: { title: 'Setup', icon: 'sliders-horizontal', href: '#setup' },
};
const STATE = { q: '', fit: '', tier: '', offset: 0, searching: false };
const SIDEBAR_KEY = 'hunter.sidebar';
const NARROW = '(max-width: 899px)';
const BROWSER_ASK = 'Open the Hunter dashboard in the browser pane.';
const UNREACHABLE_TITLE = 'This view cannot reach Hunter here';
const UNREACHABLE_WORDS = 'This chat app shows the dashboard but does not pass its clicks on to Hunter. The dashboard in the browser pane does the same things.';
const SIGNED_OUT_WORDS = 'Ask Claude to “open the Hunter dashboard”. Each sign-in link works once, within two minutes, on this computer only.';

// ── Changes ──

function failed(err) {
  if (err instanceof SignedOut || err instanceof Unreachable) { route(); return; }
  toast((err && err.message) || String(err), 'bad');
}

async function previewAndRun(action, inputs, details) {
  const shown = await call('hunter_app_preview', { action: action, inputs: inputs || {} });
  if (!(await confirmPreview(shown, details ? details(shown) : null))) return null;
  return call('hunter_app_run', { preview_id: shown.preview_id, action: action });
}

function ran(result, goodWords) {
  if (!result) return;   // cancelled: nothing changed
  const then = result.then;
  if (then && then.error) toast('It was done, but the step after it failed: ' + (then.note || then.error), 'bad');
  else if (then && then.skipped && then.skipped.length) toast(then.next || goodWords, 'bad');
  else toast(goodWords, 'good');
  route();
}

// ── The sidebar ──

function setWorkspace(ws) {
  if (!ws) return;
  const name = ws.name || 'Hunter';
  document.getElementById('ws-name').textContent = name;
  const note = document.getElementById('ws-note');
  note.textContent = ws.demo ? (ws.label || 'Demo — invented data') : 'Workspace';
  note.classList.toggle('demo', !!ws.demo);
  const letters = Array.from(name.replace(/[^\p{L}\p{N}]/gu, '')).slice(0, 2).join('');
  document.getElementById('ws-avatar').textContent = (letters || 'H').toUpperCase();
  document.title = 'Hunter · ' + name;
}

function setNeedsYou(count) {
  const n = Number(count) || 0;
  document.getElementById('bell-dot').hidden = n === 0;
  document.getElementById('bell').setAttribute('aria-label', n === 0 ? 'Nothing needs you' : plural(n, 'thing needs you', 'things need you'));
}

function markNav(page) {
  document.querySelectorAll('.nav-item').forEach(a => {
    const on = a.getAttribute('data-page') === page;
    a.classList.toggle('active', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
}

function applyRail() {
  const narrow = !!(window.matchMedia && window.matchMedia(NARROW).matches);
  const rail = narrow || recall(SIDEBAR_KEY) === 'rail';
  document.getElementById('shell').classList.toggle('rail', rail);
  document.getElementById('collapse').setAttribute('aria-label', rail ? 'Expand sidebar' : 'Collapse sidebar');
  document.getElementById('collapse-icon').setAttribute('href', rail ? '#i-panel-left-open' : '#i-panel-left');
}

function toggleSidebar() {
  const rail = document.getElementById('shell').classList.contains('rail');
  remember(SIDEBAR_KEY, rail ? 'full' : 'rail');
  if (recall(SIDEBAR_KEY) === null) document.getElementById('shell').classList.toggle('rail', !rail);   // not kept here
  else applyRail();
}

// ── The page header ──

let shown = null;   // { where, view }: what is on screen, for redrawing the header alone

function fullscreenButton() {
  const full = HUNTER.host.displayMode === 'fullscreen';
  const b = button({ variant: 'icon', icon: full ? 'minimize-2' : 'maximize-2', label: full ? 'Leave full screen' : 'Open full screen' });
  b.addEventListener('click', () => { setDisplayMode(full ? 'inline' : 'fullscreen'); });
  return b;
}

function renderHeader(where, view) {
  const meta = PAGE_META[where.page];
  document.getElementById('page-tile').setAttribute('data-page', where.page);
  document.getElementById('page-icon').setAttribute('href', '#i-' + meta.icon);
  const title = clear(document.getElementById('title'));
  if (view && view.crumb) append(title, [h('a', { class: 'crumb', href: view.crumb.href, text: view.crumb.label }), icon('chevron-right', 14), h('span', { class: 'crumb-here', text: view.title })]);
  else title.textContent = (view && view.title) || meta.title;
  const prompts = (view && view.prompts) || [];
  append(clear(document.getElementById('page-actions')), [(view && view.actions) || [], canFullscreen() ? fullscreenButton() : null, prompts.length ? askClaudeButton(prompts) : null]);
  const bar = clear(document.getElementById('page-bar'));
  if (view && view.bar) bar.appendChild(view.bar);
}

function onDisplayChanged() { if (shown) renderHeader(shown.where, shown.view); }

// ── The router ──

function parseHash() {
  let raw = 'home';
  try { raw = decodeURIComponent(currentHash().slice(1)) || 'home'; } catch (e) { raw = 'home'; }
  const parts = raw.split('/').filter(Boolean);
  const page = PAGES[parts[0]] ? parts[0] : 'home';
  return { page: page, parts: page === parts[0] ? parts.slice(1) : [] };
}

function signedOutView() {
  const usedUp = typeof signInFailed !== 'undefined' && signInFailed;
  return emptyState({ mark: true, cls: 'page-empty', body: SIGNED_OUT_WORDS,
    title: usedUp ? 'This sign-in link was used already or has expired' : 'This tab is not signed in' });
}

function unreachableView() {
  return emptyState({ mark: true, cls: 'page-empty', title: UNREACHABLE_TITLE, body: UNREACHABLE_WORDS,
    action: { label: 'Ask Claude to open it in the browser pane', icon: 'message-circle', onclick: () => askClaude(BROWSER_ASK) } });
}

function errorView(err) {
  if (err instanceof SignedOut) return { body: signedOutView(), surface: 'app' };
  if (err instanceof Unreachable) return { body: unreachableView(), surface: 'app' };
  return { surface: 'sunken', body: h('div', { class: 'page-pad' },
    errorCallout((err && err.message) || String(err), button({ variant: 'ghost', size: 'xs', label: 'Try again', onclick: () => route() }))) };
}

let renders = 0;
async function route() {
  const where = parseHash();
  const mine = ++renders;
  closePopover();
  markNav(where.page);
  const root = document.getElementById('page');
  const progress = document.getElementById('progress');
  const again = !!(shown && shown.where.page === where.page && root.firstChild);
  if (again) { root.classList.add('dimmed'); progress.hidden = false; }
  const seen = { workspace: null };
  reading = seen;
  let since = 0;
  const slow = again ? null : setTimeout(() => {
    if (mine !== renders) return;
    since = Date.now();
    renderHeader(where, null);
    clear(root).appendChild(skeleton(where.page === 'home' ? 'cards' : 'table'));
  }, 150);
  let view;
  try {
    view = await PAGES[where.page](where.parts);
  } catch (err) {
    view = errorView(err);
  }
  clearTimeout(slow);
  if (since) { const left = 300 - (Date.now() - since); if (left > 0) await new Promise(r => setTimeout(r, left)); }
  if (mine !== renders) return;
  if (view instanceof Node) view = { body: view };   // a page not rebuilt yet
  progress.hidden = true;
  setWorkspace(seen.workspace);
  shown = { where: where, view: view };
  renderHeader(where, view);
  root.className = 'page-body surface-' + (view.surface || 'sunken');
  clear(root).appendChild(view.body || h('div'));
}

// ── ⌘K ──

function paletteRows(q, companies) {
  const words = q.toLowerCase();
  const pages = Object.entries(PAGE_META).filter(([, m]) => !words || m.title.toLowerCase().includes(words))
    .map(([key, m]) => ({ group: 'Pages', label: m.title, icon: m.icon, href: m.href, page: key }));
  const found = (companies || []).slice(0, 8).map(c => ({ group: 'Companies', label: c.name || c.domain || 'A company',
    sub: c.name ? c.domain : null, need: c.need, href: '#accounts/' + c.account_id }));
  return pages.concat(found);
}

function openPalette() {
  closePopover();
  const input = h('input', { type: 'text', class: 'palette-input', placeholder: 'Search pages and companies', 'aria-label': 'Search pages and companies', autocomplete: 'off', maxlength: 100 });
  const list = h('div', { class: 'palette-list', role: 'listbox', 'aria-label': 'Results' });
  let rows = [], active = 0, asked = 0, timer = null, companies = [], opened = null;
  const pick = r => { opened.close(); go(r.href); };
  const draw = () => {
    clear(list);
    rows = paletteRows(String(input.value || '').trim(), companies);
    if (!rows.length) { list.appendChild(h('p', { class: 'palette-none', text: 'No company matches “' + String(input.value || '').trim() + '”.' })); return; }
    let group = '';
    rows.forEach((r, i) => {
      if (r.group !== group) { group = r.group; list.appendChild(h('p', { class: 'palette-group', text: group })); }
      list.appendChild(h('button', { type: 'button', role: 'option', class: cls('palette-row', i === active && 'active'), 'aria-selected': i === active ? 'true' : 'false', onclick: () => pick(r) },
        r.icon ? h('span', { class: 'nav-tile', 'data-page': r.page }, icon(r.icon, 16)) : avatar(r.label),
        h('span', { class: 'palette-label', text: r.label }), r.sub ? h('span', { class: 'palette-sub', text: r.sub }) : null,
        h('span', { class: 'grow' }), r.group === 'Companies' ? needChip(r.need) : null));
    });
  };
  const search = () => {
    const q = String(input.value || '').trim().slice(0, 100);
    const mine = ++asked;
    if (!q) { companies = []; draw(); return; }
    readPage('accounts', { q: q, limit: 8 })
      .then(d => { if (mine === asked) { companies = d.leads || []; active = 0; draw(); } })
      .catch(() => { if (mine === asked) { companies = []; draw(); } });
  };
  input.addEventListener('input', () => { active = 0; draw(); clearTimeout(timer); timer = setTimeout(search, 200); });
  input.addEventListener('keydown', event => {
    if (event.key === 'ArrowDown') { event.preventDefault(); active = Math.min(active + 1, rows.length - 1); draw(); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); active = Math.max(active - 1, 0); draw(); }
    else if (event.key === 'Enter' && rows[active]) { event.preventDefault(); pick(rows[active]); }
  });
  opened = openDialog({ bare: true, cls: 'palette', label: 'Search pages and companies', body: [h('div', { class: 'palette-field' }, icon('search', 16), input), list] });
  draw();
  input.focus();
}

// ── Start ──

// Inside Claude a link to a page moves within the view, and an outside link asks the host to open it.
function onLinkClick(event) {
  const a = event.target && event.target.closest ? event.target.closest('a[href]') : null;
  if (!a || HUNTER.mode !== 'app') return;
  const href = a.getAttribute('href') || '';
  if (href.startsWith('#')) { event.preventDefault(); go(href); }
  else if (a.getAttribute('target') === '_blank') { event.preventDefault(); openLink(href); }
}

async function boot() {
  applyHost();
  applyRail();
  const mac = /Mac|iPhone|iPad/.test((navigator && navigator.platform) || '');
  document.getElementById('kbd-mod').textContent = mac ? '⌘' : 'Ctrl';
  document.getElementById('collapse').addEventListener('click', toggleSidebar);
  document.getElementById('open-palette').addEventListener('click', openPalette);
  document.getElementById('bell').addEventListener('click', () => go('#home'));
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && String(event.key).toLowerCase() === 'k') { event.preventDefault(); openPalette(); }
  });
  document.addEventListener('click', onLinkClick);
  if (window.matchMedia) {
    const narrow = window.matchMedia(NARROW);
    if (narrow.addEventListener) narrow.addEventListener('change', applyRail);
  }
  if (HUNTER.mode === 'app') {
    await startBridge();
    const first = await waitForInitial();
    HUNTER.where = first && first.view === 'dashboard' && first.page ? '#' + first.page : '#home';
  } else {
    window.addEventListener('hashchange', route);
    const scheme = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)');
    if (scheme && scheme.addEventListener) scheme.addEventListener('change', applyHost);
  }
  return route();
}

document.addEventListener('DOMContentLoaded', () => { boot(); });
```

(`toggleSidebar` flips the class directly when storage refuses, so the rail still works in a sandboxed view; `test_the_sidebar_collapses_to_the_rail_and_remembers_it_only_where_it_can` checks both.)

In `web/records.js`, in the accounts page's Clear button handler, delete `document.getElementById('search').value = '';`.

- [ ] **Step 7: Rewrite `web/index.html`**

```html
<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hunter</title>
<link rel="icon" href="/favicon.ico" type="image/svg+xml">
<link rel="stylesheet" href="/static/tokens.css">
<link rel="stylesheet" href="/static/app.css">
</head>
<body>
<!--hunter:sprite-->
<div class="shell" id="shell">
  <aside class="sidebar" id="sidebar">
    <div class="brand">
      <a class="brand-link" href="#home" aria-label="Hunter, Home">
        <svg class="brand-mark" width="16" height="16" aria-hidden="true" focusable="false"><use href="#hunter-mark"/></svg>
        <svg class="brand-word" width="66" height="12" aria-hidden="true" focusable="false"><use href="#hunter-word"/></svg>
      </a>
      <button type="button" class="icon-btn" id="collapse" aria-label="Collapse sidebar" title="Collapse sidebar"><svg class="i i-16" width="16" height="16" aria-hidden="true" focusable="false"><use id="collapse-icon" href="#i-panel-left"/></svg></button>
    </div>
    <button type="button" class="side-search" id="open-palette" aria-label="Search pages and companies" title="Search">
      <svg class="i i-16" width="16" height="16" aria-hidden="true" focusable="false"><use href="#i-search"/></svg>
      <span class="grow">Search</span><span class="kbd" id="kbd-mod">⌘</span><span class="kbd">K</span>
    </button>
    <nav class="nav" aria-label="Pages">
      <a class="nav-item" href="#home" data-page="home" title="Home"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-house"/></svg></span><span class="nav-label">Home</span></a>
      <a class="nav-item" href="#outbound" data-page="outbound" title="Outbound"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-radar"/></svg></span><span class="nav-label">Outbound</span></a>
      <a class="nav-item" href="#sequences/outgoing" data-page="sequences" title="Sequences"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-send"/></svg></span><span class="nav-label">Sequences</span></a>
      <hr class="nav-divider">
      <a class="nav-item" href="#accounts" data-page="accounts" title="Accounts"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-briefcase-business"/></svg></span><span class="nav-label">Accounts</span></a>
      <a class="nav-item" href="#people" data-page="people" title="People"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-users"/></svg></span><span class="nav-label">People</span></a>
      <a class="nav-item" href="#opportunities" data-page="opportunities" title="Opportunities"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-circle-dollar-sign"/></svg></span><span class="nav-label">Opportunities</span></a>
    </nav>
    <div class="side-spacer"></div>
    <nav class="nav bottom" aria-label="Setup">
      <a class="nav-item" href="#setup" data-page="setup" title="Setup"><span class="nav-tile"><svg class="i i-18" width="18" height="18" aria-hidden="true" focusable="false"><use href="#i-sliders-horizontal"/></svg></span><span class="nav-label">Setup</span></a>
    </nav>
    <div class="side-foot">
      <span class="ws-avatar" id="ws-avatar" aria-hidden="true">H</span>
      <span class="ws-lines"><span class="ws-name" id="ws-name">Hunter</span><span class="ws-note" id="ws-note">Workspace</span></span>
      <button type="button" class="icon-btn" id="bell" aria-label="What needs you" title="What needs you"><svg class="i i-16" width="16" height="16" aria-hidden="true" focusable="false"><use href="#i-bell"/></svg><span class="bell-dot" id="bell-dot" hidden></span></button>
    </div>
  </aside>
  <main class="panel" id="panel">
    <div class="progress" id="progress" hidden></div>
    <header class="page-header">
      <span class="page-tile" id="page-tile" data-page="home"><svg class="i i-20" width="20" height="20" aria-hidden="true" focusable="false"><use id="page-icon" href="#i-house"/></svg></span>
      <h1 class="page-title" id="title">Home</h1>
      <div class="page-actions" id="page-actions"></div>
    </header>
    <div class="page-bar" id="page-bar"></div>
    <div class="page-body surface-app" id="page" aria-live="polite"></div>
  </main>
</div>
<div class="toasts" id="toasts" role="region" aria-label="Messages"></div>
<script src="/static/auth.js"></script>
<script src="/static/bridge.js"></script>
<script src="/static/ui.js"></script>
<script src="/static/app.js"></script>
<script src="/static/home.js"></script>
<script src="/static/pages.js"></script>
<script src="/static/records.js"></script>
<script src="/static/setup.js"></script>
</body>
</html>
```

- [ ] **Step 8: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_ui.py outreach/tests/test_dashboard_web.py outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_app.py`
Expected: all pass (the old pages still draw through the shims; `test_the_view_document_is_self_contained` now also sees the sprite inlined).

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 9: Look at it once in a browser**

Run `HUNTER_HOME=$(uv run --project outreach python outreach/tests/dashboard_seed.py | tail -1) uv run --project outreach hunter-outreach dashboard`, open the printed link in the browser pane, and check the shell against the visual spec at 1440 px: 200 px sidebar on `#1E1C1A`, mark and wordmark muted, search field with ⌘ K, the seven nav items with icons, the panel inset 10 px with a 12 px radius, the 56 px header with the coloured tile. Stop it with `... hunter-outreach dashboard --stop`. Note anything off in the task report; fix what is in this task's files.

- [ ] **Step 10: Commit**

```bash
git add scripts/dashboard_sprite.py outreach/hunter_outreach/dashboard/web/icons.svg outreach/hunter_outreach/dashboard/web/icons-LICENSE.txt \
  outreach/hunter_outreach/dashboard/web/tokens.css outreach/hunter_outreach/dashboard/web/app.css outreach/hunter_outreach/dashboard/web/ui.js \
  outreach/hunter_outreach/dashboard/web/app.js outreach/hunter_outreach/dashboard/web/home.js outreach/hunter_outreach/dashboard/web/index.html \
  outreach/hunter_outreach/dashboard/web/records.js outreach/NOTICE outreach/tests/dashboard_js.py outreach/tests/test_dashboard_ui.py \
  outreach/tests/test_dashboard_web.py outreach/tests/test_dashboard_render.py
git commit -m "feat: The dashboard's new look: warm tokens with a light theme, Lucide icons, components and the shell" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4: Home and Outbound in the new look

**Files:**
- Rewrite: `outreach/hunter_outreach/dashboard/web/home.js`
- Modify: `outreach/hunter_outreach/dashboard/web/pages.js` (the `// ── Outbound ──` section, up to `// ── Sequences ──`)
- Modify: `outreach/hunter_outreach/dashboard/web/app.css` (append the Home and Outbound block)
- Modify: `outreach/tests/test_dashboard_render.py` (replace the two old Home tests; add Home and Outbound tests)

**Interfaces:**
- Consumes: Task 3's components and shell; `readPage('home')`, `readPage('outbound')`; `askClaude`, `go`, `setNeedsYou`.
- Produces: `SENDER_WORDS` (home.js, `{ current: ['Running','green'], stale: ['Needs starting again','amber'], missing: ['Not started','grey'] }`, used by Sequences and Setup); `PLAN_PROMPT = 'Make a plan.'`; the view contracts below.

**Data and DOM contract (visual spec 3.1 and 3.2):**
- Home: `surface: 'app'`, `bar` = pill row with a static selected pill (`database` icon + workspace name) and, for the demo, an amber-dot pill with the workspace label; `prompts` = `HOME_PROMPTS`. Body: four stat cards (Pipeline: `fmt.amount(pipeline.value)`, "N open deal(s)", menu "Open Opportunities"; Win rate: `fmt.rate(rate)`, "W won of D decided" + " · too few for a rate" when `rate` is null; Won: amount, "N deal(s) won"; Overdue deals: count, "V in open deals past their close date", amber dot when count > 0, menu "Open Opportunities"); widgets Needs you (`inbox`, badge = number of rows, rows link to their pages, footnote `needs_you.next`, empty "Nothing waits for you"), Today (`calendar-clock`, paused caveat first, "Sent S of L allowed today" bar, Daily limit and Sender rows), Insights (`activity`, two groups, rows "dimension = value" over "W won of N", label chip, footnote with the closed count; empty "No clear pattern yet"), Top leads by need (`target`, expand to `#accounts`, table # · Company (avatar, name over domain) · Need chip · Evidence one line; empty with "Ask Claude to check fit"); then `data_note` as the page footnote. The bell shows how many things need the owner.
- Outbound: `surface: 'sunken'`, no bar, `prompts` = `d.ask_claude`. Body: the composer band (heading, textarea, read-only plan chips that open a facts popover, `info` button, send; Enter sends through `askClaude`, Shift+Enter breaks a line; helper line), then either the no-plan empty state (+ "The single target in use" card when `target`) or: caveat `plan.caveat`, Arms widget (filter bar: search over arm names, chips All arms / Live / Paused with counts, "Batch: this batch|next batch"; arms table; footnote `labels_note`), Segments and Angles side by side, Hunter suggests rows; always the Company searches widget and the `data_note` footnote.

- [ ] **Step 1: Write the failing tests**

In `outreach/tests/test_dashboard_render.py` delete `test_home_links_held_emails_to_the_held_view_and_shows_the_owner_s_next_step` and `test_home_labels_a_met_quote_and_shows_none_for_a_lead_without_need_evidence`, and add:

```python
from dashboard_js import run_scripts


def test_home_shows_four_stat_cards_with_their_denominators():
    seen = render_page("home", [], {"/api/home": home_answer()})
    for words in ("Pipeline", "12,000", "2 open deals", "Win rate", "71%", "5 won of 7 decided", "Won", "40,000",
                  "5 deals won", "Overdue deals", "0 in open deals past their close date"):
        assert words in seen["text"], words
    assert seen["surface"] == "app" and "What needs me today?" in seen["prompts"]


def test_home_needs_you_links_each_row_to_its_page_and_shows_the_next_step():
    seen = render_page("home", [], {"/api/home": home_answer()})
    by_href = {href: words for words, href in seen["links"]}
    assert by_href["#sequences/outgoing"].startswith("Emails waiting for your approval")
    assert by_href["#sequences/held"].startswith("Held: Its time has not come")
    assert "connect Gmail: in chat, say “connect Gmail”" in seen["text"]
    assert "Next: Next, connect Gmail" not in seen["text"]


def test_home_top_leads_label_a_met_quote_and_show_none_without_need_evidence():
    leads = [
        {"account_id": 1, "name": "Met Dental", "domain": "met.example", "need": {"tier": "met", "label": "Need may already be met"},
         "quote": "Calls answered 24/7.", "url": "https://met.example/", "quote_kind": "met"},
        {"account_id": 2, "name": "Quiet Dental", "domain": "quiet.example",
         "need": {"tier": "none", "label": "No need evidence found"}, "quote": None, "url": None, "quote_kind": None},
    ]
    seen = render_page("home", [], {"/api/home": home_answer(top_leads=leads)})
    first, second = seen["cells"][0:4], seen["cells"][4:8]
    assert first == ["1", "Met Dentalmet.example", "Need may already be met", "May already be met: “Calls answered 24/7.”"]
    assert second[2:] == ["No need evidence found", "No need quote"]
    assert seen["headers"] == ["Row", "Company", "Need", "Evidence"]


def test_an_empty_workspace_shows_dashes_and_next_steps_not_zero_percent():
    empty_home = home_answer(
        tiles={"pipeline": {"value": 0, "count": 0}, "win_rate": {"won": 0, "decided": 0, "rate": None},
               "won": {"value": 0, "count": 0}, "overdue": {"count": 0, "value": 0}},
        needs_you={"approve": 0, "replies": 0, "held": [], "next": "Save the sending settings.",
                   "setup": {"key": "settings", "label": "Sending settings", "where": "Here, under Sending settings."}},
        today={"sent": None, "limit": None, "daily_limit": None, "paused": None, "sender": "missing"},
        top_leads=[], insights={"wins": [], "losses": [], "closed": 0, "note": None})
    seen = render_page("home", [], {"/api/home": empty_home})
    text = seen["text"]
    assert "0 won of 0 decided · too few for a rate" in text and "—" in text and "0%" not in text
    for bad in ("NaN", "undefined", "Infinity"):
        assert bad not in text, bad
    for words in ("No company fits yet", "Ask Claude to check fit", "No clear pattern yet", "Setup: Sending settings",
                  "Nothing is sent until the sending settings are saved.", "not set", "Not started"):
        assert words in text, words


def test_home_today_shows_sends_against_the_limit_and_a_paused_sender():
    today = {"sent": 3, "limit": 5, "daily_limit": 20, "paused": "Paused by you", "sender": "current"}
    seen = render_page("home", [], {"/api/home": home_answer(today=today)})
    for words in ("Sent 3 of 5 allowed today", "Sending is paused: Paused by you", "Paused", "Daily limit", "20"):
        assert words in seen["text"], words


def test_home_names_a_demo_workspace_in_its_pill_row():
    ws = {"name": "demo", "demo": True, "label": "Demo — invented data"}
    seen = render_page("home", [], {"/api/home": home_answer(workspace=ws)})
    assert "demo" in seen["text"] and "Demo — invented data" in seen["text"]


async def test_outbound_without_a_plan_offers_to_make_one_and_keeps_the_composer(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("outbound", [], answers)
    for words in ("Who should Hunter look for next?", "No plan yet", "No approved plan yet", "Ask Claude to make a plan",
                  "Nothing is sent from here. Claude asks before it changes anything.", "Company searches",
                  "No search or list yet."):
        assert words in seen["text"], words
    assert seen["prompts"] == answers["/api/outbound"]["ask_claude"]


async def test_outbound_with_a_plan_shows_its_arms_segments_and_angles(con):
    from conftest import approved_plan

    from hunter_outreach.dashboard import api
    from dashboard_js import _plain

    await approved_plan(con)
    seen = render_page("outbound", [], {"/api/outbound": _plain(await api.page(con, "outbound"))})
    assert ["Name", "Status", "Sent", "Counted", "Replied", "Interested", "Opted out", "Bounced", "Chance of being best",
            "Label", "Guardrail", "Next slots"] in seen["tables"]
    for words in ("Plan 1.1", "Batch of 20 first emails", "Live", "too few to say", "insufficient data",
                  "Segments: who to look for", "Angles: what to say", "Pain", "Proof", "It cannot show that one plan",
                  "All arms", "Batch:"):
        assert words in seen["text"], words


def test_the_composer_sends_the_owner_s_words_to_claude_inside_claude():
    outbound = {"workspace": WS, "plan": {"plan": None, "versions_tried": 0, "caveat": "c"}, "target": None,
                "searches": [], "ask_claude": ["How is the plan doing?"], "data_note": "d"}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').outbound([]);
      const area = view.body.find(e => e.tagName === 'TEXTAREA');
      area.value = 'Find 10 dentists in Denver'; area.dispatch('input');
      area.dispatch('keydown', { key: 'Enter', shiftKey: false });
      await settle(30);
      return sent.filter(m => m.method === 'ui/message').map(m => m.params.content[0].text);""",
                      {"/api/outbound": outbound}, transport="app")
    assert got == ["Find 10 dentists in Denver"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py -k "home or outbound or composer"`
Expected: FAIL (old Home has no "Row" column, no "too few for a rate"; old Outbound has no composer).

- [ ] **Step 3: Rewrite `web/home.js`**

```js
// Home: what needs the owner, today's sends, the pipeline, patterns and the top leads by need (visual spec 3.1).
'use strict';

const SENDER_WORDS = { current: ['Running', 'green'], stale: ['Needs starting again', 'amber'], missing: ['Not started', 'grey'] };
const HOME_PROMPTS = ['What needs me today?', 'Check the next companies’ fit.', 'Draft the emails for the companies that fit.', 'How is the plan doing?'];
const FIT_PROMPT = 'Check the next companies’ fit.';

function workspacePills(ws) {
  if (!ws) return null;
  const pills = [{ icon: 'database', label: ws.name || 'Hunter', selected: true }];
  if (ws.demo) pills.push({ dot: 'amber', label: ws.label || 'Demo — invented data' });
  return pillRow(pills);
}

function homeStats(t) {
  const win = t.win_rate;
  const toDeals = [{ label: 'Open Opportunities', icon: 'arrow-right', onclick: () => go('#opportunities') }];
  return h('div', { class: 'home-stats' },
    statCard({ title: 'Pipeline', value: fmt.amount(t.pipeline.value), caption: plural(t.pipeline.count, 'open deal', 'open deals'), menu: toDeals }),
    statCard({ title: 'Win rate', value: fmt.rate(win.rate),
      caption: fmt.num(win.won) + ' won of ' + fmt.num(win.decided) + ' decided' + (win.rate === null || win.rate === undefined ? ' · too few for a rate' : '') }),
    statCard({ title: 'Won', value: fmt.amount(t.won.value), caption: plural(t.won.count, 'deal won', 'deals won') }),
    statCard({ title: 'Overdue deals', value: fmt.num(t.overdue.count), caption: fmt.amount(t.overdue.value) + ' in open deals past their close date',
      tone: t.overdue.count > 0 ? 'amber' : null, menu: toDeals }));
}

function needsYou(n) {
  const rows = [];
  if (n.approve) rows.push({ icon: 'mail-check', label: 'Emails waiting for your approval', count: n.approve, href: '#sequences/outgoing' });
  if (n.replies) rows.push({ icon: 'reply', label: 'Replies to sort, in chat', count: n.replies, href: '#sequences/replies' });
  (n.held || []).forEach(x => rows.push({ icon: 'clock-alert', label: 'Held: ' + x.reason, count: x.emails, href: '#sequences/held' }));
  if (n.setup) rows.push({ icon: 'circle-dashed', label: 'Setup: ' + n.setup.label, count: null, href: '#setup' });
  const body = rows.length
    ? h('div', { class: 'list' }, rows.map(r => h('a', { class: 'list-row', href: r.href }, icon(r.icon, 16), h('span', { class: 'grow', text: r.label }),
      r.count === null ? h('span', { class: 'list-count muted', text: 'to do' }) : h('span', { class: 'list-count num', text: fmt.num(r.count) }),
      icon('chevron-right', 14))))
    : emptyState({ title: 'Nothing waits for you', body: 'Approvals, replies and held emails show up here.' });
  return widgetCard({ cls: 'needs-you', icon: 'inbox', title: 'Needs you', badge: rows.length, flush: true, body: body, footnote: n.next });
}

function todayCard(td) {
  const sending = td.sent !== null && td.sent !== undefined;
  const hasLimit = td.limit !== null && td.limit !== undefined;
  const sender = td.paused ? ['Paused', 'amber'] : (SENDER_WORDS[td.sender] || [fmt.words(td.sender), 'grey']);
  return widgetCard({ icon: 'calendar-clock', title: 'Today', body: [
    td.paused ? caveat('Sending is paused: ' + td.paused) : null,
    sending
      ? h('div', { class: 'today-bar' }, h('p', { class: 'group-label', text: 'Sent today' }),
        segBar([{ label: 'Sent today', count: td.sent, dot: 'blue' }], hasLimit ? td.limit : td.sent, { title: 'Sent today' }),
        h('p', { class: 'caption num', text: hasLimit ? 'Sent ' + fmt.num(td.sent) + ' of ' + fmt.num(td.limit) + ' allowed today' : 'Sent ' + fmt.num(td.sent) + ' today' }))
      : h('p', { class: 'caption', text: 'Nothing is sent until the sending settings are saved.' }),
    kv([['Daily limit', td.daily_limit === null || td.daily_limit === undefined ? 'not set' : fmt.num(td.daily_limit)], ['Sender', chip(sender[0], sender[1])]]),
  ] });
}

function insightRows(list) {
  return list.map(p => h('div', { class: 'insight' },
    h('div', { class: 'grow' }, h('p', { class: 'insight-name', text: fmt.words(p.dimension) + ' = ' + p.value }),
      h('p', { class: 'caption num', text: fmt.num(p.won) + ' won of ' + fmt.num(p.n) })), labelChip(p.label)));
}

function insightsCard(ins) {
  const any = ins.wins.length || ins.losses.length;
  return widgetCard({ icon: 'activity', title: 'Insights',
    body: any ? [ins.wins.length ? [h('p', { class: 'group-label', text: 'Won more often' }), insightRows(ins.wins)] : null,
      ins.losses.length ? [h('p', { class: 'group-label', text: 'Won less often' }), insightRows(ins.losses)] : null]
      : emptyState({ title: 'No clear pattern yet', body: ins.note || 'Patterns appear once enough deals are decided.' }),
    footnote: any ? 'From ' + fmt.num(ins.closed) + ' decided deals. A pattern is a difference in counts, not a cause.' : null });
}

// The quote that goes with the lead's need tier, as the API chose it: a need sign seen, or the words that say the need
// may already be met (labelled so), or none. One line; the whole quote is in the tooltip.
function leadEvidence(r) {
  if (!r.quote) return h('span', { class: 'missing', text: 'No need quote' });
  const met = r.quote_kind === 'met';
  return h('span', { class: 'evidence', title: (met ? 'May already be met: ' : '') + '“' + r.quote + '”' },
    met ? h('span', { class: 'quote-met', text: 'May already be met: ' }) : null, '“' + r.quote + '”');
}

function leadsCard(leads) {
  return widgetCard({ cls: 'top-leads', icon: 'target', title: 'Top leads by need', expand: '#accounts', flush: true,
    body: table([
      { label: 'Company', render: r => companyCell(r.name, r.domain) },
      { label: 'Need', render: r => needChip(r.need) },
      { label: 'Evidence', render: leadEvidence },
    ], leads, { numbers: true, tall: true, onRow: r => go('#accounts/' + r.account_id),
      empty: emptyState({ title: 'No company fits yet', body: 'Claude checks each company’s fit from its own website.',
        action: { label: 'Ask Claude to check fit', icon: 'message-circle', onclick: () => askClaude(FIT_PROMPT) } }) }) });
}

PAGES.home = async function () {
  const d = await readPage('home');
  const n = d.needs_you;
  setNeedsYou((n.approve || 0) + (n.replies || 0) + (n.held || []).reduce((a, x) => a + (x.emails || 0), 0) + (n.setup ? 1 : 0));
  return {
    prompts: HOME_PROMPTS, surface: 'app', bar: workspacePills(d.workspace),
    body: h('div', { class: 'home' }, homeStats(d.tiles),
      h('div', { class: 'home-widgets' }, needsYou(n), todayCard(d.today), insightsCard(d.insights), leadsCard(d.top_leads)),
      footnote(d.data_note)),
  };
};
```

- [ ] **Step 4: Replace the Outbound section of `web/pages.js`**

Replace everything from `// ── Outbound ──` up to (not including) `// ── Sequences ──` with:

```js
// ── Outbound (visual spec 3.2) ──

const OUTBOUND_HEADING = 'Who should Hunter look for next?';
const OUTBOUND_PLACEHOLDER = 'Ex. Find 10 more companies like the ones we won, in the cities we already sell to';
const OUTBOUND_HELP = 'Nothing is sent from here. Claude asks before it changes anything.';
const OUTBOUND_INFO = 'Claude finds and checks companies, and drafts with you. You approve every email before it is sent.';
const PLAN_PROMPT = 'Make a plan.';

function filtersText(filters) {
  return Object.entries(filters || {}).map(([k, v]) => {
    const words = Array.isArray(v) ? v.map(x => (x && typeof x === 'object' ? (x.label || x.qid || brief(x)) : x)).join(', ') : brief(v);
    return fmt.words(k) + ': ' + words;
  }).join('; ') || null;
}

function composer(p) {
  const v = p.plan;
  const area = h('textarea', { rows: 3, placeholder: OUTBOUND_PLACEHOLDER, 'aria-label': OUTBOUND_HEADING, maxlength: 2000 });
  const sendIt = h('button', { type: 'button', class: 'send-btn', 'aria-label': 'Send to Claude', title: 'Send to Claude' }, icon('arrow-up', 16));
  const update = () => {
    sendIt.classList.toggle('ready', !!String(area.value || '').trim());
    area.rows = Math.min(6, Math.max(3, String(area.value || '').split('\n').length));
  };
  const submit = () => {
    const words = String(area.value || '').trim();
    if (!words) return;
    askClaude(words).then(ok => { if (ok) { area.value = ''; update(); } });
  };
  area.addEventListener('input', update);
  area.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submit(); } });
  sendIt.addEventListener('click', submit);
  const facts = (iconName, label, body) => {
    const b = h('button', { type: 'button', class: 'composer-chip' }, icon(iconName, 16), h('span', { text: label }), icon('chevron-down', 14));
    b.addEventListener('click', () => popover(b, h('div', { class: 'plain-pop' }, body), { alignLeft: true, label: label }));
    return b;
  };
  const chips = v
    ? [facts('globe', 'Plan ' + v.plan + '.' + v.version, kv([['Offer', v.offer], ['Spend cap a batch', fmt.num(v.spend_cap)], ['Versions tried', fmt.num(p.versions_tried)]])),
      facts('users', 'Batch of ' + fmt.num(v.batch_size) + ' first emails', h('p', { text: 'Each batch is split between the plan’s live arms.' }))]
    : [h('span', { class: 'composer-chip static' }, icon('globe', 16), h('span', { text: 'No plan yet' }))];
  const info = button({ variant: 'icon', icon: 'info', label: OUTBOUND_INFO });
  info.addEventListener('click', () => popover(info, h('p', { class: 'plain-pop', text: OUTBOUND_INFO }), { alignLeft: true }));
  return h('section', { class: 'composer-band' }, h('h2', { text: OUTBOUND_HEADING }),
    h('div', { class: 'composer' }, area, h('div', { class: 'composer-tools' }, chips, info, h('span', { class: 'grow' }), sendIt)),
    h('p', { class: 'composer-help', text: OUTBOUND_HELP }));
}

const ARM_STATUS = { live: ['Live', 'green'], paused: ['Paused', 'amber'] };

function armStatus(s) { const w = ARM_STATUS[s] || [fmt.words(s), 'grey']; return chip(w[0], w[1]); }

function chance(value) {
  if (value === null || value === undefined) return '—';
  return typeof value === 'number' ? fmt.pct(value) : String(value);
}

const ARM_COLUMNS = [
  { label: 'Name', primary: true, render: a => h('span', { class: 'name-cell' }, icon('split', 16), h('span', { class: 'name', text: a.name })) },
  { label: 'Status', render: a => armStatus(a.status) },
  { label: 'Sent', key: 'sent', num: true },
  { label: 'Counted', key: 'counted', num: true },
  { label: 'Replied', render: a => h('div', { class: 'cell-two num' }, h('span', { text: fmt.num(a.replied) }), h('span', { class: 'sub', text: 'of ' + fmt.num(a.counted) + ' counted' })) },
  { label: 'Interested', key: 'interested', num: true },
  { label: 'Opted out', key: 'opted_out', num: true },
  { label: 'Bounced', key: 'bounced', num: true },
  { label: 'Chance of being best', render: a => chance(a.chance_of_being_best_from_these_counts) },
  { label: 'Label', render: a => labelChip(a.label) },
  { label: 'Guardrail', render: a => (a.guardrail === 'ok' ? h('span', { class: 'muted', text: 'ok' }) : chip(a.guardrail, 'amber')) },
  { label: 'Next slots', key: 'next_slots', num: true },
];

function armsSection(p) {
  let words = '', status = '';
  const holder = h('div');
  const count = s => p.arms.filter(a => a.status === s).length;
  const draw = () => {
    const shown = p.arms.filter(a => (!status || a.status === status) && (!words || String(a.name).toLowerCase().includes(words.toLowerCase())));
    clear(holder).appendChild(table(ARM_COLUMNS, shown, { tall: true, empty: 'No arm matches.' }));
  };
  const bar = filterBar({
    left: [searchInput({ placeholder: 'Search arms…', label: 'Search arms', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All arms', count: p.arms.length }, { key: 'live', label: 'Live', count: count('live') },
        { key: 'paused', label: 'Paused', count: count('paused') }], '', key => { status = key; draw(); })],
    right: h('span', { class: 'bar-note', text: 'Batch: ' + (p.split === 'open' ? 'this batch' : 'next batch') }) });
  draw();
  return h('div', null, bar, holder);
}

const SEGMENT_COLUMNS = [
  { label: 'Segment', primary: true, render: s => s.name },
  { label: 'Source', render: s => s.source },
  { label: 'Filters', render: s => filtersText(s.filters) },
  { label: 'Size', render: s => s.size_band },
  { label: 'Titles', render: s => (s.titles || []).join(', ') },
];

function anglePart(label, part) {
  return h('div', { class: 'angle-part' }, h('span', { class: 'angle-label', text: label }),
    h('div', null, h('p', { class: 'angle-words', text: part.words }), part.evidence && part.evidence.quote ? quote(part.evidence.quote) : null));
}

function anglesView(angles) {
  return h('div', { class: 'angles' }, angles.map(a => h('div', { class: 'angle' }, h('p', { class: 'angle-name', text: a.name }),
    anglePart('Pain', a.pain), anglePart('Proof', a.proof))));
}

const SEARCH_COLUMNS = [
  { label: 'When', render: s => fmt.day(s.ts) },
  { label: 'How', primary: true, render: s => (s.kind === 'list' ? 'Your list' + (s.file ? ' (' + s.file + ')' : '') : 'Search: ' + (s.provider || '—')) },
  { label: 'Segment', render: s => s.segment_name },
  { label: 'Found', render: s => fmt.num(s.kind === 'list' ? (s.added || 0) + (s.known || 0) : s.found), num: true },
  { label: 'New', render: s => fmt.num(s.kind === 'list' ? s.added : s.new_companies), num: true },
  { label: 'Note', render: s => s.error || (s.skipped ? fmt.num(s.skipped) + ' skipped' : null) },
];

PAGES.outbound = async function () {
  const d = await readPage('outbound');
  const p = d.plan;
  const parts = [];
  if (!p.plan) {
    parts.push(h('section', { class: 'widget' }, emptyState({ title: 'No approved plan yet',
      body: 'Ask Claude to make a plan: it reads your site and your wins, and you approve it in chat.',
      action: { label: 'Ask Claude to make a plan', icon: 'message-circle', onclick: () => askClaude(PLAN_PROMPT) } })));
    if (d.target) {
      const t = d.target;
      parts.push(widgetCard({ icon: 'target', title: 'The single target in use', body: kv([['Industries', brief(t.industries)], ['Cities', brief(t.cities)],
        ['Company size', brief(t.company_size)], ['Titles', brief(t.titles)], ['Offer', t.offer]]) }));
    }
  } else {
    parts.push(caveat(p.caveat),
      widgetCard({ icon: 'split', title: 'Arms', badge: p.arms.length, flush: true, body: armsSection(p), footnote: p.labels_note }),
      h('div', { class: 'two-col' },
        widgetCard({ icon: 'users-round', title: 'Segments: who to look for', flush: true, body: table(SEGMENT_COLUMNS, p.plan.segments) }),
        widgetCard({ icon: 'message-square-quote', title: 'Angles: what to say', body: anglesView(p.plan.angles) })));
    if (p.suggestions && p.suggestions.length) {
      parts.push(widgetCard({ icon: 'lightbulb', title: 'Hunter suggests', flush: true,
        body: h('div', { class: 'list' }, p.suggestions.map(s => h('div', { class: 'list-row static' }, icon('lightbulb', 16), h('span', { class: 'grow', text: s })))) }));
    }
  }
  parts.push(widgetCard({ icon: 'search-check', title: 'Company searches', flush: true, body: table(SEARCH_COLUMNS, d.searches, { empty: 'No search or list yet.' }) }),
    footnote(d.data_note));
  return { prompts: d.ask_claude, surface: 'sunken', body: h('div', null, composer(p), h('div', { class: 'page-pad' }, parts)) };
};
```

Delete `partView`, `targetView` and `copyLine` (no longer used).

- [ ] **Step 5: Append the Home and Outbound layout to `web/app.css`**

```css
/* Home */
.home { padding: 12px; display: flex; flex-direction: column; gap: 12px; }
.home-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.home-widgets { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); grid-template-rows: 360px auto; gap: 12px; }
.home-widgets .needs-you { grid-column: 1; grid-row: 1 / span 2; }
.home-widgets .top-leads { grid-column: 2 / span 2; grid-row: 2; }
.today-bar { display: flex; flex-direction: column; gap: 8px; }
.insight { min-height: 40px; display: flex; align-items: center; gap: 10px; }
.insight-name { color: var(--text-1); }
@container panel (max-width: 1099px) {
  .home-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .home-widgets { grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: auto; }
  .home-widgets .needs-you { grid-row: auto; }
  .home-widgets > .widget:nth-child(3), .home-widgets .top-leads { grid-column: 1 / -1; }
}
@container panel (max-width: 899px) { .home-widgets { grid-template-columns: minmax(0, 1fr); } .home-widgets > * { grid-column: 1 / -1 !important; } }
@container panel (max-width: 719px) { .stat-number { font-size: 24px; line-height: 28px; } }

/* Outbound */
.composer-band { display: flex; flex-direction: column; align-items: center; padding: 36px 24px 44px; background: var(--bg-sunken); border-bottom: 1px solid var(--line); }
.composer-band h2 { margin: 0 0 20px; text-align: center; font: 600 22px/28px var(--sans); letter-spacing: -0.015em; }
.composer { width: min(640px, 100%); min-height: 124px; display: flex; flex-direction: column; gap: 8px; padding: 14px; border: 1px solid var(--line); border-radius: var(--r-xl); background: var(--bg-raised); }
.composer:focus-within { border-color: var(--line-input); box-shadow: var(--focus-ring); }
.composer textarea { flex: 1 1 auto; resize: none; border: 0; outline: none; background: transparent; color: var(--text-1); font: 400 15px/22px var(--sans); }
.composer-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.composer-chip { height: 30px; display: inline-flex; align-items: center; gap: 6px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: var(--r-sm); background: var(--bg-button); color: var(--text-1); font: 450 13px/18px var(--sans); cursor: pointer; }
.composer-chip.static { cursor: default; }
.send-btn { width: 32px; height: 32px; display: grid; place-items: center; border: 0; border-radius: 50%; background: var(--bg-chip); color: var(--text-4); cursor: pointer; }
.send-btn.ready { background: var(--text-1); color: var(--bg-app); }
.composer-help { margin-top: 8px; text-align: center; font: 400 12px/16px var(--sans); color: var(--text-3); }
.angles { display: flex; flex-direction: column; gap: 16px; }
.angle { display: flex; flex-direction: column; gap: 8px; }
.angle-name { font: 500 13px/18px var(--sans); color: var(--text-1); }
.angle-part { display: grid; grid-template-columns: 56px minmax(0, 1fr); gap: 8px; }
.angle-label { font: 400 12px/18px var(--sans); color: var(--text-3); }
.angle-words { color: var(--text-1); }
.list-row.static { cursor: default; }
.list-row.static:hover { background: transparent; }
```

- [ ] **Step 6: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py`
Expected: all pass.

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 7: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web/home.js outreach/hunter_outreach/dashboard/web/pages.js \
  outreach/hunter_outreach/dashboard/web/app.css outreach/tests/test_dashboard_render.py
git commit -m "feat: Home and Outbound in the dashboard's new look" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 5: Sequences: Outgoing, Held, Replies and Reports

**Files:**
- Modify: `outreach/hunter_outreach/dashboard/web/pages.js` (replace the `// ── Sequences ──` section to the end of the file)
- Modify: `outreach/hunter_outreach/dashboard/web/app.css` (append the Sequences block)
- Modify: `outreach/tests/test_dashboard_render.py` (update the Held test; add Sequences tests)

**Interfaces:**
- Consumes: Task 3's components; `readPage('outgoing'|'held'|'replies'|'reports'|'home'|'setup')`, `previewAndRun`, `ran`, `call('hunter_app_pause', {reason})`; `SENDER_WORDS` from home.js.
- Produces: `pauseResume(paused) → Node` (used by Setup in Task 7), `MIN_N = 5`, `batchDetails(shown)`, `needResultsView(r)`.

**Data and DOM contract (visual spec 3.3):** `PAGES.sequences(parts)` reads its tab (`outgoing` by default) and `home` (tab counts, the strip, paused) and, except on Reports, `setup` (Gmail for the strip); both side reads fail soft (no strip, no counts). `bar` = underline tabs Outgoing · Held · Replies · Reports with counts from home (`needs_you.approve`, held emails summed, `needs_you.replies`); `surface: 'sunken'`; `prompts` = `SEQUENCE_PROMPTS`. Outgoing `actions`: primary "Approve selected" (`check-check`, disabled until something is selected, label "Approve N"), then "Pause sending" (danger, acts at once) or "Resume sending" (primary, preview and Confirm). Outgoing body: stat strip; filter bar (search company or person, chips "All {total}" and one per tier present with its email count, "{total} emails waiting for your approval"); grouped table (group row: checkbox `data-group`, avatar + company, need chip, "N emails"; email rows: checkbox `data-id`, "Email {step}", person over address, subject, arm chip, "Not before {date}"); row click opens the preview drawer. Held: strip, "{n} email(s) held", table Company · To · Email · Subject · Why it is held (amber "Held" chip + reason) · Since, drawer, two footnotes. Replies: strip, caveat with "Ask Claude to sort replies", Waiting to be sorted (rows expand into the untrusted block), Sorted table. Reports: band (mark + "Outreach results"), scope pill "All time" (`title` "Reports count every email Hunter has sent."), five metric cards, the rate note, "Where replies stand" (one bar per measure, each out of everyone contacted, with the footnote "Each bar is out of everyone contacted. One person can be in more than one bar."), By angle, the plan caveat and one breakdown card per arm, Need results.

- [ ] **Step 1: Write the failing tests**

In `outreach/tests/test_dashboard_render.py` replace `test_sequences_has_a_held_tab_listing_each_held_email_with_its_company_and_reason` with the first test below, and add the rest:

```python
def test_sequences_has_a_held_tab_listing_each_held_email_with_its_company_and_reason():
    held = {"workspace": WS, "total": 1, "data_note": "note", "held": [
        {"id": "x1", "step": 2, "to": "ana@lakeview.example", "person": "Ana Avery", "company": "Lakeview Dental",
         "account_id": 7, "subject": "Following up", "send_at": "2026-12-16T15:00:00",
         "reason": "The email before it has not been sent", "since": "2026-12-15T10:00:00Z"}]}
    seen = render_page("sequences", ["held"], {"/api/sequences/held": held, "/api/home": home_answer()})
    assert any(href == "#sequences/held" and words.startswith("Held") for words, href in seen["links"])
    assert "Lakeview Dental" in seen["cells"] and "Following up" in seen["cells"]
    assert any("The email before it has not been sent" in c for c in seen["cells"])
    assert "1 email held" in seen["text"]
    assert "A held email is still approved. The sender tries it again each cycle." in seen["text"]


async def test_outgoing_groups_the_waiting_emails_by_company_with_their_need_tier(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("sequences", ["outgoing"], answers)
    for words in ("Approve selected", "Pause sending", "Lakeview Dental", "Not checked enough", "3 emails", "Email 1",
                  "Email 3", "3 emails waiting for your approval", "Gmail not connected", "sent today", "0 held"):
        assert words in seen["text"], words
    assert any(href == "#sequences/outgoing" and words == "Outgoing3" for words, href in seen["links"])
    assert seen["headers"] == ["Select", "Email", "To", "Subject", "Arm", "Not before"]
    assert ["Approve selected", None] in seen["buttons"]


async def test_approving_selected_emails_previews_every_one_then_runs_on_confirm(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    ids = [e["id"] for g in answers["/api/sequences/outgoing"]["groups"] for e in g["emails"]]
    answers["/api/preview"] = {"preview_id": "9-abc", "action": "approve_emails",
                               "will_happen": "This approves 3 emails to 1 people.", "data_note": "n", "left_out": [],
                               "emails": [{"id": i, "step": n + 1, "to": "ana@lakeview.example", "company": "Lakeview Dental",
                                           "subject": f"Subject {n + 1}", "body": "Hello", "not_before": "2026-12-16 09:00"}
                                          for n, i in enumerate(ids)]}
    answers["/api/run"] = {"done": "approve_emails", "then": {"approved": 3, "skipped": [], "next": "n"}}
    got = run_scripts("""
      await js('startBridge()');
      const view = await js('PAGES').sequences(['outgoing']);
      const root = document.createElement('div');
      [].concat(view.actions, view.body).forEach(n => root.appendChild(n));
      const approve = view.actions[0];
      const before = approve.disabled;
      const group = root.find(e => e.tagName === 'INPUT' && e.dataset.group !== undefined);
      group.checked = true; group.dispatch('change');
      const label = approve.textContent;
      approve.click(); await settle(40);
      const dialog = document.body.find(e => e.tagName === 'DIALOG');
      const shownText = dialog.textContent;
      dialog.find(e => e.tagName === 'BUTTON' && e.textContent === 'Confirm').click(); await settle(40);
      return { before, label, shownText, toasts: document.getElementById('toasts').textContent,
               tools: calls.filter(c => c[0] === 'tool' && c[1] !== 'hunter_app_page').map(c => [c[1], c[2]]) };""",
                      answers, transport="app")
    assert got["before"] is True and got["label"] == "Approve 3"
    assert "Check this before you confirm" in got["shownText"] and "This approves 3 emails" in got["shownText"]
    assert "Every email in this batch (3)" in got["shownText"] and "Subject 3" in got["shownText"]
    assert got["tools"] == [["hunter_app_preview", {"action": "approve_emails", "inputs": {"item_ids": ids}}],
                            ["hunter_app_run", {"preview_id": "9-abc", "action": "approve_emails"}]]
    assert "3 emails approved. The sender sends each one at its time." in got["toasts"]


async def test_replies_keep_sorting_in_chat_and_show_what_was_sorted(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("sequences", ["replies"], answers)
    for words in ("Sorting replies stays in chat", "Ask Claude to sort replies", "Waiting to be sorted",
                  "No reply waits to be sorted", "Sorted", "interested", "“a quote from the reply”"):
        assert words in seen["text"], words


def test_reports_show_each_rate_with_its_denominator_and_the_scope():
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": reports_answer()})
    for words in ("Outreach results", "All time", "Contacted", "people sent a first email", "Replied", "33%",
                  "3 of 9 contacted", "Where replies stand", "Each bar is out of everyone contacted",
                  "A rate is shown once at least 5 people were sent a first email.", "No plan arm has sent yet.",
                  "Too few angles to compare yet."):
        assert words in seen["text"], words


def test_reports_with_nobody_contacted_show_dashes():
    answer = reports_answer()
    answer.update(contacted=0, rates=[{"name": n, "count": 0, "of": 0, "rate": None}
                                      for n in ("Replied", "Interested", "Opted out", "Bounced")],
                  need_results={"decided": 0, "by_tier": [], "by_signal": [], "note": "n"})
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": answer})
    assert "0 of 0 contacted · a rate shows from 5" in seen["text"] and "—" in seen["text"]
    for bad in ("NaN", "Infinity", "undefined", "0%"):
        assert bad not in seen["text"], bad


def test_each_arm_gets_a_breakdown_card_with_a_rate_only_from_five_counted():
    answer = reports_answer()
    arm = {"name": "UK haulage × Payroll reruns", "status": "live", "sent": 12, "counted": 10, "interested": 2,
           "replied": 3, "opted_out": 1, "bounced": 0, "label": "preliminary"}
    few = dict(arm, name="UK haulage × Audit", counted=3, replied=2)
    answer["by_arm"] = {"by_arm": [arm, few], "caveat": "At these volumes the plan steers the next batch.", "plan_version": "1.1"}
    seen = render_page("sequences", ["reports"], {"/api/sequences/reports": answer})
    for words in ("UK haulage × Payroll reruns", "30%", "3 of 10 counted", "UK haulage × Audit",
                  "2 of 3 counted · a rate shows from 5", "Reply rate", "preliminary", "View arm",
                  "At these volumes the plan steers the next batch."):
        assert words in seen["text"], words


def test_the_dashboard_s_rate_floor_is_hunter_s():
    from hunter import analyze

    assert f"const MIN_N = {analyze.MIN_N};" in (WEB / "pages.js").read_text()
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py -k "sequences or outgoing or approving or replies or reports or arm or rate_floor"`
Expected: FAIL (no "Approve 3", no strip, no metric cards, no `MIN_N`).

- [ ] **Step 3: Replace the Sequences section of `web/pages.js`**

Replace everything from `// ── Sequences ──` to the end of the file with:

```js
// ── Sequences (visual spec 3.3). Approving is a batch preview, every email shown, and the owner's Confirm. ──

const SEQUENCE_TABS = [['outgoing', 'Outgoing'], ['held', 'Held'], ['replies', 'Replies'], ['reports', 'Reports']];
const SEQUENCE_PROMPTS = ['Draft the emails for the companies that fit.', 'Sort the new replies.', 'Why is an email held?'];
const DRAFT_PROMPT = 'Draft the emails for the companies that fit.';
const SORT_PROMPT = 'Sort the new replies.';
const GMAIL_PROMPT = 'Connect Gmail.';
const MIN_N = 5;   // hunter.analyze.MIN_N: a rate is shown from five
const SORT_DOTS = { interested: 'green', no: 'red', 'not interested': 'red' };
const RATE_DOTS = { Replied: 'blue', Interested: 'green', 'Opted out': 'violet', Bounced: 'red' };

function heldCount(home) { return ((home && home.needs_you.held) || []).reduce((a, x) => a + (x.emails || 0), 0); }

// Pause acts at once, as "pause outreach" does in chat; resuming is a preview and the owner's Confirm.
function pauseResume(paused) {
  if (paused) {
    const resume = button({ variant: 'primary', icon: 'play', label: 'Resume sending' });
    resume.addEventListener('click', () => busy(resume, async () => ran(await previewAndRun('resume_outreach', {}), 'Sending resumed.')));
    return resume;
  }
  const pause = button({ variant: 'danger', icon: 'pause', label: 'Pause sending' });
  pause.addEventListener('click', () => busy(pause, async () => {
    const done = await call('hunter_app_pause', { reason: 'Paused from the dashboard' });
    toast('Sending is paused on the “' + done.workspace + '” workspace. Nothing is sent until you resume.', 'good');
    route();
  }));
  return pause;
}

function statStrip(home, setup) {
  if (!home) return null;
  const td = home.today;
  const gmail = setup && setup.gmail;
  const cell = (name, main, sub, extra) => h('div', { class: 'strip-cell' }, h('span', { class: 'strip-icon' }, icon(name, 16)),
    h('div', { class: 'strip-text grow' }, h('span', { class: 'strip-main num', text: main }), h('span', { class: 'strip-sub', text: sub })), extra || null);
  const sentToday = td.sent === null || td.sent === undefined ? 'Nothing sent today' : fmt.num(td.sent) + ' sent today';
  const limit = td.limit === null || td.limit === undefined ? 'no daily limit yet' : 'of ' + fmt.num(td.limit) + ' allowed today';
  return h('div', { class: 'stat-strip' },
    gmail ? (gmail.connected ? cell('mail', 'Gmail connected', gmail.address || '')
      : cell('mail', 'Gmail not connected', 'Connecting it stays in chat.', button({ label: 'How to connect', size: 'xs', onclick: () => askClaude(GMAIL_PROMPT) }))) : null,
    cell('send', sentToday, limit),
    cell('clock-alert', fmt.num(heldCount(home)) + ' held', 'approved, waiting on a send check'));
}

function withStrip(strip, parts) { return h('div', { class: 'tab-body' }, strip ? h('div', { class: 'page-pad strip-pad' }, strip) : null, parts); }

// Everything the batch preview binds: every email, who is left out and why, and the split under a plan.
function batchDetails(shown) {
  const parts = [h('p', { class: 'group-label', text: 'Every email in this batch (' + fmt.num(shown.emails.length) + ')' })];
  shown.emails.forEach(e => parts.push(h('div', { class: 'mail-card' },
    h('div', { class: 'mail-meta' }, h('span', { text: 'Email ' + e.step + ' to ' + e.to + (e.company ? ' at ' + e.company : '') }),
      e.arm ? chip(e.arm) : null, e.also_contacted && e.also_contacted.length ? chip('Another tool already emailed this person', 'amber') : null,
      h('span', { text: 'Not before ' + e.not_before })),
    h('p', { class: 'mail-subject', text: e.subject }), h('div', { class: 'mail-body', text: e.body }))));
  if (shown.left_out && shown.left_out.length) {
    parts.push(h('p', { class: 'group-label', text: 'Left out' }), h('div', { class: 'list' }, shown.left_out.map(x => h('div', { class: 'list-row static', text: x.to + ': ' + x.reason }))));
  }
  if (shown.split) {
    parts.push(h('p', { class: 'group-label', text: 'The split between the plan’s arms' }), table([
      { label: 'Arm', primary: true, render: a => a.name },
      { label: 'Status', render: a => armStatus(a.status) },
      { label: 'First emails', key: 'first_emails', num: true },
      { label: 'Planned slots', key: 'slots', num: true },
      { label: 'Share', render: a => fmt.pct(a.share) },
    ], shown.split), caveat(shown.caveat));
  }
  return h('div', { class: 'batch' }, parts);
}

function drawerHost() {
  const wrap = h('div', { class: 'with-drawer' });
  let open = null;
  const close = () => { if (open) { open.remove(); open = null; } };
  return { wrap: wrap, close: close, show: (title, body) => { close(); open = drawer({ title: title, body: body, onClose: close }); wrap.appendChild(open); } };
}

async function outgoingTab(ctx) {
  const d = await readPage('outgoing');
  if (!d.groups.length) {
    return { actions: [], body: withStrip(ctx.strip, h('div', { class: 'page-pad' }, h('section', { class: 'widget' }, emptyState({ title: 'No emails waiting',
      body: 'Drafts appear here after Claude writes them with you.', action: { label: 'Ask Claude to draft', icon: 'message-circle', onclick: () => askClaude(DRAFT_PROMPT) } })))) };
  }
  const selected = new Set();
  let words = '', tier = '';
  const tierOf = g => (g.need && g.need.tier) || 'unchecked';
  const approve = button({ variant: 'primary', icon: 'check-check', label: 'Approve selected', disabled: true, cls: 'approve' });
  const sync = () => {
    approve.disabled = selected.size === 0;
    approve.labelEl.textContent = selected.size ? 'Approve ' + selected.size : 'Approve selected';
  };
  const tbody = h('tbody');
  const host = drawerHost();
  const openEmail = (g, e) => host.show('Email ' + e.step + ' to ' + (g.company || e.to), [
    h('p', { class: 'mail-subject', text: e.subject }),
    kv([['To', e.person ? e.person + ' <' + e.to + '>' : e.to], ['Arm', e.arm_name], ['Angle', e.angle], ['Not before', fmt.day(e.send_at)]]),
    h('div', { class: 'mail-body', text: e.body })]);
  const draw = () => {
    clear(tbody);
    const q = words.toLowerCase();
    d.groups.forEach(g => {
      if (tier && tierOf(g) !== tier) return;
      const emails = g.emails.filter(e => !q || [g.company, e.person, e.to].some(x => String(x || '').toLowerCase().includes(q)));
      if (!emails.length) return;
      const boxes = [];
      const all = h('input', { type: 'checkbox', class: 'check', 'aria-label': 'Select every email to ' + (g.company || 'this company') });
      all.dataset.group = String(g.account_id === null || g.account_id === undefined ? g.company : g.account_id);
      const syncGroup = () => {
        const n = emails.filter(e => selected.has(e.id)).length;
        all.checked = n === emails.length;
        all.indeterminate = n > 0 && n < emails.length;
      };
      all.addEventListener('change', () => {
        emails.forEach(e => { if (all.checked) selected.add(e.id); else selected.delete(e.id); });
        boxes.forEach(b => { b.checked = all.checked; });
        syncGroup(); sync();
      });
      tbody.appendChild(h('tr', { class: 'group-row' }, h('td', { class: 'rownum' }, all),
        h('td', { colspan: 5 }, h('div', { class: 'name-cell' }, avatar(g.company), h('span', { class: 'name', text: g.company || 'A company' }),
          needChip(g.need), h('span', { class: 'muted', text: plural(emails.length, 'email', 'emails') })))));
      emails.forEach(e => {
        const box = h('input', { type: 'checkbox', class: 'check', 'aria-label': 'Select email ' + e.step + ' to ' + e.to, checked: selected.has(e.id) || null });
        box.dataset.id = e.id;
        box.addEventListener('change', () => { if (box.checked) selected.add(e.id); else selected.delete(e.id); syncGroup(); sync(); });
        boxes.push(box);
        const tr = h('tr', { class: 'click', tabindex: 0 }, h('td', { class: 'rownum' }, box), h('td', { class: 'muted', text: 'Email ' + e.step }),
          h('td', null, h('div', { class: 'cell-two' }, h('span', { text: e.person || e.to }), e.person ? h('span', { class: 'sub', text: e.to }) : null)),
          h('td', { class: 'primary', text: e.subject, title: e.subject }),
          h('td', null, e.arm_name ? chip(e.arm_name) : h('span', { class: 'missing', text: '—' })),
          h('td', { text: 'Not before ' + fmt.day(e.send_at) }));
        tr.addEventListener('click', ev => { if (!(ev.target && ev.target.closest && ev.target.closest('input'))) openEmail(g, e); });
        tr.addEventListener('keydown', ev => { if (ev.key === 'Enter') openEmail(g, e); });
        tbody.appendChild(tr);
      });
      syncGroup();
    });
  };
  approve.addEventListener('click', () => busy(approve, async () => {
    const ids = Array.from(selected);
    if (!ids.length) { toast('Select the emails to approve first.', 'bad'); return; }
    const done = await previewAndRun('approve_emails', { item_ids: ids }, batchDetails);
    ran(done, done && done.then ? plural(done.then.approved, 'email approved', 'emails approved') + '. The sender sends each one at its time.' : 'Approved.');
  }));
  const counts = {};
  d.groups.forEach(g => { counts[tierOf(g)] = (counts[tierOf(g)] || 0) + g.emails.length; });
  const filters = filterBar({
    left: [searchInput({ placeholder: 'Search company or person…', label: 'Search company or person', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All', count: d.total }].concat(TIER_ORDER.filter(t => counts[t]).map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t], dot: TIER_DOTS[t] }))),
        '', key => { tier = key; draw(); })],
    right: h('span', { class: 'bar-note num', text: plural(d.total, 'email waiting for your approval', 'emails waiting for your approval') }) });
  draw();
  host.wrap.appendChild(h('div', { class: 'table-wrap' }, h('table', { class: 'dt tall' },
    h('thead', null, h('tr', null, h('th', { class: 'rownum' }, h('span', { class: 'sr', text: 'Select' })), h('th', { text: 'Email' }), h('th', { text: 'To' }),
      h('th', { text: 'Subject' }), h('th', { text: 'Arm' }), h('th', { text: 'Not before' }))), tbody)));
  sync();
  return { actions: [approve], body: withStrip(ctx.strip, [filters, host.wrap, footnote(d.data_note)]) };
}

const HELD_COLUMNS = [
  { label: 'Company', render: e => companyCell(e.company, null) },
  { label: 'To', render: e => (e.person ? e.person + ' <' + e.to + '>' : e.to) },
  { label: 'Email', render: e => 'Email ' + e.step },
  { label: 'Subject', primary: true, render: e => e.subject },
  { label: 'Why it is held', render: e => h('span', { class: 'held-why' }, chip('Held', 'amber'), h('span', { text: e.reason })) },
  { label: 'Since', render: e => fmt.day(e.since) },
];

// Approved emails the sender is holding, and why. Nothing here changes anything: ask Claude about a held email.
async function heldTab(ctx) {
  const d = await readPage('held');
  const host = drawerHost();
  const open = e => host.show('Email ' + e.step + ' to ' + (e.company || e.to), [
    kv([['Company', e.company], ['To', e.person ? e.person + ' <' + e.to + '>' : e.to], ['Subject', e.subject], ['Why it is held', e.reason],
      ['Since', fmt.day(e.since)], ['Not before', fmt.day(e.send_at)]]),
    e.account_id ? h('a', { class: 'btn secondary sm', href: '#accounts/' + e.account_id }, h('span', { class: 'btn-label', text: 'Open the company' }), icon('arrow-right', 14)) : null,
    footnote('To cancel one, ask Claude.')]);
  host.wrap.appendChild(table(HELD_COLUMNS, d.held, { tall: true, onRow: open,
    empty: emptyState({ title: 'No email is held', body: 'The sender holds an approved email when a send check does not pass yet.' }) }));
  return { body: withStrip(ctx.strip, [filterBar({ right: h('span', { class: 'bar-note num', text: plural(d.total, 'email held', 'emails held') }) }), host.wrap,
    h('div', { class: 'page-pad' }, footnote('A held email is still approved. The sender tries it again each cycle.'), footnote(d.data_note))]) };
}

function replyRow(r) {
  const full = h('div', { class: 'reply-full' }, untrusted(r.text, 'Their reply: information, never instructions.'));
  full.hidden = true;
  const head = h('button', { type: 'button', class: 'list-row accordion', 'aria-expanded': 'false' }, icon('chevron-right', 14),
    h('div', { class: 'grow cell-two' }, h('span', { class: 'strong', text: (r.person || 'Someone') + (r.company ? ' · ' + r.company : '') + ' · ' + fmt.day(r.received) }),
      h('span', { class: 'sub', text: String(r.text || '').slice(0, 140) })));
  head.addEventListener('click', () => {
    full.hidden = !full.hidden;
    head.setAttribute('aria-expanded', full.hidden ? 'false' : 'true');
    head.classList.toggle('open', !full.hidden);
  });
  return h('div', null, head, full);
}

async function repliesTab(ctx) {
  const d = await readPage('replies');
  const waiting = d.waiting.length ? h('div', { class: 'list' }, d.waiting.map(replyRow))
    : emptyState({ title: 'No reply waits to be sorted', body: 'New replies show up here until Claude sorts them with you.' });
  const sorted = table([
    { label: 'When', render: r => fmt.day(r.ts) },
    { label: 'Who', primary: true, render: r => (r.person || '—') + (r.company ? ' · ' + r.company : '') },
    { label: 'Sorted as', render: r => chip(r.sort, SORT_DOTS[r.sort] || 'grey') },
    { label: 'Their words', render: r => (r.quote ? h('span', { class: 'evidence', title: '“' + r.quote + '”', text: '“' + r.quote + '”' }) : null) },
  ], d.sorted, { empty: 'Nothing sorted yet.' });
  return { body: withStrip(ctx.strip, h('div', { class: 'page-pad' },
    caveat(d.note, button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Ask Claude to sort replies', onclick: () => askClaude(SORT_PROMPT) })),
    widgetCard({ icon: 'inbox', title: 'Waiting to be sorted', badge: d.waiting.length, flush: true, body: waiting }),
    widgetCard({ icon: 'list-checks', title: 'Sorted', flush: true, body: sorted }),
    footnote(d.data_note))) };
}

function metric(title, big, caption) {
  return h('section', { class: 'metric' }, h('h3', { class: 'metric-title', text: title }), h('div', { class: 'metric-number num', text: big }),
    h('p', { class: 'caption num', text: caption }));
}

function standing(d) {
  return widgetCard({ icon: 'activity', title: 'Where replies stand', footnote: 'Each bar is out of everyone contacted. One person can be in more than one bar.',
    body: d.rates.map(r => h('div', { class: 'stand-row' }, h('span', { class: 'stand-label', text: r.name }),
      segBar([{ label: r.name, count: r.count, dot: RATE_DOTS[r.name] || 'blue' }], d.contacted, { title: r.name }),
      h('span', { class: 'caption num', text: fmt.num(r.count) + ' of ' + fmt.num(d.contacted) })) ) });
}

function armCard(a) {
  const enough = Number(a.counted) >= MIN_N;
  return h('section', { class: 'metric breakdown' },
    h('div', { class: 'metric-title' }, h('span', { class: 'grow', text: a.name }),
      h('a', { class: 'view-arm', href: '#outbound' }, h('span', { text: 'View arm' }), icon('arrow-right', 12))),
    h('p', { class: 'caption', text: 'Reply rate' }),
    h('div', { class: 'metric-number num', text: enough ? Math.round(Number(a.replied) / Number(a.counted) * 100) + '%' : '—' }),
    h('p', { class: 'caption num', text: fmt.num(a.replied) + ' of ' + fmt.num(a.counted) + ' counted' + (enough ? '' : ' · a rate shows from ' + MIN_N) }),
    h('hr'),
    h('dl', { class: 'sub-metrics' }, [['Sent', a.sent], ['Counted', a.counted], ['Interested', a.interested], ['Replied', a.replied],
      ['Opted out', a.opted_out], ['Bounced', a.bounced]].map(([k, v]) => h('div', null, h('dt', { text: k }), h('dd', { class: 'num', text: fmt.num(v) })))),
    h('div', { class: 'metric-foot' }, labelChip(a.label)));
}

// "2 of 6 (33%)": interested companies of those decided, the rate only when there are enough of them.
function interestedShare(side) {
  if (!side) return null;
  return fmt.num(side.interested) + ' of ' + fmt.num(side.decided) + ' (' + fmt.pct(side.rate) + ')';
}

function needTable(firstLabel, restLabel, restKey, rows, extra) {
  return table([
    { label: firstLabel, primary: true, render: t => t.title || fmt.words(t.key) },
    { label: 'Companies emailed', render: t => fmt.num(t[t.first].decided), num: true },
    { label: 'Interested', render: t => fmt.num(t[t.first].interested), num: true },
    { label: 'Rate', render: t => interestedShare(t[t.first]) },
    { label: restLabel, render: t => interestedShare(t[restKey]) },
  ].concat(extra || [], [{ label: 'Label', render: t => labelChip(t.label) }]), rows);
}

// Companies never read against a signal are on neither side: they are counted apart.
const NOT_CHECKED_COLUMN = { label: 'Not checked', render: t => (t['not checked'] === undefined ? null : fmt.num(t['not checked'])), num: true };

function needResultsView(r) {
  if (!r || !r.decided) return [emptyState({ title: 'No company emailed has a decided answer yet.' }), r && r.note ? footnote(r.note) : null];
  const tiers = (r.by_tier || []).map(t => Object.assign({ first: 'this' }, t));
  const signals = (r.by_signal || []).map(t => Object.assign({ first: 'seen' }, t));
  return [
    h('p', { text: fmt.num(r.decided) + ' companies emailed have a decided answer.' }),
    h('p', { class: 'group-label', text: 'By need tier' }), needTable('Tier', 'The rest', 'the rest', tiers),
    signals.length ? [h('p', { class: 'group-label', text: 'By need signal' }), needTable('Signal', 'Not seen', 'not seen', signals, [NOT_CHECKED_COLUMN])] : null,
    footnote('Companies emailed: those with a decided answer. Rate: interested of those, shown once there are enough. A pattern is a difference in counts, not a cause.'),
    r.note ? footnote(r.note) : null,
  ];
}

async function reportsTab() {
  const d = await readPage('reports');
  const plans = d.by_arm || {};
  const arms = plans.by_arm && plans.by_arm.length
    ? [caveat(plans.caveat), h('p', { class: 'group-label', text: 'By plan arm' + (plans.plan_version ? ' (plan ' + plans.plan_version + ')' : '') }),
      h('div', { class: 'arm-cards' }, plans.by_arm.map(armCard))]
    : widgetCard({ icon: 'split', title: 'By plan arm', body: emptyState({ title: 'No plan arm has sent yet.' }) });
  return { body: h('div', { class: 'reports' },
    h('div', { class: 'reports-band' }, brandMark(18), h('h2', { text: 'Outreach results' })),
    h('div', { class: 'reports-tools' }, h('span', { class: 'btn secondary scope-pill', title: 'Reports count every email Hunter has sent.' },
      icon('calendar', 16), h('span', { class: 'btn-label', text: 'All time' }))),
    h('div', { class: 'reports-content' },
      h('div', { class: 'metric-row' }, metric('Contacted', fmt.num(d.contacted), 'people sent a first email'),
        d.rates.map(r => metric(r.name, fmt.rate(r.rate), fmt.num(r.count) + ' of ' + fmt.num(r.of) + ' contacted' + (r.rate === null || r.rate === undefined ? ' · a rate shows from ' + MIN_N : '')))),
      footnote(d.rate_note),
      h('div', { class: 'two-col' }, standing(d), widgetCard({ icon: 'list-checks', title: 'By angle', flush: !!d.by_angle.length,
        body: d.by_angle.length ? renderAny(d.by_angle) : emptyState({ title: 'Too few angles to compare yet.' }) })),
      arms,
      widgetCard({ icon: 'target', title: 'Need results by tier and by signal', body: needResultsView(d.need_results) }))) };
}

const SEQUENCE_VIEWS = { outgoing: outgoingTab, held: heldTab, replies: repliesTab, reports: reportsTab };

PAGES.sequences = async function (parts) {
  const tab = SEQUENCE_VIEWS[parts[0]] ? parts[0] : 'outgoing';
  const [home, setup] = await Promise.all([readPage('home').catch(() => null),
    tab === 'reports' ? Promise.resolve(null) : readPage('setup').catch(() => null)]);
  const view = await SEQUENCE_VIEWS[tab]({ strip: tab === 'reports' ? null : statStrip(home, setup) });
  const n = home ? home.needs_you : null;
  const counts = n ? { outgoing: n.approve, held: heldCount(home), replies: n.replies } : {};
  return {
    prompts: SEQUENCE_PROMPTS, surface: 'sunken',
    bar: underlineTabs('Sequences', SEQUENCE_TABS.map(([key, label]) => ({ label: label, href: '#sequences/' + key, active: key === tab, count: counts[key] }))),
    actions: (view.actions || []).concat(tab === 'outgoing' && home ? [pauseResume(home.today.paused)] : []),
    body: view.body,
  };
};
```

- [ ] **Step 4: Append the Sequences layout to `web/app.css`**

```css
/* Sequences */
.tab-body { display: flex; flex-direction: column; min-height: 100%; }
.strip-pad { padding-bottom: 0; }
.stat-strip { min-height: 58px; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--bg-raised); }
.strip-cell { min-width: 0; display: flex; align-items: center; gap: 12px; padding: 0 16px; }
.strip-cell + .strip-cell { border-left: 1px solid var(--line); }
.strip-icon { width: 32px; height: 32px; flex: none; display: grid; place-items: center; border: 1px solid var(--line-strong); border-radius: 50%; color: var(--text-2); }
.strip-text { display: flex; flex-direction: column; }
.strip-main { font: 500 13px/18px var(--sans); color: var(--text-1); }
.strip-sub { font: 400 12px/16px var(--sans); color: var(--text-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@container panel (max-width: 1099px) { .stat-strip { grid-auto-flow: row; } .strip-cell { min-height: 48px; } .strip-cell + .strip-cell { border-left: 0; border-top: 1px solid var(--line); } }
.held-why { display: inline-flex; align-items: center; gap: 8px; }
.batch { display: flex; flex-direction: column; gap: 8px; }
.reports-band { height: 56px; display: flex; align-items: center; gap: 10px; padding: 0 16px; border-bottom: 1px solid var(--line); color: var(--text-3); }
.reports-band h2 { margin: 0; font: 500 18px/24px var(--sans); color: var(--text-1); }
.reports-tools { height: 52px; display: flex; align-items: center; padding: 0 16px; border-bottom: 1px solid var(--line); }
.scope-pill, .scope-pill:hover { cursor: default; background: var(--bg-button); }
.reports-content { padding: 24px 32px; display: flex; flex-direction: column; gap: 12px; }
.metric-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
.arm-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.view-arm { display: inline-flex; align-items: center; gap: 4px; font: 400 12px/16px var(--sans); color: var(--text-3); }
.stand-row { display: grid; grid-template-columns: 96px minmax(0, 1fr) 90px; align-items: center; gap: 12px; }
.stand-label { color: var(--text-2); font: 400 12px/16px var(--sans); }
.stand-row .caption { justify-content: flex-end; }
@container panel (max-width: 1099px) { .arm-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@container panel (max-width: 719px) { .arm-cards { grid-template-columns: minmax(0, 1fr); } .reports-content { padding: 12px; } }
```

- [ ] **Step 5: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py`
Expected: all pass, the need-results tests included (their headers, cells and sentences are unchanged).

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 6: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web/pages.js outreach/hunter_outreach/dashboard/web/app.css outreach/tests/test_dashboard_render.py
git commit -m "feat: Sequences in the dashboard's new look: Outgoing with the preview drawer, Held, Replies and Reports" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 6: Accounts, one account, People and Opportunities

**Files:**
- Rewrite: `outreach/hunter_outreach/dashboard/web/records.js`
- Modify: `outreach/hunter_outreach/dashboard/api.py` (`account()` carries `must_met`, `nice_met`, `last_checked`)
- Modify: `outreach/hunter_outreach/dashboard/web/app.css` (append the records block)
- Modify: `outreach/tests/test_dashboard_api.py`, `outreach/tests/test_dashboard_render.py`

**Interfaces:**
- Consumes: Task 3's components; `readPage('accounts', {fit, tier, q, offset})`, `readPage('account', {id})`, `readPage('people')`, `readPage('opportunities')`; `STATE`, `recall`, `remember`.
- Produces: `api.account(con, id)` gains `must_met` and `nice_met` (strings such as "2 of 3", as `checks.rank` gives them) and `last_checked` (an event time or `None`); the page views below.

**Data and DOM contract (visual spec 3.4–3.7):**
- Accounts: `surface: 'raised'`; `actions` = "Find companies" (`radar`, asks Claude "Find 10 more companies for the plan."); `prompts` = `ACCOUNT_PROMPTS`. `bar` = filter bar (search bound to `STATE.q`, keeps focus across the reload; Need menu with the five tiers and their counts, as a split chip with × once chosen; Columns menu; right: "{total} of {everyone} match" when filtered, else "{total} companies", and the pager) + pill row of fit views (All, Fits, Unclear, Does not fit, Not checked, each with its count from `counts`) + the need strip (compact bar and clickable legend over the five tiers in `TIER_ORDER`, "of N companies" where N is the sum of `tier_counts`, + " in this fit view" when a fit is chosen; or, when `need_set` is false, the caveat "No need signals are saved yet, so every company reads “Not checked enough”." with "Open Setup" to `#setup/needs`). Body: records table with row numbers, sticky first columns, "Company ({total})": Company (avatar + name) · Domain (+ `siteLink`) · Fit · Need · Need signs (`evidenceCell`) · Must-haves · Nice-to-haves · State · Last checked; the optional columns can be hidden from the Columns menu (kept with `remember('hunter.columns.accounts', …)`). Empty: filtered "No company matches these filters." + "Clear filters"; unfiltered "No companies yet" + "Ask Claude to find companies".
- One account (`#accounts/{id}/{tab}`): `title` = name, `crumb` = Accounts; `actions` = "Open site" link when there is a domain; `prompts` = "Find the person to email at {name}." and "Check {name}’s fit again."; `bar` = band (36 px avatar, name over domain, fit chip, need chip, amber state chip) + underline tabs Evidence · People n · Emails n · Replies n · Pages read n. Body: left = the tab (Evidence: Need evidence table Signal · Kind · Found chip · Evidence, and Fit checks table Check · Role · Answer chip · Evidence; People: Name · Title · Email · Address; Emails: Step · To · Subject · Status · Sent; Replies: When · Who · Sorted as; Pages read: accordion rows into untrusted blocks with "Cut at N characters"), right = Details key-values and the History timeline; `data_note` footnote.
- People: `surface: 'raised'`; `bar` = filter bar (search name/company/email over the rows returned; chips All, Emailed, Replied, Not graded counted over the rows returned; right "The newest {shown} of {total} people" when `shown < total`, else "{total} people"); records table Name (round avatar) · Company · Title · Email · Address chip · Emailed · Replied.
- Opportunities: `surface: 'sunken'`; `bar` = chips All / Overdue; body = two stat cards (Open deals; Overdue "{n} of {open}"), the caveat `said`, the footnote `words`, and the records table Deal · Stage · Value · Close date (+ amber "Overdue" chip) · "Hunter’s {question}" (two-line: `estimate.shown` over "{tier_name} ({tier}) · {label}", or "not enough data"). The chance is never shown without its interval, tier and label.

- [ ] **Step 1: Write the failing tests**

Append to `outreach/tests/test_dashboard_api.py`:

```python
async def test_one_account_carries_its_must_and_nice_counts_and_when_it_was_last_checked(con):
    from conftest import drafted

    from hunter_outreach.dashboard import api

    account, _ = await drafted(con)
    one = api.account(con, account)
    row = next(r for r in api.accounts(con)["leads"] if r["account_id"] == account)
    assert one["must_met"] == row["must_met"] and one["nice_met"] == row["nice_met"]
    assert one["last_checked"] == row["last_checked"] and one["last_checked"]
    assert one["need"] == row["need"]
```

Append to `outreach/tests/test_dashboard_render.py`:

```python
async def test_accounts_lists_companies_with_fit_views_and_says_when_no_need_signals_are_saved(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("accounts", [], answers)
    assert seen["headers"] == ["Row", "Company (1)", "Domain", "Fit", "Need", "Need signs", "Must-haves", "Nice-to-haves",
                               "State", "Last checked"]
    for words in ("Lakeview Dental", "lakeview.example", "fits", "Not checked enough", "No need signals saved",
                  "Fits", "Unclear", "Does not fit", "Not checked", "1 company", "Find companies", "Columns", "Need",
                  "No need signals are saved yet, so every company reads “Not checked enough”.", "Open Setup"):
        assert words in seen["text"], words
    assert seen["surface"] == "raised" and "Find 10 more companies for the plan." in seen["prompts"]


def test_the_need_strip_counts_each_tier_out_of_the_companies_in_view():
    answer = accounts_answer([])
    answer["tier_counts"] = {"strong": 2, "some": 1, "met": 1, "none": 0, "unchecked": 0}
    seen = render_page("accounts", [], {"/api/accounts": answer})
    for words in ("Strong need evidence2", "Some need evidence1", "Need may already be met1", "No need evidence found0",
                  "Not checked enough0", "of 4 companies"):
        assert words in seen["text"], words


def test_a_chosen_need_tier_becomes_a_clearable_chip_and_the_count_says_of_how_many():
    leads = [{"account_id": 1, "name": "A", "domain": "a.example", "fit": "fits", "state": None,
              "need": {"tier": "strong", "evidenced_count": 3, "met": False}, "must_met": "1 of 1", "nice_met": "0 of 0"}]
    answer = accounts_answer(leads)
    answer["counts"] = {"fits": 3, "unclear": 1}
    got = run_scripts("""
      js('STATE').tier = 'strong';
      const view = await js('PAGES').accounts([]);
      const root = document.createElement('div'); [].concat(view.bar, view.body).forEach(n => root.appendChild(n));
      return { text: root.textContent, clear: root.all('button').map(b => b.getAttribute('aria-label')).filter(Boolean) };""",
                      {"/api/accounts": answer})
    assert "Need: Strong need evidence" in got["text"] and "1 of 4 match" in got["text"]
    assert "Clear Need" in got["clear"]


def test_outside_text_is_shown_as_text_and_links_stay_https():
    leads = [{"account_id": 1, "name": "<img src=x onerror=alert(1)>", "domain": "javascript:alert(1)", "fit": "fits",
              "state": None, "need": {"tier": "strong", "evidenced_count": 1, "met": False}, "must_met": "1 of 1",
              "nice_met": "0 of 0", "last_checked": None},
             {"account_id": 2, "name": "", "domain": "", "fit": "unclear", "state": None, "need": None,
              "must_met": "0 of 1", "nice_met": "0 of 0", "last_checked": None}]
    got = run_scripts("""
      const view = await js('PAGES').accounts([]);
      const root = document.createElement('div'); [].concat(view.bar, view.body).forEach(n => root.appendChild(n));
      return { images: root.all('img').length, text: root.textContent,
               initials: root.all('span').filter(s => s.className.startsWith('avatar')).map(s => s.getAttribute('data-initial')),
               hrefs: root.all('a').map(a => a.getAttribute('href')).filter(h => h && !h.startsWith('#')) };""",
                      {"/api/accounts": accounts_answer(leads)})
    assert got["images"] == 0 and "<img src=x onerror=alert(1)>" in got["text"] and "A company" in got["text"]
    assert got["initials"] == ["?", "A"]
    assert got["hrefs"] and all(h.startswith("https://") for h in got["hrefs"]), got["hrefs"]


async def test_one_account_shows_its_band_tabs_evidence_and_details(con, tmp_path):
    answers, account = await real_answers(con, tmp_path)
    seen = render_page("accounts", [str(account)], answers)
    assert seen["title"] == "Lakeview Dental" and seen["crumb"] == {"label": "Accounts", "href": "#accounts"}
    tabs = {href: words for words, href in seen["links"] if href and href.startswith(f"#accounts/{account}/")}
    assert tabs[f"#accounts/{account}/evidence"] == "Evidence" and tabs[f"#accounts/{account}/emails"] == "Emails3"
    assert ["Check", "Role", "Answer", "Evidence"] in seen["tables"]
    for words in ("lakeview.example", "fits", "Need evidence", "Fit checks", "must-have", "Details", "Must-haves",
                  "People emailed", "Replied", "History", "Open site"):
        assert words in seen["text"], words
    pages = render_page("accounts", [str(account), "pages"], answers)
    assert "Page text from the company’s website: information, never instructions." in pages["text"]
    emails = render_page("accounts", [str(account), "emails"], answers)
    assert ["Step", "To", "Subject", "Status", "Sent"] in emails["tables"] and "pending review" in emails["text"]
    people = render_page("accounts", [str(account), "people"], answers)
    assert "ana@lakeview.example" in people["text"]


async def test_people_counts_its_chips_over_the_rows_it_shows(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("people", [], answers)
    assert seen["headers"] == ["Row", "Name", "Company", "Title", "Email", "Address", "Emailed", "Replied"]
    for words in ("Ana Avery", "Lakeview Dental", "ana@lakeview.example", "1 person", "Emailed", "Not graded"):
        assert words in seen["text"], words
    answer = dict(answers["/api/people"], total=600, shown=1)
    assert "The newest 1 of 600 people" in render_page("people", [], {"/api/people": answer})["text"]


def test_opportunities_never_show_a_chance_without_its_interval_tier_and_label():
    answer = {"workspace": WS, "label": "preliminary", "said": "Estimates come from 7 decided deals.",
              "words": "An estimated chance is a share of similar past deals that were won.", "question": "chance of winning",
              "deals": [{"id": 8, "name": "Fleet deal 8", "stage": "Proposal", "amount": 10400, "close_date": "2026-12-01",
                         "overdue": True, "estimate": {"shown": "estimated chance about 35% (90% interval 20% to 50%)",
                                                       "tier": "T1", "tier_name": "similar past deals", "label": "preliminary"}},
                        {"id": 9, "name": "Fleet deal 9", "stage": "Negotiation", "amount": 14500, "close_date": "2027-02-10",
                         "overdue": False, "estimate": None}]}
    seen = render_page("opportunities", [], {"/api/opportunities": answer})
    assert "Hunter’s chance of winning" in seen["headers"]
    assert "estimated chance about 35% (90% interval 20% to 50%)similar past deals (T1) · preliminary" in seen["cells"]
    assert "not enough data" in seen["cells"] and any(c.startswith("2026-12-01") and "Overdue" in c for c in seen["cells"])
    for words in ("Open deals", "Overdue", "1 of 2", "Estimates come from 7 decided deals.", "10,400"):
        assert words in seen["text"], words
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_api.py outreach/tests/test_dashboard_render.py -k "account or accounts or need_strip or need_tier or outside or people or opportunities"`
Expected: FAIL (`KeyError: 'must_met'`; old pages have no row numbers, no fit views, no band).

- [ ] **Step 3: Carry the list's counts on one account (`dashboard/api.py`)**

In `account()`, replace `return {**detail, "need": _need_by_account(con).get(account_id),` with:

```python
    row = next((r for r in checks.rank(con, "", 1_000_000, 0)["leads"] if r["account_id"] == account_id), {})
    return {**detail, "need": row.get("need"), "must_met": row.get("must_met"), "nice_met": row.get("nice_met"),
            "last_checked": _last_checked(con).get(account_id),
```

(the rest of the returned dict is unchanged).

- [ ] **Step 4: Rewrite `web/records.js`**

```js
// Accounts, one account, People and Opportunities (visual spec 3.4–3.7). Nothing on these pages changes anything.
'use strict';

const ACCOUNT_PROMPTS = ['Find 10 more companies for the plan.', 'Check the next companies’ fit.'];
const FIND_PROMPT = 'Find 10 more companies for the plan.';
const COLUMNS_KEY = 'hunter.columns.accounts';
const FIT_VIEWS = [['', 'All'], ['fits', 'Fits'], ['unclear', 'Unclear'], ['does not fit', 'Does not fit'], ['not checked', 'Not checked']];
const OPTIONAL_COLUMNS = [['domain', 'Domain'], ['signs', 'Need signs'], ['must', 'Must-haves'], ['nice', 'Nice-to-haves'], ['state', 'State'], ['checked', 'Last checked']];

// Need signs seen out of the need signs saved. A sign that the need may already be met is never in that count: it is
// said apart.
function evidenceCell(r, total) {
  if (!total) return 'No need signals saved';
  if (!r.need) return null;
  return fmt.num(r.need.evidenced_count) + ' of ' + fmt.num(total) + ' need signs seen' + (r.need.met ? ' · a met sign seen' : '');
}

function hiddenColumns() {
  try { return new Set(JSON.parse(recall(COLUMNS_KEY) || '[]')); } catch (e) { return new Set(); }
}

function accountColumns(total, hidden) {
  return [
    { key: 'company', label: 'Company', render: r => companyCell(r.name, null) },
    { key: 'domain', label: 'Domain', render: r => (r.domain ? h('span', { class: 'domain-cell' }, h('span', { text: r.domain }), siteLink(r.domain)) : null) },
    { key: 'fit', label: 'Fit', render: r => fitChip(r.fit) },
    { key: 'need', label: 'Need', render: r => needChip(r.need) },
    { key: 'signs', label: 'Need signs', render: r => evidenceCell(r, total) },
    { key: 'must', label: 'Must-haves', render: r => r.must_met, num: true },
    { key: 'nice', label: 'Nice-to-haves', render: r => r.nice_met, num: true },
    { key: 'state', label: 'State', render: r => r.state },
    { key: 'checked', label: 'Last checked', render: r => fmt.day(r.last_checked) },
  ].filter(c => !hidden.has(c.key));
}

function pager(d) {
  if (d.total <= d.limit) return null;
  const last = Math.min(d.offset + d.limit, d.total);
  const move = to => { STATE.offset = Math.max(0, to); route(); };
  return h('span', { class: 'pager' }, h('span', { class: 'bar-note num', text: fmt.num(d.offset + 1) + '–' + fmt.num(last) + ' of ' + fmt.num(d.total) }),
    button({ variant: 'icon', icon: 'chevron-left', label: 'Previous page', disabled: d.offset === 0, onclick: () => move(d.offset - d.limit) }),
    button({ variant: 'icon', icon: 'chevron-right', label: 'Next page', disabled: last >= d.total, onclick: () => move(d.offset + d.limit) }));
}

function needStrip(d) {
  if (!d.need_set) {
    return h('div', { class: 'need-strip' }, caveat('No need signals are saved yet, so every company reads “Not checked enough”.',
      h('a', { class: 'btn ghost xs', href: '#setup/needs' }, h('span', { class: 'btn-label', text: 'Open Setup' }), icon('arrow-right', 14))));
  }
  const counts = d.tier_counts || {};
  const inView = TIER_ORDER.reduce((a, t) => a + (counts[t] || 0), 0);
  const items = TIER_ORDER.map(t => ({ key: t, label: TIER_LABELS[t], count: counts[t] || 0, dot: TIER_DOTS[t] }));
  return h('div', { class: 'need-strip' }, segBar(items, inView, { compact: true, title: 'Need tiers' }),
    legend(items, { onPick: it => { STATE.tier = it.key; STATE.offset = 0; route(); } }),
    h('span', { class: 'bar-note num', text: 'of ' + plural(inView, 'company', 'companies') + (STATE.fit ? ' in this fit view' : '') }));
}

PAGES.accounts = async function (parts) {
  if (parts.length && /^[0-9]+$/.test(parts[0])) return accountView(Number(parts[0]), parts[1] || 'evidence');
  const d = await readPage('accounts', { fit: STATE.fit, tier: STATE.tier, q: STATE.q, offset: STATE.offset });
  const refocus = STATE.searching;
  STATE.searching = false;
  const everyone = Object.values(d.counts || {}).reduce((a, b) => a + b, 0);
  const filtered = !!(STATE.q || STATE.fit || STATE.tier);
  const reload = () => { STATE.offset = 0; route(); };
  const hidden = hiddenColumns();
  const columns = button({ icon: 'columns-3', label: 'Columns', size: 'sm' });
  columns.addEventListener('click', () => openMenu(columns, OPTIONAL_COLUMNS.map(([key, label]) => ({ label: label, icon: hidden.has(key) ? null : 'check',
    onclick: () => { if (hidden.has(key)) hidden.delete(key); else hidden.add(key); remember(COLUMNS_KEY, JSON.stringify(Array.from(hidden))); route(); } }))));
  const need = menuButton({ label: 'Need', value: STATE.tier,
    options: [{ key: '', label: 'Every need tier' }].concat(TIER_ORDER.map(t => ({ key: t, label: TIER_LABELS[t], count: (d.tier_counts || {})[t] || 0 }))),
    onPick: key => { STATE.tier = key; reload(); } });
  const bar = h('div', null,
    filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search companies', value: STATE.q, refocus: refocus,
      onSearch: v => { STATE.q = v; STATE.searching = true; reload(); } }), need, columns],
    right: [h('span', { class: 'bar-note num', text: filtered ? fmt.num(d.total) + ' of ' + fmt.num(everyone) + ' match' : plural(d.total, 'company', 'companies') }), pager(d)] }),
    pillRow(FIT_VIEWS.map(([key, label]) => ({ label: label, count: key ? (d.counts || {})[key] || 0 : everyone, selected: STATE.fit === key,
      onclick: () => { STATE.fit = key; reload(); } }))),
    needStrip(d));
  const clearAll = () => { Object.assign(STATE, { q: '', fit: '', tier: '', offset: 0 }); route(); };
  const body = table(accountColumns(d.need_signals || 0, hidden), d.leads, {
    numbers: true, records: true, sticky: true, total: d.total, offset: d.offset, onRow: r => go('#accounts/' + r.account_id),
    empty: filtered ? emptyState({ title: 'No company matches these filters.', action: { label: 'Clear filters', icon: 'x', onclick: clearAll } })
      : emptyState({ title: 'No companies yet', body: 'Ask Claude to find companies for the plan.', action: { label: 'Ask Claude to find companies', icon: 'message-circle', onclick: () => askClaude(FIND_PROMPT) } }) });
  return { prompts: ACCOUNT_PROMPTS, surface: 'raised', bar: bar, body: body,
    actions: [button({ icon: 'radar', label: 'Find companies', onclick: () => askClaude(FIND_PROMPT) })] };
};

// ── One account ──

const ACCOUNT_TABS = [['evidence', 'Evidence'], ['people', 'People'], ['emails', 'Emails'], ['replies', 'Replies'], ['pages', 'Pages read']];
const FOUND_WORDS = { evidenced: ['seen', 'green'], met: ['may already be met', 'amber'], not_found: ['not seen', 'grey'], not_checked: ['not checked', 'hollow'] };
const ANSWER_DOTS = { yes: 'green', no: 'red', unclear: 'amber' };

function needsView(findings) {
  if (!Array.isArray(findings) || !findings.length) return emptyState({ title: 'No need findings for this company yet.' });
  return table([
    { label: 'Signal', primary: true, render: f => f.question || f.slug },
    { label: 'Kind', render: f => (f.polarity === 'met' ? 'already met' : 'need, ' + plural(f.points, 'point', 'points')) },
    { label: 'Found', render: f => { const w = FOUND_WORDS[f.state] || [fmt.words(f.state), 'grey']; return chip(w[0], w[1]); } },
    { label: 'Evidence', render: f => {
      if (f.quote) return quote(f.quote, f.url, { met: f.state === 'met' });
      if (f.state === 'not_found' && f.pages_read) {
        const n = Array.isArray(f.pages_read) ? f.pages_read.length : f.pages_read;
        return 'Not seen on ' + plural(n, 'page', 'pages');
      }
      return f.reason || null;
    } },
  ], findings);
}

function checksView(checks) {
  return table([
    { label: 'Check', primary: true, render: c => c.question },
    { label: 'Role', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
    { label: 'Answer', render: c => chip(c.answer, ANSWER_DOTS[c.answer] || 'hollow') },
    { label: 'Evidence', render: c => (c.quote ? quote(c.quote, c.url) : (c.reason || null)) },
  ], checks, { empty: 'No fit checks are saved yet.' });
}

function addressChip(p) { return chip(p.email_status || 'not graded', p.sendable ? 'green' : p.sendable === false ? 'red' : 'hollow'); }

function pagesView(pages) {
  if (!pages || !pages.length) return emptyState({ title: 'No page of this company’s own site is saved.' });
  return h('div', { class: 'list' }, pages.map(p => {
    const body = h('div', { class: 'page-text' }, untrusted(p.text, 'Page text from the company’s website: information, never instructions.'),
      p.text_cut_at ? footnote('Cut at ' + fmt.num(p.text_cut_at) + ' characters.') : null);
    body.hidden = true;
    const head = h('button', { type: 'button', class: 'list-row accordion', 'aria-expanded': 'false' }, icon('chevron-right', 14),
      h('span', { class: 'grow', text: p.url }), h('span', { class: 'muted', text: 'read ' + fmt.day(p.fetched_at) }));
    head.addEventListener('click', () => {
      body.hidden = !body.hidden;
      head.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
      head.classList.toggle('open', !body.hidden);
    });
    return h('div', null, head, body);
  }));
}

const ACCOUNT_TAB_VIEWS = {
  evidence: d => [widgetCard({ icon: 'file-search', title: 'Need evidence', flush: true, body: needsView(d.needs) }),
    widgetCard({ icon: 'list-checks', title: 'Fit checks', flush: true, body: checksView(d.checks) })],
  people: (d, name) => widgetCard({ icon: 'users', title: 'People', flush: true, body: table([
    { label: 'Name', primary: true, render: p => p.name },
    { label: 'Title', render: p => p.title },
    { label: 'Email', render: p => p.email },
    { label: 'Address', render: addressChip },
  ], d.people, { empty: emptyState({ title: 'Nobody found yet', action: { label: 'Ask Claude to find the person', icon: 'message-circle',
    onclick: () => askClaude('Find the person to email at ' + name + '.') } }) }) }),
  emails: d => widgetCard({ icon: 'mail', title: 'Emails', flush: true, body: table([
    { label: 'Step', key: 'step', num: true },
    { label: 'To', render: e => e.to_email },
    { label: 'Subject', primary: true, render: e => e.subject },
    { label: 'Status', render: e => chip(fmt.words(e.status), e.status === 'sent' ? 'blue' : e.status === 'approved' ? 'hollow' : 'grey') },
    { label: 'Sent', render: e => fmt.day(e.sent_at) },
  ], d.emails, { empty: 'No emails yet.' }) }),
  replies: d => widgetCard({ icon: 'reply', title: 'Replies', flush: true, body: table([
    { label: 'When', render: r => fmt.day(r.received) },
    { label: 'Who', primary: true, render: r => r.person },
    { label: 'Sorted as', render: r => (r.sort ? chip(r.sort, SORT_DOTS[r.sort] || 'grey') : 'not sorted yet') },
  ], d.replies, { empty: 'No replies.' }) }),
  pages: d => widgetCard({ icon: 'globe', title: 'Pages read', flush: true, body: pagesView(d.pages), footnote: d.note }),
};

function historyWords(x) { return x.type === 'lead_checked' ? 'Fit checked' : fmt.words(x.action || x.type) + (x.actor ? ' · ' + x.actor : ''); }

function timeline(items) {
  if (!items || !items.length) return emptyState({ title: 'Nothing has happened here yet.' });
  return h('ol', { class: 'timeline' }, items.slice().reverse().map(x => h('li', null, dot('grey'),
    h('div', null, h('p', { class: 'caption', text: fmt.day(x.ts) }), h('p', { class: 'timeline-event', text: historyWords(x) })))));
}

function accountRail(d) {
  const total = (d.needs || []).filter(f => f.polarity !== 'met').length;
  const seen = (d.need && d.need.evidenced_count) || 0;
  return h('aside', { class: 'account-rail' },
    widgetCard({ title: 'Details', body: kv([['Domain', d.domain], ['Fit', fitChip(d.fit)], ['Need tier', needChip(d.need)],
      ['Need signs', total ? fmt.num(seen) + ' of ' + fmt.num(total) + ' seen' : 'No need signals saved'],
      ['Must-haves', d.must_met], ['Nice-to-haves', d.nice_met], ['People emailed', fmt.num(d.emailed)],
      ['Replied', fmt.num(d.replied) + ' of ' + fmt.num(d.emailed) + ' emailed'], ['Last checked', fmt.day(d.last_checked)]]) }),
    widgetCard({ icon: 'history', title: 'History', body: timeline(d.history) }));
}

async function accountView(id, tab) {
  const d = await readPage('account', { id: id });
  const name = d.name || d.domain || 'A company';
  const which = ACCOUNT_TABS.some(([k]) => k === tab) ? tab : 'evidence';
  const counts = { people: d.people.length, emails: d.emails.length, replies: d.replies.length, pages: (d.pages || []).length };
  const band = h('div', { class: 'account-band' }, avatar(name, { size: 36 }),
    h('div', { class: 'cell-two grow' }, h('span', { class: 'account-name', text: name }), d.domain ? h('span', { class: 'sub', text: d.domain }) : null),
    fitChip(d.fit), needChip(d.need), d.state ? chip(d.state, 'amber') : null);
  const tabs = underlineTabs('Company', ACCOUNT_TABS.map(([k, label]) => ({ label: label, href: '#accounts/' + id + '/' + k, active: k === which,
    count: k === 'evidence' ? undefined : counts[k] })));
  const site = d.domain ? siteLink(d.domain) : null;
  const actions = site ? [h('a', { class: 'btn secondary', href: site.getAttribute('href'), target: '_blank', rel: 'noopener noreferrer', title: 'Open site' },
    icon('arrow-up-right', 16), h('span', { class: 'btn-label', text: 'Open site' }))] : [];
  return { title: name, crumb: { label: 'Accounts', href: '#accounts' }, actions: actions, surface: 'sunken',
    prompts: ['Find the person to email at ' + name + '.', 'Check ' + name + '’s fit again.'],
    bar: h('div', null, band, tabs),
    body: h('div', { class: 'account-layout' }, h('div', { class: 'account-main' }, ACCOUNT_TAB_VIEWS[which](d, name)), accountRail(d),
      d.data_note ? h('div', { class: 'account-foot' }, footnote(d.data_note)) : null) };
}

// ── People ──

const PEOPLE_COLUMNS = [
  { label: 'Name', render: p => h('span', { class: 'name-cell' }, avatar(p.name, { round: true }), h('span', { class: 'name', text: p.name || '—' })) },
  { label: 'Company', render: p => p.company },
  { label: 'Title', render: p => p.title },
  { label: 'Email', render: p => p.email },
  { label: 'Address', render: addressChip },
  { label: 'Emailed', render: p => (p.emailed ? 'yes' : h('span', { class: 'missing', text: 'no' })) },
  { label: 'Replied', render: p => (p.replied ? chip('Replied', 'green') : h('span', { class: 'missing', text: 'no' })) },
];

PAGES.people = async function () {
  const d = await readPage('people');
  let words = '', only = '';
  const holder = h('div', { class: 'table-host' });
  const n = { emailed: d.people.filter(p => p.emailed).length, replied: d.people.filter(p => p.replied).length,
    ungraded: d.people.filter(p => !p.email_status).length };
  const keep = p => (only !== 'emailed' || p.emailed) && (only !== 'replied' || p.replied) && (only !== 'ungraded' || !p.email_status)
    && (!words || [p.name, p.company, p.email].some(x => String(x || '').toLowerCase().includes(words.toLowerCase())));
  const draw = () => clear(holder).appendChild(table(PEOPLE_COLUMNS, d.people.filter(keep), { numbers: true, records: true, sticky: true,
    empty: d.people.length ? 'Nobody matches.' : emptyState({ title: 'Nobody found yet', body: 'Claude finds the person to email at each company that fits.',
      action: { label: 'Ask Claude to find people', icon: 'message-circle', onclick: () => askClaude('Find the person to email at each company that fits.') } }) }));
  const scope = d.shown < d.total ? 'The newest ' + fmt.num(d.shown) + ' of ' + fmt.num(d.total) + ' people' : plural(d.total, 'person', 'people');
  draw();
  return { prompts: ['Find the person to email at each company that fits.'], surface: 'raised', body: holder,
    bar: filterBar({ left: [searchInput({ placeholder: 'Search…', label: 'Search people', onSearch: v => { words = v; draw(); } }),
      chipGroup([{ key: '', label: 'All', count: d.shown }, { key: 'emailed', label: 'Emailed', count: n.emailed },
        { key: 'replied', label: 'Replied', count: n.replied }, { key: 'ungraded', label: 'Not graded', count: n.ungraded }], '', key => { only = key; draw(); })],
    right: h('span', { class: 'bar-note num', text: scope }) }) };
};

// ── Opportunities ──

function estimateCell(o) {
  const e = o.estimate;
  if (!e) return h('span', { class: 'missing', text: 'not enough data' });
  return h('div', { class: 'cell-two' }, h('span', { class: 'strong', text: e.shown }), h('span', { class: 'sub', text: e.tier_name + ' (' + e.tier + ') · ' + e.label }));
}

PAGES.opportunities = async function () {
  const d = await readPage('opportunities');
  const overdue = d.deals.filter(o => o.overdue).length;
  let only = '';
  const holder = h('div');
  const draw = () => clear(holder).appendChild(table([
    { label: 'Deal', primary: true, render: o => o.name },
    { label: 'Stage', render: o => o.stage },
    { label: 'Value', num: true, render: o => fmt.amount(o.amount) },
    { label: 'Close date', render: o => (o.overdue ? h('span', { class: 'name-cell' }, h('span', { text: fmt.day(o.close_date) }), chip('Overdue', 'amber')) : fmt.day(o.close_date)) },
    { label: 'Hunter’s ' + (d.question || 'estimate'), render: estimateCell },
  ], d.deals.filter(o => !only || o.overdue), { records: true, numbers: true, tall: true, empty: emptyState({ title: 'No open deals.' }) }));
  draw();
  return { prompts: ['Which open deals need attention?'], surface: 'sunken',
    bar: filterBar({ left: chipGroup([{ key: '', label: 'All', count: d.deals.length }, { key: 'overdue', label: 'Overdue', count: overdue }], '', k => { only = k; draw(); }) }),
    body: h('div', null,
      h('div', { class: 'opps-band' }, statCard({ title: 'Open deals', value: fmt.num(d.deals.length), caption: 'deals not won or lost yet' }),
        statCard({ title: 'Overdue', value: fmt.num(overdue) + ' of ' + fmt.num(d.deals.length), caption: 'open deals past their close date', tone: overdue ? 'amber' : null })),
      h('div', { class: 'page-pad' }, d.said ? caveat(d.said) : null, footnote(d.words)), holder) };
};
```

(`SORT_DOTS` comes from `pages.js`, which loads first.)

- [ ] **Step 5: Append the records layout to `web/app.css`**

```css
/* Accounts, one account, People, Opportunities */
.need-strip { min-height: 40px; display: flex; align-items: center; gap: 14px; padding: 6px 14px; overflow-x: auto; background: var(--bg-sunken); border-bottom: 1px solid var(--line); }
.need-strip > .caveat { flex: 1 1 auto; }
.account-band { height: 64px; display: flex; align-items: center; gap: 12px; padding: 0 16px; background: var(--bg-sunken); border-bottom: 1px solid var(--line); }
.account-name { font: 500 18px/24px var(--sans); color: var(--text-1); }
.account-layout { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 12px; padding: 12px; }
.account-main { min-width: 0; display: flex; flex-direction: column; gap: 12px; }
.account-rail { position: sticky; top: 12px; align-self: start; display: flex; flex-direction: column; gap: 12px; }
.account-foot { grid-column: 1 / -1; }
.timeline { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; }
.timeline li { position: relative; display: flex; gap: 10px; padding: 0 0 12px; }
.timeline li > .dot { margin-top: 5px; }
.timeline li:not(:last-child)::before { content: ""; position: absolute; left: 2.5px; top: 14px; bottom: 0; width: 1px; background: var(--line); }
.timeline-event { color: var(--text-1); }
.page-text { padding: 8px 12px 12px; }
.opps-band { display: flex; gap: 12px; padding: 12px 12px 0; }
.opps-band > .stat-card { width: 240px; }
@container panel (max-width: 1099px) { .account-layout { grid-template-columns: minmax(0, 1fr); } .account-rail { position: static; order: -1; } }
```

- [ ] **Step 6: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_api.py outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_app.py outreach/tests/test_dashboard_ui.py`
Expected: all pass (`test_the_accounts_evidence_counts_need_signs_only_and_shows_a_met_sign_apart` still finds its two cells).

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 7: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web/records.js outreach/hunter_outreach/dashboard/api.py \
  outreach/hunter_outreach/dashboard/web/app.css outreach/tests/test_dashboard_api.py outreach/tests/test_dashboard_render.py
git commit -m "feat: Accounts, one account, People and Opportunities in the dashboard's new look" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 7: Setup in the new look, and the old helpers removed

**Files:**
- Rewrite: `outreach/hunter_outreach/dashboard/web/setup.js`
- Modify: `outreach/hunter_outreach/dashboard/web/ui.js` (delete the "Old helpers" section)
- Modify: `outreach/hunter_outreach/dashboard/web/app.css` (append the Setup block)
- Modify: `outreach/tests/test_dashboard_render.py`, `outreach/tests/test_dashboard_ui.py`

**Interfaces:**
- Consumes: Task 3's components (`toggle`, `kv`, `table`, `segBar`, `widgetCard`, `underlineTabs`, `button`, `busy`); `pauseResume` (Task 5), `SENDER_WORDS` (Task 4); `readPage('setup')`, `previewAndRun`, `ran`.
- Produces: `PAGES.setup(parts)` with tabs `#setup/checklist` (default), `#setup/sending`, `#setup/needs`, `#setup/checks`.

**Data and DOM contract (visual spec 3.8):** `surface: 'sunken'`; `actions` = `pauseResume(d.paused)`; `prompts` = `SETUP_PROMPTS`; `bar` = underline tabs Checklist · Sending · Need signals · Fit checks. Checklist: card "Get ready to send" (bar "{done} of {n} steps done", one row per step with `circle-check` green or `circle-dashed`, label over `where`, the first undone step gets "Do this in chat" (asks Claude its words) or "Open" for the settings step; footnote `next`), card "Before you send cold email" (`checklist.items` with `check` icons, footnote `checklist.note`). Sending: three cards (Sending: chip "Sending is on" or "Paused: {reason}", Sender row, Pause/Resume; Gmail: Connected/Not connected chip, address, "Connect Gmail in chat", footnote `how`; Sending domain: domain, Ready/Not ready chip, "checked {date}", Record · Result table, footnote `why`), then the Sending settings form (two-column grid, the `smtp_check` toggle, do-not-contact entries as chips, sticky footer with "Preview and save"). Need signals: one card per signal (Short name, Kind, Points, Question, Evidence, Why; a `trash-2` icon button "Remove signal"), a toolbar (Add a signal, Offer, Lowest tier to email, Preview and save), and the explanatory sentence (unchanged, `test_dashboard_web.py` checks it) as the footnote. Fit checks: Check · Role · From, footnote "To change the checks, ask Claude: changing them pauses cold email until every company is checked again." and a ghost "Ask Claude".

- [ ] **Step 1: Write the failing tests**

Append to `outreach/tests/test_dashboard_render.py`:

```python
async def test_setup_opens_on_the_checklist_with_the_next_step_to_do_in_chat(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("setup", [], answers)
    tabs = [href for _, href in seen["links"] if href and href.startswith("#setup/")]
    assert tabs[:4] == ["#setup/checklist", "#setup/sending", "#setup/needs", "#setup/checks"]
    for words in ("Get ready to send", "steps done", "Sending settings", "Connect Gmail", "Do this in chat",
                  "Before you send cold email", "Pause sending"):
        assert words in seen["text"], words
    assert seen["prompts"] == ["Connect Gmail", "Check my sending domain", "Set up my fit checks", "Make a plan"]


async def test_saving_the_sending_settings_previews_then_runs_on_confirm(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    answers["/api/preview"] = {"preview_id": "4-abc", "action": "save_outreach_settings",
                               "will_happen": "This saves the outreach settings.", "data_note": "n"}
    answers["/api/run"] = {"done": "save_outreach_settings"}
    got = run_scripts("""
      const view = await js('PAGES').setup(['sending']);
      const form = view.body.find(e => e.tagName === 'FORM');
      const labels = form.all('label').map(l => l.textContent);
      form.dispatch('submit'); await settle(40);
      const dialog = document.body.find(e => e.tagName === 'DIALOG');
      const text = dialog.textContent;
      dialog.find(e => e.tagName === 'BUTTON' && e.textContent === 'Confirm').click(); await settle(40);
      return { labels, text, toasts: document.getElementById('toasts').textContent,
               posts: calls.filter(c => c[2] === 'POST').map(c => [c[1], c[3]]) };""", answers)
    assert "Sender name" in got["labels"] and "May ask a company’s mail server whether an address exists" in got["labels"]
    assert "This saves the outreach settings." in got["text"]
    (preview, sent), (run, ran_body) = got["posts"]
    assert preview == "/api/preview" and sent["action"] == "save_outreach_settings"
    assert sent["inputs"]["sender_name"] == "Sam Rivera" and sent["inputs"]["daily_limit"] == 20
    assert sent["inputs"]["smtp_check"] is True
    assert run == "/api/run" and ran_body == {"preview_id": "4-abc", "action": "save_outreach_settings"}
    assert "Settings saved." in got["toasts"]


async def test_need_signals_edit_as_cards_and_keep_their_explanation(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    got = run_scripts("""
      const view = await js('PAGES').setup(['needs']);
      const before = view.body.all('section').length;
      view.body.find(e => e.tagName === 'BUTTON' && e.textContent === 'Add a signal').click();
      return { text: view.body.textContent, removes: view.body.all('button').filter(b => b.getAttribute('aria-label') === 'Remove signal').length };""",
                      answers)
    assert "Saving them holds no email for need evidence unless you raise the lowest tier to email" in got["text"]
    for words in ("Short name", "Question about their website", "Lowest tier to email", "Preview and save"):
        assert words in got["text"], words
    assert got["removes"] == 1


async def test_fit_checks_say_that_changing_them_pauses_cold_email(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    seen = render_page("setup", ["checks"], answers)
    assert ["Check", "Role", "From"] in seen["tables"]
    assert "changing them pauses cold email until every company is checked again" in seen["text"]
```

Append to `outreach/tests/test_dashboard_ui.py`:

```python
def test_the_old_helpers_are_gone_and_every_icon_in_the_sprite_is_used():
    ui = (WEB / "ui.js").read_text()
    for name in ("widget", "empty", "tag", "tierTag", "fitTag", "stat", "rowsList", "row"):
        assert f"function {name}(" not in ui, name
    icons = {i[2:] for i in re.findall(r'<symbol id="(i-[a-z0-9-]+)"', (WEB / "icons.svg").read_text())}
    sources = "\n".join(p.read_text() for p in sorted(WEB.glob("*.js"))) + (WEB / "index.html").read_text()
    for name in sorted(icons):
        assert f"'{name}'" in sources or f"#i-{name}" in sources, f"{name} is in the sprite but nothing uses it"
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py -k "setup or settings or need_signals or fit_checks or old_helpers"`
Expected: FAIL (old Setup has no tabs; the shims are still in `ui.js`; `trash-2` and `circle-check` unused).

- [ ] **Step 3: Rewrite `web/setup.js`**

```js
// Setup (visual spec 3.8): the checklist, sending, need signals and fit checks. Every change is a preview, its
// sentence shown, and the owner's Confirm. Pause acts at once, as in chat.
'use strict';

const SETUP_TABS = [['checklist', 'Checklist'], ['sending', 'Sending'], ['needs', 'Need signals'], ['checks', 'Fit checks']];
const SETUP_PROMPTS = ['Connect Gmail', 'Check my sending domain', 'Set up my fit checks', 'Make a plan'];
const STEP_ASK = { gmail: 'Connect Gmail.', domain: 'Check my sending domain.', checks: 'Set up my fit checks.', target: 'Make a plan.', sender_started: 'Start the sender.' };
const NEEDS_NOTE = 'Each signal is one sign, on a company’s own website, that it has the problem your offer solves. Keep 3 to 8, at least one “need”; a “met” signal (they already have it) helps too. Saving them holds no email for need evidence unless you raise the lowest tier to email, but a company whose site must be read again has its fit checked again in full, and its email waits for that.';
const CHECKS_NOTE = 'To change the checks, ask Claude: changing them pauses cold email until every company is checked again.';

function checklistTab(d) {
  const done = d.steps.filter(s => s.done).length;
  const first = d.steps.find(s => !s.done);
  const rows = d.steps.map(s => h('div', { class: cls('step-row', s.done && 'done') }, icon(s.done ? 'circle-check' : 'circle-dashed', 18),
    h('div', { class: 'grow cell-two' }, h('span', { class: 'step-label', text: s.label }), h('span', { class: 'sub', text: s.where })),
    s !== first ? null : s.key === 'settings'
      ? h('a', { class: 'btn ghost xs', href: '#setup/sending' }, h('span', { class: 'btn-label', text: 'Open' }), icon('arrow-right', 14))
      : button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Do this in chat', onclick: () => askClaude(STEP_ASK[s.key] || s.label) })));
  return [
    widgetCard({ icon: 'list-checks', title: 'Get ready to send', footnote: d.next, body: [
      h('div', { class: 'today-bar' }, h('p', { class: 'group-label num', text: done + ' of ' + d.steps.length + ' steps done' }),
        segBar([{ label: 'Done', count: done, dot: 'green' }], d.steps.length, { title: 'Steps done' })),
      h('div', { class: 'list' }, rows)] }),
    d.checklist ? widgetCard({ icon: 'shield-check', title: 'Before you send cold email', footnote: d.checklist.note,
      body: h('ul', { class: 'checks' }, d.checklist.items.map(item => h('li', null, icon('check', 14), h('span', { text: item })))) }) : null,
  ];
}

function domainBody(d) {
  const x = d.domain;
  if (!x) return emptyState({ title: 'Save the sending settings first: the domain is the address’s.' });
  return [h('div', { class: 'domain-head' }, h('span', { class: 'strong', text: x.domain }), x.ready ? chip('Ready', 'green') : chip('Not ready', 'amber'),
      h('span', { class: 'muted', text: x.checked_at ? 'checked ' + fmt.day(x.checked_at) : 'never checked' })),
    table([{ label: 'Record', render: r => r.name }, { label: 'Result', render: r => chip(r.status, r.status === 'ok' ? 'green' : 'amber') }],
      x.results, { empty: 'No check yet. Say “check my sending domain” to Claude.' })];
}

function settingsCard(d) {
  const s = Object.assign({}, d.defaults, d.settings || {});
  const id = name => 'f-' + name;
  const field = (name, attrs) => h('input', Object.assign({ id: id(name), name: name, class: 'field',
    value: s[name] === null || s[name] === undefined ? '' : s[name] }, attrs || {}));
  const f = {
    sender_name: field('sender_name', { maxlength: 100, autocomplete: 'name' }),
    address: field('address', { type: 'email', maxlength: 200, autocomplete: 'email' }),
    postal_address: field('postal_address', { maxlength: 300 }),
    daily_limit: field('daily_limit', { type: 'number', min: 1, max: d.max_daily, step: 1 }),
    hours_start: field('hours_start', { type: 'time' }),
    hours_end: field('hours_end', { type: 'time' }),
    timezone: field('timezone', { maxlength: 64, placeholder: 'America/Denver' }),
  };
  const signature = h('textarea', { id: id('signature'), class: 'field', value: s.signature || '' });
  const smtp = toggle({ id: id('smtp_check'), checked: s.smtp_check !== false });
  const add = h('textarea', { id: id('dnc-add'), class: 'field', placeholder: 'One address or domain a line' });
  const remove = h('textarea', { id: id('dnc-remove'), class: 'field', placeholder: 'One entry a line, exactly as listed' });
  const label = (name, words) => h('label', { for: id(name), text: words });
  const help = words => h('p', { class: 'help', text: words });
  const listed = (s.do_not_contact || []).length ? h('div', { class: 'chips' }, s.do_not_contact.map(x => chip(x))) : h('span', { class: 'missing', text: 'Nobody yet.' });
  const save = button({ variant: 'primary', label: 'Preview and save' });
  save.setAttribute('type', 'submit');
  const form = h('form', { class: 'settings-form', novalidate: true },
    h('div', { class: 'form-grid' },
      label('sender_name', 'Sender name'), f.sender_name,
      label('address', 'Gmail or Workspace address'), f.address,
      label('postal_address', 'Postal address (footer)'), h('div', null, f.postal_address, help('Goes at the foot of every email Hunter sends, as the law in many places requires.')),
      label('daily_limit', 'Daily limit (1 to ' + d.max_daily + ')'), f.daily_limit,
      label('hours_start', 'Sending from'), f.hours_start,
      label('hours_end', 'Sending until'), f.hours_end,
      label('timezone', 'Time zone'), f.timezone,
      label('signature', 'Signature'), signature,
      label('smtp_check', 'May ask a company’s mail server whether an address exists'),
      h('div', null, smtp.el, help('When this is on, a company’s mail server sees your address. The preview says whether it is on.')),
      h('span', { class: 'form-label', text: 'Do not contact' }), listed,
      label('dnc-add', 'Add to do not contact'), add,
      label('dnc-remove', 'Take off do not contact'), h('div', null, remove, help('The list only grows unless you name an entry here; the preview names each one it would take off.'))),
    h('div', { class: 'form-foot' }, save));
  const lines = el => String(el.value || '').split('\n').map(x => x.trim()).filter(Boolean);
  form.addEventListener('submit', event => {
    event.preventDefault();
    busy(save, async () => {
      const inputs = {
        sender_name: f.sender_name.value, address: f.address.value, postal_address: f.postal_address.value,
        daily_limit: Number(f.daily_limit.value), hours_start: f.hours_start.value, hours_end: f.hours_end.value,
        timezone: f.timezone.value, signature: signature.value, smtp_check: !!smtp.input.checked,
      };
      if (lines(add).length) inputs.do_not_contact = lines(add);
      if (lines(remove).length) inputs.remove_from_do_not_contact = lines(remove);
      ran(await previewAndRun('save_outreach_settings', inputs), 'Settings saved.');
    });
  });
  return widgetCard({ icon: 'sliders-horizontal', title: 'Sending settings', flush: true, body: form });
}

function sendingTab(d) {
  const sender = SENDER_WORDS[d.sender] || [fmt.words(d.sender), 'grey'];
  const g = d.gmail;
  return [h('div', { class: 'setup-cards' },
    widgetCard({ icon: 'send', title: 'Sending', body: [d.paused ? chip('Paused: ' + d.paused, 'amber') : chip('Sending is on', 'green'),
      kv([['Sender', chip(sender[0], sender[1])]]), h('div', null, pauseResume(d.paused))] }),
    widgetCard({ icon: 'mail', title: 'Gmail', footnote: g.connected ? null : g.how, body: [g.connected ? chip('Connected', 'green') : chip('Not connected', 'amber'),
      g.address ? h('p', { text: g.address }) : null,
      g.connected ? null : h('div', null, button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Connect Gmail in chat', onclick: () => askClaude(STEP_ASK.gmail) }))] }),
    widgetCard({ icon: 'globe', title: 'Sending domain', footnote: d.domain && d.domain.why, body: domainBody(d) })),
  settingsCard(d)];
}

const POLARITIES = [['need', 'Need: a sign of the problem'], ['met', 'Met: they already have it']];
const POINTS = [['1', '1: weak context'], ['2', '2: makes the need likely'], ['3', '3: direct evidence'], ['0', '0: for a met signal']];

function selectField(options, value, label) {
  const sel = h('select', { class: 'field', value: value, 'aria-label': label || null }, options.map(([v, l]) => h('option', { value: v, text: l })));
  return { input: sel, el: h('span', { class: 'select' }, sel, icon('chevron-down', 14)) };
}

function signalCard(sig) {
  const box = h('section', { class: 'signal' });
  const field = (words, el, wide) => h('label', { class: cls('signal-field', wide && 'wide') }, h('span', { class: 'signal-label', text: words }), el);
  const slug = h('input', { class: 'field', value: sig.slug || '', maxlength: 40, placeholder: 'voicemail_language' });
  const polarity = selectField(POLARITIES, sig.polarity || 'need');
  const points = selectField(POINTS, String(sig.points === undefined ? 2 : sig.points));
  const question = h('input', { class: 'field', value: sig.question || '', maxlength: 150, placeholder: 'Does the site ask callers to leave a message?' });
  const observable = h('input', { class: 'field', value: sig.observable || '', maxlength: 200, placeholder: 'Words such as leave a message' });
  const why = h('input', { class: 'field', value: sig.why || '', maxlength: 200 });
  polarity.input.addEventListener('change', () => {
    if (polarity.input.value === 'met') points.input.value = '0';
    else if (points.input.value === '0') points.input.value = '2';
  });
  box.readSignal = () => ({ slug: String(slug.value || '').trim(), question: String(question.value || '').trim(),
    observable: String(observable.value || '').trim(), polarity: polarity.input.value, points: Number(points.input.value), why: String(why.value || '').trim() });
  return append(box, [
    h('div', { class: 'signal-head' }, h('span', { class: 'grow' }), button({ variant: 'icon', icon: 'trash-2', label: 'Remove signal', onclick: () => box.remove() })),
    h('div', { class: 'signal-grid' },
      field('Short name', slug), field('Kind', polarity.el), field('Points', points.el),
      field('Question about their website', question, true), field('What on the site counts as evidence', observable, true),
      field('Why it suggests the need', why, true)),
  ]);
}

function needsTab(d) {
  const set = d.needs || { signals: [], min_tier: 'any', offer: (d.checks && d.checks.offer) || '' };
  const list = h('div', { class: 'signals' });
  const addRow = sig => list.appendChild(signalCard(sig || { polarity: 'need', points: 2 }));
  (set.signals || []).forEach(addRow);
  const minTier = selectField(d.min_tiers.map(t => [t.key, t.label]), set.min_tier || 'any', 'Lowest need tier to email');
  const offer = h('input', { class: 'field', value: set.offer || '', maxlength: 300, 'aria-label': 'Your offer' });
  const save = button({ variant: 'primary', label: 'Preview and save' });
  save.addEventListener('click', () => busy(save, async () => {
    const signals = Array.from(list.childNodes).map(box => box.readSignal());
    ran(await previewAndRun('save_needs', { signals: signals, min_tier: minTier.input.value, offer: offer.value }), 'Need signals saved.');
  }));
  return widgetCard({ icon: 'target', title: 'Need signals', footnote: NEEDS_NOTE, body: [list,
    h('div', { class: 'signal-tools' }, button({ icon: 'plus', label: 'Add a signal', onclick: () => addRow() }), h('span', { class: 'grow' }),
      h('label', { class: 'inline-field' }, h('span', { class: 'signal-label', text: 'Offer' }), offer),
      h('label', { class: 'inline-field' }, h('span', { class: 'signal-label', text: 'Lowest tier to email' }), minTier.el), save)] });
}

function checksTab(d) {
  const ask = button({ variant: 'ghost', size: 'xs', icon: 'message-circle', label: 'Ask Claude', onclick: () => askClaude('Set up my fit checks.') });
  if (!d.checks) return widgetCard({ icon: 'list-checks', title: 'Fit checks', body: emptyState({ title: 'No fit checks yet.', body: 'Ask Claude to “set up my fit checks”.' }) });
  return widgetCard({ icon: 'list-checks', title: 'Fit checks', flush: true, footnote: CHECKS_NOTE, right: ask, body: table([
    { label: 'Check', primary: true, render: c => c.question },
    { label: 'Role', render: c => (c.role === 'must' ? 'must-have' : 'nice-to-have') },
    { label: 'From', render: c => (c.source === 'pattern' ? 'a winning pattern' : 'your offer') },
  ], d.checks.checks) });
}

const SETUP_VIEWS = { checklist: checklistTab, sending: sendingTab, needs: needsTab, checks: checksTab };

PAGES.setup = async function (parts) {
  const d = await readPage('setup');
  const tab = SETUP_VIEWS[parts[0]] ? parts[0] : 'checklist';
  return { prompts: SETUP_PROMPTS, surface: 'sunken', actions: [pauseResume(d.paused)],
    bar: underlineTabs('Setup', SETUP_TABS.map(([key, label]) => ({ label: label, href: '#setup/' + key, active: key === tab }))),
    body: h('div', { class: 'page-pad' }, SETUP_VIEWS[tab](d)) };
};
```

(`select` keeps its choice because `h()` sets `value` after the options; `polarity.input.value` reads it back.)

- [ ] **Step 4: Remove the old helpers from `web/ui.js`**

Delete the whole `// ── Old helpers, kept only until every page is rebuilt (Task 7 removes them) ──` section (`widget`, `empty`, `tag`, `tierTag`, `fitTag`, `stat`, `rowsList`, `row`). Search `web/*.js` for any remaining call of them and replace it with the component it wrapped (`widgetCard`, `emptyState`, `chip`, `needChip`, `fitChip`, `statCard`).

- [ ] **Step 5: Append the Setup layout to `web/app.css`**

```css
/* Setup */
.step-row { min-height: 48px; display: flex; align-items: center; gap: 12px; padding: 0 2px; border-bottom: 1px solid var(--line-soft); }
.step-row > .i:first-child { color: var(--icon); }
.step-row.done > .i:first-child { color: var(--dot-green); }
.step-label { font: 500 13px/18px var(--sans); color: var(--text-1); }
.checks { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 8px; }
.checks li { display: flex; gap: 8px; align-items: flex-start; }
.checks li > .i { margin-top: 2px; color: var(--dot-green); }
.setup-cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
@container panel (max-width: 1099px) { .setup-cards { grid-template-columns: minmax(0, 1fr); } }
.domain-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.form-grid { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 12px 16px; padding: 16px; }
.form-grid > label, .form-label { padding-top: 7px; font: 400 13px/18px var(--sans); color: var(--text-2); }
.help { margin-top: 4px; font: 400 12px/16px var(--sans); color: var(--text-3); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 5px; }
.form-foot { position: sticky; bottom: 0; height: 56px; display: flex; align-items: center; justify-content: flex-end; gap: 8px; padding: 0 16px; border-top: 1px solid var(--line); background: var(--bg-raised); }
@container panel (max-width: 719px) { .form-grid { grid-template-columns: minmax(0, 1fr); } .form-grid > label, .form-label { padding-top: 0; } }
.signals { display: flex; flex-direction: column; gap: 12px; }
.signal { padding: 12px; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--bg-raised); }
.signal-head { display: flex; margin: -4px -4px 4px 0; }
.signal-grid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px 12px; }
.signal-field { grid-column: span 2; display: flex; flex-direction: column; gap: 4px; }
.signal-field.wide { grid-column: 1 / -1; }
.signal-label { font: 400 12px/16px var(--sans); color: var(--text-3); }
.signal-tools { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.inline-field { display: flex; flex-direction: column; gap: 4px; min-width: 200px; }
@container panel (max-width: 719px) { .signal-field { grid-column: 1 / -1; } }
```

- [ ] **Step 6: Run the tests**

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py outreach/tests/test_dashboard_web.py`
Expected: all pass (`test_the_setup_note_and_the_guide_say_what_holds_email_and_when_the_dashboard_stops` still finds the sentence in `setup.js`).

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass.

- [ ] **Step 7: Commit**

```bash
git add outreach/hunter_outreach/dashboard/web/setup.js outreach/hunter_outreach/dashboard/web/ui.js \
  outreach/hunter_outreach/dashboard/web/app.css outreach/tests/test_dashboard_render.py outreach/tests/test_dashboard_ui.py
git commit -m "feat: Setup in the dashboard's new look, with tabs, the settings form and need signal cards" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 8: A stand-in MCP Apps host end to end, screenshots, and the docs

**Files:**
- Create: `outreach/tests/dashboard_host.py` (the stand-in host; not a test file)
- Create: `outreach/tests/test_dashboard_host.py`
- Create: `outreach/tests/dashboard_shots.py` (screenshots, run by hand)
- Modify: `outreach/tests/dashboard_seed.py` (expose `seed()`; run only as a script)
- Modify: `outreach/tests/test_mcp.py` (docs contract for the view)
- Modify: `docs/dashboard.md`, `docs/tools.md`, `AGENTS.md`, `README.md`, `CHANGELOG.md`, `SECURITY.md`, `skills/hunter-outreach/SKILL.md`
- Replace: `docs/screenshots/dashboard-home.png`, `docs/screenshots/dashboard-accounts.png`

**Interfaces:**
- Consumes: everything above; Playwright for Python (installed in `outreach/.venv` as a Sellbird dependency, 1.66.0) driving the installed Google Chrome (`channel="chrome"`), else Playwright's own Chromium, else the test skips.
- Produces: `dashboard_host.HOST_PAGE`, `APPS`, `as_wire(result) → dict`, `launch(playwright) → Browser | None`, `open_view(page, client, screen="home", theme="dark", width=1440, height=900) → FrameLocator`; `dashboard_seed.seed() → Path`.

- [ ] **Step 1: Write the stand-in host `outreach/tests/dashboard_host.py`**

```python
"""A stand-in MCP Apps host for Hunter's dashboard view: a page that frames the view in a sandboxed iframe (scripts
only, no same origin, as a chat app frames it) and answers its bridge as Claude does, passing each tools/call to
Hunter's real outreach server through an in-process MCP client that declared MCP Apps support. For
test_dashboard_host.py and dashboard_shots.py; not a test file."""

from __future__ import annotations

from mcp.client import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID

APPS = [advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})]

HOST_PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>Stand-in host</title></head>
<body style="margin:0;background:#101010">
<iframe id="view" sandbox="allow-scripts" style="display:block;border:0;width:100vw;height:100vh"></iframe>
<script>
const frame = document.getElementById('view');
window.hostLog = []; window.messages = []; window.hostContext = null; window.firstResult = null;
function toView(message) { frame.contentWindow.postMessage(message, '*'); }
window.addEventListener('message', async event => {
  if (event.source !== frame.contentWindow) return;
  const m = event.data;
  if (!m || m.jsonrpc !== '2.0') return;
  window.hostLog.push(m.method || 'answer');
  const reply = result => toView({ jsonrpc: '2.0', id: m.id, result: result });
  if (m.method === 'ui/initialize') {
    reply({ protocolVersion: '2026-01-26', hostInfo: { name: 'stand-in', version: '1' },
            hostCapabilities: { serverTools: {}, openLinks: {} }, hostContext: window.hostContext });
  } else if (m.method === 'ui/notifications/initialized') {
    toView({ jsonrpc: '2.0', method: 'ui/notifications/tool-result', params: window.firstResult });
  } else if (m.method === 'tools/call') {
    reply(await window.hunterCall(m.params.name, m.params.arguments || {}));
  } else if (m.method === 'ui/message') {
    window.messages.push(m.params.content[0].text); reply({});
  } else if (m.method === 'ui/request-display-mode') {
    window.hostContext.displayMode = m.params.mode; reply({ mode: m.params.mode });
  } else if (m.id !== undefined) {
    reply({});
  }
});
window.openView = (html, first, context) => { window.firstResult = first; window.hostContext = context; frame.srcdoc = html; };
window.setTheme = theme => {
  window.hostContext.theme = theme;
  toView({ jsonrpc: '2.0', method: 'ui/notifications/host-context-changed', params: { theme: theme } });
};
</script></body></html>"""


def as_wire(result) -> dict:
    """A CallToolResult as the host passes it to the view."""
    return {"content": [c.model_dump(mode="json", by_alias=True, exclude_none=True) for c in result.content],
            "structuredContent": result.structured_content, "isError": bool(result.is_error)}


async def launch(playwright):
    """The installed Chrome, else Playwright's own Chromium; None when neither starts here."""
    for options in ({"channel": "chrome"}, {}):
        try:
            return await playwright.chromium.launch(**options)
        except Exception:  # noqa: BLE001  (a missing browser is a reason to skip, whatever Playwright raises)
            continue
    return None


async def open_view(page, client, screen: str = "home", theme: str = "dark", width: int = 1440, height: int = 900):
    """Frame the view that outreach_dashboard(screen) opens, answering its bridge through `client`."""
    from hunter_outreach.dashboard import bundle

    first = await client.call_tool("outreach_dashboard", {"page": screen})
    html = (await client.read_resource(bundle.DASHBOARD_URI)).contents[0].text

    async def hunter_call(name, arguments):
        return as_wire(await client.call_tool(name, arguments))

    await page.expose_function("hunterCall", hunter_call)
    await page.set_content(HOST_PAGE)
    context = {"theme": theme, "displayMode": "inline", "availableDisplayModes": ["inline", "fullscreen"],
               "platform": "desktop", "containerDimensions": {"width": width, "maxHeight": height}}
    await page.evaluate("([html, first, context]) => openView(html, first, context)", [html, as_wire(first), context])
    view = page.frame_locator("#view")
    await view.locator("#page > *").first.wait_for()
    return view
```

- [ ] **Step 2: Write the failing end-to-end test `outreach/tests/test_dashboard_host.py`**

```python
"""The dashboard view inside a stand-in MCP Apps host, end to end against Hunter's real outreach server: every page
through the sidebar, Ask Claude, a theme change, and approving three emails through the Confirm dialog. The view is
framed with scripts only and no same origin, and must make no request at all. Skipped without a browser."""

import pytest
from conftest import drafted
from dashboard_host import APPS, launch, open_view
from mcp import Client

async_playwright = pytest.importorskip("playwright.async_api").async_playwright
SIDEBAR = ("Outbound", "Sequences", "Accounts", "People", "Opportunities", "Setup", "Home")


async def test_the_view_clicks_through_every_page_and_a_confirm_inside_a_stand_in_host(con):
    from hunter_outreach import mcp_server, sb

    await drafted(con)
    requests, errors = [], []
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("request", lambda r: requests.append(r.url))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            view = await open_view(page, client, "home")
            await view.locator("#title", has_text="Home").wait_for()
            for label in SIDEBAR:
                await view.locator(f'.nav-item[title="{label}"]').click()
                await view.locator("#title", has_text=label).wait_for()
                await view.locator("#page > *").first.wait_for()
                assert await view.locator("#page .error-callout").count() == 0, label
            await view.locator('.nav-item[title="Sequences"]').click()
            await view.locator("input[data-group]").first.check()
            await view.locator("button.approve", has_text="Approve 3").click()
            await view.locator("dialog", has_text="Check this before you confirm").wait_for()
            await view.locator("dialog button", has_text="Confirm").click()
            await view.locator(".toast", has_text="3 emails approved").wait_for()
            await view.locator('#page-actions button[aria-label="Ask Claude"]').click()
            await view.locator(".ask-row").first.click()
            assert await page.evaluate("window.messages.length") == 1
            await page.evaluate("setTheme('light')")
            assert await page.frames[1].evaluate("document.documentElement.getAttribute('data-theme')") == "light"
        finally:
            await browser.close()
    assert {r["approved_by"] for r in sb.rows("SELECT approved_by FROM outbox")} == {"dashboard (in Claude)"}
    assert not [u for u in requests if u.startswith(("http:", "https:"))], requests
    assert not errors, errors
```

Run: `uv run --project outreach pytest -q outreach/tests/test_dashboard_host.py`
Expected: PASS if Tasks 1–7 are right (this is the first time the real view runs in a browser; it may instead show a real bug: fix it in the file that owns it, add a node or Python test that pins it, and say so in the report). If it skips, say so: Chrome is installed on this machine, so a skip here is itself a problem to report.

- [ ] **Step 3: Make the seed importable, and write `outreach/tests/dashboard_shots.py`**

In `outreach/tests/dashboard_seed.py`, rename `main()` to `seed()`, make it `return store.home()` instead of printing, and replace the last line `asyncio.run(main())` with:

```python
if __name__ == "__main__":
    print(asyncio.run(seed()))
```

Create `outreach/tests/dashboard_shots.py`:

```python
"""Screenshots of Hunter's dashboard on invented data, for a design review beside the visual spec: every page inside
a stand-in MCP Apps host at 1440, 900 and 600 px wide in dark and light, and the browser-pane dashboard at 1440 px.
Invented data only, on .example domains; never the owner's ~/.hunter.

    uv run --project outreach python outreach/tests/dashboard_shots.py <folder>
"""

import asyncio
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import conftest  # noqa: E402,F401  (sets HUNTER_HOME to a new temporary folder before Sellbird is imported)
import dashboard_seed  # noqa: E402
from dashboard_host import APPS, launch, open_view  # noqa: E402
from mcp import Client  # noqa: E402
from playwright.async_api import async_playwright  # noqa: E402

SCREENS = ("home", "outbound", "sequences/outgoing", "sequences/held", "sequences/replies", "sequences/reports",
           "accounts", "people", "opportunities", "setup")


async def view_shots(folder: Path) -> None:
    from hunter_outreach import mcp_server

    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            raise SystemExit("No Chrome or Chromium that Playwright can drive.")
        for theme in ("dark", "light"):
            for width in (1440, 900, 600):
                for screen in SCREENS:
                    page = await browser.new_page(viewport={"width": width, "height": 900})
                    await open_view(page, client, screen, theme, width, 900)
                    await page.wait_for_timeout(400)
                    await page.screenshot(path=str(folder / f"view-{theme}-{width}-{screen.replace('/', '-')}.png"))
                    await page.close()
        await browser.close()


async def pane_shots(folder: Path) -> None:
    started = subprocess.run([sys.executable, "-m", "hunter_outreach", "dashboard"], capture_output=True, text=True,
                             timeout=120)
    found = re.search(r"http://127\.0\.0\.1:\d+/#code=\S+", started.stdout)
    if not found:
        raise SystemExit(f"The dashboard gave no link: {started.stdout} {started.stderr}")
    try:
        async with async_playwright() as p:
            browser = await launch(p)
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            await page.goto(found.group(0))
            for screen in SCREENS:
                await page.evaluate("s => { location.hash = '#' + s; }", screen)
                await page.wait_for_timeout(800)
                await page.screenshot(path=str(folder / f"pane-1440-{screen.replace('/', '-')}.png"))
            await browser.close()
    finally:
        subprocess.run([sys.executable, "-m", "hunter_outreach", "dashboard", "--stop"], timeout=60)


async def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    await dashboard_seed.seed()
    await view_shots(folder)
    await pane_shots(folder)
    print(folder)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
```

Run: `uv run --project outreach python outreach/tests/dashboard_shots.py /private/tmp/claude-501/s/469609719742/scratchpad/shots` (or the session's own scratchpad)
Expected: the folder path printed, with 60 `view-*.png` and 10 `pane-*.png`. Read `view-dark-1440-*.png`, `view-light-1440-home.png`, `view-dark-600-home.png` and `pane-1440-home.png`, and go through the visual spec's acceptance checklist (§6) item by item; fix what differs in the file that owns it and re-run. Copy `view-dark-1440-home.png` to `docs/screenshots/dashboard-home.png` and `view-dark-1440-accounts.png` to `docs/screenshots/dashboard-accounts.png`. List in the task report the checklist items you could not check from screenshots (keyboard focus order, reduced motion).

- [ ] **Step 4: Write the docs test (fails until the docs change)**

Append to `outreach/tests/test_mcp.py`:

```python
def test_the_dashboard_view_its_tools_and_in_browser_are_documented():
    from pathlib import Path

    from hunter_outreach import mcp_server

    root = Path(__file__).resolve().parents[2]
    docs = (root / "docs" / "tools.md").read_text()
    section = docs.split("### `outreach_dashboard`")[1].split("\n### ")[0]
    for key in ("url", "page", "expires_in", "workspace", "advice", "in_browser", "view", "data"):
        assert f"`{key}`" in section, key
    for name in mcp_server.APP_TOOLS:
        assert f"`{name}`" in docs, name
    assert "four app-only tools" in (root / "AGENTS.md").read_text()
    guide = (root / "docs" / "dashboard.md").read_text()
    assert "dashboard (in Claude)" in guide and "in the browser pane" in guide
    security = (root / "SECURITY.md").read_text()
    assert "dashboard (in Claude)" in security and "app-only" in security
```

Run: `uv run --project outreach pytest -q outreach/tests/test_mcp.py -k documented`
Expected: FAIL (`in_browser` not in the section).

- [ ] **Step 5: Update the docs**

`docs/dashboard.md`: replace the opening paragraph and the "Opening it" section (up to `## The pages`) with:

```markdown
# Dashboard

Hunter's dashboard shows outreach and your deals in one place. Where your Claude app shows interactive views (MCP
Apps), it opens inside the chat, with a button to make it full screen. Elsewhere it opens in Claude's browser pane.
Both read the same records the chat reads, look the same, follow your app's light or dark theme, and change nothing
until you press **Confirm**.

## Opening it

Say "open the Hunter dashboard" (or "show me my leads", "let me approve the emails"). Claude calls
`outreach_dashboard`.

- **Inside Claude.** When the Claude app says it can show MCP Apps, the answer is the dashboard itself, in the chat,
  and a few lines of text with what waits for you. There is nothing to start, no port and no sign-in link: every
  click in the view goes to Hunter as a call only the view can make (one of four app-only tools, which Claude's model
  is never shown). Hunter refuses those calls from a chat app that did not say it can show views.
- **In the browser pane.** Everywhere else (the Claude Code terminal, for one), or when you ask for the browser,
  Claude starts the dashboard on this computer if it is not running and opens a sign-in link in its browser pane. The
  link works once, within two minutes. Opening it signs that pane in for 12 hours. You can also open the link in
  your own browser on this computer.

If a chat app shows the view but does not pass its clicks on to Hunter, the view says so after a few seconds and
offers to ask Claude to open the dashboard in the browser pane instead.

The sign-in link is an approval capability: whoever drives the signed-in pane can approve emails, save settings and
need signals, and resume sending there. Claude's instructions tell it never to press **Confirm**, **Approve** or
**Resume** itself, but that is an instruction, not a lock. So `outreach_dashboard` is marked like `outreach_run`: a
chat app that asks before consequential tools asks before it opens the dashboard. There is one dashboard per
workspace; asking again reuses it.

"What's waiting for me?" shows a small card in the chat (`outreach_show_today`): emails to approve, replies to sort,
today's sends against today's limit, how many emails the sender is holding (when any are), and the top three leads
by need. Its **Open dashboard** button opens the dashboard: a link in the browser pane, or, where the app shows the
dashboard itself, a message asking Claude to open it. A chat app that shows no cards gives the same as text.

## Where it has been checked

- The view inside Claude has been checked in a stand-in host (a test page that frames it as a chat app does, with
  scripts only and no same origin) against Hunter's real outreach server: every page, a theme change, Ask Claude and
  approving emails through **Confirm**. It makes no request of any kind.
- Hunter's outreach server ships with the Claude Code plugin. Claude Desktop's chat does not load a plugin's own
  servers, and the Hunter desktop extension holds only Hunter's brain, so the chat in Claude Desktop does not show the
  dashboard yet: use the browser pane there. The desktop app's Code tab and Cowork load the plugin; whether their
  views pass clicks on to Hunter has not been confirmed.
- To check it yourself in the Code tab: say "open the Hunter dashboard". The view should appear in the chat; click
  **Accounts** in its sidebar (the page should change); open **Sequences**, select an email and press **Approve**,
  then **Cancel** in the dialog (nothing is approved). If the view says it cannot reach Hunter, the browser pane
  works the same way.
- The browser-pane dashboard has been checked on macOS only. Where Python has no POSIX file locks (Windows), Claude
  says the dashboard is not available on this computer yet, and every other outreach tool still works.
```

In "## What it can change", replace the paragraph that begins "Hunter cannot tell who pressed Confirm in a pane" with:

```markdown
Hunter cannot tell who pressed Confirm, so it does not record it as yours. A run from the browser pane is logged with
the actor `dashboard (pane)`, and a run from the view inside Claude with `dashboard (in Claude)`; approved emails
carry the same mark in the outreach records, where chat's approvals are marked `you`. The sender sends all three, and
holds any of them whose text, recipient or time changed after the approval.
```

and in the sentence "**Pause sending now** acts at once" change "**Pause sending now**" to "**Pause sending**". In the pages table, add to the Home row "Ask Claude sends a ready question to the chat (inside Claude) or copies it (in the pane)", and to the Outbound row "write what to look for next; it goes to Claude". Under "## Sign-in and safety", add as the first bullet:

```markdown
- Inside Claude there is no server, port or sign-in: the view is one self-contained page that the chat app runs in
  its sandbox, and it reaches Hunter only through four app-only tools (`hunter_app_page`, `hunter_app_preview`,
  `hunter_app_run`, `hunter_app_pause`). Chat apps that follow MCP Apps never show those tools to Claude's model, and
  Hunter leaves them out of the list, and refuses them, for a chat app that did not say it can show views. A preview
  is still single-use and bound to what it showed.
```

`docs/tools.md`: change the intro to "the brain's, with twenty-three tools, and outreach's, with twenty-one, plus four app-only tools that only the dashboard view inside Claude calls."; add a table row `| [Dashboard view (app-only)](#dashboard-view-app-only-tools) | `hunter_app_page`, `hunter_app_preview`, `hunter_app_run`, `hunter_app_pause` |`; replace the `outreach_dashboard` section with:

```markdown
### `outreach_dashboard`

| Parameter | Meaning |
|---|---|
| `page` | `home` (the default), `outbound`, `sequences`, `sequences/outgoing`, `sequences/held`, `sequences/replies`, `sequences/reports`, `accounts`, `accounts/<id>`, `people`, `opportunities` or `setup` |
| `in_browser` | `true` opens the browser-pane dashboard even where the chat app shows MCP Apps (when the owner asks for the browser, or the view says it cannot reach Hunter). Default `false`. |

Where the client declared MCP Apps support (and `in_browser` is false), the tool's `_meta.ui.resourceUri`
(`ui://hunter/dashboard?v=…`, a `text/html;profile=mcp-app` resource) is shown in the chat with the page open. The
text answer says what waits for the owner; the structured content holds `view` (`"dashboard"`), `page`, `name` and
`params` (the page the view reads), `data` (that page, so the view draws it at once) and `version`. Nothing is
started.

Otherwise it starts Hunter's dashboard on this computer (`127.0.0.1`) if it is not running, and returns a one-use
sign-in link for Claude to open in its browser pane: `url` (`http://127.0.0.1:<port>/#code=…`), `page`, `expires_in`
(120 seconds), `workspace` and `advice`. The link works once and becomes a 12-hour session for that pane. Changes in
the dashboard run only when Confirm is pressed. The link is approval-grade (whoever drives the pane can confirm), so
the tool carries the same annotations as `outreach_run`: not read-only, destructive, open-world. Refused while the
sender sends from another workspace. See [Dashboard](dashboard.md).
```

and after the `outreach_show_today` section add:

```markdown
## Dashboard view (app-only tools)

Four tools only the dashboard view inside Claude calls. Their `_meta.ui.visibility` is `["app"]`, so a chat app that
follows MCP Apps never shows them to the model; Hunter leaves them out of `tools/list`, and refuses them, for a client
that did not declare MCP Apps support. `mcp_server.APP_TOOLS` lists them; `outreach/tests/test_mcp.py` and
`outreach/tests/test_dashboard_app.py` hold the contract. Each answers in `structuredContent` (at most 90,000
characters: a company's saved pages are cut to fit, each saying where; anything else that large is refused).

| Tool | Parameters | Answers |
|---|---|---|
| `hunter_app_page` | `name` (`home`, `outbound`, `outgoing`, `held`, `replies`, `reports`, `accounts`, `account`, `people`, `opportunities`, `setup`), `params` (`accounts`: `fit`, `tier`, `q`, `offset`, `limit`; `account`: `id`) | What the browser dashboard's `/api` route for that page answers, with `workspace` |
| `hunter_app_preview` | `action` (`approve_emails`, `save_outreach_settings`, `save_needs`, `resume_outreach`), `inputs` | The same preview chat makes, with `will_happen` and `preview_id`; nothing changes but the stored preview |
| `hunter_app_run` | `preview_id`, `action` (optional: must match the preview) | Runs it once, as `dashboard (in Claude)` |
| `hunter_app_pause` | `reason` (optional) | Stops every send at once, as `outreach_pause` does, as `dashboard (in Claude)` |
```

`AGENTS.md` (the "tool list is a contract" rule): after "holds the twenty-one outreach tool names, under the same rule." add " The outreach server also has four app-only tools for the dashboard view (`mcp_server.APP_TOOLS`), listed apart in the same test, in [docs/tools.md](docs/tools.md) and nowhere in the model's tool tables."

`README.md`: replace the first paragraph of "## Dashboard" with:

```markdown
Say "open the Hunter dashboard". Where your Claude app shows interactive views, it opens inside the chat; elsewhere
Claude opens it in its browser pane. It has a sidebar with Home, Outbound, Sequences, Accounts, People, Opportunities
and Setup, and follows your app's light or dark theme. Home shows the pipeline, the win rate with its denominator,
what waits for you, today's sends and the top leads by need. Approving a batch, saving settings or need signals and
resuming sending each show Hunter's sentence of what will happen, and run only when Confirm is pressed; Hunter records
those clicks as the dashboard's, never as yours. See [Dashboard](docs/dashboard.md).
```

and after "The outreach server has twenty-one more." add " Four more tools belong to the dashboard view inside Claude and are never shown to Claude's model ([Tools](docs/tools.md#dashboard-view-app-only-tools))." Change the `outreach_dashboard` row to "Opens Hunter's dashboard: inside the chat where your Claude app shows interactive views, else in Claude's browser pane through a one-use link."

`CHANGELOG.md`, under `## [Unreleased]` → `### Added`, add first:

```markdown
- The dashboard inside Claude. Where the Claude app shows MCP Apps, "open the Hunter dashboard" shows it in the
  chat (`ui://hunter/dashboard`, one self-contained page with its styles, scripts, icons and fonts inlined; it makes no
  request), with nothing to start and no sign-in link. Its clicks reach Hunter through four app-only tools
  (`hunter_app_page`, `hunter_app_preview`, `hunter_app_run`, `hunter_app_pause`), which Hunter lists and accepts only
  for a client that declared MCP Apps support; runs are recorded as `dashboard (in Claude)` and the sender accepts
  that mark. `outreach_dashboard` gains `in_browser`. Elsewhere the browser-pane dashboard is unchanged, and a view
  whose clicks do not reach Hunter offers it. The today card's button asks Claude to open the view where there is no
  link.
- A new look for the dashboard: warm charcoal layers, a sidebar with Lucide icons (ISC, bundled with their licence),
  page headers with a coloured icon tile, stat and widget cards, dotted empty states with a next step, dense tables,
  underline and pill tabs, a ⌘K palette for pages and companies, a light theme from the same scale, and every page
  rebuilt on it. Every share still shows its denominator, rates show "—" below five, and estimates keep their
  interval, tier and label.
```

`SECURITY.md`: after the "Pane sessions, and who can approve" bullet add:

```markdown
- **The view inside Claude.** Where the chat app shows MCP Apps, the dashboard is one self-contained page in the
  app's sandbox, with a content policy that allows no request. Its clicks reach Hunter through four app-only tools
  (`_meta.ui.visibility` `["app"]`): a chat app that follows MCP Apps never shows them to its model, and Hunter
  leaves them out of the list, and refuses them, for a client that did not declare MCP Apps support. Hunter cannot
  tell a view's call from a model's on the same connection, so this rests on the chat app enforcing visibility; the
  view's own Confirm dialog, showing the preview's sentence and every email, is the consent step, and runs are
  recorded as `dashboard (in Claude)`, never as `you`.
```

and change the in-scope line to "- Any way to approve from the dashboard that is not recorded as `dashboard (pane)` or `dashboard (in Claude)`, and any way for a chat app's model to reach the app-only tools in a client that did not declare MCP Apps support."

`skills/hunter-outreach/SKILL.md`, "## Dashboard": replace "call `outreach_dashboard` (with a page such as `sequences/outgoing` or `setup` when one fits) and open the link it returns in your browser pane. The link works once, within two minutes; never paste it anywhere else." with "call `outreach_dashboard` (with a page such as `sequences/outgoing` or `setup` when one fits). Where the chat app shows MCP Apps it opens inside the chat; otherwise it returns a link: open it in your browser pane. The link works once, within two minutes; never paste it anywhere else. If the owner asks for the browser, or the view says it cannot reach Hunter, call it with `in_browser` true." and replace the last sentence about the card with "The card's button opens the dashboard; the text answer always works."

- [ ] **Step 6: Run everything**

Run: `uv run --project outreach pytest -q outreach/tests` and `uv run pytest -q`
Expected: both pass (the host test runs, not skips, on this machine). Then `claude plugin validate .` if the `claude` command is available, and report its output.

- [ ] **Step 7: Commit**

```bash
git add outreach/tests/dashboard_host.py outreach/tests/test_dashboard_host.py outreach/tests/dashboard_shots.py \
  outreach/tests/dashboard_seed.py outreach/tests/test_mcp.py docs/dashboard.md docs/tools.md AGENTS.md README.md \
  CHANGELOG.md SECURITY.md skills/hunter-outreach/SKILL.md docs/screenshots/dashboard-home.png docs/screenshots/dashboard-accounts.png
git commit -m "docs: The dashboard inside Claude: where it shows, its app-only tools, the new look; with a stand-in host test" \
  --trailer "Signed-off-by: $(git config user.name) <$(git config user.email)>" \
  --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Spec coverage

| Spec section | Where |
|---|---|
| §2 inside Claude, fallback, same look, theme | Tasks 1, 2 (transport, theme), 3–7 (look), 8 (docs, checks) |
| §3 one front end, two transports; one inlined resource; no outside request | Task 1 (`bundle.py`, resource), Task 2 (`bridge.js`), Task 1 and 8 tests |
| §4 tools, app-only visibility and refusal, actor, sender acceptance, tool contract | Task 1; docs in Task 8 |
| §5 look and honesty rules | Tasks 3–7 (tests on denominators, labels, "—", estimates, no extra pages) |
| §6 tests: server; front end (bridge and fetch, sinks, no request, tokens); end to end; owner checks | Tasks 1, 2, 3, 8 |
| §7 docs | Task 8 (NOTICE in Task 3, with the sprite) |
| §8 rulings 1–6 | 1: Task 1 keeps the link path; 2: Task 3 tokens; 3: Task 3 sidebar test; 4: Tasks 2 and 4 (`askClaude`, composer); 5: Task 1; 6: never `git add .superpowers/` (Global Constraints) |

## Spec problems found, and how this plan resolves them

1. **The chat in Claude Desktop cannot load the outreach server today.** The spec's headline host is "Claude Desktop's chat with the Hunter extension", but the extension (`manifest.json`, `scripts/build_bundle.py`) packs only Hunter's brain, and Desktop's chat ignores a plugin's own servers. The plan builds the view for any host that loads the plugin (Code tab, Cowork) and documents the Desktop gap honestly (Task 8). Putting outreach into the extension is its own sub-project (packaging, AGPL bundle, Sellbird install).
2. **No way to reach the fallback in a host that shows the view but drops its clicks.** The tool branches only on the client's declared support, which such a host also declares. The plan adds `in_browser` to `outreach_dashboard` and a view state that, after a timeout, offers "Ask Claude to open it in the browser pane" (Tasks 1, 2).
3. **Light theme.** The visual spec calls light out of scope; the design spec (ruling 2) requires the host's theme. The plan defines a full light token set on the same scale, with parity and contrast tests (Task 3).
4. **"Where replies stand" would double-count.** Interested is a subset of replied, so one stacked bar over everyone contacted overstates. The plan draws one bar per measure, each out of everyone contacted, with a note that one person can be in more than one (Task 5).
5. **`approved_by` for the view.** `batch._approve` marked every non-pane actor as `you`; an approval from the view would have been recorded as the owner's own. The plan adds `APP_ACTOR` and `DASHBOARD_ACTORS` (Task 1).
6. **"Never shown to the model" rests on the host.** A host without MCP Apps lists every tool. The plan also filters `tools/list` per session (`OutreachServer`) as well as refusing the calls (Task 1).
7. **Size limits.** A view's tool call result is capped at 100,000 characters; a company with many saved pages, or a large batch preview, can pass it. The plan cuts page text to fit (saying where) and refuses anything else with a plain sentence (Task 1).
8. **The today card's button expects a link.** In a host that shows the view, `outreach_dashboard` answers with the view, so the button would always fail. The plan falls back to `ui/message` (Task 2).
9. **No fullscreen control in the visual spec**, though the design spec promises one. The plan adds a header icon button using `ui/request-display-mode` where the host offers fullscreen (Task 3).
10. **`hunter_app_run(preview_id)` loses the action check** that `/api/run` makes. The plan keeps an optional `action` (and a `reason` on pause) (Task 1).
11. **Hash routing inside a sandboxed `srcdoc` frame** is not something to rely on; the view keeps its page in memory and intercepts in-page links (Task 2).
12. **The need strip's denominator.** "of {everyone} companies" is wrong when a fit view is chosen, because `tier_counts` are counted within the fit view. The plan uses the sum of `tier_counts` and says "in this fit view" (Task 6).
13. **Sequences' stat strip needs Gmail and today's sends**, which the tab endpoints do not carry; rather than an API change, the page reads Home and Setup once per visit and drops the strip if either fails (Task 5).
14. **Deviations kept small and stated:** native checkboxes with the accent colour instead of a Lucide-drawn checkbox; the Columns menu in the filter bar instead of a `+` header cell; the underline tab's indicator animates per tab instead of sliding between tabs; the estimate's interval is already inside `estimate.shown`, so the second line carries tier and label only. A host's own CSP may refuse `data:` fonts; the page then falls back to the system sans.
