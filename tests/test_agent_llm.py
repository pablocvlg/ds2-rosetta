"""The LLM loop with a fake client: tool steps, the guard, the retry and the fallbacks."""

import json

import anthropic
import pytest

from rosetta.agent import llm
from rosetta.agent.chat import Agent
from rosetta.config import get_settings
from tests.fake_llm import FakeClient, call, failure, say
from tests.insights_helpers import library

LLM_ENV = {"ROSETTA_LLM_PROVIDER": "anthropic", "ROSETTA_LLM_API_KEY": "syn-test-key"}
SONNET, HAIKU = "claude-sonnet-5-5", "claude-haiku-5-5"
QUESTION = "Did the fields that got more water yield more?"


def agent(*script, **env):
    lib = library()
    lib._settings = get_settings({**LLM_ENV, "ROSETTA_DATA_DIR": str(lib.settings.data_dir), **env})
    client = FakeClient(*script)
    return Agent(lib, client=client), client


def tool_results(request) -> list[dict]:
    return [json.loads(block["content"]) for block in request["messages"][-1]["content"]]


def quote_cotton(request):
    """Answers with a t/ha value read from the tool result."""
    cotton = tool_results(request)[0]["facts"]["crops"][0]
    return say(f"Cotton yielded {cotton['median_yield_t_per_ha']} t/ha with {cotton['median_water_m3_per_ha']} m³/ha.")


def test_tool_loop_appends_every_block_and_all_results():
    first = call(("water_vs_yield", {}), preface="Looking.")
    second = call(("compare_bikes", {}), ("nothing", {}))
    bot, client = agent(first, second, say("Done: 2 crops."))
    result = bot.answer(QUESTION, "en")
    assert result["written_by"] == SONNET
    assert result["tools"] == ["water_vs_yield", "compare_bikes", "nothing"]
    last = client.requests[-1]["messages"]
    assert last[1] == {"role": "assistant", "content": first.content}  # thinking block included, unchanged
    assert last[3]["content"] is second.content
    assert [b["tool_use_id"] for b in last[4]["content"]] == ["toolu_0", "toolu_1"]
    assert last[4]["content"][1]["is_error"] is True
    request = client.requests[0]
    assert request["model"] == SONNET and request["max_tokens"] == 2000
    assert request["output_config"] == {"effort": "low"} and 0 < request["timeout"] <= 30
    assert not {"thinking", "temperature", "tool_choice"} & set(request)
    assert "as digits, never as words" in request["system"]


def test_effort_and_language_come_from_settings_and_question():
    bot, client = agent(say("Γεια."), ROSETTA_LLM_EFFORT="medium")
    result = bot.answer("Γεια", "el")
    assert client.requests[0]["output_config"] == {"effort": "medium"}
    assert "Answer in Greek" in client.requests[0]["system"] and result["lang"] == "el"


def test_quoted_conversions_pass_the_guard_and_code_writes_the_sources():
    bot, _ = agent(call(("water_vs_yield", {"crop": "cotton"})), quote_cotton)
    result = bot.answer(QUESTION, "el")
    assert result["written_by"] == SONNET and result["guard"]["rejections"] == 0
    assert result["sources_line"].startswith("Πηγές: gr-crop-yield (λήψη ")
    assert result["sources_line"].endswith("TEST DATA")
    assert result["answer"].endswith(result["sources_line"])


def test_the_models_own_sources_line_is_removed():
    bot, _ = agent(call(("compare_bikes", {})), say("Two cities.\nSources: made up (agreement 777)"))
    result = bot.answer("bikes", "en")
    assert "made up" not in result["answer"] and result["answer"].count("Sources:") == 1


def test_rejection_then_retry():
    bot, client = agent(call(("water_vs_yield", {})), say("Cotton yielded 987.6 t/ha."), say("Cotton: 14 fields."))
    result = bot.answer(QUESTION, "en")
    assert result["written_by"] == SONNET and result["text"] == "Cotton: 14 fields."
    assert result["guard"] == {"rejections": 1, "rejected_numbers": ["987.6"]}
    retry = client.requests[-1]["messages"][-1]
    assert retry["role"] == "user" and "987.6" in retry["content"]


