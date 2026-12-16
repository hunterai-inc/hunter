"""A stand-in MCP Apps host for Hunter's dashboard view: a page that frames the view in a sandboxed iframe (scripts
only, no same origin, as a chat app frames it) and answers its bridge as Claude does, passing each tools/call to
Hunter's real outreach server through an in-process MCP client that declared MCP Apps support. For
test_dashboard_host.py and dashboard_shots.py; not a test file."""

from __future__ import annotations

import base64

from mcp.client import advertise
from mcp.server.apps import APP_MIME_TYPE, EXTENSION_ID

APPS = [advertise(EXTENSION_ID, {"mimeTypes": [APP_MIME_TYPE]})]

HOST_PAGE = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>Stand-in host</title></head>
<body style="margin:0;background:#101010">
<iframe id="view" sandbox="allow-scripts" style="display:block;border:0;width:100vw;height:100vh"></iframe>
<!-- Inline, the frame takes the height the view reports (ui/notifications/size-changed), as a chat app sizes it;
     full screen, it fills the window. -->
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
    window.hostContext.displayMode = m.params.mode;
    window.hostContext.containerDimensions = m.params.mode === 'fullscreen'
      ? { width: innerWidth, height: innerHeight } : { width: innerWidth, maxHeight: innerHeight };
    frame.style.height = m.params.mode === 'fullscreen' ? '100vh' : frame.style.height;
    reply({ mode: m.params.mode });
    toView({ jsonrpc: '2.0', method: 'ui/notifications/host-context-changed',
             params: { displayMode: m.params.mode, containerDimensions: window.hostContext.containerDimensions } });
  } else if (m.method === 'ui/notifications/size-changed') {
    if (window.hostContext.displayMode !== 'fullscreen') frame.style.height = m.params.height + 'px';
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
        except Exception:  # noqa: BLE001, S112  (a missing browser is a reason to skip, whatever Playwright raises)
            continue
    return None


async def open_view(page, client, screen: str = "home", theme: str = "dark", width: int = 1440, height: int = 900,
                    display: str = "inline"):
    """Frame the view that outreach_dashboard(screen) opens, answering its bridge through `client`: inline in a chat
    (at most `height` tall), or full screen (`display="fullscreen"`, `width` by `height`)."""
    from hunter_outreach.dashboard import bundle

    first = await client.call_tool("outreach_dashboard", {"page": screen})
    html = (await client.read_resource(bundle.DASHBOARD_URI)).contents[0].text

    async def hunter_call(name, arguments):
        return as_wire(await client.call_tool(name, arguments))

    await page.expose_function("hunterCall", hunter_call)
    # A data: page, not set_content: Chrome stops with "Check failed: has_site_" when an about:blank page frames a
    # sandboxed srcdoc document (Chrome 14x, macOS).
    await page.goto("data:text/html;base64," + base64.b64encode(HOST_PAGE.encode()).decode())
    size = {"width": width, "height": height} if display == "fullscreen" else {"width": width, "maxHeight": height}
    context = {"theme": theme, "displayMode": display, "availableDisplayModes": ["inline", "fullscreen"],
               "platform": "desktop", "containerDimensions": size}
    await page.evaluate("([html, first, context]) => openView(html, first, context)", [html, as_wire(first), context])
    view = page.frame_locator("#view")
    await view.locator("#page > *").first.wait_for()
    return view
