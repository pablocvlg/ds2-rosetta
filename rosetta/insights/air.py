"""compare_air and explain_air: PM10 (and PM2.5) in Murska Sobota and Cluj-Napoca.

No alert levels: values are set against the limits in the registry's reference
values, and a likely cause is only ever "most consistent with".
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from rosetta.cards import profile, quality
from rosetta.insights import geo
from rosetta.insights.common import (
    NUMBERS, Loaded, Period, Session, ToolError, cell, configured, day_text, find, joined, key_text, link_key, mean,
    name_field, parse_period, r1, range_text, short_range, spearman, strength, tool, tokens,
)

CITIES = {
    "murska-sobota": {
        "name": "Murska Sobota",
        "readings": "moms-air-qualkity-measurements",
        "geo": "moms-get-geo",
        "districts": "moms-city-districts",
        "streets": "moms-streets",
        "counts": "moms-traffic-count",
    },
    "cluj": {"name": "Cluj-Napoca", "readings": "cluj-airquality-history"},
}
# A third column of compare_air only: another period, so never set against the two above.
GREECE = {"name": "Greek stations", "readings": "gr-air-quality-v2"}

LIMIT_KEYS = {  # fact name: key in a dataset's reference values
    "pm10_eu_daily_mean": "pm10_eu_daily_limit_ug_m3",
    "pm10_eu_days_allowed_per_year": "pm10_eu_daily_exceedance_days_per_year",
    "pm10_eu_annual_mean": "pm10_eu_annual_limit_ug_m3",
    "pm10_who_24h": "pm10_who_24h_guideline_ug_m3",
    "pm25_who_24h": "pm25_who_24h_guideline_ug_m3",
}
MICROGRAM_UNITS = {"µg/m³", "µg/m3", "μg/m³", "μg/m3", "ug/m3", "ug/m³"}
NOT_A_READING = {"limit", "threshold", "index", "aqi", "flag", "status", "level", "count"}
TEMPERATURE_WORDS = {"temperature", "temp", "temperatura"}
NOT_AIR_TEMPERATURE = {"soil", "dew", "water", "ground", "device", "board"}

MORNING_HOURS = (7, 8, 9)  # the morning rush hour
RUSH_HOURS = (*MORNING_HOURS, 16, 17)
EVENING_HOURS = (18, 19, 20, 21)  # 18:00-22:00 local
MIN_READINGS_SHARE = 0.5  # of the sensors' median reading count, to be ranked
HOURS_NEEDED = 12  # distinct hours of the day before a daily pattern is judged
COMPLETE_DAY = 0.75  # share of a typical day's hours that makes a day count
CLEAR_PEAK = 0.15  # the daily swing, as a share of the mean, that counts as a peak

CAUSE_DAYS = 28  # a shorter period borrows this many days to judge a likely cause
SHORT_PERIOD_DAYS = 7
COLD_DAYS_NEEDED = 9
COLD_SPREAD = 2.0  # degrees between the coldest and the warmest third of days
MATCHED_HOURS_NEEDED = 48
TOGETHER = 0.7  # median correlation between sensors, once the daily cycle is removed
COUNT_WORDS = {"vehicles", "vehicle", "count", "counts", "volume", "traffic", "vozil", "vozila", "stevilo", "število"}
NOT_A_COUNT = {"id", "speed", "type", "class", "lane", "direction", "percent", "occupancy"}
LISTED = 20
CITY_WIDE = "one city-wide value per day"


# --- Reading the series ------------------------------------------------------


def _is_pm10(name: str) -> bool:
    parts = profile.words(name)
    pm1_0 = any(a == "pm1" and b == "0" for a, b in zip(parts, parts[1:]))  # PM1.0
    return "pm10" in "".join(parts) and not pm1_0 and not set(parts) & NOT_A_READING


def _is_pm25(name: str) -> bool:
    text = joined(name)
    return ("pm25" in text or "pm2p5" in text) and not tokens(name) & NOT_A_READING


def _is_temperature(name: str) -> bool:
    parts = tokens(name)
    return bool(parts & TEMPERATURE_WORDS) and not parts & NOT_AIR_TEMPERATURE


MATCHERS = {"pm10": _is_pm10, "pm25": _is_pm25, "temperature": _is_temperature}


@dataclass(frozen=True)
class Point:
    moment: datetime  # local to the dataset
    entity: str
    value: float
    row: int
    repeated: bool = False  # in a run of 3+ equal readings: not for maxima or rankings


@dataclass
class Series:
    name: str  # as the data names it
    points: list[Point]
    excluded: list[datetime]  # when the impossible values left out were read
    unit: str  # as declared in the registry, or ""
    repeated: list = field(default_factory=list)  # when readings repeated 3+ times were read


def _named_column(loaded: Loaded, quantity: str, matches) -> str | None:
    """The registry's column for the quantity, else the best one by its own name."""
    chosen = configured(loaded, quantity)
    if chosen:
        return chosen
    found = [
        c for c in loaded.table.columns.values()
        if c.type in NUMBERS and not c.nested and c.filled and matches(profile.last_name(c.name))
    ]
    return min(found, key=lambda c: (-c.filled, len(c.name))).name if found else None


