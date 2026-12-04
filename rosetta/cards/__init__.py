"""Data cards (docs/PLAN.md section 9).

A card describes whatever records the store holds: nothing here depends on the
mock's field names. Every number in a card is computed by this package.
"""

from collections import Counter
from datetime import UTC, datetime
from statistics import median

from rosetta.cards import profile, quality
from rosetta.catalog.registry import Dataset
from rosetta.ingest import parse
from rosetta.store import Entry

SOURCE_LABELS = {"synthetic": "synthetic test data", "connector": "DS2 Connector", "snapshot": "saved snapshot"}


def labels_for(provenance) -> list[str]:
    """The warnings that must travel with the data."""
    if provenance is None:
        return []
    labels = ["TEST DATA"] if provenance.test_data else []
    if provenance.source == "snapshot":
        labels.append("SNAPSHOT")
    return labels


def _provenance(provenance) -> dict | None:
    if provenance is None:
        return None
    return {
        "source": provenance.source,
        "source_text": SOURCE_LABELS.get(provenance.source, provenance.source),
        "asset_id": provenance.asset_id,
        "agreement_id": provenance.agreement_id,
        "transfer_id": provenance.transfer_id,
        "fetched_at": provenance.fetched_at.isoformat(timespec="seconds"),
        "pages": provenance.pages,
        "truncated": provenance.truncated,
        "notes": list(provenance.notes),
    }


def fetched_freshness(dataset: Dataset, entry: Entry, now: datetime) -> dict | None:
    """For data with no timestamp of its own (roles.freshness: fetched): the age of the fetch."""
    if dataset.roles.get("freshness") != "fetched" or entry.provenance is None:
        return None
    fetched = entry.provenance.fetched_at
    age = max(0, round((now - fetched).total_seconds()))
    return {"newest": fetched.isoformat(timespec="seconds"), "age_seconds": age,
            "text": f"fetched {profile.duration_text(age)} ago (the data has no timestamp)"}


def by_municipality(records: list[dict], name: str, separator: str) -> list[tuple[str, list[dict]]]:
    """Records grouped by the municipality that starts their name, most stations first."""
    found: dict[str, list[dict]] = {}
    for record in records:
        found.setdefault(str(record.get(name) or "not stated").split(separator)[0].strip(), []).append(record)
    return sorted(found.items(), key=lambda item: (-len(item[1]), item[0]))


def source_notes(dataset: Dataset, entry: Entry) -> list[str]:
    """For data with a catalogue of its sources in meta: fields, places and what is shared."""
    meta = (entry.provenance.meta if entry.provenance else None) or {}
    catalogue = meta.get("sources")
    if not catalogue:
        return []
    listed = [s for s in (catalogue.values() if isinstance(catalogue, dict) else catalogue) if isinstance(s, dict)]
    entity, time = dataset.roles.get("entity"), dataset.roles.get("time")
    with_data = {str(r.get(entity)) for r in entry.records}
    out = [f"Fields with data: {len(with_data)} of {len(listed)} in the source catalogue."]
    known = dataset.roles.get("prefecture_names") or {}

    def shown(prefecture: dict | None) -> str | None:
        slug = str((prefecture or {}).get("slug") or "")
        return (known.get(slug) or {}).get("en") or slug.removeprefix("n-").replace("-", " ").title() or None

    places = [shown(s.get("prefecture")) for s in listed]
    names = sorted({p for p in places if p})
    out.append(f"Prefectures: {', '.join(names) or 'none stated'}; fields with none stated: {places.count(None)}.")
    present = sorted({k for r in entry.records for k, v in r.items() if k not in (entity, time) and v is not None})
    out.append(f"Measurements present ({len(present)}): {', '.join(present)}.")
    meteo = parse.meteo_sources(meta)
    if meteo:
        out.append(f"Distinct meteo sources: {len(set(meteo.values()))} for {len(meteo)} fields; "
                   "statistics count a shared reading once.")
    if meta.get("sharedSources"):
        out.append(f"The source's note on shared sources: {meta['sharedSources']}")
    if dataset.roles.get("units_to_confirm"):
        stated = [f"{name} ({c['unit']})" for name, c in dataset.fields.items()
                  if isinstance(c, dict) and c.get("unit")]
        out.append(f"Units are known only where the name states them: {', '.join(stated)}. The rest are TO CONFIRM.")
    return out


def _shared_once(dataset: Dataset, entry: Entry, table, fields: list[dict]) -> None:
    """The median of fields that share a meteo source, counting each shared reading once."""
    meteo = parse.meteo_sources(entry.provenance.meta if entry.provenance else None)
    if not meteo:
        return
    entities, times = profile.entity_keys(table), profile.times(table)
    for item in fields:
        column = table.columns[item["name"]]
        if column.type not in ("number", "integer") or column.nested:
            continue
        seen = {(meteo.get(entities[i], entities[i]), times[i], v)
                for i, v in enumerate(column.cells) if v is not None}
        if seen:
            item["median"] = profile.rounded(median(v for *_, v in seen))


