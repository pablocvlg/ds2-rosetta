import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import correlation, mean
from zoneinfo import ZoneInfo

import pytest

from mock import datasets

NOW = datetime(2026, 12, 4, 9, 30, tzinfo=UTC)
SI = ZoneInfo("Europe/Ljubljana")
RO = ZoneInfo("Europe/Bucharest")


def when(text: str) -> datetime:
    return datetime.fromisoformat(text)


@pytest.mark.parametrize("dataset_id", datasets.DATASETS)
def test_same_now_same_data(dataset_id):
    first = datasets.rows(dataset_id, NOW)
    assert first
    assert first == datasets.rows(dataset_id, NOW)
    body, content_type = datasets.render(dataset_id, first)
    assert body and content_type


@pytest.mark.parametrize(
    "dataset_id",
    [
        "moms-settlements", "moms-city-districts", "moms-streets", "bike-hire-docking-stations", "cluj-parking", "clujbike-stations",
    ],
)
def test_names_are_marked_synthetic(dataset_id):
    for row in datasets.rows(dataset_id, NOW):
        assert row.get("properties", row).get("naziv", row.get("denumire", row.get("Statie", row.get("properties", row).get("name")))).startswith("SYN")


def hourly_profile(rows, time_key, value_key, zone):
    by_hour = {}
    for row in rows:
        by_hour.setdefault(when(row[time_key]).astimezone(zone).hour, []).append(row[value_key])
    return {hour: mean(values) for hour, values in by_hour.items()}


def test_air_peaks_and_overlap():
    si = datasets.rows("moms-air-qualkity-measurements", NOW)
    ro = datasets.rows("cluj-airquality-history", NOW)
    si_profile = hourly_profile(si, "time", "pm10", SI)
    assert max(si_profile, key=si_profile.get) in range(18, 23)
    assert len(ro) == datasets.CLUJ_AIR_DAYS == len({r["stamp"][:10] for r in ro})
    assert all(r["sensorId"] == "-1" and r["type"] == "pm10" and isinstance(r["value"], str) for r in ro)
    start = max(min(when(r["time"]) for r in si), min(when(r["stamp"]) for r in ro))
    end = min(max(when(r["time"]) for r in si), max(when(r["stamp"]) for r in ro))
    assert end - start > timedelta(days=20)


def test_silent_sensor_and_one_negative_value():
    rows = datasets.rows("moms-air-qualkity-measurements", NOW)
    times = sorted(when(r["time"]) for r in rows if r["entity_id"] == datasets.SILENT_SENSOR)
    longest = max(b - a for a, b in zip(times, times[1:]))
    assert timedelta(days=3) <= longest <= timedelta(days=3, hours=1)
    negative = [r for r in rows if r["pm10"] < 0 or r["pm25"] < 0]
    assert [r["entity_id"] for r in negative] == [datasets.NEGATIVE_SENSOR]


def test_water_and_yield():
    yields = datasets.rows("gr-crop-yield", NOW)
    irrigation = {(r["year"], r["fieldId"]): r for r in datasets.rows("gr-irrigation", NOW)}
    fields = {}
    for row in yields:
        water = irrigation[row["year"], row["fieldId"]]["seasonalTotals"]["volumeM3"] / row["polygonAreaStremma"]
        crop = fields.setdefault(row["normalizedCrop"], {})
        crop.setdefault(row["fieldId"], []).append((water, row["yieldKgPerStremma"]))
    assert {crop: len(v) for crop, v in fields.items()} == datasets.CROPS
    assert datasets.CROPS["wheat"] < 8

    def per_field(crop):
        pairs = [(mean(w for w, _ in v), mean(y for _, y in v)) for v in fields[crop].values()]
        return correlation(*zip(*pairs), method="ranked")

    assert per_field("cotton") > 0.9
    assert abs(per_field("maize")) < 0.4
    assert {r["year"] for r in yields} == set(range(2020, 2026))


def test_bikes():
    cluj = datasets.rows("clujbike-stations", NOW)
    assert Counter(r["Nr_porti_cu_bicicleta"] == "0" for r in cluj)[True] >= 2
    assert all(isinstance(v, str) for r in cluj for v in r.values())
    for feature in datasets.rows("bike-hire-docking-stations", NOW):
        assert not any("available" in key for key in feature["properties"])


def test_vehicles_and_live_freshness():
    vehicles = datasets.rows("ctp-cluj-live-vehicle-positions", NOW)
    assert len(vehicles) == 400
    assert all(timedelta(0) <= NOW - when(v["timestamp"]) <= timedelta(minutes=2) for v in vehicles)


def test_real_formats():
    """The Murska Sobota datasets as the Portal serves them."""
    air = datasets.rows("moms-air-qualkity-measurements", NOW)
    assert set(air[0]) == {"time", "entity_id", "pm1", "pm10", "pm25", "o3", "no2"}
    assert all(isinstance(r["entity_id"], int) and r["time"].endswith("Z") for r in air)
    assert any("." in r["time"] for r in air) and sum(r["o3"] is None for r in air) > len(air) * 0.8
    assert [r["time"][:19] for r in air] == sorted(r["time"][:19] for r in air)  # oldest first
    assert set(datasets.rows("moms-traffic-count", NOW)[0]) == {"time", "entity_id", "count"}
    # Both UTC and local offsets appear elsewhere.
    assert datasets.rows("gr-soil-weather", NOW)[0]["timestamp"].endswith("Z")
