"""A lookup dataset (one call per id) turned into records, with a cache.

Each answer is a GeoJSON geometry [lon, lat], or null for an id with no shape.
Both are cached in ROSETTA_DATA_DIR for good, so each id is asked for once.
"""

import json
import logging
import os
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from rosetta.catalog.registry import Dataset
from rosetta.connector.edc import Connector, ConnectorError, NoAccess, Provenance, Pull
from rosetta.ingest.parse import ParseError

log = logging.getLogger(__name__)

MAX_IDS = 1000
AT_ONCE = 4  # lookups at the same time


def ids_in(records: list[dict], key: str) -> set[str]:
    return {str(r[key]) for r in records if r.get(key) is not None}


SHAPES = ("Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon")


def _geometry(document) -> dict | None:
    """The answer as a GeoJSON geometry, or None for null."""
    if document is None:
        return None
    if isinstance(document, dict) and document.get("type") in SHAPES and isinstance(document.get("coordinates"), list):
        return {"type": document["type"], "coordinates": document["coordinates"]}
    raise ConnectorError("a lookup answer is neither a GeoJSON geometry nor null")


def sources(dataset: Dataset) -> list[tuple[str, str]]:
    """(dataset id, the field holding the ids to look up)."""
    return [(s["dataset"], s.get("field", "id")) for s in dataset.lookup.get("sources", [])]


def _source(connector: Connector, dataset: Dataset) -> str:
    """Where the answers come from: a cache from another address is not reused."""
    entry = connector.direct_entry(dataset.id)
    return entry.endpoint if entry else connector.settings.edc_management_url


def pull(connector: Connector, dataset: Dataset, ids: Iterable[str], data_dir: Path) -> Pull:
    """One record per id. A failed or null lookup leaves that id without a geometry."""
    ids = sorted(set(ids), key=lambda i: (len(i), i))
    if not ids and connector.direct_entry(dataset.id) is None and not connector.settings.edc_management_url:
        raise NoAccess("no token or endpoint is set")
    if not ids:
        raise ConnectorError("no ids to look up: the datasets that hold them are not available")
    path = Path(data_dir) / "lookup" / f"{dataset.id}.json"
    source = _source(connector, dataset)
    cache = {"source": source, "test_data": False, "shapes": {}}
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["source"] == source and isinstance(saved["shapes"], dict):
            cache = saved
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError) as error:
        log.warning("%s: lookup cache not read (%s)", dataset.id, type(error).__name__)

    def one(value: str):
        try:
            document, test_data, edr = connector.lookup(dataset, value)
            return value, _geometry(document), test_data, edr, None
        except (ConnectorError, ParseError) as error:
            return value, None, False, None, error

    missing = [i for i in ids if i not in cache["shapes"]][:MAX_IDS]
    failures = []
    if missing:
        # The first call alone: it sets up the transfer that the others then share.
        results = [one(missing[0])]
        if getattr(results[0][4], "status", None) not in (401, 403):  # a refused token: stop asking
            with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
                results += pool.map(one, missing[1:])
        if isinstance(results[0][4], NoAccess) and not cache["shapes"]:
            raise results[0][4]
        for value, shape, test_data, edr, error in results:
            if error:
                failures.append(error)
                continue
            cache["shapes"][value] = shape
            cache["test_data"] = cache["test_data"] or test_data
            cache["agreement_id"], cache["transfer_id"] = edr.agreement_id or None, edr.transfer_id or None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(cache), encoding="utf-8")
            os.replace(temporary, path)
        except OSError as error:
            log.warning("%s: lookup cache not saved (%s)", dataset.id, type(error).__name__)

    key = dataset.lookup.get("key", "entity_id")
    records = [{key: int(v) if v.isdigit() else v, "geometry": cache["shapes"].get(v)} for v in ids]
    provenance = Provenance(dataset.id, dataset.asset_id, cache.get("agreement_id"), cache.get("transfer_id"),
                            datetime.now(UTC), rows=len(records), pages=len(missing),
                            test_data=bool(cache["test_data"]))
    if failures:
        note = f"{len(ids) - sum(v in cache['shapes'] for v in ids)} lookups failed: {failures[0]}"
        provenance.notes.append(note)
        log.warning("%s: %s", dataset.id, note)
    return Pull(records, provenance)
