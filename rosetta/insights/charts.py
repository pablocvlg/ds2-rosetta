"""The numbers behind the charts and headline figures. The page only draws them."""

from collections import defaultdict
from datetime import date, timedelta

from rosetta.insights import air, mobility
from rosetta.insights.common import Session, mean, r1, tool

NO_DATA = "no data"


def _series(day_values: dict[date, float]) -> list[dict]:
    return [{"date": day.isoformat(), "value": r1(value)} for day, value in sorted(day_values.items())]


@tool
def daily_air(session: Session) -> dict:
    """Daily PM10 per city, over the same days as compare_air."""
    mine, other = air.load_both(session, None)
    limits = air.limits_for(mine, other)
    cities = []
    for key, loaded in (("murska-sobota", mine), ("cluj", other)):
        pm10 = air.series(loaded, "pm10")
        daily = air.city_daily(pm10.points) if pm10 else {}
        comparable = bool(pm10) and air.unit_status(pm10)[0]
        cities.append({"city": air.CITIES[key]["name"], "dataset_id": air.CITIES[key]["readings"],
                       "daily": daily, "comparable": comparable})
    shared = set(cities[0]["daily"]) & set(cities[1]["daily"])
    for city in cities:
        daily = {d: v for d, v in city.pop("daily").items() if not shared or d in shared}
        city["points"] = _series(daily)
        city["days"] = len(daily)
        city["mean"] = r1(mean(daily.values())) if daily else None
        # Values in another unit are not held against limits in µg/m³.
        for name, key in (("over_eu", "pm10_eu_daily_mean"), ("over_who", "pm10_who_24h")):
            counted = daily and city["comparable"] and key in limits
            city[name] = sum(v > limits[key] for v in daily.values()) if counted else None
    return {"cities": cities, "shared": bool(shared),
            "eu": limits.get("pm10_eu_daily_mean"), "who": limits.get("pm10_who_24h")}


@tool
def hourly_air(session: Session) -> dict:
    """Mean PM10 by hour of the day in Murska Sobota, over the weeks explain_air judges."""
    loaded = session.load(air.CITIES["murska-sobota"]["readings"])
    pm10 = air.series(loaded, "pm10")
    if pm10 is None or air.one_per_day(pm10.points):
        return {"hours": []}
    since = pm10.points[-1].moment.date() - timedelta(days=air.CAUSE_DAYS - 1)
    points = [p for p in pm10.points if p.moment.date() >= since]
    by_hour = defaultdict(list)
    for p in points:
        by_hour[p.moment.hour].append(p.value)
    hours = [{"hour": hour, "value": r1(mean(values))} for hour, values in sorted(by_hour.items())]
    return {"hours": hours, "from": points[0].moment.date().isoformat(), "to": points[-1].moment.date().isoformat(),
            "peak": max(hours, key=lambda h: h["value"]), "low": min(hours, key=lambda h: h["value"])}


@tool
def parking_now(session: Session) -> dict:
    """Free spaces in each Cluj car park; one that is not reporting is never 0."""
    loaded = session.load("cluj-parking")
    if not loaded.ok:
        return {"parks": [], "free_total": None}
    parks = [mobility._park(p) for p in mobility.places(loaded, mobility.parking_columns(loaded))]
    known = sorted((p for p in parks if p["free"] is not None), key=lambda p: (-p["free"], p["name"]))
    return {"parks": [{k: p[k] for k in ("name", "free", "capacity")} for p in known],
            "not_reporting": sorted(p["name"] for p in parks if p["free"] is None),
            "free_total": sum(p["free"] for p in known) if known else None,
            "reporting": len(known), "total": len(parks)}


@tool
def bikes_now(session: Session) -> dict:
    loaded = session.load("clujbike-stations")
    if not loaded.ok:
        return {"bikes": None}
    stations = [s for s in mobility.places(loaded, mobility.bike_columns(loaded)) if s.active]
    bikes = [s.values["bikes"] for s in stations if s.values.get("bikes") is not None]
    return {"bikes": sum(bikes) if bikes else None, "stations": len(stations)}


def all_charts(library) -> dict:
    return {"daily_air": daily_air(library), "hourly_air": hourly_air(library),
            "parking": parking_now(library), "bikes": bikes_now(library)}
