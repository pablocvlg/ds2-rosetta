"""What every tool shares: loading with sources, finding fields, periods, statistics."""

import functools
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from statistics import StatisticsError, correlation
from zoneinfo import ZoneInfo

from rosetta.cards import labels_for, profile
from rosetta.cards.profile import Table, words

log = logging.getLogger(__name__)

NUMBERS = ("number", "integer")
TEXTS = ("text", "category", "id", "integer")
NAME_WORDS = {"name", "label", "title", "naziv", "ime", "nume", "denumire", "όνομα", "ονομα", "onoma"}


class ToolError(ValueError):
    """The question cannot be answered; the message is safe to show."""


# --- Loading and results -----------------------------------------------------


@dataclass
class Loaded:
    id: str
    dataset: object  # catalog.registry.Dataset, or None for an unknown id
    entry: object  # store.Entry, or None
    table: Table | None  # None when the data is unavailable
    names: dict = field(default_factory=dict)  # {id: shown name}, where ids are not for reading

    @property
    def ok(self) -> bool:
        return self.table is not None and self.table.rows > 0


class Session:
    """One tool call: remembers what it loaded, so that it can name its sources."""

    def __init__(self, library):
        self.library = library
        self.now: datetime = library.now()
        self.used: dict[str, Loaded] = {}

    def load(self, dataset_id: str) -> Loaded:
        if dataset_id not in self.used:
            dataset = self.library.store.registry.get(dataset_id)
            if dataset is None:
                self.used[dataset_id] = Loaded(dataset_id, None, None, None)
            else:
                entry, table = self.library.table(dataset_id)
                self.used[dataset_id] = Loaded(dataset_id, dataset, entry, table)
        return self.used[dataset_id]

    def load_range(self, dataset_id: str, start: datetime, end: datetime) -> Loaded:
        """As load, for the records of [start, end) only."""
        dataset = self.library.store.registry.get(dataset_id)
        if dataset is None:
            return self.load(dataset_id)
        entry = self.library.store.get_range(dataset_id, start, end)
        table = None
        if entry.status != "unavailable":
            table = profile.build_table(dataset, entry.records)
        self.used[dataset_id] = Loaded(dataset_id, dataset, entry, table)
        return self.used[dataset_id]

    def sources(self) -> list[dict]:
        out = []
        for loaded in self.used.values():
            entry = loaded.entry
            provenance = entry.provenance if entry else None
            out.append({
                "dataset_id": loaded.id,
                "status": entry.status if entry else "unavailable",
                "agreement_id": provenance.agreement_id if provenance else None,
                "transfer_id": provenance.transfer_id if provenance else None,
                "fetched_at": provenance.fetched_at.isoformat(timespec="seconds") if provenance else None,
                "rows": len(entry.records) if provenance else None,
                "labels": labels_for(provenance),
                "truncated": bool(provenance and provenance.truncated),
            })
        return out


def tool(function):
    """Wraps `function(session, ...) -> facts` as a tool that never raises."""

    @functools.wraps(function)
    def run(library, *args, **kwargs) -> dict:
        session = Session(library)
        try:
            facts, status = function(session, *args, **kwargs), "ok"
        except ToolError as error:
            facts, status = {"error": str(error)}, "error"
        except Exception as error:  # odd data must not take the app down
            log.warning("%s failed (%s)", function.__name__, type(error).__name__)
            log.debug("%s failed", function.__name__, exc_info=True)
            facts, status = {"error": f"The data could not be analysed ({type(error).__name__})."}, "error"
        sources = session.sources()
        if status == "ok" and sources and all(s["status"] == "unavailable" for s in sources):
            status = "unavailable"
        labels = sorted({label for s in sources for label in s["labels"]}, reverse=True)
        unavailable = [s["dataset_id"] for s in sources if s["status"] == "unavailable"]
        stale = [s["dataset_id"] for s in sources if s["status"] == "stale"]
        truncated = [s["dataset_id"] for s in sources if s["truncated"]]
        # Repeated in the facts, so that whoever words them cannot miss them.
        facts = {**facts, "data_labels": labels, "unavailable_datasets": unavailable,
                 "stale_datasets": stale, "possibly_incomplete_datasets": truncated}
        return {"tool": function.__name__, "status": status, "facts": facts, "sources": sources, "labels": labels}

    return run


# --- Finding fields ----------------------------------------------------------


def tokens(name: str) -> set[str]:
    return set(words(name))


def joined(name: str) -> str:
    return "".join(words(name))


def configured(loaded: Loaded, role: str) -> str | None:
    """The registry's choice for a role, if the data really has that field."""
    name = loaded.dataset.roles.get(role)
    return name if isinstance(name, str) and name in loaded.table.columns else None