def vehicle_notes(dataset: Dataset, entry: Entry) -> list[str]:
    """For live vehicle positions: how many, on a route or not, by type, accessible, stopped."""
    roles = dataset.roles
    kinds, route = roles.get("gtfs_route_type"), roles.get("route")
    if not kinds or not entry.records:
        return []
    entity = roles.get("entity")
    vehicles = list({r.get(entity): r for r in entry.records}.values())
    total = len(vehicles)
    routes = [r.get(route) for r in vehicles if r.get(route) is not None]
    out = [f"Vehicles: {total}; in service (on a route): {len(routes)}; not on a route: {total - len(routes)}; "
           f"routes running: {len(set(routes))}."]
    names = {str(k): v for k, v in kinds.items()}
    counts = Counter(str(r.get(roles.get("vehicle_type"))) for r in vehicles)
    out.append("By vehicle_type (GTFS standard, TO CONFIRM): " + ", ".join(
        f"{code} ({names.get(code, 'meaning not known')}) {n}" for code, n in sorted(counts.items())) + ".")
    for role, wanted, what in (("wheelchair", "WHEELCHAIR_ACCESSIBLE", "Wheelchair"), ("bike", "BIKE_ACCESSIBLE", "Bike")):
        count = sum(r.get(roles.get(role)) == wanted for r in vehicles)
        out.append(f"{what} accessible: {round(100 * count / total, 1)}% ({count} of {total}).")
    out.append(f"Stopped (speed 0): {sum(r.get(roles.get('speed')) == 0 for r in vehicles)}.")
    return out


def suspect_sentence(name: str, count: int) -> str:
    return (f"{name}: {count} readings repeat the same high value at the same hour on consecutive days (possibly a "
            "running total, not confirmed); they are left out of maxima and totals.")


