import json
from statistics import correlation, median

from mock import datasets
from rosetta.agent import templates
from rosetta.catalog.registry import load_registry
from rosetta.insights.agri import water_vs_yield
from tests.connector_helpers import NOW
from tests.insights_helpers import library

YIELD, WATER = "gr-crop-yield", "gr-irrigation"


def crops(result) -> dict:
    return {c["crop"]: c for c in result["facts"]["crops"]}


def test_planted_patterns():
    result = water_vs_yield(library())
    assert result["status"] == "ok" and result["labels"] == ["TEST DATA"]
    facts, found = result["facts"], crops(result)
    assert (facts["fields_in_yield_data"], facts["fields_matched"], facts["match_rate_percent"]) == (31, 31, 100.0)
    assert (facts["water_unit"], facts["yield_unit"]) == ("m³ per stremma", "kg per stremma")
    assert found["cotton"]["strength"] == "strong" and found["cotton"]["direction"] == "more allocated water, more yield"
    assert found["maize"]["strength"] in ("none", "weak")
    assert found["maize"]["direction"] != "more allocated water, more yield"
    assert found["wheat"]["strength"] == "too few fields" and found["wheat"]["spearman"] is None
    for crop in found.values():
        assert crop["finding"].startswith("In this data")
        assert "because" not in crop["finding"] and "caus" not in crop["finding"]
    assert "does not show" in facts["caveats"][0]
    assert [s["dataset_id"] for s in result["sources"]] == [YIELD, WATER]
    json.dumps(result)


def used(crop: str) -> dict:
    """{field: [(water per stremma, yield per stremma)]} from complete seasons with an area."""
    water = {(r["fieldId"], r["year"]): r["seasonalTotals"]["volumeM3"]
             for r in datasets.rows(WATER, NOW) if r["status"] == "complete"}
    per_field = {}
    for r in datasets.rows(YIELD, NOW):
        key = (r["fieldId"], r["year"])
        if r["normalizedCrop"] == crop and r["areaStremma"] and key in water:
            per_field.setdefault(r["fieldId"], []).append((water[key] / r["areaStremma"], r["yieldKgPerStremma"]))
    return per_field


def test_numbers_match_the_records():
    per_field = used("cotton")
    medians = [(median(w for w, _ in v), median(y for _, y in v)) for v in per_field.values()]
    cotton = crops(water_vs_yield(library()))["cotton"]
    assert cotton["median_water_per_area"] == round(median(w for w, _ in medians), 1)
    assert cotton["median_yield_per_area"] == round(median(y for _, y in medians), 1)
    assert cotton["median_yield_t_per_ha"] == round(median(y for _, y in medians) / 100, 2)
    assert cotton["crop_el"] == "Βαμβάκι" and cotton["field_years"] == sum(map(len, per_field.values()))


def test_within_fields_and_left_out_seasons():
    deltas = []
    for cases in used("cotton").values():
        mw = sum(w for w, _ in cases) / len(cases)
        my = sum(y for _, y in cases) / len(cases)
        deltas += [(w - mw, y - my) for w, y in cases]
    result = water_vs_yield(library())["facts"]
    within = crops(water_vs_yield(library()))["cotton"]["within_fields"]
    assert within["fields"] == 14 and within["field_seasons"] == len(deltas) == 84
    assert within["spearman"] == round(correlation(*zip(*deltas), method="ranked"), 2)
    assert any("1 field-years with an incomplete one" in c for c in result["caveats"])
    assert "volumes are the allocated amounts listed in the DS2 catalogue" in result["caveats"]
    said = templates.render(water_vs_yield(library()))
    assert "allocated" in said and "water used" not in said and "applied" not in said
    assert crops(water_vs_yield(library(), crop="Βαμβάκι")).keys() == {"cotton"}


