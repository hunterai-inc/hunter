"""Build the dashboard's icon sprite from a lucide-react package folder and Hunter's own mark. Run by hand, once per
icon change; the sprite is committed, and nothing at test or run time reads the package.

    uv run python scripts/dashboard_sprite.py <path>/node_modules/lucide-react

Each icon is read from dist/esm/icons/<name>.js, where it is a list of SVG elements:
createLucideIcon("Name", [["path", { d: "...", key: "..." }], ...]). Writes
outreach/hunter_outreach/dashboard/web/icons.svg (one <symbol id="i-<name>"> per icon in ICONS, plus "hunter-mark" and
"hunter-word" from docs/brand/) and icons-LICENSE.txt (Lucide's ISC licence, as the package ships it).
"""

from __future__ import annotations

import json
import re
import sys
from html import escape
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
TAGS = {"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"}
NODES = re.compile(r'createLucideIcon\(\s*"[A-Za-z0-9]+"\s*,\s*(\[.*\])\s*\)\s*;', re.S)
BARE_KEY = re.compile(r"([{,]\s*)([A-Za-z][A-Za-z0-9-]*)\s*:")
# Lucide's own look, on each symbol so an icon draws the same wherever it is used. The stroke width is left to .i in
# app.css (1.75, or 1.5 at 12 and 14 px, from the visual spec): a stroke-width attribute here would override it, since
# a presentation attribute on the referenced symbol beats the width inherited from the <svg class="i"> that uses it.
LOOK = 'fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"'


def elements(name: str, source: str) -> list[tuple[str, dict]]:
    found = NODES.search(source)
    if not found:
        raise SystemExit(f"{name}.js has no createLucideIcon(...) element list (an alias file?).")
    nodes = json.loads(BARE_KEY.sub(r'\1"\2":', found.group(1)))
    for tag, attrs in nodes:
        if tag not in TAGS or not all(isinstance(v, str) for v in attrs.values()):
            raise SystemExit(f"{name}.js has an element this script does not know: {tag} {attrs}")
    return [(tag, attrs) for tag, attrs in nodes]


def symbol(name: str, source: str) -> str:
    parts = []
    for tag, attrs in elements(name, source):
        shown = " ".join(f'{k}="{escape(v)}"' for k, v in attrs.items() if k != "key")
        parts.append(f"<{tag} {shown}/>")
    return f'<symbol id="i-{name}" viewBox="0 0 24 24" {LOOK}>{"".join(parts)}</symbol>'


def brand() -> list[str]:
    polygons = re.findall(r"<polygon[^>]*/>", (BRAND / "hunter-mark-white.svg").read_text())
    letters = re.findall(r"<path[^>]*/>", (BRAND / "hunter-wordmark-white.svg").read_text())
    return [f'<symbol id="hunter-mark" viewBox="1 1 6 6">{"".join(polygons)}</symbol>',
            f'<symbol id="hunter-word" viewBox="560.7 93.3 1353.9 246.1">{"".join(letters)}</symbol>']


def main(package: str) -> None:
    folder = Path(package)
    meta = json.loads((folder / "package.json").read_text())
    version = meta["version"]
    if meta.get("license") != "ISC":
        raise SystemExit(f"lucide-react {version} says its licence is {meta.get('license')!r}, not ISC.")
    icons = folder / "dist" / "esm" / "icons"
    missing = [name for name in ICONS if not (icons / f"{name}.js").is_file()]
    if missing:
        raise SystemExit(f"Not in lucide-react {version}: {', '.join(missing)}. Find each one's current name in "
                         "that package and use it in ICONS and in the scripts.")
    licence = folder / "LICENSE"
    if not licence.is_file():
        raise SystemExit("The package has no LICENSE file; the ISC text must ship with the sprite.")
    symbols = [symbol(name, (icons / f"{name}.js").read_text()) for name in ICONS]
    head = (f"<!-- Lucide icons from lucide-react {version} (https://lucide.dev), ISC licence: icons-LICENSE.txt. "
            "Hunter's mark and wordmark from docs/brand/. -->")
    sprite = (f'{head}\n<svg xmlns="http://www.w3.org/2000/svg" class="sprite" aria-hidden="true" focusable="false">\n'
              + "\n".join(symbols + brand()) + "\n</svg>\n")
    (WEB / "icons.svg").write_text(sprite)
    (WEB / "icons-LICENSE.txt").write_text(f"Lucide icons (lucide-react {version}), https://lucide.dev\n\n"
                                           + licence.read_text())
    print(f"{len(ICONS)} icons from lucide-react {version}")


if __name__ == "__main__":
    main(sys.argv[1])
