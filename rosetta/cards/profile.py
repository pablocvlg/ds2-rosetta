"""Flattens records, infers field types and roles, and summarises them.

Inference goes by the values and by common words in field names, never by one
source's exact names. The registry's roles and fields override it. Units and
codes are never guessed.
"""

import math
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from statistics import median
from zoneinfo import ZoneInfo

from rosetta.catalog.registry import Dataset
from rosetta.ingest.parse import DOT_NUMBER

MAX_DEPTH = 4
MAX_FIELDS = 200
MAJORITY = 0.95  # share of values that must read as a type
MISSING_TEXT = {"", "null", "none", "nan", "n/a", "na", "-", "--"}
CATEGORY_LIMIT = 20

DATE_TEXT = re.compile(r"^(\d{4})[-/](\d{2})[-/](\d{2})$|^(\d{2})\.(\d{2})\.(\d{4})$")
TIME_WORDS = ("observed", "measured", "timestamp", "stamp", "time", "datetime", "date", "updated", "reported")
LIVE_WORDS = {"observed", "measured", "timestamp", "stamp", "time", "updated", "reported", "seen"}
NOT_THE_TIME = {"start", "end", "valid", "install", "installed", "created", "from", "to", "until"}
YEAR_WORDS = {"year", "yr", "etos", "έτος"}
ENTITY_WORDS = ("sensor", "station", "device", "counter", "field", "vehicle", "parking", "site", "location")
CODE_WORDS = {"type", "code", "class", "status", "category", "kind"}
VARIABLE_WORDS = {"type", "variable", "parameter", "metric", "indicator", "quantity", "pollutant", "measure",
                  "measurement", "property"}
VALUE_WORDS = {"value", "reading", "result"}
STREMMA_WORDS = {"stremma", "stremmas", "stremmata", "strema", "στρέμμα", "στρέμματα"}


def words(name: str) -> list[str]:
    """'sensorId' and 'sensor_id' both give ['sensor', 'id']."""
    spaced = re.sub(r"([a-z\d])([A-Z])", r"\1 \2", name)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return re.findall(r"[^\W_]+", spaced.lower())


def last_name(name: str) -> str:
    """'location.lat' gives 'lat'."""
    return name.split(".")[-1]


# --- Flattening --------------------------------------------------------------


def _is_geometry(value) -> bool:
    return isinstance(value, dict) and isinstance(value.get("type"), str) and (
        "coordinates" in value or "geometries" in value
    )


def _clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        value = value.strip()
        return None if value.lower() in MISSING_TEXT else value
    if isinstance(value, (dict, list)) and not value:
        return None
    return value


def _walk(name: str, value, out: dict, depth: int, listed: bool) -> None:
    if isinstance(value, dict) and value and not _is_geometry(value) and depth < MAX_DEPTH:
        for key, inner in value.items():
            _walk(f"{name}.{key}", inner, out, depth + 1, listed)
    elif isinstance(value, list) and value and isinstance(value[0], dict) and depth < MAX_DEPTH:
        for item in value:
            if isinstance(item, dict):
                for key, inner in item.items():
                    _walk(f"{name}[].{key}", inner, out, depth + 1, True)
    elif isinstance(value, list) and not listed:
        out[name] = [v for v in map(_clean, value) if v is not None] or None
    elif listed:
        value = _clean(value)
        if value is not None:
            out.setdefault(name, []).extend(value if isinstance(value, list) else [value])
    else:
        out[name] = _clean(value)


def flatten(record: dict) -> dict:
    """Nested objects become dotted names; lists of objects become 'name[].key'."""
    out: dict = {}
    for key, value in record.items():
        _walk(str(key), value, out, 0, False)
    return out


# --- Reading values ----------------------------------------------------------


def to_number(value) -> int | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    if isinstance(value, str) and DOT_NUMBER.match(value):
        number = float(value) if "." in value else int(value)
        return number if not isinstance(number, float) or math.isfinite(number) else None
    return None


