"""Loads config/datasets.yaml.

A bad entry is skipped and a missing or broken file gives an empty registry,
each with a warning, so the app always starts.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

log = logging.getLogger(__name__)

PILOT_ZONES = {"gr": "Europe/Athens", "si": "Europe/Ljubljana", "ro": "Europe/Bucharest"}
KINDS = ("readings", "metadata", "live", "annual", "geo", "stations")
LANGUAGES = ("en", "sl", "ro", "el")
PAGING_STYLES = ("page", "offset", "next", "page-total")


@dataclass(frozen=True)
class Dataset:
    id: str
    pilot: str
    title: str
    kind: str
    persona: str
    default_lang: str
    timezone: str
    asset_id: str
    asset_hint: str = ""
    path: str = ""
    query: dict = field(default_factory=dict)
    filters: dict = field(default_factory=dict)
    paging: dict | None = None
    ttl_seconds: int = 3600
    roles: dict = field(default_factory=dict)
    fields: dict = field(default_factory=dict)
    relations: list = field(default_factory=list)
    reference: dict = field(default_factory=dict)
    conversions: dict = field(default_factory=dict)
    codes: dict = field(default_factory=dict)
    caveats: list = field(default_factory=list)
    # Used instead of path, query, paging and filters for a hand-fetched endpoint.
    direct_path: str = ""
    direct_query: dict = field(default_factory=dict)
    direct_paging: dict | None = None
    direct_filters: dict = field(default_factory=dict)
    window: dict = field(default_factory=dict)  # {days, latest_pages}: fetch only recent rows
    lookup: dict = field(default_factory=dict)  # {param, key, sources}: one call per id
    compare_days: int = 0  # how many days compare_air may ask for
    wired: bool = True  # False: listed, but its format is not known yet


@dataclass
class Registry:
    datasets: dict[str, Dataset] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def __iter__(self):
        return iter(self.datasets.values())

    def __len__(self) -> int:
        return len(self.datasets)

    def get(self, dataset_id: str) -> Dataset | None:
        return self.datasets.get(dataset_id)

    def by_asset(self, asset_id: str) -> Dataset | None:
        return next((d for d in self if d.asset_id == asset_id), None)


def _typed(entry: dict, name: str, kind: type):
    value = entry.get(name)
    if value is None:
        return kind()
    if not isinstance(value, kind):
        raise ValueError(f"{name} must be a {'mapping' if kind is dict else 'list'}")
    return value


def _paging(paging):
    if paging is None:
        return None
    if not isinstance(paging, dict) or paging.get("style") not in PAGING_STYLES:
        raise ValueError(f"paging.style must be one of {', '.join(PAGING_STYLES)}")
    for name in ("size", "max_pages", "first_page"):
        if name in paging and (not isinstance(paging[name], int) or paging[name] < 0):
            raise ValueError(f"paging.{name} must be a whole number")
    return paging


def _parse(entry: dict, defaults: dict | None = None) -> Dataset:
    if not isinstance(entry, dict):
        raise ValueError("entry must be a mapping")
    for name in ("id", "pilot", "title", "kind"):
        if not isinstance(entry.get(name), str) or not entry[name].strip():
            raise ValueError(f"{name} is required")
    pilot, kind = entry["pilot"], entry["kind"]
    if pilot not in PILOT_ZONES:
        raise ValueError(f"unknown pilot {pilot!r}")
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    language = entry.get("default_lang", "en")
    if language not in LANGUAGES:
        raise ValueError(f"unknown language {language!r}")
    zone = entry.get("timezone") or PILOT_ZONES[pilot]
    try:
        ZoneInfo(zone)
    except Exception:
        raise ValueError(f"unknown time zone {zone!r}") from None
    access = _typed(entry, "access", dict)
    paging = _paging(access.get("paging"))
    defaults = defaults or {}
    direct = _typed(entry, "direct", dict)
    ttl = entry.get("ttl_seconds", 3600)
    if not isinstance(ttl, int) or ttl < 0:
        raise ValueError("ttl_seconds must be a whole number")
    window = _typed(access, "window", dict)
    if any(not isinstance(v, int) or v < 1 for v in window.values()):
        raise ValueError("window values must be positive whole numbers")
    lookup = _typed(access, "lookup", dict)
    if lookup and not _typed(lookup, "sources", list):
        raise ValueError("lookup.sources is required")
    return Dataset(
        id=entry["id"],
        pilot=pilot,
        title=entry["title"],
        kind=kind,
        persona=str(entry.get("persona", "")),
        default_lang=language,
        timezone=zone,
        asset_id=str(access.get("asset_id") or entry["id"]),
        asset_hint=str(access.get("asset_hint") or ""),
        path=str(access.get("path") or ""),
        query=_typed(access, "query", dict),
        filters=_typed(access, "filters", dict),
        paging=paging,
        ttl_seconds=ttl,
        roles=_typed(entry, "roles", dict),
        fields=_typed(entry, "fields", dict),
        relations=_typed(entry, "relations", list),
        reference=_typed(entry, "reference", dict),
        conversions=_typed(entry, "conversions", dict),
        codes=_typed(entry, "codes", dict),
        caveats=_typed(entry, "caveats", list),
        window=window,
        lookup=lookup,
        compare_days=access.get("compare_days", 0) if isinstance(access.get("compare_days"), int) else 0,
        wired=entry.get("wired", True) is not False,
        direct_path=str(direct.get("path") or ""),
        direct_query=_typed(direct, "query", dict),
        direct_paging=_paging(direct["paging"] if "paging" in direct else defaults.get("paging")),
        direct_filters={
            **_typed(access, "filters", dict), **_typed(defaults, "filters", dict), **_typed(direct, "filters", dict),
        },
    )


def load_registry(path: Path | str) -> Registry:
    registry = Registry()

    def problem(message: str) -> None:
        log.warning("%s: %s", path, message)
        registry.problems.append(message)

    try:
        document = yaml.safe_load(Path(path).read_text(encoding="utf-8-sig"))
        entries = document["datasets"]
        if not isinstance(entries, list):
            raise ValueError("'datasets' must be a list")
    except Exception as error:
        problem(f"cannot read the registry ({type(error).__name__})")
        return registry

    try:
        defaults = _typed(document, "direct_defaults", dict)
        _paging(defaults.get("paging"))
        _typed(defaults, "filters", dict)
    except ValueError as error:
        problem(f"direct_defaults ignored: {error}")
        defaults = {}

    for number, entry in enumerate(entries, start=1):
        try:
            dataset = _parse(entry, defaults)
            if dataset.id in registry.datasets:
                raise ValueError(f"duplicate id {dataset.id!r}")
            if registry.by_asset(dataset.asset_id):
                raise ValueError(f"duplicate asset id {dataset.asset_id!r}")
        except ValueError as error:
            problem(f"entry {number} skipped: {error}")
            continue
        registry.datasets[dataset.id] = dataset
    return registry
