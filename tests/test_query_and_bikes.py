import json

from mock import datasets
from rosetta.insights.mobility import compare_bikes
from rosetta.insights.query import query_dataset
from rosetta.library import Library
from rosetta.store import Store
from tests.connector_helpers import NOW, Rig
from tests.insights_helpers import library

PARKING, BIKES, SI_BIKES = "cluj-parking", "clujbike-stations", "bike-hire-docking-stations"
AIR, TRAFFIC, SOIL = "moms-air-qualkity-measurements", "moms-traffic-count", "gr-soil-weather"


def cities(result) -> dict:
    return {c["city"]: c for c in result["facts"]["cities"]}


def facts_of(*args, **kwargs) -> dict:
    result = query_dataset(library(), *args, **kwargs)
    assert result["status"] == "ok", result["facts"]
    json.dumps(result)
    return result["facts"]


def error_of(*args, **kwargs) -> str:
    result = query_dataset(library(), *args, **kwargs)
    assert result["status"] == "error"
    return result["facts"]["error"]


# --- compare_bikes -----------------------------------------------------------


def test_compare_bikes_says_when_availability_is_missing():
    result = compare_bikes(library())
    ms, cluj = cities(result)["Murska Sobota"], cities(result)["Cluj-Napoca"]
    si = datasets.rows(SI_BIKES, NOW)
    assert ms["stations"] == 21 and ms["docks"] == sum(r["totalSlotNumber"] for r in si)
    assert ms["in_town"]["stations"] == 12 and ms["nearby_towns"]["stations"] == 9
    assert ms["in_town"]["docks"] + ms["nearby_towns"]["docks"] == ms["docks"]
    assert any("known only for Cluj-Napoca" in line for line in result["facts"]["differences"])
    card = library().card(SI_BIKES)
    assert any(c.startswith("Stations per municipality: Murska Sobota 12") for c in card["caveats"])
    assert card["shapes"] == {"count": 21, "of": 21, "from": "moms-get-geo"}
    assert "The data has no live availability." in card["caveats"]
    assert ms["bikes_available"] is None and not ms["has_availability"] and ms["empty_stations_total"] is None
    assert "no field for bikes available" in ms["note"] and ms["note"] in result["facts"]["notes"]
    rows = datasets.rows(BIKES, NOW)
    assert (cluj["stations"], cluj["empty_stations_total"]) == (11, 2)
    rows = [r for r in rows if r["IsActive"] == "1"]
    assert cluj["docks"] == sum(int(r[k]) for r in rows for k in
                                ("Nr_porti_cu_bicicleta", "Nr_porti_fara_bicicleta", "Nr_porti_service"))
    assert cluj["bikes_available"] == sum(int(r["Nr_porti_cu_bicicleta"]) for r in rows)
    assert result["labels"] == ["TEST DATA"] and "population" in result["facts"]["caveats"][0]
    assert "resident" not in json.dumps(result)
    json.dumps(result)


def test_a_bike_station_with_no_location_stays_unplaced():
    geo = [r for r in datasets.rows("moms-get-geo", NOW) if r["entity_id"] != 9021]
    card = library({"moms-get-geo": geo}).card(SI_BIKES)
    assert card["rows"] == 21 and (card["shapes"]["count"], card["shapes"]["of"]) == (20, 21)


def test_compare_bikes_with_availability_in_both_and_with_a_city_missing():
    stations = [{"ime": "A", "lat": 46.66, "lon": 16.16, "prosta_kolesa_available_bikes": 3}]
    both = cities(compare_bikes(library({SI_BIKES: stations})))["Murska Sobota"]
    assert both["has_availability"] and both["bikes_available"] == 3 and both["docks"] is None
    result = compare_bikes(library(broken=[BIKES]))
    assert result["status"] == "ok" and result["facts"]["differences"] == []
    assert not cities(result)["Cluj-Napoca"]["available"]


# --- query_dataset -----------------------------------------------------------


