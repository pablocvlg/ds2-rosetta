"""The Claude client and one conversation's tool loop (docs/PLAN.md section 11).

The key is only ever ROSETTA_LLM_API_KEY, passed explicitly: the SDK then reads
no credential from the environment.
"""

import json
import logging
import time

import anthropic

log = logging.getLogger(__name__)

BASE_URL = "https://api.anthropic.com"
FALLBACK_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 2000
CALL_TIMEOUT = 30.0
QUESTION_SECONDS = 60.0
TOOL_STEPS = 5


class ModelFailed(Exception):
    """This model gave no usable answer; another may."""


class KeyRejected(ModelFailed):
    """No model will answer with this key."""


def make_client(settings):
    """A client for the configured key, or None when the LLM is off."""
    if not settings.llm_enabled:
        return None
    return anthropic.Anthropic(
        api_key=settings.llm_api_key, base_url=BASE_URL, max_retries=0, timeout=CALL_TIMEOUT,
    )


class Conversation:
    """One question put to one model. `run_tool(name, arguments)` returns a tool result."""

    def __init__(self, client, model: str, effort: str, system: str, tools: list, question: str, run_tool,
                 deadline: float, clock=time.monotonic):
        self.client, self.model, self.effort, self.system, self.tools = client, model, effort, system, tools
        self.messages: list = [{"role": "user", "content": question}]
        self.run_tool, self.deadline, self.clock = run_tool, deadline, clock
        self.results: list[dict] = []
        self.steps = 0

    def _create(self):
        left = self.deadline - self.clock()
        if left <= 1:
            raise ModelFailed("out of time")
        try:
            return self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=self.system, tools=self.tools,
                messages=list(self.messages), output_config={"effort": self.effort},
                timeout=min(CALL_TIMEOUT, left),
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise KeyRejected(type(error).__name__) from None
        except Exception as error:  # unknown model, overloaded, timeout and anything else
            raise ModelFailed(type(error).__name__) from None

    def reply(self) -> str:
        """Runs tools until the model answers in text."""
        while True:
            response = self._create()
            if response.stop_reason == "tool_use":
                self.steps += 1
                if self.steps > TOOL_STEPS:
                    raise ModelFailed("too many tool steps")
                # Every block, unchanged, then all the results in one message.
                self.messages.append({"role": "assistant", "content": response.content})
                self.messages.append({"role": "user", "content": [
                    self._answer_call(block) for block in response.content if block.type == "tool_use"
                ]})
                continue
            if response.stop_reason not in ("end_turn", "stop_sequence"):
                raise ModelFailed(f"stopped: {response.stop_reason}")
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            if not text:
                raise ModelFailed("empty answer")
            self.messages.append({"role": "assistant", "content": response.content})
            return text

    def _answer_call(self, block) -> dict:
        result = self.run_tool(block.name, block.input)
        self.results.append(result)
        body = {k: result[k] for k in ("status", "facts", "labels")}
        out = {"type": "tool_result", "tool_use_id": block.id,
               "content": json.dumps(body, ensure_ascii=False, default=str)}
        if result["status"] == "error":
            out["is_error"] = True
        return out

    def reword(self, words: list[str]) -> str:
        """Asks again after an answer used the application's internal words."""
        self.messages.append({"role": "user", "content": (
            f"Your answer was rejected: it uses internal words ({', '.join(words)}). Write the whole answer again "
            "in the same language, in everyday words: no field names, no mention of tools or facts, and say that "
            "something is not confirmed in the answer's own language. Use only numbers that the results give."
        )})
        return self.reply()

    def correct(self, rejected: list[str]) -> str:
        """Asks again after the guard rejected numbers."""
        self.messages.append({"role": "user", "content": (
            "Your answer was rejected: these numbers are not in the tool results: "
            f"{', '.join(rejected)}. Write the whole answer again in the same language, using only numbers that "
            "the tool results give, as digits. Leave out anything you would have to calculate."
        )})
        return self.reply()
