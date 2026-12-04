import json
import math

from mock import datasets
from rosetta.agent import templates
from rosetta.insights.mobility import mobility_now
from tests.connector_helpers import NOW
from tests.insights_helpers import library

PARKING, BIKES, SI_BIKES = "cluj-parking", "clujbike-stations", "bike-hire-docking-stations"


def flat_metres(a, b) -> float:
    """An independent check of distances: a flat map is enough within a city."""
    x = (b[1] - a[1]) * math.cos(math.radians(a[0])) * 111_195
    return math.hypot(x, (b[0] - a[0]) * 111_195)


def active_stations() -> list[dict]:
    return [s for s in datasets.rows(BIKES, NOW) if s["IsActive"] == "1"]


def at(row, lat="lat", lon="lon") -> tuple[float, float]:
    return float(row[lat]), float(row[lon])


def test_nearest_bike_station_is_correct():
    parks = {p["denumire"]: p for p in datasets.rows(PARKING, NOW)}
    stations = active_stations()
    result = mobility_now(library())
    assert result["status"] == "ok" and result["labels"] == ["TEST DATA"]
    facts = result["facts"]
    assert len(facts["car_parks"]) == 4 and facts["car_parks_total"] == 5
    for park in facts["car_parks"] + facts["car_parks_not_reporting"]:
        row = parks[park["name"]]
        here = at(row)
        closest = min(stations, key=lambda s: flat_metres(here, at(s, "Latitude", "Longitude")))
        nearest = park["nearest_bike_station"]
        assert nearest["name"] == closest["Statie"]
        assert abs(nearest["distance_m"] - flat_metres(here, at(closest, "Latitude", "Longitude"))) <= 2
        counts = [int(closest[k]) for k in
                  ("Nr_porti_cu_bicicleta", "Nr_porti_fara_bicicleta", "Nr_porti_service")]
        assert (nearest["bikes"], nearest["docks_free"], nearest["docks"]) == (counts[0], counts[1], sum(counts))
        if nearest["bikes"] == 0:
            assert park["nearest_station_with_bikes"]["bikes"] > 0
    for park in facts["car_parks"]:
        row = parks[park["name"]]
        assert (park["free"], park["capacity"]) == (row["locuri_libere"], row["capacitate"])
        assert park["percent_free"] == round(100 * row["locuri_libere"] / row["capacitate"])
    distances = [p["distance_m"] for p in facts["car_parks"]]
    assert distances == sorted(distances)
    json.dumps(result)


def test_not_reporting_is_never_zero_free():
    facts = mobility_now(library())["facts"]
    [silent] = facts["car_parks_not_reporting"]
    assert silent["name"] == "SYN Parcare Arenă" and silent["free"] is None and silent["note"] == "not reporting"
    assert facts["car_parks_with_free_figure"] == 4
    assert "Not reporting: SYN Parcare Arenă." in templates.render(mobility_now(library()))


def test_totals_empty_stations_and_age():
    stations = active_stations()
    facts = mobility_now(library())["facts"]
    assert facts["bikes_available_total"] == sum(int(s["Nr_porti_cu_bicicleta"]) for s in stations)
    assert facts["empty_stations"] == ["SYN Stația 3", "SYN Stația 7"] and facts["empty_stations_total"] == 2
    assert (facts["bike_stations_total"], facts["inactive_stations_total"]) == (11, 1)
    assert 0 <= facts["data_age"]["car_parks"]["age_seconds"] <= 60  # local time read as Bucharest
    assert "no timestamp" in facts["data_age"]["bike_stations"]["text"]
    card = library().card(BIKES)
    assert "no timestamp" in card["freshness"]["text"] and not card["quality"]["flags"]


def test_near_changes_the_order():
    park = datasets.rows(PARKING, NOW)[2]
    near = f"{park['lat']},{park['lon']}"
    facts = mobility_now(library(), near)["facts"]
    assert facts["car_parks"][0]["name"] == park["denumire"] and facts["car_parks"][0]["distance_m"] == 0
    assert facts["near"]["description"] == "the point asked for"
    assert mobility_now(library(), [46.77, 23.59])["status"] == "ok"
    for bad in ("the centre", "200,10", [1]):
        assert mobility_now(library(), bad)["status"] == "error"


def other_names():
    parks = [{"denumire": "A", "latitudine_lat": 46.77, "lon": 23.59, "numar_total_locuri": 100, "locuri_ocupate": 70},
             {"denumire": "B", "latitudine_lat": 46.78, "lon": 23.59, "numar_total_locuri": 50, "locuri_ocupate": 60}]
    bikes = [{"StationName": "S1", "latitude": 46.7701, "longitude": 23.59, "num_bikes_available": 4,
              "num_docks_available": 6, "capacity": 10, "last_reported": "2026-12-04T09:00:00Z"},
             {"StationName": "S1", "latitude": 46.7701, "longitude": 23.59, "num_bikes_available": 0,
              "num_docks_available": 10, "capacity": 10, "last_reported": "2026-12-04T09:20:00Z"}]
    return parks, bikes


def test_other_field_names_occupied_spaces_and_history():
    parks, bikes = other_names()
    for park in parks:
        park["latitude"] = park.pop("latitudine_lat")
    facts = mobility_now(library({PARKING: parks, BIKES: bikes}))["facts"]
    first, second = facts["car_parks"]
    assert (first["name"], first["free"], first["capacity"], first["percent_free"]) == ("A", 30, 100, 30)
    assert second["free"] is None and "not possible" in second["note"]
    assert facts["bike_stations_total"] == 1  # the newest row per station
    assert facts["empty_stations"] == ["S1"] and facts["bikes_available_total"] == 0
    assert facts["data_age"]["bike_stations"]["age_seconds"] == 600


def test_unclear_occupancy_is_not_guessed():
    parks = [{"name": "A", "lat": 46.77, "lon": 23.59, "occupancy": 40}]
    park = mobility_now(library({PARKING: parks}))["facts"]["car_parks"][0]
    assert park["free"] is None and "does not say" in park["note"]


def test_either_feed_unavailable():
    no_bikes = mobility_now(library(broken=[BIKES]))
    assert no_bikes["status"] == "ok" and len(no_bikes["facts"]["car_parks"]) == 4
    assert no_bikes["facts"]["bikes_available_total"] is None
    assert no_bikes["facts"]["car_parks"][0]["nearest_bike_station"] is None
    assert no_bikes["facts"]["unavailable_datasets"] == [BIKES]
    no_parking = mobility_now(library(broken=[PARKING]))
    assert no_parking["facts"]["car_parks"] == [] and no_parking["facts"]["bikes_available_total"] > 0
    assert mobility_now(library(broken=[PARKING, BIKES]))["status"] == "unavailable"
