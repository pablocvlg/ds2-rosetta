"""water_vs_yield: did the fields that got more water yield more?

Joins the Greek yield and irrigation data on field and year. The finding is
about this data only, never a statement of cause. A unit that neither the field
name nor the registry states is reported as not stated, never assumed.
"""

import unicodedata
from collections import defaultdict
from statistics import median

from rosetta.cards import profile
from rosetta.cards.profile import words
from rosetta.insights.common import (
    NUMBERS, TEXTS, Loaded, Session, ToolError, cell, configured, find, key_text, number, spearman, strength, tool,
    tokens,
)

YIELD = "gr-crop-yield"
IRRIGATION = "gr-irrigation"
MIN_FIELDS = 8
EXAMPLES = 3
MAIN_CROPS = 3

FIELD_WORDS = {"field", "parcel", "plot", "αγρός", "χωράφι", "agros"}
CROP_WORDS = {"crop", "culture", "cultivation", "species", "καλλιέργεια", "kalliergeia"}
YIELD_WORDS = {"yield", "production", "harvest", "απόδοση", "παραγωγή", "apodosi", "paragogi"}
AREA_WORDS = {"area", "surface", "έκταση", "ektasi"} | profile.STREMMA_WORDS
WATER_WORDS = {"water", "irrigation", "irrigated", "allocated", "m3", "νερό", "nero"}
TOTAL_WORDS = {"total", "allocated", "seasonal", "sum", "season"}
CUBIC_METRES = {"m3", "m³", "cubic"}
OTHER_AREA = {"ha", "hectare", "hectares", "acre", "acres", "m2"}
NOT_AN_AMOUNT = {"id", "count", "number", "events", "year", "day", "days", "duration", "hours", "rate"}


# --- Finding the fields ------------------------------------------------------


def field_column(loaded: Loaded) -> str | None:
    """The column that names the field, which both datasets are joined on."""
    chosen = configured(loaded, "field")
    if chosen:
        return chosen
    for relation in loaded.dataset.relations:
        if isinstance(relation, dict) and relation.get("field") in loaded.table.columns:
            return relation["field"]
    named = find(loaded, "field", lambda w, j: bool(w & FIELD_WORDS) and not w & (AREA_WORDS | YIELD_WORDS),
                 types=TEXTS, prefer=lambda c: (not profile.is_id_name(c.name), -c.filled, len(c.name)))
    return named or loaded.table.roles.entity


def crop_column(loaded: Loaded) -> str | None:
    return find(loaded, "crop", lambda w, j: bool(w & CROP_WORDS), types=TEXTS) or loaded.table.roles.group


def project_column(loaded: Loaded) -> str | None:
    if loaded.dataset.roles.get("use_project") is False:
        return None
    return find(loaded, "project", lambda w, j: "project" in j, types=TEXTS)


def year_of(loaded: Loaded, row: int) -> int | None:
    value = cell(loaded, loaded.table.roles.time, row)
    if hasattr(value, "year"):
        return value.year
    return int(value) if isinstance(value, (int, float)) and 1900 <= value <= 2100 else None


def _declared(loaded: Loaded, name: str) -> str:
    return str(profile.field_context(loaded.dataset, name).get("unit") or "")


def area_column(loaded: Loaded) -> tuple[str | None, bool]:
    """(column, is it stated to be in stremma)."""
    name = find(loaded, "area", lambda w, j: bool(w & AREA_WORDS) and not w & (YIELD_WORDS | WATER_WORDS | {"id", "per"}))
    return name, bool(name) and profile.stremma_unit(name, _declared(loaded, name)) == "stremma"


def yield_column(loaded: Loaded) -> tuple[str | None, str]:
    """(yield per area, its unit or '')."""
    name = find(
        loaded, "yield_per_area",
        lambda w, j: bool(w & YIELD_WORDS) and bool(w & ({"per"} | profile.STREMMA_WORDS | OTHER_AREA))
        and "total" not in w,
    )
    if name is None:
        return None, ""
    declared = _declared(loaded, name)
    if profile.stremma_unit(name, declared) == "kg/stremma":
        return name, "kg per stremma"
    if declared:
        return name, declared
    registry = str(loaded.dataset.roles.get("yield_unit") or "").replace(" ", "").lower()
    if registry == "kg/stremma" and not tokens(name) & OTHER_AREA:
        return name, "kg per stremma"
    return name, ""


