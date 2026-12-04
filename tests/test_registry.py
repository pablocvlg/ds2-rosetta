from zoneinfo import ZoneInfo

from mock import datasets
from rosetta.catalog.registry import PILOT_ZONES, load_registry

REGISTRY = "config/datasets.yaml"


def test_shipped_registry_is_complete():
    registry = load_registry(REGISTRY)
    assert registry.problems == []
    assert len(registry) == 15
    assert set(registry.datasets) == set(datasets.DATASETS) | {"gr-air-quality-v2"}
    assert not registry.get("gr-air-quality-v2").wired
    assert len({d.asset_id for d in registry}) == 15
    for dataset in registry:
        assert dataset.timezone == PILOT_ZONES[dataset.pilot]
        assert dataset.default_lang == {"gr": "el", "si": "sl", "ro": "ro"}[dataset.pilot]
        assert dataset.persona
        assert dataset.ttl_seconds == (60 if dataset.kind == "live" else 3600)
        ZoneInfo(dataset.timezone)


def test_context_pack_values():
    registry = load_registry(REGISTRY)
    assert registry.get("gr-crop-yield").conversions["stremma_m2"] == 1000
    assert registry.get("cluj-airquality-history").reference["pm10_eu_daily_limit_ug_m3"] == 50
    assert registry.get("ctp-cluj-live-vehicle-positions").codes == {}
    assert {registry.get(i).paging["style"] for i in ("gr-crop-yield", "gr-irrigation", "gr-soil-weather")} == {
        "page", "offset", "next"
    }
    for dataset in registry:
        for relation in dataset.relations:
            assert relation["to"] in registry.datasets


def test_missing_or_broken_file_gives_empty_registry(tmp_path):
    assert len(load_registry(tmp_path / "absent.yaml")) == 0
    for text in ("datasets: [", "", "datasets: nonsense", "- a\n- b\n"):
        path = tmp_path / "broken.yaml"
        path.write_text(text)
        registry = load_registry(path)
        assert len(registry) == 0
        assert registry.problems


def test_bad_entries_are_skipped(tmp_path):
    path = tmp_path / "datasets.yaml"
    path.write_text(
        """datasets:
  - {id: good, pilot: si, title: Good, kind: geo}
  - {id: good, pilot: si, title: Duplicate, kind: geo}
  - {id: same-asset, pilot: si, title: T, kind: geo, access: {asset_id: good}}
  - {id: pilot, pilot: xx, title: T, kind: geo}
  - {id: kind, pilot: si, title: T, kind: nonsense}
  - {id: zone, pilot: si, title: T, kind: geo, timezone: Mars/Olympus}
  - {id: paging, pilot: si, title: T, kind: geo, access: {paging: {style: magic}}}
  - {id: access, pilot: si, title: T, kind: geo, access: text}
  - {pilot: si, title: No id, kind: geo}
  - just text
"""
    )
    registry = load_registry(path)
    assert list(registry.datasets) == ["good"]
    assert len(registry.problems) == 9
    good = registry.get("good")
    assert good.asset_id == "good"
    assert good.timezone == "Europe/Ljubljana"
