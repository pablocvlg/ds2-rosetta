"""The question bank against the real LLM. Run only when Pablo asks.

    python -m rosetta.agent.eval                 all questions in all four languages
    python -m rosetta.agent.eval --lang en       one language
    python -m rosetta.agent.eval --video         only the four video questions
    python -m rosetta.agent.eval --ids gr-3,x-4  only these questions, in all four languages

A case passes when the LLM wrote the answer and called the expected tool.
Answers are not written to the usage log the owner view reads.
"""

import argparse
import sys
import tempfile
import time
from pathlib import Path

import yaml

from rosetta.config import LANGUAGES

BANK = Path(__file__).resolve().parents[2] / "tests" / "question_bank.yaml"


def load_bank(path: Path = BANK) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]


def cases(bank: list[dict], languages, video_only: bool = False):
    for item in bank:
        if video_only:
            if item.get("video"):
                yield item, item["video"]
            continue
        for lang in languages:
            yield item, lang


def evaluate(agent, selected) -> int:
    passed = total = rejections = 0
    for item, lang in selected:
        total += 1
        started = time.monotonic()
        result = agent.answer(item["text"][lang], lang)
        seconds = time.monotonic() - started
        good = result["written_by"] != "template" and item["tool"] in result["tools"]
        passed += good
        rejections += result["guard"]["rejections"]
        line = f"{'PASS' if good else 'FAIL'} {item['id']} {lang} {seconds:5.1f} s  {result['written_by']}"
        line += f"  tools: {', '.join(result['tools']) or 'none'}"
        if result["guard"]["rejections"]:
            line += f"  rejected: {', '.join(result['guard']['rejected_numbers'])}"
        if result["model_failures"]:
            line += f"  failures: {', '.join(f['model'] + ' ' + f['reason'] for f in result['model_failures'])}"
        print(line)
    print(f"{passed} of {total} passed; {rejections} guard rejections.")
    return 0 if passed == total else 1


def main(argv=None) -> int:
    from dotenv import load_dotenv

    from rosetta.agent.chat import Agent
    from rosetta.config import get_settings
    from rosetta.library import Library
    from rosetta.usage import UsageLog

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang", choices=LANGUAGES)
    parser.add_argument("--video", action="store_true")
    parser.add_argument("--ids", help="comma-separated question ids")
    args = parser.parse_args(argv)
    bank = load_bank()
    if args.ids is not None:
        wanted = [i.strip() for i in args.ids.split(",") if i.strip()]
        unknown = sorted(set(wanted) - {item["id"] for item in bank})
        if unknown or not wanted:
            parser.error(f"unknown question ids: {', '.join(unknown) or 'none given'}")
        bank = [item for item in bank if item["id"] in wanted]
    load_dotenv(".env")
    settings = get_settings()
    if not settings.llm_enabled:
        print("The LLM is off: set ROSETTA_LLM_PROVIDER=anthropic and ROSETTA_LLM_API_KEY in .env.")
        return 1
    with tempfile.TemporaryDirectory() as scratch:
        agent = Agent(Library(settings), usage=UsageLog(Path(scratch)))
        selected = cases(bank, [args.lang] if args.lang else LANGUAGES, args.video)
        return evaluate(agent, selected)


if __name__ == "__main__":
    sys.exit(main())
