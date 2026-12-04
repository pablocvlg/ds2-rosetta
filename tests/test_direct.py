"""Direct mode: hand-fetched endpoints and tokens, against the mock in-process."""

import json
import stat
from dataclasses import replace
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from mock import datasets
from rosetta.catalog.registry import load_registry
from rosetta.connector import direct
from rosetta.connector.edc import TOKEN_EXPIRED, ConnectorError
from rosetta.ingest import edr, fetch, lookup, parse
from rosetta.insights.air import compare_air
from rosetta.library import Library
from rosetta.store import Store, snapshot_path
from tests.connector_helpers import NOW, REGISTRY, WIRED, Rig, served
from tests.insights_helpers import library

AIR = "moms-air-qualkity-measurements"


def hand(rig: Rig, dataset_id: str) -> str:
    token = rig.mock.portal_token(dataset_id)
    asset = rig.registry.get(dataset_id).asset_id
    direct.save(rig.settings.edr_file, dataset_id, f"http://localhost:19193/direct/{asset}", token, NOW)
    return token


def test_defaults_apply_to_every_dataset_and_can_be_overridden(tmp_path):
    for dataset in WIRED:
        if dataset.lookup or dataset.id in ("moms-settlements", "moms-city-districts", "moms-streets",
                                            "cluj-parking", "clujbike-stations",
                                            "bike-hire-docking-stations", "ctp-cluj-live-vehicle-positions",
                                            "cluj-airquality-history"):
            assert dataset.direct_paging is None
        else:
            offset = dataset.id in ("gr-crop-yield", "gr-irrigation")
            probe = dataset.id == "gr-air-quality-v2"
            tail = dataset.id == "gr-soil-weather"
            assert dataset.direct_paging["style"] == (
                "tail" if tail else "probe" if probe else "offset" if offset else "page-total")
        assert dataset.direct_filters["from_time"] == "fromTime"
        assert dataset.direct_filters["to_time"] == "toTime"
    path = tmp_path / "d.yaml"
    path.write_text("""direct_defaults:
  paging: {style: page-total, size: 5}
datasets:
  - {id: a, pilot: si, title: A, kind: geo, direct: {paging: null, filters: {from_time: since}}}
  - {id: b, pilot: si, title: B, kind: geo}
""")
    registry = load_registry(path)
    assert registry.get("a").direct_paging is None
    assert registry.get("a").direct_filters == {"from_time": "since"}
    assert registry.get("b").direct_paging["size"] == 5


@pytest.mark.parametrize("dataset_id", datasets.DATASETS)
def test_every_dataset_direct_without_the_management_api(dataset_id):
    rig = Rig(env={"ROSETTA_EDC_MANAGEMENT_URL": "", "ROSETTA_EDC_AUTH_PREFIX": "Bearer "})
    sources = [s["dataset"] for s in rig.registry.get(dataset_id).lookup.get("sources", [])]
    tokens = {hand(rig, i) for i in sources}
    token = hand(rig, dataset_id)
    tokens.add(token)
    pull = rig.pull(dataset_id)
    assert len(pull.records) == len(served(dataset_id))
    assert pull.provenance.agreement_id is None and pull.provenance.transfer_id is None
    assert pull.provenance.test_data and not pull.provenance.truncated
    assert all(path.startswith("/direct/") for _, path, _ in rig.mock.requests)
    assert {headers["authorization"] for _, _, headers in rig.mock.requests} == tokens  # no prefix
    assert {call["dataset"] for call in rig.connector.calls} == {dataset_id, *sources}
    assert token not in json.dumps(list(rig.connector.calls))