def series(loaded: Loaded, quantity: str) -> Series | None:
    """One quantity's readings, wide or long, without duplicates and impossible values."""
    if not loaded.ok or loaded.table.roles.time_type != "datetime":
        return None
    table, roles, matches = loaded.table, loaded.table.roles, MATCHERS[quantity]
    wanted = loaded.dataset.roles.get(quantity)
    name = column = variable = None
    if roles.variable and roles.value:  # long format
        found = sorted({str(v) for v in table.columns[roles.variable].values}, key=len)
        name = wanted if wanted in found else next((v for v in found if matches(v)), None)
        if name is not None:
            column, variable = roles.value, table.cells(roles.variable)
    if column is None:
        column = name = _named_column(loaded, quantity, matches)
    if column is None:
        return None
    context = profile.field_context(loaded.dataset, name) or profile.field_context(loaded.dataset, column)
    low, high = quality.bounds(name, context)
    times, entities, cells = profile.times(table), profile.entity_keys(table), table.cells(column)
    held = quality.repeated_runs(table, column) if quantity in ("pm10", "pm25") else set()
    points, seen, excluded, repeats = [], set(), [], []
    for row in range(table.rows):
        value, moment = cells[row], times[row]
        if variable is not None and str(variable[row]) != name:
            continue
        if moment is None or not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        if (entities[row], moment) in seen:
            continue
        seen.add((entities[row], moment))
        if (low is not None and value < low) or (high is not None and value > high):
            excluded.append(moment.astimezone(table.zone))
            continue
        if row in held:
            repeats.append(moment.astimezone(table.zone))
        points.append(Point(moment.astimezone(table.zone), entities[row], float(value), row, row in held))
    points.sort(key=lambda p: (p.moment, p.entity))
    return Series(name, points, excluded, str(context.get("unit") or ""), repeats) if points else None


# --- Summaries ---------------------------------------------------------------


def limits_for(*loaded: Loaded) -> dict:
    """The limits from the registry; every city is held to the same ones."""
    out = {}
    for name, key in LIMIT_KEYS.items():
        for one in loaded:
            value = one.dataset.reference.get(key) if one.dataset else None
            if isinstance(value, (int, float)):
                out[name] = value
                break
    return out


def unit_status(found: Series) -> tuple[bool, str]:
    """(comparable with µg/m³ limits, what to say about the unit)."""
    if not found.unit:
        return True, "The data does not state its unit; µg/m³ is assumed."
    if found.unit.replace(" ", "") in MICROGRAM_UNITS:
        return True, ""
    return False, f"The data is in {found.unit}, so it is not compared with limits in µg/m³."


def usable(points: list[Point]) -> list[Point]:
    """The points that maxima and rankings may rest on; all of them if every one repeats."""
    return [p for p in points if not p.repeated] or points


def daily_means(points: list[Point]) -> dict[date, float]:
    """The mean of each local day that has most of a typical day's hours."""
    values, hours = defaultdict(list), defaultdict(set)
    for p in points:
        values[p.moment.date()].append(p.value)
        hours[p.moment.date()].add(p.moment.hour)
    if not values:
        return {}
    typical = median(len(h) for h in hours.values())
    return {day: mean(v) for day, v in sorted(values.items()) if len(hours[day]) >= COMPLETE_DAY * typical}


def one_per_day(points: list[Point]) -> bool:
    """Daily values: no sensor has two readings on one day."""
    return len(points) > 1 and len({(p.entity, p.moment.date()) for p in points}) == len(points)


def city_daily(points: list[Point]) -> dict[date, float]:
    """Each day's value for a city: the mean of its sensors' daily means.

    Only days with most of a typical day's hours count.
    """
    by_sensor = defaultdict(list)
    for p in points:
        by_sensor[p.entity].append(p)
    values = defaultdict(list)
    for own in by_sensor.values():
        for day, value in daily_means(own).items():
            values[day].append(value)
    return {day: mean(v) for day, v in sorted(values.items())}


def daily_summary(points: list[Point], daily_limits: dict[str, float]) -> dict:
    """Mean and highest of the daily values, and the days over each limit."""
    daily = city_daily(points)
    if not daily:
        return {"mean": None, "max": None, "max_on": None, "days_with_data": 0, **{n: 0 for n in daily_limits}}
    ranked = city_daily(usable(points)) or daily
    top = max(ranked, key=ranked.get)
    out = {"mean": r1(mean(daily.values())), "max": r1(ranked[top]), "max_on": day_text(top),
           "days_with_data": len(daily)}
    for name, limit in daily_limits.items():
        out[name] = sum(v > limit for v in daily.values())
    return out


def dates_text(days: list[date]) -> str:
    """The days themselves: '1 to 3 May 2026 and 5 May 2026' style runs."""
    runs: list[list[date]] = []
    for day in sorted(days):
        if runs and day - runs[-1][1] == timedelta(days=1):
            runs[-1][1] = day
        else:
            runs.append([day, day])
    parts = [range_text(a, b) for a, b in runs]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def hour_text(hours: list[int]) -> str:
    """[7, 8, 18] -> '07:00–09:00 and 18:00–19:00'."""
    runs: list[list[int]] = []
    for hour in sorted(hours):
        if runs and hour == runs[-1][1] + 1:
            runs[-1][1] = hour
        else:
            runs.append([hour, hour])
    return " and ".join(f"{a:02d}:00–{b + 1:02d}:00" for a, b in runs)


def daily_pattern(points: list[Point]) -> dict:
    """Peak hours, rush-hour and evening means, weekdays against weekends."""
    by_hour = defaultdict(list)
    for p in points:
        by_hour[p.moment.hour].append(p.value)
    overall = mean(p.value for p in points)
    rush = mean(p.value for p in points if p.moment.hour in RUSH_HOURS)
    evening = mean(p.value for p in points if p.moment.hour in EVENING_HOURS)
    morning = mean(p.value for p in points if p.moment.hour in MORNING_HOURS)
    if one_per_day(points):
        return {
            "peak_hours": [], "peak_hours_text": None, "rush_hours_text": hour_text(RUSH_HOURS),
            "evening_hours_text": hour_text(EVENING_HOURS), "rush_hour_mean": None, "evening_mean": None,
            "morning_rush_hours_text": hour_text(MORNING_HOURS), "morning_rush_mean": None,
            "weekday_mean": r1(mean(p.value for p in points if p.moment.weekday() < 5)),
            "weekend_mean": r1(mean(p.value for p in points if p.moment.weekday() >= 5)),
            "pattern": "one value per day, so no daily pattern",
        }
    out = {
        "peak_hours": [], "peak_hours_text": None,
        "rush_hours_text": hour_text(RUSH_HOURS), "evening_hours_text": hour_text(EVENING_HOURS),
        "rush_hour_mean": r1(rush), "evening_mean": r1(evening),
        "morning_rush_hours_text": hour_text(MORNING_HOURS), "morning_rush_mean": r1(morning),
        "weekday_mean": r1(mean(p.value for p in points if p.moment.weekday() < 5)),
        "weekend_mean": r1(mean(p.value for p in points if p.moment.weekday() >= 5)),
        "pattern": "not enough hours of the day to tell",
    }
    if len(by_hour) < HOURS_NEEDED:
        return out
    hourly = {hour: mean(values) for hour, values in by_hour.items()}
    low, high = min(hourly.values()), max(hourly.values())
    if overall <= 0 or high - low < CLEAR_PEAK * overall:
        out["pattern"] = "no clear daily peak"
        return out
    out["peak_hours"] = sorted(h for h, v in hourly.items() if v >= low + 0.75 * (high - low))
    out["peak_hours_text"] = hour_text(out["peak_hours"])
    if morning is not None and evening is not None and evening > morning and evening > overall * 1.1:
        out["pattern"] = "evening peak"
    elif rush is not None and evening is not None and rush > evening * 1.15 and rush > overall * 1.1:
        out["pattern"] = "rush-hour peaks"
    else:
        out["pattern"] = "peaks at other times"
    return out


