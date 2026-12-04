import pytest

from rosetta.insights import geo

SQUARE = [[[16.0, 46.0], [16.1, 46.0], [16.1, 46.1], [16.0, 46.1], [16.0, 46.0]]]
HOLE = [[16.04, 46.04], [16.06, 46.04], [16.06, 46.06], [16.04, 46.06], [16.04, 46.04]]


def test_haversine():
    assert geo.haversine_m((46.0, 16.0), (46.0, 16.0)) == 0
    assert geo.haversine_m((46.0, 16.0), (47.0, 16.0)) == pytest.approx(111_195, abs=5)
    assert geo.haversine_m((46.0, 16.0), (46.0, 17.0)) == pytest.approx(77_241, abs=20)


def test_point_in_polygon_with_hole_and_multipolygon():
    plain = {"type": "Polygon", "coordinates": SQUARE}
    holed = {"type": "Polygon", "coordinates": SQUARE + [HOLE]}
    far = [[[x + 1, y] for x, y in SQUARE[0]]]
    multi = {"type": "MultiPolygon", "coordinates": [far, SQUARE]}
    assert geo.contains(plain, (46.05, 16.05)) and geo.contains(multi, (46.05, 16.05))
    assert geo.contains(multi, (46.05, 17.05))
    assert not geo.contains(holed, (46.05, 16.05)) and geo.contains(holed, (46.01, 16.01))
    assert not geo.contains(plain, (46.2, 16.05)) and not geo.contains(plain, (46.05, 15.9))
    assert not geo.contains({"type": "Point", "coordinates": [16, 46]}, (46, 16))
    assert not geo.contains({"type": "Polygon", "coordinates": "odd"}, (46, 16))


def test_distance_to_a_line():
    line = {"type": "LineString", "coordinates": [[16.0, 46.0], [16.1, 46.0]]}
    assert geo.line_distance_m((46.001, 16.05), line) == pytest.approx(111, abs=1)  # beside it
    assert geo.line_distance_m((46.0, 16.11), line) == pytest.approx(772, abs=2)  # beyond the end
    multi = {"type": "MultiLineString", "coordinates": [[[16.0, 46.5], [16.1, 46.5]], line["coordinates"]]}
    assert geo.line_distance_m((46.001, 16.05), multi) == pytest.approx(111, abs=1)
    assert geo.line_distance_m((46.0, 16.0), {"type": "Polygon", "coordinates": SQUARE}) is None
    assert geo.line_distance_m((46.0, 16.0), {"type": "LineString", "coordinates": [[1]]}) is None


def test_coordinates_that_are_not_degrees_give_no_location():
    assert not geo.valid(170000, 590000) and not geo.valid(0, 0) and not geo.valid(None, 16)
