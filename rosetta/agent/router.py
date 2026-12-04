"""A keyword router in the four languages: which tool, with which arguments.

It is used with no LLM, and when the LLM's answer cannot be used. Matching
ignores case and accents; each keyword is the start of a word. The Slovenian,
Romanian and Greek keywords are drafts, not checked by native speakers.
"""

import re
import unicodedata


def fold(text: str) -> str:
    plain = unicodedata.normalize("NFD", str(text).lower())
    return "".join(c for c in plain if not unicodedata.combining(c)).replace("ς", "σ")


def _words(*stems: str) -> re.Pattern:
    """Matches a word that starts with any stem; a stem ending in $ is the whole word."""
    parts = [re.escape(fold(s[:-1])) + r"\b" if s.endswith("$") else re.escape(fold(s)) for s in stems]
    return re.compile(r"\b(?:" + "|".join(parts) + ")")


USAGE = _words("my data", "used$", "usage", "who used", "who asked", "uporabljen", "uporabljal", "uporaba",
               "folosit", "utilizat", "utilizare", "χρησιμοποι", "χρήση")
CATALOGUE = _words("which datasets", "what datasets", "list the datasets", "list datasets", "what data do",
                   "which data do", "katere podatke", "kateri nabori", "ce seturi", "ce date aveti",
                   "ποια σύνολα", "ποια δεδομένα")
CONTENTS = _words("what is in", "what's in", "what does", "describe", "data card", "kaj je v", "kaj vsebuje", "opiši",
                  "ce conține", "ce este în", "descrie", "τι περιέχει", "τι υπάρχει στ", "περίγραψ")
TRUST = _words("trust", "reliab", "data quality", "quality of the", "quality problem", "gaps", "zaupa", "zanesljiv",
               "kakovost podatkov", "luknje", "încredere", "fiabil", "calitatea datelor", "lipsuri",
               "εμπιστ", "αξιόπιστ", "ποιότητα των δεδομένων", "κενά")
COMPARE = _words("compar", "versus", "vs$", "side by side", "primerja", "primerjav", "σύγκρι", "συγκρί", "σε σχέση με")
AIR = _words("air$", "pollut", "pm10", "pm2", "particle", "smog", "zrak", "onesnaž", "delc", "aer", "polua",
             "particul", "αέρα", "αέρας", "ρύπαν", "σωματίδ", "ατμόσφαιρ")
WATER = _words("water", "irrigat", "yield", "harvest", "crop", "vod", "namaka", "pridel", "apă", "apa$",
               "irigat", "irigaț", "irigare", "recolt", "producți", "randament", "νερό", "νερου", "άρδευ",
               "ποτίστ", "απόδοσ", "απέδωσ", "παραγωγ", "σοδειά")
SOIL = _words("soil", "weather", "temperature", "humidity", "moisture", "tla$", "tleh", "temperatur", "vlag",
              "vlaž", "vreme", "sol$", "solului", "umidit", "vremea", "έδαφο", "εδάφ", "θερμοκρασ", "υγρασ", "καιρ")
BIKE = _words("bike", "bicycl", "cycl", "kolo$", "koles", "biciclet", "ποδήλατ")
PARKING = _words("park$", "parking", "car park", "parkir", "parca", "parchez", "parcare", "parcări",
                 "παρκ", "στάθμευσ", "σταθμεύ")
VEHICLES = _words("bus$", "buses", "tram", "vehicle", "public transport", "avtobus", "vozil", "autobuz",
                  "trolley", "trolej", "troleibuz", "τρόλε",
                  "tramvai", "vehicul", "λεωφορεί", "όχημα", "οχήματ")
TRAFFIC = _words("traffic", "promet", "trafic", "κίνηση", "κυκλοφορ")

SLOVENIAN_CITY = _words("murska", "sobot", "sloveni", "μούρσκα", "σόμποτα", "σλοβενί")
ROMANIAN_CITY = _words("cluj", "romania$", "româniei", "κλουζ", "ρουμανί")
GREEK_PLACE = _words("greece", "greek", "grčij", "grecia", "greciei", "ελλάδ", "kozani", "κοζάν", "patras", "πάτρα",
                     "volos", "βόλο")
DEFAULT_CITY = {"sl": "murska-sobota", "ro": "cluj", "el": "greece", "en": "murska-sobota"}