def particle_summary(points: list[Point], daily_limits: dict[str, float]) -> dict:
    """Mean, highest reading and the days whose mean is over each limit."""
    daily = daily_means(points)
    top = max(usable(points), key=lambda p: p.value)
    out = {
        "mean": r1(mean(p.value for p in points)),
        "max": r1(top.value),
        "max_at": f"{day_text(top.moment)} {top.moment:%H:%M}",
        "max_sensor": top.entity or None,
        "days_with_data": len(daily),
    }
    for name, limit in daily_limits.items():
        out[name] = sum(v > limit for v in daily.values())
    return out


def _daily_limits(limits: dict, which: str) -> dict[str, float]:
    names = {"pm10": {"days_over_eu_daily_limit": "pm10_eu_daily_mean", "days_over_who_24h_guideline": "pm10_who_24h"},
             "pm25": {"days_over_who_24h_guideline": "pm25_who_24h"}}[which]
    return {name: limits[key] for name, key in names.items() if key in limits}


def city_facts(city: dict, pm10: Series, pm25: Series | None, points: list[Point], limits: dict) -> dict:
    comparable, note = unit_status(pm10)
    first, last = points[0].moment, points[-1].moment
    out = {
        "city": city["name"],
        "dataset_id": city["readings"],
        "available": True,
        "from": first.date().isoformat(),
        "to": last.date().isoformat(),
        "period_text": range_text(first, last),
        "period_short": short_range(first, last),
        "sensors_reporting": len({p.entity for p in points}),
        "readings": len(points),
        "impossible_readings_left_out": sum(first.date() <= m.date() <= last.date() for m in pm10.excluded),
        "unit_note": note,
        "repeated_readings_left_out": sum(first.date() <= m.date() <= last.date() for m in pm10.repeated),
        "pm10": daily_summary(points, _daily_limits(limits, "pm10") if comparable else {}),
        "pm25": None,
        **daily_pattern(points),
    }
    if {p.entity for p in points} == {"-1"}:
        out["values_are"] = CITY_WIDE
    if pm25:
        days = {p.moment.date() for p in points}
        inside = [p for p in pm25.points if p.moment.date() in days]
        if inside:
            ok, _ = unit_status(pm25)
            out["pm25"] = daily_summary(inside, _daily_limits(limits, "pm25") if ok else {})
    return out


# --- compare_air -------------------------------------------------------------


def _missing(city: dict, loaded: Loaded, reason: str) -> dict:
    if not loaded.ok:
        reason = f"The data of {city['name']} is not available."
    return {"city": city["name"], "dataset_id": city["readings"], "available": False, "note": reason}


def _differences(a: dict, b: dict, shared: dict | None) -> list[str]:
    lead = "Over the same days" if shared else "Each over its own period"
    high, low = (a, b) if a["pm10"]["mean"] >= b["pm10"]["mean"] else (b, a)
    gap = r1(high["pm10"]["mean"] - low["pm10"]["mean"])
    out = [
        f"{lead}, the mean of the daily PM10 values was {a['pm10']['mean']} µg/m³ in {a['city']} and "
        f"{b['pm10']['mean']} µg/m³ in {b['city']}"
        + (f": {gap} µg/m³ higher in {high['city']}." if gap else ": the same."),
        f"Highest daily value: {a['city']} {a['pm10']['max']} µg/m³, {b['city']} {b['pm10']['max']} µg/m³.",
    ]
    if "days_over_eu_daily_limit" in a["pm10"] and "days_over_eu_daily_limit" in b["pm10"]:
        out.append("Days over the EU daily limit: " + ", ".join(
            f"{c['city']} {c['pm10']['days_over_eu_daily_limit']} of {c['pm10']['days_with_data']}" for c in (a, b)) + ".")
    out.append("Daily pattern: " + "; ".join(
        f"{c['city']}: {c['pattern']}" + (f" (highest {c['peak_hours_text']})" if c["peak_hours_text"] else "")
        for c in (a, b)) + ".")
    return out


def station_name(names: dict, key: str) -> str:
    """The registry's display name, else the id in title case: 'volos_2' -> 'Volos 2'."""
    return str(names.get(key) or key.replace("_", " ").title())


def greek_column(loaded: Loaded, limits: dict) -> dict:
    """The Greek stations over their own newest days, day by day, per station and together."""
    pm10 = series(loaded, "pm10")
    if pm10 is None:
        return {**_missing(GREECE, loaded, "No PM10 readings were found for the Greek stations."), "own_period": True}
    out = city_facts(GREECE, pm10, series(loaded, "pm25"), pm10.points, limits)
    names = loaded.dataset.roles.get("station_names") or {}
    by_station = defaultdict(list)
    for p in pm10.points:
        by_station[p.entity].append(p)
    daily_limits = _daily_limits(limits, "pm10") if unit_status(pm10)[0] else {}
    out["stations"] = [{"name": station_name(names, key), **daily_summary(own, daily_limits)}
                       for key, own in sorted(by_station.items())]
    out["own_period"] = True
    return out


