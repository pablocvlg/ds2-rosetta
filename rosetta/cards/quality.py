"""Quality flags: gap, stuck, impossible, outlier, duplicate and missing.

Rules go by common words in field names (or measurement types, in long format),
so they work on any source. The registry's fields can add min, max and expected.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import median, quantiles

from rosetta.catalog.registry import Dataset
from rosetta.cards import profile
from rosetta.cards.profile import Table, words

FLAG_TYPES = ("gap", "stuck", "impossible", "outlier", "duplicate", "missing")

GAP_FACTOR = 3  # silent for more than this many usual intervals
STUCK_RUN = 6  # identical values in a row
REPEATED = 3  # in a row: left out of maxima, totals and rankings
OUTLIER_Z = 6.0  # robust z-score
OUTLIER_MIN_VALUES = 12
POOR_BAD_ROWS = 0.05  # share of rows with impossible or duplicate data
POOR_EMPTY_MEASURE = 0.5
RARE_SHARE = 0.2  # a field outside the core, filled in less than this, is just optional
LISTED = 5  # entities named in a flag
EXAMPLES = 3

POLLUTANTS = {"no2", "o3", "so2", "co2", "co", "nox"}
NON_NEGATIVE = {
    "humidity", "count", "vehicles", "bikes", "docks", "spaces", "free", "available", "capacity", "occupancy",
    "occupied", "speed", "area", "yield", "water", "rain", "precipitation",
}
SIGNED = {"temperature", "level", "change", "difference", "delta", "net", "balance", "deficit", "anomaly"}
SHARE_WORDS = {"percent", "pct", "percentage"}
STATIC = {"capacity", "area", "height", "elevation", "altitude", "threshold", "limit", "interval", "version"}
DIMENSION_WORDS = {"depth", "height", "level", "channel", "direction", "lane"}
ZERO_IS_NORMAL = {
    "rain", "precipitation", "vehicles", "count", "speed", "bikes", "spaces", "free", "available", "occupancy",
    "flow", "solar", "radiation", "irrigation", "water",
}


def bounds(name: str, context: dict) -> tuple[float | None, float | None]:
    """(lowest, highest) physically possible value of a series."""
    parts = set(words(name))
    joined = "".join(words(name))
    low = high = None
    pollutant = any(p in joined for p in ("pm10", "pm25", "pm2p5")) or "pm1" in parts or parts & POLLUTANTS
    if pollutant or (parts & NON_NEGATIVE and not parts & SIGNED):
        low = 0
    if "humidity" in parts and "absolute" not in parts:
        low, high = 0, 100
    if parts & SHARE_WORDS and parts & {"humidity", "occupancy", "occupied", "free", "available"}:
        low, high = 0, 100
    if isinstance(context.get("min"), (int, float)):
        low = context["min"]
    if isinstance(context.get("max"), (int, float)):
        high = context["max"]
    return low, high


def capacity_pairs(table: Table) -> list[tuple[str, str]]:
    """(part, capacity) columns where the part can never exceed the capacity."""
    numbers = {n: set(words(n)) for n, c in table.columns.items() if c.type in ("integer", "number") and not c.nested}
    capacity = next(
        (n for n, p in numbers.items()
         if ("capacity" in p or ("total" in p and p & {"docks", "spaces", "places", "slots", "stands"}))
         and not p & (SHARE_WORDS | {"free", "available", "occupied"})),
        None,
    )
    if capacity is None:
        return []
    other = SHARE_WORDS | {"ratio", "rate", "total", "capacity"}
    return [
        (n, capacity) for n, p in numbers.items()
        if n != capacity and p & {"free", "occupied", "available", "occupancy", "parked"} and not p & other
    ]


def robust_scale(values: list[float], middle: float) -> float:
    """A standard deviation estimate that outliers hardly move.

    The larger of the MAD estimate and the 10th to 90th percentile estimate: with
    the MAD alone, an ordinary daily peak would count as hundreds of outliers.
    """
    mad = 1.4826 * median(abs(v - middle) for v in values)
    deciles = quantiles(values, n=10, method="inclusive")
    return max(mad, (deciles[-1] - deciles[0]) / 2.563)


def _flag(kind: str, severity: str, field: str, count: int, message: str, entities=(), examples=()) -> dict:
    return {
        "type": kind,
        "severity": severity,
        "field": field,
        "count": count,
        "message": message,
        "entities": [e for e in dict.fromkeys(entities) if e][:LISTED],
        "examples": list(examples)[:EXAMPLES],
    }


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _shown(value) -> str:
    return str(profile.rounded(value))


class _Check:
    def __init__(self, dataset: Dataset, table: Table):
        self.dataset, self.table = dataset, table
        self.roles = table.roles
        self.times = profile.times(table)
        self.entity = profile.entity_keys(table)
        self.variable = table.cells(self.roles.variable)
        self.flags: list[dict] = []
        self.rare: list[str] = []
        # Time, entity, location and the main measures: the registry's roles and described fields.
        roles = table.roles
        self.core = {roles.time, roles.entity, roles.latitude, roles.longitude, roles.geometry, roles.value,
                     roles.variable, *dataset.fields, *(v for v in dataset.roles.values() if isinstance(v, str))}
        self.bad_rows: set[int] = set()
        self.impossible_cells: set[tuple[str, int]] = set()

    def when(self, row: int) -> str:
        moment = self.times[row]
        return "" if moment is None else profile.time_text(moment.astimezone(self.table.zone))

    def where(self, row: int) -> str:
        parts = [f"for {self.entity[row]}" if self.entity[row] else "", f"at {self.when(row)}" if self.when(row) else ""]
        return " ".join(p for p in parts if p)

    def example(self, row: int, value) -> dict:
        return {"entity": self.entity[row], "time": self.when(row), "value": profile.rounded(value)}

    def series(self, name: str, row: int) -> str:
        """What the value in this cell measures."""
        if name == self.roles.value and self.variable[row] is not None:
            return str(self.variable[row])
        return name

    def values(self, name: str):
        """(row, number) for every number in a column."""
        for row, cell in enumerate(self.table.columns[name].cells):
            for value in cell if isinstance(cell, list) else [cell]:
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    yield row, value

    # --- Impossible values -------------------------------------------------

    def impossible(self) -> None:
        found: dict[tuple[str, str], list[tuple[int, float]]] = {}
        rules: dict[tuple[str, str], tuple] = {}
        for name, column in self.table.columns.items():
            if column.type not in ("number", "integer"):
                continue
            for row, value in self.values(name):
                series = self.series(name, row)
                key = (name, series)
                if key not in rules:
                    context = profile.field_context(self.dataset, series) or profile.field_context(self.dataset, name)
                    rules[key] = bounds(series, context)
                low, high = rules[key]
                if low is not None and value < low:
                    found.setdefault((series, f"below {_shown(low)}"), []).append((row, value))
                elif high is not None and value > high:
                    found.setdefault((series, f"above {_shown(high)}"), []).append((row, value))
                else:
                    continue
                self.impossible_cells.add((name, row))
        for part, capacity in capacity_pairs(self.table):
            total = self.table.cells(capacity)
            # "occupancy" up to 100 may be a percentage, unless the registry gives a unit.
            maybe_share = "occupancy" in words(part) and not profile.field_context(self.dataset, part).get("unit")
            for row, value in self.values(part):
                if maybe_share and value <= 100:
                    continue
                if isinstance(total[row], (int, float)) and value > total[row]:
                    found.setdefault((part, f"above {capacity}"), []).append((row, value))
                    self.impossible_cells.add((part, row))
        for (series, reason), cases in found.items():
            self.bad_rows.update(row for row, _ in cases)
            row, value = cases[0]
            self.flags.append(_flag(
                "impossible", "warning", series, len(cases),
                f"{series}: {_plural(len(cases), 'impossible value', 'impossible values')} ({reason}), "
                f"for example {_shown(value)} {self.where(row)}".rstrip() + ".",
                (self.entity[r] for r, _ in cases), (self.example(r, v) for r, v in cases[:EXAMPLES]),
            ))

    # --- Gaps --------------------------------------------------------------

    def gaps(self) -> None:
        if self.table.kind not in ("readings", "live"):
            return
        pairs = profile.intervals(self.table)
        steps = {k: [(b - a).total_seconds() for a, b in v] for k, v in pairs.items()}
        pooled = [s for own in steps.values() for s in own]
        if not pooled:
            return
        newest = max(m for m in self.times if m is not None)
        last_seen: dict[str, datetime] = {}
        for key, moment in zip(self.entity, self.times):
            if moment is not None:
                last_seen[key] = max(moment, last_seen.get(key, moment))
        found = []  # (seconds, entity, from, to, usual, still silent)
        for key, last in last_seen.items():
            usual = median(steps[key]) if len(steps[key]) >= 5 else median(pooled)
            for start, end in pairs[key]:
                if (end - start).total_seconds() > GAP_FACTOR * usual:
                    found.append(((end - start).total_seconds(), key, start, end, usual, False))
            if (newest - last).total_seconds() > GAP_FACTOR * usual:
                found.append(((newest - last).total_seconds(), key, last, newest, usual, True))
        if not found:
            return
        found.sort(key=lambda g: -g[0])
        local = lambda m: profile.time_text(m.astimezone(self.table.zone))

        def describe(gap) -> str:
            length, key, start, end, usual, still = gap
            who = key or "The data"
            span = f"since {local(start)}" if still else f"from {local(start)} to {local(end)}"
            return (f"{who} was silent for {profile.duration_text(length)} {span} "
                    f"(usual interval {profile.duration_text(usual)})")

        message = describe(found[0])
        if len(found) > 1:
            message = f"{len(found)} gaps of more than {GAP_FACTOR} usual intervals. Longest: {message}"
        self.flags.append(_flag(
            "gap", "warning", self.roles.time or "", len(found), message + ".", (g[1] for g in found),
            ({"entity": g[1], "from": local(g[2]), "to": local(g[3]), "length": profile.duration_text(g[0])}
             for g in found[:EXAMPLES]),
        ))

    # --- Stuck values ------------------------------------------------------

    def _measures(self):
        for name in self.roles.measures:
            column = self.table.columns.get(name)
            if column and column.type in ("number", "integer") and not column.nested:
                yield name

    def _by_series(self, name: str) -> dict[tuple[str, str], list[tuple[int, float]]]:
        grouped: dict[tuple[str, str], list] = {}
        for row, value in self.values(name):
            if (name, row) not in self.impossible_cells:
                grouped.setdefault((self.series(name, row), self.entity[row]), []).append((row, value))
        return grouped

    def stuck(self) -> None:
        if self.table.kind not in ("readings", "live") or self.roles.time_type != "datetime":
            return
        usual = profile.usual_interval(self.table)
        limit = GAP_FACTOR * usual["seconds"] if usual else None
        found: dict[str, list[list[tuple[int, float]]]] = {}
        for name in self._measures():
            for (series, _), cases in self._by_series(name).items():
                parts = set(words(series))
                if parts & STATIC or len({v for _, v in cases}) <= 3:  # a setting or a state
                    continue
                ordered = sorted((c for c in cases if self.times[c[0]] is not None), key=lambda c: self.times[c[0]])
                run: list = []
                for case in ordered + [(None, None)]:
                    row, value = case
                    if run and row is not None and value == run[-1][1] and (
                        limit is None or (self.times[row] - self.times[run[-1][0]]).total_seconds() <= limit
                    ):
                        run.append(case)
                        continue
                    if len(run) >= STUCK_RUN and not (run[0][1] == 0 and parts & ZERO_IS_NORMAL):
                        found.setdefault(series, []).append(run)
                    run = [case]
        for series, runs in found.items():
            longest = max(runs, key=len)
            first, last = longest[0][0], longest[-1][0]
            who = f" for {self.entity[first]}" if self.entity[first] else ""
            message = (f"{series}: {len(longest)} identical values in a row ({_shown(longest[0][1])}){who}, "
                       f"from {self.when(first)} to {self.when(last)}")
            if len(runs) > 1:
                message = f"{len(runs)} stuck runs. Longest, {message}"
            self.flags.append(_flag(
                "stuck", "warning", series, len(runs), message + ".", (self.entity[r[0][0]] for r in runs),
                (self.example(r[0][0], r[0][1]) for r in runs[:EXAMPLES]),
            ))

    # --- Outliers ----------------------------------------------------------

    def outliers(self) -> None:
        group = self.table.cells(self.roles.group)
        own_history = self.table.kind in ("readings", "live")
        found: dict[str, list[tuple[float, int, float]]] = {}
        for name in self._measures():
            samples: dict[tuple, list] = {}
            for (series, entity), cases in self._by_series(name).items():
                if own_history and len(cases) >= OUTLIER_MIN_VALUES:
                    samples[series, "entity", entity] = cases
                    continue
                for row, value in cases:
                    samples.setdefault((series, "group", str(group[row])), []).append((row, value))
            for (series, *_), cases in samples.items():
                if len(cases) < OUTLIER_MIN_VALUES:
                    continue
                middle = median(v for _, v in cases)
                scale = robust_scale([v for _, v in cases], middle)
                if scale == 0:
                    continue
                for row, value in cases:
                    z = abs(value - middle) / scale
                    if z > OUTLIER_Z:
                        found.setdefault(series, []).append((z, row, value))
        for series, cases in found.items():
            cases.sort(key=lambda c: -c[0])
            _, row, value = cases[0]
            self.flags.append(_flag(
                "outlier", "info", series, len(cases),
                f"{series}: {_plural(len(cases), 'unusual value', 'unusual values')} "
                f"(robust z-score over {OUTLIER_Z:g}), the furthest {_shown(value)} {self.where(row)}".rstrip()
                + ". Unusual does not mean wrong.",
                (self.entity[r] for _, r, _ in cases), (self.example(r, v) for _, r, v in cases[:EXAMPLES]),
            ))

    # --- Duplicates --------------------------------------------------------

    def duplicates(self) -> None:
        entity, time = self.roles.entity, self.roles.time
        # What else tells two readings apart: categories, depths and the like, and
        # for yearly data the dates of single events.
        dimensions = [
            column.cells for name, column in self.table.columns.items()
            if name not in (entity, time) and not column.nested and (
                column.type == "category" or set(words(name)) & DIMENSION_WORDS
                or (self.roles.time_type == "year" and column.type == "datetime")
            )
        ]
        when = self.table.cells(time)
        keys: Counter = Counter()
        first_row: dict = {}
        series_kind = self.table.kind in ("readings", "annual")
        if entity and time:
            meaning = f"same {entity} and {time}"
        elif entity and not series_kind:
            meaning = f"same {entity}"
        else:
            meaning = "identical records"
        for row in range(self.table.rows):
            if meaning == "identical records":
                key = repr(sorted(self.table.records[row].items()))
            elif not self.entity[row] or (time and when[row] is None):
                continue
            else:
                moment = self.times[row] if self.roles.time_type == "datetime" else when[row]
                key = (self.entity[row], moment, *(str(cells[row]) for cells in dimensions))
            keys[key] += 1
            first_row.setdefault(key, row)
            if keys[key] > 1:
                self.bad_rows.add(row)
        repeated = [key for key, n in keys.items() if n > 1]
        if not repeated:
            return
        extra = sum(keys[key] - 1 for key in repeated)
        row = first_row[repeated[0]]
        example = " at ".join(p for p in (self.entity[row], self.when(row)) if p)
        message = f"{_plural(extra, 'duplicate record', 'duplicate records')} ({meaning})"
        self.flags.append(_flag(
            "duplicate", "warning", entity or "", extra,
            message + (f", for example {example}." if example else "."),
            (self.entity[first_row[k]] for k in repeated),
        ))

    # --- Missing -----------------------------------------------------------

    def missing(self) -> None:
        columns = self.table.columns
        # If every measure is that sparse, they are the data's point, not extras.
        measures = [m for m in self.roles.measures if m in columns]
        if all(columns[m].filled < RARE_SHARE * self.table.rows for m in measures):
            self.core.update(measures)
        for name, context in self.dataset.fields.items():
            if not isinstance(context, dict) or not context.get("expected"):
                continue
            aliases = {str(a).lower() for a in context.get("any_of") or []}
            present = any(
                c.filled and (c.name == name or aliases & set(words(c.name))) for c in columns.values()
            )
            if not present:
                meaning = str(context.get("meaning") or name)
                self.flags.append(_flag(
                    "missing", "warning", name, self.table.rows,
                    f"No field for {name.replace('_', ' ')}, so this data cannot tell: "
                    f"{meaning.rstrip('.')}.",
                ))
        for name, column in columns.items():
            empty = self.table.rows - column.filled
            # "optional: true" in the registry: an empty value has a meaning of its own.
            if not empty or profile.field_context(self.dataset, name).get("optional"):
                continue
            share = round(100 * empty / self.table.rows, 1)
            if column.filled == 0 and not column.unreadable:
                message = f"{name} is empty in every record."
            else:
                message = f"{name} is empty or unreadable in {empty} of {self.table.rows} records ({share}%)."
            if name not in self.core and column.filled < RARE_SHARE * self.table.rows and not column.unreadable:
                self.rare.append(name)  # optional by nature: not a flag, and not in the rating
                continue
            severity = "warning" if share >= 5 else "info"
            self.flags.append(_flag("missing", severity, name, empty, message))

    def overall(self) -> str:
        if not self.table.rows:
            return "poor"
        measures = [self.table.columns[m] for m in self.roles.measures
                    if m in self.table.columns and m not in self.rare]
        mostly_empty = bool(measures) and (
            sum(c.filled for c in measures) < len(measures) * self.table.rows * (1 - POOR_EMPTY_MEASURE)
        )
        if len(self.bad_rows) > self.table.rows * POOR_BAD_ROWS or mostly_empty:
            return "poor"
        return "warning" if self.flags else "ok"


def suspect_repeats(table: Table, name: str, least: float) -> set[int]:
    """Rows where an entity's same high value comes back at the same hour on consecutive days."""
    column = table.columns.get(name)
    if column is None or table.roles.time_type != "datetime":
        return set()
    times, entities = profile.times(table), profile.entity_keys(table)
    found: dict[tuple, dict] = {}
    for row, value in enumerate(column.cells):
        moment = times[row]
        if moment is None or not isinstance(value, (int, float)) or isinstance(value, bool) or value < least:
            continue
        utc = moment.astimezone(UTC)
        found.setdefault((entities[row], utc.hour, value), {}).setdefault(utc.date(), []).append(row)
    out: set[int] = set()
    for days in found.values():
        for day, rows in days.items():
            following = days.get(day + timedelta(days=1))
            if following:
                out.update(rows, following)
    return out


