"""Greek fields by their short name and prefecture ("PL10.1, Lakonia"), never by the long field id."""

import re

YIELD, IRRIGATION, SOIL = "gr-crop-yield", "gr-irrigation", "gr-soil-weather"


def prefecture_name(library, prefecture: dict | None, lang: str = "en") -> str | None:
    """The display name for a slug; an unlisted one is written from the slug itself."""
    slug = str((prefecture or {}).get("slug") or (prefecture or {}).get("name") or "").strip()
    if not slug:
        return None
    dataset = library.store.registry.get(SOIL)
    known = (dataset.roles.get("prefecture_names") or {}) if dataset else {}
    if slug in known:
        return str(known[slug].get(lang) or known[slug]["en"])
    return slug.lower().removeprefix("n-").removeprefix("n. ").replace("-", " ").title()


def field_names(library, lang: str = "en") -> dict[str, str]:
    """{field_id: "field_uuid, prefecture"}, from the yield rows and the soil source catalogue."""
    short: dict[str, str] = {}
    places: dict[str, str] = {}
    for dataset_id in (YIELD, IRRIGATION):
        for record in library.entry(dataset_id).records:
            if record.get("fieldId") is not None and record.get("fieldUuid"):
                short[str(record["fieldId"])] = str(record["fieldUuid"])
    provenance = library.entry(SOIL).provenance
    catalogue = ((provenance.meta if provenance else None) or {}).get("sources") or []
    for source in catalogue.values() if isinstance(catalogue, dict) else catalogue:
        if not isinstance(source, dict) or source.get("field_id") is None:
            continue
        key = str(source["field_id"])
        if source.get("field_uuid"):
            short[key] = str(source["field_uuid"])
        place = prefecture_name(library, source.get("prefecture"), lang)
        if place:
            places[key] = place
    return {key: f"{name}, {places[key]}" if key in places else name for key, name in short.items()}


def rename(value, names: dict[str, str]):
    """`value` with every field id in it replaced by the field's name."""
    if not names:
        return value
    pattern = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(names, key=len, reverse=True))) + r")(?![\w-])")

    def walk(item):
        if isinstance(item, str):
            return pattern.sub(lambda m: names[m.group()], item)
        if isinstance(item, dict):
            return {k: walk(v) for k, v in item.items()}
        if isinstance(item, list):
            return [walk(v) for v in item]
        return item

    return walk(value)
