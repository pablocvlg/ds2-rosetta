import json
from datetime import UTC, datetime, timedelta

import pytest

from rosetta.insights.air import compare_air, hour_text
from rosetta.insights.common import parse_period, spearman, strength, ToolError
from rosetta.library import Library
from rosetta.store import Store
from tests.connector_helpers import NOW, Rig
from tests.insights_helpers import library

MS, CLUJ = "moms-air-qualkity-measurements", "cluj-airquality-history"
GREEK = "gr-air-quality-v2"
RUSH = [7, 8, 9, 16, 17, 18]
EVENING = [18, 19, 20, 21, 22]


def cities(result) -> dict:
    return {c["city"]: c for c in result["facts"]["cities"]}


def hourly(start: datetime, days: int, level, sensor="A", **names) -> list[dict]:
    """Readings under other names than the mock's: level(hour) per UTC hour."""
    keys = {"time": "ora", "sensor": "senzor_id", "value": "PM10", **names}
    moments = (start + timedelta(hours=h) for h in range(days * 24))
    return [{keys["time"]: m.strftime("%Y-%m-%dT%H:%M:%SZ"), keys["sensor"]: sensor, keys["value"]: level(m.hour)}
            for m in moments]


def test_planted_patterns_and_shared_period():
    result = compare_air(library())
    assert result["status"] == "ok" and result["labels"] == ["TEST DATA"]
    facts = result["facts"]
    assert facts["shared_period"]["days"] == 27
    assert facts["shared_period"]["text"] == "7 November 2026 to 3 December 2026"
    assert "7 November 2026 to 3 December 2026" in facts["period_note"]
    ms, cluj = cities(result)["Murska Sobota"], cities(result)["Cluj-Napoca"]
    assert ms["pattern"] == "evening peak" and ms["peak_hours"] == EVENING
    assert cluj["pattern"] == "one value per day, so no daily pattern" and cluj["peak_hours"] == []
    assert cluj["weekend_mean"] < cluj["weekday_mean"]
    assert ms["impossible_readings_left_out"] == 1  # the planted negative value
    assert ms["pm10"]["mean"] > cluj["pm10"]["mean"] and "higher in Murska Sobota" in facts["differences"][0]
    assert facts["limits_ug_m3"]["pm10_eu_daily_mean"] == 50 and facts["limits_ug_m3"]["pm10_who_24h"] == 45
    assert ms["pm25"]["days_over_who_24h_guideline"] > 0 and cluj["pm25"] is None
    assert ms["unit_note"] == "" and "assumed" in cluj["unit_note"]
    assert [s["dataset_id"] for s in result["sources"]] == [MS, CLUJ, GREEK]
    json.dumps(result)


def test_numbers_match_the_records():
    """Checked against a separate calculation from the mock's rows."""
    from mock import datasets

    result = compare_air(library())
    shared = result["facts"]["shared_period"]
    inside = lambda day: shared["from"] <= day <= shared["to"]
    theirs = [int(r["value"]) for r in datasets.rows(CLUJ, NOW) if inside(r["stamp"][:10])]
    by_sensor = {}
    for r in datasets.rows(MS, NOW):
        local = datetime.fromisoformat(r["time"].replace("Z", "+00:00")) + timedelta(hours=1)
        if inside(local.date().isoformat()) and r["pm10"] >= 0:
            by_sensor.setdefault((local.date(), r["entity_id"]), []).append((local.hour, r["pm10"]))
    by_day = {}
    for (day, _), values in by_sensor.items():
        if len({hour for hour, _ in values}) >= 18:  # most of a day's hours
            by_day.setdefault(day, []).append(sum(v for _, v in values) / len(values))
    ours = [sum(v) / len(v) for v in by_day.values()]
    for name, values in (("Murska Sobota", ours), ("Cluj-Napoca", theirs)):
        pm10 = cities(result)[name]["pm10"]
        assert pm10["days_with_data"] == len(values) == shared["days"]
        assert pm10["mean"] == round(sum(values) / len(values), 1)
        assert pm10["max"] == round(max(values), 1)
        assert pm10["days_over_eu_daily_limit"] == sum(v > 50 for v in values)


def test_murska_sobota_is_asked_for_the_shared_days():
    rig = Rig()
    live = Library(store=Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW), now=lambda: NOW)
    result = compare_air(live)
    assert result["facts"]["shared_period"]["days"] > 7  # more than the usual window holds


def test_days_over_the_limit_are_counted_per_complete_day():
    start = datetime(2026, 11, 8, 22, tzinfo=UTC)  # midnight in Cluj on 9 November
    days = hourly(start, 3, lambda h: 60) + hourly(start + timedelta(days=3), 2, lambda h: 20)
    days += hourly(start + timedelta(days=5), 1, lambda h: 500)[:2]  # two hours do not make a day
    cluj = cities(compare_air(library({CLUJ: days})))["Cluj-Napoca"]
    assert cluj["pm10"]["days_with_data"] == 5
    assert cluj["pm10"]["days_over_eu_daily_limit"] == 3 == cluj["pm10"]["days_over_who_24h_guideline"]


