"""CLI over the Connector.

python -m rosetta.ingest.fetch --list
python -m rosetta.ingest.fetch --dataset <id>
"""

import argparse
import sys
from pathlib import Path

from rosetta.catalog.registry import Registry, load_registry
from rosetta.config import Settings, get_settings
from rosetta.connector import direct
from rosetta.connector.edc import Connector, ConnectorError
from rosetta.ingest import lookup
from rosetta.ingest.parse import ParseError
from rosetta.store import save_snapshot


def list_datasets(connector: Connector, registry: Registry) -> int:
    agreements = connector.agreements()
    print(f"{'dataset':34} {'asset id on the Connector':34} agreement")
    for dataset in registry:
        found = agreements.get(dataset.asset_id)
        print(f"{dataset.id:34} {dataset.asset_id:34} {found.agreement_id if found else 'NO AGREEMENT'}")
    unknown = sorted(set(agreements) - {d.asset_id for d in registry})
    if unknown:
        print("\nOn the Connector but not in the registry (set access.asset_id in the datasets file):")
        for asset_id in unknown:
            print(f"  {asset_id}")
    return 0


def fetch_dataset(connector: Connector, registry: Registry, settings: Settings, dataset_id: str) -> int:
    dataset = registry.get(dataset_id)
    if dataset is None:
        print(f"Unknown dataset {dataset_id!r}. Known: {', '.join(registry.datasets)}", file=sys.stderr)
        return 2
    if not dataset.wired:
        print(f"{dataset.id} is not connected yet: its format is to be confirmed.", file=sys.stderr)
        return 2
    if dataset.lookup:
        ids = set()
        for source, field_name in lookup.sources(dataset):
            ids |= lookup.ids_in(connector.pull(registry.get(source)).records, field_name)
        pull = lookup.pull(connector, dataset, ids, settings.data_dir)
    else:
        pull = connector.pull(dataset)
    p = pull.provenance
    if p.test_data:
        print("TEST DATA")
    print(f"{dataset.id}: {p.rows} rows in {p.pages} page(s)")
    if p.agreement_id:
        print(f"agreement {p.agreement_id}, transfer {p.transfer_id}")
    else:
        print("direct endpoint (token from the Portal)")
    print(f"fetched at {p.fetched_at.isoformat(timespec='seconds')}")
    if p.truncated:
        print("TRUNCATED")
    for note in p.notes:
        print(f"note: {note}")
    names = dict.fromkeys(name for record in pull.records for name in record)
    print(f"fields: {', '.join(names)}")
    path = save_snapshot(settings.data_dir, pull)
    print(f"saved to {path}" if path else "snapshot NOT saved (see the warning)")
    return 0


def main(argv: list[str] | None = None, settings: Settings | None = None, connector: Connector | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rosetta.ingest.fetch", description="Read from the DS2 Connector.")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true", help="datasets and their agreements")
    action.add_argument("--dataset", metavar="ID", help="pull one dataset and save its snapshot")
    args = parser.parse_args(argv)

    settings = settings or get_settings()
    try:
        by_hand = bool(args.dataset) and args.dataset in direct.load(settings.edr_file, settings.edrs_json)
    except direct.EdrFileError as error:
        print(f"Failed: {error}", file=sys.stderr)
        return 1
    if not settings.edc_management_url and not by_hand:
        print("ROSETTA_EDC_MANAGEMENT_URL is not set (see .env.example).", file=sys.stderr)
        return 2
    registry = load_registry(settings.datasets_file)
    try:
        connector = connector or Connector(settings)
        if args.list:
            return list_datasets(connector, registry)
        return fetch_dataset(connector, registry, settings, args.dataset)
    except (ConnectorError, ParseError) as error:
        print(f"Failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    sys.exit(main())
