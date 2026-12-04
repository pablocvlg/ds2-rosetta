"""Data cards (docs/PLAN.md section 9).

A card describes whatever records the store holds: nothing here depends on the
mock's field names. Every number in a card is computed by this package.
"""

from datetime import UTC, datetime

from rosetta.cards import profile, quality
from rosetta.catalog.registry import Dataset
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
        freshness=profile.freshness(table, now),
        roles=table.roles.as_dict(),
        fields=profile.describe_fields(dataset, table),
        relations=profile.relations(dataset, table),
        conversions=profile.conversions(dataset, table),
        quality=quality.check(dataset, table),
    )
    return card
