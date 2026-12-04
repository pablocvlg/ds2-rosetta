"""The redesigned page: Ask is global; checks on the source, as there is no JavaScript engine here."""

import re

from rosetta.main import WEB_DIR

SCRIPT = (WEB_DIR / "app.js").read_text(encoding="utf-8")
PAGE = (WEB_DIR / "index.html").read_text(encoding="utf-8")


def test_ask_is_the_main_tab_and_is_not_scoped_by_the_selection():
    assert PAGE.index('id="tab-ask"') < PAGE.index('id="tab-card"')
    body = SCRIPT[SCRIPT.index("async function ask("):SCRIPT.index("// Simple markdown")]
    assert "state.selected" not in body
    assert 'byId("datasets").hidden = tab !== "card"' in SCRIPT


def test_a_card_can_prefill_a_question_in_every_language():
    assert 't("aboutQuestion").replace("{title}"' in SCRIPT
    assert len(re.findall(r'aboutQuestion: "[^\n]*\{title\}', SCRIPT)) == 4


def test_the_prefilled_question_is_routed_to_that_dataset():
    from rosetta.agent import router
    from tests.connector_helpers import REGISTRY

    found = re.findall(r'aboutQuestion: "([^\n]*?)",\n|aboutQuestion: "([^\n]*?\{title\}[^"]*)"', SCRIPT)
    templates = [a or b for a, b in found]
    assert len(templates) == 4
    for lang, template in zip(("en", "sl", "ro", "el"), templates):
        for dataset in REGISTRY:
            question = template.replace("{title}", f"{dataset.title} ({dataset.id})")
            tool, arguments = router.route(question, lang)
            assert (tool, arguments) == ("quality_check", {"dataset_id": dataset.id}), (lang, dataset.id, tool)


def test_one_datasets_status_can_be_asked_for_alone():
    from fastapi.testclient import TestClient

    from rosetta.main import create_app
    from tests.insights_helpers import library

    client = TestClient(create_app(library(broken=["cluj-parking"])))
    assert {d["status"] for d in client.get("/api/datasets?load=false").json()["datasets"]} == {"not_loaded"}
    broken = client.get("/api/datasets/cluj-parking/status").json()
    assert broken["status"] == "unavailable" and broken["rows"] is None
    ok = client.get("/api/datasets/clujbike-stations/status").json()
    assert ok["status"] == "ok" and ok["rows"] > 0 and ok["badges"] == ["TEST DATA"]
    after = {d["id"]: d["status"] for d in client.get("/api/datasets?load=false").json()["datasets"]}
    assert after.pop("cluj-parking") == "unavailable" and after.pop("clujbike-stations") == "ok"
    assert set(after.values()) == {"not_loaded"}  # asking for one pulls only that one
    assert client.get("/api/datasets/nope/status").status_code == 404


def test_the_loader_counts_and_cannot_block_the_page():
    assert "load=false" in SCRIPT or "loadList(false)" in SCRIPT
    assert '"/status"' in SCRIPT and "setTimeout(closeLoader" in SCRIPT
    assert 'id="loader"' in PAGE and 'id="loader-skip"' in PAGE and "<progress" in PAGE


def test_a_missing_photo_becomes_a_named_banner():
    from fastapi.testclient import TestClient

    from rosetta.main import app

    styles = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    body = SCRIPT[SCRIPT.index("function photo("):SCRIPT.index("let heroShown")]
    assert 'addEventListener("error"' in body and "image.remove()" in body and '"missing"' in body
    assert "...strip" in SCRIPT and "HEROES[pilot].caption()" in body  # the name stays on the banner
    for pilot in ("si", "ro", "gr"):
        assert f".photo.missing.{pilot} {{ background:" in styles
    assert TestClient(app).get("/img/no-such-photo.jpg").status_code == 404


def test_white_hero_text_has_enough_contrast_even_on_a_white_photo():
    styles = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    value = {n: float(re.search(rf"--hero-{n}: ([\d.]+);", styles)[1]) for n in ("brightness", "shade")}
    under = [255 * value["brightness"] * (1 - value["shade"]) + c * value["shade"] for c in (8, 18, 34)]
    linear = [((c / 255 + 0.055) / 1.055) ** 2.4 for c in under]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    assert 1.05 / (luminance + 0.05) >= 4.5
    assert "filter: saturate(var(--hero-saturate)) brightness(var(--hero-brightness))" in styles
    assert all((WEB_DIR / "img" / f"{n}.jpg").is_file() for n in ("murska-sobota", "cluj-napoca", "greece"))


