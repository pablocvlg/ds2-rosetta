import pytest

from rosetta.agent.guard import check, strip_sources

FACTS = {
    "mean": 35.84, "total": 12345.6, "share": 46, "correlation": -0.38, "distance_m": 532, "t_per_ha": 4.17,
    "dataset_id": "moms-air-qualkity-measurements", "name": "SYN-AQ-5",
    "period_text": "3 December 2026", "from": "2026-11-06", "peak_hours_text": "18:00–23:00",
}


@pytest.mark.parametrize("lang, answer", [
    ("en", "The mean was 35.8 µg/m³ (about 36), total 12,345.6, 46% full, 532 m away, 4.17 t/ha."),
    ("sl", "Povprečje je bilo 35,8 µg/m³, skupaj 12.345,6, 46 % zasedeno, 532 m stran, 4,17 t/ha."),
    ("ro", "Media a fost 35,84 µg/m³, în total 12 345,6, 46% ocupat, la 532 m, 4,17 t/ha."),
    ("el", "Ο μέσος όρος ήταν 35,8 µg/m³, σύνολο 12\u00a0346, 46%, 532 μ. μακριά, 4,2 t/ha."),
    ("sl", "Skupaj 12\u202f346, korelacija −0,38."),
])
def test_facts_in_every_language(lang, answer):
    assert check(answer, FACTS, lang) == []


@pytest.mark.parametrize("lang, answer, bad", [
    ("en", "The mean was 41.5.", "41.5"),
    ("sl", "Povprečje je bilo 41,5.", "41,5"),
    ("ro", "Media a fost 41,5, deci 17% mai mult.", "41,5"),
    ("el", "Ο μέσος όρος ήταν 41,5.", "41,5"),
    ("en", "That is 0.5 km away.", "0.5"),
    ("en", "Sensor SYN-AQ-97 was worst.", "97"),
    ("sl", "Razdalja je 5.320 m.", "5.320"),
])
def test_invented_numbers_are_rejected(lang, answer, bad):
    assert bad in check(answer, FACTS, lang)


def test_rounding_and_one_percent():
    assert check("36 and 35.84 and 36.1", FACTS) == []
    assert check("36.3", FACTS) == ["36.3"]
    assert check("12,400", FACTS) == []  # within 1%
    assert check("12,600", FACTS) == ["12,600"]


def test_always_allowed():
    assert check("In 2026, 3 of 10 sensors over 12 or 24 hours of 60 minutes: 100 or 1,000.", {}) == []
    assert check("1989 and 11", {}) == ["1989", "11"]
    assert check("3.7", {}) == ["3.7"]


def test_dates_and_times_must_be_in_the_facts():
    for lang, answer in (("en", "On 3 December 2026 at 18:00."), ("en", "From 6 November to 3 December, 18:00–23:00."),
                         ("sl", "3. decembra 2026 ob 18:00."), ("sl", "Dne 3. 12. 2026."),
                         ("ro", "La 3 decembrie 2026."), ("el", "Στις 3 Δεκεμβρίου 2026."),
                         ("en", "On 2026-12-03.")):
        assert check(answer, FACTS, lang) == [], answer
    assert check("On 14 December.", FACTS) == ["14 December"]
    assert check("At 17:45.", FACTS) == ["45", "17"] or check("At 17:45.", FACTS) == ["17", "45"]


def test_names_that_carry_digits_are_not_numbers():
    answer = ("moms-air-qualkity-measurements: PM10, PM2.5, PM2,5, PM₁₀, NO2, CO2 and O3 at SYN-AQ-5.\n"
              "Sources: agreement 99999, fetched 2031-13-99")
    assert check(answer, FACTS) == []
    assert check("cluj-97-sensors", {}, dataset_ids=["cluj-97-sensors"]) == []


def test_sources_line_is_removed():
    for heading in ("Sources", "Viri", "Surse", "Πηγές", "**Sources**"):
        assert strip_sources(f"Text.\n{heading}: a, b") == "Text."
    assert strip_sources("The source of the smoke: 3 chimneys.") != ""


def test_a_name_ending_in_a_digit_does_not_join_the_next_figure():
    facts = {"station": {"name": "SYN Stația 4", "distance_m": 532}}
    assert check("SYN Stația 4 532 m away.", facts) == []
    assert check("SYN Stația 4 is 999 m away.", facts) == ["999"]


def test_timestamps():
    facts = {"at": "2026-12-04T11:29+02:00"}
    assert check("Read 2026-12-04T11:29+02:00, that is at 11:29.", facts) == []
