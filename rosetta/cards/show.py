"""Prints a dataset's card: python -m rosetta.cards.show <id>"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from rosetta.cards import add_shape_count, build_card
from rosetta.catalog.registry import Registry, load_registry
from rosetta.config import Settings, get_settings
from rosetta.store import Store


def _range(field: dict) -> str:
    if field["min"] is None:
        return ", ".join(field["examples"])
    if field["median"] is None:
        return f"{field['min']} to {field['max']}"
    return f"min {field['min']}, median {field['median']}, max {field['max']}"


def render(card: dict) -> str:
    lines = [f"{card['title']}  [{card['id']}]"]
    if card["labels"]:
        lines.append(" / ".join(card["labels"]))
    lines.append(f"Status: {card['status']}" + (f" ({card['error']})" if card["error"] else ""))
    provenance = card["provenance"]
    if provenance:
        lines.append(f"Source: {provenance['source_text']}, fetched {provenance['fetched_at']}")
        if provenance["agreement_id"]:
            lines.append(f"Agreement {provenance['agreement_id']}, transfer {provenance['transfer_id']}")
        if provenance["truncated"]:
            lines.append(f"TRUNCATED: {'; '.join(provenance['notes'])}")
    for caveat in card["caveats"]:
        lines.append(f"Caveat: {caveat}")
    if card["status"] == "unavailable":
        return "\n".join(lines)

    entities, period = card["entities"], card["period"]
    lines.append("")
    lines.append(f"Rows: {card['rows']}")
    if period:
        lines.append(f"Period: {period['text']} (field {period['field']}, {card['timezone']})")
    if card["usual_interval"]:
        lines.append(f"Usual interval: {card['usual_interval']['text']}")
    if entities:
        lines.append(f"Entities: {entities['count']} (field {entities['field']})")
    if card["freshness"]:
        lines.append(f"Freshness: {card['freshness']['text']}")

    lines.append("\nFields")
    for field in card["fields"]:
        described = " ".join(p for p in (field["meaning"], f"[{field['unit']}]" if field["unit"] else "") if p)
        lines.append(
            f"  {field['name']}: {field['type']}, {field['filled_percent']}% filled, "
            f"{field['distinct']} distinct; {_range(field)}" + (f"; {described}" if described else "")
        )
        if field.get("unexplained_codes"):
            lines.append(f"    codes not explained: {', '.join(field['unexplained_codes'])}")
        if field.get("codes"):
            lines.append("    codes: " + ", ".join(f"{k} = {v}" for k, v in field["codes"].items()))

    if card["relations"]:
        lines.append("\nRelations")
        for r in card["relations"]:
            note = "" if r["field_found"] else " (field NOT in this data)"
            status = f", {r['status']}" if r["status"] else ""
            lines.append(f"  {r['field']} -> {r['to']}.{r['to_field']}{status}{note}")
    if card["conversions"]:
        lines.append("\nConversions")
        for c in card["conversions"]:
            lines.append(
                f"  {c['field']} in {c['to_unit']}: min {c['min']}, median {c['median']}, max {c['max']} ({c['rule']})"
            )

    lines.append(f"\nQuality: {card['quality']['overall']}")
    for flag in card["quality"]["flags"]:
        lines.append(f"  - {flag['type']}: {flag['message']}")
    return "\n".join(lines)


def main(
    argv: list[str] | None = None,
    settings: Settings | None = None,
    registry: Registry | None = None,
    store: Store | None = None,
    now: datetime | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m rosetta.cards.show", description="Print a data card.")
    parser.add_argument("dataset", metavar="ID")
    args = parser.parse_args(argv)

    settings = settings or get_settings()
    registry = registry or load_registry(settings.datasets_file)
    dataset = registry.get(args.dataset)
    if dataset is None:
        print(f"Unknown dataset {args.dataset!r}. Known: {', '.join(registry.datasets)}", file=sys.stderr)
        return 2
    store = store or Store(settings, registry)
    card = build_card(dataset, store.get(dataset.id), now)
    card = add_shape_count(card, dataset, registry, store.get)
    print(render(card))
    return 1 if card["status"] == "unavailable" else 0


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(Path(".env"))
    sys.exit(main())