CROPS = {
    "cotton": _words("cotton", "bombaž", "bumbac", "βαμβάκ", "βαμβακ"),
    "maize": _words("maize", "corn$", "koruz", "porumb", "καλαμπόκ", "αραβόσιτ"),
    "wheat": _words("wheat", "pšenic", "grâu", "σιτάρ", "σίτου"),
}
YESTERDAY = _words("yesterday", "včeraj", "ieri", "χθες", "χτες")
TODAY = _words("today", "danes", "astăzi", "azi$", "σήμερα")

RAIN = _words("rain", "dež", "deževal", "ploaie", "ploi", "plouat", "βροχ", "έβρεξ")

SOIL_TYPES = (
    ("RAINMM", RAIN),
    ("soil_moisture", _words("moisture", "humidity", "vlag", "vlaž", "umidit", "υγρασ")),
    ("soil_temperature", _words("soil temperature", "temperatura tal", "temperatura solului", "θερμοκρασία εδάφους",
                                "θερμοκρασία του εδάφους")),
    ("air_temperature", _words("temperatur", "θερμοκρασ")),
)

# Which dataset a question about "a dataset" means: the first pattern that fits.
NAMED = (
    ("moms-city-districts", _words("district", "četrt", "cartier", "συνοικ")),
    ("moms-streets", _words("street", "ulic", "străzi", "stradă", "δρόμ", "οδοί")),
    ("moms-settlements", _words("settlement", "naselj", "localități", "οικισμ")),
    ("cluj-parking", PARKING),
    ("ctp-cluj-live-vehicle-positions", VEHICLES),
    ("gr-irrigation", _words("irrigat", "namaka", "irigat", "irigaț", "irigare", "άρδευ")),
    ("gr-soil-weather", SOIL),
    ("gr-crop-yield", _words("yield", "crop", "pridel", "recolt", "randament", "απόδοσ", "παραγωγ", "σοδειά")),
)


def city(folded: str, lang: str) -> str | None:
    slovenian, romanian = SLOVENIAN_CITY.search(folded), ROMANIAN_CITY.search(folded)
    if slovenian and not romanian:
        return "murska-sobota"
    if romanian and not slovenian:
        return "cluj"
    return None


def names_a_place(question: str) -> bool:
    folded = fold(question)
    return any(p.search(folded) for p in (SLOVENIAN_CITY, ROMANIAN_CITY, GREEK_PLACE))


def default_city(lang: str, greek_air: bool = True) -> str:
    """The pilot of the selected language, for an air question that names no city."""
    city_ = DEFAULT_CITY.get(lang, "murska-sobota")
    return "murska-sobota" if city_ == "greece" and not greek_air else city_


def dataset(question: str, lang: str) -> str | None:
    """The dataset a question names, by its id or by what it holds."""
    folded = fold(question)
    where = city(folded, lang) or {"sl": "murska-sobota", "ro": "cluj"}.get(lang)
    for name in ("moms-air-qualkity-measurements", "moms-get-geo",
                 "moms-traffic-count", "bike-hire-docking-stations", "ctp-cluj-live-vehicle-positions",
                 "cluj-airquality-history", "cluj-parking", "clujbike-stations", "moms-city-districts",
                 "moms-streets", "moms-settlements", "gr-crop-yield", "gr-irrigation", "gr-soil-weather",
                 "gr-air-quality-v2"):
        if name in folded:
            return name
    if BIKE.search(folded):
        return "clujbike-stations" if where == "cluj" else "bike-hire-docking-stations"
    if AIR.search(folded):
        return "cluj-airquality-history" if where == "cluj" else "moms-air-qualkity-measurements"
    if TRAFFIC.search(folded):
        return "moms-traffic-count"
    return next((name for name, pattern in NAMED if pattern.search(folded)), None)


def _period(folded: str) -> str | None:
    if YESTERDAY.search(folded):
        return "yesterday"
    if TODAY.search(folded):
        return "today"
    year = re.search(r"\b(20[0-3][0-9])\b", folded)
    return year.group(1) if year else None