def _greek_lines(column: dict) -> list[str]:
    if not column["available"]:
        return [column["note"]]
    pm10 = column["pm10"]
    over = (f"; days over the EU daily limit: {pm10['days_over_eu_daily_limit']} of {pm10['days_with_data']}"
            if "days_over_eu_daily_limit" in pm10 else "")
    stations = ", ".join(f"{s['name']} {s['mean']}" for s in column["stations"] if s["mean"] is not None)
    return [
        f"Greek stations: {column['period_text']}. Mean of the daily PM10 values: {pm10['mean']} µg/m³{over}. "
        f"By station: {stations}.",
        "That is a different period, so Greece is not set against the other two and this says nothing about "
        "its air now.",
    ]


def _card_notes(results: list, greece: dict, shared: dict | None, note: str) -> list[str]:
    """At most three short lines under the cards: only what the cards do not show."""
    out = []
    if shared:
        first, last = date.fromisoformat(shared["from"]), date.fromisoformat(shared["to"])
        out.append(f"Compared over the days both cities cover, within {short_range(first, last)}.")
    elif all(r["available"] for r in results):
        out.append(note)
    if greece["available"]:
        out.append("Greece's figures are for another period and are not compared.")
    assumed = any("assumed" in r.get("unit_note", "") for r in results)
    out.append("Sensor placing differs, so no figure stands for a whole city"
               + ("; µg/m³ is assumed where no unit is stated." if assumed else "."))
    return out[:3]


def _window_points(found: Series | None, period: str | None, now: datetime, loaded: Loaded) -> list[Point]:
    if found is None:
        return []
    window: Period = parse_period(period, now, loaded.table.zone)
    return [p for p in found.points if window.holds(p.moment)]


def load_both(session: Session, period: str | None) -> tuple[Loaded, Loaded]:
    """Murska Sobota's readings for the days Cluj-Napoca has, and Cluj-Napoca's."""
    cities = [CITIES["murska-sobota"], CITIES["cluj"]]
    other = session.load(cities[1]["readings"])
    theirs = series(other, "pm10")
    wanted = sorted(city_daily(_window_points(theirs, period, session.now, other)))

    # Murska Sobota is asked for the days the other city has, at most compare_days of them.
    ours, mine = cities[0]["readings"], None
    dataset = session.library.store.registry.get(ours)
    if wanted and dataset and dataset.compare_days:
        zone = ZoneInfo(dataset.timezone)
        end = datetime.combine(wanted[-1] + timedelta(days=1), time(), zone)
        asked = session.load_range(ours, end - timedelta(days=dataset.compare_days), end)
        if series(asked, "pm10") is not None:
            mine = asked
    if mine is None:
        session.used.pop(ours, None)
        mine = session.load(ours)
    return mine, other


@tool
def compare_air(session: Session, period: str | None = None) -> dict:
    """Both cities side by side under the same limits, day by day over the days both cover."""
    cities = [CITIES["murska-sobota"], CITIES["cluj"]]
    mine, other = load_both(session, period)
    theirs = series(other, "pm10")
    loaded = [mine, other]
    session.used = {one.id: one for one in loaded}
    limits = limits_for(*loaded)
    found = [series(mine, "pm10"), theirs]
    points = [_window_points(pm10, period, session.now, one) for pm10, one in zip(found, loaded)]

    shared = None
    if all(points):
        days = sorted(set.intersection(*(set(city_daily(own)) for own in points)))
        if days:
            shared = {"from": days[0].isoformat(), "to": days[-1].isoformat(), "days": len(days),
                      "text": dates_text(days)}
            points = [[p for p in own if p.moment.date() in set(days)] for own in points]

    results = []
    for city, one, pm10, own in zip(cities, loaded, found, points):
        if pm10 is None:
            results.append(_missing(city, one, f"No PM10 readings were found for {city['name']}."))
        elif not city_daily(own):
            first, last = pm10.points[0].moment, pm10.points[-1].moment
            results.append(_missing(city, one, f"No PM10 readings in the period asked for. {city['name']} has "
                                    f"data from {range_text(first, last)}."))
        else:
            results.append(city_facts(city, pm10, series(one, "pm25"), own, limits))

    a, b = results
    if a["available"] and b["available"]:
        count = shared and f"{shared['days']} day{'s' * (shared['days'] != 1)}"
        note = (f"Both cities are compared over the same {count}: {shared['text']}." if shared
                else "The two datasets share no period, so each city is shown for its own period.")
        differences = _differences(a, b, shared)
    else:
        note = "The cities cannot be compared: " + " ".join(r["note"] for r in results if not r["available"])
        differences = []
    greece = greek_column(session.load(GREECE["readings"]), limits)
    return {
        "pollutant": "PM10",
        "period_asked": period or None,
        "limits_ug_m3": limits,
        "shared_period": shared,
        "period_note": note,
        "cities": [*results, greece],
        "differences": differences,
        "card_notes": _card_notes(results, greece, shared, note),
        "greece": _greek_lines(greece),
        "caveats": ["Murska Sobota's daily value is the mean of its sensors; Cluj-Napoca's is as its data gives it.",
                    "Sensors are placed differently in each city, so the figures do not stand for a whole city."],
    }


# --- Places ------------------------------------------------------------------


@dataclass(frozen=True)
class Sensor:
    name: str
    position: tuple[float, float] | None


def numbered(what: str, key: str) -> str:
    """'sensor 101' for a bare number; other ids stand for themselves."""
    if key == "-1":  # to confirm: how the Cluj data marks a value for the whole city
        return "the city-wide value"
    return f"{what} {key}" if key.isdigit() else key or f"the {what}"


