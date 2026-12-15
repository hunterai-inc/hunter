"""AGENTS.md rule 1: no network in src/hunter. The one exception is bench/predict/data.py, run by a developer by hand."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NETWORK_MODULES = {"socket", "ssl", "http", "urllib3", "httpx", "requests", "aiohttp", "ftplib", "smtplib", "telnetlib",
                   "urllib.request", "urllib.response", "urllib.robotparser", "asyncio.streams"}
ASYNC_NETWORK_NAMES = {"open_connection", "start_server", "streams", "open_unix_connection", "start_unix_server"}
DYNAMIC = {"__import__", "import_module"}  # a module named at run time cannot be checked by reading the imports


def _flagged(module: str) -> bool:
    return any(module == m or module.startswith(m + ".") for m in NETWORK_MODULES)


def network_uses(source: str) -> list[str]:
    """Every import of a network module, however it is spelled, and every dynamic import."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if _flagged(a.name)]
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                full = f"{node.module}.{a.name}"
                if _flagged(node.module) or _flagged(full) or (node.module == "asyncio" and a.name in ASYNC_NETWORK_NAMES):
                    found.append(full)
                if node.module == "importlib" and a.name != "resources":
                    found.append(full)
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            if name in DYNAMIC:
                found.append(f"{name}()")
    return found


def importers(folder: str) -> set[str]:
    return {str(p.relative_to(ROOT)) for p in (ROOT / folder).rglob("*.py") if network_uses(p.read_text())}


def test_the_brain_imports_no_network_module():
    assert importers("src/hunter") == set()


def test_only_the_prediction_bench_s_data_file_downloads():
    assert importers("bench") == {"bench/predict/data.py"}
    assert importers("scripts") == set()


def test_the_scanner_catches_every_spelling(tmp_path):
    spellings = ["from urllib import request", "import os, socket", "import urllib.request as r", "from http import client",
                 "from urllib.request import urlopen", "import importlib\nimportlib.import_module('soc' + 'ket')",
                 "__import__('socket')", "from asyncio import open_connection", "import asyncio.streams", "import httpx as h"]
    for i, text in enumerate(spellings):
        path = tmp_path / f"f{i}.py"
        path.write_text(text + "\n")
        assert network_uses(path.read_text()), text
    assert not network_uses("from urllib.parse import urlencode\nfrom importlib import resources\nimport asyncio\n")


def test_the_scan_covers_the_modules_that_read_slack_feedback_and_forget():
    scanned = {p.name for p in (ROOT / "src/hunter").rglob("*.py")}
    assert {"ingest.py", "facts.py", "actions.py", "query.py", "mcp_server.py"} <= scanned
    assert importers("src/hunter") == set()  # forget's VACUUM and the Slack reader import no network module
