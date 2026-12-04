"""The number guard: an answer may only contain numbers that are in the facts.

A number is accepted when it equals a fact rounded to 0, 1 or 2 decimals or is
within 1% of one. Whole numbers 0 to 10, 12, 24, 60, 100, 1,000 and years 1990
to 2035 are always allowed, as are dates and times that the facts hold. Digits
inside dataset ids, other identifiers from the facts, pollutant names and the
sources line are not read as numbers.
"""

import re

ALWAYS = {*range(11), 12, 24, 60, 100, 1000}
YEARS = range(1990, 2036)

SOURCE_HEADINGS = ("sources", "source", "viri", "vir", "surse", "sursa", "sursă", "πηγές", "πηγή", "πηγες", "πηγη")
SOURCE_LINE = re.compile(rf"^[\s*_#>-]*(?:{'|'.join(SOURCE_HEADINGS)})\b[^:\n]{{0,20}}:.*$", re.IGNORECASE | re.MULTILINE)
POLLUTANTS = re.compile(r"(?<![A-Za-z])(?:PM\s?[-_]?(?:10|2[.,]5|1[.,]0|1)|NO2|CO2|SO2|O3)(?![0-9])", re.IGNORECASE)
IDENTIFIER = re.compile(r"(?<!\w)[^\W\d_][\w-]*\d[\w-]*")

NAME_KEYS = re.compile(r"name|station|sensor|field|group|street|district|label")

GROUP_SPACES = " \u00a0\u202f\u2009"
NUMBER = re.compile(
    rf"(?<![0-9.,])(?:[0-9]{{1,3}}(?:[{GROUP_SPACES}][0-9]{{3}}(?![0-9]))+(?:[.,][0-9]+)?"
    r"|[0-9]+(?:[.,][0-9]+)*)"
)

MONTHS = (  # stems in English, Slovenian, Romanian and Greek
    ("january", "januar", "ianuarie", "ιανουαρ"), ("february", "februar", "februarie", "φεβρουαρ"),
    ("march", "marec", "marc", "martie", "μαρτ", "μάρτ"), ("april", "aprilie", "απριλ", "απρίλ"),
    ("may", "maj", "mai", "μαΐ", "μαι", "μάι"), ("june", "junij", "iunie", "ιουν", "ιούν"),
    ("july", "julij", "iulie", "ιουλ", "ιούλ"), ("august", "avgust", "αυγούστ", "αυγουστ", "αύγουστ"),
    ("september", "septemb", "septembrie", "σεπτεμβρ"), ("october", "oktob", "octombrie", "οκτωβρ"),
    ("november", "novemb", "noiembrie", "νοεμβρ"), ("december", "decemb", "decembrie", "δεκεμβρ"),
)
MONTH_WORDS = "|".join(sorted((s for stems in MONTHS for s in stems), key=len, reverse=True))
WRITTEN_DATE = re.compile(
    rf"(?<![0-9.,])([0-9]{{1,2}})(?:\s?[–-]\s?([0-9]{{1,2}}))?(?:\.|st|nd|rd|th|η|ης)?\s+({MONTH_WORDS})\w*",
    re.IGNORECASE,
)
ISO_DATE = re.compile(r"(?<![0-9])((?:19|20)[0-9]{2})-([0-9]{2})-([0-9]{2})")
DOTTED_DATE = re.compile(r"(?<![0-9.,])([0-9]{1,2})\s?[./]\s?([0-9]{1,2})\s?[./]\s?((?:19|20)[0-9]{2})")
CLOCK = re.compile(r"(?<![0-9:])([0-2]?[0-9]):([0-5][0-9])(?::[0-5][0-9](?:\.[0-9]+)?)?(?![0-9])")


def _month(word: str) -> int:
    word = word.lower()
    found = [(len(s), i) for i, stems in enumerate(MONTHS, 1) for s in stems if word.startswith(s)]
    return max(found)[1]


def strip_sources(text: str) -> str:
    """Without any sources line: the code writes that one."""
    return SOURCE_LINE.sub("", text).strip()


