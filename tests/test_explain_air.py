import json
import math
import random
from datetime import UTC, datetime, timedelta

from mock import datasets
from rosetta.insights.air import explain_air
from tests.connector_helpers import NOW
from tests.insights_helpers import library

MS, CLUJ = "moms-air-qualkity-measurements", "cluj-airquality-history"
GEO, DISTRICTS, STREETS = "moms-get-geo", "moms-city-districts", "moms-streets"
COUNTS = "moms-traffic-count"


def metres(a, b) -> float:
    x = (b[1] - a[1]) * math.cos(math.radians(a[0])) * 111_195
    return math.hypot(x, (b[0] - a[0]) * 111_195)


def positions() -> dict:
    """(latitude, longitude) of every sensor and counter, as Get Geo answers."""
    return {r["entity_id"]: tuple(reversed(r["geometry"]["coordinates"]))
            for r in datasets.rows(GEO, NOW) if r["geometry"]["type"] == "Point"}


def expected_district(lat, lon) -> str:
    """The mock's four squares around the centre, worked out without the geometry code."""
    centre_lat, centre_lon = datasets.MS_CENTRE
    if lat >= centre_lat:
        return "SYN Sever" if lon < centre_lon else "SYN Vzhod"
    return "SYN Zahod" if lon < centre_lon else "SYN Jug"


def expected_street(lat, lon) -> tuple[str, float]:
    """The nearest street, by sampling points along every line."""
    names = {r["id"]: r["naziv"] for r in datasets.rows(STREETS, NOW)}
    found = []
    for row in datasets.rows(GEO, NOW):
        if row["entity_id"] not in names:
            continue
        line = row["geometry"]["coordinates"][0]
        for (x1, y1), (x2, y2) in zip(line, line[1:]):
            found += [(metres((lat, lon), (y1 + (y2 - y1) * t / 500, x1 + (x2 - x1) * t / 500)),
                       names[row["entity_id"]]) for t in range(501)]
    distance, name = min(found)
    return name, distance


def test_districts_streets_and_worst_place():
    places = positions()
    facts = explain_air(library(), "murska-sobota")["facts"]
    assert len(facts["sensors"]) == 5
    for sensor in facts["sensors"]:
        here = places[int(sensor["sensor"])]
        assert sensor["district"] == expected_district(*here)
        street, distance = expected_street(*here)
        assert sensor["street"] == street and abs(sensor["street_distance_m"] - distance) <= 3
    # The mock adds 3 µg/m³ per sensor number, so the fifth is the worst.
    assert facts["worst_place"]["name"] == "sensor 105" == facts["sensors"][0]["name"]
    assert facts["worst_place"]["district"] == facts["sensors"][0]["district"]
    closest = min(datasets.TRAFFIC_COUNTERS, key=lambda c: metres(places[105], places[c]))
    assert facts["worst_place"]["nearest_traffic_counter"]["name"] == f"counter {closest}"


def test_a_sensor_outside_the_districts_and_a_missing_shape():
    far = [{**r, "geometry": {"type": "Point", "coordinates": [16.5, 46.9]}} if r["entity_id"] == 105 else r
           for r in datasets.rows(GEO, NOW)]
    facts = explain_air(library({GEO: far}), "ms")["facts"]
    assert facts["worst_place"]["district"] == "outside the five city districts"
    unknown = [{**r, "geometry": None} if r["entity_id"] == 5414 else r for r in far]
    assert explain_air(library({GEO: unknown}), "ms")["facts"]["worst_place"]["district"] is None


def test_planted_causes():
    ms = explain_air(library(), "Murska Sobota")
    assert ms["status"] == "ok" and ms["labels"] == ["TEST DATA"]
    cause = ms["facts"]["likely_cause"]
    assert cause["category"] == "heating" and cause["text"].startswith("Most consistent with")
    assert cause["confidence"] in ("low", "medium") and "does not prove" in cause["caveat"]
    assert ms["facts"]["peak_hours_text"] == "18:00–23:00"
    assert ms["facts"]["traffic"]["supports_traffic"] is False
    cluj = explain_air(library(), "cluj")["facts"]  # one value a day: no daily pattern to read
    assert cluj["likely_cause"]["category"] == "unclear" and cluj["likely_cause"]["confidence"] == "low"
    assert "does not point" in cluj["likely_cause"]["text"] and cluj["peak_hours_text"] is None
    assert cluj["traffic"] is None and cluj["worst_place"] is None and cluj["values_are"] == "one city-wide value per day"
    assert any(e["indicator"] == "traffic counts" and "no traffic counts" in e["finding"]
               for e in cluj["likely_cause"]["evidence"])
    assert [s["dataset_id"] for s in explain_air(library(), "cluj")["sources"]] == [CLUJ]
    assert len(ms["sources"]) == 5
    json.dumps(ms)


def test_yesterday_is_judged_on_the_weeks_before_it():
    facts = explain_air(library(), "ms", "yesterday")["facts"]
    assert facts["period_text"] == "3 December 2026" and facts["pm10"]["days_with_data"] == 1
    assert facts["likely_cause"]["based_on"] == "6 November 2026 to 3 December 2026"
    assert facts["likely_cause"]["category"] == "heating"
    rows = [r for r in datasets.rows(MS, NOW) if "2026-12-02T23" <= r["time"] < "2026-12-03T23"]
    assert facts["pm10"]["max"] == max(r["pm10"] for r in rows)
    assert facts["pm10"]["mean"] == round(sum(r["pm10"] for r in rows) / len(rows), 1)


