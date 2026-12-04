"""Synthetic TEST DATA for the pilot datasets (docs/PLAN.md section 8).

Datasets are keyed by the registry's stable id. rows() gives plain rows and
render() writes them in that dataset's wire format. Everything is seeded and
relative to `now`. Needs the standard library only.
"""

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
AIR_SENSORS = (101, 102, 103, 104, 105)
TRAFFIC_COUNTERS = (201, 202, 203, 204)
AIR_STEP_MINUTES = 15
SILENT_SENSOR = 103
SILENT_DAYS_AGO = (10, 7)  # silent from 10 days ago until 7 days ago
NEGATIVE_SENSOR = 102
STUCK_SENSOR = 104  # its pm1 stays the same for STUCK_HOURS
STUCK_HOURS = 8
STUCK_PM1 = 3.3
DUPLICATE_COUNTER = 202  # one hour of its counts appears twice
OUTLIER_FIELD = "SYN-F01"  # one impossible-looking but not impossible air temperature
OUTLIER_TEMPERATURE = 58.0
CROPS = {"cotton": 14, "maize": 12, "wheat": 5}
VEHICLES = 400
CLUJ_AIR_DAYS = 60
SILENT_CAR_PARK = 4  # reports "NA"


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


# --- Murska Sobota -----------------------------------------------------------


DISTRICT_IDS = (5410, 5411, 5412, 5413, 5414)
STREET_IDS = tuple(range(25, 31))


SETTLEMENT_IDS = tuple(range(1, 13))


def _settlements(rng, now):
    names = ["Bakovci", "Brezje", "Polana", "Lipa", "Središče", "Gaj", "Log", "Brod", "Polje", "Hrib", "Dol", "Vrh"]
    return [{"id": i, "naziv": f"SYN {n}", "ulice": i <= 5} for i, n in zip(SETTLEMENT_IDS, names)]


def _districts(rng, now):
    names = ["Sever", "Vzhod", "Jug", "Zahod", "Center"]
    return [{"id": i, "naziv": f"SYN {n}"} for i, n in zip(DISTRICT_IDS, names)]


def _district_shapes() -> list[dict]:
    """Four squares around the centre and a fifth to the north, away from every sensor."""
    lat, lon = MS_CENTRE
    size = 0.02
    corners = [(lon - size, lat), (lon, lat), (lon, lat - size), (lon - size, lat - size), (lon, lat + size)]
    return [{"type": "MultiPolygon", "coordinates": [_square(x, y, size)]} for x, y in corners]


def _streets(rng, now):
    names = ["Glavna", "Lipova", "Cvetna", "Mlinska", "Šolska", "Vrtna"]
    return [{"id": i, "naziv": f"SYN {n} ulica", "naselje": "SYN Bakovci"} for i, n in zip(STREET_IDS, names)]


def _street_shapes() -> list[dict]:
    lat, lon = MS_CENTRE
    out = []
    for i in range(len(STREET_IDS)):
        y = round(lat - 0.012 + 0.005 * i, 5)
        out.append({"type": "MultiLineString", "coordinates": [[[lon - 0.015, y], [lon, y + 0.001], [lon + 0.015, y]]]})
    return out


def _utc_text(moment: datetime, fraction: bool = False) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + (".1234567Z" if fraction else "Z")


def _air_measurements(rng, now):
    """Evening peak (heating-like), one silent sensor, one negative value, o3 and no2 mostly empty."""
    rows = []
    silent_from, silent_to = (now - timedelta(days=d) for d in SILENT_DAYS_AGO)
    hours = _hours(now, HISTORY_DAYS)
    negative_at = hours[-5 * 24]
    stuck_from = hours[-12 * 24]
    stuck_to = stuck_from + timedelta(hours=STUCK_HOURS)
    for number, hour in enumerate(hours):
        local = hour.astimezone(SI)
        peak = 38 if 18 <= local.hour <= 22 else 12 if local.hour in (7, 8) else 0
        for step in range(0, 60, AIR_STEP_MINUTES):
            moment = hour + timedelta(minutes=step)
            if moment > now:
                break
            for i, sensor in enumerate(AIR_SENSORS, start=1):
                pm10 = round(18 + peak + 3 * i + rng.uniform(-4, 4), 1)
                pm25 = round(pm10 * 0.65, 1)
                pm1 = round(pm10 * 0.4, 1)
                if sensor == SILENT_SENSOR and silent_from <= moment < silent_to:
                    continue
                if sensor == NEGATIVE_SENSOR and moment == negative_at:
                    pm10 = -4.0
                if sensor == STUCK_SENSOR and stuck_from <= moment < stuck_to:
                    pm1 = STUCK_PM1
                old = number < 48  # the gases were only filled in long ago
                rows.append({"time": _utc_text(moment, step == 30), "entity_id": sensor, "pm1": pm1, "pm10": pm10,
                             "pm25": pm25, "o3": round(rng.uniform(20, 60), 1) if old else None,
                             "no2": round(rng.uniform(5, 30), 1) if old else None})
    return rows


