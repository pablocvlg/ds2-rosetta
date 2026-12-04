from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from rosetta.ingest.parse import ParseError, parse

ZONE = "Europe/Athens"


def one(body: bytes, content_type: str, **options) -> dict:
    return parse(body, content_type, ZONE, **options)[0]


def test_bom_is_stripped():
    assert list(one(b"\xef\xbb\xbfa;b\r\n1;2\r\n", "text/csv; charset=utf-8")) == ["a", "b"]
    assert one(b'\xef\xbb\xbf[{"a": 1}]', "application/json") == {"a": 1}


def test_charset_from_content_type():
    body = "name;v\nΛάρισα;1\n".encode("iso-8859-7")
    assert one(body, "text/csv; charset=ISO-8859-7")["name"] == "Λάρισα"
    body = "name\nSoboška\n".encode("cp1250")
    assert one(body, 'text/csv; charset="windows-1250"')["name"] == "Soboška"
    with pytest.raises(ParseError):
        parse(body, "text/csv", ZONE)  # not UTF-8 and nothing says what it is
    with pytest.raises(ParseError):
        parse(b"a\n1\n", "text/csv; charset=nonsense", ZONE)


def test_decimal_commas_and_identifiers():
    body = b"id;code;value;count;big;ambiguous;empty\n007;A1;3,8;12;1.234,5;1.234;\n010;B2;-0,5;0;2;5.678;\n"
    first, second = parse(body, "text/csv", ZONE)
    assert (first["id"], second["id"]) == ("007", "010")
    assert first["code"] == "A1"
    assert (first["value"], second["value"]) == (3.8, -0.5)
    assert (first["count"], second["count"]) == (12, 0)
    assert first["big"] == 1234.5
    assert first["ambiguous"] == "1.234"  # thousands or decimal? never guessed
    assert first["empty"] is None


def test_comma_delimited_csv():
    assert one(b"a,b\n1.5,x\n", "text/csv") == {"a": 1.5, "b": "x"}


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2026-07-01T10:00:00Z", (13, 3)),
        ("2026-07-01T10:00:00+02:00", (11, 3)),
        ("2026-01-01T10:00:00Z", (12, 2)),
        ("2026-01-01 10:00", (10, 2)),  # no offset: local time
        ("01.07.2026 10:00", (10, 3)),
    ],
)
def test_times_are_aware_and_local(text, expected):
    moment = one(f'[{{"t": "{text}"}}]'.encode(), "application/json")["t"]
    assert (moment.hour, moment.utcoffset() / timedelta(hours=1)) == expected


def test_dates_and_odd_strings_stay_text():
    record = one(b'[{"d": "2026-05-01", "bad": "2026-13-01T00:00:00Z", "id": "urn:x:2026-01-01T00:00"}]', "")
    assert all(isinstance(v, str) for v in record.values())


def test_nested_times_and_unix_seconds():
    record = one(b'[{"season": {"at": "2026-01-01T00:00:00Z"}, "ts": 1767225600000}]', "", time_fields=("ts",))
    assert record["season"]["at"].hour == 2
    assert record["ts"] == datetime(2026, 1, 1, 2, tzinfo=ZoneInfo(ZONE))


def test_shapes():
    assert parse(b'{"result": {"parkings": [{"a": 1}]}}', "application/json", ZONE) == [{"a": 1}]
    assert parse(b'{"items": [], "total": 3}', "application/json", ZONE) == []
    assert parse(b'{"a": 1}', "application/json", ZONE) == [{"a": 1}]
    assert parse(b'{"a": 1}\n{"a": 2}\n', "application/x-ndjson", ZONE) == [{"a": 1}, {"a": 2}]
    assert parse(b'{"a": 1}\n{"a": 2}\n', "", ZONE) == [{"a": 1}, {"a": 2}]
    geo = b'{"type":"FeatureCollection","features":[{"type":"Feature","id":7,"geometry":null,"properties":{"n":"x"}}]}'
    assert parse(geo, "application/geo+json", ZONE) == [{"n": "x", "id": 7, "geometry": None}]
    ngsi = b"""[{"id": "urn:1", "type": "T", "ref": {"type": "Relationship", "object": "S1"},
        "pm10": {"type": "Property", "value": 4, "observedAt": "2026-01-01T00:00:00Z"}}]"""
    record = one(ngsi, "application/ld+json")
    assert (record["ref"], record["pm10"], record["observedAt"].hour) == ("S1", 4, 2)


def test_errors_do_not_quote_the_body():
    with pytest.raises(ParseError) as error:
        parse(b"{secret-looking nonsense", "application/json", ZONE)
    assert "secret" not in str(error.value)
