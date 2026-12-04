import json
from datetime import UTC, datetime, timedelta
from statistics import median

import pytest

from mock import datasets
from rosetta.cards import build_card, profile, quality
from rosetta.catalog.registry import Dataset
from rosetta.config import get_settings
from rosetta.connector.edc import Provenance
from rosetta.store import Entry, Store
from tests.connector_helpers import NOW, REGISTRY, Rig, WIRED, served

# Every flag the mock plants, and nothing else: (dataset, type, field).
PLANTED = {
    ("moms-air-qualkity-measurements", "gap", "time"),
    ("moms-air-qualkity-measurements", "stuck", "pm1"),
    ("moms-air-qualkity-measurements", "impossible", "pm10"),
    ("moms-traffic-count", "duplicate", "entity_id"),
    ("gr-soil-weather", "outlier", "air_temperature"),
    ("bike-hire-docking-stations", "missing", "availability"),
    ("moms-air-qualkity-measurements", "missing", "o3"),
    ("moms-air-qualkity-measurements", "missing", "no2"),
    # One Greek row has no area, and one season is incomplete.
    ("gr-crop-yield", "missing", "areaStremma"), ("gr-crop-yield", "missing", "areaSource"),
    ("gr-irrigation", "missing", "areaStremma"), ("gr-irrigation", "missing", "areaSource"),
    ("gr-irrigation", "missing", "reason"),
    # One car park is not reporting.
    ("cluj-parking", "missing", "locuri_libere"),
    *(("cluj-parking", "missing", f"detalii.{way}{minutes}min") for minutes in (5, 10, 15) for way in ("in", "out")),
}


def synthetic_cards(now=NOW) -> dict[str, dict]:
    store = Store(get_settings({}), REGISTRY, now=lambda: now)
    return {d.id: build_card(d, store.get(d.id), now) for d in REGISTRY}


@pytest.fixture(scope="module")
def cards():
    return synthetic_cards()


def made(records, kind="readings", **extra) -> dict:
    """The card for hand-made records."""
    dataset = Dataset(
        id="syn-test", pilot="si", title="SYN test", kind=kind, persona="", default_lang="sl",
        timezone="Europe/Ljubljana", asset_id="syn-test", **extra,
    )
    provenance = Provenance("syn-test", "syn-test", None, None, NOW, source="synthetic", test_data=True)
    return build_card(dataset, Entry("syn-test", "ok", records, provenance), NOW)


def flags(card, kind=None):
    return [f for f in card["quality"]["flags"] if kind in (None, f["type"])]


def field(card, name):
    return next(f for f in card["fields"] if f["name"] == name)


def hourly(count, **values):
    """Hourly records for one sensor; each value is a function of the hour."""
    start = NOW - timedelta(hours=count)
    return [
        {"sensor_id": "SYN-1", "time": start + timedelta(hours=h), **{k: v(h) for k, v in values.items()}}
        for h in range(count)
    ]


# --- Every mock dataset ------------------------------------------------------


def test_every_dataset_has_a_card(cards):
    assert set(cards) == set(datasets.DATASETS) | {"gr-air-quality-v2"}
    unwired = cards.pop("gr-air-quality-v2") if "gr-air-quality-v2" in cards else None
    if unwired:
        assert unwired["status"] == "unavailable" and "to be confirmed" in unwired["error"]
        cards["gr-air-quality-v2"] = unwired
    for dataset_id, card in cards.items():
        if dataset_id == "gr-air-quality-v2":
            continue
        assert card["status"] == "ok", dataset_id
        assert card["rows"] == len(datasets.rows(dataset_id, NOW))
        assert card["fields"] and card["labels"] == ["TEST DATA"]
        assert card["quality"]["overall"] in ("ok", "warning", "poor")
        json.dumps(card, allow_nan=False)


def test_every_dataset_has_a_card_through_the_connector():
    rig = Rig()
    store = Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW)
    for dataset in WIRED:
        card = build_card(dataset, store.get(dataset.id), NOW)
        assert card["status"] == "ok", dataset.id
        assert card["rows"] == len(served(dataset.id))
        assert card["labels"] == ["TEST DATA"]  # mock data stays labelled in live mode
        assert card["provenance"]["source"] == "connector"
        assert card["provenance"]["agreement_id"] == f"syn-agreement-{dataset.id}"


