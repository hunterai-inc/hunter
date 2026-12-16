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
