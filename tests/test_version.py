import json
import tomllib
from pathlib import Path

import hunter
from hunter import mcp_server

ROOT = Path(__file__).resolve().parents[1]


def test_every_version_agrees_and_the_server_reports_it():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert hunter.__version__ == version
    assert json.loads((ROOT / "manifest.json").read_text())["version"] == version
    assert json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"] == version
    assert tomllib.loads((ROOT / "connector" / "pyproject.toml").read_text())["project"]["version"] == version
    assert mcp_server.server._lowlevel_server.version == version
