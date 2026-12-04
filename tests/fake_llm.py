"""A stand-in for the Claude client: replies from a script and records each request."""

import copy
from types import SimpleNamespace

import anthropic
import httpx2


def say(text: str, stop: str = "end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


def call(*calls, preface: str = ""):
    """A tool_use turn: call(("compare_air", {}), ("compare_bikes", {}))."""
    content = [SimpleNamespace(type="thinking", thinking="", signature="sig")]
    if preface:
        content.append(SimpleNamespace(type="text", text=preface))
    content += [SimpleNamespace(type="tool_use", id=f"toolu_{i}", name=name, input=arguments)
                for i, (name, arguments) in enumerate(calls)]
    return SimpleNamespace(stop_reason="tool_use", content=content)


def failure(kind=anthropic.NotFoundError, status: int = 404):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return kind("scripted failure", response=httpx2.Response(status, request=request), body=None)


class FakeClient:
    def __init__(self, *script):
        self.script = list(script)
        self.requests: list[dict] = []
        self.messages = self

    def create(self, **request):
        self.requests.append({**request, "messages": copy.copy(request["messages"])})
        if not self.script:
            raise AssertionError("the agent asked more often than the script allows")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step(request) if callable(step) else step
