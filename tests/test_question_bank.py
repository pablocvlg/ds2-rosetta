"""The question bank in template mode: the right tool, an answer, in every language."""

import pytest

from rosetta.agent import eval as bank_eval
from rosetta.agent import guard, router
from rosetta.agent.chat import Agent
from rosetta.config import LANGUAGES
from tests.insights_helpers import library

BANK = bank_eval.load_bank()
CASES = [pytest.param(item, lang, id=f"{item['id']}-{lang}") for item, lang in bank_eval.cases(BANK, LANGUAGES)]
VIDEO = {
    "el": ("water_vs_yield", None),
    "sl": ("explain_air", {"city": "murska-sobota", "period": "yesterday"}),
    "ro": ("mobility_now", None),
    "en": ("compare_air", None),
}


@pytest.fixture(scope="module")
def shared():
    return library()


def test_the_bank_has_twenty_questions_in_four_languages():
    assert len(BANK) == 20 and len({q["id"] for q in BANK}) == 20
    for item in BANK:
        assert set(item["text"]) == set(LANGUAGES)
    for pilot in ("gr-", "si-", "ro-", "x-"):
        assert sum(q["id"].startswith(pilot) for q in BANK) == 5


def test_the_video_questions_are_word_for_word():
    english = [q["text"]["en"] for q in BANK if q.get("video")]
    assert english == [
        "Did the fields that got more water yield more?",
        "Where was the air worst yesterday, and is traffic to blame?",
        "Where can I park and take a bike near the centre right now?",
        "How does Murska Sobota's air compare with Cluj's?",
    ]
    for item in BANK:
        if item.get("video"):
            tool, arguments = VIDEO[item["video"]]
            for lang in LANGUAGES:
                found, given = router.route(item["text"][lang], lang)
                assert found == tool, lang
                if lang == item["video"] and arguments is not None:
                    assert given == arguments


@pytest.mark.parametrize("item, lang", CASES)
def test_question(shared, item, lang):
    result = Agent(shared).answer(item["text"][lang], lang)
    assert result["tools"] == [item["tool"]]
    assert result["written_by"] == "template" and result["text"]
    assert not result["text"].startswith("I cannot answer"), result["text"]
    assert bool(result["notes"]) == (lang != "en")
    if result["sources"]:
        assert "TEST DATA" in result["sources_line"]
