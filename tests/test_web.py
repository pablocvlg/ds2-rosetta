import json
import re

from fastapi.testclient import TestClient

from rosetta.main import WEB_DIR, app

SCRIPT = (WEB_DIR / "app.js").read_text(encoding="utf-8")
PAGE = (WEB_DIR / "index.html").read_text(encoding="utf-8")


def test_files_are_served():
    client = TestClient(app)
    for name in ("app.js", "styles.css"):
        assert name in PAGE and client.get(f"/{name}").status_code == 200


def test_page_has_the_tabs_and_languages():
    for tab in ("ask", "card", "compare", "owners", "connector"):
        assert f'id="tab-{tab}"' in PAGE and f'id="panel-{tab}"' in PAGE
    assert re.findall(r'data-lang="(\w+)"', PAGE) == ["en", "sl", "ro", "el"]


def test_api_addresses_are_relative():
    assert '"api/datasets' in SCRIPT and '"api/connector/log"' in SCRIPT and '"api/compare/air"' in SCRIPT and '"api/compare/bikes"' in SCRIPT and '"api/usage"' in SCRIPT
    assert not re.search(r"""["'`]/api""", SCRIPT)


def test_data_is_never_written_as_html():
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in SCRIPT


def test_every_language_has_every_string():
    strings = SCRIPT.split("const SUGGESTIONS")[0]
    blocks = dict(re.findall(r"\n  (en|sl|ro|el): \{(.*?)\n  \},", strings, re.S))
    keys = {lang: set(re.findall(r"\b(\w+): \"", block)) for lang, block in blocks.items()}
    assert set(keys) == {"en", "sl", "ro", "el"} and len(keys["en"]) > 50
    for lang in ("sl", "ro", "el"):
        assert keys[lang] == keys["en"], lang
    assert "DRAFTS" in SCRIPT


def test_badge_text_matches_the_server():
    from rosetta.library import LIVE_BADGE

    assert LIVE_BADGE == "LIVE · DS2 Connector" and 'startsWith("LIVE")' in SCRIPT


def test_ask_posts_with_a_relative_address_and_shows_writer_and_sources():
    assert 'fetch("api/ask"' in SCRIPT and "tz: ZONE" in SCRIPT
    for shown in ("result.written_by", "result.sources_line", "result.labels", "result.notes"):
        assert shown in SCRIPT


def test_three_suggestions_per_pilot_come_from_the_question_bank():
    from rosetta.agent import eval as bank_eval

    bank = bank_eval.load_bank()
    found = re.findall(r"\n    (gr|si|ro): (\[\".*\"\]),", SCRIPT)
    assert len(found) == 12
    for number, (_, listed) in enumerate(found):
        lang = ("en", "sl", "ro", "el")[number // 3]
        questions = json.loads(listed)
        assert len(questions) == 3 and set(questions) <= {item["text"][lang] for item in bank}


def test_answers_are_simple_markdown_built_without_parsing_html():
    # No JavaScript engine here: this checks the source. test_data_is_never_written_as_html covers the rest.
    body = SCRIPT[SCRIPT.index("const inline ="):SCRIPT.index("// Every answer says who wrote it")]
    for tag in ("strong", "ul", "li", "br", "p"):
        assert f'el("{tag}"' in body
    assert 'startsWith("- ")' in body and "...markdown(result.text)" in SCRIPT
    for parser in ("DOMParser", "createContextualFragment", "setHTML", "srcdoc"):
        assert parser not in SCRIPT