def readings(token: str, lang: str) -> list[float]:
    """What the written number may mean in this language."""
    token = re.sub(rf"[{GROUP_SPACES}]", "", token)
    group, decimal = (",", ".") if lang == "en" else (".", ",")
    for mark, other in ((group, decimal), (decimal, group)):
        # `mark` groups thousands, `other` is the decimal mark.
        pattern = rf"[0-9]{{1,3}}(?:{re.escape(mark)}[0-9]{{3}})+(?:{re.escape(other)}[0-9]+)?"
        if mark == group and re.fullmatch(pattern, token):
            return [float(token.replace(mark, "").replace(other, "."))]
    if re.fullmatch(r"[0-9]+", token):
        return [float(token)]
    if re.fullmatch(rf"[0-9]+{re.escape(decimal)}[0-9]+", token):
        return [float(token.replace(decimal, "."))]
    if lang != "en" and re.fullmatch(r"[0-9]+\.[0-9]+", token):  # an English-style decimal
        return [float(token)]
    return []


class Facts:
    """The numbers, dates, times and identifiers that an answer may repeat."""

    def __init__(self, facts):
        self.numbers: set[float] = set()
        self.dates: set[tuple[int, int]] = set()  # (day, month)
        self.times: set[tuple[int, int]] = set()
        self.identifiers: set[str] = set()
        self.ids: set[str] = set()
        self.names: set[str] = set()  # names with digits, such as "Stația 4"
        self._walk(facts)

    def _walk(self, value, key: str = "") -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            self.numbers.add(abs(float(value)))
        elif isinstance(value, str):
            if key in ("dataset_id", "id") and value:
                self.ids.add(value)
            if NAME_KEYS.search(key) and len(value) <= 80 and re.search(r"[0-9]", value) and re.search(r"[^\W\d_]", value):
                self.names.add(value)
            self._text(value)
        elif isinstance(value, dict):
            for name, item in value.items():
                self._text(str(name))
                self._walk(item, str(name))
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                self._walk(item, key)

    def _text(self, text: str) -> None:
        self.identifiers.update(t.lower() for t in IDENTIFIER.findall(text))
        text = POLLUTANTS.sub(" ", text)
        for year, month, day in ISO_DATE.findall(text):
            self.dates.add((int(day), int(month)))
            self.numbers.add(float(year))
        text = ISO_DATE.sub(" ", text)
        for first, second, word in WRITTEN_DATE.findall(text):
            self.dates.update((int(d), _month(word)) for d in (first, second) if d)
        text = WRITTEN_DATE.sub(" ", text)
        for hour, minute in CLOCK.findall(text):
            self.times.add((int(hour), int(minute)))
        text = CLOCK.sub(" ", text)
        for token in NUMBER.findall(text):
            self.numbers.update(readings(token, "en"))

    def holds(self, value: float) -> bool:
        if value.is_integer() and (value in ALWAYS or int(value) in YEARS):
            return True
        for fact in self.numbers:
            if any(abs(value - round(fact, d)) < 1e-9 for d in (0, 1, 2)) or abs(value - fact) <= 0.01 * fact:
                return True
        return False


def check(answer: str, facts, lang: str = "en", dataset_ids=()) -> list[str]:
    """The numbers in the answer that the facts do not hold, as written. Empty means accepted."""
    known = facts if isinstance(facts, Facts) else Facts(facts)
    text = strip_sources(answer)
    for name in sorted({*known.ids, *dataset_ids}, key=len, reverse=True):
        if re.search(r"[-_0-9]", name):
            text = text.replace(name, " ")
    for name in sorted(known.names, key=len, reverse=True):
        # Taken out whole, so that its digits do not run into the next figure.
        text = re.sub(rf"(?<!\w){re.escape(name)}(?![0-9]|[.,][0-9])", " ", text)
    text = POLLUTANTS.sub(" ", text)
    text = IDENTIFIER.sub(lambda m: " " if m.group().lower() in known.identifiers else m.group(), text)
    rejected: list[str] = []

    def dated(match, pairs) -> str:
        if all(pair in known.dates for pair in pairs):
            return " "
        rejected.append(match.group().strip())
        return " "

    text = ISO_DATE.sub(lambda m: dated(m, [(int(m[3]), int(m[2]))]), text)
    text = DOTTED_DATE.sub(lambda m: dated(m, [(int(m[1]), int(m[2]))]), text)
    text = WRITTEN_DATE.sub(lambda m: dated(m, [(int(d), _month(m[3])) for d in (m[1], m[2]) if d]), text)
    text = CLOCK.sub(lambda m: " " if (int(m[1]), int(m[2])) in known.times else m.group().replace(":", " "), text)

    # A superscript or a unit such as m3 is not a figure: those digits are all small.
    for match in NUMBER.finditer(text):
        token = match.group()
        values = readings(token, lang)
        if not values or not all(known.holds(v) for v in values):
            rejected.append(token)
    return list(dict.fromkeys(rejected))
