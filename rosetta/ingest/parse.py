"""Turns a response body (JSON, GeoJSON, NGSI-LD, NDJSON or CSV) into records.

Timestamps become time-zone-aware datetimes in the dataset's zone, so that
`.hour` is the local hour. A time without an offset is taken as local time.
"""

import csv
import io
import json
import math
import re
from collections import deque
from datetime import datetime, timedelta
from email.message import Message
from zoneinfo import ZoneInfo

BOM = "﻿"
RECORD_KEYS = ("features", "data", "results", "items", "content", "records")
NGSI_TYPES = {"Property": "value", "GeoProperty": "value", "Relationship": "object"}

ISO_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}(:?\d{2})?)?$")
DOTTED_TIME = re.compile(r"^\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}(:\d{2})?$")

# Leading zeros are excluded on purpose: "007" is an identifier, not a number.
DOT_NUMBER = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?$")
COMMA_NUMBER = re.compile(r"^-?(0|[1-9]\d*|[1-9]\d{0,2}(\.\d{3})+)(,\d+)?$")
GROUPED = re.compile(r"^-?[1-9]\d{0,2}(\.\d{3})+$")


class ParseError(ValueError):
    """The body could not be read. The message never contains the body."""


def decode(body: bytes, content_type: str = "") -> str:
    header = Message()
    header["content-type"] = content_type or "application/octet-stream"
    charset = header.get_content_charset() or "utf-8"
    try:
        text = body.decode(charset)
    except LookupError:
        raise ParseError(f"unknown charset {charset!r}") from None
    except UnicodeError:
        raise ParseError(f"the body is not valid {charset}") from None
    return text.removeprefix(BOM)


def load_document(body: bytes, content_type: str = ""):
    """(format, document): 'json', 'ndjson' or 'csv'."""
    text = decode(body, content_type)
    kind = content_type.split(";")[0].strip().lower()
    if "csv" in kind:
        return "csv", text
    if "ndjson" in kind or "jsonl" in kind:
        return "ndjson", _ndjson(text)
    if "json" in kind or text.lstrip()[:1] in ("{", "["):
        try:
            return "json", json.loads(text)
        except ValueError:
            return "ndjson", _ndjson(text)
    return "csv", text


def _ndjson(text: str) -> list:
    try:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    except ValueError:
        raise ParseError("the body is not valid JSON or NDJSON") from None


def _find_records(document) -> list:
    if isinstance(document, list):
        return document
    if not isinstance(document, dict):
        raise ParseError("the document holds no records")
    if document.get("type") == "Feature":
        return [document]
    # Breadth first: the shallowest list of objects, preferring the usual names.
    queue, empty_list = deque([(document, 0)]), False
    while queue:
        node, depth = queue.popleft()
        for key in sorted(node, key=lambda k: k not in RECORD_KEYS):
            value = node[key]
            if isinstance(value, list):
                if value and isinstance(value[0], dict):
                    return value
                empty_list = empty_list or not value
            elif isinstance(value, dict) and depth < 2:
                queue.append((value, depth + 1))
    return [] if empty_list else [document]


def _flatten(record) -> dict:
    """Unwraps GeoJSON features and NGSI-LD attributes."""
    if not isinstance(record, dict):
        return {"value": record}
    if record.get("type") == "Feature" and "geometry" in record:
        flat = dict(record.get("properties") or {})
        if "id" in record:
            flat.setdefault("id", record["id"])
        flat["geometry"] = record["geometry"]
        return flat
    flat = {}
    for key, value in record.items():
        if isinstance(value, dict) and value.get("type") in NGSI_TYPES:
            inner = value.get(NGSI_TYPES[value["type"]])
            if isinstance(inner, dict) and "@value" in inner:
                inner = inner["@value"]
            flat[key] = inner
            if "observedAt" in value:
                flat.setdefault("observedAt", value["observedAt"])
        else:
            flat[key] = value
    return flat


def _csv(text: str) -> list[dict]:
    header = text.split("\n", 1)[0]
    delimiter = max((";", ",", "\t"), key=header.count)
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    if not rows:
        return []
    names = [name.strip() for name in rows[0]]
    records = [
        {name: (row[i].strip() or None) if i < len(row) else None for i, name in enumerate(names)}
        for row in rows[1:]
        if row
    ]
    for name in names:
        _convert_column(records, name, decimal_comma=delimiter == ";")
    return records


def _convert_column(records: list[dict], name: str, decimal_comma: bool) -> None:
    """Converts a column only when every value reads as a number the same way."""
    values = [r[name] for r in records if r[name] is not None]
    if not values:
        return
    # "1.234" alone could be grouped thousands or a decimal: with only such
    # values in a semicolon file, keep the text rather than guess.
    if decimal_comma and all(COMMA_NUMBER.match(v) for v in values) and (
        any("," in v for v in values) or not any(GROUPED.match(v) for v in values)
    ):
        def number(v):
            v = v.replace(".", "").replace(",", ".")
            return float(v) if "." in v else int(v)
    elif all(DOT_NUMBER.match(v) for v in values) and not (decimal_comma and all(GROUPED.match(v) for v in values)):
        def number(v):
            return float(v) if "." in v else int(v)
    else:
        return
    for record in records:
        if record[name] is not None:
            record[name] = number(record[name])


