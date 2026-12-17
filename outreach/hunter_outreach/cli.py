"""hunter-outreach: the outreach MCP server, the background sender and the trial counts.

For the plugin, the login item and developers. A person never needs to run it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from contextlib import closing

from hunter import store

from . import sb

INTERVAL = 60
NO_SENDER_HERE = "The background sender works on macOS only in this version."


def lock():
    """An exclusive lock on this workspace's sender, or None when another sender holds it. fcntl is imported here,
    not at the top, so that the MCP server, which starts through this module, loads where it is missing."""
    try:
        import fcntl
    except ImportError:
        raise SystemExit(NO_SENDER_HERE) from None
    file = sb.folder() / "sender.lock"
    file.parent.mkdir(parents=True, exist_ok=True)
    handle = file.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _gmail(kept, key):
    """The mailbox sender to reuse, and what it was built from. It is built again for a new sending address, a new
    mailbox record (connected again, say with a new app password, or disconnected), a newly saved sign-in app, or
    when it lost its sign-in.

    One sender kept across cycles keeps its access token and its place in the inbox, so a cycle
    reads only what is new rather than a week of mail every minute.
    """
    from . import mailbox, settings, setup

    with closing(store.connect()) as con:
        s = settings.current(con)
        now = (s["address"], mailbox.version(con)) if s else None
    if not s:
        return None, None
    if kept is not None and key == now and kept.is_configured():
        return kept, key
    return setup.gmail(s), now


def send(once: bool = False) -> int:
    from . import login, sender

    held = lock()
    if held is None:
        print("Another sender is already running.", file=sys.stderr)
        return 0
    login.record(store.active_workspace())  # so the chat's pause reaches this sender whatever workspace is active
    gmail, key = None, None
    with held:
        while True:
            try:
                gmail, key = _gmail(gmail, key)
                print(json.dumps(asyncio.run(sender.cycle(gmail=gmail))), flush=True)
            except Exception as error:  # one failed cycle never stops the sender
                print(f"cycle failed: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
            if once:
                return 0
            time.sleep(INTERVAL)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="hunter-outreach", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("mcp", help="run the outreach MCP server over stdio")
    commands.add_parser("send", help="run the background sender").add_argument("--once", action="store_true")
    commands.add_parser("trial", help="print the trial's counts and timings")
    dashboard = commands.add_parser("dashboard", help="Hunter's dashboard on this computer: start it and print a "
                                                      "one-use sign-in link")
    dashboard.add_argument("--port", type=int, help="serve in this process on 127.0.0.1:PORT (how it is started)")
    dashboard.add_argument("--stop", action="store_true", help="stop this workspace's dashboard")
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from .mcp_server import main as serve

        serve()
    elif args.command == "send":
        sys.exit(send(args.once))
    elif args.command == "dashboard":
        from .dashboard import run

        if not run.available():
            raise SystemExit(run.NOT_AVAILABLE)
        if args.stop:
            print("Hunter's dashboard stopped." if run.stop() else "No dashboard was running for this workspace.")
        elif args.port:
            run.serve(args.port)
        else:
            address = run.ensure()
            print(run.link(address, run.mint(address)))
    else:
        from . import report

        with closing(store.connect()) as con:
            print(json.dumps(report.trial(con), indent=2))
