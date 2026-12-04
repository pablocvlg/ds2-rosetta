"""mobility_now and compare_bikes: car parks and bike stations.

A field is used only when its name or the registry says what it holds: free
spaces and available bikes are never guessed from an unclear field.
"""

from dataclasses import dataclass

from rosetta.cards import by_municipality, fetched_freshness, profile
from rosetta.insights import geo
from rosetta.insights.common import Loaded, Session, ToolError, cell, find, key_text, name_field, number, tool

PARKING = "cluj-parking"
CLUJ_BIKES = "clujbike-stations"
SI_BIKES = "bike-hire-docking-stations"
LISTED = 20

CAPACITY_WORDS = {"capacity", "capacitate"}
SPACE_WORDS = {"spaces", "places", "locuri", "docks", "dock", "slots", "stands", "docuri"}
DOCK_WORDS = {"docks", "dock", "slots", "stands", "racks", "docuri", "spots"}
FREE_WORDS = {"free", "available", "avail", "empty", "libere", "disponibile", "vacant"}
AVAILABLE_WORDS = {"free", "available", "avail", "disponibile"}
OCCUPIED_WORDS = {"occupied", "ocupate"}
BIKE_WORDS = {"bikes", "bike", "bicycles", "biciclete", "koles", "kolesa"}
SHARE_WORDS = {"percent", "pct", "percentage", "ratio", "rate"}


# --- Reading a feed ----------------------------------------------------------


@dataclass
class Place:
    name: str
    position: tuple[float, float] | None
    values: dict  # role -> number or None
    active: bool = True


def _capacity(loaded: Loaded) -> str | None:
    return find(
        loaded, "capacity",
        lambda w, j: bool(w & CAPACITY_WORDS) and not w & (FREE_WORDS | OCCUPIED_WORDS | SHARE_WORDS)
        or ("total" in w and bool(w & SPACE_WORDS) and not w & (FREE_WORDS | OCCUPIED_WORDS | BIKE_WORDS)),
    ) or find(loaded, "capacity", lambda w, j: bool(w) and w <= (SPACE_WORDS - {"locuri"}))  # just "docks"


def parking_columns(loaded: Loaded) -> dict[str, str | None]:
    occupied = find(loaded, "occupied", lambda w, j: bool(w & OCCUPIED_WORDS) and not w & SHARE_WORDS)
    if occupied is None:  # "occupancy" may be a share: only a stated unit settles it
        name = find(loaded, "occupancy", lambda w, j: "occupancy" in w and not w & SHARE_WORDS)
        unit = str(profile.field_context(loaded.dataset, name or "").get("unit") or "").lower()
        occupied = name if unit in ("spaces", "places", "vehicles", "cars") else None
    return {
        "free": find(loaded, "free", lambda w, j: bool(w & FREE_WORDS) and not w & (SHARE_WORDS | {"total"} | BIKE_WORDS)),
        "occupied": occupied,
        "capacity": _capacity(loaded),
    }


def bike_columns(loaded: Loaded) -> dict[str, str | None]:
    return {
        "bikes": find(loaded, "bikes", lambda w, j: bool(w & BIKE_WORDS) and bool(w & AVAILABLE_WORDS)
                      and not w & (DOCK_WORDS | SHARE_WORDS | {"total"})),
        "docks_free": find(loaded, "docks_free", lambda w, j: bool(w & DOCK_WORDS) and bool(w & FREE_WORDS)
                           and not w & (SHARE_WORDS | {"total"})),
        "capacity": _capacity(loaded),
        # Only what the registry names: neither is guessed from a field's name.
        "docks_service": find(loaded, "docks_service", lambda w, j: False),
        "active": find(loaded, "active", lambda w, j: False),
    }


def _latest_rows(loaded: Loaded) -> list[int]:
    """One row per place: its newest, should the feed hold a history."""
    table = loaded.table
    moments, keys = profile.times(table), profile.entity_keys(table)
    names = table.cells(name_field(loaded))
    chosen: dict = {}
    for row in range(table.rows):
        key = keys[row] or key_text(names[row]) or geo.location(loaded, row) or row
        old = chosen.get(key)
        if old is None or (moments[row] is not None and (moments[old] is None or moments[row] >= moments[old])):
            chosen[key] = row
    return list(chosen.values())


def places(loaded: Loaded, columns: dict[str, str | None]) -> list[Place]:
    name, entity = name_field(loaded), loaded.table.roles.entity
    out = []
    for row in _latest_rows(loaded):
        label = key_text(cell(loaded, name, row)) or key_text(cell(loaded, entity, row)) or f"record {row + 1}"
        values = {}
        for role, column in columns.items():
            value = number(loaded, column, row)
            values[role] = None if value is None or value < 0 else int(value) if float(value).is_integer() else value
        active = not columns.get("active") or values.get("active") == 1
        parts = [values.get(k) for k in ("bikes", "docks_free", "docks_service")]
        if columns.get("docks_service") and values.get("capacity") is None and None not in parts:
            values["capacity"] = sum(parts)
        out.append(Place(label, geo.location(loaded, row), values, active))
    return out