def to_time(value, zone: ZoneInfo, epoch: bool = False) -> datetime | None:
    """A time-zone-aware datetime, from a datetime, a date or (if `epoch`) Unix time."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=zone)
    try:
        if isinstance(value, str):
            match = DATE_TEXT.match(value)
            if not match:
                return None
            y1, m1, d1, d2, m2, y2 = match.groups()
            day = date(int(y1 or y2), int(m1 or m2), int(d1 or d2))
            return datetime(day.year, day.month, day.day, tzinfo=zone)
        number = to_number(value)
        if epoch and number is not None and 1e9 <= number < 1e13:
            return datetime.fromtimestamp(number / 1000 if number > 1e11 else number, zone)
    except (ValueError, OverflowError, OSError):
        return None
    return None


@dataclass
class Column:
    name: str
    type: str = "text"
    cells: list = field(default_factory=list)  # one per record: typed value, list or None
    values: list = field(default_factory=list)  # every typed value, lists opened
    filled: int = 0  # records with at least one value
    unreadable: int = 0  # values that do not read as the column's type
    nested: bool = False  # a list inside each record

    @property
    def numeric(self) -> bool:
        return self.type in ("number", "integer", "latitude", "longitude")


def _items(cell) -> list:
    if cell is None:
        return []
    return cell if isinstance(cell, list) else [cell]


def is_id_name(name: str) -> bool:
    parts = words(last_name(name))
    return bool(parts) and (parts[-1] in ("id", "uuid", "guid") or "identifier" in parts)


def _classify(name: str, raw: list, zone: ZoneInfo):
    """(type, converter) for a column's non-empty values."""
    total = len(raw)
    if not total:
        return "text", lambda v: v
    parts = set(words(last_name(name)))

    def most(test) -> bool:
        return sum(1 for v in raw if test(v)) >= total * MAJORITY

    if most(_is_geometry):
        return "geometry", lambda v: v if _is_geometry(v) else None

    truth = {"true": True, "false": False, "yes": True, "no": False}

    def boolean(v):
        return v if isinstance(v, bool) else truth.get(v.lower()) if isinstance(v, str) else None

    if most(lambda v: boolean(v) is not None):
        return "boolean", boolean

    epoch = bool(parts & LIVE_WORDS or parts & {"date", "datetime"})
    if most(lambda v: to_time(v, zone, epoch) is not None):
        return "datetime", lambda v: to_time(v, zone, epoch)

    if most(lambda v: to_number(v) is not None):
        numbers = [n for n in map(to_number, raw) if n is not None]
        whole = all(isinstance(n, int) for n in numbers)
        if parts & {"lat", "latitude"} and all(-90 <= n <= 90 for n in numbers):
            return "latitude", to_number
        if parts & {"lon", "lng", "long", "longitude"} and all(-180 <= n <= 180 for n in numbers):
            return "longitude", to_number
        if is_id_name(name):
            return "id", to_number
        if parts & CODE_WORDS and whole and len(set(numbers)) <= 50:
            return "category", to_number
        return ("integer" if whole else "number"), to_number

    def text(v):
        return v if isinstance(v, str) else str(v) if isinstance(v, (int, float)) else None

    if is_id_name(name):
        return "id", text
    distinct = len({str(v) for v in raw})
    if distinct <= CATEGORY_LIMIT and (distinct <= total * 0.5 or parts & (CODE_WORDS | VARIABLE_WORDS)):
        return "category", text
    return "text", text


def _column(name: str, cells: list, zone: ZoneInfo) -> Column:
    raw = [v for cell in cells for v in _items(cell)]
    kind, convert = _classify(name, raw, zone)
    column = Column(name, kind, nested=any(isinstance(c, list) for c in cells))
    for cell in cells:
        read = []
        for value in _items(cell):
            converted = convert(value)
            if converted is None:
                column.unreadable += 1
            else:
                read.append(converted)
        column.values += read
        column.filled += bool(read)
        column.cells.append((read if isinstance(cell, list) else read[0]) if read else None)
    return column


# --- Roles -------------------------------------------------------------------


@dataclass
class Roles:
    time: str | None = None
    time_type: str | None = None  # datetime or year
    entity: str | None = None
    variable: str | None = None  # long format: names what each row's value is
    value: str | None = None
    latitude: str | None = None
    longitude: str | None = None
    geometry: str | None = None
    group: str | None = None  # annual data: the crop or similar
    measures: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Table:
    rows: int
    columns: dict[str, Column]
    roles: Roles
    zone: ZoneInfo
    kind: str
    records: list[dict]  # flattened

    def cells(self, name: str | None) -> list:
        column = self.columns.get(name) if name else None
        return column.cells if column else [None] * self.rows


def _distinct(column: Column) -> int:
    return len({str(v) for v in column.values})


def _year_column(columns: dict[str, Column]) -> str | None:
    for column in columns.values():
        if column.type == "integer" and set(words(column.name)) & YEAR_WORDS and not column.nested:
            if column.values and all(1900 <= v <= 2100 for v in column.values):
                return column.name
    return None


