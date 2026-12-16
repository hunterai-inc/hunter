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
