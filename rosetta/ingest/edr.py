"""Saves the endpoints and tokens fetched by hand in the DS2 Portal.

python -m rosetta.ingest.edr set <dataset-id>
python -m rosetta.ingest.edr list
"""

import argparse
import getpass
import sys
from pathlib import Path
from urllib.parse import urlsplit

from rosetta.catalog.registry import load_registry
from rosetta.config import Settings, get_settings
from rosetta.connector import direct


def main(argv: list[str] | None = None, settings: Settings | None = None, ask=input, ask_hidden=getpass.getpass) -> int:
    parser = argparse.ArgumentParser(prog="python -m rosetta.ingest.edr", description="Direct endpoints and tokens.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("set", help="save one dataset's endpoint and token").add_argument("dataset", metavar="ID")
    commands.add_parser("list", help="endpoint host and date per dataset; never the token")
    args = parser.parse_args(argv)

    settings = settings or get_settings()
    registry = load_registry(settings.datasets_file)
    try:
        if args.command == "list":
            entries = direct.load(settings.edr_file, settings.edrs_json)
            for name in registry.datasets:
                entry = entries.get(name)
                host = (urlsplit(entry.endpoint).hostname or "?") if entry else "not set"
                print(f"{name:34} {host:40} {entry.set_at if entry else ''}".rstrip())
            return 0
        if args.dataset not in registry.datasets:
            print(f"Unknown dataset {args.dataset!r}. Known: {', '.join(registry.datasets)}", file=sys.stderr)
            return 2
        endpoint = ask("Endpoint: ").strip()
        token = ask_hidden("Authorization token (hidden): ").strip()
        problem = direct.check(endpoint, token)
        if problem:
            print(f"Not saved: {problem}.", file=sys.stderr)
            return 2
        direct.save(settings.edr_file, args.dataset, endpoint, token)
        print(f"Saved {args.dataset} to {settings.edr_file}")
        if settings.edrs_json:
            print("ROSETTA_EDRS_JSON is set too: the file wins, so its entries are now ignored.")
        return 0
    except (direct.EdrFileError, OSError) as error:
        print(f"Failed: {error if isinstance(error, direct.EdrFileError) else type(error).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    sys.exit(main())
