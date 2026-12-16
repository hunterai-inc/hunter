"""The dashboard's front end: no script turns text into markup, the page needs no inline script, every file it loads
ships, the scripts parse, and the shell is served with the right types and headers."""

import re
import shutil
import subprocess

import pytest

from hunter_outreach.dashboard import app

WEB = app.WEB
FORBIDDEN = ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "createContextualFragment",
             "DOMParser", "eval(", "new Function")


def sources():
    return sorted(WEB.glob("*.js")) + sorted(WEB.glob("*.html"))


def test_no_script_builds_markup_from_text():
    assert sources(), "the web folder is empty"
    for path in sources():
        text = path.read_text()
        for word in FORBIDDEN:
            assert word not in text, f"{path.name} uses {word}"


def test_the_page_has_no_inline_script_style_or_handler():
    html = (WEB / "index.html").read_text()
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)
    assert not re.search(r"\son[a-z]+\s*=", html) and "style=" not in html and "<style" not in html


def test_every_script_and_sheet_the_page_loads_ships():
    html = (WEB / "index.html").read_text()
    loaded = re.findall(r'(?:src|href)="/static/([^"]+)"', html)
    assert "auth.js" in loaded and "app.js" in loaded and "app.css" in loaded
    for name in loaded:
        assert (WEB / name).is_file(), name


def test_every_sidebar_page_has_its_hash_link():
    html = (WEB / "index.html").read_text()
    for page in ("home", "outbound", "sequences/outgoing", "accounts", "people", "opportunities", "setup"):
        assert f'href="#{page}"' in html, page
    assert 'id="search"' in html and 'id="ws-name"' in html and 'id="ws-note"' in html


def test_the_scripts_parse():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    for path in sorted(WEB.glob("*.js")):
        done = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
        assert done.returncode == 0, f"{path.name}: {done.stderr}"


def test_the_fonts_ship_with_their_licence():
    assert (WEB / "fonts" / "geist.woff2").stat().st_size > 10_000
    assert (WEB / "fonts" / "geist-mono.woff2").stat().st_size > 10_000
    licence = (WEB / "fonts" / "OFL.txt").read_text()
    assert "SIL OPEN FONT LICENSE Version 1.1" in licence and "Vercel" in licence


def test_the_theme_uses_the_spec_s_colours_and_no_shadow():
    css = (WEB / "app.css").read_text()
    for colour in ("#0e0e10", "#151518", "#1c1c20", "#26262b", "#ececef", "#8b8b93", "#4f7cff", "#3fb68b", "#d9a441",
                   "#e5484d"):
        assert colour in css, colour
    assert "box-shadow" not in css and "font-size: 13px" in css and "--radius: 8px" in css


async def test_the_shell_and_its_files_are_served_with_their_types(con, dash):
    for path, kind in (("/", "text/html"), ("/static/app.js", "text/javascript"), ("/static/auth.js", "text/javascript"),
                       ("/static/app.css", "text/css"), ("/static/fonts/geist.woff2", "font/woff2")):
        r = await dash.get(path, headers={"Authorization": ""})
        assert r.status_code == 200 and r.headers["content-type"].startswith(kind), path
        assert "script-src 'self';" in r.headers["content-security-policy"]


def test_each_page_is_registered_in_a_script_the_page_loads():
    html = (WEB / "index.html").read_text()
    loaded = {name for name in re.findall(r'src="/static/([^"]+\.js)"', html)}
    registered = {}
    for name in loaded:
        for page in re.findall(r"^PAGES\.([a-z]+) = ", (WEB / name).read_text(), flags=re.M):
            registered[page] = name
    for page in EXPECTED_PAGES:
        assert page in registered, f"no loaded script registers PAGES.{page}"


EXPECTED_PAGES = ("home", "outbound", "sequences", "accounts", "people", "opportunities", "setup")


def _function_body(text: str, signature: str) -> str:
    """The text of one top-level function, from its signature to the closing brace at the start of a line."""
    start = text.index(signature)
    end = text.index("\n}\n", start)
    return text[start:end]


def test_the_router_sets_the_sidebar_workspace_for_every_page():
    app_js = (WEB / "app.js").read_text()
    router = _function_body(app_js, "async function route()")
    assert "setWorkspace(" in router
    # One place only: a page that set it itself could leave it stale when another page forgot to.
    for path in sorted(WEB.glob("*.js")):
        text = path.read_text()
        calls = text.count("setWorkspace(") - text.count("function setWorkspace(")
        expected = router.count("setWorkspace(") if path.name == "app.js" else 0
        assert calls == expected, f"{path.name} calls setWorkspace outside the router"


def test_the_setup_note_and_the_guide_say_what_holds_email_and_when_the_dashboard_stops():
    setup = (WEB / "setup.js").read_text()
    assert "Saving them does not hold email unless" not in setup
    assert ("Saving them holds no email for need evidence unless you raise the lowest tier to email, but a company "
            "whose site must be read again has its fit checked again in full, and its email waits for that.") in setup
    guide = (WEB.parents[3] / "docs" / "dashboard.md").read_text()
    assert "two hours with no signed-in request" in guide and "two hours with no request" not in guide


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
