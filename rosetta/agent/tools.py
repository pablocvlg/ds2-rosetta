"""The tools the agent can call: their schemas and one dispatcher that never raises."""

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from rosetta.agent import wording
from rosetta.agent.wording import vehicle_words
from rosetta.clock import PILOT_TIME, local_text, pilot_text
from rosetta.connector.edc import ConnectorError
from rosetta.insights import agri, air, mobility, query
from rosetta.insights.names import field_names, rename
from rosetta.insights.common import Session, ToolError, tool

MAX_CARD_FIELDS = 30
MAX_CARD_FLAGS = 15
DIRECT_NOTE = ("The data was accessed through DS2 Portal transfers; agreement ids are not exposed in this mode.")


def _known(session: Session, dataset_id: str):
    if session.library.store.registry.get(dataset_id) is None:
        names = ", ".join(d.id for d in session.library.store.registry)
        raise ToolError(f"Unknown dataset {dataset_id!r}. The datasets are: {names}.")
    return session.load(dataset_id)


def _card(session: Session, dataset_id: str) -> dict:
    _known(session, dataset_id)
    return session.library.card(dataset_id)


@tool
def list_datasets(session: Session, pilot: str | None = None) -> dict:
    wanted = str(pilot or "").strip().lower() or None
    if wanted and wanted not in ("si", "ro", "gr"):
        raise ToolError("pilot must be si, ro or gr.")
    session.library.datasets(load=True)  # pulls them side by side
    items = []
    for dataset in session.library.store.registry:
        if wanted and dataset.pilot != wanted:
            continue
        entry = session.load(dataset.id).entry
        provenance = entry.provenance
        items.append({
            "id": dataset.id, "pilot": dataset.pilot, "title": dataset.title, "kind": dataset.kind,
            "status": entry.status, "rows": len(entry.records) if provenance else None,
            "fetched_at": provenance.fetched_at.isoformat(timespec="seconds") if provenance else None,
        })
    return {"pilot": wanted, "count": len(items),
            "available": sum(i["status"] != "unavailable" for i in items), "datasets": items}


@tool
def data_card(session: Session, dataset_id: str) -> dict:
    card = _card(session, dataset_id)
    keys = ("name", "type", "filled_percent", "meaning", "unit", "min", "median", "max", "codes", "unexplained_codes")
    return {
        **{k: card[k] for k in ("id", "pilot", "title", "kind", "status", "rows", "period", "usual_interval",
                                "entities", "freshness", "relations", "conversions", "caveats", "reference")},
        "fields_total": len(card["fields"]),
        "fields": [{k: f.get(k) for k in keys if f.get(k) not in (None, "", {}, [])}
                   for f in card["fields"][:MAX_CARD_FIELDS]],
        "quality": _quality(card),
    }


def _quality(card: dict) -> dict:
    flags = card["quality"]["flags"]
    return {
        "overall": card["quality"]["overall"],
        "flags_total": len(flags),
        "flags": [{k: f.get(k) for k in ("type", "severity", "field", "count", "message")}
                  for f in flags[:MAX_CARD_FLAGS]],
    }


@tool
def quality_check(session: Session, dataset_id: str) -> dict:
    card = _card(session, dataset_id)
    return {"id": dataset_id, "title": card["title"], "status": card["status"], "rows": card["rows"],
            "period": card["period"], "freshness": card["freshness"], **_quality(card),
            "caveats": card["caveats"]}