def test_cards_show_coverage_and_seasons():
    lib = library()
    assert any("Rows with no area: 1 of 186." == c for c in lib.card(YIELD)["caveats"])
    assert any("areas disagree: 6." in c for c in lib.card(YIELD)["caveats"])
    caveats = " ".join(lib.card(WATER)["caveats"])
    assert "Seasons complete: 185; incomplete: 1." in caveats and "Irrigation events: 744." in caveats


def test_crop_and_year():
    result = water_vs_yield(library(), crop="Cotton", year="2023")
    assert list(crops(result)) == ["cotton"] and result["facts"]["years_used"] == [2023]
    assert crops(result)["cotton"]["field_years"] == 14
    assert "No crop" in water_vs_yield(library(), crop="rice")["facts"]["error"]
    assert "2020, 2021" in water_vs_yield(library(), year=1999)["facts"]["error"]
    assert water_vs_yield(library(), year="last")["status"] == "error"


def other_shape(fields=10):
    """No field area, other names, and one irrigation row per event."""
    yields, water = [], []
    for number in range(1, fields + 1):
        per = 100 + 10 * number
        area = 20 + number
        yields.append({"etos": 2024, "agros_id": f"A{number}", "kalliergeia": "βαμβάκι",
                       "apodosi_kg_per_stremma": per, "total_yield_kg": per * area})
        for day in (1, 2):
            water.append({"etos": 2024, "agros_id": f"A{number}", "date": f"2024-07-0{day}",
                          "nero_m3": 100 * number * area / 2})
    return yields, water


def test_other_field_names_and_shape():
    yields, water = other_shape()
    result = water_vs_yield(library({YIELD: yields, WATER: water + water[:1]}))  # one row repeated
    cotton = crops(result)["βαμβάκι"]
    assert result["facts"]["water_unit"] == "m³ per stremma"  # the area comes from total / per stremma
    assert cotton["median_water_per_area"] == 550 and cotton["median_yield_per_area"] == 155
    assert cotton["spearman"] == 1.0 and cotton["fields"] == 10


def test_match_rate_and_no_match():
    yields, water = other_shape()
    half = [r for r in water if int(r["agros_id"][1:]) <= 5]
    facts = water_vs_yield(library({YIELD: yields, WATER: half}))["facts"]
    assert (facts["fields_matched"], facts["match_rate_percent"]) == (5, 50.0)
    assert facts["crops"][0]["strength"] == "too few fields"
    none = [{**r, "etos": 2019} for r in water]
    facts = water_vs_yield(library({YIELD: yields, WATER: none}))["facts"]
    assert facts["crops"] == [] and facts["match_rate_percent"] == 0 and "No field-year" in facts["note"]


def test_units_are_never_assumed(tmp_path):
    registry = tmp_path / "bare.yaml"
    entry = "  - {{id: {0}, pilot: gr, title: {0}, kind: annual}}\n"
    registry.write_text("datasets:\n" + entry.format(YIELD) + entry.format(WATER), encoding="utf-8")
    yields = [{"year": 2024, "field_id": f"F{i}", "crop": "maize", "area": 10 + i, "yield_per_unit": 500 + i}
              for i in range(9)]
    water = [{"year": 2024, "field_id": f"F{i}", "water": 1000 + i} for i in range(9)]
    result = water_vs_yield(library({YIELD: yields, WATER: water}, registry=load_registry(registry)))
    facts = result["facts"]
    assert (facts["water_unit"], facts["yield_unit"]) == ("unit not stated", "unit not stated")
    assert facts["crops"][0]["median_yield_t_per_ha"] is None
    assert "per unit of area" in facts["crops"][0]["finding"]


def test_unavailable_and_unrecognisable():
    result = water_vs_yield(library(broken=[WATER]))
    assert result["status"] == "ok" and not result["facts"]["available"]
    assert result["facts"]["unavailable_datasets"] == [WATER]
    odd = water_vs_yield(library({YIELD: [{"a": 1}]}))
    assert odd["status"] == "error" and "registry" in odd["facts"]["error"]
