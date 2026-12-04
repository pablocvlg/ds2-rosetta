"""query_dataset: a simple, checked question to one dataset.

Fields are checked against the profile: an unknown field is rejected with the
list of real ones. Only code does the arithmetic. Records repeated exactly count
once, and physically impossible values are left out; both are reported.
"""

import operator
from collections import defaultdict
from datetime import datetime
from statistics import median

from rosetta.cards import profile, quality, suspect_sentence
from rosetta.insights import agri, geo
from rosetta.insights.names import field_names, prefecture_name
from rosetta.ingest import parse
from rosetta.insights.common import Loaded, Session, ToolError, key_text, name_field, parse_period, tool

AGGREGATES = ("latest", "mean", "min", "max", "sum", "count")
COMPARE = {"=": operator.eq, "!=": operator.ne, ">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
OPERATORS = (*COMPARE, "contains", "is_set")  # is_set: the field has a value
TIME_PARTS = {  # group_by values taken from the time field, unless a real field has the name
    "year": lambda m: f"{m.year}",
    "month": lambda m: f"{m.year}-{m.month:02d}",
    "day": lambda m: m.date().isoformat(),
    "hour": lambda m: f"{m.hour:02d}:00",
}
MAX_ROWS = 20
LISTED_NAMES = 40
NEAR_METRES = 500


def _names(names) -> str:
    names = list(names)
    return ", ".join(names[:LISTED_NAMES]) + (", …" if len(names) > LISTED_NAMES else "")


def _bare(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _field(loaded: Loaded, name) -> str:
    """The real field called `name` (case aside), or a rejection naming the real ones."""
    columns = loaded.table.columns
    if name in columns:
        return name
    found = [c for c in columns if c.lower() == str(name).strip().lower()]
    if not found:  # 'soil_moisture' for 'SoilMoisture': the same words, never a similar one
        found = [c for c in columns if _bare(c) == _bare(str(name))]
    if len(found) == 1:
        return found[0]
    raise ToolError(f"Unknown field {name!r}. The fields are: {_names(columns)}.")


def _measure(loaded: Loaded, measure) -> tuple[str, str | None]:
    """(column, measurement type or None). A type of long-format data counts as a measure."""
    roles = loaded.table.roles
    if roles.variable and roles.value:
        types = {str(v).lower(): str(v) for v in loaded.table.columns[roles.variable].values}
        if str(measure).strip().lower() in types:
            return roles.value, types[str(measure).strip().lower()]
    try:
        return _field(loaded, measure), None
    except ToolError as error:
        if roles.variable and roles.value:
            kinds = sorted({str(v) for v in loaded.table.columns[roles.variable].values})
            raise ToolError(f"{error} The measurement types are: {_names(kinds)}.") from None
        raise


def _value_for(loaded: Loaded, column: str, text):
    """The condition's value as the column's type."""
    kind = loaded.table.columns[column].type
    if kind == "datetime":
        try:
            moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        except ValueError:
            raise ToolError(f"{column} holds times; {text!r} is not one.") from None
        return moment if moment.tzinfo else moment.replace(tzinfo=loaded.table.zone)
    if loaded.table.columns[column].numeric:
        number = profile.to_number(str(text).strip())
        if number is None:
            raise ToolError(f"{column} holds numbers; {text!r} is not one.")
        return number
    if column == loaded.table.roles.entity:  # asked by the name a Greek field is shown under
        known = {label.lower(): key for key, label in loaded.names.items()}
        text = known.get(str(text).strip().lower(), text)
    if kind == "boolean":
        return str(text).strip().lower() in ("true", "yes", "1")
    return key_text(text).lower()


def _conditions(loaded: Loaded, where) -> list:
    if not where:
        return []
    out = []
    for item in where if isinstance(where, list) else [where]:
        if not isinstance(item, dict) or "field" not in item or "value" not in item:
            raise ToolError("Each condition needs a field, an op and a value.")
        op = str(item.get("op") or "=").strip().lower()
        op = {"==": "=", "eq": "="}.get(op, op)
        if op not in OPERATORS:
            raise ToolError(f"Unknown operator {op!r}. Use one of: {', '.join(OPERATORS)}.")
        column = _field(loaded, item["field"])
        if op == "is_set":
            out.append((column, op, ""))
        elif op == "contains":
            out.append((column, op, str(item["value"]).strip().lower()))
        elif op in (">", ">=", "<", "<=") and not (
            loaded.table.columns[column].numeric or loaded.table.columns[column].type == "datetime"
        ):
            raise ToolError(f"{column} is not a number or a time, so it cannot be compared with {op}.")
        else:
            out.append((column, op, _value_for(loaded, column, item["value"])))
    return out


def _meets(cell, op: str, wanted) -> bool:
    """A list cell meets a condition if any of its values does."""
    if op == "is_set":
        return cell not in (None, [], "")
    for value in cell if isinstance(cell, list) else [cell]:
        if value is None:
            continue
        if op == "contains":
            if wanted in str(value).lower():
                return True
        elif COMPARE[op](key_text(value).lower() if isinstance(wanted, str) else value, wanted):
            return True
    return False


def _plain(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec="minutes")
    if isinstance(value, list):
        return [_plain(v) for v in value[:5]]
    return profile.rounded(value) if isinstance(value, (int, float, str, bool)) or value is None else str(value)[:80]


def _aggregate(aggregate: str, cases: list):
    """`cases`: [(value, time or None, row)]. Returns the figure and when it was read."""
    if aggregate == "count":
        return len(cases), None
    if aggregate == "latest":
        value, moment, _ = max(cases, key=lambda c: (c[1] is not None, c[1] or 0, c[2]))
        return value, moment
    if aggregate in ("min", "max"):
        value, moment, _ = (min if aggregate == "min" else max)(cases, key=lambda c: c[0])
        return value, moment
    total = sum(c[0] for c in cases)
    return (total if aggregate == "sum" else total / len(cases)), None


def _figure(aggregate: str, cases: list) -> dict:
    value, moment = _aggregate(aggregate, cases)
    out = {"value": _plain(value), "count": len(cases)}
    if moment is not None:
        out["at"] = _plain(moment)
    return out


def _convert(loaded: Loaded, column: str | None, aggregate: str, figures: list[dict]) -> dict | None:
    """Adds t/ha or hectares beside each figure given in stremma units. Only code converts."""
    if column is None or aggregate == "count":
        return None
    unit = profile.stremma_unit(column, str(profile.field_context(loaded.dataset, column).get("unit") or ""))
    if unit is None and column == agri.yield_column(loaded)[0] and agri.yield_column(loaded)[1] == "kg per stremma":
        unit = "kg/stremma"
    factors = loaded.dataset.conversions
    if unit is None or profile.convert(1, unit, factors) is None:
        return None
    target = profile.convert(1, unit, factors)[1]
    key = "value_t_per_ha" if target == "t/ha" else "value_ha"
    for figure in figures:
        if isinstance(figure.get("value"), (int, float)):
            figure[key] = round(profile.convert(figure["value"], unit, factors)[0], 2)
    return {"from_unit": unit, "to_unit": target, "key": key}


def _vehicle_codes(loaded: Loaded, conditions: list) -> list[str]:
    """The vehicle type codes asked about whose GTFS meaning the registry gives."""
    column, kinds = loaded.dataset.roles.get("vehicle_type"), loaded.dataset.roles.get("gtfs_route_type")
    if not column or not kinds:
        return []
    known = {str(k) for k in kinds}
    return [key_text(v) for name, op, v in conditions if name == column and op == "=" and key_text(v) in known]


def _per_prefecture(library, meta, entities: list, cases: list) -> list[dict]:
    """The median of the distinct meteo sources' totals in each prefecture."""
    meteo = parse.meteo_sources(meta)
    catalogue = (meta or {}).get("sources") or []
    places = {str(s.get("field_id")): s.get("prefecture")
              for s in (catalogue.values() if isinstance(catalogue, dict) else catalogue) if isinstance(s, dict)}
    totals: dict[str, float] = defaultdict(float)
    home: dict[str, str] = {}
    for value, _, row in cases:  # already one reading per source and time
        source = meteo.get(entities[row], entities[row])
        totals[source] += value
        home.setdefault(source, prefecture_name(library, places.get(entities[row])) or "prefecture not stated")
    found: dict[str, list] = defaultdict(list)
    for source, total in totals.items():
        found[home[source]].append(total)
    out = [{"group": place, "value": profile.rounded(round(median(own), 2)), "sources": len(own), "count": len(own)}
           for place, own in found.items()]
    return sorted(out, key=lambda r: (-r["value"], r["group"]))


@tool
def query_dataset(
    session: Session, dataset_id: str, measure: str | None = None, aggregate: str = "mean",
    group_by: str | None = None, where=None, period: str | None = None, top_n: int | None = None,
    near: str | None = None, within_m: int | None = None,
) -> dict:
    registry = session.library.store.registry
    if registry.get(dataset_id) is None:
        raise ToolError(f"Unknown dataset {dataset_id!r}. The datasets are: {_names(d.id for d in registry)}.")
    loaded = session.load(dataset_id)
    if not loaded.ok:
        return {"dataset_id": dataset_id, "available": False, "rows": [],
                "note": f"The data of {dataset_id} is not available."}
    aggregate = str(aggregate or "mean").strip().lower()
    aggregate = {"average": "mean", "avg": "mean"}.get(aggregate, aggregate)
    if aggregate not in AGGREGATES:
        raise ToolError(f"Unknown aggregate {aggregate!r}. Use one of: {', '.join(AGGREGATES)}.")
    try:
        top = min(MAX_ROWS, max(1, int(top_n))) if top_n not in (None, "") else MAX_ROWS
    except (TypeError, ValueError):
        raise ToolError("top_n must be a whole number.") from None

    table = loaded.table
    column, kind = _measure(loaded, measure) if measure not in (None, "") else (None, None)
    if column is None and aggregate != "count":
        raise ToolError(f"Say which field to take the {aggregate} of. The fields are: {_names(table.columns)}.")
    if loaded.dataset.pilot == "gr":
        loaded.names = field_names(session.library)
    conditions = _conditions(loaded, where)
    if column and column == table.roles.value and table.roles.variable and kind is None and aggregate != "count":
        kinds = {str(v) for v in table.columns[table.roles.variable].values}
        narrowed = any(c[0] == table.roles.variable and c[1] == "=" for c in conditions)
        if len(kinds) > 1 and not narrowed:
            raise ToolError(f"{column} mixes several measurements. Ask for one of: {_names(sorted(kinds))}.")
        kind = next(iter(kinds)) if len(kinds) == 1 else None
    numeric = column is not None and (table.columns[column].numeric or table.columns[column].type == "datetime")
    if aggregate in ("mean", "sum") and not (column and table.columns[column].numeric):
        raise ToolError(f"{column} is not a number, so it has no {aggregate}.")
    if aggregate in ("min", "max") and not numeric:
        raise ToolError(f"{column} is not a number or a time, so it has no {aggregate}.")

    group_column = part = None
    if group_by not in (None, ""):
        lowered = str(group_by).strip().lower()
        if group_by not in table.columns and lowered in TIME_PARTS and table.roles.time_type == "datetime":
            part = lowered
        else:
            group_column = _field(loaded, group_by)

    zone = table.zone
    moments = [m.astimezone(zone) if m else None for m in profile.times(table)]
    years = table.cells(table.roles.time) if table.roles.time_type == "year" else None
    window = parse_period(period, session.now, zone)
    if window.start is not None and table.roles.time is None:
        raise ToolError("This dataset has no time field, so it cannot be cut to a period.")

    def in_window(row: int) -> bool:
        if window.start is None:
            return True
        if years is not None:
            return isinstance(years[row], int) and window.start.year <= years[row] <= (window.end.year - (
                window.end.month == 1 and window.end.day == 1))
        return moments[row] is not None and window.holds(moments[row])

    point = radius = None
    if near not in (None, ""):
        match = geo.PAIR.match(str(near))
        if not match or not geo.valid(*(point := (float(match[1]), float(match[2])))):
            raise ToolError("`near` must be 'latitude,longitude', for example 46.77,23.59.")
        try:
            radius = int(within_m) if within_m not in (None, "") else NEAR_METRES
        except (TypeError, ValueError):
            raise ToolError("within_m must be a whole number of metres.") from None
        if not any(geo.location(loaded, row) for row in range(table.rows)):
            raise ToolError("This dataset has no positions, so it cannot be searched near a point.")

    def close(row: int) -> bool:
        if point is None:
            return True
        found = geo.location(loaded, row)
        return found is not None and geo.haversine_m(point, found) <= radius

    least = profile.field_context(loaded.dataset, column or "").get("suspect_repeat_from")
    ranked = aggregate in ("max", "sum") or (group_by not in (None, "") and aggregate != "count")
    suspect = quality.suspect_repeats(table, column, least) if least and ranked else set()
    context = profile.field_context(loaded.dataset, column or "")
    per_source = bool(context.get("per_source_totals")) and aggregate in ("sum", "mean")
    held = set()
    if column and (ranked or per_source):
        held = quality.repeated_runs(table, column) | suspect
        if per_source:
            held |= quality.suspect_repeats(table, column, context.get("suspect_repeat_from") or float("inf"))
    left_out = 0
    cells = {name: table.cells(name) for name in {c[0] for c in conditions}}
    low = high = None
    if column and table.columns[column].type in ("number", "integer"):
        series = kind or column
        context = profile.field_context(loaded.dataset, series) or profile.field_context(loaded.dataset, column)
        low, high = quality.bounds(series, context)
    groups: dict[str, list] = {}
    meta = loaded.entry.provenance.meta if loaded.entry.provenance else None
    meteo, entities, counted, shared = parse.meteo_sources(meta), profile.entity_keys(table), set(), 0
    everything, matched, repeated, impossible, seen = [], 0, 0, 0, set()
    route = loaded.dataset.roles.get("route")
    route = route if route in table.columns else None
    on_route = off_route = 0
    for row in range(table.rows):
        if kind is not None and str(table.cells(table.roles.variable)[row]) != kind:
            continue
        if not in_window(row) or not close(row) or not all(
                _meets(cells[name][row], op, wanted) for name, op, wanted in conditions if name != route):
            continue
        if route:  # both counts, whatever is asked about the route itself
            if table.cells(route)[row] is None:
                off_route += 1
            else:
                on_route += 1
        if not all(_meets(cells[name][row], op, wanted) for name, op, wanted in conditions if name == route):
            continue
        record = repr(sorted(table.records[row].items()))
        if record in seen:
            repeated += 1
            continue
        seen.add(record)
        matched += 1
        if row in held:
            left_out += 1
            continue
        if column is None:
            values = [row]
        else:
            cell = table.cells(column)[row]
            values = [v for v in (cell if isinstance(cell, list) else [cell]) if v is not None]
            if low is not None or high is not None:
                possible = [v for v in values if (low is None or v >= low) and (high is None or v <= high)]
                impossible += len(values) - len(possible)
                values = possible
        if not values:
            continue
        keys = []
        if part:
            keys = [TIME_PARTS[part](moments[row])] if moments[row] is not None else []
        elif group_column:
            key = table.cells(group_column)[row]
            keys = ["(empty)" if each is None else str(_plain(each)) for each in (key if isinstance(key, list) else [key])]
        if column is not None and entities[row] in meteo:
            # Fields on one meteo source share its readings: each counts once (per group).
            reading = (tuple(keys), meteo[entities[row]], moments[row], str(values))
            if reading in counted:
                shared += 1
                continue
            counted.add(reading)
        cases = [(v, moments[row], row) for v in values]
        everything += cases
        for key in keys:
            groups.setdefault(key, []).extend(cases)

    entity = table.roles.entity
    rows: list[dict] = []
    if group_column or part:
        rows = [{"group": key, **_figure(aggregate, cases)} for key, cases in groups.items()]
        if part or group_column == table.roles.time:  # times read in order
            rows.sort(key=lambda r: r["group"])
            if top_n not in (None, ""):
                rows.sort(key=lambda r: r["value"], reverse=aggregate != "min")
            else:
                rows = rows[-top:]  # the most recent
        else:
            rows.sort(key=lambda r: r["group"])
            rows.sort(key=lambda r: r["value"] if isinstance(r["value"], (int, float)) else str(r["value"]),
                      reverse=aggregate != "min")
    elif aggregate in ("latest", "min", "max") and everything:
        # The records themselves, so that the answer can say which they were.
        if aggregate == "latest":
            ordered = sorted(everything, key=lambda c: (c[1] is not None, c[1] or 0, c[2]), reverse=True)
            if entity:  # the newest of each, not the same one's history
                newest: dict = {}
                for case in ordered:
                    newest.setdefault(key_text(table.cells(entity)[case[2]]), case)
                ordered = list(newest.values())
        else:
            ordered = sorted(everything, key=lambda c: c[0], reverse=aggregate == "max")
        for value, moment, row in ordered[:top]:
            item = {"value": _plain(value)}
            if entity:
                item[entity] = _plain(table.cells(entity)[row])
            label = name_field(loaded)
            if label and label != entity:
                item[label] = _plain(table.cells(label)[row])
            if moment is not None:
                item["at"] = _plain(moment)
            elif years is not None:
                item["year"] = years[row]
            rows.append(item)
    total_groups = len(groups) if group_column or part else None
    by_prefecture = None
    if per_source and everything:
        by_prefecture = _per_prefecture(session.library, meta, entities, everything)

    context = profile.field_context(loaded.dataset, kind or column or "")
    total = _figure(aggregate, everything) if everything else None
    if by_prefecture is not None:  # never a sum across fields or sources
        rows, total, total_groups = by_prefecture, None, len(by_prefecture)
    conversion = _convert(loaded, column, aggregate, rows[:top] + ([total] if total else []))
    return {
        "dataset_id": dataset_id,
        "available": True,
        "measure": kind or column,
        "unit": str(context.get("unit") or "")
        or ("TO CONFIRM" if loaded.dataset.roles.get("units_to_confirm") else "not stated"),
        "shared_readings_counted_once": shared,
        "meaning": str(context.get("meaning") or ""),
        "aggregate": aggregate,
        "group_by": part or group_column,
        "where": [{"field": f, "op": op, "value": _plain(v)} for f, op, v in conditions],
        "period_asked": period or None,
        "near": point and {"latitude": point[0], "longitude": point[1], "within_m": radius},
        "records_matched": matched,
        # Vehicles only: a number of one route has no "not on a route" beside it.
        "route_split": {"in_service_on_a_route": on_route, "not_on_a_route": off_route}
        if route and not any(c[0] == route and c[1] != "is_set" for c in conditions) else None,
        "vehicle_type_codes": _vehicle_codes(loaded, conditions) or None,
        "values_used": len(everything),
        "total": total,
        "conversion": conversion,
        "rows": rows[:top],
        "groups_total": total_groups,
        "repeated_records_left_out": repeated,
        "impossible_values_left_out": impossible,
        "note": "For each distinct meteo source, its total over the period; per prefecture, the median of those "
        "totals and the number of sources." if by_prefecture is not None else "No records match." if not everything
        else f"Showing {top} of {total_groups} groups." if total_groups and total_groups > top else "",
        "readings_left_out": left_out,
        "suspect_readings_left_out": len(suspect),
        "per_prefecture": by_prefecture is not None,
        "caveats": [str(c) for c in loaded.dataset.caveats] + ([quality.left_out_sentence(left_out)] if left_out else [])
        + ([suspect_sentence(column, len(suspect))] if suspect else []),
    }