def test_one_pilot_focus_changed_only_by_the_strip_all_pilots_and_escape():
    assert "LANGUAGE_PILOT" not in SCRIPT
    assert SCRIPT.count("state.focus = ") == 1  # only setFocus writes it
    assert 'event.key === "Escape"' in SCRIPT and "setFocus(null)" in SCRIPT and "setFocus(id)" in SCRIPT
    assert '" focused" : " dimmed"' in SCRIPT
    styles = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    assert ".photo.dimmed { filter: grayscale(1)" in styles


def test_suggestions_follow_the_focus():
    assert "PILOTS.filter((pilot) => !state.focus || pilot === state.focus).map" in SCRIPT


def test_the_dataset_list_follows_the_focus():
    body = SCRIPT[SCRIPT.index("function renderSidebar()"):SCRIPT.index("// --- Data card")]
    assert "!state.focus || pilot === state.focus" in body
    follow = SCRIPT[SCRIPT.index("function followFocus()"):SCRIPT.index("// A missing photo")]
    assert "renderSidebar()" in follow and "state.selected = null" in follow


def test_side_by_side_compares_and_single_city_charts_sit_on_their_cards():
    compare = SCRIPT[SCRIPT.index("function renderCompare()"):SCRIPT.index("// A chart of one city only")]
    assert "dailyCharts(" in compare and "hourChart" not in compare and "parkingChart" not in compare
    assert '...comparison(t("bikes")' in compare and 'more("bikes"' not in compare
    assert '"moms-air-qualkity-measurements": (charts) => hourChart' in SCRIPT
    assert '"cluj-parking": (charts) => parkingChart' in SCRIPT
    assert SCRIPT.index("fieldTable(card.fields)") < SCRIPT.index("parts.push(cardChart(card.id))")


def test_the_slow_tabs_are_prefetched_without_blocking():
    body = SCRIPT[SCRIPT.index("function prefetch()"):SCRIPT.index("const english = (tag")]
    assert "loadCompare();" in body and "loadMap();" in body and "await" not in body
    close = SCRIPT[SCRIPT.index("function closeLoader()"):SCRIPT.index("// One request per dataset")]
    assert close.index("showTab(state.tab)") < close.index("prefetch()")
    assert SCRIPT.index("const loadMap = once(") < SCRIPT.index("\nstart();")
    assert 'if (state.tab === "map") renderMap();' in SCRIPT


def test_side_by_side_values_never_break_inside_a_word():
    styles = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    assert "repeat(auto-fit, minmax(320px, 1fr))" in styles
    assert ".cities .city dd { text-align: right; white-space: nowrap; overflow-wrap: normal; }" in styles
    assert 'classList.toggle("long"' in SCRIPT


def test_data_owners_see_every_dataset_as_a_collapsed_row():
    body = SCRIPT[SCRIPT.index("function ownerRows("):SCRIPT.index("// --- Connector log")]
    assert "state.list?.datasets" in body and 'el("details"' in body and "open: openRows.has(row.id)" in body
    assert 'button("openAll", setAll(true))' in body and 'button("closeAll", setAll(false))' in body


def test_every_way_of_loading_ends_in_a_prefetch():
    body = SCRIPT[SCRIPT.index("async function loadEach()"):SCRIPT.index("// --- Hero")]
    assert body.count("return prefetch();") == 2 and "closeLoader();" in body


def test_the_data_card_tab_opens_on_a_landing_view():
    assert "if (!state.selected) return renderLanding(panel);" in SCRIPT
    assert '["si", "ro", "gr"].map(landingColumn)' in SCRIPT and 'loading: "lazy"' in SCRIPT
    assert 'href: "#card", class: "all-datasets"' in SCRIPT and "prefers-reduced-motion: reduce" in SCRIPT
    assert len(re.findall(r'allDatasets: "', SCRIPT)) == 4
