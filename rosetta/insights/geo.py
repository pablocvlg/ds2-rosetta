"""Geometry in plain Python on longitude and latitude (degrees).

Coordinates outside the ranges of latitude and longitude (a projected grid, say)
give no location rather than a wrong one.
"""

import math
import re

from rosetta.insights.common import Loaded, cell, find, number, tokens

EARTH_RADIUS_M = 6_371_008.8
PAIR = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;]\s*(-?\d+(?:\.\d+)?)\s*$")
POSITION_WORDS = {"position", "location", "coordinates", "coords", "latlon", "geo"}


def valid(lat, lon) -> bool:
    return (
        isinstance(lat, (int, float)) and isinstance(lon, (int, float))
        and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0)
    )


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Metres between two (latitude, longitude) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def _polygons(geometry: dict) -> list:
    kind = geometry.get("type")
    if kind == "Polygon":
        return [geometry.get("coordinates") or []]
    if kind == "MultiPolygon":
        return list(geometry.get("coordinates") or [])
    return []


def _in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    for (x1, y1, *_), (x2, y2, *_) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def contains(geometry: dict, point: tuple[float, float]) -> bool:
    """Ray casting; a polygon's later rings are holes."""
    lat, lon = point
    try:
        return any(
            rings and _in_ring(lon, lat, rings[0]) and not any(_in_ring(lon, lat, hole) for hole in rings[1:])
            for rings in _polygons(geometry)
        )
    except (TypeError, ValueError):
        return False


def _lines(geometry: dict) -> list:
    kind, coordinates = geometry.get("type"), geometry.get("coordinates") or []
    if kind == "LineString":
        return [coordinates]
    if kind == "MultiLineString":
        return list(coordinates)
    return []


def line_distance_m(point: tuple[float, float], geometry: dict) -> float | None:
    """Metres from a point to the nearest part of a line (a flat map around the point)."""
    lat, lon = point
    scale = math.radians(1) * EARTH_RADIUS_M
    squeeze = math.cos(math.radians(lat))

    def local(vertex) -> tuple[float, float]:
        return (vertex[0] - lon) * scale * squeeze, (vertex[1] - lat) * scale

    best = None
    try:
        for line in _lines(geometry):
            vertices = [local(v) for v in line]
            for (x1, y1), (x2, y2) in zip(vertices, vertices[1:] or vertices):
                dx, dy = x2 - x1, y2 - y1
                length = dx * dx + dy * dy
                t = 0.0 if not length else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length))
                distance = math.hypot(x1 + t * dx, y1 + t * dy)
                best = distance if best is None else min(best, distance)
    except (TypeError, ValueError, IndexError):
        return None
    return best


def location(loaded: Loaded, row: int) -> tuple[float, float] | None:
    """(latitude, longitude) of a record, from two fields, a Point or a 'lat,lon' text."""
    roles = loaded.table.roles
    lat, lon = number(loaded, roles.latitude, row), number(loaded, roles.longitude, row)
    if valid(lat, lon):
        return lat, lon
    shape = cell(loaded, roles.geometry, row)
    if isinstance(shape, dict) and shape.get("type") == "Point":
        try:
            lon, lat = shape["coordinates"][:2]
        except (KeyError, TypeError, ValueError):
            return None
        return (lat, lon) if valid(lat, lon) else None
    name = find(loaded, "position", lambda w, j: bool(w & POSITION_WORDS), types=("text", "category", "id"))
    match = PAIR.match(str(cell(loaded, name, row) or "")) if name else None
    if match:  # written "latitude,longitude", as pulse.eco does
        lat, lon = float(match.group(1)), float(match.group(2))
        return (lat, lon) if valid(lat, lon) else None
    return None