def sensor_places(metadata: Loaded | None, readings: Loaded, points: list[Point]) -> tuple[dict, set]:
    """({entity: Sensor}, the entities the sensor list names), joined to the readings."""
    entities = {p.entity for p in points}
    found: dict[str, Sensor] = {}
    if metadata is not None and metadata.ok:
        entity, name = metadata.table.roles.entity, name_field(metadata)
        for row in range(metadata.table.rows):
            key = key_text(cell(metadata, entity, row))
            if key and link_key(key, entities) in entities:  # the lookup also covers traffic counters
                label = key_text(cell(metadata, name, row)) or numbered("sensor", key)
                found[link_key(key, entities)] = Sensor(label, geo.location(metadata, row))
    listed = set(found)
    # Where there is no list, or it gives no position, the readings may.
    label = name_field(readings)
    first_row = {}
    for p in points:
        first_row.setdefault(p.entity, p.row)
    for entity, row in first_row.items():
        known = found.get(entity)
        if known is None:
            found[entity] = Sensor(key_text(cell(readings, label, row)) or numbered("sensor", entity),
                                   geo.location(readings, row))
        elif known.position is None:
            found[entity] = Sensor(known.name, geo.location(readings, row))
    return found, listed


def shapes(loaded: Loaded | None, places: Loaded | None = None) -> list[tuple[str, dict | None]]:
    """(name, geometry or None) of each district or street. The geometry is its own, or looked up by id."""
    if loaded is None or not loaded.ok:
        return []
    looked_up = {}
    if places is not None and places.ok and places.table.roles.geometry:
        for row in range(places.table.rows):
            key = key_text(cell(places, places.table.roles.entity, row))
            looked_up[key] = cell(places, places.table.roles.geometry, row)
    name = name_field(loaded)
    out = []
    for row in range(loaded.table.rows):
        label = key_text(cell(loaded, name, row))
        geometry = cell(loaded, loaded.table.roles.geometry, row) or looked_up.get(
            key_text(cell(loaded, loaded.table.roles.entity, row)))
        if label:
            out.append((label, geometry if isinstance(geometry, dict) else None))
    return out


NUMBER_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def where(position, districts: list, streets: list) -> dict:
    out = {"district": None, "street": None, "street_distance_m": None}
    if position is None:
        return out
    out["district"] = next((name for name, shape in districts if shape and geo.contains(shape, position)), None)
    # "Outside" can only be said when every district has its shape.
    if out["district"] is None and len(districts) > 1 and all(shape for _, shape in districts):
        count = NUMBER_WORDS.get(len(districts), str(len(districts)))
        out["district"] = f"outside the {count} city districts"
    near = [(d, name) for name, shape in streets
            if shape and (d := geo.line_distance_m(position, shape)) is not None]
    if near:
        distance, out["street"] = min(near)
        out["street_distance_m"] = round(distance)
    return out


# --- Traffic counts ----------------------------------------------------------


def hourly_traffic(counts: Loaded) -> dict[datetime, float]:
    """{UTC hour: vehicles per counter in that hour}."""
    if not counts.ok or counts.table.roles.time_type != "datetime":
        return {}
    column = find(counts, "count", lambda w, j: bool(w & COUNT_WORDS) and not w & NOT_A_COUNT)
    if column is None:
        return {}
    table = counts.table
    times, counters, cells = profile.times(table), profile.entity_keys(table), table.cells(column)
    totals, seen = defaultdict(float), set()
    for row in range(table.rows):
        value, moment = cells[row], times[row]
        if moment is None or not isinstance(value, (int, float)) or value < 0:
            continue
        record = repr(sorted(table.records[row].items()))
        if record in seen:  # a repeated row
            continue
        seen.add(record)
        totals[counters[row], moment.replace(minute=0, second=0, microsecond=0)] += value
    by_hour = defaultdict(list)
    for (_, hour), total in totals.items():
        by_hour[hour].append(total)
    return {hour: mean(values) for hour, values in by_hour.items()}


def no_traffic_note(counts: Loaded, points: list[Point]) -> dict | None:
    """The link to report when the period of `points` has no traffic data at all, else None."""
    traffic = hourly_traffic(counts)
    air = _hourly_mean(points)
    if not traffic or set(air) & set(traffic):
        return None
    zone = points[0].moment.tzinfo
    first, last = (m.astimezone(zone) for m in (min(traffic), max(traffic)))
    if max(traffic) < min(air):
        when = f"The traffic data ends on {day_text(last)}"
    elif min(traffic) > max(air):
        when = f"The traffic data starts on {day_text(first)}"
    else:
        when = f"The traffic data runs from {range_text(first, last)} with a gap"
    return {"available": False, "correlation": None, "strength": None, "matched_hours": 0,
            "traffic_peak_hours_text": None, "supports_traffic": None, "data_ends": day_text(last),
            "finding": f"{when}, so there is none for this period and traffic cannot be checked. "
                       "The likely cause comes from the daily pattern alone."}


def _ends_early(link: dict, counts: Loaded, points: list[Point]) -> dict:
    """Says when the traffic data ends, if that is before the period asked for does."""
    traffic = hourly_traffic(counts)
    if not traffic:
        return link
    last = max(traffic).astimezone(points[0].moment.tzinfo)
    if last.date() >= max(p.moment.date() for p in points):
        return link
    finding = f"The traffic data ends on {day_text(last)}. {link['finding']}"
    if not link["available"]:
        finding += " Traffic cannot be checked for this period."
    return {**link, "data_ends": day_text(last), "finding": finding}


def _hourly_mean(points: list[Point]) -> dict[datetime, float]:
    values = defaultdict(list)
    for p in points:
        values[p.moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)].append(p.value)
    return {hour: mean(v) for hour, v in values.items()}


