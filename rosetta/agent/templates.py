"""Deterministic English text for every tool's result, used with no LLM.

Only figures that are in the facts are written, so every template answer
passes the guard.
"""

HELP = (
    "I can answer questions about the pilot data: water and crop yield in Greece; the air, and whether traffic "
    "is linked to it, in Murska Sobota and Cluj-Napoca; car parks and bikes in Cluj-Napoca now; what is in a "
    "dataset and whether to trust it; and how a dataset has been used."
)
MAX_LISTED = 15
MAIN_CROPS = 3


def _n(value, unit: str = "") -> str:
    if value is None:
        return "not in the data"
    return f"{value} {unit}".strip()


def _when(value) -> str:
    """'2026-12-04T11:29:05+02:00' -> '2026-12-04 11:29'."""
    text = str(value)
    return f"{text[:10]} {text[11:16]}" if len(text) > 15 and text[10] == "T" else text


def _join(*parts) -> str:
    return "\n".join(p for p in parts if p)


def _water(facts: dict) -> str:
    if not facts["available"] or not facts["crops"]:
        return facts["note"]
    lines = [facts["answer_line"]]
    for crop in facts["crops"][:MAIN_CROPS]:
        tonnes = crop["median_yield_t_per_ha"]
        name = crop["crop"].replace("_", " ") + (f" ({crop['crop_el']})" if crop.get("crop_el") else "")
        lines.append(
            f"{name}, {crop['fields']} fields: median allocated water {crop['median_water_per_area']} "
            f"{facts['water_unit']}; median yield {crop['median_yield_per_area']} {facts['yield_unit']}"
            + (f" ({tonnes} t/ha)" if tonnes is not None else "") + f"; {crop['trend']}.")
    if facts["crop_asked"]:
        lines.append(facts["crops"][0]["within_fields"]["finding"])
    lines.append("A link in this data is not proof of a cause.")
    return _join(*lines)


def _explain_air(facts: dict) -> str:
    if not facts["available"]:
        return facts["note"]
    if facts.get("values_are"):
        cause, pm10 = facts["likely_cause"], facts["pm10"]
        return _join(
            f"{facts['city']}, {facts['period_text']}: {facts['values_are']}. Mean PM10 {pm10['mean']} µg/m³, "
            f"highest {pm10['max']} µg/m³.",
            f"The EU daily limit is {facts['limits_ug_m3']['pm10_eu_daily_mean']} µg/m³; days over it: "
            f"{pm10['days_over_eu_daily_limit']} of {pm10['days_with_data']}."
            if "days_over_eu_daily_limit" in pm10 else "",
            f"{cause['text']} Confidence: {cause['confidence']} (based on {cause['based_on']}).",
            cause["caveat"], facts["unit_note"], *facts["notes"],
        )
    worst, cause, pm10 = facts["worst_place"], facts["likely_cause"], facts["pm10"]
    place = ", ".join(p for p in (worst.get("district"), worst.get("street")) if p)
    lines = [
        f"{facts['city']}, {facts['period_text']}: the highest average PM10 was at {worst['name']}"
        + (f" ({place})" if place else "") + f": mean {worst['mean']} µg/m³, highest reading {worst['max']} µg/m³.",
        "Too few readings to rank: " + ", ".join(
            f"{s['name']} ({s['readings']})" for s in facts["sensors_with_too_few_readings"][:5]) + "."
        if facts["sensors_with_too_few_readings"] else "",
        f"Across all sensors the mean was {pm10['mean']} µg/m³.",
        f"The EU daily limit is {facts['limits_ug_m3']['pm10_eu_daily_mean']} µg/m³; days over it: "
        f"{pm10['days_over_eu_daily_limit']} of {pm10['days_with_data']}."
        if "days_over_eu_daily_limit" in pm10 else "",
        f"Highest hours of the day: {facts['peak_hours_text']}." if facts["peak_hours_text"] else "",
        f"{cause['text']} Confidence: {cause['confidence']} (based on {cause['based_on']}).",
        f"Traffic counts: {facts['traffic']['finding']}" if facts["traffic"] else "There are no traffic counts for this city.",
        cause["caveat"],
        facts["unit_note"], *facts["notes"],
    ]
    return _join(*lines)


def _compare_air(facts: dict) -> str:
    units = dict.fromkeys(c.get("unit_note") for c in facts["cities"])
    return _join(facts["period_note"], *facts["differences"], *facts["greece"], *facts["caveats"], *(u for u in units if u))


def _mobility(facts: dict) -> str:
    lines = []
    for park in facts["car_parks"][:3]:
        line = f"{park['name']}: {_n(park['free'])} free"
        if park["capacity"] is not None:
            line += f" of {park['capacity']}"
        if park["distance_m"] is not None:
            line += f", {park['distance_m']} m from the point"
        station = park["nearest_station_with_bikes"] or park["nearest_bike_station"]
        if station:
            line += (f"; bike station {station['name']} {station['distance_m']} m away, bikes: "
                     f"{_n(station['bikes'])}")
        lines.append(line + "." + (f" {park['note']}" if park["note"] else ""))
    if facts["car_parks_not_reporting"]:
        lines.append("Not reporting: " + ", ".join(p["name"] for p in facts["car_parks_not_reporting"][:5]) + ".")
    if facts["bikes_available_total"] is not None:
        names = ", ".join(facts["empty_stations"][:5])
        lines.append(f"Bikes available in total: {facts['bikes_available_total']}; empty stations: "
                     f"{facts['empty_stations_total']}" + (f" ({names})" if names else "") + ".")
    ages = [f"{what.replace('_', ' ')} {age['text']}" for what, age in facts["data_age"].items() if age]
    if ages:
        lines.append(f"Data age: {', '.join(ages)}.")
    return _join(*lines, *facts["notes"])


