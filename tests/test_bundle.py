import importlib.util
import json
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_builder():
    spec = importlib.util.spec_from_file_location("build_bundle", ROOT / "scripts" / "build_bundle.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_extension_file_holds_what_the_host_needs(tmp_path):
    bundle = load_builder().build(tmp_path / "hunter.mcpb")
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("manifest.json"))
    assert {"manifest.json", "server.py", "pyproject.toml", "src/hunter/mcp_server.py", "src/hunter/ontology.toml"} <= names
    assert not any(name.startswith(("tests/", ".venv/", "docs/")) or "__pycache__" in name for name in names)
    assert manifest["server"]["type"] == "uv" and manifest["server"]["entry_point"] in names
    assert manifest["version"] == tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_the_extension_pins_the_python_the_tests_run_on(tmp_path):
    """Without a pin, the manifest's `uv run` picks the newest Python on the computer, which the suite never ran on."""
    bundle = load_builder().build(tmp_path / "hunter.mcpb")
    with zipfile.ZipFile(bundle) as archive:
        pinned = archive.read(".python-version").decode().strip()
    tested = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
    assert pinned == (ROOT / ".python-version").read_text().strip() and f'"{pinned}"' in tested