def total_yield_column(loaded: Loaded) -> str | None:
    return find(loaded, "total_yield", lambda w, j: bool(w & YIELD_WORDS) and "total" in w and "per" not in w)


def _water_name(parts: set[str]) -> bool:
    return bool(parts & WATER_WORDS) and not parts & (NOT_AN_AMOUNT | YIELD_WORDS | AREA_WORDS - {"area"})


def water_column(loaded: Loaded) -> tuple[str | None, bool]:
    """(column, is it a list of events inside each record). Totals before events."""
    def prefer(c):
        return (not tokens(c.name) & TOTAL_WORDS, -c.filled, len(c.name))

    def match(w, j):
        return _water_name(w) and "per" not in w

    chosen = configured(loaded, "water")
    if chosen:
        return chosen, loaded.table.columns[chosen].nested
    name = find(loaded, "water", match, prefer=prefer)
    if name:
        return name, False
    name = find(loaded, "water", match, nested=True, prefer=prefer)
    return name, bool(name)


def water_in_cubic_metres(loaded: Loaded, name: str) -> bool:
    declared = _declared(loaded, name) or (
        "" if tokens(name) & CUBIC_METRES else str(loaded.dataset.roles.get("water_unit") or "")
    )
    if declared:
        return declared.replace(" ", "").lower() in ("m3", "m³")
    return bool(set(words(profile.last_name(name))) & CUBIC_METRES)


# --- Reading each side -------------------------------------------------------


def _label(loaded: Loaded, column: str, value) -> str:
    codes = loaded.dataset.codes.get(column)
    if isinstance(codes, dict):
        known = {str(k): str(v) for k, v in codes.items()}
        if key_text(value) in known:
            return known[key_text(value)]
    if isinstance(value, (int, float)):
        return f"code {key_text(value)}"  # never guessed
    return str(value).strip()


def _rows(loaded: Loaded):
    """Row numbers, without records that are repeated exactly."""
    seen = set()
    for row in range(loaded.table.rows):
        text = repr(sorted(loaded.table.records[row].items()))
        if text not in seen:
            seen.add(text)
            yield row


def read_yields(loaded: Loaded, use_project: bool) -> tuple[dict, dict]:
    """{(project, field, year): {crop: (yield per area, area)}} and how it was read."""
    field_name, crop_name, project = field_column(loaded), crop_column(loaded), project_column(loaded)
    area_name, in_stremma = area_column(loaded)
    per_name, per_unit = yield_column(loaded)
    total_name = total_yield_column(loaded)
    missing = [what for what, name in (("field", field_name), ("crop", crop_name)) if not name]
    if not per_name and not (total_name and area_name):
        missing.append("yield per area")
    if missing:
        raise ToolError(f"The yield data has no recognisable {', '.join(missing)} field. Set it in the registry's roles.")

    found = defaultdict(lambda: defaultdict(list))
    derived_area = False
    for row in _rows(loaded):
        year, field_id = year_of(loaded, row), key_text(cell(loaded, field_name, row))
        crop = cell(loaded, crop_name, row)
        if year is None or not field_id or crop is None:
            continue
        per, total = number(loaded, per_name, row), number(loaded, total_name, row)
        area = number(loaded, area_name, row)
        if not in_stremma and total and per and per > 0 and per_unit == "kg per stremma":
            tag = tokens(total_name) if total_name else set()
            if "kg" in tag:
                area, derived_area = total / per, True  # kg over kg per stremma is stremma
        if per is None and total is not None and area:
            per = total / area
        if per is None or per < 0 or (area is not None and area <= 0):
            continue
        key = (key_text(cell(loaded, project, row)) if use_project else "", field_id, year)
        found[key][_label(loaded, crop_name, crop)].append((per, area))

    values = {
        key: {crop: (median(p for p, _ in cases), next((a for _, a in cases if a), None))
              for crop, cases in crops.items()}
        for key, crops in found.items()
    }
    stremma = in_stremma or derived_area
    if per_name:
        yield_unit = per_unit or "unit not stated"
    else:
        yield_unit = "kg per stremma" if stremma and "kg" in tokens(total_name) else "unit not stated"
    return values, {"yield_unit": yield_unit, "area_unit": "stremma" if stremma else "area unit not stated"}


