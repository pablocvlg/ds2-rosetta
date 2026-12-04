"""Side by side and the dataset list: what the real-data view showed."""

import json
import re
from datetime import datetime

from rosetta.config import get_settings
from rosetta.insights.air import compare_air, station_name
from rosetta.insights.common import short_range
from rosetta.insights.mobility import compare_bikes
from rosetta.library import Library
from rosetta.main import WEB_DIR
from rosetta.store import Store
from tests.connector_helpers import NOW, REGISTRY
from tests.insights_helpers import library

SCRIPT = (WEB_DIR / "app.js").read_text(encoding="utf-8")


def test_no_nan_or_undefined_can_reach_the_page():
    # Every element's text goes through el(), which replaces both words.
    assert r"/\b(NaN|undefined)\b/g" in SCRIPT
    # The age fields the page reads are the ones the server sends.
    result = compare_bikes(library())
    ages = [c["data_age"] for c in result["facts"]["cities"] if c["data_age"]]
    read = set(re.findall(r"\bage\??\.(\w+)", SCRIPT))
    assert ages and read and all(read <= set(age) for age in ages)
    assert any(age["text"].startswith("fetched") and "no timestamp" in age["text"] for age in ages)
    for found in (result, compare_air(library())):
        assert not re.search(r"\bNaN\b|\bundefined\b", json.dumps(found, allow_nan=False))


def test_short_dates_and_station_names():
    assert short_range(datetime(2026, 10, 27), datetime(2026, 11, 25)) == "27 Oct – 25 Nov 2026"
    assert short_range(datetime(2025, 12, 27), datetime(2026, 1, 3)) == "27 Dec 2025 – 3 Jan 2026"
    assert short_range(datetime(2026, 11, 3), datetime(2026, 11, 3)) == "3 Nov 2026"
    assert station_name({"patra_2": "Patras"}, "patra_2") == "Patras"
    assert station_name({}, "larisa_2") == "Larisa 2"


def test_a_dataset_never_set_up_is_not_a_failure(tmp_path):
    settings = get_settings({"ROSETTA_MODE": "live", "ROSETTA_DATA_DIR": str(tmp_path)})
    live = Library(store=Store(settings, REGISTRY, now=lambda: NOW), now=lambda: NOW)
    live.entry("cluj-parking"), live.entry("moms-get-geo")
    found = {d["id"]: d for d in live.datasets(load=False)["datasets"]}
    assert found["cluj-parking"]["status"] == "unavailable" and found["cluj-parking"]["no_access"]
    assert found["moms-get-geo"]["no_access"]
    broken = library(broken=["cluj-parking"])
    broken.entry("cluj-parking")
    assert not {d["id"]: d for d in broken.datasets(load=False)["datasets"]}["cluj-parking"]["no_access"]