@pytest.mark.parametrize("hours", [0, 7, 13, 30, 61, 150])
def test_only_the_planted_problems_are_flagged(hours):
    found = {
        (dataset_id, f["type"], f["field"])
        for dataset_id, card in synthetic_cards(NOW + timedelta(hours=hours)).items()
        for f in flags(card)
    }
    assert found == PLANTED
    assert {kind for _, kind, _ in PLANTED} == set(quality.FLAG_TYPES)


def test_silent_sensor_and_negative_value(cards):
    card = cards["moms-air-qualkity-measurements"]
    [gap] = flags(card, "gap")
    assert gap["entities"] == [str(datasets.SILENT_SENSOR)]
    assert gap["examples"][0]["length"].startswith("3 days")
    [impossible] = flags(card, "impossible")
    assert impossible["field"] == "pm10" and impossible["count"] == 1
    assert impossible["examples"][0]["value"] == -4.0
    assert impossible["entities"] == [str(datasets.NEGATIVE_SENSOR)]
    assert card["quality"]["overall"] == "warning"


def test_stuck_duplicate_outlier_and_missing(cards):
    [stuck] = flags(cards["moms-air-qualkity-measurements"], "stuck")
    assert stuck["entities"] == [str(datasets.STUCK_SENSOR)]
    assert f"{datasets.STUCK_HOURS * 60 // datasets.AIR_STEP_MINUTES} identical values" in stuck["message"]
    [duplicate] = flags(cards["moms-traffic-count"], "duplicate")
    assert duplicate["count"] == 1 and duplicate["entities"] == [str(datasets.DUPLICATE_COUNTER)]
    [outlier] = flags(cards["gr-soil-weather"], "outlier")
    assert outlier["examples"][0]["value"] == datasets.OUTLIER_TEMPERATURE
    assert outlier["entities"] == [datasets.OUTLIER_FIELD]
    [missing] = flags(cards["bike-hire-docking-stations"], "missing")
    assert "availability" in missing["message"]
    assert not flags(cards["clujbike-stations"])


def test_summaries(cards):
    air = cards["moms-air-qualkity-measurements"]
    assert air["entities"] == {"field": "entity_id", "count": 5}
    assert air["usual_interval"] == {"seconds": 900, "text": "15 minutes"}
    assert air["freshness"]["age_seconds"] == 0
    assert air["period"]["end"] == "2026-12-04T10:30:00+01:00"  # local time of the pilot
    assert air["relations"][0]["field_found"]
    crop = cards["gr-crop-yield"]
    assert crop["period"]["text"] == "2020 to 2025"
    assert crop["entities"] == {"field": "fieldId", "count": 31}
    cluj = cards["cluj-airquality-history"]
    assert (cluj["roles"]["variable"], cluj["roles"]["value"]) == ("type", "value")


def test_field_types(cards):
    types = {name: field(cards["cluj-parking"], name)["type"] for name in
             ("denumire", "lat", "lon", "capacitate", "detalii.actualizare")}
    assert types == {"denumire": "text", "lat": "latitude", "lon": "longitude", "capacitate": "integer",
                     "detalii.actualizare": "datetime"}
    assert field(cards["moms-get-geo"], "geometry")["type"] == "geometry"
    vehicle = field(cards["ctp-cluj-live-vehicle-positions"], "vehicle_type")
    assert vehicle["type"] == "category"
    assert vehicle["codes"] == {} and vehicle["unexplained_codes"] == ["0", "11", "3"]  # never guessed
    assert field(cards["gr-irrigation"], "events[].volumeM3")["type"] == "number"


# --- Conversions -------------------------------------------------------------


