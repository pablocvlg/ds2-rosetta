"""How answers are worded: no internal words, and one number format.

Internal words are the code's own: "tool", "facts", "TO CONFIRM" and raw field
names. A model's answer holding one is asked for again; template text is
rewritten here. The Slovenian, Romanian and Greek word lists are drafts.
"""

import re

KNOWN_FIELDS = {"RAINMM": "rain (mm)", "WINDSPEEDKMH": "wind speed (km/h)"}
FIELD_NAME = re.compile(
    r"\b(?:[a-z]+(?:_[a-z0-9]+)+|[A-Z]+(?:_[A-Z]+)+|[a-z]{3,}[A-Z][A-Za-z0-9]*|" + "|".join(KNOWN_FIELDS) + r")\b"
    r"(?:\[\])?(?:\.[A-Za-z_]+)*"
)
UNCONFIRMED = re.compile(r"\bTO CONFIRM\b")
INTERNAL = re.compile(
    r"\b(?i:tools?|facts|orodj\w*|dejstva\w*|unealt\w*|unelte\w*|faptele|εργαλεί\w*|εργαλει\w*|γεγονότα)\b"
)
# 45.0 -> 45, in every language's decimal mark. "PM1.0" and versions are left alone.
ZERO_DECIMAL = {".": re.compile(r"(?<![\w.,])(\d+)\.0(?!\d|\.\d)"), ",": re.compile(r"(?<![\w.,])(\d+),0(?!\d|,\d)")}


VEHICLE_PHRASE = {  # drafts in sl, ro and el
    "en": ("{many} (type code {code} means {one} in the GTFS standard, not confirmed)",
           {"0": ("trams", "tram"), "3": ("buses", "bus"), "11": ("trolleybuses", "trolleybus")}),
    "ro": ("{many} (codul de tip {code} înseamnă {one} în standardul GTFS, neconfirmat)",
           {"0": ("tramvaie", "tramvai"), "3": ("autobuze", "autobuz"), "11": ("troleibuze", "troleibuz")}),
    "sl": ("{many} (koda vrste {code} po standardu GTFS pomeni {one}, ni potrjeno)",
           {"0": ("tramvaji", "tramvaj"), "3": ("avtobusi", "avtobus"), "11": ("trolejbusi", "trolejbus")}),
    "el": ("{many} (ο κωδικός τύπου {code} σημαίνει {one} στο πρότυπο GTFS, μη επιβεβαιωμένο)",
           {"0": ("τραμ", "τραμ"), "3": ("λεωφορεία", "λεωφορείο"), "11": ("τρόλεϊ", "τρόλεϊ")}),
}


def vehicle_words(code: str, lang: str = "en") -> str:
    phrase, names = VEHICLE_PHRASE.get(lang, VEHICLE_PHRASE["en"])
    many, one = names[code]
    return phrase.format(many=many, one=one, code=code)


def internal_words(text: str) -> list[str]:
    found = [m.group() for pattern in (INTERNAL, UNCONFIRMED, FIELD_NAME) for m in pattern.finditer(text)]
    return list(dict.fromkeys(found))


def _readable(match: re.Match) -> str:
    name = match.group()
    if name in KNOWN_FIELDS:
        return KNOWN_FIELDS[name]
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name.replace("[]", ""))
    return spaced.replace("_", " ").replace(".", " ").lower()


def plain(text: str) -> str:
    """Template text without internal words."""
    return FIELD_NAME.sub(_readable, UNCONFIRMED.sub("not confirmed", text))


def numbers(text: str, lang: str = "en") -> str:
    text = ZERO_DECIMAL["."].sub(r"\1", text)
    return text if lang == "en" else ZERO_DECIMAL[","].sub(r"\1", text)


def tidy(value):
    """Facts as they are worded: whole numbers without ".0", and "not confirmed"."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        return numbers(UNCONFIRMED.sub("not confirmed", value))
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [tidy(v) for v in value]
    return value