def _traffic_count(rng, now):
    rows = []
    hours = _hours(now, HISTORY_DAYS)
    for hour in hours:
        local = hour.astimezone(SI)
        rush = 260 if local.hour in (7, 8, 15, 16) else 0
        day = 120 if 6 <= local.hour <= 20 else 15
        weekend = 0.55 if local.weekday() >= 5 else 1.0
        for counter in TRAFFIC_COUNTERS:
            rows.append({"time": _utc_text(hour), "entity_id": counter,
                         "count": int((day + rush) * weekend + rng.randint(0, 20))})
            if hour == hours[-3 * 24] and counter == DUPLICATE_COUNTER:
                rows.append(dict(rows[-1]))
    return rows


SI_BIKE_IDS = tuple(range(9001, 9022))


def _get_geo(rng, now):
    """What the lookup knows: a point per sensor and counter, a shape per district and street."""
    rows = []
    for entity in AIR_SENSORS + TRAFFIC_COUNTERS:
        lat, lon = _point(rng, MS_CENTRE)
        rows.append({"entity_id": entity, "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    for ids, found in ((DISTRICT_IDS, _district_shapes()), (STREET_IDS, _street_shapes())):
        rows += [{"entity_id": i, "geometry": shape} for i, shape in zip(ids, found)]
    for number in (*SI_BIKE_IDS, *SETTLEMENT_IDS):
        lat, lon = _point(rng, MS_CENTRE)
        rows.append({"entity_id": number, "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    return rows


def _si_bikes(rng, now):
    """As the Portal serves it: id, "municipality - place" and the number of docks."""
    rows = []
    for i, number in enumerate(SI_BIKE_IDS, start=1):
        town = "Murska Sobota" if i <= 12 else ("SYN Beltinci" if i <= 17 else "SYN Radenci")
        rows.append({"id": str(number), "name": f"{town} - SYN postaja {i}", "totalSlotNumber": rng.choice([6, 8, 10])})
    return rows


# --- Cluj-Napoca -------------------------------------------------------------


def _vehicles(rng, now):
    """As the Portal serves it; every 10th vehicle is not on a route."""
    rows = []
    for i in range(1, VEHICLES + 1):
        lat, lon = _point(rng, CLUJ_CENTRE, 0.05)
        seen = now.astimezone(UTC) - timedelta(seconds=rng.randint(0, 90))
        route = None if i % 10 == 0 else rng.randint(1, 40)
        rows.append({
            "id": 1000 + i, "label": str(500 + i), "latitude": lat, "longitude": lon,
            "timestamp": seen.strftime("%Y-%m-%dT%H:%M:%SZ"), "speed": rng.randint(0, 50), "route_id": route,
            "trip_id": None if route is None else f"{route}_{rng.randint(0, 1)}",
            "vehicle_type": rng.choice([0, 3, 11]),
            "bike_accessible": rng.choice(["BIKE_ACCESSIBLE", "BIKE_INACCESSIBLE"]),
            "wheelchair_accessible": rng.choice(["WHEELCHAIR_ACCESSIBLE", "WHEELCHAIR_INACCESSIBLE"]),
        })
    return rows


def _parking(rng, now):
    """As the Portal serves it: text coordinates, "NA" for no reading, local time without a zone."""
    rows = []
    for i, name in enumerate(["Centru", "Gară", "Parc", "Arenă", "Piață"], start=1):
        lat, lon = _point(rng, CLUJ_CENTRE)
        capacity = rng.choice([80, 150, 300])
        free = rng.randint(0, capacity)
        updated = (now - timedelta(seconds=rng.randint(5, 60))).astimezone(RO)
        details = {f"{way}{minutes}min": str(rng.randint(0, 9)) for minutes in (5, 10, 15) for way in ("in", "out")}
        if i == SILENT_CAR_PARK:
            free, details = "NA", dict.fromkeys(details, "NA")
        details["actualizare"] = updated.strftime("%Y-%m-%d %H:%M:%S")
        rows.append({"denumire": f"SYN Parcare {name}", "lat": str(lat), "lon": str(lon), "capacitate": capacity,
                     "locuri_libere": free, "detalii": details})
    return rows


def _clujbike(rng, now):
    """Every value is text; no timestamp. Stations 3 and 7 are empty, 12 is not active."""
    rows = []
    for i in range(1, 13):
        lat, lon = _point(rng, CLUJ_CENTRE)
        docks = rng.choice([12, 16, 20])
        service = rng.randint(0, 2)
        bikes = 0 if i in (3, 7) else rng.randint(1, docks - service)
        rows.append({"Id": str(80 + i), "Statie": f"SYN Stația {i}", "Nr_porti_cu_bicicleta": str(bikes),
                     "Nr_porti_fara_bicicleta": str(docks - service - bikes), "Nr_porti_service": str(service),
                     "IsActive": "0" if i == 12 else "1", "Longitude": str(lon), "Latitude": str(lat)})
    return rows


def _cluj_air(rng, now):
    """One city-wide mean per day, as text; lower at weekends."""
    today = now.astimezone(RO).date()
    rows = []
    for back in range(CLUJ_AIR_DAYS, 0, -1):
        day = today - timedelta(days=back)
        level = 18 if day.weekday() >= 5 else 28
        stamp = datetime(day.year, day.month, day.day, 14, tzinfo=RO).isoformat()
        rows.append({"sensorId": "-1", "stamp": stamp, "type": "pm10", "value": str(level + rng.randint(-4, 4))})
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


GREEK_CROPS = {"cotton": "Βαμβάκι", "maize": "Αραβόσιτος", "wheat": "Σιτάρι"}
NO_AREA = (2025, "SYN-F30")  # this row has no area
INCOMPLETE = (2025, "SYN-F31")  # this season's irrigation record is incomplete


def _short_name(field_id: str) -> str:
    return f"SYN-PL{field_id.removeprefix('SYN-F')}.1"


def _field_row(year: int, f: dict, crop_yield: float) -> dict:
    """The keys that the yield and irrigation rows share."""
    area = None if (year, f["field_id"]) == NO_AREA else f["area"]
    return {"fieldId": f["field_id"], "fieldUuid": _short_name(f["field_id"]), "year": year,
            "dbProject": f["project"], "crop": GREEK_CROPS[f["crop"]], "normalizedCrop": f["crop"],
            "varieties": "SYN variety", "product": "SYN product", "areaStremma": area,
            "areaSource": "declared" if area else None, "polygonAreaStremma": round(f["area"] * 1.02, 1),
            "areaDiscrepancy": f["field_id"] == "SYN-F02", "yieldKgPerStremma": round(crop_yield, 1),
            "yieldKg": round(crop_yield * f["area"])}


def _crop_yield(rng, now):
    return [_field_row(year, f, y) for year, f, _, y in _field_years()]


def _irrigation(rng, now):
    rows = []
    for year, f, water, crop_yield in _field_years():
        total = water * f["area"]
        events = [{"eventIndex": n, "date": date(year, month, 15).isoformat(), "volumeM3": round(total / 4, 1)}
                  for n, month in enumerate((5, 6, 7, 8), start=1)]
        complete = (year, f["field_id"]) != INCOMPLETE
        rows.append({**_field_row(year, f, crop_yield), "seasonStart": date(year, 5, 1).isoformat(),
                     "seasonEnd": date(year, 9, 15).isoformat(), "targetEventCount": 4, "efficiency": 0.8,
                     "status": "complete" if complete else "incomplete",
                     "reason": None if complete else "SYN missing events",
                     "seasonalTotals": {"et0Mm": 700, "etcMm": 520, "rainMm": 110, "effectiveRainMm": 80,
                                        "volumeM3": round(total, 1)},
                     "events": events})
    return rows


def coverage(data: list[dict]) -> dict:
    return {"fields": len({r["fieldId"] for r in data}), "rowsWithoutArea": sum(r["areaStremma"] is None for r in data),
            "rowsWithAreaDiscrepancy": sum(r["areaDiscrepancy"] for r in data)}


# Only RAINMM and WINDSPEEDKMH are known real names; the others are made up for the mock.
SOIL_MEASURES = {"soil_moisture": (18, 32), "soil_temperature": (6, 12)}
METEO_MEASURES = {"air_temperature": (4, 16), "RAINMM": (0, 2), "WINDSPEEDKMH": (0, 25)}
SOIL_DAYS = 7


def _soil_fields() -> list[dict]:
    return _fields()[::5][:6]


def _meteo_node(index: int) -> int:
    return max(index, 1)  # the first two fields share one meteo node


def _soil_weather(rng, now):
    """Hourly means, oldest first; timestamp is the UTC start of the hour."""
    fields, hours = _soil_fields(), _hours(now, SOIL_DAYS)
    outlier_at = hours[-24]
    rows = []
    for hour in hours:
        meteo: dict = {}
        for i, f in enumerate(fields):
            node = _meteo_node(i)
            if node not in meteo:
                meteo[node] = {k: round(rng.uniform(*span), 2) for k, span in METEO_MEASURES.items()}
            values = {**{k: round(rng.uniform(*span), 2) for k, span in SOIL_MEASURES.items()}, **meteo[node]}
            if hour == outlier_at and f["field_id"] == OUTLIER_FIELD:
                values["air_temperature"] = OUTLIER_TEMPERATURE
            rows.append({"timestamp": hour.strftime("%Y-%m-%dT%H:%M:%SZ"), "field_id": f["field_id"],
                         "measurements": values})
    return rows


def soil_meta(rows: list[dict], total: int, offset: int, limit: int) -> dict:
    """The envelope's meta. `rows` are all of the rows, for the period."""
    names = [*SOIL_MEASURES, *METEO_MEASURES]
    sources = [
        {"field_id": f["field_id"], "field_uuid": _short_name(f["field_id"]),
         "agro": {"device": f"SYN-A{i}", "node": i}, "meteo": {"device": "SYN-M", "node": _meteo_node(i)},
         "availableMeasurements": names,
         "prefecture": None if i == 5 else {"slug": f["prefecture"].lower(), "name": f["prefecture"]}}
        for i, f in enumerate(_soil_fields())
    ]
    following = offset + limit
    return {
        "start": rows[0]["timestamp"] if rows else None, "end": rows[-1]["timestamp"] if rows else None,
        "interval": "1h", "aggregation": "mean", "timestampMeaning": "UTC start of the hour",
        "total": total, "limit": limit, "offset": offset, "nextOffset": following if following < total else None,
        "measurements": names, "sources": sources, "coverage": {}, "missingValues": "absent keys",
        "units": "native source units",
        "sharedSources": "fields assigned the same source share measurements; these are not independent sensors",
    }


def _soil_envelope(rows):
    return _json({"data": rows, "meta": soil_meta(rows, len(rows), 0, 1000)})


GREEK_STATIONS = ("kozani", "patra_2", "volos_1")
GREEK_AIR_END = datetime(2025, 12, 31, 23)
GREEK_AIR_DAYS = 60
NO_READING = -9999


def _greek_air(rng, now):
    """Hourly, oldest first, ending in 2025; local times without a zone; every 50th pm10 is -9999."""
    rows = []
    for back in range(GREEK_AIR_DAYS * 24 - 1, -1, -1):
        moment = (GREEK_AIR_END - timedelta(hours=back)).strftime("%Y-%m-%d %H:%M:%S")
        for station in GREEK_STATIONS:
            pm10 = round(rng.uniform(15, 35), 1)
            rows.append({"date-time": moment, "field_id": station,
                         "pm10": NO_READING if len(rows) % 50 == 7 else pm10, "pm25": round(rng.uniform(8, 20), 1),
                         "o3": round(rng.uniform(20, 60), 1), "no2": round(rng.uniform(5, 30), 1)})
    return rows


# --- Wire formats ------------------------------------------------------------


def _json(value) -> tuple[bytes, str]:
    return json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8"


def _nested(*keys):
    def render(rows):
        value = rows
        for key in reversed(keys):
            value = {key: value}
        return _json(value)

    return render


# id: (row generator, wire format)
DATASETS = {
    "moms-settlements": (_settlements, _json),
    "moms-city-districts": (_districts, _json),
    "moms-streets": (_streets, _json),
    "moms-air-qualkity-measurements": (_air_measurements, _json),
    "moms-traffic-count": (_traffic_count, _json),
    "moms-get-geo": (_get_geo, _json),
    "bike-hire-docking-stations": (_si_bikes, _json),
    "ctp-cluj-live-vehicle-positions": (_vehicles, _json),
    "cluj-parking": (_parking, _json),
    "clujbike-stations": (_clujbike, _json),
    "cluj-airquality-history": (_cluj_air, _json),
    "gr-crop-yield": (_crop_yield, _nested("data")),
    "gr-irrigation": (_irrigation, _nested("data")),
    "gr-soil-weather": (_soil_weather, _soil_envelope),
    "gr-air-quality-v2": (_greek_air, _json),
}


def rows(dataset_id: str, now: datetime | None = None) -> list[dict]:
    """All rows of one dataset. `now` must be time-zone-aware."""
    generator, _ = DATASETS[dataset_id]
    return generator(random.Random(dataset_id), now or datetime.now(UTC))


def render(dataset_id: str, data: list[dict]) -> tuple[bytes, str]:
    """(body, content type) in the dataset's wire format."""
    return DATASETS[dataset_id][1](data)