def test_mean_by_group_over_a_period():
    rows = [r for r in datasets.rows(SOIL, NOW) if r["timestamp"].startswith("2026-12-03T")]
    field = rows[0]["field_id"]
    facts = facts_of(SOIL, "soil_moisture", "mean", group_by="field_id", period="2026-12-03",
                     where={"field": "field_id", "op": "=", "value": field.lower()})
    assert [r["group"] for r in facts["rows"]] == [field]
    own = [r for r in rows if r["field_id"] == field]
    assert facts["values_used"] == len(own) and facts["unit"] == "TO CONFIRM"
    assert facts["rows"][0]["value"] == facts["total"]["value"]


def test_total_matches_the_records_and_repeats_count_once():
    rows = datasets.rows(TRAFFIC, NOW)
    unique = {(r["entity_id"], r["time"]): r["count"] for r in rows}
    facts = facts_of(TRAFFIC, "count", "sum", group_by="entity_id")
    # Counts repeated three or more times in a row by one counter are left out of the total.
    held, runs = 0, {}
    for (counter, _), count in sorted(unique.items()):
        run = runs.get(counter, [None, 0])
        runs[counter] = [count, run[1] + 1 if run[0] == count else 1]
        if count and runs[counter][1] >= 3:
            held += count * (3 if runs[counter][1] == 3 else 1)
    assert facts["total"]["value"] == sum(unique.values()) - held
    assert facts["repeated_records_left_out"] == len(rows) - len(unique) == 1
    values = [r["value"] for r in facts["rows"]]
    assert values == sorted(values, reverse=True) and facts["groups_total"] == 4


def test_impossible_values_are_left_out():
    facts = facts_of(AIR, "pm10", "min")
    assert facts["impossible_values_left_out"] == 1 and facts["total"]["value"] >= 0 and facts["total"]["at"]


def test_latest_is_one_row_per_entity():
    facts = facts_of(AIR, "pm10", "latest")
    assert sorted(int(r["entity_id"]) for r in facts["rows"]) == list(datasets.AIR_SENSORS)
    assert len({r["at"] for r in facts["rows"]}) == 1


def test_max_names_the_records_and_top_n():
    reporting = [p for p in datasets.rows(PARKING, NOW) if p["locuri_libere"] != "NA"]
    parks = sorted(reporting, key=lambda p: -p["locuri_libere"])
    facts = facts_of(PARKING, "locuri_libere", "max", top_n=2)
    assert [r["denumire"] for r in facts["rows"]] == [p["denumire"] for p in parks[:2]]
    assert facts["total"]["value"] == parks[0]["locuri_libere"]
    lowest = facts_of(PARKING, "locuri_libere", "min", top_n=1)
    assert lowest["rows"][0]["value"] == parks[-1]["locuri_libere"] and len(lowest["rows"]) == 1


def test_count_with_conditions_and_time_groups():
    vehicles = datasets.rows("ctp-cluj-live-vehicle-positions", NOW)
    facts = facts_of("ctp-cluj-live-vehicle-positions", aggregate="count",
                     where=[{"field": "speed", "op": ">", "value": "30"}, {"field": "label", "op": "contains", "value": "5"}])
    assert facts["total"]["value"] == sum(v["speed"] > 30 and "5" in v["label"] for v in vehicles) == facts["records_matched"]
    by_day = facts_of(AIR, "pm10", "mean", group_by="day", top_n=3)
    assert len(by_day["rows"]) == 3 and by_day["groups_total"] == 29
    assert by_day["rows"][0]["value"] >= by_day["rows"][2]["value"]
    by_hour = facts_of(AIR, "pm10", "mean", group_by="hour")
    assert len(by_hour["rows"]) == 20 and "of 24 groups" in by_hour["note"]
    years = facts_of("gr-crop-yield", "yieldKg", "sum", group_by="year", period="2024..2025")
    assert [r["group"] for r in years["rows"]] == ["2024", "2025"]
    assert years["records_matched"] == 62