def repeated_runs(table: Table, name: str, length: int = REPEATED) -> set[int]:
    """Rows of any value, zero aside, given `length` or more times in a row by one source."""
    column = table.columns.get(name)
    if (column is None or column.nested or table.kind != "readings" or table.roles.time_type != "datetime"
            or set(words(name)) & STATIC):
        return set()
    times, entities, kinds = profile.times(table), profile.entity_keys(table), table.cells(table.roles.variable)
    series: dict[tuple, list] = {}
    for row, value in enumerate(column.cells):
        if times[row] is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
            series.setdefault((entities[row], str(kinds[row])), []).append((times[row], value, row))
    out: set[int] = set()
    for cases in series.values():
        cases.sort(key=lambda c: c[0])
        run: list = []
        for moment, value, row in [*cases, (None, None, None)]:
            if run and value == run[-1][1]:
                if moment != run[-1][0]:  # a repeated record is not a repeated reading
                    run.append((moment, value, row))
                continue
            if len(run) >= length and run[0][1] != 0:
                out.update(r for *_, r in run)
            run = [(moment, value, row)]
    return out


def left_out_sentence(count: int) -> str:
    return f"{count} repeated or suspect readings were left out of maxima, totals and rankings."


def check(dataset: Dataset, table: Table) -> dict:
    """{'overall': ok, warning or poor, 'flags': [...]}"""
    run = _Check(dataset, table)
    if not table.rows:
        run.flags.append(_flag("missing", "warning", "", 0, "The dataset has no records."))
    else:
        run.impossible()  # first: impossible values are left out of later checks
        run.gaps()
        run.stuck()
        run.outliers()
        run.duplicates()
        run.missing()
    order = {kind: i for i, kind in enumerate(FLAG_TYPES)}
    run.flags.sort(key=lambda f: (f["severity"] != "warning", order[f["type"]]))
    return {"overall": run.overall(), "flags": run.flags, "optional_rarely_filled": run.rare}
