import plistlib
import sys

import pytest

from hunter import actions
from hunter_outreach import login


def test_the_login_item_runs_hunter_s_sender_with_this_workspace(con, tmp_path):
    data = plistlib.loads(login.render(tmp_path / "sender.log"))
    assert data["Label"] == "ai.hunter.outreach" and data["RunAtLoad"] is True
    assert data["ProgramArguments"] == [sys.executable, "-m", "hunter_outreach", "send"]
    assert data["EnvironmentVariables"]["HUNTER_HOME"] == str(tmp_path / "hunter")
    assert data["EnvironmentVariables"]["HUNTER_WORKSPACE"] == "default"


def test_installing_writes_the_plist_and_loads_it_with_launchctl(con, tmp_path):
    calls = []
    out = login.install(home=tmp_path, runner=lambda args, **kw: calls.append(args), platform="darwin")
    assert login.installed(tmp_path) and out["started"]
    assert calls[0][:2] == ["/bin/launchctl", "bootout"] and calls[1][:2] == ["/bin/launchctl", "bootstrap"]
    assert calls[1][3] == str(login.path(tmp_path))


def test_starting_at_login_is_macos_only_in_this_version(con, tmp_path):
    with pytest.raises(ValueError, match="macOS only"):
        login.install(home=tmp_path, runner=lambda *a, **k: None, platform="linux")


def test_starting_the_sender_is_a_previewed_action(con):
    shown = actions.preview(con, "start_sender", 0, {})
    assert "only approved emails" in shown["will_happen"] and "pause outreach" in shown["will_happen"]


def test_installing_records_the_workspace_the_sender_is_pinned_to(con, tmp_path):
    assert login.sender_workspace() is None
    login.install(home=tmp_path, runner=lambda args, **kw: None, platform="darwin")
    assert login.sender_workspace() == "default"


def test_the_sender_log_is_created_readable_only_by_the_owner(con, tmp_path):
    out = login.install(home=tmp_path, runner=lambda args, **kw: None, platform="darwin")
    from pathlib import Path

    assert Path(out["log"]).stat().st_mode & 0o777 == 0o600


def test_a_login_item_whose_python_is_this_one_reads_as_started(con, tmp_path):
    login.install(home=tmp_path, runner=lambda args, **kw: None, platform="darwin")
    assert login.state(tmp_path) == "current" and login.installed(tmp_path)


def test_no_login_item_reads_as_missing(con, tmp_path):
    assert login.state(tmp_path) == "missing" and not login.installed(tmp_path)


@pytest.mark.parametrize("program", ["/nowhere/old-plugin-copy/.venv/bin/python3", "elsewhere"])
def test_a_login_item_left_pointing_at_an_old_copy_of_hunter_reads_as_stale_not_started(con, tmp_path, program):
    login.install(home=tmp_path, runner=lambda args, **kw: None, platform="darwin")
    data = plistlib.loads(login.path(tmp_path).read_bytes())
    data["ProgramArguments"][0] = program if program.startswith("/") else str(tmp_path / "python3")
    if not program.startswith("/"):
        (tmp_path / "python3").write_text("")  # exists, but is not the Python this server runs on
    login.path(tmp_path).write_bytes(plistlib.dumps(data))
    assert login.state(tmp_path) == "stale" and not login.installed(tmp_path)


def test_an_unreadable_login_item_reads_as_stale(con, tmp_path):
    login.path(tmp_path).parent.mkdir(parents=True)
    login.path(tmp_path).write_bytes(b"not a plist")
    assert login.state(tmp_path) == "stale"


def test_no_test_can_reach_the_real_hunter_home(monkeypatch):
    """conftest's guard: a test that loses HUNTER_HOME fails instead of writing to the owner's ~/.hunter."""
    from hunter import store

    monkeypatch.delenv("HUNTER_HOME", raising=False)
    with pytest.raises(pytest.fail.Exception, match="real ~/.hunter"):
        store.home()
