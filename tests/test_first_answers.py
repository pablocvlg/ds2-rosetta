"""Improvements from the first real answers: default city, worst place, likely cause, sources."""

import pytest

from rosetta.agent import router, sources
from rosetta.agent.chat import Agent
from rosetta.insights.air import explain_air
from tests.insights_helpers import library
from tests.test_explain_air import COUNTS, MS, made


@pytest.mark.parametrize("lang, question, city", [
    ("en", "Where was the air worst?", "murska-sobota"),
    ("sl", "Kje je bil zrak najslabši?", "murska-sobota"),
    ("ro", "Unde a fost aerul cel mai poluat?", "cluj"),
    ("el", "Πού ήταν χειρότερος ο αέρας;", "greece"),
    ("el", "Πού ήταν χειρότερος ο αέρας στο Κλουζ;", "cluj"),
])
def test_no_city_named_means_the_languages_pilot(lang, question, city):
    assert router.route(question, lang) == ("explain_air", {"city": city})


def test_greek_stations_or_murska_sobota():
    assert router.default_city("el", greek_air=False) == "murska-sobota"
    facts = explain_air(library(), "greece")["facts"]
    assert facts["available"] and any("own period" in n for n in facts["notes"])


def test_the_models_city_is_replaced_when_none_was_named():
    from tests.test_agent_llm import agent, call, say

    bot, _ = agent(call(("explain_air", {"city": "cluj"})), say("Done."))
    result = bot.answer("Where was the air worst?", "en")
    assert [s["dataset_id"] for s in result["sources"]] == [MS]


def test_a_sensor_with_few_readings_is_not_ranked():
    rows = made(lambda *a: 20, days=2)
    rows += [{"entity_id": "Z", "time": r["time"], "pm10": 900.0} for r in rows if r["entity_id"] == "A"][:5]
    facts = explain_air(library({MS: rows}), "ms")["facts"]
    assert facts["worst_place"]["name"] != "sensor Z" and "Z" not in [s["sensor"] for s in facts["sensors"]]
    assert [s["readings"] for s in facts["sensors_with_too_few_readings"]] == [5]
    assert facts["readings_needed_to_rank"] == 24


def test_a_modest_evening_peak_over_the_morning_is_home_heating():
    # Evening only 8% above the morning rush: still above it.
    def level(hour, day, moment):  # `hour` is local
        return 50 if 18 <= hour <= 21 else 46 if 7 <= hour <= 9 else 20

    old = [{"entity_id": "T1", "time": "2026-01-05T08:00:00Z", "count": 5}]
    facts = explain_air(library({MS: made(level, noise=0.1), COUNTS: old}), "ms")["facts"]
    cause = facts["likely_cause"]
    assert cause["text"].startswith("Most consistent with home heating") and cause["confidence"] == "low"
    assert "ends on 5 January 2026" in facts["traffic"]["finding"]
    assert "cannot be checked" in facts["traffic"]["finding"]


def test_sources_list_only_what_the_answer_used():
    result = explain_air(library(), "ms")
    (only,) = sources.used([result], f"The mean was {result['facts']['pm10']['mean']} µg/m³.")
    assert [s["dataset_id"] for s in only["sources"]] == [MS]
    worst = result["facts"]["worst_place"]
    (with_place,) = sources.used([result], f"Worst in {worst['district']}; traffic was not linked.")
    assert {s["dataset_id"] for s in with_place["sources"]} == {MS, "moms-city-districts", "moms-get-geo", COUNTS}


def test_a_result_the_answer_ignored_is_not_a_source():
    ms, cluj = explain_air(library(), "ms"), explain_air(library(), "cluj")
    text = f"Cluj-Napoca: mean {cluj['facts']['pm10']['mean']} µg/m³, highest {cluj['facts']['pm10']['max']}."
    kept = sources.used([ms, cluj], text)
    assert [s["dataset_id"] for r in kept for s in r["sources"]] == ["cluj-airquality-history"]


def test_greek_crop_names_are_written_in_normal_case():
    from rosetta.insights.agri import _display_name
    from rosetta.insights.common import Session

    loaded = Session(library()).load("gr-crop-yield")
    assert _display_name(loaded, "ΜΗΛΑ") == "Μήλα" and _display_name(loaded, "ΦΑΚΕΣ") == "Φακες"


def test_water_answer_is_short_and_starts_with_the_answer():
    result = Agent(library(), client=None).answer("Did the fields that got more water yield more?", "en")
    assert result["text"].startswith("In this data,") and len(result["text"].split()) <= 120
