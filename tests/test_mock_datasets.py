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
        "moms-settlements", "moms-city-districts", "moms-streets", "moms-air-quality-sensors",
        "moms-traffic-counters", "bike-hire-docking-stations", "cluj-parking", "clujbike-stations",
    ],
)
def test_names_are_marked_synthetic(dataset_id):
    for row in datasets.rows(dataset_id, NOW):
        assert row.get("properties", row)["name"].startswith("SYN")


def hourly_profile(rows, time_key, value_key, zone):
    by_hour = {}
    for row in rows:
        by_hour.setdefault(when(row[time_key]).astimezone(zone).hour, []).append(row[value_key])
    return {hour: mean(values) for hour, values in by_hour.items()}


def test_air_peaks_and_overlap():
    si = datasets.rows("moms-air-qualkity-measurements", NOW)
    ro = datasets.rows("cluj-airquality-history", NOW)
    si_profile = hourly_profile(si, "time", "pm10", SI)
    ro_profile = hourly_profile(ro, "stamp", "value", RO)
    assert max(si_profile, key=si_profile.get) in range(18, 23)
    assert max(ro_profile, key=ro_profile.get) in (7, 8, 9, 16, 17, 18)
    assert ro_profile[8] > ro_profile[20] + 10
    start = max(min(when(r["time"]) for r in si), min(when(r["stamp"]) for r in ro))
    end = min(max(when(r["time"]) for r in si), max(when(r["stamp"]) for r in ro))
    assert end - start > timedelta(days=20)


def test_silent_sensor_and_one_negative_value():
    rows = datasets.rows("moms-air-qualkity-measurements", NOW)
    times = sorted(when(r["time"]) for r in rows if r["sensor_id"] == datasets.SILENT_SENSOR)
    longest = max(b - a for a, b in zip(times, times[1:]))
    assert timedelta(days=3) <= longest <= timedelta(days=3, hours=1)
    negative = [r for r in rows if r["pm10"] < 0 or r["pm25"] < 0]
    assert [r["sensor_id"] for r in negative] == [datasets.NEGATIVE_SENSOR]


def test_water_and_yield():
    yields = datasets.rows("gr-crop-yield", NOW)
    irrigation = {(r["year"], r["field_id"]): r for r in datasets.rows("gr-irrigation", NOW)}
    fields = {}
    for row in yields:
        water = irrigation[row["year"], row["field_id"]]["allocated_water_m3"] / row["field_area_stremma"]
        crop = fields.setdefault(row["crop_type"], {})
        crop.setdefault(row["field_id"], []).append((water, row["yield_per_stremma_kg"]))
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
    assert Counter(r["bikes_available"] == 0 for r in cluj)[True] >= 2
    assert all(0 <= r["bikes_available"] <= r["docks_total"] for r in cluj)
    for feature in datasets.rows("bike-hire-docking-stations", NOW):
        assert not any("available" in key for key in feature["properties"])


def test_vehicles_and_live_freshness():
    vehicles = datasets.rows("ctp-cluj-live-vehicle-positions", NOW)
    assert len(vehicles) == 400
    assert all(timedelta(0) <= NOW - when(v["timestamp"]) <= timedelta(minutes=2) for v in vehicles)


def test_formats_differ():
    body, content_type = datasets.render("moms-traffic-count", datasets.rows("moms-traffic-count", NOW))
    assert body.startswith(b"\xef\xbb\xbf") and "charset=utf-8" in content_type
    header, first = body.decode("utf-8-sig").splitlines()[:2]
    assert header == "counter_id;time;vehicles;avg_speed_kmh"
    assert "," in first.split(";")[3]
    ngsi, _ = datasets.render("moms-air-qualkity-measurements", datasets.rows("moms-air-qualkity-measurements", NOW)[:1])
    assert json.loads(ngsi)[0]["pm10"]["type"] == "Property"
    # Both UTC and local offsets appear, plus naive local times in the CSV.
    assert datasets.rows("gr-soil-weather", NOW)[0]["timestamp"].endswith("Z")
    assert datasets.rows("moms-air-qualkity-measurements", NOW)[0]["time"].endswith("+01:00")
