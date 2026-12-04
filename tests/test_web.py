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
    for tab in ("ask", "card", "connector"):
        assert f'id="tab-{tab}"' in PAGE and f'id="panel-{tab}"' in PAGE
    assert re.findall(r'data-lang="(\w+)"', PAGE) == ["en", "sl", "ro", "el"]


def test_api_addresses_are_relative():
    assert '"api/datasets' in SCRIPT and '"api/connector/log"' in SCRIPT
    assert not re.search(r"""["'`]/api""", SCRIPT)


def test_data_is_never_written_as_html():
    for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert risky not in SCRIPT


def test_every_language_has_every_string():
    blocks = dict(re.findall(r"\n  (en|sl|ro|el): \{(.*?)\n  \},", SCRIPT, re.S))
    keys = {lang: set(re.findall(r"\b(\w+): \"", block)) for lang, block in blocks.items()}
    assert set(keys) == {"en", "sl", "ro", "el"} and len(keys["en"]) > 50
    for lang in ("sl", "ro", "el"):
        assert keys[lang] == keys["en"], lang
    assert "DRAFTS" in SCRIPT


def test_badge_text_matches_the_server():
    from rosetta.library import LIVE_BADGE

    assert LIVE_BADGE == "LIVE · DS2 Connector" and 'startsWith("LIVE")' in SCRIPT