def test_no_shared_period_states_each_period():
    old = hourly(datetime(2025, 1, 1, tzinfo=UTC), 10, lambda h: 40 if h in (6, 7, 8) else 10)
    result = compare_air(library({CLUJ: old}))
    facts = result["facts"]
    assert facts["shared_period"] is None and "share no period" in facts["period_note"]
    assert cities(result)["Cluj-Napoca"]["from"] == "2025-01-01"
    assert cities(result)["Murska Sobota"]["from"] == "2026-11-06"
    assert facts["differences"][0].startswith("Each over its own period")


def test_partly_overlapping_data_is_cut_to_the_shared_days():
    later = hourly(datetime(2026, 11, 30, tzinfo=UTC), 20, lambda h: 20)
    result = compare_air(library({CLUJ: later}))
    assert result["facts"]["shared_period"]["from"] == "2026-11-30"
    assert result["facts"]["shared_period"]["to"] == "2026-12-03"  # today is not a full day yet
    assert {c["from"] for c in result["facts"]["cities"][:2]} == {"2026-11-30"}


def test_a_period_can_be_asked_for():
    result = compare_air(library(), "yesterday")
    assert result["facts"]["shared_period"]["text"] == "3 December 2026"
    assert "same 1 day: 3 December 2026." in result["facts"]["period_note"]
    assert cities(result)["Murska Sobota"]["readings"] == 5 * 24 * 4
    missing = compare_air(library(), "2020")
    assert not cities(missing)["Cluj-Napoca"]["available"]
    assert "has data from 5 October 2026" in cities(missing)["Cluj-Napoca"]["note"]
    wrong = compare_air(library(), "some time ago")
    assert wrong["status"] == "error" and "Unknown period" in wrong["facts"]["error"]


def test_one_city_unavailable():
    result = compare_air(library(broken=[CLUJ]))
    assert result["status"] == "ok" and result["facts"]["unavailable_datasets"] == [CLUJ]
    assert not cities(result)["Cluj-Napoca"]["available"]
    assert cities(result)["Murska Sobota"]["available"]
    assert result["facts"]["differences"] == [] and "cannot be compared" in result["facts"]["period_note"]
    both = compare_air(library(broken=[CLUJ, MS, GREEK]))
    assert both["status"] == "unavailable"


@pytest.mark.parametrize("column", ["pm_10", "PM10_ug", "pm10Value"])
def test_other_field_names(column):
    rows = hourly(NOW - timedelta(days=5), 5, lambda h: 33, value=column, time="datum_meritve", sensor="postaja_id")
    ms = cities(compare_air(library({MS: rows})))["Murska Sobota"]
    assert ms["pm10"]["mean"] == 33 and ms["pattern"] == "no clear daily peak" and ms["peak_hours"] == []


def test_pm1_is_not_pm10():
    rows = hourly(NOW - timedelta(days=2), 2, lambda h: 3, value="pm1_0")
    ms = cities(compare_air(library({MS: rows})))["Murska Sobota"]
    assert not ms["available"] and "No PM10" in ms["note"]


def test_live_through_the_connector():
    rig = Rig()
    live = Library(store=Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW), now=lambda: NOW)
    result = compare_air(live)
    assert [c["pattern"] for c in result["facts"]["cities"]] == ["evening peak", "one value per day, so no daily pattern"] + [result["facts"]["cities"][2]["pattern"]]
    assert all(s["agreement_id"] and s["fetched_at"] for s in result["sources"])


def test_shared_helpers():
    assert hour_text([7, 8, 18]) == "07:00–09:00 and 18:00–19:00"
    assert (strength(0.1), strength(-0.3), strength(0.5), strength(-0.9)) == ("none", "weak", "moderate", "strong")
    assert spearman([1, 2, 3, 4], [10, 20, 30, 1000]) == pytest.approx(1)
    assert spearman([1, 2, 3], [5, 5, 5]) is None and spearman([1], [1]) is None


def test_periods():
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("Europe/Ljubljana")

    def days(text):
        found = parse_period(text, NOW, zone)
        return found.start.date().isoformat(), found.end.date().isoformat()

    assert days("today") == ("2026-12-04", "2026-12-05")
    assert days("last_7_days") == ("2026-11-28", "2026-12-05")
    assert days("2026-11") == ("2026-11-01", "2026-12-01")
    assert days("2025") == ("2025-01-01", "2026-01-01")
    assert days("2026-11-03..2026-11-05") == ("2026-11-03", "2026-11-06")
    assert parse_period(None, NOW, zone).start is None
    for bad in ("2026-13-01", "2026-11-05..2026-11-01", "9999-12-31", "recently"):
        with pytest.raises(ToolError):
            parse_period(bad, NOW, zone)
