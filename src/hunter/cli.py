"""The hunter command."""

from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from contextlib import closing
from pathlib import Path

from . import facts, ingest, query, report, sample, store


def _try(args) -> int:
    os.environ["HUNTER_WORKSPACE"] = "try"
    folder = store.workspace_dir() / "sample"
    sample.generate(folder)
    with closing(store.connect()) as con:
        summary = sample.load(con, folder)
        paths = report.write(con)
    print(f"Built a sample company: {summary['deals']['rows']} deals, {summary['accounts']['rows']} accounts, "
          f"{summary['calls']['files']} calls. It is invented; nothing here is real.")
    print(f"Report: {paths['html']}")
    if not args.no_open:
        webbrowser.open(Path(paths["html"]).as_uri())
    return 0


def _import(args) -> int:
    with closing(store.connect()) as con:
        print(json.dumps(ingest.import_path(con, args.path, args.kind), indent=2))
    return 0


def _status(args) -> int:
    with closing(store.connect()) as con:
        print(json.dumps(query.status(con), indent=2))
    return 0


def _report(args) -> int:
    with closing(store.connect()) as con:
        paths = report.write(con)
    print(paths["summary"])
    print(f"Report: {paths['html']}")
    if not args.no_open:
        webbrowser.open(Path(paths["html"]).as_uri())
    return 0


def _fact(args) -> int:
    with closing(store.connect()) as con:
        facts.review(con, args.id, {"confirm": "confirmed", "reject": "rejected"}[args.verdict])
    print(f"Fact {args.id} marked {args.verdict}ed.")
    return 0


def _mcp(args) -> int:
    from .mcp_server import main as serve

    serve()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hunter", description="The open-source Palantir for revenue.")
    parser.add_argument("--workspace", help="which workspace under HUNTER_HOME to use (default: default)")
    commands = parser.add_subparsers(dest="command", required=True)
    try_ = commands.add_parser("try", help="build an invented sample company and open its win/loss report")
    try_.add_argument("--no-open", action="store_true", help="do not open the report in a browser")
    try_.set_defaults(run=_try)
    import_ = commands.add_parser("import", help="import a CSV export, or a folder of exports and conversation files")
    import_.add_argument("path")
    import_.add_argument("--kind", choices=["deal", "account", "contact"])
    import_.set_defaults(run=_import)
    commands.add_parser("status", help="show what is loaded and what is missing").set_defaults(run=_status)
    report_ = commands.add_parser("report", help="write the win/loss report")
    report_.add_argument("--no-open", action="store_true")
    report_.set_defaults(run=_report)
    fact = commands.add_parser("fact", help="confirm or reject a fact by its id")
    fact.add_argument("verdict", choices=["confirm", "reject"])
    fact.add_argument("id", type=int)
    fact.set_defaults(run=_fact)
    commands.add_parser("mcp", help="run the MCP server over stdio").set_defaults(run=_mcp)
    args = parser.parse_args(argv)
    if args.workspace:
        os.environ["HUNTER_WORKSPACE"] = args.workspace
    try:
        return args.run(args)
    except ValueError as error:
        print(f"hunter: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
