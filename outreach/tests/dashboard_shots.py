"""Screenshots of Hunter's dashboard on invented data, for a design review beside the visual spec: every page inside
a stand-in MCP Apps host at 1440, 900 and 600 px wide in dark and light (inline in a chat, the frame only), every page
full screen at 1440 by 900 in dark (the README's come from these), and the browser-pane dashboard at 1440 px.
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
                    await page.locator("#view").screenshot(
                        path=str(folder / f"view-{theme}-{width}-{screen.replace('/', '-')}.png"))
                    await page.close()
        for screen in SCREENS:
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            await open_view(page, client, screen, "dark", 1440, 900, display="fullscreen")
            await page.wait_for_timeout(400)
            await page.screenshot(path=str(folder / f"full-dark-1440-{screen.replace('/', '-')}.png"))
            await page.close()
        await browser.close()


async def pane_shots(folder: Path) -> None:
    started = subprocess.run([sys.executable, "-m", "hunter_outreach", "dashboard"], capture_output=True, text=True,
                             check=False, timeout=120)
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
        subprocess.run([sys.executable, "-m", "hunter_outreach", "dashboard", "--stop"], check=False, timeout=60)


async def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    await dashboard_seed.seed()
    await view_shots(folder)
    await pane_shots(folder)
    print(folder)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
