"""api/charts: the numbers behind the charts, computed in code."""

import json

from fastapi.testclient import TestClient

from rosetta.insights.air import compare_air
from rosetta.main import WEB_DIR, create_app
from tests.insights_helpers import library


def charts(**kwargs):
    response = TestClient(create_app(library(**kwargs))).get("/api/charts")
    assert response.status_code == 200
    assert "NaN" not in response.text and "undefined" not in response.text
    return json.loads(response.text)


def test_the_charts_agree_with_the_side_by_side_figures():
    found = charts()
    compared = compare_air(library())["facts"]
    daily = found["daily_air"]["facts"]
    assert (daily["eu"], daily["who"]) == (50, 45) and daily["shared"]
    for city, other in zip(daily["cities"], compared["cities"]):
        assert city["city"] == other["city"] and city["mean"] == other["pm10"]["mean"]
        assert city["days"] == other["pm10"]["days_with_data"] == len(city["points"])
        assert city["over_eu"] == other["pm10"]["days_over_eu_daily_limit"]
    hourly = found["hourly_air"]["facts"]
    assert len(hourly["hours"]) == 24 and 18 <= hourly["peak"]["hour"] <= 22  # the planted evening peak
    parking = found["parking"]["facts"]
    assert parking["free_total"] == sum(p["free"] for p in parking["parks"])
    assert [p["free"] for p in parking["parks"]] == sorted((p["free"] for p in parking["parks"]), reverse=True)
    assert found["bikes"]["facts"]["bikes"] > 0
    assert all(found[name]["labels"] == ["TEST DATA"] for name in found)


def test_unavailable_datasets_leave_charts_empty_not_broken():
    found = charts(broken=["cluj-parking", "clujbike-stations", "cluj-airquality-history",
                           "moms-air-qualkity-measurements"])
    assert all(found[name]["status"] == "unavailable" for name in found)
    assert found["parking"]["facts"]["free_total"] is None and found["bikes"]["facts"]["bikes"] is None
    assert found["hourly_air"]["facts"]["hours"] == []


def test_the_chart_code_is_local_and_never_writes_html():
    script = (WEB_DIR / "charts.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script and "textContent" in script
    assert r"/\b(NaN|undefined)\b/g" in script
