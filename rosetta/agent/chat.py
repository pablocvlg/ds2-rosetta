"""One question to one answer: the LLM, the guard, one retry, then template text.

The sources line and the data labels are always written here, by code.
"""

import json
import logging
import time
from datetime import UTC, tzinfo
from pathlib import Path
from string import Template

from rosetta.agent import guard, llm, router, sources, templates, tools, wording
from rosetta.clock import PILOT_TIME, local_text, pilot_text, viewer_zone
from rosetta.config import LANGUAGES
from rosetta.library import Library
from rosetta.usage import UsageLog

log = logging.getLogger(__name__)

PROMPT = Path(__file__).parent / "prompts" / "system.md"
LANGUAGE_NAMES = {"en": "English", "sl": "Slovenian", "ro": "Romanian", "el": "Greek"}
SOURCE_WORDS = {  # heading, agreement, fetched, unavailable, usage log
    "en": ("Sources", "agreement", "fetched", "unavailable", "this agent's usage log"),
    "sl": ("Viri", "pogodba", "preneseno", "ni na voljo", "dnevnik uporabe tega agenta"),
    "ro": ("Surse", "acord", "preluat", "indisponibil", "jurnalul de utilizare al agentului"),
    "el": ("Πηγές", "συμφωνία", "λήψη", "μη διαθέσιμο", "αρχείο χρήσης του βοηθού"),
}
MAX_RENDERED = 3
ENGLISH_ONLY = "Template answers are in English only."
_UNSET = object()


def sources_of(results: list[dict]) -> list[dict]:
    found: dict[str, dict] = {}
    for result in results:
        for source in result["sources"]:
            found.setdefault(source["dataset_id"], source)
    return list(found.values())


def labels_of(results: list[dict]) -> list[str]:
    return sorted({label for r in results for label in r["labels"]}, reverse=True)


def pilot_zone(results: list[dict], registry) -> str | None:
    """The zone of the first pilot the answer draws on: every time in it is given in that one."""
    for source in sources_of([r for r in results if r["tool"] != "list_datasets"]):
        dataset = registry.get(source["dataset_id"]) if registry else None
        if dataset and dataset.timezone in PILOT_TIME:
            return dataset.timezone
    return None


def sources_line(results: list[dict], lang: str, zone: tzinfo = UTC, registry=None) -> str:
    pilot = pilot_zone(results, registry)
    heading, agreement, fetched, unavailable, usage = SOURCE_WORDS[lang]
    parts = []
    # A list of datasets would otherwise name all fifteen: it says how many instead.
    listed = [r for r in results if r["tool"] == "list_datasets"]
    for source in sources_of([r for r in results if r["tool"] != "list_datasets"]):
        details = []
        if source["status"] == "unavailable":
            details.append(unavailable)
        if source["agreement_id"]:
            details.append(f"{agreement} {source['agreement_id']}")
        if source["fetched_at"]:
            when = (pilot_text(source["fetched_at"], pilot, lang) if pilot
                    else local_text(source["fetched_at"], zone))
            details.append(f"{fetched} {when}")
        if source["status"] == "stale":
            details.append("stale")
        parts.append(source["dataset_id"] + (f" ({', '.join(details)})" if details else ""))
    if listed:
        parts.append(f"DS2 datasets × {len(sources_of(listed))}")
    if any(r["tool"] == "dataset_usage" for r in results):
        parts.append(usage)
    if not parts:
        return ""
    labels = labels_of(results)
    return f"{heading}: " + "; ".join(parts) + (f" · {' · '.join(labels)}" if labels else "")