def test_unknown_things_are_rejected_with_the_real_names():
    assert "locuri_libere" in error_of(PARKING, "empty_places")
    assert "capacitate" in error_of(PARKING, "locuri_libere", group_by="district")
    assert "Unknown field" in error_of(PARKING, "locuri_libere", where={"field": "x", "op": "=", "value": 1})
    assert "Unknown operator" in error_of(PARKING, "locuri_libere", where={"field": "denumire", "op": "like", "value": 1})
    assert "needs a field" in error_of(PARKING, "locuri_libere", where={"field": "denumire"})
    assert "holds numbers" in error_of(PARKING, "locuri_libere", where={"field": "capacitate", "op": ">", "value": "big"})
    assert "cannot be compared" in error_of(PARKING, "locuri_libere", where={"field": "denumire", "op": ">", "value": "a"})
    assert "not a number" in error_of(PARKING, "denumire", "mean")
    assert "Unknown aggregate" in error_of(PARKING, "locuri_libere", "median")
    assert "Say which field" in error_of(PARKING)
    assert "Unknown dataset" in error_of("nope", "x")
    assert "soil_moisture" in error_of(SOIL, "value", "mean")  # no such field: the real ones are named
    assert "WINDSPEEDKMH" in error_of(SOIL, "wind", "mean")
    assert "no time field" in error_of("moms-streets", aggregate="count", period="today")
    assert "whole number" in error_of(PARKING, "locuri_libere", top_n="all")


def test_case_of_field_names_and_empty_results():
    assert facts_of(PARKING, "Locuri_Libere", "sum")["measure"] == "locuri_libere"
    nothing = facts_of(PARKING, "locuri_libere", where={"field": "capacitate", "op": ">", "value": 10_000})
    assert nothing["total"] is None and nothing["rows"] == [] and nothing["note"] == "No records match."
    gone = query_dataset(library(broken=[PARKING]), PARKING, "locuri_libere")
    assert gone["status"] == "unavailable" and not gone["facts"]["available"]


# --- All tools, live through the Connector -----------------------------------


def test_every_tool_works_live_through_the_connector():
    from rosetta.insights.agri import water_vs_yield
    from rosetta.insights.air import compare_air, explain_air
    from rosetta.insights.mobility import mobility_now

    rig = Rig()
    live = Library(store=Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW), now=lambda: NOW)
    results = [
        compare_air(live), water_vs_yield(live), mobility_now(live), explain_air(live, "ms"),
        explain_air(live, "cluj"), compare_bikes(live), query_dataset(live, SOIL, "air_temperature", "max"),
    ]
    offline = [
        compare_air(library()), water_vs_yield(library()), mobility_now(library()), explain_air(library(), "ms"),
        explain_air(library(), "cluj"), compare_bikes(library()), query_dataset(library(), SOIL, "air_temperature", "max"),
    ]
    windowed = {"moms-air-qualkity-measurements", "moms-traffic-count"}  # live asks for recent days only
    for result, same in zip(results, offline):
        assert result["status"] == "ok", result
        assert result["labels"] == ["TEST DATA"]
        assert result["sources"] and all(s["agreement_id"] and s["fetched_at"] for s in result["sources"])
        json.dumps(result)
        # The same figures whichever way the data arrived (the mock rounds time to the minute).
        for key in ("differences", "crops", "likely_cause", "total"):
            if key in same["facts"] and not windowed & {s["dataset_id"] for s in result["sources"]}:
                assert result["facts"][key] == same["facts"][key], (result["tool"], key)


def test_every_tool_survives_every_dataset_being_unavailable():
    from rosetta.insights.agri import water_vs_yield
    from rosetta.insights.air import compare_air, explain_air
    from rosetta.insights.mobility import mobility_now

    nothing = library(broken=datasets.DATASETS)
    for result in (compare_air(nothing), water_vs_yield(nothing), mobility_now(nothing), explain_air(nothing, "ms"),
                   compare_bikes(nothing), query_dataset(nothing, PARKING, "free_spaces")):
        assert result["status"] == "unavailable", result
        assert result["facts"]["unavailable_datasets"]
