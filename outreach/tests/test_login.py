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
