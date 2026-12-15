"""Build dist/hunter.mcpb, the Claude Desktop extension. An .mcpb file is a zip archive.

Usage: uv run python scripts/build_bundle.py [output path]
"""

from __future__ import annotations

import json
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP_LEVEL = ["manifest.json", "server.py", "pyproject.toml", "uv.lock", ".python-version", "LICENSE", "NOTICE", "README.md"]


def build(out: str | Path | None = None) -> Path:
    out = Path(out) if out else ROOT / "dist" / "hunter.mcpb"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    manifest = json.loads((ROOT / "manifest.json").read_text())
    if manifest["version"] != version:
        raise SystemExit(f"manifest.json says {manifest['version']} but pyproject.toml says {version}.")
    files = [ROOT / name for name in TOP_LEVEL if (ROOT / name).exists()]
    files += sorted(p for p in (ROOT / "src").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, file.relative_to(ROOT).as_posix())
    return out


if __name__ == "__main__":
    print(build(*sys.argv[1:2]))
