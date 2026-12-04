"""api/map: real coordinates only, and the vendored Leaflet."""

import json

from fastapi.testclient import TestClient

from rosetta.insights.mapdata import air_level
from rosetta.main import WEB_DIR, create_app
from tests.insights_helpers import library


def layers(**kwargs):
    response = TestClient(create_app(library(**kwargs))).get("/api/map")
    assert response.status_code == 200
    assert "NaN" not in response.text and "undefined" not in response.text
    return json.loads(response.text)


def test_every_layer_has_items_with_coordinates_age_and_label():
    found = layers()
    areas = found.pop("areas")
    assert areas["labels"] == ["TEST DATA"] and areas["facts"]["rings"]
    assert all(40 < lat < 50 and 10 < lon < 30 for ring in areas["facts"]["rings"] for lat, lon in ring)
    assert set(found) == {"air", "ms_bikes", "parking", "cluj_bikes", "buses"}
    for name, layer in found.items():
        items = layer["facts"]["items"]
        assert items and layer["labels"] == ["TEST DATA"], name
        for item in items:
            assert 40 < item["lat"] < 50 and 10 < item["lon"] < 30
            assert item["age_seconds"] is not None and item["age_seconds"] >= 0
        assert not any(s["dataset_id"].startswith("gr-") for s in layer["sources"])
    assert all(i["route"] for i in found["buses"]["facts"]["items"])


def test_air_levels():
    assert [air_level(v, 45, 50) for v in (44.9, 45, 50, 50.1, None)] == ["ok", "warning", "warning", "over", "none"]


def test_without_the_lookup_nothing_is_placed_by_guess():
    found = layers(broken=["moms-get-geo", "cluj-parking"])
    assert found["parking"]["status"] == "unavailable" and found["parking"]["facts"]["items"] == []
    air = found["air"]["facts"]
    assert air["items"] == [] and air["without_position"] > 0


def test_leaflet_is_local_with_its_licence_and_the_attribution():
    page = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    client = TestClient(create_app(library()))
    for name in ("leaflet.js", "leaflet.css", "LICENSE"):
        assert client.get(f"/vendor/leaflet/{name}").status_code == 200
    assert "http" not in page.split("<body>")[0] and 'src="vendor/leaflet/leaflet.js"' in page
    assert "© OpenStreetMap contributors" in script and "no coordinates in this data" in script


def test_a_sensor_with_no_recent_reading_is_grey(monkeypatch):
    from datetime import timedelta

    from rosetta.insights import mapdata

    monkeypatch.setattr(mapdata, "RECENT", timedelta(seconds=-1))
    assert {i["level"] for i in layers()["air"]["facts"]["items"]} == {"none"}


def test_two_base_maps_with_their_attributions_and_the_street_map_by_default():
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    assert "server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}" in script
    assert "Tiles © Esri — Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community" in script
    assert 'base: "map", tiles: {}' in script and "showBase(chart.base)" in script


def test_nearest_sensor_areas_are_off_by_default_and_not_cut_to_the_districts():
    assert layers(broken=["moms-city-districts"])["areas"]["facts"]["rings"] == []
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    assert 'off: new Set(["areas"])' in script
    assert "Shaded area: nearest sensor (not a measurement)" in script and "const AREA_PADDING = 1500;" in script
    assert "state.map.areas" not in script and script.count("airColour(") == 3
    assert "Cluj-Napoca air: one city-wide value per day with no sensor locations" in script