def test_stremma_conversion(cards):
    rows = datasets.rows("gr-crop-yield", NOW)
    found = {c["field"]: c for c in cards["gr-crop-yield"]["conversions"]}
    assert set(found) == {"areaStremma", "polygonAreaStremma", "yieldKgPerStremma"}  # total kg is not converted
    areas = [r["areaStremma"] for r in rows if r["areaStremma"]]
    area = found["areaStremma"]
    assert area["to_unit"] == "ha"
    assert area["min"] == pytest.approx(min(areas) / 10)
    assert area["max"] == pytest.approx(max(areas) / 10)
    yields = [r["yieldKgPerStremma"] for r in rows]
    converted = found["yieldKgPerStremma"]
    assert converted["to_unit"] == "t/ha"
    assert converted["median"] == pytest.approx(median(yields) / 100, abs=0.001)


def test_units_are_never_guessed():
    assert profile.stremma_unit("field_area_stremma") == "stremma"
    assert profile.stremma_unit("areaStremmata") == "stremma"
    assert profile.stremma_unit("yieldPerStremmaKg") == "kg/stremma"
    assert profile.stremma_unit("yield_per_stremma") is None  # the mass unit is not stated
    assert profile.stremma_unit("water_m3_per_stremma") is None
    assert profile.stremma_unit("total_yield_kg") is None
    assert profile.stremma_unit("area") is None
    assert profile.stremma_unit("area", "stremma") == "stremma"
    assert profile.stremma_unit("apodosi", "kg/stremma") == "kg/stremma"
    assert profile.stremma_unit("area_stremma", "ha") is None  # the registry wins
    factors = {"stremma_ha": 0.1, "kg_per_stremma_to_t_per_ha_divisor": 100}
    assert profile.convert(25, "stremma", factors) == (2.5, "ha")
    assert profile.convert(450, "kg/stremma", factors) == (4.5, "t/ha")
    assert profile.convert(25, "stremma", {}) is None


def test_conversion_needs_the_context_pack():
    records = [{"area_stremma": 25.0}]
    assert made(records, kind="annual")["conversions"] == []


# --- Data that is not the mock's ---------------------------------------------


def test_other_names_and_formats():
    start = datetime(2026, 11, 1, tzinfo=UTC)
    records = [
        {"stationCode": f"A{s}", "measuredAt": int((start + timedelta(hours=h)).timestamp()),
         "PM2.5": str(-1.0 if (s, h) == (1, 3) else 10 + (h * 7 + s) % 11),
         "relativeHumidity": 140 if (s, h) == (2, 5) else 50 + h % 13}
        for s in (1, 2) for h in range(48) if not (s == 2 and 20 <= h < 30)
    ]
    card = made(records, roles={"entity": "stationCode"})
    assert card["roles"]["time"] == "measuredAt" and card["roles"]["time_type"] == "datetime"
    assert field(card, "PM2.5")["type"] == "number"  # numbers sent as text
    assert {f["field"] for f in flags(card, "impossible")} == {"PM2.5", "relativeHumidity"}
    assert flags(card, "gap")[0]["entities"] == ["A2"]


def test_long_format_rules_follow_the_measurement_type():
    records = [
        {"station": "S1", "stamp": f"2026-11-01T{h:02d}:00:00Z", "parameter": name, "reading": -5 if h == 4 else h + 1}
        for h in range(12) for name in ("pm10", "temperature")
    ]
    card = made(records)
    [impossible] = flags(card, "impossible")  # a negative temperature is possible
    assert impossible["field"] == "pm10"


def test_a_sensor_that_stopped_is_a_gap():
    records = [
        {"sensor_id": s, "time": NOW - timedelta(hours=h), "pm10": 10 + h % 7}
        for s in ("A", "B") for h in range(48) if not (s == "B" and h < 12)
    ]
    [gap] = flags(made(records), "gap")
    assert gap["entities"] == ["B"] and "since" in gap["message"]


def test_over_capacity():
    records = [{"id": i, "capacity": 10, "free_spaces": 12 if i == 2 else 3} for i in range(5)]
    [flag] = flags(made(records, kind="live"), "impossible")
    assert flag["field"] == "free_spaces" and "above capacity" in flag["message"]


def test_occupancy_may_be_a_percentage():
    records = [{"id": i, "capacity": 80, "occupancy": 95} for i in range(5)]
    assert not flags(made(records, kind="live"), "impossible")
    card = made(records, kind="live", fields={"occupancy": {"unit": "spaces"}})
    assert flags(card, "impossible")[0]["count"] == 5


