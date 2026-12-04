"""No internal words, unconfirmed meanings in words, one number format, short side-by-side notes."""

import pytest

from rosetta.agent import router, wording
from rosetta.agent.chat import Agent
from rosetta.insights.agri import _answer_line
from rosetta.insights.air import compare_air
from rosetta.insights.mobility import compare_bikes
from tests.insights_helpers import library
from tests.test_agent_llm import agent, say
from tests.test_vehicles import ROWS


@pytest.mark.parametrize("text", [
    "The tool says so.", "According to the facts.", "Speed is TO CONFIRM.", "Group by route_id.",
    "The vehicle_type is 3.", "Each field_id.", "yieldKg rose.", "RAINMM was low.", "WHEELCHAIR_ACCESSIBLE",
    "Orodje pravi.", "Conform unealta.", "Το εργαλείο λέει.",
])
def test_internal_words_are_found(text):
    assert wording.internal_words(text)


@pytest.mark.parametrize("text", [
    "In fact, 3 buses are running; PM10 was 20 µg/m³.", "Faptul că nu este confirmat.",
    "Dataset gr-crop-yield: speed in km/h, not confirmed.", "Δεν είναι μη επιβεβαιωμένο.",
])
def test_ordinary_words_pass(text):
    assert wording.internal_words(text) == []


def test_one_retry_then_the_template():
    bot, client = agent(say("The tool has no route_id."), say("No vehicles are listed."))
    result = bot.answer("hello", "en")
    assert result["text"] == "No vehicles are listed." and "route_id" in result["internal_words"]
    assert "internal words" in client.requests[-1]["messages"][-1]["content"]
    bot, _ = agent(say("The facts."), say("Still the facts."))
    result = bot.answer("How many vehicles are running?", "en")
    assert result["written_by"] == "template" and wording.internal_words(result["text"]) == []


@pytest.mark.parametrize("question", [
    "What is in the irrigation dataset?", "Can I trust the soil and weather data?",
    "How many buses are running right now?", "What is the average soil moisture?",
])
def test_template_answers_hold_no_internal_words(question):
    text = Agent(library(), client=None).answer(question, "en")["text"]
    assert wording.internal_words(text) == [], text


def test_numbers_have_one_format():
    assert wording.numbers("45.0 and 45.05, PM1.0, 3.0%.") == "45 and 45.05, PM1.0, 3%."
    assert wording.numbers("45,0 µg", "sl") == "45 µg" and wording.numbers("1,000") == "1,000"
    assert wording.tidy({"a": [45.0, 45.5, "12.0 m"]}) == {"a": [45, 45.5, "12 m"]}


@pytest.mark.parametrize("question", [
    "How many buses are running?", "Câte autobuze circulă?", "Koliko avtobusov vozi?",
    "Πόσα λεωφορεία κυκλοφορούν;",
])
def test_running_means_on_a_route_and_comes_first(question):
    _, arguments = router.route(question)
    assert {"field": "route_id", "op": "is_set", "value": ""} in arguments["where"]
    text = Agent(library(), client=None).answer(question, "en")["text"]
    buses = [r for r in ROWS if r["vehicle_type"] == 3]
    on = sum(r["route_id"] is not None for r in buses)
    assert text.startswith(f"buses (type code 3 means bus in the GTFS standard, not confirmed): {on} vehicles running")
    assert f"Not on a route: {len(buses) - on}." in text


def test_the_water_answer_opens_across_all_crops():
    def crop(strength, r):
        return {"strength": strength, "spearman": r, "finding": "one crop"}

    mostly_not = [crop("strong", 0.8), crop("none", 0.0), crop("weak", 0.3), crop("too few fields", None)]
    assert "in most crops, more allocated water did not go with" in _answer_line(mostly_not, None)
    assert "in most crops, more allocated water went with" in _answer_line([crop("strong", 0.8)], None)
    assert _answer_line(mostly_not, "cotton") == "one crop"


def test_side_by_side_notes_are_short_and_repeat_no_card_value():
    for result in (compare_air(library()), compare_bikes(library())):
        notes = result["facts"]["card_notes"]
        assert 0 < len(notes) <= 3 and all(len(n) < 130 for n in notes)
        assert not any("µg/m³ in" in n or "Docks:" in n for n in notes)