def read_water(loaded: Loaded, use_project: bool) -> tuple[dict, dict]:
    """{(project, field, year): water} and how it was read."""
    field_name, project = field_column(loaded), project_column(loaded)
    name, events = water_column(loaded)
    per_name = None if configured(loaded, "water") else find(
        loaded, "water_per_area", lambda w, j: _water_name(w - profile.STREMMA_WORDS) and bool(w & profile.STREMMA_WORDS))
    name = per_name or name
    if not field_name or not name:
        raise ToolError("The irrigation data has no recognisable field or water field. Set it in the registry's roles.")

    found = defaultdict(list)
    status = configured(loaded, "status")
    incomplete = set()
    for row in _rows(loaded):
        year, field_id = year_of(loaded, row), key_text(cell(loaded, field_name, row))
        if status and str(cell(loaded, status, row)).lower() != "complete":
            incomplete.add((key_text(cell(loaded, project, row)) if use_project else "", field_id, year))
            continue
        value = cell(loaded, name, row)
        amounts = value if isinstance(value, list) else [value]
        amounts = [v for v in amounts if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0]
        if year is None or not field_id or not amounts:
            continue
        found[(key_text(cell(loaded, project, row)) if use_project else "", field_id, year)].append(sum(amounts))

    seasonal = bool(tokens(profile.last_name(name)) & TOTAL_WORDS) and not events

    def combine(values: list[float]) -> float:
        if per_name:
            return median(values)
        # A season total repeated on every row counts once; single events add up.
        return values[0] if seasonal and len(set(values)) == 1 else sum(values)

    return {key: combine(v) for key, v in found.items()}, {
        "per_area": bool(per_name),
        "incomplete": incomplete,
        "water_unit": "m³" if water_in_cubic_metres(loaded, name) else "unit not stated",
    }


def _local_names(loaded: Loaded) -> dict[str, str]:
    """{crop: its name in the data's own language}, where the registry names that field."""
    local, name = configured(loaded, "crop_local"), crop_column(loaded)
    if not local or not name:
        return {}
    seen: dict = defaultdict(lambda: defaultdict(int))
    for row in range(loaded.table.rows):
        crop, other = cell(loaded, name, row), cell(loaded, local, row)
        if crop is not None and other is not None:
            seen[str(crop).strip()][str(other).strip()] += 1
    return {crop: _display_name(loaded, max(names, key=names.get)) for crop, names in seen.items()}


def _display_name(loaded: Loaded, name: str) -> str:
    """'ΜΗΛΑ' -> 'Μήλα'. Accents come from the registry; an unlisted name is only lower-cased."""
    known = loaded.dataset.roles.get("crop_names") or {}
    if name in known:
        return str(known[name])
    return name.capitalize() if name.isupper() else name


