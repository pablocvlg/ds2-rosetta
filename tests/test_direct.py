"""Direct mode: hand-fetched endpoints and tokens, against the mock in-process."""

import json
import stat

import pytest

from mock import datasets
from rosetta.catalog.registry import load_registry
from rosetta.connector import direct
from rosetta.connector.edc import TOKEN_EXPIRED, ConnectorError
from rosetta.ingest import edr, fetch
from rosetta.library import Library
from rosetta.store import Store, snapshot_path
from tests.connector_helpers import NOW, REGISTRY, Rig

AIR = "moms-air-qualkity-measurements"


def hand(rig: Rig, dataset_id: str) -> str:
    token = rig.mock.portal_token(dataset_id)
    asset = rig.registry.get(dataset_id).asset_id
    direct.save(rig.settings.edr_file, dataset_id, f"http://localhost:19193/direct/{asset}", token, NOW)
    return token


def test_defaults_apply_to_every_dataset_and_can_be_overridden(tmp_path):
    for dataset in REGISTRY:
        assert dataset.direct_paging["style"] == "page-total"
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
    token = hand(rig, dataset_id)
    pull = rig.pull(dataset_id)
    assert len(pull.records) == len(datasets.rows(dataset_id, NOW))
    assert pull.provenance.agreement_id is None and pull.provenance.transfer_id is None
    assert pull.provenance.test_data and not pull.provenance.truncated
    assert all(path.startswith("/direct/") for _, path, _ in rig.mock.requests)
    assert all(headers["authorization"] == token for _, _, headers in rig.mock.requests)  # no prefix
    assert {call["dataset"] for call in rig.connector.calls} == {dataset_id}
    assert token not in json.dumps(list(rig.connector.calls))


def test_pages_stop_at_the_total_and_time_filters_are_sent():
    rig = Rig()
    hand(rig, AIR)
    rows = len(datasets.rows(AIR, NOW))
    assert rig.pull(AIR).provenance.pages == -(-rows // 500) == len(rig.mock.requests)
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
