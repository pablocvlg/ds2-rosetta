"""The real Cluj vehicle positions format."""

import pytest

from mock import datasets
from rosetta.agent import router
from rosetta.agent.chat import Agent
from rosetta.insights import geo
from rosetta.insights.query import query_dataset
from tests.connector_helpers import NOW
from tests.insights_helpers import library

VEHICLES = "ctp-cluj-live-vehicle-positions"
ROWS = datasets.rows(VEHICLES, NOW)


def test_card_counts_service_types_and_access():
    text = " ".join(library().card(VEHICLES)["caveats"])
    chair = sum(r["wheelchair_accessible"] == "WHEELCHAIR_ACCESSIBLE" for r in ROWS)
    assert "Vehicles: 400; in service (on a route): 360; not on a route: 40" in text
    assert f"routes running: {len({r['route_id'] for r in ROWS if r['route_id']})}" in text
    assert f"Wheelchair accessible: {round(chair / 4, 1)}% ({chair} of 400)" in text
    assert "GTFS standard, TO CONFIRM" in text and "(trolleybus)" in text
    assert f"Stopped (speed 0): {sum(r['speed'] == 0 for r in ROWS)}." in text


@pytest.mark.parametrize("question, matches", [
    ("How many buses are wheelchair accessible right now?",
     lambda r: r["vehicle_type"] == 3 and r["wheelchair_accessible"] == "WHEELCHAIR_ACCESSIBLE"),
    ("How many vehicles on route 35?", lambda r: r["route_id"] == 35),
])
def test_questions_are_counted_by_query_dataset(question, matches):
    tool, arguments = router.route(question)
    assert tool == "query_dataset"
    facts = query_dataset(library(), **arguments)["facts"]
    assert facts["total"]["value"] == sum(map(matches, ROWS))
    answer = Agent(library(), client=None).answer(question, "en")
    assert "not confirmed" in answer["text"] and "TEST DATA" in answer["answer"]


def test_near_a_point_is_a_haversine_distance():
    facts = query_dataset(library(), VEHICLES, aggregate="count", near="46.77,23.59", within_m=1000)["facts"]
    expected = sum(geo.haversine_m((46.77, 23.59), (r["latitude"], r["longitude"])) <= 1000 for r in ROWS)
    assert facts["total"]["value"] == expected > 0 and facts["near"]["within_m"] == 1000
    assert query_dataset(library(), VEHICLES, aggregate="count", near="here")["status"] == "error"