def _compare_bikes(facts: dict) -> str:
    return _join(*(facts["differences"] or []), *facts["notes"], *facts["caveats"])


def _query(facts: dict) -> str:
    if facts.get("per_prefecture"):
        lines = [f"{r['group']}: median total {r['value']} {facts['unit']}, meteo sources: {r['sources']}."
                 for r in facts["rows"]]
        return _join(facts["note"], *lines, *facts["caveats"])
    if not facts["available"] or facts["total"] is None:
        return facts["note"]
    split = facts.get("route_split")
    if split and facts["aggregate"] == "count":
        kind = f"{facts['vehicle_type_text_in_answer_language']}: " if facts.get("vehicle_type_codes") else ""
        running = any(w["op"] == "is_set" for w in facts["where"])
        first = f"{kind}{split['in_service_on_a_route']} vehicles running (on a route)."
        if not running and any(w["field"] != "vehicle_type" for w in facts["where"]):
            first = f"{kind}{facts['total']['value']} matching vehicles; running (on a route): {split['in_service_on_a_route']}."
        return _join(first, f"Not on a route: {split['not_on_a_route']}.", *facts["caveats"])
    unit = "" if facts["unit"] in ("not stated", "not confirmed", "TO CONFIRM") or facts["aggregate"] == "count" else facts["unit"]
    conversion = facts["conversion"]

    def figure(item: dict) -> str:
        text = _n(item["value"], unit)
        if conversion and conversion["key"] in item:
            text += f" ({item[conversion['key']]} {conversion['to_unit']})"
        return text

    what = f"{facts['aggregate']} of {facts['measure']}" if facts["measure"] else facts["aggregate"]
    lines = [f"{facts['dataset_id']}, {what}: {figure(facts['total'])}, from {facts['values_used']} values."]
    for row in facts["rows"]:
        label = ", ".join(_when(v) for k, v in row.items() if k not in ("value", "count", "value_ha", "value_t_per_ha"))
        lines.append(f"{label}: {figure(row)}" if label else figure(row))
    return _join(*lines[:MAX_LISTED], facts["note"], *facts["caveats"])


def _list(facts: dict) -> str:
    lines = [f"Datasets available: {facts['available']} of {facts['count']}."]
    for item in facts["datasets"]:
        rows = f", {item['rows']} rows" if item["rows"] is not None else ""
        lines.append(f"{item['id']}: {item['title']} ({item['status']}{rows})")
    return _join(*lines)


def _quality_lines(quality: dict) -> list[str]:
    lines = [f"Quality: {quality['overall']} ({quality['flags_total']} findings)."]
    return lines + [f"- {f['message']}" for f in quality["flags"][:5]]


def _card(facts: dict) -> str:
    if facts["status"] == "unavailable":
        return f"{facts['title']}: the data is not available."
    names = ", ".join(f["name"] for f in facts["fields"][:MAX_LISTED])
    return _join(
        f"{facts['title']}: {facts['rows']} rows, {facts['fields_total']} fields.",
        f"Period: {facts['period']['text']}." if facts["period"] else "",
        f"Freshness: {facts['freshness']['text']}." if facts["freshness"] else "",
        f"Fields: {names}.",
        *_quality_lines(facts["quality"]),
        *facts["caveats"],
    )


def _quality(facts: dict) -> str:
    if facts["status"] == "unavailable":
        return f"{facts['title']}: the data is not available, so its quality cannot be checked."
    return _join(f"{facts['title']}: {facts['rows']} rows.", *_quality_lines(facts), *facts["caveats"])


def _usage(facts: dict) -> str:
    used = [d for d in facts["datasets"] if d["questions"]]
    if not used:
        return "No question has used this data yet." if facts["dataset_asked"] else "No question has used any data yet."
    lines = [f"Dataset uses logged: {facts['dataset_uses_total']} (one answer counts once for each dataset it used)."]
    for item in used[:MAX_LISTED]:
        languages = ", ".join(f"{k} {v}" for k, v in item["languages"].items())
        lines.append(f"{item['dataset_id']}: used in {item['questions']} answers, last on {item.get('last_used_text') or _when(item['last_used'])}; "
                     f"languages: {languages}; tools: {', '.join(item['tools'])}.")
        if item.get("agreements_note"):
            lines.append(item["agreements_note"])
        lines += [f"  Asked: {q}" for q in item["latest_questions"]]
    if not facts["questions_stored"]:
        lines.append("Question texts are not stored.")
    return _join(*lines)


RENDERERS = {
    "water_vs_yield": _water, "explain_air": _explain_air, "compare_air": _compare_air,
    "mobility_now": _mobility, "compare_bikes": _compare_bikes, "query_dataset": _query,
    "list_datasets": _list, "data_card": _card, "quality_check": _quality, "dataset_usage": _usage,
}


def render(result: dict) -> str:
    facts = result["facts"]
    if result["status"] == "error":
        return f"I cannot answer that from the data. {facts['error']}"
    try:
        text = RENDERERS[result["tool"]](facts)
    except (KeyError, TypeError, IndexError):  # an unavailable or unexpected shape
        text = facts.get("note") or "The data for this answer is not available."
    notes = [
        f"Not available: {', '.join(facts['unavailable_datasets'])}." if facts.get("unavailable_datasets") else "",
        f"Using the last good copy of: {', '.join(facts['stale_datasets'])}." if facts.get("stale_datasets") else "",
        f"Possibly incomplete: {', '.join(facts['possibly_incomplete_datasets'])}."
        if facts.get("possibly_incomplete_datasets") else "",
    ]
    return _join(text, *notes) or "The data for this answer is not available."
