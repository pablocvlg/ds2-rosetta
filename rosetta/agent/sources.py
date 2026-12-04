"""Which of the datasets a tool loaded the final answer actually used.

Decided by code from the answer's text: a result none of whose figures the
answer quotes is dropped, and so are context datasets (places, traffic counts,
the Greek column) whose facts the answer does not mention.
"""

from rosetta.agent import guard, router

UNCOUNTED = ("list_datasets", "dataset_usage")  # their sources line does not name datasets one by one


def _figures(text: str, result: dict, lang_ids: set) -> set[str]:
    """The answer's figures that this result's facts hold."""
    everything = set(guard.check(text, {}, "en", lang_ids))
    return everything - set(guard.check(text, result["facts"], "en", lang_ids))


def _results_used(results: list[dict], text: str) -> list[dict]:
    """The fewest results that account for every figure; all of them if there is no figure to go by."""
    data = [r for r in results if r["tool"] not in UNCOUNTED and r["sources"]]
    if len(data) < 2:
        return results
    ids = {s["dataset_id"] for r in data for s in r["sources"]}
    held = [_figures(text, r, ids) for r in data]
    chosen, left = [], set().union(*held)
    while left:
        best = max(range(len(data)), key=lambda i: len(held[i] & left))
        chosen.append(best)
        left -= held[best]
    if not chosen:
        return results
    return [r for r in results if r["tool"] in UNCOUNTED or any(r is data[i] for i in chosen)]


def _mentions(text: str, *names) -> bool:
    folded = router.fold(text)
    return any(name and router.fold(name) in folded for name in names)


def _context_used(result: dict, text: str) -> list[dict]:
    facts, folded = result["facts"], router.fold(text)
    drop = set()
    if result["tool"] == "explain_air" and facts.get("available"):
        places = [facts.get("worst_place") or {}, *facts.get("sensors", []), facts["pm10"].get("max_place") or {}]
        district = _mentions(text, *(p.get("district") for p in places))
        street = _mentions(text, *(p.get("street") for p in places))
        counter = ((facts["worst_place"] or {}).get("nearest_traffic_counter") or {}).get("name")
        traffic = bool(router.TRAFFIC.search(folded)) or _mentions(text, counter)
        if not district:
            drop.add("moms-city-districts")
        if not street:
            drop.add("moms-streets")
        if not traffic:
            drop.add("moms-traffic-count")
        if not (district or street or _mentions(text, counter)):
            drop.add("moms-get-geo")
    if result["tool"] == "compare_air" and not router.GREEK_PLACE.search(folded):
        drop.add("gr-air-quality-v2")
    # An unavailable dataset stays listed when the answer names it or has nothing else to show.
    kept = [s for s in result["sources"]
            if s["dataset_id"] not in drop
            and (s["status"] != "unavailable" or result["status"] != "ok" or facts.get("available") is False
                 or s["dataset_id"] in text)]
    return kept


def used(results: list[dict], text: str) -> list[dict]:
    """`results` with only the sources behind `text`."""
    return [{**r, "sources": _context_used(r, text)} for r in _results_used(results, text)]