def traffic_link(counts: Loaded, points: list[Point]) -> dict:
    """Do the particle readings rise and fall with the traffic counts, hour by hour?"""
    traffic = hourly_traffic(counts)
    out = {"available": False, "correlation": None, "strength": None, "matched_hours": 0,
           "traffic_peak_hours_text": None, "supports_traffic": None}
    if not traffic:
        return {**out, "finding": "The traffic counts are not available or have no recognisable count field."}
    air = _hourly_mean(points)
    hours = sorted(set(air) & set(traffic))
    out["matched_hours"] = len(hours)
    if len(hours) < MATCHED_HOURS_NEEDED:
        return {**out, "finding": f"Only {len(hours)} hours have both air and traffic data, too few to compare."}
    r = spearman([traffic[h] for h in hours], [air[h] for h in hours])
    if r is None:
        return {**out, "finding": "The traffic counts or the air readings do not change enough to compare."}
    zone = points[0].moment.tzinfo
    by_hour = defaultdict(list)
    for hour in hours:
        by_hour[hour.astimezone(zone).hour].append(traffic[hour])
    hourly = {h: mean(v) for h, v in by_hour.items()}
    low, high = min(hourly.values()), max(hourly.values())
    busiest = sorted(h for h, v in hourly.items() if high > low and v >= low + 0.75 * (high - low))
    size = strength(r)
    if size == "none":
        finding = f"PM10 does not rise and fall with the traffic counts (no clear link over {len(hours)} hours)."
    elif r < 0:
        finding = f"PM10 tends to be lower in hours with more traffic ({size} link over {len(hours)} hours)."
    elif size == "weak":
        finding = f"PM10 follows the traffic counts only weakly ({len(hours)} hours)."
    else:
        finding = f"PM10 tends to be higher in hours with more traffic ({size} link over {len(hours)} hours)."
    supports = True if r >= 0.4 else False if r < 0.2 else None
    return {**out, "available": True, "correlation": round(r, 2), "strength": size,
            "traffic_peak_hours_text": hour_text(busiest) or None, "supports_traffic": supports, "finding": finding}


def nearest_counter(counts: Loaded | None, places: Loaded | None, position) -> dict | None:
    """The located traffic counter closest to `position`."""
    if not position or counts is None or not counts.ok or places is None or not places.ok:
        return None
    counters = {key_text(v) for v in counts.table.cells(counts.table.roles.entity)} - {""}
    near = []
    for row in range(places.table.rows):
        key = key_text(cell(places, places.table.roles.entity, row))
        found = geo.location(places, row)
        if key in counters and found:
            near.append((geo.haversine_m(position, found), numbered("counter", key)))
    if not near:
        return None
    distance, name = min(near)
    return {"name": name, "distance_m": round(distance)}


# --- Likely cause ------------------------------------------------------------


def _evidence(indicator: str, finding: str, supports: str | None = None, against: str | None = None) -> dict:
    return {"indicator": indicator, "finding": finding, "supports": supports, "against": against}


def _cold_days(points: list[Point], temperature: Series | None) -> dict:
    name = "colder days"
    if temperature is None:
        return _evidence(name, "There are no temperature readings to compare cold and warm days.")
    air = daily_means(points)
    degrees = daily_means(temperature.points)
    days = sorted(set(air) & set(degrees), key=lambda d: degrees[d])
    if len(days) < COLD_DAYS_NEEDED:
        return _evidence(name, "Too few days have both temperature and PM10 to compare cold and warm days.")
    third = len(days) // 3
    cold, warm = days[:third], days[-third:]
    if mean(degrees[d] for d in warm) - mean(degrees[d] for d in cold) < COLD_SPREAD:
        return _evidence(name, "The temperature differs too little between days to compare cold and warm ones.")
    low, high = r1(mean(air[d] for d in cold)), r1(mean(air[d] for d in warm))
    text = f"PM10 averaged {low} on the coldest third of days and {high} on the warmest third."
    if low > high * 1.15:
        return _evidence(name, text, supports="heating")
    return _evidence(name, text, against="heating")


def _weekends(points: list[Point], temperature: Series | None) -> dict:
    name = "weekends"
    daily = daily_means(points)
    week = [v for d, v in daily.items() if d.weekday() < 5]
    end = [v for d, v in daily.items() if d.weekday() >= 5]
    if len(week) < 3 or len(end) < 2:
        return _evidence(name, "Too few weekdays and weekend days to compare.")
    weekday, weekend = mean(week), mean(end)
    text = f"PM10 averaged {r1(weekend)} at weekends and {r1(weekday)} on weekdays."
    if temperature is not None:
        degrees = daily_means(temperature.points)
        a = [v for d, v in degrees.items() if d in daily and d.weekday() < 5]
        b = [v for d, v in degrees.items() if d in daily and d.weekday() >= 5]
        if a and b and abs(mean(a) - mean(b)) >= 3:
            return _evidence(name, text + " The weather also differed, so this does not tell much.")
    if weekend < weekday * 0.85:
        return _evidence(name, text, supports="traffic")
    return _evidence(name, text, against="traffic")


def sensors_together(points: list[Point]) -> float | None:
    """The median correlation between sensors once each one's usual daily cycle is removed."""
    cycle = defaultdict(list)
    for p in points:
        cycle[p.entity, p.moment.hour].append(p.value)
    usual = {key: mean(values) for key, values in cycle.items()}
    rest: dict[str, dict] = defaultdict(dict)
    for p in points:
        hour = p.moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        rest[p.entity].setdefault(hour, []).append(p.value - usual[p.entity, p.moment.hour])
    rest = {entity: {hour: mean(v) for hour, v in own.items()} for entity, own in rest.items()}
    names = sorted(rest)[:LISTED]
    found = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            shared = sorted(set(rest[a]) & set(rest[b]))
            if len(shared) >= 24:
                r = spearman([rest[a][t] for t in shared], [rest[b][t] for t in shared])
                if r is not None:
                    found.append(r)
    return median(found) if found else None