def test_coverage_reports_the_silent_sensor():
    coverage = explain_air(library(), "ms")["facts"]["coverage"]
    assert coverage["sensors_listed"] == coverage["sensors_reporting"] == 5
    assert coverage["longest_gaps"][0]["sensor"] == "sensor 103"
    assert coverage["longest_gaps"][0]["length"] == "3 days"
    during = (NOW - timedelta(days=9)).date().isoformat()
    silent = explain_air(library(), "ms", during)["facts"]["coverage"]
    assert silent["silent_sensors"] == ["sensor 103"] and silent["share_of_expected_readings_percent"] == 80


def made(level, days=28, sensors=("A", "B", "C"), temperature=None, noise=1.0, seed=1):
    """level(local-ish hour, day number, moment) -> PM10, on 28 days ending now."""
    rng = random.Random(seed)
    start = datetime(2026, 11, 5, 23, tzinfo=UTC)  # midnight in Ljubljana
    rows = []
    for h in range(days * 24):
        moment = start + timedelta(hours=h)
        for sensor in sensors:
            row = {"entity_id": sensor, "time": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "pm10": round(level(h % 24, h // 24, moment) + rng.uniform(-noise, noise), 2)}
            if temperature:
                row["temperature"] = temperature(h // 24)
            rows.append(row)
    return rows


def cause_of(rows, **extra) -> dict:
    return explain_air(library({MS: rows, **extra}), "ms")["facts"]["likely_cause"]


def test_colder_days_raise_the_confidence_in_heating():
    cold = made(lambda hour, day, m: (50 if 19 <= hour <= 22 else 15) + (10 if day % 2 else 0),
                temperature=lambda day: -5 if day % 2 else 6)
    cause = cause_of(cold)
    assert (cause["category"], cause["confidence"]) == ("heating", "medium")
    assert "colder days" in cause["text"]


def test_traffic_counts_that_follow_the_air():
    def shape(hour, day, moment):
        if hour not in (7, 8, 16, 17):
            return 10
        return 30 if moment.weekday() >= 5 else 60

    air = made(shape)
    counts = [{"entity_id": "T1", "time": r["time"], "count": int(r["pm10"]) * 5}
              for r in made(shape, sensors=("x",), noise=0)]
    result = explain_air(library({MS: air, COUNTS: counts}), "ms")["facts"]
    assert result["traffic"]["supports_traffic"] is True and result["traffic"]["strength"] in ("moderate", "strong")
    assert result["likely_cause"]["category"] == "traffic"
    assert result["likely_cause"]["confidence"] == "medium"
    # The same peaks with counts that do not follow them: no more than low confidence in anything.
    flat = [{**c, "count": 100 + i % 5} for i, c in enumerate(counts)]
    other = cause_of(air, **{COUNTS: flat})
    assert other["category"] in ("regional", "unclear") and other["confidence"] == "low"


def test_regional_and_unclear():
    rng = random.Random(7)
    waves = [rng.uniform(5, 60) for _ in range(28 * 24)]
    together = made(lambda hour, day, m: waves[day * 24 + hour], noise=1)
    assert cause_of(together)["category"] == "regional"
    apart = made(lambda hour, day, m: 20.0, noise=4)
    cause = cause_of(apart)
    assert (cause["category"], cause["confidence"]) == ("unclear", "low")
    assert "does not point" in cause["text"]


def test_missing_context_datasets():
    result = explain_air(library(broken=[GEO, DISTRICTS, STREETS, COUNTS]), "ms")
    facts = result["facts"]
    assert result["status"] == "ok" and facts["available"]
    assert len(facts["unavailable_datasets"]) == 4
    assert facts["worst_place"]["district"] is None and facts["worst_place"]["name"] == "sensor 105"
    assert facts["traffic"]["available"] is False and facts["likely_cause"]["category"] == "heating"
    assert len([n for n in facts["notes"] if "left out" not in n]) == 3
    gone = explain_air(library(broken=[MS]), "ms")
    assert not gone["facts"]["available"] and "not available" in gone["facts"]["note"]


def test_geojson_sensors_and_districts_under_other_names():
    sensors = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [16.15, 46.65]},
         "properties": {"sensor_id": "urn:x:A", "NAZIV": "Postaja A"}}]}
    districts = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"NAZIV": "Center"}, "geometry": {"type": "Polygon", "coordinates": [
            [[16.1, 46.6], [16.2, 46.6], [16.2, 46.7], [16.1, 46.7], [16.1, 46.6]]]}}]}
    rows = made(lambda *a: 30, sensors=("A",), days=3)
    facts = explain_air(library({MS: rows, GEO: sensors, DISTRICTS: districts}), "ms")["facts"]
    assert facts["worst_place"]["name"] == "Postaja A" and facts["worst_place"]["district"] == "Center"


def test_unknown_city_and_empty_period():
    assert explain_air(library(), "Ljubljana")["status"] == "error"
    empty = explain_air(library(), "ms", "2020")["facts"]
    assert not empty["available"] and "The data runs from 6 November 2026" in empty["note"]


def test_traffic_that_ended_before_the_period():
    """The counts stop weeks ago: say when, and judge the cause from the daily pattern alone."""
    old = [r for r in datasets.rows(COUNTS, NOW) if r["time"] < "2026-11-20"]
    facts = explain_air(library({COUNTS: old}), "ms", "yesterday")["facts"]
    assert facts["traffic"]["available"] is False and facts["traffic"]["data_ends"] == "20 November 2026"
    assert "traffic data ends on 20 November 2026" in facts["traffic"]["finding"]
    cause = facts["likely_cause"]
    assert cause["text"].startswith("Most consistent with home heating") and cause["confidence"] == "low"
    assert [e["indicator"] for e in cause["evidence"]] == ["time of day", "traffic counts"]