def _time_role(columns: dict[str, Column], kind: str, configured: list[str]) -> tuple[str | None, str | None]:
    for name in configured:
        if name in columns:
            return name, "datetime" if columns[name].type == "datetime" else "year"
    year = _year_column(columns)
    if kind == "annual" and year:
        return year, "year"
    candidates = [c for c in columns.values() if c.type == "datetime" and not c.nested]
    if kind in ("metadata", "geo", "stations"):  # only a reading time, not an installation date
        candidates = [c for c in candidates if set(words(c.name)) & LIVE_WORDS]

    def score(column: Column):
        parts = words(column.name)
        joined = "".join(parts)
        rank = next((i for i, w in enumerate(TIME_WORDS) if w in joined), len(TIME_WORDS))
        return (bool(set(parts) & NOT_THE_TIME), -column.filled, rank, -_distinct(column))

    if candidates:
        return min(candidates, key=score).name, "datetime"
    return (year, "year") if year else (None, None)


def _entity_role(columns: dict[str, Column], kind: str, rows: int, taken: set) -> str | None:
    usable = [
        c for c in columns.values()
        if c.name not in taken and not c.nested and c.filled >= rows * 0.5
        and c.type in ("id", "text", "category", "integer")
    ]

    def hint(column: Column) -> int:
        joined = "".join(words(column.name))
        return next((i for i, w in enumerate(ENTITY_WORDS) if w in joined), len(ENTITY_WORDS))

    ids = [c for c in usable if c.type == "id"]
    named = [c for c in usable if c.type != "id" and hint(c) < len(ENTITY_WORDS) and not set(words(c.name)) & CODE_WORDS]
    if kind in ("readings", "annual"):  # the same entity comes back again and again
        for group in (ids, named):
            repeating = [c for c in group if _distinct(c) < c.filled]
            if repeating:
                return min(repeating, key=lambda c: (hint(c), -_distinct(c))).name
    labelled = [c for c in usable if words(last_name(c.name))[-1:] in (["name"], ["label"])]
    for group in (ids, labelled, named):
        if group:
            return min(group, key=lambda c: (c.name.lower() != "id", -_distinct(c), hint(c))).name
    return None


def _first(columns: dict[str, Column], kind: str) -> str | None:
    return next((c.name for c in columns.values() if c.type == kind), None)


def _roles(dataset: Dataset, columns: dict[str, Column], rows: int) -> Roles:
    configured = dataset.roles

    def chosen(role: str) -> str | None:
        name = configured.get(role)
        return name if isinstance(name, str) and name in columns else None

    times = configured.get("time")
    times = [times] if isinstance(times, str) else list(times or [])
    roles = Roles()
    roles.time, roles.time_type = _time_role(columns, dataset.kind, times)
    roles.latitude = chosen("latitude") or _first(columns, "latitude")
    roles.longitude = chosen("longitude") or _first(columns, "longitude")
    roles.geometry = chosen("geometry") or _first(columns, "geometry")
    taken = {roles.time, roles.latitude, roles.longitude, roles.geometry}
    roles.entity = chosen("entity") or _entity_role(columns, dataset.kind, rows, taken)

    if dataset.kind in ("readings", "live", "annual"):
        value = chosen("value") or next(
            (c.name for c in columns.values()
             if c.type in ("number", "integer") and set(words(last_name(c.name))[-1:]) & VALUE_WORDS), None,
        )
        variable = chosen("variable") or next(
            (c.name for c in columns.values()
             if c.type in ("category", "text") and c.name not in (value, roles.entity) and not c.nested
             and set(words(c.name)) & VARIABLE_WORDS and 0 < _distinct(c) <= 50), None,
        )
        if value and variable:
            roles.value, roles.variable = value, variable

    if dataset.kind == "annual":
        roles.group = chosen("group") or next(
            (c.name for c in columns.values()
             if c.type == "category" and set(words(c.name)) & {"crop", "type", "category", "species", "kind"}), None,
        )

    measures = configured.get("measures")
    if isinstance(measures, str):
        measures = [measures]
    if measures:
        roles.measures = [m for m in measures if m in columns]
    elif roles.value:
        roles.measures = [roles.value]
    else:
        used = {roles.time, roles.entity, roles.latitude, roles.longitude}
        roles.measures = [
            c.name for c in columns.values()
            if c.type in ("number", "integer") and c.name not in used and not set(words(c.name)) & YEAR_WORDS
        ]
    return roles