def test_pages_stop_at_the_total_and_time_filters_are_sent():
    rig = Rig()
    hand(rig, AIR)
    rows = len(served(AIR))
    assert rig.pull(AIR).provenance.pages == -(-rows // 200) == len(rig.mock.requests)
    some = rig.pull(AIR, filters={"from_time": "2026-12-01T00:00:00Z", "to_time": "2026-12-02T00:00:00Z"})
    assert 0 < len(some.records) < rows


def test_datasets_without_an_entry_keep_the_management_flow():
    rig = Rig()
    hand(rig, AIR)
    assert rig.pull("cluj-parking").provenance.agreement_id == "syn-agreement-cluj-parking"


def test_expired_token_keeps_the_last_copy_and_leaves_the_others(caplog):
    rig = Rig()
    old = hand(rig, AIR)
    hand(rig, "cluj-parking")
    store = Store(rig.settings, rig.registry, rig.connector)
    rows = len(store.refresh(AIR).records)
    rig.mock.portal_token(AIR)  # the saved one no longer works
    rig.mock.requests.clear()
    entry = store.refresh(AIR)
    assert (entry.status, entry.error, len(entry.records)) == ("stale", TOKEN_EXPIRED, rows)
    assert len(rig.mock.requests) == 1  # no retry, no management call
    assert store.refresh("cluj-parking").status == "ok"
    assert old not in caplog.text
    hand(rig, AIR)  # a new token needs no restart
    assert store.refresh(AIR).status == "ok"


@pytest.mark.parametrize("status", [401, 403])
def test_refused_token_without_an_earlier_copy(status, monkeypatch):
    rig = Rig()
    hand(rig, AIR)
    real = rig.http.request

    def refuse(*args, **kwargs):
        response = real(*args, **kwargs)
        response.status_code = status
        return response

    monkeypatch.setattr(rig.http, "request", refuse)
    entry = Store(rig.settings, rig.registry, rig.connector).refresh(AIR)
    assert (entry.status, entry.error) == ("unavailable", TOKEN_EXPIRED)


def test_broken_file_is_reported_and_not_overwritten():
    rig = Rig()
    rig.settings.edr_file.parent.mkdir(parents=True, exist_ok=True)
    rig.settings.edr_file.write_text("syn-secret {")
    with pytest.raises(ConnectorError) as error:
        rig.pull(AIR)
    assert "syn-secret" not in str(error.value)
    with pytest.raises(direct.EdrFileError):
        direct.save(rig.settings.edr_file, AIR, "https://x.example", "t")
    assert rig.settings.edr_file.read_text() == "syn-secret {"


def test_cli_saves_privately_and_never_shows_the_token(capsys):
    settings = Rig().settings
    token = "syn-secret-token"
    answers = {"ask": lambda _: " https://data.syn.example/api/x?k=1 ", "ask_hidden": lambda _: token}
    assert edr.main(["set", AIR], settings, **answers) == 0
    assert stat.S_IMODE(settings.edr_file.stat().st_mode) == 0o600
    assert direct.load(settings.edr_file)[AIR].token == token
    assert edr.main(["list"], settings) == 0
    out = capsys.readouterr()
    assert "data.syn.example" in out.out and "/api/x" not in out.out
    assert token not in out.out + out.err
    assert token not in repr(direct.load(settings.edr_file))


def test_cli_rejects_bad_input():
    settings = Rig().settings
    good = lambda _: "https://data.syn.example"
    assert edr.main(["set", "no-such"], settings, ask=good, ask_hidden=good) == 2
    assert edr.main(["set", AIR], settings, ask=lambda _: "ftp://x", ask_hidden=lambda _: "t") == 2
    assert edr.main(["set", AIR], settings, ask=good, ask_hidden=lambda _: "") == 2
    assert not settings.edr_file.exists()


def test_fetch_needs_no_management_url_for_a_direct_dataset(capsys):
    rig = Rig(env={"ROSETTA_EDC_MANAGEMENT_URL": ""})
    token = hand(rig, AIR)
    assert fetch.main(["--dataset", AIR], rig.settings, rig.connector) == 0
    out = capsys.readouterr().out
    assert "direct endpoint" in out and token not in out


def test_after_a_restart_the_last_snapshot_is_used_and_labelled():
    rig = Rig()
    hand(rig, AIR)
    rows = len(Store(rig.settings, rig.registry, rig.connector).refresh(AIR).records)
    rig.mock.portal_token(AIR)  # expired
    library = Library(store=Store(rig.settings, rig.registry, rig.connector))  # nothing in memory
    entry = library.entry(AIR)
    assert (entry.status, entry.error, len(entry.records)) == ("stale", TOKEN_EXPIRED, rows)
    assert entry.provenance.source == "snapshot"
    assert library.datasets(load=False)["badges"] == ["SNAPSHOT", "TEST DATA"]
    assert "SNAPSHOT" in library.card(AIR)["labels"]


def test_a_broken_snapshot_leaves_the_dataset_unavailable():
    rig = Rig()
    path = snapshot_path(rig.settings.data_dir, AIR)
    path.parent.mkdir(parents=True)
    path.write_text("{")
    rig.mock.broken_data.add(AIR)
    assert Store(rig.settings, rig.registry, rig.connector).refresh(AIR).status == "unavailable"


def env_entries(rig: Rig, token: str) -> str:
    asset = rig.registry.get(AIR).asset_id
    return json.dumps({AIR: {"endpoint": f"http://localhost:19193/direct/{asset}", "token": token}})


def test_entries_from_the_environment_and_the_file_wins():
    rig = Rig()
    token = rig.mock.portal_token(AIR)
    text = env_entries(rig, token)
    settings = Rig(env={"ROSETTA_EDRS_JSON": text}).settings
    assert token not in repr(settings)
    rig.connector.settings = settings
    assert rig.pull(AIR).provenance.agreement_id is None
    direct.save(settings.edr_file, AIR, "http://localhost:19193/direct/x", "syn-from-file")
    assert direct.load(settings.edr_file, text)[AIR].token == "syn-from-file"


def test_broken_environment_json_is_never_quoted(caplog):
    rig = Rig(env={"ROSETTA_EDRS_JSON": "syn-secret {"})
    entry = Store(rig.settings, rig.registry, rig.connector).refresh(AIR)
    assert entry.error == "ROSETTA_EDRS_JSON cannot be read (JSONDecodeError)"
    assert "syn-secret" not in caplog.text + entry.error


TRAFFIC, GEO = "moms-traffic-count", "moms-get-geo"


def test_an_empty_window_takes_the_newest_pages_and_records_the_end():
    rig = Rig()
    hand(rig, TRAFFIC)
    rig.connector._today = lambda: NOW + timedelta(days=90)  # long after the data ends
    dataset = rig.registry.get(TRAFFIC)
    short = replace(dataset, window={"days": 30, "latest_pages": 3})
    pull = rig.connector.pull(short)
    rows = datasets.rows(TRAFFIC, NOW)
    last = -(-len(rows) // 200)
    assert len(pull.records) == len(rows) - (last - 3) * 200 and pull.provenance.pages == 3
    assert pull.records[-1]["count"] == rows[-1]["count"]
    assert pull.provenance.data_end == "2026-12-04" and "data ends on 2026-12-04" in pull.provenance.notes[0]


def test_a_window_larger_than_the_page_limit_keeps_the_newest():
    rig = Rig()
    hand(rig, AIR)
    dataset = rig.registry.get(AIR)
    pull = rig.connector.pull(replace(dataset, direct_paging={**dataset.direct_paging, "max_pages": 2}))
    assert pull.provenance.truncated and pull.provenance.pages == 2
    assert pull.records[-1]["pm10"] == served(AIR)[-1]["pm10"] and len(pull.records) <= 400


def test_lookups_are_cached_and_null_means_no_shape():
    rig = Rig()
    hand(rig, GEO)
    dataset = rig.registry.get(GEO)
    ids = ["25", "101", "999", "5410"]
    first = lookup.pull(rig.connector, dataset, ids, rig.settings.data_dir)
    shapes = {r["entity_id"]: r["geometry"] for r in first.records}
    assert [shapes[i] and shapes[i]["type"] for i in (25, 101, 999, 5410)] == [
        "MultiLineString", "Point", None, "MultiPolygon"]
    assert len(rig.mock.requests) == 4 and first.provenance.test_data
    rig.mock.portal_token(GEO)  # the token no longer matters: nothing is asked twice
    again = lookup.pull(rig.connector, dataset, ids, rig.settings.data_dir)
    assert again.records == first.records and again.provenance.test_data and len(rig.mock.requests) == 4


def test_a_failed_lookup_leaves_only_that_item_without_a_shape(monkeypatch):
    rig = Rig()
    hand(rig, GEO)
    real = rig.connector.lookup

    def flaky(dataset, value):
        if value == "102":
            raise ConnectorError("GET /direct/moms-get-geo: HTTP 500", 500)
        return real(dataset, value)

    monkeypatch.setattr(rig.connector, "lookup", flaky)
    pull = lookup.pull(rig.connector, rig.registry.get(GEO), ["101", "102", "103"], rig.settings.data_dir)
    assert [r["geometry"] is None for r in pull.records] == [False, True, False]
    assert "1 lookups failed" in pull.provenance.notes[0]
    monkeypatch.setattr(rig.connector, "lookup", real)  # it is asked again next time
    pull = lookup.pull(rig.connector, rig.registry.get(GEO), ["101", "102", "103"], rig.settings.data_dir)
    assert all(r["geometry"] for r in pull.records)


@pytest.mark.parametrize("dataset_id, count", [("moms-city-districts", 5), ("moms-streets", 6)])
def test_cards_count_the_shapes(dataset_id, count):
    card = library().card(dataset_id)
    assert card["shapes"] == {"count": count, "of": count, "from": GEO}
    assert f"Shapes from MOMS Get Geo: {count} of {count}." in card["caveats"]


def test_fractional_seconds_are_read():
    moment = parse.parse_time("2026-12-04T08:15:07.1234567Z", ZoneInfo("Europe/Ljubljana"))
    assert (moment.hour, moment.minute, moment.second) == (9, 15, 7)


GREEK = "gr-air-quality-v2"


def test_the_last_page_is_found_remembered_and_only_the_newest_are_read():
    rig = Rig()
    hand(rig, GREEK)
    pull = rig.pull(GREEK)
    assert len(pull.records) == len(served(GREEK)) == 31 * 24 * 3  # no repeated row
    assert pull.provenance.data_end == "2025-12-31" and pull.provenance.pages == 3
    assert all(r["pm10"] is None or r["pm10"] > 0 for r in pull.records)
    assert 0 < pull.provenance.meta["no_reading_percent"] < 1
    first = len(rig.mock.requests)
    rig.mock.requests.clear()
    rig.pull(GREEK)
    assert len(rig.mock.requests) == 4 < first  # the three pages and one past the end


def test_past_the_end_is_http_500_and_only_page_1_failing_is_a_failure():
    rig = Rig()
    token = hand(rig, GREEK)
    asset = rig.registry.get(GREEK).asset_id
    past = rig.http.get(f"/direct/{asset}?page=100000", headers={"Authorization": token})
    assert past.status_code == 500
    assert past.json() == {"errors": ["Received code transferring HTTP data: 400 - Bad Request."]}
    assert rig.pull(GREEK).records
    rig.mock.broken_data.add(GREEK)
    with pytest.raises(ConnectorError, match="HTTP 500"):
        rig.pull(GREEK)  # with the last page remembered, too


def test_the_greek_card_and_its_column():
    card = library().card(GREEK)
    assert "Stations: Kozani, Patras, Volos." in card["caveats"]
    assert any(c.startswith("Readings with no value (-9999): ") for c in card["caveats"])
    assert not [f for f in card["quality"]["flags"] if f["type"] == "impossible"]
    facts = compare_air(library())["facts"]
    greece = facts["cities"][2]
    assert greece["period_text"] == "1 December 2025 to 31 December 2025"
    assert [s["name"] for s in greece["stations"]] == ["Kozani", "Patras", "Volos"]
    assert "says nothing about its air now" in facts["greece"][1]
    assert all("Greek" not in line for line in facts["differences"])
