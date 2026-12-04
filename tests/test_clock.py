from rosetta.agent.chat import Agent
from rosetta.clock import local_text, viewer_zone
from rosetta.main import WEB_DIR
from tests.insights_helpers import library


def test_local_text_names_the_zone():
    moment = "2026-12-04T08:04:00+00:00"
    assert local_text(moment, viewer_zone("Europe/Madrid")) == "2026-12-04 09:04 CET"
    for unknown in (None, "", "Nowhere/City", "../etc"):
        assert local_text(moment, viewer_zone(unknown)) == "2026-12-04 08:04 UTC"


def test_the_sources_line_uses_one_pilot_zone():
    result = Agent(library()).answer("How does Murska Sobota's air compare with Cluj's?", "en", "Europe/Madrid")
    line = result["sources_line"]  # one zone for all of it: the first pilot's
    assert "Murska Sobota time" in line and "UTC" not in line and "CET" not in line and "Cluj time" not in line


def test_the_page_has_no_utc_labels_and_names_the_source_row():
    script = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    assert "UTC" not in script and 'timeZoneName: "short"' in script
    assert '[t("source"), names[p.source]' in script and 'source: "Source"' in script