def build_table(dataset: Dataset, records: list[dict]) -> Table:
    flat = [flatten(r) if isinstance(r, dict) else {"value": r} for r in records]
    zone = ZoneInfo(dataset.timezone)
    names = list(dict.fromkeys(name for record in flat for name in record))[:MAX_FIELDS]
    columns = {name: _column(name, [record.get(name) for record in flat], zone) for name in names}
    table = Table(len(flat), columns, _roles(dataset, columns, len(flat)), zone, dataset.kind, flat)
    # Configured time fields may hold Unix time under any name.
    time = columns.get(table.roles.time or "")
    if time and table.roles.time_type == "year" and time.values:
        numbers = [to_number(v) for v in time.values]
        if all(n is not None and n >= 1e9 for n in numbers):
            time.cells = [to_time(v, zone, epoch=True) for v in time.cells]
            time.values = [v for v in time.cells if v is not None]
            time.type, table.roles.time_type = "datetime", "datetime"
    return table


# --- Summaries ---------------------------------------------------------------


def rounded(value):
    """For display: two decimals, or three significant figures below 1."""
    if isinstance(value, bool) or not isinstance(value, float):
        return value
    if value and abs(value) < 1:
        return float(f"{value:.3g}")
    return round(value, 2)


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def duration_text(seconds: float) -> str:
    """'45 seconds', '1 hour', '3 days 1 hour'."""
    seconds = int(round(seconds))
    if seconds < 60:
        return _plural(seconds, "second")
    minutes = round(seconds / 60)
    if minutes < 60:
        return _plural(minutes, "minute")
    if minutes < 24 * 60:
        hours, rest = divmod(minutes, 60)
        return _plural(hours, "hour") + (f" {_plural(rest, 'minute')}" if rest else "")
    days, hours = divmod(round(minutes / 60), 24)
    return _plural(days, "day") + (f" {_plural(hours, 'hour')}" if hours else "")


def time_text(moment: datetime) -> str:
    """British: '4 December 2026 10:30'."""
    return f"{moment.day} {moment:%B %Y %H:%M}"


def times(table: Table) -> list[datetime | None]:
    """Each record's time in UTC (so that differences survive clock changes)."""
    if table.roles.time_type != "datetime":
        return [None] * table.rows
    return [v.astimezone(UTC) if isinstance(v, datetime) else None for v in table.cells(table.roles.time)]


def entity_keys(table: Table) -> list[str]:
    """Each record's entity; one shared '' when the data has none."""
    return ["" if v is None else str(v) for v in table.cells(table.roles.entity)]


def intervals(table: Table) -> dict[str, list[tuple[datetime, datetime]]]:
    """Per entity, each pair of consecutive distinct reading times."""
    seen: dict[str, set] = {}
    for key, moment in zip(entity_keys(table), times(table)):
        if moment is not None:
            seen.setdefault(key, set()).add(moment)
    out = {}
    for key, moments in seen.items():
        ordered = sorted(moments)
        out[key] = list(zip(ordered, ordered[1:]))
    return out


def usual_interval(table: Table) -> dict | None:
    steps = [(b - a).total_seconds() for pairs in intervals(table).values() for a, b in pairs]
    if not steps:
        return None
    seconds = median(steps)
    return {"seconds": rounded(seconds), "text": duration_text(seconds)}


def period(table: Table) -> dict | None:
    name = table.roles.time
    column = table.columns.get(name or "")
    if not column or not column.values:
        return None
    if table.roles.time_type == "year":
        start, end = min(column.values), max(column.values)
        return {"field": name, "start": start, "end": end, "text": f"{start} to {end}"}
    start, end = min(column.values), max(column.values)
    start, end = start.astimezone(table.zone), end.astimezone(table.zone)
    return {
        "field": name,
        "start": start.isoformat(timespec="seconds"),
        "end": end.isoformat(timespec="seconds"),
        "text": f"{time_text(start)} to {time_text(end)}",
    }


def freshness(table: Table, now: datetime) -> dict | None:
    """The age of the newest record."""
    if table.roles.time_type == "year":
        found = period(table)
        return found and {"newest": found["end"], "age_seconds": None, "text": f"newest year: {found['end']}"}
    moments = [m for m in times(table) if m is not None]
    if not moments:
        return None
    newest = max(moments)
    age = (now - newest).total_seconds()
    text = f"{duration_text(age)} old" if age >= 0 else "dated in the future"
    return {
        "newest": newest.astimezone(table.zone).isoformat(timespec="seconds"),
        "age_seconds": max(0, round(age)),
        "text": text,
    }


def entities(table: Table) -> dict | None:
    if not table.roles.entity:
        return None
    return {"field": table.roles.entity, "count": len(set(entity_keys(table)) - {""})}


def field_context(dataset: Dataset, name: str) -> dict:
    """The context pack's entry for a field: a mapping, or just its meaning."""
    entry = dataset.fields.get(name)
    if isinstance(entry, str):
        return {"meaning": entry}
    return entry if isinstance(entry, dict) else {}


