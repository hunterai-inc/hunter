"""Starting the sender at login on macOS, with a LaunchAgent of Hunter's own.

Sellbird's own login item is tied to Sellbird's tray command, so Hunter writes its own, under
its own label, and never touches Sellbird's.
"""

from __future__ import annotations

import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from hunter import store

from . import sb

LABEL = "ai.hunter.outreach"


def path(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def state(home: Path | None = None) -> str:
    """'missing' (no login item), 'current' (it runs the Python this server runs on) or 'stale'.

    The login item runs the Python inside the plugin's own folder. An update can move that folder, and then the
    login item points at a Python that is gone or is an old copy, and the sender does not run. That reads as stale.
    """
    file = path(home)
    if not file.exists():
        return "missing"
    try:
        program = str(plistlib.loads(file.read_bytes())["ProgramArguments"][0])
    except (OSError, ValueError, KeyError, IndexError, TypeError, plistlib.InvalidFileException):
        return "stale"
    return "current" if program == sys.executable and Path(program).exists() else "stale"


def installed(home: Path | None = None) -> bool:
    return state(home) == "current"


def record_file() -> Path:
    """Which workspace the background sender sends from, kept at the top of HUNTER_HOME, beside the 'active' file.

    The sender's workspace is fixed when it starts; the 'active' workspace can change under it (the demo
    switches it). The chat's sender controls read this file, so "pause outreach" pauses the sender that sends.
    """
    return store.home() / "outreach-sender.json"


def record(workspace: str) -> None:
    store.home().mkdir(parents=True, exist_ok=True)
    record_file().write_text(json.dumps({"workspace": workspace}))


def sender_workspace() -> str | None:
    """The workspace the installed sender sends from, or None when no sender was ever installed or started."""
    try:
        name = json.loads(record_file().read_text()).get("workspace")
    except (OSError, ValueError, AttributeError):
        return None
    return str(name) if name else None


def render(log_file: Path) -> bytes:
    return plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-m", "hunter_outreach", "send"],
        "EnvironmentVariables": {"HUNTER_HOME": str(store.home()), "HUNTER_WORKSPACE": store.active_workspace(),
                                 "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"},
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ProcessType": "Background",
        "StandardOutPath": str(log_file),
        "StandardErrorPath": str(log_file),
    })


def install(*, home: Path | None = None, runner=subprocess.run, platform: str = sys.platform) -> dict:
    if platform != "darwin":
        raise ValueError("Starting the sender at login works on macOS only in this version.")
    log_file = sb.folder() / "sender.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.touch(mode=0o600, exist_ok=True)  # Gmail error snippets: readable by the owner only
    log_file.chmod(0o600)
    plist = path(home)
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(render(log_file))
    record(store.active_workspace())
    domain = f"gui/{os.getuid()}"
    runner(["/bin/launchctl", "bootout", f"{domain}/{LABEL}"], check=False, capture_output=True)
    runner(["/bin/launchctl", "bootstrap", domain, str(plist)], check=True, capture_output=True)
    return {"started": True, "plist": str(plist), "log": str(log_file)}


def _describe(con, target_id, inputs):
    return "outreach:sender", (
        "Hunter's sender starts now and at every login on this Mac. About once a minute it sends only approved "
        "emails whose time has come, after the six send checks, and reads replies, bounces and opt-outs. It has no "
        "AI model. Say \"pause outreach\" to stop every send at once."
    )


def _apply(con, target_id, inputs, actor):
    return {}


async def after_run(con, done: dict) -> dict:
    return install()


ACTIONS = {"start_sender": (_describe, _apply)}
HOOKS = {"start_sender": after_run}


def elsewhere() -> str | None:
    """The workspace the background sender sends from, when it is not the active one (the demo switches it)."""
    pinned = sender_workspace()
    return pinned if pinned and pinned != store.active_workspace() else None


def refusal(pinned: str) -> str:
    active = store.active_workspace()
    demo = " (the demo is on)" if active == "demo" else ""
    return (f"Hunter's sender sends from the '{pinned}' workspace, but the '{active}' workspace is active{demo}. "
            "Outreach works only on the sender's own workspace, so nothing was done. Stop the demo first "
            "(hunter_demo with action stop). \"Pause outreach\" still pauses the sender at once.")
