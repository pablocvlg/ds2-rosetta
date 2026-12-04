"""Records, provenance and status per dataset, in every mode.

synthetic: test data generated in-process (mock/datasets.py).
live: pulled through the Connector; each good pull overwrites the snapshot.
replay: the saved snapshots, labelled as such.
One failing dataset never affects the others, and nothing here raises for it.
"""

import json
import logging
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from rosetta.catalog.registry import Dataset, Registry
from rosetta.config import Settings
from rosetta.connector.edc import Connector, ConnectorError, NoAccess, Provenance, Pull
from rosetta.ingest import lookup, parse

log = logging.getLogger(__name__)

RETRY_AFTER_SECONDS = 60
RANGE_PAGES = 500


@dataclass
class Entry:
    dataset_id: str
    status: str  # ok, stale or unavailable
    records: list[dict] = field(default_factory=list)
    provenance: Provenance | None = None
    error: str = ""
    no_access: bool = False  # never set up, as opposed to a failure


def snapshot_path(data_dir: Path, dataset_id: str) -> Path:
    if Path(dataset_id).name != dataset_id:
        raise ValueError("a dataset id cannot contain a path")
    return data_dir / "snapshots" / f"{dataset_id}.json"


def _encode(value):
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot save a {type(value).__name__}")