def test_events_and_depths_are_not_duplicates():
    events = [{"field_id": "SYN-F1", "year": 2024, "date": f"2024-0{m}-15", "water_m3": 10} for m in (5, 6, 7)]
    assert not flags(made(events, kind="annual"), "duplicate")
    assert flags(made(events + events[:1], kind="annual"), "duplicate")[0]["count"] == 1
    depths = [{"field_id": "SYN-F1", "time": NOW, "depth_cm": d, "moisture": 20} for d in (10, 30, 60)]
    assert not flags(made(depths), "duplicate")


def test_one_sparse_column_does_not_make_the_data_poor():
    records = hourly(40, pm10=lambda h: 10 + h % 9, pm25=lambda h: 5 + h % 7,
                     rain=lambda h: 1 if h == 3 else None)
    assert made(records)["quality"]["overall"] == "warning"
    records = hourly(40, pm10=lambda h: 10 if h < 5 else None)
    assert made(records)["quality"]["overall"] == "poor"


def test_stuck_needs_six_and_zero_counts_are_normal():
    card = made(hourly(40, temperature=lambda h: 7.5 if 10 <= h < 15 else h % 9,
                       vehicles=lambda h: 0 if 20 <= h < 32 else h + 1))
    assert not flags(card, "stuck")
    card = made(hourly(40, temperature=lambda h: 7.5 if 10 <= h < 16 else h % 9))
    assert len(flags(card, "stuck")) == 1


def test_a_daily_peak_is_not_an_outlier():
    peaky = hourly(240, pm10=lambda h: (60 if h % 24 in (18, 19, 20, 21) else 20) + h % 5)
    assert not flags(made(peaky), "outlier")
    spiked = hourly(240, pm10=lambda h: 900 if h == 100 else 20 + h % 5)
    assert flags(made(spiked), "outlier")[0]["count"] == 1


def test_partly_empty_fields_and_poor_data():
    card = made(hourly(40, pm10=lambda h: None if h < 4 else 10 + h % 9))
    [missing] = flags(card, "missing")
    assert missing["count"] == 4 and "10.0%" in missing["message"]
    assert card["quality"]["overall"] == "warning"
    card = made(hourly(40, pm10=lambda h: -1 if h < 10 else 10 + h % 9))
    assert card["quality"]["overall"] == "poor"


def test_context_pack_adds_meaning_unit_limits_and_codes():
    records = hourly(20, level=lambda h: h, kind_code=lambda h: h % 2)
    card = made(records, fields={"level": {"meaning": "SYN level", "unit": "m", "max": 17}},
                codes={"kind_code": {0: "SYN zero"}})
    assert (field(card, "level")["meaning"], field(card, "level")["unit"]) == ("SYN level", "m")
    assert flags(card, "impossible")[0]["count"] == 2
    code = field(card, "kind_code")
    assert code["codes"] == {"0": "SYN zero"} and code["unexplained_codes"] == ["1"]


def test_odd_records_do_not_break_the_card():
    records = [
        {"a": 1, "b": {"c": {"d": {"e": {"f": 1}}}}, "t": "not a time"},
        {"a": "x", "b": None, "extra": [[1, 2], [3, 4]], "t": float("nan")},
        {"a": [], "b": [{"c": None}, 5], "t": 10**30, "time": "2026-13-45"},
        {},
    ]
    for kind in ("readings", "annual", "live", "geo", "stations", "metadata"):
        json.dumps(made(records, kind=kind), allow_nan=False, default=str)
    empty = made([])
    assert empty["rows"] == 0 and empty["quality"]["overall"] == "poor"


def test_unavailable_dataset_has_a_card_that_says_so():
    dataset = REGISTRY.get("cluj-parking")
    card = build_card(dataset, Entry(dataset.id, "unavailable", error="HTTP 500"), NOW)
    assert card["status"] == "unavailable" and card["error"] == "HTTP 500"
    assert card["quality"] == {"overall": "unknown", "flags": []}
    assert card["rows"] == 0 and card["fields"] == []
