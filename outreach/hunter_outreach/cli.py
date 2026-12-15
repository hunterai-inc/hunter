"""hunter-outreach: the outreach MCP server, the background sender and the trial counts.

For the plugin, the login item and developers. A person never needs to run it.
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import sys
import time
from contextlib import closing

from hunter import store

from . import sb

INTERVAL = 60


def lock():
    """An exclusive lock on this workspace's sender, or None when another sender holds it."""
    file = sb.folder() / "sender.lock"
    file.parent.mkdir(parents=True, exist_ok=True)
    handle = file.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def send(once: bool = False) -> int:
    from . import sender

    held = lock()
    if held is None:
        print("Another sender is already running.", file=sys.stderr)
        return 0
    with held:
        while True:
            try:
                print(json.dumps(asyncio.run(sender.cycle())), flush=True)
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
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from .mcp_server import main as serve

        serve()
    elif args.command == "send":
        sys.exit(send(args.once))
    else:
        from . import report

        with closing(store.connect()) as con:
            print(json.dumps(report.trial(con), indent=2))