@tool
def dataset_usage(session: Session, dataset_id: str | None = None, usage=None, zone=UTC) -> dict:
    if usage is None:
        raise ToolError("The usage log is not available.")
    if dataset_id and session.library.store.registry.get(dataset_id) is None:
        raise ToolError(f"Unknown dataset {dataset_id!r}.")
    summary = usage.summary(dataset_id or None)
    # The one headline: what the per-dataset counts add up to.
    del summary["answers_logged"]
    settings = session.library.settings
    connector = session.library.store.connector if settings.mode == "live" else None
    for item in summary["datasets"]:
        try:
            own = session.library.store.registry.get(dataset_id or summary["datasets"][0]["dataset_id"])
            item["last_used_text"] = (pilot_text(item["last_used"], own.timezone)
                                      if own and own.timezone in PILOT_TIME else local_text(item["last_used"], zone))
        except (TypeError, ValueError):  # no time, or a damaged log line
            item["last_used_text"] = None
        try:
            by_hand = bool(connector and connector.direct_entry(item["dataset_id"]))
        except ConnectorError:
            by_hand = False
        if by_hand and not item["agreements"]:
            item["agreements_note"] = DIRECT_NOTE
    return {"dataset_asked": dataset_id or None, **summary}


# --- Schemas -----------------------------------------------------------------


def _spec(name: str, description: str, properties: dict, required: tuple = ()) -> dict:
    return {"name": name, "description": description,
            "input_schema": {"type": "object", "properties": properties, "required": list(required)}}


def _text(description: str, values: tuple = ()) -> dict:
    return {"type": "string", "description": description, **({"enum": list(values)} if values else {})}


PERIOD = _text("today, yesterday, last_7_days, 2026, 2026-11, 2026-11-03 or 2026-11-01..2026-11-30. Omit for all data.")
DATASET = _text("A dataset id from the list in the instructions.")

SPECS = [
    _spec("list_datasets", "The datasets with their status, row counts and fetch times.",
          {"pilot": _text("si, ro or gr. Omit for all.", ("si", "ro", "gr"))}),
    _spec("data_card", "What is in a dataset: fields, units, period, freshness, relations and quality. "
                       "Not for the average, count, total, maximum or minimum of a measure: use query_dataset.",
          {"dataset_id": DATASET}, ("dataset_id",)),
    _spec("quality_check", "Whether a dataset can be trusted: its quality flags and overall rating.",
          {"dataset_id": DATASET}, ("dataset_id",)),
    _spec("query_dataset", "Numbers about a measure: average, count, total, maximum or minimum, also per place or period. "
                           "Not for what a dataset contains or whether to trust it: use data_card or quality_check.", {
        "dataset_id": DATASET,
        "measure": _text("A field, or a measurement type. Not needed for count."),
        "aggregate": _text("How to summarise.", query.AGGREGATES),
        "group_by": _text("A field, or year, month, day or hour."),
        "where": {"type": "array", "description": "Conditions, all of which must hold.", "items": {
            "type": "object",
            "properties": {"field": {"type": "string"}, "op": {"type": "string", "enum": list(query.OPERATORS)},
                           "value": {"type": "string"}},
            "required": ["field", "op", "value"]}},
        "period": PERIOD,
        "top_n": {"type": "integer", "description": "At most 20."},
        "near": _text("'latitude,longitude': only records near this point (straight-line distance)."),
        "within_m": {"type": "integer", "description": "How near, in metres. 500 if omitted."},
    }, ("dataset_id",)),
    _spec("explain_air", "Where one city's air was worst, when it peaks, whether traffic is linked, and the likely cause.",
          {"city": _text("The city, or the Greek stations. If the question names none, use the pilot of the answer's language "
                    "(sl and en: murska-sobota, ro: cluj, el: greece).", ("murska-sobota", "cluj", "greece")), "period": PERIOD}, ("city",)),
    _spec("compare_air", "Murska Sobota's and Cluj-Napoca's air side by side, with Greek stations over their own period.", {"period": PERIOD}),
    _spec("water_vs_yield", "Greek fields: did those allocated more water yield more?",
          {"crop": _text("A crop name as the data has it. Omit for all."),
           "year": {"type": "integer", "description": "Omit for all years."}}),
    _spec("mobility_now", "Cluj-Napoca now: car parks near a point, with the nearest bike stations.",
          {"near": _text("'latitude,longitude'. Omit for the city centre.")}),
    _spec("compare_bikes", "Bike hire in Murska Sobota and Cluj-Napoca side by side.",
          {"city": _text("Only for a question about Murska Sobota alone; omit to compare.", ("murska-sobota",))}),
    _spec("dataset_usage", "For data owners: how a dataset was used by this agent.",
          {"dataset_id": _text("Omit for every dataset.")}),
]