def save_snapshot(data_dir: Path, pull: Pull) -> Path | None:
    """Writes the snapshot; on failure warns and returns None."""
    temporary = None
    try:
        path = snapshot_path(data_dir, pull.provenance.dataset_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        document = {"provenance": asdict(pull.provenance), "records": pull.records}
        temporary.write_text(json.dumps(document, ensure_ascii=False, default=_encode), encoding="utf-8")
        os.replace(temporary, path)
        return path
    except (OSError, TypeError, ValueError) as error:
        log.warning("%s: snapshot not saved (%s)", pull.provenance.dataset_id, type(error).__name__)
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return None


def load_snapshot(data_dir: Path, dataset: Dataset) -> Pull:
    document = json.loads(snapshot_path(data_dir, dataset.id).read_text(encoding="utf-8"))
    saved = document["provenance"]
    saved["fetched_at"] = datetime.fromisoformat(saved["fetched_at"])
    provenance = replace(Provenance(**saved), source="snapshot")
    records = parse.convert_times(document["records"], dataset.timezone, parse.time_fields(dataset.roles))
    return Pull(records, provenance)


def newest_days(records: list[dict], dataset: Dataset) -> list[dict]:
    """The rows of the newest `window.days` days that the data holds."""
    name, days = dataset.roles.get("time"), dataset.window.get("days")
    times = [r[name] for r in records if isinstance(r.get(name), datetime)]
    if not days or not times:
        return records
    since = max(times).date() - timedelta(days=days - 1)
    return [r for r in records if isinstance(r.get(name), datetime) and r[name].date() >= since]


def synthetic_pull(dataset: Dataset, now: datetime) -> Pull:
    from mock import datasets as synthetic  # only synthetic mode needs it

    body, content_type = synthetic.render(dataset.id, synthetic.rows(dataset.id, now))
    records = parse.parse(body, content_type, dataset.timezone, parse.time_fields(dataset.roles))
    meta = None
    if (dataset.paging or {}).get("style") == "tail":
        meta = json.loads(body)["meta"]
        if dataset.window.get("hours"):
            records = parse.newest_hours(records, dataset.roles, dataset.window["hours"])
        records = parse.spread(records, dataset.roles)
    if dataset.roles.get("missing_value") is not None:
        records, meta = parse.drop_sentinels(newest_days(records, dataset), dataset.roles)
    provenance = Provenance(
        dataset.id, dataset.asset_id, None, None, now, meta=meta, rows=len(records), pages=1,
        source="synthetic", test_data=True,
    )
    return Pull(records, provenance)


class Store:
    def __init__(
        self,
        settings: Settings,
        registry: Registry,
        connector: Connector | None = None,
        now: Callable[[], datetime] | None = None,
    ):
        self.settings = settings
        self.registry = registry
        self.connector = connector
        if connector is None and settings.mode == "live":
            try:
                self.connector = Connector(settings, today=now)
            except Exception as error:
                log.warning("cannot create the Connector client (%s)", type(error).__name__)
        self._now = now or (lambda: datetime.now(UTC))
        self._entries: dict[str, Entry] = {}
        self._tried: dict[str, datetime] = {}
        self._ranges: dict[tuple, tuple[datetime, Entry]] = {}

    def get(self, dataset_id: str) -> Entry:
        """The cached entry, refreshed when its time to live has passed."""
        dataset = self.registry.get(dataset_id)
        if dataset is None:
            return Entry(dataset_id, "unavailable", error="unknown dataset")
        entry = self._entries.get(dataset_id)
        if entry is not None:
            wait = dataset.ttl_seconds
            if entry.status != "ok":  # retry sooner, but not on every question
                wait = min(wait, RETRY_AFTER_SECONDS)
            if self._now() - self._tried[dataset_id] < timedelta(seconds=wait):
                return entry
        return self.refresh(dataset_id)

    def get_range(self, dataset_id: str, start: datetime, end: datetime) -> Entry:
        """The records of [start, end). Live mode asks for exactly these; if that fails,
        and in the other modes, they are cut from the usual copy."""
        dataset = self.registry.get(dataset_id)
        if dataset is None:
            return Entry(dataset_id, "unavailable", error="unknown dataset")
        key = (dataset_id, start, end)
        cached = self._ranges.get(key)
        if cached and self._now() - cached[0] < timedelta(seconds=dataset.ttl_seconds):
            return cached[1]

        def inside(records: list[dict]) -> list[dict]:
            name = dataset.roles.get("time") or "time"
            return [r for r in records if not isinstance(r.get(name), datetime) or start <= r[name] < end]

        if self.settings.mode == "live" and self.connector is not None:
            try:
                stamp = "%Y-%m-%dT%H:%M:%SZ"
                paging = {**(dataset.direct_paging or {}), "max_pages": RANGE_PAGES}
                managed = {**(dataset.paging or {}), "max_pages": RANGE_PAGES}
                pull = self.connector.pull(
                    replace(dataset, direct_paging=paging, paging=managed),
                    filters={"from_time": start.astimezone(UTC).strftime(stamp),
                             "to_time": end.astimezone(UTC).strftime(stamp)})
                entry = Entry(dataset_id, "ok", inside(pull.records), pull.provenance)
                self._ranges = {key: (self._now(), entry)}  # one period at a time
                return entry
            except Exception as error:
                log.warning("%s: period not fetched (%s)", dataset_id, type(error).__name__)
        entry = self.get(dataset_id)
        return replace(entry, records=inside(entry.records))

    def refresh(self, dataset_id: str) -> Entry:
        dataset = self.registry.get(dataset_id)
        if dataset is None:
            return Entry(dataset_id, "unavailable", error="unknown dataset")
        previous = self._entries.get(dataset_id)
        try:
            pull = self._load(dataset)
            entry = Entry(dataset_id, "ok", pull.records, pull.provenance)
        except Exception as error:
            safe = isinstance(error, (ConnectorError, parse.ParseError))
            message = str(error) if safe else type(error).__name__
            log.warning("%s: not refreshed: %s", dataset_id, message)
            if previous is not None and previous.provenance is not None:
                entry = replace(previous, status="stale", error=message)
            else:
                entry = self._last_snapshot(dataset, message)
                if entry.status == "unavailable":
                    entry.no_access = isinstance(error, NoAccess)
        self._entries[dataset_id] = entry
        self._tried[dataset_id] = self._now()
        return entry

    def _last_snapshot(self, dataset: Dataset, message: str) -> Entry:
        """With nothing in memory (as after a restart), a failed live pull uses the saved copy."""
        if self.settings.mode == "live":
            try:
                pull = load_snapshot(self.settings.data_dir, dataset)
                return Entry(dataset.id, "stale", pull.records, pull.provenance, message)
            except FileNotFoundError:
                pass
            except Exception as error:
                log.warning("%s: snapshot not read (%s)", dataset.id, type(error).__name__)
        return Entry(dataset.id, "unavailable", error=message)

    def _lookup_ids(self, dataset: Dataset) -> set[str]:
        found = set()
        for source, field_name in lookup.sources(dataset):
            found |= lookup.ids_in(self.get(source).records, field_name)
        return found

    def _load(self, dataset: Dataset) -> Pull:
        if self.settings.mode == "synthetic":
            return synthetic_pull(dataset, self._now())
        if self.settings.mode == "replay":
            return load_snapshot(self.settings.data_dir, dataset)
        if self.connector is None:
            raise ConnectorError("no Connector client")
        if dataset.lookup:
            pull = lookup.pull(self.connector, dataset, self._lookup_ids(dataset), self.settings.data_dir)
        else:
            pull = self.connector.pull(dataset)
        save_snapshot(self.settings.data_dir, pull)
        return pull
