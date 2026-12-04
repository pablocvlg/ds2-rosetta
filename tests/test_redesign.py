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
