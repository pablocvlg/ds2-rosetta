"""Optional fields, usage totals, suspect rain, Greek field names, Cluj's daily city value."""

from datetime import timedelta

from mock import datasets
from rosetta.agent import tools
from rosetta.cards import quality
from rosetta.insights.query import query_dataset
from rosetta.usage import UsageLog
from tests.connector_helpers import NOW
from tests.insights_helpers import library

SOIL = "gr-soil-weather"


def test_a_rarely_filled_optional_field_is_not_a_flag_and_does_not_lower_the_rating():
    rows = datasets.rows("cluj-parking", NOW)
    full = library().card("cluj-parking")["quality"]
    rows = [{"zona": None, **r} for r in rows * 3]
    rows[0] = {**rows[0], "zona": "SYN A"}  # 1 row of 15
    found = library({"cluj-parking": rows}).card("cluj-parking")
    assert "zona" not in [f["field"] for f in found["quality"]["flags"] if f["type"] == "missing"]
    assert "zona" in found["quality"]["optional_rarely_filled"]
    assert any(c.startswith("Optional, rarely filled:") and "zona" in c for c in found["caveats"])
    assert full["overall"] in ("ok", "warning")


def test_usage_headline_is_the_sum_of_the_breakdown(tmp_path):
    log = UsageLog(tmp_path)
    for tool_names, used in ((["explain_air", "compare_air"], ["a", "b"]), (["query_dataset"], ["a"])):
        log.record(lang="en", question="q", tools=tool_names, datasets=used, fields={}, agreements={},
                   written_by="template")
    summary = log.summary()
    assert summary["dataset_uses_total"] == sum(d["questions"] for d in summary["datasets"]) == 3
    for item in summary["datasets"]:
        assert sum(item["tools"].values()) == item["questions"] == sum(item["languages"].values())
    facts = tools.run(library(), log, "dataset_usage", {})["facts"]
    assert "answers_logged" not in facts and facts["dataset_uses_total"] == 3


def rain_rows(value):
    rows = datasets.rows(SOIL, NOW)
    field = rows[0]["field_id"]
    own = [r for r in rows if r["field_id"] == field]
    for row in (own[10], own[34], own[58]):  # the same hour, three days running
        row["measurements"] = {**row["measurements"], "RAINMM": value}
    flat = [{"timestamp": r["timestamp"], "field_id": r["field_id"], **r["measurements"]} for r in rows]
    return flat, field


def test_repeating_high_rain_is_left_out_of_maxima_and_totals():
    flat, field = rain_rows(40.0)
    lib = library({SOIL: flat})
    assert len(quality.suspect_repeats(lib.table(SOIL)[1], "RAINMM", 5)) == 3
    where = {"field": "field_id", "op": "=", "value": field}
    facts = query_dataset(lib, SOIL, "RAINMM", "max", where=where)["facts"]
    assert facts["total"]["value"] <= 2 and facts["suspect_readings_left_out"] == 3
    assert "running total, not confirmed" in facts["caveats"][-1]
    card = lib.card(SOIL)
    assert next(f for f in card["fields"] if f["name"] == "RAINMM")["max"] <= 2
    assert any("UTH (agronit.gr)" in c for c in card["caveats"])


def test_greek_fields_are_named_not_numbered():
    result = tools.run(library(), None, "water_vs_yield", {})
    names = [f["field"] for c in result["facts"]["crops"] for f in c["example_fields"]]
    assert names and all(n.startswith("SYN-PL") for n in names)
    soil = tools.run(library(), None, "query_dataset",
                     {"dataset_id": SOIL, "measure": "soil_moisture", "aggregate": "mean", "group_by": "field_id"})
    groups = [r["group"] for r in soil["facts"]["rows"]]
    assert all(g.startswith("SYN-PL") for g in groups) and any(", " in g for g in groups)
    asked = query_dataset(library(), SOIL, "soil_moisture", "count",
                          where={"field": "field_id", "op": "=", "value": groups[0]})
    assert asked["facts"]["total"]["value"] == 168


def test_cluj_air_is_one_city_wide_value_per_day():
    result = tools.run(library(), None, "explain_air", {"city": "cluj"})
    assert result["facts"]["values_are"] == "one city-wide value per day"
    from rosetta.agent import templates

    text = templates.render(result)
    assert "one city-wide value per day" in text and "sensor" not in text.lower().replace("sensors rise", "")


def test_a_murska_sobota_bike_question_mentions_no_other_city():
    result = tools.run(library(), None, "compare_bikes", {"city": "murska-sobota"})
    from rosetta.agent import templates

    assert "Cluj" not in templates.render(result)
