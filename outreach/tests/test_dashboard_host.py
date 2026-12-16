"""The dashboard view inside a stand-in MCP Apps host, end to end against Hunter's real outreach server: every page
through the sidebar, full screen, Ask Claude, a theme change, and approving three emails through the Confirm dialog. The view is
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
            assert await page.evaluate("document.getElementById('view').offsetHeight") == 720  # inline, as reported
            await view.locator('#page-actions button[aria-label="Open full screen"]').click()
            await view.locator('#page-actions button[aria-label="Leave full screen"]').wait_for()
            assert await page.evaluate("document.getElementById('view').offsetHeight") == 900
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


async def test_header_buttons_shrink_to_icons_in_a_narrow_chat(con):
    """Below 900 px a header button drops its label and is one 32 px icon wide; Approve selected too, though it is
    wider when it has room."""
    from hunter_outreach import mcp_server

    await drafted(con)
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": 600, "height": 900})
            view = await open_view(page, client, "sequences/outgoing", width=600)
            await view.locator("button.approve").wait_for()
            widths = await view.locator("#page-actions button").evaluate_all(
                "buttons => buttons.map(b => [b.getAttribute('aria-label') || b.textContent, b.offsetWidth])")
        finally:
            await browser.close()
    assert widths and all(width <= 32 for _, width in widths), widths