VEHICLE_TYPES = (  # GTFS route_type, TO CONFIRM
    ("11", _words("trolley", "trolej", "troleibuz", "τρόλε")),
    ("3", _words("bus$", "buses", "avtobus", "autobuz", "λεωφορεί")),
    ("0", _words("tram", "τραμ")),
)
WHEELCHAIR = _words("wheelchair", "invalidsk", "scaun rulant", "fotoliu rulant", "αμαξίδι", "αναπηρικ")
ROUTE_NUMBER = re.compile(r"\b(?:route|line|linij\w*|linia|traseul|γραμμη)\s*(\d+)")
POINT = re.compile(r"-?\d{1,2}\.\d+\s*,\s*-?\d{1,3}\.\d+")


RUNNING = _words("running", "in service", "circul", "vozi$", "vozijo", "κυκλοφορουν", "κυκλοφορει", "σε υπηρεσια")


def _vehicle_query(folded: str) -> dict:
    where = []
    code = next((c for c, pattern in VEHICLE_TYPES if pattern.search(folded)), None)
    if code:
        where.append({"field": "vehicle_type", "op": "=", "value": code})
    if WHEELCHAIR.search(folded):
        where.append({"field": "wheelchair_accessible", "op": "=", "value": "WHEELCHAIR_ACCESSIBLE"})
    elif BIKE.search(folded):
        where.append({"field": "bike_accessible", "op": "=", "value": "BIKE_ACCESSIBLE"})
    number = ROUTE_NUMBER.search(folded)
    if number:
        where.append({"field": "route_id", "op": "=", "value": number[1]})
    if RUNNING.search(folded) and not number:
        where.append({"field": "route_id", "op": "is_set", "value": ""})
    arguments = {"dataset_id": "ctp-cluj-live-vehicle-positions", "aggregate": "count"}
    if where:
        arguments["where"] = where
    point = POINT.search(folded)
    if point:
        arguments["near"] = point[0]
    return arguments


def route(question: str, lang: str = "en") -> tuple[str | None, dict]:
    """(tool name, arguments), or (None, {}) when no keyword fits."""
    folded = fold(question)
    period = _period(folded)
    with_period = {"period": period} if period else {}
    where = city(folded, lang)
    both = bool(SLOVENIAN_CITY.search(folded) and ROMANIAN_CITY.search(folded))
    named = dataset(question, lang)
    about = {"dataset_id": named} if named else {}

    if USAGE.search(folded):
        return "dataset_usage", about
    if CATALOGUE.search(folded):
        return "list_datasets", {}
    if CONTENTS.search(folded) and not COMPARE.search(folded):
        return ("data_card", about) if named else ("list_datasets", {})
    if TRUST.search(folded):
        return ("quality_check", about) if named else ("list_datasets", {})
    if VEHICLES.search(folded) and not AIR.search(folded):
        return "query_dataset", _vehicle_query(folded)
    if BIKE.search(folded) and (both or COMPARE.search(folded)):
        return "compare_bikes", {}
    if AIR.search(folded):
        if both or (COMPARE.search(folded) and not where):
            return "compare_air", with_period
        if not where:
            where = "greece" if GREEK_PLACE.search(folded) else default_city(lang)
        return "explain_air", {"city": where, **with_period}
    if PARKING.search(folded) or BIKE.search(folded):
        if where == "murska-sobota":
            return "compare_bikes", {"city": "murska-sobota"}
        return "mobility_now", {}
    if WATER.search(folded) and not (SOIL.search(folded) and not re.search(r"\b20[0-3][0-9]\b", folded)):
        crop = next((name for name, pattern in CROPS.items() if pattern.search(folded)), None)
        arguments = {"crop": crop} if crop else {}
        if period and period.isdigit():
            arguments["year"] = int(period)
        return "water_vs_yield", arguments
    if RAIN.search(folded) and not AIR.search(folded):
        return "query_dataset", {"dataset_id": "gr-soil-weather", "measure": "RAINMM", "aggregate": "sum",
                                 **with_period}
    if SOIL.search(folded):
        kind = next((name for name, pattern in SOIL_TYPES if pattern.search(folded)), "soil_moisture")
        return "query_dataset", {"dataset_id": "gr-soil-weather", "measure": kind, "aggregate": "mean", **with_period}
    if TRAFFIC.search(folded):
        return "query_dataset", {"dataset_id": "moms-traffic-count", "measure": "count", "aggregate": "mean",
                                 **with_period}
    if CROPS["cotton"].search(folded) or CROPS["maize"].search(folded) or CROPS["wheat"].search(folded):
        return "water_vs_yield", {}
    return None, {}