FUNCTIONS = {
    "list_datasets": list_datasets, "data_card": data_card, "quality_check": quality_check,
    "query_dataset": query.query_dataset, "explain_air": air.explain_air, "compare_air": air.compare_air,
    "water_vs_yield": agri.water_vs_yield, "mobility_now": mobility.mobility_now,
    "compare_bikes": mobility.compare_bikes, "dataset_usage": dataset_usage,
}
ARGUMENTS = {s["name"]: set(s["input_schema"]["properties"]) for s in SPECS}


def _failed(name: str, message: str) -> dict:
    return {"tool": name, "status": "error", "facts": {"error": message}, "sources": [], "labels": []}


def run(library, usage, name: str, arguments, zone=UTC, lang: str = "en") -> dict:
    function = FUNCTIONS.get(name)
    if function is None:
        return _failed(str(name), "There is no such tool.")
    if not isinstance(arguments, dict):
        return _failed(name, "The arguments must be an object.")
    kwargs = {k: v for k, v in arguments.items() if k in ARGUMENTS[name]}
    if name == "dataset_usage":
        kwargs["usage"] = usage
        kwargs["zone"] = zone
    try:
        result = function(library, **kwargs)
        facts = wording.tidy(result["facts"])
        if any(s["dataset_id"].startswith("gr-") and s["dataset_id"] != "gr-air-quality-v2" for s in result["sources"]):
            facts = rename(facts, field_names(library, lang))
        kinds = facts.get("vehicle_type_codes")
        if kinds:
            facts["vehicle_type_text_in_answer_language"] = "; ".join(vehicle_words(code, lang) for code in kinds)
        pilots = [d.timezone for s in result["sources"] if (d := library.store.registry.get(s["dataset_id"]))]
        if pilots and pilots[0] in PILOT_TIME:
            facts = _local_times(facts, pilots[0])
            facts["times_are"] = PILOT_TIME[pilots[0]][lang]
        return {**result, "facts": facts}
    except TypeError:  # a required argument is missing
        return _failed(name, "A required argument is missing.")


UTC_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|\+00:00)")


def _local_times(value, zone: str):
    """Every UTC time in the facts as the pilot's local time, so that an answer mixes no zones."""
    if isinstance(value, str):
        return UTC_TIME.sub(lambda m: datetime.fromisoformat(m.group()).astimezone(ZoneInfo(zone))
                            .isoformat(timespec="minutes"), value)
    if isinstance(value, dict):
        return {k: _local_times(v, zone) for k, v in value.items()}
    if isinstance(value, list):
        return [_local_times(v, zone) for v in value]
    return value


def fields_used(result: dict) -> dict:
    """{dataset id: field names or quantities} that the answer rested on."""
    name, facts = result["tool"], result["facts"]
    ids = [s["dataset_id"] for s in result["sources"]]
    if result["status"] != "ok":
        return {}
    if name == "query_dataset":
        found = [facts.get("measure"), facts.get("group_by"), *(w["field"] for w in facts.get("where") or [])]
        return {facts["dataset_id"]: [f for f in dict.fromkeys(found) if f]}
    if name == "quality_check":
        return {facts["id"]: sorted({f["field"] for f in facts["flags"] if f["field"]})}
    if name == "data_card":
        return {facts["id"]: [f["name"] for f in facts["fields"]]}
    if name in ("explain_air", "compare_air"):
        return {i: ["pm10", "pm25"] for i in ids if "air-q" in i or "airquality" in i}
    if name == "water_vs_yield":
        return {i: ["yield", "area"] if "yield" in i else ["water"] for i in ids}
    return {}


def datasets_used(result: dict) -> list[str]:
    """Listing the datasets is not a use of their data."""
    if result["tool"] == "list_datasets":
        return []
    return [s["dataset_id"] for s in result["sources"]]
