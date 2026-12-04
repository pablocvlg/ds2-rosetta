"""Synthetic TEST DATA for all 15 pilot datasets (docs/PLAN.md section 8).

Datasets are keyed by the registry's stable id. rows() gives plain rows and
render() writes them in that dataset's wire format. Everything is seeded and
relative to `now`. Needs the standard library only.
"""

import csv
import io
import json
import random
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

SI = ZoneInfo("Europe/Ljubljana")
RO = ZoneInfo("Europe/Bucharest")
GR = ZoneInfo("Europe/Athens")

MS_CENTRE = (46.662, 16.166)
CLUJ_CENTRE = (46.770, 23.590)

HISTORY_DAYS = 28
YEARS = range(2020, 2026)
SILENT_SENSOR = "SYN-AQ-3"
SILENT_DAYS_AGO = (10, 7)  # silent from 10 days ago until 7 days ago
NEGATIVE_SENSOR = "SYN-AQ-2"
STUCK_SENSOR = "SYN-AQ-4"  # its temperature stays the same for STUCK_HOURS
STUCK_HOURS = 8
STUCK_TEMPERATURE = 3.3
DUPLICATE_COUNTER = "SYN-TC-2"  # one hour of its counts appears twice
OUTLIER_FIELD = "SYN-F01"  # one impossible-looking but not impossible air temperature
OUTLIER_TEMPERATURE = 58.0
CROPS = {"cotton": 14, "maize": 12, "wheat": 5}
VEHICLES = 400


def _hours(now: datetime, days: int) -> list[datetime]:
    """Whole UTC hours, oldest first, ending at the last full hour before now."""
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    return [end - timedelta(hours=h) for h in range(days * 24 - 1, -1, -1)]


def _point(rng: random.Random, centre, spread=0.012) -> tuple[float, float]:
    return (
        round(centre[0] + rng.uniform(-spread, spread), 5),
        round(centre[1] + rng.uniform(-spread, spread), 5),
    )


def _square(lon: float, lat: float, size: float) -> list:
    return [[[lon, lat], [lon + size, lat], [lon + size, lat + size], [lon, lat + size], [lon, lat]]]


def _feature(geometry_type: str, coordinates, **properties) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": geometry_type, "coordinates": coordinates},
        "properties": properties,
    }


# --- Murska Sobota -----------------------------------------------------------


def _settlements(rng, now):
    names = ["Središče", "Brezje", "Polana", "Lipa"]
    lat, lon = MS_CENTRE
    return [
        _feature("Polygon", _square(lon - 0.06 + 0.04 * i, lat - 0.03, 0.035), id=f"SYN-SET-{i + 1}", name=f"SYN {n}")
        for i, n in enumerate(names)
    ]


def _districts(rng, now):
    lat, lon = MS_CENTRE
    size = 0.02
    corners = {"Sever": (lon - size, lat), "Vzhod": (lon, lat), "Jug": (lon, lat - size), "Zahod": (lon - size, lat - size)}
    features = []
    for i, (name, (x, y)) in enumerate(corners.items()):
        square = _square(x, y, size)
        kind, shape = ("MultiPolygon", [square]) if name == "Zahod" else ("Polygon", square)
        features.append(_feature(kind, shape, id=f"SYN-DIST-{i + 1}", name=f"SYN {name}"))
    return features


def _streets(rng, now):
    lat, lon = MS_CENTRE
    features = []
    for i, name in enumerate(["Glavna", "Lipova", "Cvetna", "Mlinska", "Šolska", "Vrtna"]):
        y = round(lat - 0.012 + 0.005 * i, 5)
        line = [[lon - 0.015, y], [lon, y + 0.001], [lon + 0.015, y]]
        features.append(_feature("LineString", line, id=f"SYN-STR-{i + 1}", name=f"SYN {name} ulica"))
    return features