def data_notes(dataset: Dataset, entry: Entry) -> list[str]:
    """Counts a reader of this dataset needs, for the roles the registry names."""
    roles, records, out = dataset.roles, entry.records, []
    area, discrepancy, status = roles.get("area"), roles.get("discrepancy"), roles.get("status")
    events = str(roles.get("events") or "").split("[")[0]
    if area and any(area in r for r in records):
        out.append(f"Rows with no area: {sum(r.get(area) is None for r in records)} of {len(records)}.")
    if discrepancy and any(discrepancy in r for r in records):
        out.append(f"Rows where the two areas disagree: {sum(r.get(discrepancy) is True for r in records)}.")
    if status and any(status in r for r in records):
        complete = sum(r.get(status) == "complete" for r in records)
        out.append(f"Seasons complete: {complete}; incomplete: {sum(r.get(status) == 'incomplete' for r in records)}.")
    if events and any(isinstance(r.get(events), list) for r in records):
        out.append(f"Irrigation events: {sum(len(r.get(events) or []) for r in records)}.")
    names, entity = roles.get("station_names"), roles.get("entity")
    if isinstance(names, dict):
        found = sorted({str(names.get(str(r.get(entity)), r.get(entity))) for r in records if r.get(entity)})
        out.append(f"Stations: {', '.join(found)}.")
    separator, capacity = roles.get("municipality_separator"), roles.get("capacity")
    if separator and records:
        found = by_municipality(records, roles.get("name") or "name", separator)
        out.append("Stations per municipality: " + ", ".join(f"{m} {len(r)}" for m, r in found) + ".")
        docks = [r[capacity] for r in records if isinstance(r.get(capacity), (int, float))]
        if docks:
            out.append(f"Docks in total: {int(sum(docks))}.")
    out += source_notes(dataset, entry)
    out += vehicle_notes(dataset, entry)
    share = (entry.provenance.meta or {}).get("no_reading_percent") if entry.provenance else None
    if share is not None:
        out.append(f"Readings with no value (-9999): {share}%.")
    coverage = (entry.provenance.meta or {}).get("coverage") if entry.provenance else None
    if isinstance(coverage, dict):
        figures = [f"{k} {v}" for k, v in coverage.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if figures:
            out.append(f"The source's own coverage figures: {', '.join(figures)}.")
    return out


def add_shape_count(card: dict, dataset: Dataset, registry, get_entry) -> dict:
    """For a geo dataset whose shapes come from a lookup: how many of its items have one."""
    if dataset.kind not in ("geo", "stations") or card["status"] == "unavailable":
        return card
    for other in registry:
        key = next((s.get("field", "id") for s in other.lookup.get("sources", []) if s["dataset"] == dataset.id), None)
        if key is None:
            continue
        ids = {str(r.get(key)) for r in get_entry(dataset.id).records if r.get(key) is not None}
        entry = get_entry(other.id)
        name = other.lookup.get("key", "entity_id")
        count = sum(str(r.get(name)) in ids and bool(r.get("geometry")) for r in entry.records)
        text = (f"Shapes from {other.title}: {count} of {len(ids)}." if entry.status != "unavailable"
                else f"Shapes from {other.title} are not available.")
        card["caveats"] = [*card["caveats"], text]
        card["shapes"] = {"count": count, "of": len(ids), "from": other.id}
    return card


def add_streets(card: dict, dataset: Dataset, get_entry) -> dict:
    """For settlements: which have named streets, linked by the settlement's name."""
    flag, link = dataset.roles.get("has_streets"), dataset.roles.get("streets")
    if not flag or card["status"] == "unavailable":
        return card
    name = dataset.roles.get("name") or "naziv"
    records = get_entry(dataset.id).records
    having = sorted(str(r.get(name)) for r in records if r.get(flag) is True)
    without = sorted(str(r.get(name)) for r in records if r.get(flag) is not True)
    notes = [f"Settlements: {len(records)}. With named streets ({len(having)}): {', '.join(having) or 'none'}. "
             f"Without ({len(without)}): {', '.join(without) or 'none'}."]
    entry = get_entry(link["dataset"])
    if entry.status == "unavailable":
        notes.append("The streets are not available, so they cannot be linked.")
    else:
        names = {str(r.get(name)) for r in records}
        linked = sum(str(r.get(link["field"])) in names for r in entry.records)
        notes.append(f"Streets linked to a settlement by name: {linked} of {len(entry.records)}.")
    card["caveats"] = [*card["caveats"], *notes]
    return card


def build_card(dataset: Dataset, entry: Entry, now: datetime | None = None) -> dict:
    """The card for one dataset. An unavailable dataset gets a card that says so."""
    now = now or datetime.now(UTC)
    card = {
        "id": dataset.id,
        "pilot": dataset.pilot,
        "title": dataset.title,
        "kind": dataset.kind,
        "persona": dataset.persona,
        "timezone": dataset.timezone,
        "status": entry.status,
        "error": entry.error,
        "labels": labels_for(entry.provenance),
        "test_data": bool(entry.provenance and entry.provenance.test_data),
        "provenance": _provenance(entry.provenance),
        "caveats": [str(c) for c in dataset.caveats],
        "reference": dict(dataset.reference),
        "rows": 0,
        "period": None,
        "usual_interval": None,
        "entities": None,
        "freshness": None,
        "roles": {},
        "fields": [],
        "relations": [],
        "conversions": [],
        "quality": {"overall": "unknown", "flags": []},
    }
    if entry.status == "unavailable":
        return card

    table = profile.build_table(dataset, entry.records)
    card.update(
        rows=table.rows,
        period=profile.period(table),
        usual_interval=profile.usual_interval(table),
        entities=profile.entities(table),
        freshness=profile.freshness(table, now) or fetched_freshness(dataset, entry, now),
        roles=table.roles.as_dict(),
        fields=profile.describe_fields(dataset, table),
        relations=profile.relations(dataset, table),
        conversions=profile.conversions(dataset, table),
        quality=quality.check(dataset, table),
        caveats=[*card["caveats"], *data_notes(dataset, entry)],
    )
    _shared_once(dataset, entry, table, card["fields"])
    rare = card["quality"].get("optional_rarely_filled")
    if rare:
        card["caveats"] = [*card["caveats"], f"Optional, rarely filled: {', '.join(rare)}."]
    for item in card["fields"]:
        least = profile.field_context(dataset, item["name"]).get("suspect_repeat_from")
        suspect = quality.suspect_repeats(table, item["name"], least) if least else set()
        held = suspect | (quality.repeated_runs(table, item["name"]) if item["name"] in table.roles.measures else set())
        if held:
            kept = [v for i, v in enumerate(table.columns[item["name"]].cells)
                    if i not in held and isinstance(v, (int, float))]
            item["max"] = profile.rounded(max(kept)) if kept else None
            card["caveats"] = [*card["caveats"], f"{item['name']}: {quality.left_out_sentence(len(held))}"]
        if suspect:
            card["caveats"] = [*card["caveats"], suspect_sentence(item["name"], len(suspect))]
            card["quality"]["overall"] = "warning" if card["quality"]["overall"] == "ok" else card["quality"]["overall"]
    if dataset.roles.get("units_to_confirm"):
        for item in card["fields"]:
            if item["type"] in ("number", "integer") and not item["unit"]:
                item["unit"] = "TO CONFIRM"
    return card
