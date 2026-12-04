"""llm_check and eval, with the fake client only."""

from rosetta.agent import eval as bank_eval
from rosetta.agent import llm_check
from rosetta.agent.chat import Agent
from rosetta.config import get_settings
from tests.fake_llm import FakeClient, call, failure, say
from tests.insights_helpers import library

ENV = {"ROSETTA_LLM_PROVIDER": "anthropic", "ROSETTA_LLM_API_KEY": "syn-test-key"}


def test_llm_check(capsys):
    settings = get_settings(ENV)
    good = FakeClient(say("ready"), call(("ping", {})), say("42"))
    assert llm_check.check(settings, good) == 0
    assert llm_check.check(settings, FakeClient(failure())) == 1
    assert llm_check.check(settings, FakeClient(say("ready"), say("no tool"))) == 1
    out = capsys.readouterr().out
    assert "OK   one tool call" in out and "syn-test-key" not in out


def test_eval_reports_pass_and_fail(capsys):
    lib = library()
    lib._settings = get_settings({**ENV, "ROSETTA_DATA_DIR": str(lib.settings.data_dir)})
    agent = Agent(lib, client=FakeClient(call(("compare_air", {})), say("Compared."), say("No tool.")))
    item = next(q for q in bank_eval.load_bank() if q["id"] == "x-1")
    assert bank_eval.evaluate(agent, [(item, "en"), (item, "ro")]) == 1
    out = capsys.readouterr().out
    assert "PASS x-1 en" in out and "FAIL x-1 ro" in out and "1 of 2 passed" in out


def test_without_a_key_nothing_is_called(capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    assert llm_check.main() == 1 and bank_eval.main([]) == 1
    assert "The LLM is off" in capsys.readouterr().out
    assert [item["video"] for item, _ in bank_eval.cases(bank_eval.load_bank(), ["en"], True)] == \
        ["el", "sl", "ro", "en"]