def _air_sensors(rng, now):
    rows = []
    for i in range(1, 6):
        lat, lon = _point(rng, MS_CENTRE)
        rows.append({"id": f"SYN-AQ-{i}", "name": f"SYN senzor {i}", "latitude": lat, "longitude": lon,
                     "measures": ["pm10", "pm25", "temperature"]})
    return rows


def _air_measurements(rng, now):
    """Evening peak (heating-like), one silent sensor, one negative value."""
    rows = []
    silent_from, silent_to = (now - timedelta(days=d) for d in SILENT_DAYS_AGO)
    hours = _hours(now, HISTORY_DAYS)
    negative_at = hours[-5 * 24]
    stuck = hours[-12 * 24 : -12 * 24 + STUCK_HOURS]
    for hour in hours:
        local = hour.astimezone(SI)
        peak = 38 if 18 <= local.hour <= 22 else 12 if local.hour in (7, 8) else 0
        for i in range(1, 6):
            sensor = f"SYN-AQ-{i}"
            pm10 = round(18 + peak + 3 * i + rng.uniform(-4, 4), 1)
            pm25 = round(pm10 * 0.65, 1)
            temperature = round(2 + 3 * (11 <= local.hour <= 15) + rng.uniform(-1.5, 1.5), 1)
            if sensor == SILENT_SENSOR and silent_from <= hour < silent_to:
                continue
            if sensor == NEGATIVE_SENSOR and hour == negative_at:
                pm10 = -4.0
            if sensor == STUCK_SENSOR and hour in stuck:
                temperature = STUCK_TEMPERATURE
            rows.append({"sensor_id": sensor, "time": local.isoformat(), "pm10": pm10, "pm25": pm25,
                         "temperature": temperature})
    return rows


def _traffic_counters(rng, now):
    rows = []
    for i in range(1, 5):
        lat, lon = _point(rng, MS_CENTRE)
        rows.append({"id": f"SYN-TC-{i}", "name": f"SYN števec {i}", "latitude": lat, "longitude": lon})
    return rows


def _traffic_count(rng, now):
    rows = []
    hours = _hours(now, HISTORY_DAYS)
    for hour in hours:
        local = hour.astimezone(SI)
        rush = 260 if local.hour in (7, 8, 15, 16) else 0
        day = 120 if 6 <= local.hour <= 20 else 15
        weekend = 0.55 if local.weekday() >= 5 else 1.0
        for i in range(1, 5):
            rows.append({
                "counter_id": f"SYN-TC-{i}",
                # Local time without an offset, as many CSV exports write it.
                "time": local.strftime("%d.%m.%Y %H:%M"),
                "vehicles": int((day + rush) * weekend + rng.randint(0, 20)),
                "avg_speed_kmh": round(48 - rush / 20 + rng.uniform(-3, 3), 1),
            })
            if hour == hours[-3 * 24] and rows[-1]["counter_id"] == DUPLICATE_COUNTER:
                rows.append(dict(rows[-1]))
    return rows


def _si_bikes(rng, now):
    features = []
    for i in range(1, 7):
        lat, lon = _point(rng, MS_CENTRE)
        features.append(_feature("Point", [lon, lat], id=f"SYN-MSB-{i}", name=f"SYN postaja {i}", docks=rng.choice([6, 8, 10])))
    return features


# --- Cluj-Napoca -------------------------------------------------------------


def _vehicles(rng, now):
    rows = []
    for i in range(1, VEHICLES + 1):
        lat, lon = _point(rng, CLUJ_CENTRE, 0.05)
        seen = now.astimezone(UTC) - timedelta(seconds=rng.randint(0, 90))
        route = rng.randint(1, 40)
        rows.append({
            "id": 1000 + i, "label": f"SYN-{i:03d}", "latitude": lat, "longitude": lon,
            "speed": rng.randint(0, 50), "timestamp": seen.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "route_id": route, "trip_id": f"SYN-{route}_{rng.randint(0, 1)}_{i}", "vehicle_type": rng.choice([0, 3, 11]),
        })
    return rows