def likely_cause(points: list[Point], temperature: Series | None, link: dict | None,
                 pattern_only: bool = False) -> dict:
    """PLAN section 10. Only ever "most consistent with"; confidence is low or medium."""
    pattern = daily_pattern(points)
    evening, rush = pattern["evening_mean"], pattern["morning_rush_mean"]
    times_text = (f"PM10 averaged {rush} in the morning rush hours ({pattern['morning_rush_hours_text']}) and {evening} in the "
                  f"evening ({pattern['evening_hours_text']}).")
    favours = {"evening peak": "heating", "rush-hour peaks": "traffic"}.get(pattern["pattern"])
    evidence = [
        _evidence("time of day", times_text if rush is not None and evening is not None
                  else "The readings do not cover enough hours of the day.", supports=favours),
        _cold_days(points, temperature),
        _weekends(points, temperature),
    ]
    if link is None:
        evidence.append(_evidence("traffic counts", "There are no traffic counts for this city."))
    else:
        verdict = link["supports_traffic"]
        evidence.append(_evidence("traffic counts", link["finding"], supports="traffic" if verdict else None,
                                  against="traffic" if verdict is False else None))
    if pattern_only:
        evidence = [evidence[0], _evidence("traffic counts", link["finding"])]
    together = None if pattern_only else sensors_together(points)
    if pattern_only:
        pass
    elif together is None:
        evidence.append(_evidence("sensors together", "There are too few sensors to compare with each other."))
    elif together >= TOGETHER:
        evidence.append(_evidence("sensors together", "The sensors rise and fall together beyond their usual daily "
                                  "cycle.", supports="regional"))
    else:
        evidence.append(_evidence("sensors together", "Beyond their usual daily cycle, the sensors do not clearly "
                                  "rise and fall together."))

    supports = {c: [e["indicator"] for e in evidence if e["supports"] == c] for c in ("heating", "traffic", "regional")}
    against = {c: [e["indicator"] for e in evidence if e["against"] == c] for c in ("heating", "traffic", "regional")}
    counts_follow = bool(link and link["supports_traffic"])
    counts_differ = bool(link and link["supports_traffic"] is False)
    if favours == "heating":
        category = "heating"
        medium = "colder days" in supports["heating"] and not counts_follow
    elif favours == "traffic" and not counts_differ:
        category = "traffic"
        medium = len(supports["traffic"]) >= 2 and not against["traffic"]
    elif supports["regional"]:
        category, medium = "regional", False
    else:
        category, medium = "unclear", False

    text = {
        "heating": "Most consistent with home heating: PM10 is higher in the evening than in the morning rush hours"
                   + (", and higher on colder days." if "colder days" in supports["heating"] else "."),
        "traffic": "Most consistent with traffic: PM10 peaks at rush hours"
                   + (" and is lower at weekends." if "weekends" in supports["traffic"] else "."),
        "regional": "Most consistent with a wider source or the weather: the sensors rise and fall together.",
        "unclear": "The data does not point to one likely cause.",
    }[category]
    return {
        "category": category,
        "text": text,
        "confidence": "medium" if medium else "low",
        "evidence": evidence,
        "caveat": "This reads patterns in the readings; it does not prove what caused them.",
    }


# --- explain_air -------------------------------------------------------------


def _city(name: str) -> dict:
    text = " ".join(str(name or "").lower().replace("_", "-").split()).replace(" ", "-")
    if text in ("murska-sobota", "murska", "sobota", "ms", "si", "moms"):
        return CITIES["murska-sobota"]
    if text in ("cluj", "cluj-napoca", "ro"):
        return CITIES["cluj"]
    if text in ("greece", "greek-stations", "gr", "el"):
        return GREECE
    raise ToolError(f"Unknown city {name!r}. Air data covers Murska Sobota, Cluj-Napoca and the Greek stations.")


def _usual_step(points: list[Point]) -> float | None:
    times = defaultdict(set)
    for p in points:
        times[p.entity].add(p.moment.astimezone(UTC))
    steps = []
    for own in times.values():
        ordered = sorted(own)
        steps += [(b - a).total_seconds() for a, b in zip(ordered, ordered[1:])]
    return median(steps) if steps else None


