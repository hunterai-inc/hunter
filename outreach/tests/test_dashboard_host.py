"""The dashboard view inside a stand-in MCP Apps host, end to end against Hunter's real outreach server: every page
through the sidebar, full screen, Ask Claude, a theme change, and approving three emails through the Confirm dialog. The view is
framed with scripts only and no same origin, and must make no request at all. Skipped without a browser."""

import os

import pytest
from conftest import drafted
from dashboard_host import APPS, launch, open_view
from mcp import Client

async_playwright = pytest.importorskip("playwright.async_api").async_playwright
SHOTS = os.environ.get("HUNTER_DASHBOARD_SHOTS")   # a folder to save after-shots in, when set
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


async def test_saving_the_sending_settings_works_in_a_frame_that_may_not_submit_forms(con):
    """The audit's C1: the stand-in frames the view with scripts only (no allow-forms), as a chat app may; Preview and
    save must still open its confirm dialog."""
    from conftest import drafted

    from hunter_outreach import mcp_server, settings

    await drafted(con)
    assert settings.current(con)
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            view = await open_view(page, client, "setup")
            await view.locator(".tab", has_text="Sending").click()
            await view.locator("button", has_text="Preview and save").click()
            await view.locator("dialog", has_text="Check this before you confirm").wait_for(timeout=5000)
            await view.locator("dialog button", has_text="Cancel").click()
        finally:
            await browser.close()


async def test_in_a_chat_width_view_the_emails_to_approve_show_first_and_an_email_opens_as_a_full_width_sheet(con):
    """The audit's I1 and I2: at 600 px inside the 720 px frame the first waiting email is on screen without
    scrolling, and an opened email takes the panel's whole width and height."""
    from hunter_outreach import mcp_server

    await drafted(con)
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": 600, "height": 900})
            view = await open_view(page, client, "sequences/outgoing", width=600)
            row = view.locator("tr.click").first
            box = await row.bounding_box()
            assert box and box["y"] + box["height"] <= 720, box
            assert await view.locator(".todo-card").is_hidden() and await view.locator(".need-card").is_hidden()
            await row.click()
            sheet = await view.locator("aside.drawer").bounding_box()
            panel = await view.locator("#panel").bounding_box()
            assert abs(sheet["width"] - panel["width"]) <= 2 and sheet["height"] >= panel["height"] - 2, (sheet, panel)
            await view.locator("aside.drawer .mail-body:not(.loading)").wait_for()
        finally:
            await browser.close()


async def test_an_opportunity_row_opens_only_a_company_the_account_page_shows(con, tmp_path):
    """Fable N1, end to end against Hunter's real server: a deal imported from a CRM on a company outreach never found
    is a plain row; clicking the deal on Lakeview Dental opens Lakeview Dental's page, not an error."""
    from hunter import ingest

    from hunter_outreach import mcp_server

    await drafted(con)
    crm = tmp_path / "open.csv"
    crm.write_text("Record ID,Deal Name,Deal Stage,Associated Company,Company Domain\n"
                   "901,Brooks Optics trial,Proposal,Brooks Optics,brooks.example\n"
                   "902,Lakeview renewal,Proposal,Lakeview Dental,lakeview.example\n")
    ingest.import_csv(con, crm)
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            view = await open_view(page, client, "opportunities")
            await view.locator("#title", has_text="Opportunities").wait_for()
            brooks = view.locator("tbody tr", has_text="Brooks Optics trial")
            assert "click" not in (await brooks.get_attribute("class") or "")
            await brooks.click()
            await page.wait_for_timeout(300)
            assert await view.locator("#title").inner_text() == "Opportunities"
            await view.locator("tbody tr.click", has_text="Lakeview renewal").click()
            await view.locator("#title", has_text="Lakeview Dental").wait_for()
            await view.locator("#page-bar", has_text="lakeview.example").wait_for()
            assert await view.locator("#page .error-callout").count() == 0
            assert "Fit checks" in await view.locator("#page").inner_text()
        finally:
            await browser.close()


async def many_drafted(con, companies: int = 18):
    """companies fitting companies with three drafted emails each (54 for 18): more than one approval may cover."""
    from conftest import DRAFTED_AT, add_company, add_person, emails, fit_company

    from hunter_outreach import drafts

    await drafted(con)
    for i in range(1, companies):
        domain = f"clinic{i}.example"
        company, account = await add_company(con, name=f"Clinic {i}", domain=domain)
        url = fit_company(con, account, domain=domain)
        await add_person(con, company, account, email=f"ana@{domain}")
        out = await drafts.save(con, account, emails(url), now=DRAFTED_AT)
        assert out["saved"], out


@pytest.mark.parametrize("width", [600, 720])
async def test_over_fifty_selected_says_why_approve_is_off_inside_a_chat_width_frame(con, width):
    """Fable N2: at chat width, past 50 selected, the reason is on screen inside the frame (not in the filter bar's
    overflow), and Approve keeps its count and says why it does not approve (aria-disabled, its tooltip, the hint)."""
    from hunter_outreach import mcp_server

    await many_drafted(con)
    async with Client(mcp_server.server, extensions=APPS) as client, async_playwright() as p:
        browser = await launch(p)
        if browser is None:
            pytest.skip("no Chrome or Chromium that Playwright can drive")
        try:
            page = await browser.new_page(viewport={"width": width, "height": 900})
            view = await open_view(page, client, "sequences/outgoing", width=width)
            boxes = view.locator("input[data-group]")
            assert await boxes.count() == 18
            for i in range(18):
                await boxes.nth(i).check()
            hint = view.locator("[role=status]", has_text="Approve at most 50 emails at once")
            await hint.wait_for()
            box = await hint.bounding_box()
            assert box and box["x"] >= 0 and box["x"] + box["width"] <= width and box["width"] > 0, (box, width)
            assert box["y"] >= 0 and box["y"] + box["height"] <= 720, box
            approve = view.locator("#page-actions button.approve")
            assert "54" in await approve.inner_text()
            assert await approve.is_visible() and (await approve.bounding_box())["width"] > 32
            assert await approve.get_attribute("aria-disabled") == "true"
            assert "at most 50" in (await approve.get_attribute("title") or "")
            hint_id = await hint.get_attribute("id")
            assert hint_id and hint_id in (await approve.get_attribute("aria-describedby") or "")
            await page.locator("#view").screenshot(path=f"{SHOTS}/n2-over-50-{width}.png") if SHOTS else None
            await approve.click(force=True)   # Playwright waits forever on an aria-disabled button; a person's click lands
            await view.locator(".toast", has_text="Approve at most 50 emails at once").wait_for()
            assert await view.locator("dialog[open]").count() == 0
        finally:
            await browser.close()
