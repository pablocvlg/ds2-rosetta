"""compare_air and explain_air: PM10 (and PM2.5) in Murska Sobota and Cluj-Napoca.

No alert levels: values are set against the limits in the registry's reference
values, and a likely cause is only ever "most consistent with".
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from statistics import median

from rosetta.cards import profile, quality
from rosetta.insights.common import (
    NUMBERS, Loaded, Period, Session, configured, day_text, joined, mean, parse_period, r1, range_text, tool,
    tokens,
)

CITIES = {
    "murska-sobota": {
        "name": "Murska Sobota",
        "readings": "moms-air-qualkity-measurements",
        "sensors": "moms-air-quality-sensors",
        "districts": "moms-city-districts",
        "streets": "moms-streets",
        "counts": "moms-traffic-count",
        "counters": "moms-traffic-counters",
    },
    "cluj": {"name": "Cluj-Napoca", "readings": "cluj-airquality-history"},
}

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

RUSH_HOURS = (7, 8, 9, 16, 17, 18)
EVENING_HOURS = (19, 20, 21, 22)
HOURS_NEEDED = 12  # distinct hours of the day before a daily pattern is judged
COMPLETE_DAY = 0.75  # share of a typical day's hours that makes a day count
CLEAR_PEAK = 0.15  # the daily swing, as a share of the mean, that counts as a peak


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


@dataclass
class Series:
    name: str  # as the data names it
    points: list[Point]
    excluded: list[datetime]  # when the impossible values left out were read
    unit: str  # as declared in the registry, or ""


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
    points, seen, excluded = [], set(), []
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
        points.append(Point(moment.astimezone(table.zone), entities[row], float(value), row))
    points.sort(key=lambda p: (p.moment, p.entity))
    return Series(name, points, excluded, str(context.get("unit") or "")) if points else None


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
    out = {
        "peak_hours": [], "peak_hours_text": None,
        "rush_hours_text": hour_text(RUSH_HOURS), "evening_hours_text": hour_text(EVENING_HOURS),
        "rush_hour_mean": r1(rush), "evening_mean": r1(evening),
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
    if rush is not None and evening is not None and evening > rush * 1.15 and evening > overall * 1.1:
        out["pattern"] = "evening peak"
    elif rush is not None and evening is not None and rush > evening * 1.15 and rush > overall * 1.1:
        out["pattern"] = "rush-hour peaks"
    else:
        out["pattern"] = "peaks at other times"
    return out


def particle_summary(points: list[Point], daily_limits: dict[str, float]) -> dict:
    """Mean, highest reading and the days whose mean is over each limit."""
    daily = daily_means(points)
    top = max(points, key=lambda p: p.value)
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
        "sensors_reporting": len({p.entity for p in points}),
        "readings": len(points),
        "impossible_readings_left_out": sum(first.date() <= m.date() <= last.date() for m in pm10.excluded),
        "unit_note": note,
        "pm10": particle_summary(points, _daily_limits(limits, "pm10") if comparable else {}),
        "pm25": None,
        **daily_pattern(points),
    }
    if pm25:
        days = {p.moment.date() for p in points}
        inside = [p for p in pm25.points if p.moment.date() in days]
        if inside:
            ok, _ = unit_status(pm25)
            out["pm25"] = particle_summary(inside, _daily_limits(limits, "pm25") if ok else {})
    return out


# --- compare_air -------------------------------------------------------------


def _missing(city: dict, loaded: Loaded, reason: str) -> dict:
    if not loaded.ok:
        reason = f"The data of {city['name']} is not available."
    return {"city": city["name"], "dataset_id": city["readings"], "available": False, "note": reason}


def _differences(a: dict, b: dict, shared: dict | None) -> list[str]:
    lead = "Over the same period" if shared else "Each over its own period"
    high, low = (a, b) if a["pm10"]["mean"] >= b["pm10"]["mean"] else (b, a)
    gap = r1(high["pm10"]["mean"] - low["pm10"]["mean"])
    out = [
        f"{lead}, the PM10 mean was {a['pm10']['mean']} µg/m³ in {a['city']} and {b['pm10']['mean']} µg/m³ "
        f"in {b['city']}" + (f": {gap} µg/m³ higher in {high['city']}." if gap else ": the same.")
    ]
    if "days_over_eu_daily_limit" in a["pm10"] and "days_over_eu_daily_limit" in b["pm10"]:
        out.append("Days with a mean over the EU daily limit: " + ", ".join(
            f"{c['city']} {c['pm10']['days_over_eu_daily_limit']} of {c['pm10']['days_with_data']}" for c in (a, b)) + ".")
    out.append("Daily pattern: " + "; ".join(
        f"{c['city']}: {c['pattern']}" + (f" (highest {c['peak_hours_text']})" if c["peak_hours_text"] else "")
        for c in (a, b)) + ".")
    return out


@tool
def compare_air(session: Session, period: str | None = None) -> dict:
    """Both cities side by side under the same limits, over a shared period if there is one."""
    cities = [CITIES["murska-sobota"], CITIES["cluj"]]
    loaded = [session.load(c["readings"]) for c in cities]
    limits = limits_for(*loaded)
    found, points = [], []
    for one in loaded:
        pm10 = series(one, "pm10")
        found.append(pm10)
        if pm10 is None:
            points.append([])
            continue
        window: Period = parse_period(period, session.now, one.table.zone)
        points.append([p for p in pm10.points if window.holds(p.moment)])

    shared = None
    if all(points):
        days = sorted(set.intersection(*({p.moment.date() for p in own} for own in points)))
        if days:
            shared = {"from": days[0].isoformat(), "to": days[-1].isoformat(), "days": len(days),
                      "text": range_text(days[0], days[-1])}
            points = [[p for p in own if p.moment.date() in set(days)] for own in points]

    results = []
    for city, one, pm10, own in zip(cities, loaded, found, points):
        if pm10 is None:
            results.append(_missing(city, one, f"No PM10 readings were found for {city['name']}."))
        elif not own:
            first, last = pm10.points[0].moment, pm10.points[-1].moment
            results.append(_missing(city, one, f"No PM10 readings in the period asked for. {city['name']} has "
                                    f"data from {range_text(first, last)}."))
        else:
            results.append(city_facts(city, pm10, series(one, "pm25"), own, limits))

    a, b = results
    if a["available"] and b["available"]:
        note = (f"Both cities are compared over the same {shared['days']} day{'s' * (shared['days'] != 1)}." if shared
                else "The two datasets share no period, so each city is shown for its own period.")
        differences = _differences(a, b, shared)
    else:
        note = "The cities cannot be compared: " + " ".join(r["note"] for r in results if not r["available"])
        differences = []
    return {
        "pollutant": "PM10",
        "period_asked": period or None,
        "limits_ug_m3": limits,
        "shared_period": shared,
        "period_note": note,
        "cities": results,
        "differences": differences,
        "caveats": ["Each city's figures average its own sensors, placed differently, not the whole city."],
    }