def _parking(rng, now):
    rows = []
    for i, name in enumerate(["Centru", "Gară", "Parc", "Arenă", "Piață"], start=1):
        lat, lon = _point(rng, CLUJ_CENTRE)
        capacity = rng.choice([80, 150, 300])
        updated = (now - timedelta(seconds=rng.randint(5, 60))).astimezone(RO).replace(microsecond=0)
        rows.append({"id": f"SYN-P-{i}", "name": f"SYN Parcare {name}", "location": {"lat": lat, "lon": lon},
                     "capacity": capacity, "free_spaces": rng.randint(0, capacity), "updated": updated.isoformat()})
    return rows


def _clujbike(rng, now):
    rows = []
    for i in range(1, 13):
        lat, lon = _point(rng, CLUJ_CENTRE)
        docks = rng.choice([12, 16, 20])
        bikes = 0 if i in (3, 7) else rng.randint(1, docks)
        reported = (now - timedelta(seconds=rng.randint(5, 60))).astimezone(RO).replace(microsecond=0)
        rows.append({"id": f"SYN-CB-{i}", "name": f"SYN Stația {i}", "lat": lat, "lon": lon, "docks_total": docks,
                     "bikes_available": bikes, "docks_available": docks - bikes, "last_reported": reported.isoformat()})
    return rows


def _cluj_air(rng, now):
    """Rush-hour peaks (traffic-like), lower at weekends; UTC timestamps."""
    sensors = [(f"SYN-PULSE-{i}", _point(rng, CLUJ_CENTRE, 0.02)) for i in range(1, 5)]
    rows = []
    for hour in _hours(now, HISTORY_DAYS):
        local = hour.astimezone(RO)
        rush = 30 if local.hour in (7, 8, 9, 16, 17, 18) else 0
        if local.weekday() >= 5:
            rush *= 0.3
        for sensor, (lat, lon) in sensors:
            rows.append({"sensorId": sensor, "stamp": hour.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": "pm10",
                         "value": round(20 + rush + rng.uniform(-4, 4), 1), "position": f"{lat},{lon}"})
    return rows


# --- Greece ------------------------------------------------------------------


def _fields() -> list[dict]:
    """The same fields for yield, irrigation and soil data."""
    rng = random.Random("fields")
    fields = []
    for crop, count in CROPS.items():
        for _ in range(count):
            number = len(fields) + 1
            fields.append({
                "field_id": f"SYN-F{number:02d}", "crop": crop, "area": round(rng.uniform(15, 80), 1),
                "water": rng.uniform(250, 650),  # m3 per stremma, the field's usual level
                "project": f"SYN-PRJ-{1 + number % 2}", "prefecture": f"SYN Prefecture {1 + number % 2}",
            })
    return fields


def _field_years():
    """(year, field, water per stremma, yield per stremma) with the planted patterns."""
    rng = random.Random("harvest")
    for year in YEARS:
        for f in _fields():
            water = f["water"] + rng.uniform(-20, 20)
            if f["crop"] == "cotton":
                crop_yield = 150 + 0.6 * water + rng.uniform(-15, 15)  # rises with water
            elif f["crop"] == "maize":
                crop_yield = 1100 + rng.uniform(-120, 120)  # no link with water
            else:
                crop_yield = 400 + rng.uniform(-60, 60)
            yield year, f, water, crop_yield


def _crop_yield(rng, now):
    return [
        {"year": year, "db_project": f["project"], "field_id": f["field_id"], "crop_type": f["crop"],
         "field_area_stremma": f["area"], "yield_per_stremma_kg": round(y, 1), "total_yield_kg": round(y * f["area"])}
        for year, f, _, y in _field_years()
    ]


def _irrigation(rng, now):
    rows = []
    for year, f, water, _ in _field_years():
        total = water * f["area"]
        events = [
            {"date": date(year, month, 15).isoformat(), "water_m3": round(total / 4, 1)} for month in (5, 6, 7, 8)
        ]
        rows.append({"year": year, "db_project": f["project"], "field_id": f["field_id"],
                     "season": {"start": date(year, 5, 1).isoformat(), "end": date(year, 9, 15).isoformat()},
                     "irrigation_events": events, "allocated_water_m3": round(total, 1)})
    return rows