def coverage(points: list[Point], sensors: dict, listed: set, step: float | None) -> dict:
    reporting = {p.entity for p in points}
    everyone = reporting | listed
    first = min(p.moment.astimezone(UTC) for p in points)
    last = max(p.moment.astimezone(UTC) for p in points)
    gaps, share = [], None
    if step:
        expected = len(everyone) * (int((last - first).total_seconds() // step) + 1)
        share = min(100, round(100 * len(points) / expected))
        seen = defaultdict(list)
        for p in points:
            seen[p.entity].append(p.moment.astimezone(UTC))
        zone = points[0].moment.tzinfo
        for entity, moments in seen.items():
            moments.sort()
            edges = [first - timedelta(seconds=step)] + moments + [last + timedelta(seconds=step)]
            for a, b in zip(edges, edges[1:]):
                seconds = (b - a).total_seconds()
                if seconds > quality.GAP_FACTOR * step:
                    gaps.append((seconds - step, sensors[entity].name, a + timedelta(seconds=step), b, zone))
    gaps.sort(key=lambda g: -g[0])
    return {
        "sensors_listed": len(listed) or None,
        "sensors_reporting": len(reporting),
        "silent_sensors": sorted(sensors[e].name for e in listed - reporting)[:LISTED],
        "share_of_expected_readings_percent": share,
        "longest_gaps": [
            {"sensor": name, "length": profile.duration_text(seconds),
             "from": profile.time_text(a.astimezone(zone)), "to": profile.time_text(b.astimezone(zone))}
            for seconds, name, a, b, zone in gaps[:3]
        ],
    }


@tool
def explain_air(session: Session, city: str, period: str | None = None) -> dict:
    """Where the air was worst, when it peaks, and what that is most consistent with."""
    place = _city(city)
    readings = session.load(place["readings"])
    pm10 = series(readings, "pm10")
    if pm10 is None:
        note = f"No PM10 readings were found for {place['name']}." if readings.ok else \
            f"The data of {place['name']} is not available."
        return {"city": place["name"], "available": False, "note": note}
    window = parse_period(period, session.now, readings.table.zone)
    points = [p for p in pm10.points if window.holds(p.moment)]
    if not points:
        first, last = pm10.points[0].moment, pm10.points[-1].moment
        return {"city": place["name"], "available": False, "period_asked": period,
                "note": f"No PM10 readings in the period asked for. The data runs from {range_text(first, last)}."}

    extra = {key: session.load(place[key]) for key in ("geo", "districts", "streets", "counts")
             if key in place}
    sensors, listed = sensor_places(extra.get("geo"), readings, pm10.points)
    names = readings.dataset.roles.get("station_names") or {}
    if names:
        sensors = {key: Sensor(station_name(names, key), s.position) for key, s in sensors.items()}
    districts, streets = shapes(extra.get("districts"), extra.get("geo")), shapes(extra.get("streets"), extra.get("geo"))

    limits = limits_for(readings)
    comparable, unit_note = unit_status(pm10)
    daily_limits = _daily_limits(limits, "pm10") if comparable else {}
    by_sensor = defaultdict(list)
    for p in points:
        by_sensor[p.entity].append(p)
    share = readings.dataset.roles.get("min_readings_share", MIN_READINGS_SHARE)
    needed = share * median(len(own) for own in by_sensor.values())
    table, too_few = [], []
    for entity, own in by_sensor.items():
        if len(own) < needed:
            too_few.append({"name": sensors[entity].name, "readings": len(own)})
            continue
        summary = particle_summary(own, daily_limits)
        del summary["max_sensor"]
        sensor = sensors[entity]
        ranked_mean = r1(mean(p.value for p in usable(own)))
        table.append({"sensor": entity, "name": sensor.name, "readings": len(own), **summary, "mean": ranked_mean,
                      **where(sensor.position, districts, streets)})
    table.sort(key=lambda s: (-s["mean"], s["name"]))
    worst = table[0]

    overall = particle_summary(points, daily_limits)
    if overall["max_sensor"] is not None:
        top = sensors[overall["max_sensor"]]
        overall["max_sensor_name"] = top.name
        overall["max_place"] = where(top.position, districts, streets)
    if "days_over_eu_daily_limit" in overall:
        per_sensor = [daily_means(own) for own in by_sensor.values()]
        limit = daily_limits["days_over_eu_daily_limit"]
        overall["days_any_sensor_over_eu_daily_limit"] = len(
            {day for own in per_sensor for day, value in own.items() if value > limit})

    # The likely cause needs weeks: a short period borrows the weeks up to its end.
    days = {p.moment.date() for p in points}
    basis = points
    if len(days) < SHORT_PERIOD_DAYS:
        since = max(days) - timedelta(days=CAUSE_DAYS - 1)
        basis = [p for p in pm10.points if since <= p.moment.date() <= max(days)]
    basis_days = {p.moment.date() for p in basis}
    temperature = series(readings, "temperature")
    if temperature:
        temperature.points = [p for p in temperature.points if p.moment.date() in basis_days]
        temperature = temperature if temperature.points else None
    link, missing = None, None
    if "counts" in extra:
        missing = no_traffic_note(extra["counts"], points)
        link = missing or _ends_early(traffic_link(extra["counts"], basis), extra["counts"], points)
    cause = likely_cause(basis, temperature, link, pattern_only=missing is not None)
    cause["based_on"] = range_text(min(basis_days), max(basis_days))

    counter = nearest_counter(extra.get("counts"), extra.get("geo"), sensors[worst["sensor"]].position)

    pm25 = series(readings, "pm25")
    pm25_points = [p for p in pm25.points if p.moment.date() in days] if pm25 else []
    pattern = daily_pattern(basis)
    notes = []
    if "districts" in place and not any(shape for _, shape in districts):
        notes.append("The districts are not available, so sensors are not placed in one.")
    if "streets" in place and not any(shape for _, shape in streets):
        notes.append("The streets are not available, so no nearest street is given.")
    held = sum(m.date() in {p.moment.date() for p in points} for m in pm10.repeated)
    if held:
        notes.append(quality.left_out_sentence(held))
    if place is GREECE:
        notes.append("The Greek figures are for their own period, not the air now.")
    if all(sensors[e].position is None for e in by_sensor):
        notes.append("The data gives no sensor positions.")
    out = {
        "city": place["name"],
        "available": True,
        "period_asked": period or None,
        "period_text": range_text(points[0].moment, points[-1].moment),
        "limits_ug_m3": limits,
        "unit_note": unit_note,
        "pm10": overall,
        "pm25": particle_summary(pm25_points, _daily_limits(limits, "pm25") if unit_status(pm25)[0] else {})
        if pm25_points else None,
        "worst_place": {**{k: worst[k] for k in ("name", "mean", "max", "district", "street", "street_distance_m")},
                        "nearest_traffic_counter": counter},
        "sensors": table[:LISTED],
        "sensors_with_too_few_readings": sorted(too_few, key=lambda s: s["name"])[:LISTED],
        "readings_needed_to_rank": math.ceil(needed),
        "peak_hours": pattern["peak_hours"],
        "peak_hours_text": pattern["peak_hours_text"],
        "pattern": pattern["pattern"],
        "likely_cause": cause,
        "traffic": link,
        "coverage": coverage(points, sensors, listed, _usual_step(pm10.points)),
        "notes": notes,
    }
    if readings.dataset.roles.get("city_wide_daily") and set(by_sensor) <= {"-1"}:
        # Not a sensor: there is no worst place, and no sensors to count.
        out["notes"] = [n for n in out["notes"] if "sensor" not in n]
        out.update(values_are=CITY_WIDE, worst_place=None, sensors=[], sensors_with_too_few_readings=[])
        out["coverage"] = {k: v for k, v in out["coverage"].items() if "sensor" not in k and k != "longest_gaps"}
        del out["pm10"]["max_sensor"]
        out["pm10"].pop("max_sensor_name", None)
        out["pm10"].pop("max_place", None)
        for item in out["likely_cause"]["evidence"]:
            if item["indicator"] == "sensors together":
                item["finding"] = f"The data is {CITY_WIDE}, so places cannot be compared."
    return out
