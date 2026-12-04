"""The real soil/weather envelope and settlements list."""

from mock import datasets
from rosetta.insights.query import query_dataset
from tests.connector_helpers import NOW, Rig
from tests.insights_helpers import library

SOIL, PLACES = "gr-soil-weather", "moms-settlements"


def test_only_the_newest_48_hours_are_fetched_with_offset_and_limit():
    rig = Rig()
    pull = rig.pull(SOIL)  # the mock answers 400 to any other parameter
    times = [r["timestamp"] for r in pull.records]
    assert len(pull.records) == 48 * 6 and not pull.provenance.truncated
    assert (max(times) - min(times)).total_seconds() == 47 * 3600
    assert "measurements" not in pull.records[0] and "RAINMM" in pull.records[0]
    assert pull.provenance.meta["interval"] == "1h"
    assert len(library().table(SOIL)[1].records) == 48 * 6


def test_a_shared_meteo_source_counts_once_but_each_field_keeps_its_own_figures():
    lib = library()
    rain = query_dataset(lib, SOIL, "RAINMM", "count")["facts"]
    assert rain["total"]["value"] == 48 * 5 and rain["shared_readings_counted_once"] == 48
    assert rain["unit"] == "mm"
    assert query_dataset(lib, SOIL, "soil_moisture", "count")["facts"]["total"]["value"] == 48 * 6
    by_field = query_dataset(lib, SOIL, "RAINMM", "count", group_by="field_id")["facts"]
    assert [r["value"] for r in by_field["rows"]] == [48] * 6


def test_soil_card():
    card = library().card(SOIL)
    text = " ".join(card["caveats"])
    for part in ("Fields with data: 6 of 6", "Prefectures:", "none stated: 1", "Measurements present (5)",
                 "Distinct meteo sources: 5 for 6 fields", "not independent sensors", "TO CONFIRM"):
        assert part in text, part
    units = {f["name"]: f["unit"] for f in card["fields"]}
    assert units["RAINMM"] == "mm" and units["WINDSPEEDKMH"] == "km/h" and units["soil_moisture"] == "TO CONFIRM"


def test_settlements_card_and_an_unplaced_one():
    geo = [r for r in datasets.rows("moms-get-geo", NOW) if r["entity_id"] != 12]
    card = library({"moms-get-geo": geo}).card(PLACES)
    text = " ".join(card["caveats"])
    assert card["rows"] == 12 and "With named streets (5)" in text and "Without (7)" in text
    assert "Streets linked to a settlement by name: 6 of 6." in text
    assert (card["shapes"]["count"], card["shapes"]["of"]) == (11, 12)
