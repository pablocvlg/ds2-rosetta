"""One plain call and one tool call with the real key. Run only when Pablo asks.

    python -m rosetta.agent.llm_check
"""

import sys
import time

from rosetta.agent import llm

PING_TOOL = {
    "name": "ping", "description": "Returns the number the check expects.",
    "input_schema": {"type": "object", "properties": {}},
}


def check(settings, client) -> int:
    seen = []

    def run_tool(name, arguments):
        seen.append(name)
        return {"status": "ok", "facts": {"value": 42}, "labels": []}

    steps = (
        ("one call", "Reply with the single word: ready", []),
        ("one tool call", "Call the ping tool, then tell me the value it returns.", [PING_TOOL]),
    )
    for title, question, tools in steps:
        started = time.monotonic()
        talk = llm.Conversation(client, settings.llm_model, settings.llm_effort, "You are a connection check.",
                                tools, question, run_tool, started + llm.QUESTION_SECONDS)
        try:
            text = talk.reply()
        except llm.ModelFailed as error:
            print(f"FAIL {title}: {settings.llm_model}: {error}")
            return 1
        if tools and not seen:
            print(f"FAIL {title}: the model did not call the tool")
            return 1
        print(f"OK   {title}: {settings.llm_model}, {time.monotonic() - started:.1f} s: {text[:100]}")
    return 0


def main() -> int:
    from dotenv import load_dotenv

    from rosetta.config import get_settings

    load_dotenv(".env")
    settings = get_settings()
    client = llm.make_client(settings)
    if client is None:
        print("The LLM is off: set ROSETTA_LLM_PROVIDER=anthropic and ROSETTA_LLM_API_KEY in .env.")
        return 1
    return check(settings, client)


if __name__ == "__main__":
    sys.exit(main())
