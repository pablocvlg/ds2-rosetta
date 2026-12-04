"""Answer labels, one time zone, rain per prefecture, repeated readings, prefecture and bus wording."""

from statistics import median

from mock import datasets
from rosetta.agent import router, tools
from rosetta.agent.chat import Agent
from rosetta.agent.wording import vehicle_words
from rosetta.cards import quality
from rosetta.insights.names import prefecture_name
from rosetta.insights.query import query_dataset
from rosetta.main import WEB_DIR
from tests.connector_helpers import NOW
from tests.insights_helpers import library

SOIL = "gr-soil-weather"


def test_answer_labels_follow_the_language_asked_in():
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    block = script[script.index("function answerBlock"):]
    block = block[: block.index("\n}\n")]
    assert "STRINGS[result.requested_lang]" in block and 'own("writtenBy")' in block and 'own("sources")' in block
    assert 't("writtenBy")' not in block and 't("sources")' not in block


def test_one_named_local_time_per_answer():
    line = Agent(library(), client=None).answer("How many buses are running?", "en", "Europe/Madrid")["sources_line"]
    assert "Cluj time" in line and "CET" not in line and "UTC" not in line
    facts = tools.run(library(), None, "list_datasets", {"pilot": "ro"}, lang="ro")["facts"]
    assert facts["times_are"] == "ora Clujului"
    assert all(d["fetched_at"].endswith("+02:00") for d in facts["datasets"] if d["fetched_at"])


def test_rain_is_a_median_of_source_totals_per_prefecture():
    tool, arguments = router.route("How much rain was there?")
    assert (tool, arguments["measure"], arguments["aggregate"]) == ("query_dataset", "RAINMM", "sum")
    facts = query_dataset(library(), **arguments)["facts"]
    assert facts["per_prefecture"] and facts["total"] is None
    assert sum(r["sources"] for r in facts["rows"]) == 5  # six fields, one meteo node shared
    rows = datasets.rows(SOIL, NOW)
    alone = {r["field_id"] for r in rows}
    totals = {f: round(sum(r["measurements"]["RAINMM"] for r in rows if r["field_id"] == f), 2) for f in alone}
    assert min(totals.values()) <= median(r["value"] for r in facts["rows"]) <= max(totals.values())
    assert "meteo sources" in Agent(library(), client=None).answer("How much rain was there?", "en")["text"]


def test_a_value_repeated_three_times_is_left_out():
    rows = [{"entity_id": "A", "time": f"2026-12-03T{h:02d}:00:00Z", "pm10": v}
            for h, v in enumerate([10, 11, 90, 90, 90, 12, 0, 0, 0])]
    lib = library({"moms-air-qualkity-measurements": rows})
    table = lib.table("moms-air-qualkity-measurements")[1]
    assert len(quality.repeated_runs(table, "pm10")) == 3  # zeros are not counted
    facts = query_dataset(lib, "moms-air-qualkity-measurements", "pm10", "max")["facts"]
    assert facts["total"]["value"] == 12 and facts["readings_left_out"] == 3
    assert any("3 repeated or suspect readings were left out" in c for c in facts["caveats"])
    air = tools.run(lib, None, "explain_air", {"city": "murska-sobota"})["facts"]
    assert air["pm10"]["max"] == 12 and any("left out" in n for n in air["notes"])


def test_prefectures_are_named_per_language():
    lib = library()
    for slug, en, el in (("n-lakonias", "Lakonia", "Λακωνία"), ("n-larisas", "Larisa", "Λάρισα"),
                         ("n-pellas", "Pella", "Πέλλα"), ("n-imathias", "Imathia", "Ημαθία")):
        raw = {"slug": slug, "name": slug.upper()}
        assert (prefecture_name(lib, raw), prefecture_name(lib, raw, "el")) == (en, el)
    assert prefecture_name(lib, {"slug": "n-serron", "name": "N. SERRON"}) == "Serron"


def test_bus_wording_in_each_language():
    assert vehicle_words("3", "ro") == "autobuze (codul de tip 3 înseamnă autobuz în standardul GTFS, neconfirmat)"
    for lang, word in (("en", "not confirmed"), ("sl", "ni potrjeno"), ("el", "μη επιβεβαιωμένο")):
        assert word in vehicle_words("3", lang)
    result = tools.run(library(), None, "query_dataset", {
        "dataset_id": "ctp-cluj-live-vehicle-positions", "aggregate": "count",
        "where": [{"field": "vehicle_type", "op": "=", "value": "3"}]}, lang="ro")
    assert result["facts"]["vehicle_type_text_in_answer_language"] == vehicle_words("3", "ro")