def _soil_weather(rng, now):
    types = {"soil_moisture": (18, 32), "soil_temperature": (6, 12), "air_temperature": (4, 16)}
    fields = _fields()[::5][:6]
    hours = _hours(now, 14)
    rows = [
        {"timestamp": hour.strftime("%Y-%m-%dT%H:%M:%SZ"), "field_id": f["field_id"], "prefecture": f["prefecture"],
         "measurement_type": name, "value": round(rng.uniform(low, high), 2)}
        for hour in hours
        for f in fields
        for name, (low, high) in types.items()
    ]
    outlier_at = hours[-2 * 24].strftime("%Y-%m-%dT%H:%M:%SZ")
    for row in rows:
        if (row["timestamp"], row["field_id"], row["measurement_type"]) == (outlier_at, OUTLIER_FIELD, "air_temperature"):
            row["value"] = OUTLIER_TEMPERATURE
    return rows


# --- Wire formats ------------------------------------------------------------


def _json(value) -> tuple[bytes, str]:
    return json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8"


def _geojson(rows):
    body, _ = _json({"type": "FeatureCollection", "features": rows})
    return body, "application/geo+json"


def _ngsi_ld(rows):
    entities = []
    for row in rows:
        entity = {
            "id": f"urn:ngsi-ld:AirQualityObserved:{row['sensor_id']}:{row['time']}",
            "type": "AirQualityObserved",
            "sensor_id": {"type": "Relationship", "object": row["sensor_id"]},
            "dateObserved": {"type": "Property", "value": {"@type": "DateTime", "@value": row["time"]}},
        }
        for name in ("pm10", "pm25", "temperature"):
            entity[name] = {"type": "Property", "value": row[name]}
        entities.append(entity)
    body, _ = _json(entities)
    return body, "application/ld+json"


def _csv_semicolon(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else [], delimiter=";", lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: str(v).replace(".", ",") if isinstance(v, float) else v for k, v in row.items()})
    return out.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"  # starts with a BOM


def _ndjson(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode(), "application/x-ndjson"


def _nested(*keys):
    def render(rows):
        value = rows
        for key in reversed(keys):
            value = {key: value}
        return _json(value)

    return render


# id: (row generator, wire format)
DATASETS = {
    "moms-settlements": (_settlements, _geojson),
    "moms-city-districts": (_districts, _geojson),
    "moms-streets": (_streets, _geojson),
    "moms-air-quality-sensors": (_air_sensors, _nested("data", "sensors")),
    "moms-air-qualkity-measurements": (_air_measurements, _ngsi_ld),
    "moms-traffic-counters": (_traffic_counters, _ndjson),
    "moms-traffic-count": (_traffic_count, _csv_semicolon),
    "bike-hire-docking-stations": (_si_bikes, _geojson),
    "ctp-cluj-live-vehicle-positions": (_vehicles, _json),
    "cluj-parking": (_parking, _nested("result", "parkings")),
    "clujbike-stations": (_clujbike, _nested("stations")),
    "cluj-airquality-history": (_cluj_air, _json),
    "gr-crop-yield": (_crop_yield, _nested("content")),
    "gr-irrigation": (_irrigation, _nested("items")),
    "gr-soil-weather": (_soil_weather, _nested("results")),
}


def rows(dataset_id: str, now: datetime | None = None) -> list[dict]:
    """All rows of one dataset. `now` must be time-zone-aware."""
    generator, _ = DATASETS[dataset_id]
    return generator(random.Random(dataset_id), now or datetime.now(UTC))


def render(dataset_id: str, data: list[dict]) -> tuple[bytes, str]:
    """(body, content type) in the dataset's wire format."""
    return DATASETS[dataset_id][1](data)