def _plain(text: str) -> str:
    """Without case or accents, for matching a name that was asked for."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


# --- The tool ----------------------------------------------------------------


def _finding(crop: str, fields: int, r: float | None, area: str) -> str:
    per = f"per {area}" if area == "stremma" else "per unit of area"
    if fields < MIN_FIELDS:
        return (f"In this data there are too few {crop} fields ({fields}, at least {MIN_FIELDS} are needed) "
                "to say whether allocated water and yield go together.")
    if r is None:
        return f"In this data the {crop} fields do not differ enough to compare allocated water and yield."
    if strength(r) == "none":
        return (f"In this data, {crop} fields that were allocated more water {per} did not consistently yield more or less "
                f"(no clear link, {fields} fields).")
    more = "more" if r > 0 else "less"
    if strength(r) == "weak":
        return (f"In this data, {crop} fields that were allocated more water {per} showed only a weak tendency to yield {more} "
                f"({fields} fields), which could easily be chance.")
    return f"In this data, {crop} fields that were allocated more water {per} tended to yield {more} ({strength(r)} link, {fields} fields)."


def _trend(item: dict) -> str:
    if item["strength"] == "too few fields":
        return "too few fields to say"
    if item["direction"] is None:
        return "no clear link"
    more = "more" if item["spearman"] > 0 else "less"
    if item["strength"] == "weak":
        return f"weak tendency to yield {more}, which could be chance"
    return f"tended to yield {more} ({item['strength']} link)"


def _answer_line(results: list[dict], crop_asked: str | None) -> str:
    """One line across all crops; a single crop only when it was asked for."""
    if crop_asked:
        return results[0]["finding"]
    judged = [item for item in results if item["strength"] != "too few fields"]
    if not judged:
        return "In this data there are too few fields per crop to say whether more allocated water went with higher yield."
    clear = [item for item in judged if item["strength"] in ("moderate", "strong")]
    more = sum(item["spearman"] > 0 for item in clear)
    if 2 * more > len(judged):
        return "In this data, in most crops, more allocated water went with higher yield."
    if 2 * more == len(judged):
        return "In this data, more allocated water went with higher yield in some crops and not in others."
    return "In this data, in most crops, more allocated water did not go with higher yield."


def within_fields(crop: str, points: dict) -> dict:
    """Year-to-year changes: each season against its own field's mean, so that a field's
    size or soil does not drive the result."""
    water, crop_yield, fields = [], [], 0
    for cases in points.values():
        if len(cases) < 2:
            continue
        fields += 1
        mean_water = sum(w for w, _ in cases) / len(cases)
        mean_yield = sum(y for _, y in cases) / len(cases)
        water += [w - mean_water for w, _ in cases]
        crop_yield += [y - mean_yield for _, y in cases]
    r = spearman(water, crop_yield) if fields >= MIN_FIELDS else None
    if fields < MIN_FIELDS:
        finding = (f"Within fields, in this data, too few {crop} fields ({fields}) have two or more seasons "
                   "to compare their years.")
    elif r is None or strength(r) == "none":
        finding = (f"Within the same field, in this data, {crop} seasons with more allocated water than usual did not "
                   "consistently yield more or less.")
    else:
        finding = (f"Within the same field, in this data, {crop} seasons with more allocated water than usual tended to "
                   f"yield {'more' if r > 0 else 'less'} ({strength(r)} link).")
    return {"fields": fields, "field_seasons": len(water), "spearman": None if r is None else round(r, 2),
            "strength": "too few fields" if fields < MIN_FIELDS else "none" if r is None else strength(r),
            "finding": finding}


def _crop_facts(
    crop: str, points: dict, area_unit: str, factors: dict, yield_unit: str, field_years: int,
    in_cubic_metres_per_stremma: bool,
) -> dict:
    """`points`: {(project, field): [(water per area, yield per area), ...]} for one crop."""
    per_field = {
        key: (median(w for w, _ in cases), median(y for _, y in cases)) for key, cases in sorted(points.items())
    }
    water = [w for w, _ in per_field.values()]
    crop_yield = [y for _, y in per_field.values()]
    r = spearman(water, crop_yield) if len(per_field) >= MIN_FIELDS else None

    def tonnes(value: float) -> float | None:
        converted = profile.convert(value, "kg/stremma", factors) if yield_unit == "kg per stremma" else None
        return round(converted[0], 2) if converted else None

    def per_hectare(value: float) -> float | None:
        """Water in m³ per stremma as m³ per hectare."""
        hectares = profile.convert(1, "stremma", factors) if in_cubic_metres_per_stremma else None
        return round(value / hectares[0]) if hectares and hectares[0] else None

    ordered = sorted(per_field, key=lambda k: per_field[k][0])
    chosen = dict.fromkeys([ordered[0], ordered[len(ordered) // 2], ordered[-1]])
    return {
        "crop": crop,
        "within_fields": within_fields(crop, points),
        "fields": len(per_field),
        "field_years": field_years,
        "median_water_per_area": round(median(water), 1),
        "median_water_m3_per_ha": per_hectare(median(water)),
        "median_yield_per_area": round(median(crop_yield), 1),
        "median_yield_t_per_ha": tonnes(median(crop_yield)),
        "spearman": None if r is None else round(r, 2),
        "strength": "too few fields" if len(per_field) < MIN_FIELDS else "none" if r is None else strength(r),
        "direction": None if r is None or strength(r) == "none" else "more allocated water, more yield" if r > 0
        else "more allocated water, less yield",
        "finding": _finding(crop, len(per_field), r, area_unit),
        "example_fields": [
            {"field": key[1], "water_per_area": round(per_field[key][0], 1),
             "water_m3_per_ha": per_hectare(per_field[key][0]),
             "yield_per_area": round(per_field[key][1], 1), "yield_t_per_ha": tonnes(per_field[key][1])}
            for key in list(chosen)[:EXAMPLES]
        ],
    }


@tool
def water_vs_yield(session: Session, crop: str | None = None, year: int | str | None = None) -> dict:
    yields_data, water_data = session.load(YIELD), session.load(IRRIGATION)
    unavailable = [name for name, one in (("yield", yields_data), ("irrigation", water_data)) if not one.ok]
    if unavailable:
        return {"available": False, "crops": [],
                "note": f"The {' and '.join(unavailable)} data is not available, so water and yield cannot be compared."}
    if year not in (None, ""):
        try:
            year = int(year)
        except (TypeError, ValueError):
            raise ToolError(f"Unknown year {year!r}.") from None
    else:
        year = None

    use_project = bool(project_column(yields_data) and project_column(water_data))
    yields, yield_how = read_yields(yields_data, use_project)
    water, water_how = read_water(water_data, use_project)

    years = sorted({key[2] for key in yields} & {key[2] for key in water})
    if year is not None and year not in years:
        raise ToolError(f"Year {year} is not in both datasets. They share: {', '.join(map(str, years)) or 'none'}.")
    crops = sorted({c for by_crop in yields.values() for c in by_crop})
    wanted = None
    if crop and str(crop).strip():
        text = str(crop).strip().lower()
        wanted = next((c for c in crops if c.lower() == text), None) or next(
            (c for c in crops if text in c.lower() or c.lower() in text), None)
        if wanted is None:  # asked by the name in the data's own language
            local = _local_names(yields_data)
            wanted = next((c for c, name in local.items() if _plain(name) == _plain(text) and c in crops), None)
        if wanted is None:
            raise ToolError(f"No crop {crop!r} in the data. It has: {', '.join(crops)}.")

    asked = {
        key: by_crop for key, by_crop in yields.items()
        if (year is None or key[2] == year) and (wanted is None or wanted in by_crop)
    }
    all_fields = {key[:2] for key in asked}
    matched_fields, matched_years, mixed, no_area = set(), 0, 0, 0
    points, counts = defaultdict(lambda: defaultdict(list)), defaultdict(int)
    for key, by_crop in asked.items():
        if key not in water:
            continue
        if len(by_crop) > 1:  # one field, one year, two crops: the water cannot be split
            mixed += 1
            continue
        (name, (per_yield, area)), = by_crop.items()
        if water_how["per_area"]:
            per_water = water[key]
        elif area:
            per_water = water[key] / area
        else:
            no_area += 1
            continue
        points[name][key[:2]].append((per_water, per_yield))
        counts[name] += 1
        matched_fields.add(key[:2])
        matched_years += 1

    area_unit = yield_how["area_unit"]
    factors = yields_data.dataset.conversions
    water_unit = water_how["water_unit"]
    cubic_per_stremma = water_unit == "m³" and area_unit == "stremma"
    results = [
        _crop_facts(name, points[name], area_unit, factors, yield_how["yield_unit"], counts[name], cubic_per_stremma)
        for name in sorted(points) if wanted in (None, name)
    ]
    local = _local_names(yields_data)
    for item in results:
        item["crop_el"] = local.get(item["crop"])
    results.sort(key=lambda item: (-item["fields"], item["crop"]))  # main crops first
    for item in results:
        item["trend"] = _trend(item)
    caveats = ["A link in this data does not show that one thing causes the other: soil, weather and farming "
               "practice also differ between fields."]
    if "incomplete" in water_how and water_how["incomplete"]:
        left = len(water_how["incomplete"] & set(asked))
        caveats.append(f"Only complete irrigation seasons are used; {left} field-years with an incomplete one were left out.")
    caveats += [str(c) for c in water_data.dataset.caveats]
    if mixed:
        caveats.append(f"{mixed} field-years with more than one crop were left out.")
    if no_area:
        caveats.append(f"{no_area} field-years without a field area were left out.")
    return {
        "available": True,
        "crop_asked": wanted,
        "year_asked": year,
        "years_used": [year] if year is not None else years,
        "fields_in_yield_data": len(all_fields),
        "fields_matched": len(matched_fields),
        "match_rate_percent": round(100 * len(matched_fields) / len(all_fields), 1) if all_fields else 0,
        "field_years_matched": matched_years,
        "water_unit": f"{water_unit} per {area_unit}" if water_unit == "m³" else water_unit,
        "yield_unit": yield_how["yield_unit"],
        "answer_line": _answer_line(results, wanted) if results else "",
        "main_crops": [item["crop"] for item in results[:MAIN_CROPS]],
        "crops": results,
        "method": "Each field's median over the matched years; Spearman rank correlation across fields.",
        "caveats": caveats,
        "note": "" if results else "No field-year appears in both the yield and the irrigation data.",
    }