def data_age(loaded: Loaded, session: Session) -> dict | None:
    found = profile.freshness(loaded.table, session.now) or fetched_freshness(loaded.dataset, loaded.entry, session.now)
    return found and {"newest": found["newest"], "age_seconds": found["age_seconds"], "text": found["text"]}


# --- mobility_now ------------------------------------------------------------


def _point(near) -> tuple[float, float] | None:
    if near in (None, "", []):
        return None
    if isinstance(near, str):
        match = geo.PAIR.match(near)
        near = match.groups() if match else None
    try:
        lat, lon = float(near[0]), float(near[1])
    except (TypeError, ValueError, IndexError, KeyError):
        lat = lon = None
    if not geo.valid(lat, lon):
        raise ToolError("`near` must be 'latitude,longitude', for example 46.77,23.59.")
    return lat, lon


def _park(place: Place) -> dict:
    free, occupied, capacity = (place.values.get(k) for k in ("free", "occupied", "capacity"))
    if free is None and occupied is not None and capacity is not None:
        free = capacity - occupied
    note = ""
    if free is not None and capacity is not None and not 0 <= free <= capacity:
        free, note = None, "The reading is not possible (free spaces outside the capacity)."
    elif free is None:
        note = "The data does not say how many spaces are free."
    share = round(100 * free / capacity) if free is not None and capacity else None
    return {"name": place.name, "free": free, "capacity": capacity, "percent_free": share, "note": note}


def _station(place: Place, point) -> dict:
    distance = round(geo.haversine_m(point, place.position))
    return {"name": place.name, "distance_m": distance, "bikes": place.values.get("bikes"),
            "docks_free": place.values.get("docks_free"), "docks": place.values.get("capacity")}


def _nearest(point, stations: list[Place]) -> Place | None:
    located = [s for s in stations if s.position]
    return min(located, key=lambda s: geo.haversine_m(point, s.position), default=None) if point else None


@tool
def mobility_now(session: Session, near=None) -> dict:
    """Car parks with their nearest bike station, bikes in total and empty stations."""
    parking, bikes = session.load(PARKING), session.load(CLUJ_BIKES)
    asked = _point(near)
    configured = parking.dataset.roles.get("centre") if parking.dataset else None
    centre = asked or (_point(configured) if configured else None)
    notes = []

    stations, bike_age, inactive = [], None, []
    if bikes.ok:
        columns = bike_columns(bikes)
        everyone, bike_age = places(bikes, columns), data_age(bikes, session)
        stations = [s for s in everyone if s.active]
        inactive = [s.name for s in everyone if not s.active]
        if columns["bikes"] is None:
            notes.append("The bike station data does not say how many bikes are available.")
    else:
        notes.append("The bike station data is not available.")
    known = [s for s in stations if s.values.get("bikes") is not None]
    empty = [s.name for s in known if s.values["bikes"] == 0]
    docks = [s.values["docks_free"] for s in stations if s.values.get("docks_free") is not None]

    car_parks, not_reporting, park_age = [], [], None
    if parking.ok:
        park_age = data_age(parking, session)
        columns = parking_columns(parking)
        for place in places(parking, columns):
            item = _park(place)
            silent = columns["free"] is not None and place.values.get("free") is None
            item["distance_m"] = (
                round(geo.haversine_m(centre, place.position)) if centre and place.position else None)
            item["nearest_bike_station"] = item["nearest_station_with_bikes"] = None
            station = _nearest(place.position, stations)
            if station:
                item["nearest_bike_station"] = _station(station, place.position)
                if station.values.get("bikes") == 0:
                    other = _nearest(place.position, [s for s in known if s.values["bikes"] > 0])
                    item["nearest_station_with_bikes"] = other and _station(other, place.position)
            if silent:
                item["note"] = "not reporting"
            (not_reporting if silent else car_parks).append(item)
        for listed in (car_parks, not_reporting):
            listed.sort(key=lambda p: (p["distance_m"] is None, p["distance_m"] or 0, p["name"]))
        if car_parks and all(p["distance_m"] is None for p in car_parks):
            notes.append("No distances from the centre: a point or the car parks' positions are missing.")
    else:
        notes.append("The car park data is not available.")

    free = [p["free"] for p in car_parks if p["free"] is not None]
    return {
        "near": centre and {
            "latitude": centre[0], "longitude": centre[1],
            "description": "the point asked for" if asked else "a set point in the centre of Cluj-Napoca",
        },
        "car_parks": car_parks[:LISTED],
        "car_parks_total": len(car_parks) + len(not_reporting),
        "car_parks_not_reporting": not_reporting[:LISTED],
        "car_parks_not_reporting_total": len(not_reporting),
        "free_spaces_total": sum(free) if free else None,
        "car_parks_with_free_figure": len(free),
        "bike_stations_total": len(stations),
        "inactive_stations_total": len(inactive),
        "bikes_available_total": sum(s.values["bikes"] for s in known) if known else None,
        "docks_free_total": sum(docks) if docks else None,
        "empty_stations": empty[:LISTED],
        "empty_stations_total": len(empty) if known else None,
        "data_age": {"car_parks": park_age, "bike_stations": bike_age},
        "notes": notes,
    }


