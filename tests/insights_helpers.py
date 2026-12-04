"""A Library over the synthetic data, with some datasets replaced or broken."""

import json
import os
import tempfile
from datetime import UTC, datetime

from rosetta.config import get_settings
from rosetta.connector.edc import ConnectorError, Provenance, Pull
from rosetta.ingest import parse
from rosetta.library import Library
from rosetta.store import Store
from tests.connector_helpers import NOW, REGISTRY


class _Store(Store):
    def __init__(self, records: dict, broken, registry, now):
        # Never the project's ./data: tests must not write into the real usage log.
        data_dir = os.environ.get("ROSETTA_DATA_DIR") or tempfile.mkdtemp(prefix="rosetta-test-")
        super().__init__(get_settings({"ROSETTA_DATA_DIR": data_dir}), registry, now=lambda: now)
        self.replaced, self.broken = records, set(broken)

    def _load(self, dataset):
        if dataset.id in self.broken:
            raise ConnectorError("broken for the test")
        if dataset.id not in self.replaced:
            return super()._load(dataset)
        body = json.dumps(self.replaced[dataset.id], ensure_ascii=False).encode()
        records = parse.parse(body, "application/json", dataset.timezone, parse.time_fields(dataset.roles))
        provenance = Provenance(dataset.id, dataset.asset_id, "syn-agreement", "syn-transfer", datetime.now(UTC),
                                rows=len(records), source="synthetic", test_data=True)
        return Pull(records, provenance)


def library(records: dict | None = None, broken=(), registry=REGISTRY, now=NOW) -> Library:
    return Library(store=_Store(records or {}, broken, registry, now), now=lambda: now)
