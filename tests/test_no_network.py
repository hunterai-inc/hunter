"""AGENTS.md rule 1: no network in src/hunter. The one exception is bench/predict/data.py, run by a developer by hand."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NETWORK = re.compile(
    r"^\s*(?:import|from)\s+(?:urllib\.request|urllib3|http\.client|http\.server|socket|ssl|httpx|requests|aiohttp|"
    r"ftplib|smtplib)\b", re.M)


def importers(folder: str) -> set[str]:
    return {str(p.relative_to(ROOT)) for p in (ROOT / folder).rglob("*.py") if NETWORK.search(p.read_text())}


def test_the_brain_imports_no_network_module():
    assert importers("src/hunter") == set()


def test_only_the_prediction_bench_s_data_file_downloads():
    assert importers("bench") <= {"bench/predict/data.py"}
    assert importers("scripts") == set()