# --- compare_bikes -----------------------------------------------------------


def _bike_city(city: str, loaded: Loaded, session: Session) -> dict:
    out = {"city": city, "dataset_id": loaded.id, "available": loaded.ok, "stations": None, "docks": None,
           "bikes_available": None, "has_availability": False, "empty_stations_total": None, "data_age": None}
    if not loaded.ok:
        return {**out, "note": f"The bike station data of {city} is not available."}
    columns = bike_columns(loaded)
    found = [s for s in places(loaded, columns) if s.active]
    docks = []
    for station in found:
        values = station.values
        total = values.get("capacity")
        if total is None and values.get("bikes") is not None and values.get("docks_free") is not None:
            total = values["bikes"] + values["docks_free"]
        if total is not None:
            docks.append(total)
    bikes = [s.values["bikes"] for s in found if s.values.get("bikes") is not None]
    note = ""
    if not bikes:
        note = (f"The data of {city} has no field for bikes available now, so it cannot say how many can be hired.")
    elif len(bikes) < len(found):
        note = f"{len(found) - len(bikes)} stations give no figure for available bikes."
    towns = _towns(loaded)
    return {
        **out,
        **towns,
        "stations": len(found),
        "docks": sum(docks) if docks else None,
        "stations_with_docks_figure": len(docks),
        "bikes_available": sum(bikes) if bikes else None,
        "has_availability": bool(bikes),
        "empty_stations_total": sum(b == 0 for b in bikes) if bikes else None,
        "data_age": data_age(loaded, session),
        "note": note,
    }


def _towns(loaded: Loaded) -> dict:
    """Stations and docks in the home municipality against the towns around it."""
    roles = loaded.dataset.roles
    separator, home = roles.get("municipality_separator"), roles.get("home_municipality")
    name, capacity = name_field(loaded), roles.get("capacity")
    if not (separator and home and name):
        return {}
    groups = by_municipality(loaded.table.records, name, separator)
    if not any(town == home for town, _ in groups):
        return {}

    def totals(records: list[dict]) -> dict:
        docks = [r[capacity] for r in records if isinstance(r.get(capacity), (int, float))]
        return {"stations": len(records), "docks": int(sum(docks)) if docks else None}

    nearby = [(town, records) for town, records in groups if town != home]
    return {
        "in_town": {"name": home, **totals(dict(groups)[home])},
        "nearby_towns": {"names": [town for town, _ in nearby],
                         **totals([r for _, records in nearby for r in records])},
    }


@tool
def compare_bikes(session: Session, city: str | None = None) -> dict:
    """Stations, docks and available bikes in both cities. No per-resident figures.

    With `city` ("murska-sobota"), only that city: no comparison was asked for.
    """
    if city == "murska-sobota":
        only = _bike_city("Murska Sobota", session.load(SI_BIKES), session)
        lines = []
        if only["available"]:
            lines.append(f"Murska Sobota data: stations {only['stations']}, docks {only['docks']}.")
            if "in_town" in only:
                town, nearby = only["in_town"], only["nearby_towns"]
                lines.append(f"In {town['name']}: stations {town['stations']}, docks {town['docks']}; in nearby "
                             f"towns: stations {nearby['stations']}, docks {nearby['docks']}.")
        return {"cities": [only], "differences": lines, "notes": [only["note"]] if only["note"] else [],
                "caveats": [], "card_notes": []}
    a = _bike_city("Murska Sobota", session.load(SI_BIKES), session)
    b = _bike_city("Cluj-Napoca", session.load(CLUJ_BIKES), session)
    differences = []
    if a["available"] and b["available"]:
        for key, what in (("stations", "Bike stations"), ("docks", "Docks"), ("bikes_available", "Bikes available now")):
            shown = [f"{c['city']} {c[key] if c[key] is not None else 'not in the data'}" for c in (a, b)]
            if key != "bikes_available" or a["has_availability"] == b["has_availability"]:
                differences.append(f"{what}: {', '.join(shown)}.")
        if "in_town" in a:
            town, nearby = a["in_town"], a["nearby_towns"]
            differences.append(
                f"The Murska Sobota data covers the Pomurje region: in {town['name']}, stations {town['stations']} "
                f"and docks {town['docks']}; in nearby towns, stations {nearby['stations']} and docks {nearby['docks']}.")
        for has, without in ((a, b), (b, a)):
            if has["has_availability"] and not without["has_availability"]:
                differences.append(f"Live bikes are known only for {has['city']}: {has['bikes_available']} available "
                                   f"now. The {without['city']} data has no live availability.")
    return {
        "cities": [a, b],
        "differences": differences,
        "notes": [c["note"] for c in (a, b) if c["note"]],
        "card_notes": [line for line in (
            "Live bikes are not in the Murska Sobota data." if a["available"] and not a["has_availability"] else "",
            "The Murska Sobota data covers the wider Pomurje region." if "in_town" in a else "",
            "Not set against population: the cities' figures use different definitions.",
        ) if line],
        "caveats": ["The figures are not set against population: the two cities' figures use different definitions."],
    }