def test_two_rejections_fall_back_to_the_template():
    bot, client = agent(call(("water_vs_yield", {})), say("987.6 t/ha."), say("Still 987.6 t/ha."))
    result = bot.answer(QUESTION, "sl")
    assert result["written_by"] == "template" and result["lang"] == "en" and result["notes"]
    assert result["text"].startswith("In this data, ") and "cotton" in result["text"] and "987.6" not in result["answer"]
    assert result["guard"]["rejections"] == 2 and len(client.requests) == 3  # no second model


def test_a_number_without_any_tool_call_is_rejected():
    bot, _ = agent(say("The yield was 512 kg."), say("It was 512 kg."))
    result = bot.answer(QUESTION, "en")
    assert result["written_by"] == "template" and result["tools"] == ["water_vs_yield"]


@pytest.mark.parametrize("error", [
    failure(),  # unknown model
    failure(anthropic.OverloadedError, 529),
    failure(anthropic.RateLimitError, 429),
    failure(anthropic.BadRequestError, 400),
    TimeoutError("slow"),
    say("", "refusal"),
    say("Half an ans", "max_tokens"),
])
def test_haiku_is_tried_once_when_the_model_fails(error):
    bot, client = agent(error, say("From the fallback."))
    result = bot.answer(QUESTION, "en")
    assert result["written_by"] == HAIKU and result["text"] == "From the fallback."
    assert [r["model"] for r in client.requests] == [SONNET, HAIKU]


def test_haiku_starts_afresh_and_tools_run_once():
    bot, client = agent(call(("compare_bikes", {})), failure(), call(("compare_bikes", {})), say("Two cities."))
    result = bot.answer("bikes", "en")
    assert result["written_by"] == HAIKU and result["tools"] == ["compare_bikes"]
    assert len(client.requests[2]["messages"]) == 1


def test_both_models_failing_gives_the_template():
    bot, client = agent(failure(), failure())
    result = bot.answer(QUESTION, "en")
    assert result["written_by"] == "template" and "In this data" in result["text"]
    assert len(client.requests) == 2 and len(result["model_failures"]) == 2


def test_a_rejected_key_goes_straight_to_the_template():
    bot, client = agent(failure(anthropic.AuthenticationError, 401))
    assert bot.answer(QUESTION, "en")["written_by"] == "template"
    assert len(client.requests) == 1


def test_haiku_as_the_chosen_model_is_not_tried_twice():
    bot, client = agent(failure(), ROSETTA_LLM_MODEL=HAIKU)
    assert bot.answer(QUESTION, "en")["written_by"] == "template" and len(client.requests) == 1


def test_five_tool_steps_at_most():
    bot, client = agent(*[call(("compare_bikes", {}))] * 12)
    result = bot.answer("bikes", "en")
    assert result["written_by"] == "template"
    assert len(client.requests) == 12  # 5 steps and a refused 6th, for each of the two models


def test_time_runs_out():
    ticks = iter([0, 0, 61, 61, 61])
    bot, client = agent(call(("compare_bikes", {})))
    bot._clock = lambda: next(ticks)
    result = bot.answer("bikes", "en")
    assert result["written_by"] == "template" and len(client.requests) == 1


def test_the_client_gets_the_rosetta_key_and_nothing_else(monkeypatch):
    made = []
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kwargs: made.append(kwargs) or "client")
    assert llm.make_client(get_settings(LLM_ENV)) == "client"
    assert made == [{"api_key": "syn-test-key", "base_url": "https://api.anthropic.com",
                     "max_retries": 0, "timeout": 30.0}]
    for env in ({}, {"ROSETTA_LLM_PROVIDER": "anthropic"}, {"ROSETTA_LLM_API_KEY": "k"}):
        assert llm.make_client(get_settings(env)) is None
    assert len(made) == 1


def test_the_real_client_reads_no_other_credential(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "syn-other-token")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://elsewhere.invalid")
    client = llm.make_client(get_settings(LLM_ENV))
    assert (client.api_key, client.auth_token) == ("syn-test-key", None)
    assert client.base_url.host == "api.anthropic.com"


def test_sources_name_the_agreement():
    from rosetta.agent.chat import sources_line

    source = {"dataset_id": "a", "status": "ok", "agreement_id": "syn-1", "fetched_at": "2026-12-04T09:30:00+00:00"}
    result = {"tool": "data_card", "sources": [source], "labels": ["SNAPSHOT"]}
    assert sources_line([result], "en") == "Sources: a (agreement syn-1, fetched 2026-12-04 09:30 UTC) · SNAPSHOT"
