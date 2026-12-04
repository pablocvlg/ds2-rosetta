"""What the map shows: only records with real coordinates, each with its values and age."""

from datetime import timedelta

from rosetta.cards import profile
from rosetta.insights import air, geo, mobility
from rosetta.insights.common import Loaded, Session, cell, configured, key_text, link_key, name_field, r1, tool

RECENT = timedelta(hours=24)  # an older air reading is shown grey


def air_level(value: float | None, who: float | None, eu: float | None) -> str:
    """ok below the WHO guideline, warning up to the EU limit, over above it; none without a value."""
    if value is None or who is None or eu is None:
        return "none"
    return "over" if value > eu else "warning" if value >= who else "ok"


def _age(session: Session, moment) -> int | None:
    return None if moment is None else max(0, round((session.now - moment).total_seconds()))


def _item(position, name: str, **values) -> dict:
    return {"lat": position[0], "lon": position[1], "name": name, **values}


@tool
def air_sensors(session: Session) -> dict:
    """Each Murska Sobota sensor's latest PM10, at the place moms-get-geo gives."""
    readings = session.load(air.CITIES["murska-sobota"]["readings"])
    pm10 = air.series(readings, "pm10")
    if pm10 is None:
        return {"items": [], "without_position": 0}
    sensors, _ = air.sensor_places(session.load("moms-get-geo"), readings, pm10.points)
    limits = air.limits_for(readings)
    comparable = air.unit_status(pm10)[0]
    latest = {p.entity: p for p in pm10.points}  # the points are in time order
    items, without = [], 0
    for entity, point in latest.items():
        sensor = sensors[entity]
        if sensor.position is None:
            without += 1
            continue
        recent = session.now - point.moment <= RECENT
        level = air_level(point.value, limits.get("pm10_who_24h"), limits.get("pm10_eu_daily_mean"))
        items.append(_item(sensor.position, sensor.name, pm10=r1(point.value),
                           level=level if recent and comparable else "none", age_seconds=_age(session, point.moment)))
    return {"items": items, "without_position": without,
            "who": limits.get("pm10_who_24h"), "eu": limits.get("pm10_eu_daily_mean")}


@tool
def district_outlines(session: Session) -> dict:
    """The outer ring of each city district moms-get-geo has a shape for, as [latitude, longitude]."""
    districts, places = session.load("moms-city-districts"), session.load("moms-get-geo")
    if not (districts.ok and places.ok):
        return {"rings": []}
    shapes = {key_text(cell(places, places.table.roles.entity, row)): cell(places, places.table.roles.geometry, row)
              for row in range(places.table.rows)}
    rings = []
    for row in range(districts.table.rows):
        key = key_text(cell(districts, districts.table.roles.entity, row))
        shape = shapes.get(link_key(key, shapes))
        if not isinstance(shape, dict):
            continue
        for polygon in geo._polygons(shape):
            ring = [(v[1], v[0]) for v in polygon[0]] if polygon else []
            if len(ring) >= 3 and all(geo.valid(*v) for v in ring):
                rings.append(ring)
    return {"rings": rings}


def _lookup_positions(session: Session) -> dict:
    places = session.load("moms-get-geo")
    if not places.ok:
        return {}
    out = {}
    for row in range(places.table.rows):
        position = geo.location(places, row)
        if position:
            out[key_text(cell(places, places.table.roles.entity, row))] = position
    return out


def _stations(session: Session, loaded: Loaded, columns: dict, positions: dict) -> tuple[list, int]:
    """(place, position) of each active station or car park, its row's time, and how many have no position."""
    if not loaded.ok:
        return [], 0
    rows = mobility._latest_rows(loaded)
    times = profile.times(loaded.table)
    entity = loaded.table.roles.entity
    found, without = [], 0
    for row, place in zip(rows, mobility.places(loaded, columns)):
        if not place.active:
            continue
        position = place.position
        if position is None and positions:
            position = positions.get(link_key(key_text(cell(loaded, entity, row)), positions))
        if position is None:
            without += 1
        else:
            found.append((place, position, times[row]))
    return found, without


def _ages(session: Session, loaded: Loaded, moment) -> dict:
    """The record's own age, else (data with no timestamp) the time since it was fetched."""
    own = _age(session, moment)
    if own is not None:
        return {"age_seconds": own, "age_is_fetch": False}
    return {"age_seconds": _age(session, loaded.entry.provenance.fetched_at), "age_is_fetch": True}


def _bike_layer(session: Session, dataset_id: str, positions: dict) -> dict:
    loaded = session.load(dataset_id)
    columns = mobility.bike_columns(loaded) if loaded.ok else {}
    found, without = _stations(session, loaded, columns, positions)
    items = [_item(position, place.name, bikes=place.values.get("bikes"), docks_free=place.values.get("docks_free"),
                   docks=place.values.get("capacity"), **_ages(session, loaded, moment))
             for place, position, moment in found]
    return {"items": items, "without_position": without}


@tool
def ms_bikes(session: Session) -> dict:
    return _bike_layer(session, "bike-hire-docking-stations", _lookup_positions(session))


@tool
def cluj_bikes(session: Session) -> dict:
    return _bike_layer(session, "clujbike-stations", {})


@tool
def car_parks(session: Session) -> dict:
    loaded = session.load("cluj-parking")
    columns = mobility.parking_columns(loaded) if loaded.ok else {}
    found, without = _stations(session, loaded, columns, {})
    items = []
    for place, position, moment in found:
        park = mobility._park(place)
        items.append(_item(position, place.name, free=park["free"], capacity=park["capacity"],
                           **_ages(session, loaded, moment)))
    return {"items": items, "without_position": without}


@tool
def buses(session: Session) -> dict:
    """Vehicles on a route, at their latest position."""
    loaded = session.load("ctp-cluj-live-vehicle-positions")
    if not loaded.ok:
        return {"items": [], "without_position": 0}
    route, label = configured(loaded, "route"), name_field(loaded)
    times = profile.times(loaded.table)
    items, without = [], 0
    for row in mobility._latest_rows(loaded):
        number = key_text(cell(loaded, route, row))
        if not number:
            continue
        position = geo.location(loaded, row)
        if position is None:
            without += 1
            continue
        items.append(_item(position, key_text(cell(loaded, label, row)), route=number,
                           **_ages(session, loaded, times[row])))
    return {"items": items, "without_position": without}


LAYERS = {"air": air_sensors, "ms_bikes": ms_bikes, "parking": car_parks, "cluj_bikes": cluj_bikes, "buses": buses,
          "areas": district_outlines}


def map_layers(library) -> dict:
    return {name: layer(library) for name, layer in LAYERS.items()}