def parse_time(text: str, zone: ZoneInfo) -> datetime | None:
    try:
        if ISO_TIME.match(text):
            moment = datetime.fromisoformat(text)
        elif DOTTED_TIME.match(text):
            moment = datetime.strptime(text, "%d.%m.%Y %H:%M:%S" if text.count(":") == 2 else "%d.%m.%Y %H:%M")
        else:
            return None
        return moment.replace(tzinfo=zone) if moment.tzinfo is None else moment.astimezone(zone)
    except (ValueError, OverflowError):
        return None


def _times(value, zone: ZoneInfo):
    if isinstance(value, str):
        return parse_time(value, zone) or value
    if isinstance(value, dict):
        return {k: _times(v, zone) for k, v in value.items()}
    if isinstance(value, list):
        return [_times(v, zone) for v in value]
    return value


def convert_times(records: list[dict], timezone: str, time_fields: tuple[str, ...] = ()) -> list[dict]:
    """`time_fields` (from the registry) may also hold Unix seconds or milliseconds."""
    zone = ZoneInfo(timezone)
    out = []
    for record in records:
        converted = {k: v if k == "geometry" else _times(v, zone) for k, v in record.items()}
        for name in time_fields:
            value = converted.get(name)
            if isinstance(value, (int, float)) and value > 1e9:
                try:
                    converted[name] = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, zone)
                except (ValueError, OverflowError, OSError):
                    pass
        out.append(converted)
    return out


def records_from(kind: str, document, timezone: str, time_fields: tuple[str, ...] = ()) -> list[dict]:
    if kind == "csv":
        records = _csv(document)
    else:
        records = [_flatten(r) for r in _find_records(document)]
    return convert_times(records, timezone, time_fields)


def parse(body: bytes, content_type: str, timezone: str, time_fields: tuple[str, ...] = ()) -> list[dict]:
    return records_from(*load_document(body, content_type), timezone, time_fields)


def time_fields(roles: dict) -> tuple[str, ...]:
    value = roles.get("time")
    if isinstance(value, str):
        return (value,)
    return tuple(value or ())


def tail_offset(meta: dict, total: int, hours: int, margin: int) -> int:
    """Where the newest `hours` start, from meta's period; `margin` rows more, to be safe."""
    start, end = (parse_time(str(meta.get(k)), ZoneInfo("UTC")) for k in ("start", "end"))
    if start is None or end is None or end <= start:
        return 0
    covered = (end - start).total_seconds() / 3600
    wanted = math.ceil(total * min(1, hours / covered))
    return max(0, total - wanted - margin)


def newest_hours(records: list[dict], roles: dict, hours: int) -> list[dict]:
    name = roles.get("time")
    times = [r[name] for r in records if isinstance(r.get(name), datetime)]
    if not times:
        return records
    since = max(times) - timedelta(hours=hours)
    return [r for r in records if isinstance(r.get(name), datetime) and r[name] > since]


def spread(records: list[dict], roles: dict) -> list[dict]:
    """roles.spread names an object of measurements: each becomes a field of its own."""
    name = roles.get("spread")
    if not name:
        return records
    return [{**{k: v for k, v in r.items() if k != name}, **(r.get(name) or {})} for r in records]


def meteo_sources(meta: dict | None) -> dict[str, str]:
    """{field id: its meteo device and node}, from the source catalogue in meta."""
    out = {}
    entries = (meta or {}).get("sources")
    for entry in entries.values() if isinstance(entries, dict) else entries or []:
        if not isinstance(entry, dict):
            continue
        found = []
        for key, value in entry.items():
            if "meteo" in key.lower() and value is not None:
                items = sorted(value.items()) if isinstance(value, dict) else [(key.lower(), value)]
                found += [f"{k}={v}" for k, v in items]
        if found and entry.get("field_id") is not None:
            out[str(entry["field_id"])] = ";".join(sorted(found))
    return out


def drop_sentinels(records: list[dict], roles: dict) -> tuple[list[dict], dict | None]:
    """For data with a "no reading" number (roles.missing_value): it becomes missing, and a
    repeated row of one station and time is dropped. Returns the records and the counts."""
    sentinel = roles.get("missing_value")
    if sentinel is None:
        return records, None
    time, entity = roles.get("time"), roles.get("entity")
    out, seen, readings, missing = [], set(), 0, 0
    for record in records:
        key = (record.get(entity), record.get(time))
        if key in seen:
            continue
        seen.add(key)
        cleaned = {}
        for name, value in record.items():
            if name not in (time, entity):
                readings += 1
                if value in (sentinel, str(sentinel)):
                    value, missing = None, missing + 1
            cleaned[name] = value
        out.append(cleaned)
    share = round(100 * missing / readings, 1) if readings else 0
    return out, {"no_reading_percent": share}
