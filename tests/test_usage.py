from rosetta.agent.chat import Agent
from rosetta.config import get_settings
from rosetta.usage import UsageLog
from tests.insights_helpers import library


def test_answers_are_logged_for_the_owner(tmp_path):
    bot = Agent(library(), usage=UsageLog(tmp_path))
    for number in range(4):
        bot.answer(f"Where can I park? {number}", "en")
    bot.answer("Which datasets do you have?", "en")
    summary = bot.usage.summary("cluj-parking")["datasets"][0]
    assert summary["questions"] == 4 and summary["languages"] == {"en": 4}
    assert summary["tools"] == {"mobility_now": 4} and summary["last_used"]
    assert summary["agreements"] == [] and len(summary["latest_questions"]) == 3
    assert summary["latest_questions"][0].endswith("3")
    # Listing the datasets uses none of their data.
    assert {d["dataset_id"] for d in bot.usage.summary()["datasets"]} == {"cluj-parking", "clujbike-stations"}
    owner = bot.answer("How was my parking data used?", "en")
    assert owner["tools"] == ["dataset_usage"] and "used in 4 answers" in owner["text"]
    assert "usage log" in owner["sources_line"]


def test_question_text_can_be_left_out(tmp_path):
    lib = library()
    lib._settings = get_settings({"ROSETTA_USAGE_LOG_QUESTIONS": "false", "ROSETTA_DATA_DIR": str(tmp_path)})
    bot = Agent(lib)
    bot.answer("Where can I park, secretly?", "en")
    assert "secretly" not in (tmp_path / "usage.jsonl").read_text(encoding="utf-8")
    assert bot.usage.summary()["datasets"][0]["latest_questions"] == []


def test_a_log_that_cannot_be_written_or_read(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("not a directory")
    assert Agent(library(), usage=UsageLog(blocked)).answer("Where can I park?")["text"]
    (tmp_path / "usage.jsonl").write_text('broken\n[1]\n{"datasets": ["a"]}\n')
    assert UsageLog(tmp_path).summary()["answers_logged"] == 1


def test_agreements_are_shown_to_the_owner(tmp_path):
    log = UsageLog(tmp_path)
    log.record(lang="sl", question="q", tools=["explain_air"], datasets=["a"], fields={"a": ["pm10"]},
               agreements={"a": "syn-agreement"}, written_by="template")
    summary = log.summary("a")["datasets"][0]
    assert summary["agreements"] == ["syn-agreement"] and summary["fields"] == {"pm10": 1}
