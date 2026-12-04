from dataclasses import replace

from fastapi.testclient import TestClient

from mock import datasets
from mock.connector import SHARED_ENDPOINT
from rosetta.config import get_settings
from rosetta.library import LIVE_BADGE, Library
from rosetta.main import create_app
from rosetta.store import Store
from tests.connector_helpers import NOW, REGISTRY, Rig


def synthetic_client(**env) -> TestClient:
    store = Store(get_settings(env), REGISTRY, now=lambda: NOW)
    return TestClient(create_app(Library(store=store, now=lambda: NOW)))


def live(rig) -> tuple[TestClient, Library]:
    store = Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW)
    library = Library(store=store, now=lambda: NOW)
    return TestClient(create_app(library)), library


def test_datasets():
    body = synthetic_client().get("/api/datasets").json()
    assert (body["app_name"], body["mode"], body["badges"]) == ("Rosetta", "synthetic", ["TEST DATA"])
    assert [d["id"] for d in body["datasets"]] == [d.id for d in REGISTRY]
    for item in body["datasets"]:
        assert item["status"] == "ok" and item["rows"] > 0 and item["fetched_at"]
        assert item["labels"] == ["TEST DATA"]


def test_cards():
    client = synthetic_client()
    for dataset_id in datasets.DATASETS:
        response = client.get(f"/api/datasets/{dataset_id}/card")
        assert response.status_code == 200
        assert response.json()["id"] == dataset_id and response.json()["status"] == "ok"
    assert client.get("/api/datasets/nope/card").status_code == 404


def test_list_without_loading_pulls_nothing():
    rig = Rig()
    client, _ = live(rig)
    body = client.get("/api/datasets?load=false").json()
    assert {d["status"] for d in body["datasets"]} == {"not_loaded"}
    assert body["badges"] == [] and rig.mock.requests == []


def test_live_mock_data_is_labelled_and_one_failure_stays_alone():
    rig = Rig()
    rig.mock.broken_data.add("cluj-parking")
    client, _ = live(rig)
    body = client.get("/api/datasets").json()
    assert body["badges"] == ["TEST DATA"]  # never "live" for test data
    status = {d["id"]: d["status"] for d in body["datasets"]}
    assert status.pop("cluj-parking") == "unavailable"
    assert set(status.values()) == {"ok"}
    card = client.get("/api/datasets/cluj-parking/card")
    assert card.status_code == 200 and card.json()["status"] == "unavailable"


def test_live_badges():
    rig = Rig()
    client, library = live(rig)
    client.get("/api/datasets/cluj-parking/card")
    entry = library._seen["cluj-parking"]
    entry.provenance = replace(entry.provenance, test_data=False)  # as from the real sandbox
    assert client.get("/api/datasets?load=false").json()["badges"] == [LIVE_BADGE]


def test_no_data_badge_when_nothing_arrives():
    rig = Rig()
    rig.mock.broken_data.update(datasets.DATASETS)
    client, _ = live(rig)
    assert client.get("/api/datasets").json()["badges"] == ["NO DATA"]


def test_replay_is_labelled_snapshot():
    rig = Rig()
    live(rig)[0].get("/api/datasets")  # saves the snapshots
    client = synthetic_client(ROSETTA_MODE="replay", ROSETTA_DATA_DIR=str(rig.settings.data_dir))
    body = client.get("/api/datasets").json()
    assert body["badges"] == ["SNAPSHOT", "TEST DATA"]
    card = client.get("/api/datasets/cluj-parking/card").json()
    assert card["labels"] == ["TEST DATA", "SNAPSHOT"]


def test_card_survives_a_failure_while_building(monkeypatch):
    def explode(*args):
        raise KeyError("odd data")

    monkeypatch.setattr("rosetta.cards.profile.build_table", explode)
    card = synthetic_client().get("/api/datasets/cluj-parking/card").json()
    assert card["status"] == "unavailable" and "KeyError" in card["error"]


def test_healthz_touches_no_data():
    library = Library()
    assert TestClient(create_app(library)).get("/healthz").status_code == 200
    assert library._store is None


def test_connector_log():
    rig = Rig(env={"ROSETTA_EDC_API_KEY": "syn-secret-management-key"}, api_key="syn-secret-management-key")
    client, _ = live(rig)
    assert client.get("/api/connector/log").json() == {"mode": "live", "calls": []}
    client.get("/api/datasets/cluj-parking/card")
    response = client.get("/api/connector/log")
    calls = response.json()["calls"]
    assert {"time", "dataset", "method", "path", "status", "duration_ms"} == set(calls[0])
    assert {c["dataset"] for c in calls} == {"cluj-parking"}
    assert any(c["path"].endswith("/v3/transferprocesses") for c in calls)
    assert calls[-1]["path"].startswith("/public") and calls[-1]["status"] == 200
    tokens = {h["authorization"] for _, p, h in rig.mock.requests if p.startswith("/public")}
    assert tokens
    for secret in tokens | {"syn-secret-management-key"}:
        assert secret not in response.text


def test_connector_log_names_every_dataset_even_behind_one_data_address():
    rig = Rig()
    client, _ = live(rig)
    client.get("/api/datasets")
    calls = client.get("/api/connector/log").json()["calls"]
    ids = {d.id for d in rig.registry}
    assert all(c["dataset"] in ids for c in calls)
    shared = [c for c in calls if c["path"] == "/public"]  # one address, several datasets
    assert {c["dataset"] for c in shared} == SHARED_ENDPOINT
    # Every dataset's whole flow is there under its own name.
    for dataset_id in ids:
        paths = [c["path"] for c in calls if c["dataset"] == dataset_id]
        assert any(p.endswith("/transferprocesses") for p in paths), dataset_id
        assert any(p.endswith("/dataaddress") for p in paths), dataset_id
        assert any(p.startswith("/public") for p in paths), dataset_id


def test_connector_log_is_empty_without_a_connector():
    client = synthetic_client()
    client.get("/api/datasets")
    assert client.get("/api/connector/log").json() == {"mode": "synthetic", "calls": []}


def test_missing_registry_still_starts(tmp_path):
    library = Library(get_settings({"ROSETTA_DATASETS_FILE": str(tmp_path / "none.yaml")}))
    client = TestClient(create_app(library))
    assert client.get("/api/datasets").json()["datasets"] == []