def find(loaded: Loaded, role: str, match, types=NUMBERS, nested: bool = False, prefer=None) -> str | None:
    """The field for a role: configured, else the best one whose name passes `match`.

    `match(words, joined)` looks at the field's own name. `prefer` is a sort key
    (lower is better); the default prefers the better filled, then shorter name.
    """
    chosen = configured(loaded, role)
    if chosen:
        return chosen
    found = [
        c for c in loaded.table.columns.values()
        if (types is None or c.type in types) and c.nested == nested and c.filled
        and match(tokens(c.name), joined(c.name))
    ]
    if not found:
        return None
    key = prefer or (lambda c: (-c.filled, len(c.name)))
    return min(found, key=key).name


def name_field(loaded: Loaded) -> str | None:
    return find(
        loaded, "name", lambda w, j: bool(w & NAME_WORDS), types=("text", "category", "id"),
        prefer=lambda c: (profile.last_name(c.name).lower() != "name", -c.filled, len(c.name)),
    )


def cell(loaded: Loaded, name: str | None, row: int):
    column = loaded.table.columns.get(name) if name else None
    return column.cells[row] if column else None


def number(loaded: Loaded, name: str | None, row: int) -> float | None:
    value = cell(loaded, name, row)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def key_text(value) -> str:
    """An id as text, so that 7, 7.0 and '7' join."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "" if value is None else str(value).strip()


def link_key(value: str, known) -> str:
    """`value` as one of `known`: exact, or the same last part of a URN."""
    if value in known:
        return value
    tail = value.rsplit(":", 1)[-1]
    return next((k for k in known if k.rsplit(":", 1)[-1] == tail), value)


# --- Periods -----------------------------------------------------------------


@dataclass(frozen=True)
class Period:
    start: datetime | None  # inclusive
    end: datetime | None  # exclusive
    asked: str = ""

    def holds(self, moment: datetime) -> bool:
        return (self.start is None or moment >= self.start) and (self.end is None or moment < self.end)


def parse_period(text: str | None, now: datetime, zone: ZoneInfo) -> Period:
    """today, yesterday, last_N_days, YYYY, YYYY-MM, YYYY-MM-DD or FROM..TO, in local days."""
    asked = (text or "").strip()
    value = asked.lower().replace("_", " ")
    if value in ("", "all", "all data"):
        return Period(None, None)
    today = now.astimezone(zone).date()

    def at(day: date) -> datetime:
        return datetime.combine(day, time(), zone)

    def days(first: date, last: date) -> Period:
        if last < first:
            raise ToolError(f"The period {asked!r} ends before it starts.")
        return Period(at(first), at(last + timedelta(days=1)), asked)

    def span(part: str) -> tuple[date, date]:
        pieces = [int(p) for p in part.split("-")]
        if len(pieces) == 1:
            return date(pieces[0], 1, 1), date(pieces[0], 12, 31)
        if len(pieces) == 2:
            year, month = pieces
            following = date(year + (month == 12), month % 12 + 1, 1)
            return date(year, month, 1), following - timedelta(days=1)
        return date(*pieces), date(*pieces)

    try:
        if value == "today":
            return days(today, today)
        if value == "yesterday":
            return days(today - timedelta(days=1), today - timedelta(days=1))
        words_back = {"last week": 7, "last month": 30, "last year": 365}
        match = re.fullmatch(r"last (\d{1,4}) days?", value)
        if value in words_back or match:
            count = words_back.get(value) or max(1, int(match.group(1)))
            return days(today - timedelta(days=count - 1), today)
        date_text = r"\d{4}(?:-\d{1,2}){0,2}"
        match = re.fullmatch(rf"({date_text})(?:\s*(?:\.\.|/|to)\s*({date_text}))?", value)
        if match:
            first, second = match.group(1), match.group(2) or match.group(1)
            return days(span(first)[0], span(second)[1])
    except (ValueError, OverflowError):
        pass
    raise ToolError(f"Unknown period {asked!r}. Use today, yesterday, last_7_days, 2026-11 or 2026-11-01..2026-11-30.")


def day_text(day) -> str:
    """British: '4 December 2026'."""
    return f"{day.day} {day:%B %Y}"


def range_text(first: datetime, last: datetime) -> str:
    a, b = day_text(first), day_text(last)
    return a if a == b else f"{a} to {b}"


def short_range(first: datetime, last: datetime) -> str:
    """'27 Oct – 25 Nov 2026', for narrow cards."""
    end = f"{last.day} {last:%b %Y}"
    if (first.year, first.month, first.day) == (last.year, last.month, last.day):
        return end
    start = f"{first.day} {first:%b}" + (f" {first.year}" if first.year != last.year else "")
    return f"{start} – {end}"


# --- Statistics --------------------------------------------------------------


def mean(values) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


def r1(value: float | None) -> float | None:
    return None if value is None else round(float(value), 1)


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Rank correlation, or None when it is not defined."""
    if len(xs) < 3:
        return None
    try:
        return correlation(xs, ys, method="ranked")
    except StatisticsError:  # one side never changes
        return None


def strength(r: float) -> str:
    """PLAN section 10: none below 0.2, weak below 0.4, moderate below 0.6, strong above."""
    size = abs(r)
    return "none" if size < 0.2 else "weak" if size < 0.4 else "moderate" if size < 0.6 else "strong"