class Agent:
    def __init__(self, library: Library, client=_UNSET, usage: UsageLog | None = None, clock=time.monotonic):
        self.library = library
        self._client = client
        self._usage = usage
        self._clock = clock

    @property
    def client(self):
        if self._client is _UNSET:
            try:
                self._client = llm.make_client(self.library.settings)
            except Exception as error:  # a bad setting must not stop template answers
                log.warning("no LLM client (%s)", type(error).__name__)
                self._client = None
        return self._client

    @property
    def usage(self) -> UsageLog:
        if self._usage is None:
            settings = self.library.settings
            self._usage = UsageLog(settings.data_dir, settings.usage_log_questions, self.library.now)
        return self._usage

    def system_prompt(self, lang: str) -> str:
        registry = self.library.store.registry
        return Template(PROMPT.read_text(encoding="utf-8")).safe_substitute(
            app_name=self.library.settings.app_name,
            language=LANGUAGE_NAMES[lang],
            today=self.library.now().date().isoformat(),
            datasets="\n".join(f"{d.id}: {d.title}" for d in registry),
        )

    def answer(self, question: str, lang: str | None = None, tz: str | None = None) -> dict:
        lang = lang if lang in LANGUAGES else self.library.settings.default_lang
        question = question.strip()
        zone = viewer_zone(tz)
        done: dict[str, dict] = {}  # each tool call runs once per question

        def run_tool(name, arguments, tool_lang=lang):
            if name == "explain_air" and isinstance(arguments, dict) and not router.names_a_place(question):
                greek = self.library.table("gr-air-quality-v2")[0].status != "unavailable" if lang == "el" else False
                arguments = {**arguments, "city": router.default_city(lang, greek)}
            key = json.dumps([name, arguments, tool_lang], sort_keys=True, default=str)
            if key not in done:
                done[key] = tools.run(self.library, self.usage, name, arguments, zone, tool_lang)
            return done[key]

        trace = {"rejections": 0, "rejected_numbers": [], "words": [], "model_failures": []}
        written = self._ask_models(question, lang, run_tool, trace) if self.client is not None else None
        if written:
            text, results, written_by = written
            answer_lang = lang
        else:
            text, results = self._from_template(question, lang, lambda n, a: run_tool(n, a, "en"), trace.pop("results", []))
            text = wording.numbers(wording.plain(text))
            written_by, answer_lang = "template", "en"
        used = sources.used(results, text)
        line = sources_line(used, answer_lang, zone, self.library.store.registry)
        labels = labels_of(results)
        if not line and labels:
            line = " · ".join(labels)
        self._log(question, lang, results, written_by)
        notes = [ENGLISH_ONLY] if written_by == "template" and lang != "en" else []
        trace.pop("results", None)
        return {
            "answer": f"{text}\n\n{line}" if line else text,
            "text": text,
            "sources_line": line,
            "sources": sources_of(used),
            "labels": labels,
            "lang": answer_lang,
            "requested_lang": lang,
            "written_by": written_by,
            "tools": [r["tool"] for r in results],
            "notes": notes,
            "guard": {"rejections": trace["rejections"], "rejected_numbers": trace["rejected_numbers"]},
            "model_failures": trace["model_failures"],
            "internal_words": trace["words"],
        }

    def _ask_models(self, question, lang, run_tool, trace) -> tuple[str, list, str] | None:
        settings = self.library.settings
        try:
            system = self.system_prompt(lang)
        except Exception as error:
            log.warning("no system prompt (%s)", type(error).__name__)
            return None
        deadline = self._clock() + llm.QUESTION_SECONDS
        ids = [d.id for d in self.library.store.registry]
        for model in dict.fromkeys([settings.llm_model, llm.FALLBACK_MODEL]):
            talk = llm.Conversation(self.client, model, settings.llm_effort, system, tools.SPECS, question,
                                    run_tool, deadline, self._clock)
            try:
                text = talk.reply()
                for attempt in range(2):
                    rejected = guard.check(guard.strip_sources(text), [r["facts"] for r in talk.results], lang, ids)
                    words = [] if rejected else wording.internal_words(guard.strip_sources(text))
                    if not rejected and not words:
                        break
                    if rejected:
                        trace["rejections"] += 1
                        trace["rejected_numbers"] += rejected
                    else:
                        trace["words"] += words
                    if attempt:
                        trace["results"] = talk.results
                        return None
                    text = talk.correct(rejected) if rejected else talk.reword(words)
                text = wording.numbers(guard.strip_sources(text), lang)
                if text:
                    return text, talk.results, model
                raise llm.ModelFailed("empty answer")
            except llm.ModelFailed as error:
                log.warning("%s gave no answer (%s)", model, error)
                trace["model_failures"].append({"model": model, "reason": str(error)})
                trace["results"] = talk.results
                if isinstance(error, llm.KeyRejected):
                    return None
        return None

    def _from_template(self, question, lang, run_tool, called: list) -> tuple[str, list]:
        """The template text of what the model looked up, else of what the router picks."""
        results = [r for r in {id(r): r for r in called}.values() if r["status"] != "error"][-MAX_RENDERED:]
        if not results:
            name, arguments = router.route(question, lang)
            if name is None:
                return templates.HELP, []
            result = run_tool(name, arguments)
            if result["status"] == "error" and "crop" in arguments:  # the data may name crops otherwise
                result = run_tool(name, {k: v for k, v in arguments.items() if k != "crop"})
            results = [result]
        return "\n\n".join(templates.render(r) for r in results), results

    def _log(self, question, lang, results, written_by) -> None:
        datasets, fields, agreements = [], {}, {}
        for result in results:
            used = tools.datasets_used(result)
            datasets += used
            for name, found in tools.fields_used(result).items():
                fields[name] = list(dict.fromkeys(fields.get(name, []) + found))
            agreements.update({s["dataset_id"]: s["agreement_id"] for s in result["sources"]
                               if s["agreement_id"] and s["dataset_id"] in used})
        self.usage.record(
            lang=lang, question=question, tools=[r["tool"] for r in results],
            datasets=list(dict.fromkeys(datasets)), fields=fields, agreements=agreements, written_by=written_by,
        )