def _example(value) -> str:
    if _is_geometry(value):
        return str(value.get("type"))
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    text = str(rounded(value))
    return text if len(text) <= 60 else text[:57] + "..."


def describe_fields(dataset: Dataset, table: Table) -> list[dict]:
    out = []
    for name, column in table.columns.items():
        context = field_context(dataset, name)
        examples = list(dict.fromkeys(map(_example, column.values[:200])))[:3]
        item = {
            "name": name,
            "type": column.type,
            "filled_percent": round(100 * column.filled / table.rows, 1) if table.rows else 0,
            "distinct": _distinct(column),
            "examples": examples,
            "min": None,
            "median": None,
            "max": None,
            "meaning": str(context.get("meaning") or ""),
            "unit": str(context.get("unit") or ""),
            "unreadable": column.unreadable,
        }
        if column.values and column.numeric:
            digits = 5 if column.type in ("latitude", "longitude") else None
            summary = (min(column.values), median(column.values), max(column.values))
            item["min"], item["median"], item["max"] = (
                round(v, digits) if digits else rounded(v) for v in summary
            )
        elif column.values and column.type == "datetime":
            item["min"] = min(column.values).isoformat(timespec="seconds")
            item["max"] = max(column.values).isoformat(timespec="seconds")
        codes = dataset.codes.get(name)
        if isinstance(codes, dict):
            labels = {str(k): str(v) for k, v in codes.items()}
            found = sorted({str(v) for v in column.values})
            item["codes"] = {code: labels[code] for code in found if code in labels}
            item["unexplained_codes"] = [code for code in found if code not in labels][:20]
        elif column.type == "category" and column.values and all(isinstance(v, int) for v in column.values):
            item["codes"] = {}
            item["unexplained_codes"] = sorted({str(v) for v in column.values})[:20]
        out.append(item)
    return out


def relations(dataset: Dataset, table: Table) -> list[dict]:
    out = []
    for relation in dataset.relations:
        if not isinstance(relation, dict):
            continue
        item = {key: str(relation.get(key) or "") for key in ("field", "to", "to_field", "status")}
        item["field_found"] = item["field"] in table.columns
        out.append(item)
    return out


# --- Unit conversions --------------------------------------------------------


def stremma_unit(name: str, declared: str = "") -> str | None:
    """'stremma' (an area) or 'kg/stremma' (a yield), only when stated.

    The registry's unit wins. Otherwise the field's own name must say it: a
    name that does not state the unit gets no conversion.
    """
    if declared:
        text = declared.lower().replace(" ", "")
        if text in ("kg/stremma", "kgperstremma"):
            return "kg/stremma"
        return "stremma" if text in STREMMA_WORDS else None
    parts = set(words(last_name(name)))
    if not parts & STREMMA_WORDS:
        return None
    rest = parts - STREMMA_WORDS
    if "kg" in rest and rest & {"per", "yield"} and "total" not in rest:
        return "kg/stremma"
    if "per" not in rest and (not rest or "area" in rest) and not rest & {"kg", "m3", "yield", "water"}:
        return "stremma"
    return None


def convert(value: float, unit: str, factors: dict) -> tuple[float, str] | None:
    """(converted value, unit) using the context pack's factors, or None."""
    try:
        if unit == "stremma":
            return value * float(factors["stremma_ha"]), "ha"
        if unit == "kg/stremma":
            return value / float(factors["kg_per_stremma_to_t_per_ha_divisor"]), "t/ha"
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return None


def _rule(unit: str, factors: dict) -> str:
    if unit == "stremma":
        return f"1 stremma = {factors.get('stremma_ha')} ha"
    return f"kg per stremma divided by {factors.get('kg_per_stremma_to_t_per_ha_divisor')} gives t/ha"


def conversions(dataset: Dataset, table: Table) -> list[dict]:
    out = []
    if not dataset.conversions:
        return out
    for name, column in table.columns.items():
        if column.type not in ("number", "integer") or not column.values:
            continue
        unit = stremma_unit(name, str(field_context(dataset, name).get("unit") or ""))
        if unit is None or convert(1, unit, dataset.conversions) is None:
            continue
        summary = {
            label: convert(value, unit, dataset.conversions)[0]
            for label, value in (("min", min(column.values)), ("median", median(column.values)), ("max", max(column.values)))
        }
        out.append({
            "field": name,
            "from_unit": unit,
            "to_unit": convert(1, unit, dataset.conversions)[1],
            "rule": _rule(unit, dataset.conversions),
            **{label: round(value, 3) for label, value in summary.items()},
        })
    return out
