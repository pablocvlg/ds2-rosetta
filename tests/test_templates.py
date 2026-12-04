"""Every tool has English template text that passes the guard, with data and without."""

import pytest

from rosetta.agent import guard, templates, tools
from rosetta.usage import UsageLog
from tests.connector_helpers import REGISTRY
from tests.insights_helpers import library

EVERY = [d.id for d in REGISTRY]
CALLS = [
    ("list_datasets", {}), ("data_card", {"dataset_id": "gr-crop-yield"}),
    ("data_card", {"dataset_id": "moms-air-qualkity-measurements"}),
    ("quality_check", {"dataset_id": "cluj-parking"}),
    ("query_dataset", {"dataset_id": "gr-crop-yield", "measure": "yield_per_stremma_kg", "group_by": "crop_type"}),
    ("query_dataset", {"dataset_id": "cluj-parking", "measure": "locuri_libere", "aggregate": "latest"}),
    ("explain_air", {"city": "murska-sobota", "period": "yesterday"}), ("explain_air", {"city": "cluj"}),
    ("compare_air", {}), ("water_vs_yield", {}), ("mobility_now", {}), ("compare_bikes", {}),
    ("dataset_usage", {}),
]


@pytest.fixture(scope="module")
def full():
    return library()


@pytest.fixture(scope="module")
def empty():
    return library(broken=EVERY)


@pytest.fixture
def usage(tmp_path):
    log = UsageLog(tmp_path)
    log.record(lang="en", question="How full is it?", tools=["mobility_now"], datasets=["cluj-parking"],
               fields={}, agreements={"cluj-parking": "syn-agreement"}, written_by="template")
    return log


def test_every_tool_is_covered():
    assert {name for name, _ in CALLS} == set(tools.FUNCTIONS) == set(templates.RENDERERS)
    assert [s["name"] for s in tools.SPECS] == list(tools.ARGUMENTS) and set(tools.ARGUMENTS) == set(tools.FUNCTIONS)


@pytest.mark.parametrize("name, arguments", CALLS)
def test_text_passes_the_guard(full, usage, name, arguments):
    result = tools.run(full, usage, name, arguments)
    assert result["status"] == "ok", result["facts"]
    text = templates.render(result)
    assert guard.check(text, result["facts"], "en", EVERY) == [], text


@pytest.mark.parametrize("name, arguments", CALLS)
def test_text_with_no_data(empty, usage, name, arguments):
    result = tools.run(empty, usage, name, arguments)
    text = templates.render(result)
    assert text
    if name != "dataset_usage":
        assert "not available" in text.lower() or "unavailable" in text.lower() or "no " in text.lower(), text


def test_stremma_figures_are_converted_in_the_facts(full, usage):
    result = tools.run(full, usage, "query_dataset",
                       {"dataset_id": "gr-crop-yield", "measure": "yield_per_stremma_kg", "aggregate": "max"})
    total = result["facts"]["total"]
    assert total["value_t_per_ha"] == round(total["value"] / 100, 2)
    area = tools.run(full, usage, "query_dataset", {"dataset_id": "gr-crop-yield", "measure": "field_area_stremma"})
    assert area["facts"]["total"]["value_ha"] == round(area["facts"]["total"]["value"] / 10, 2)
    crop = tools.run(full, usage, "water_vs_yield", {"crop": "cotton"})["facts"]["crops"][0]
    assert crop["median_water_m3_per_ha"] == round(crop["median_water_per_area"] * 10)


def test_bad_calls_do_not_raise(full, usage):
    for name, arguments in (("nope", {}), ("data_card", {}), ("data_card", {"dataset_id": "x"}),
                            ("explain_air", {"town": "x"}), ("compare_air", "text"),
                            ("list_datasets", {"pilot": "fr"})):
        result = tools.run(full, usage, name, arguments)
        assert result["status"] == "error" and templates.render(result)
