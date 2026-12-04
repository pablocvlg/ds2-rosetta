import json
import logging
import os
from datetime import timedelta
from pathlib import Path

from mock import datasets
from rosetta.config import get_settings
from rosetta.store import Store, snapshot_path
from tests.connector_helpers import NOW, REGISTRY, Rig, WIRED, served


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


def live_store(**options):
    rig = Rig(**options)
    clock = Clock()
    return rig, clock, Store(rig.settings, rig.registry, rig.connector, now=clock)


def test_one_failing_dataset_leaves_the_others():
    rig, _, store = live_store()
    rig.mock.broken_data.add("cluj-parking")
    statuses = {d.id: store.get(d.id).status for d in WIRED}
    assert statuses.pop("cluj-parking") == "unavailable"
    assert set(statuses.values()) == {"ok"}
    assert "HTTP 500" in store.get("cluj-parking").error


def test_last_good_copy_is_kept_as_stale():
    rig, clock, store = live_store()
    good = store.get("cluj-parking")
    rig.mock.broken_data.add("cluj-parking")
    assert store.get("cluj-parking") is good  # still within its time to live
    clock.now += timedelta(seconds=61)
    stale = store.get("cluj-parking")
    assert stale.status == "stale"
    assert stale.records == good.records and stale.provenance == good.provenance
    calls = len(rig.mock.requests)
    assert store.get("cluj-parking") is stale  # no retry on every question
    assert len(rig.mock.requests) == calls
    rig.mock.broken_data.clear()
    clock.now += timedelta(seconds=61)
    assert store.get("cluj-parking").status == "ok"


def test_one_snapshot_per_dataset_overwritten():
    rig, _, store = live_store()
    store.refresh("moms-streets")
    path = snapshot_path(rig.settings.data_dir, "moms-streets")
    first = json.loads(path.read_text())["provenance"]["transfer_id"]
    rig.mock.expire_tokens()
    store.refresh("moms-streets")
    assert json.loads(path.read_text())["provenance"]["transfer_id"] != first
    assert [p.name for p in path.parent.iterdir()] == ["moms-streets.json"]


def test_replay_reads_snapshots_and_says_so():
    rig, _, store = live_store()
    live = store.get("moms-air-qualkity-measurements")
    replay = Store(get_settings({"ROSETTA_MODE": "replay", "ROSETTA_DATA_DIR": str(rig.settings.data_dir)}), REGISTRY)
    entry = replay.get("moms-air-qualkity-measurements")
    assert entry.status == "ok"
    assert entry.provenance.source == "snapshot"
    assert entry.provenance.test_data  # mock data stays TEST DATA
    assert entry.provenance.agreement_id == live.provenance.agreement_id
    assert entry.records == live.records
    assert entry.records[0]["time"].utcoffset() == timedelta(hours=1)
    assert replay.get("moms-streets").status == "unavailable"


def test_failed_snapshot_write_still_counts(monkeypatch, caplog):
    def read_only(*args, **kwargs):
        raise PermissionError("read-only file system")

    monkeypatch.setattr(Path, "write_text", read_only)
    rig, _, store = live_store()
    with caplog.at_level(logging.WARNING):
        entry = store.get("moms-streets")
    assert entry.status == "ok" and entry.records
    assert "snapshot not saved" in caplog.text


def test_synthetic_mode_needs_no_connector_and_saves_nothing():
    settings = get_settings()
    store = Store(settings, REGISTRY, now=lambda: NOW)
    assert store.connector is None
    for dataset in WIRED:
        entry = store.get(dataset.id)
        assert entry.status == "ok", entry.error
        cut = dataset.id in ("gr-air-quality-v2", "gr-soil-weather")  # synthetic keeps the rest whole
        assert len(entry.records) == len(served(dataset.id) if cut else datasets.rows(dataset.id, NOW))
        assert entry.provenance.source == "synthetic" and entry.provenance.test_data
    assert not (settings.data_dir / "snapshots").exists()


def test_live_without_a_connector_url_is_unavailable():
    settings = get_settings({"ROSETTA_MODE": "live", "ROSETTA_DATA_DIR": os.environ["ROSETTA_DATA_DIR"]})
    store = Store(settings, REGISTRY)
    entry = store.get("moms-streets")
    assert entry.status == "unavailable"
    assert "ROSETTA_EDC_MANAGEMENT_URL" in entry.error
    assert store.get("nonsense").status == "unavailable"
