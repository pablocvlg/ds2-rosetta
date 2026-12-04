"""The mock Connector, called directly with TestClient (no port, no network).

Asset ids always come from the registry, so changing one in config/datasets.yaml
keeps these tests green.
"""

import dataclasses
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from mock import datasets
from mock.connector import SHARED_ENDPOINT, TEST_DATA_HEADER, VOCAB, create_app
from rosetta.catalog.registry import Registry, load_registry
from tests.connector_helpers import WIRED

NOW = datetime(2026, 12, 4, 9, 30, tzinfo=UTC)
REGISTRY = load_registry("config/datasets.yaml")
MGMT = "/api/management"


def context(kind: str, **extra) -> dict:
    return {"@context": {"@vocab": VOCAB}, "@type": kind, **extra}


def read(item: dict, name: str):
    """Minimal tolerant JSON-LD read, written independently of the client."""
    for key in (name, f"edc:{name}", VOCAB + name):
        if key in item:
            value = item[key]
            value = value[0] if isinstance(value, list) else value
            return value["@value"] if isinstance(value, dict) else value
    return None


class Flow:
    def __init__(self, registry=REGISTRY, **options):
        self.registry = registry
        self.app = create_app(registry, clock=lambda: NOW, **{"api_key": "", **options})
        self.state = self.app.state.mock
        self.client = TestClient(self.app)

    def query(self, path: str, offset=0, limit=200) -> list[dict]:
        response = self.client.post(MGMT + path, json=context("QuerySpec", offset=offset, limit=limit))
        assert response.status_code == 200
        return response.json()

    def edr(self, dataset_id: str) -> tuple[str, str]:
        asset = self.registry.get(dataset_id).asset_id
        agreement = [a for a in self.query("/v3/contractagreements/request") if read(a, "assetId") == asset][-1]
        providers = {
            read(n, "contractAgreementId"): read(n, "counterPartyAddress")
            for n in self.query("/v3/contractnegotiations/request")
        }
        response = self.client.post(
            MGMT + "/v3/transferprocesses",
            json=context(
                "TransferRequest", counterPartyAddress=providers[agreement["@id"]], contractId=agreement["@id"],
                protocol="dataspace-protocol-http", transferType="HttpData-PULL",
            ),
        )
        transfer = response.json()["@id"]
        states = []
        while not states or states[-1] != "STARTED":
            states.append(read(self.client.get(f"{MGMT}/v3/transferprocesses/{transfer}/state").json(), "state"))
            assert len(states) < 10
        assert states[0] == "REQUESTED"
        address = self.client.get(f"{MGMT}/v3/edrs/{transfer}/dataaddress").json()
        return read(address, "endpoint"), read(address, "authorization")

    def data(self, url: str, token: str, **params):
        return self.client.get(url, headers={"Authorization": token}, params=params or None)


@pytest.fixture
def flow():
    return Flow()


@pytest.mark.parametrize("dataset_id", datasets.DATASETS)
def test_full_flow_for_every_dataset(flow, dataset_id):
    endpoint, token = flow.edr(dataset_id)
    assert endpoint.endswith("/public") == (dataset_id in SHARED_ENDPOINT)
    response = flow.data(endpoint, token)
    assert response.status_code == 200
    assert response.headers[TEST_DATA_HEADER] == "true"
    assert response.content


def test_changed_asset_ids_still_work():
    renamed = Registry({d.id: dataclasses.replace(d, asset_id=f"renamed-{d.id}") for d in WIRED})
    flow = Flow(renamed)
    for dataset_id in ("gr-crop-yield", "moms-streets"):
        endpoint, token = flow.edr(dataset_id)
        assert flow.data(endpoint, token).status_code == 200
    assert endpoint.endswith("/public/renamed-moms-streets")


def test_all_jsonld_forms_appear(flow):
    for path in ("/v3/contractagreements/request", "/v3/contractnegotiations/request"):
        items = flow.query(path)
        pairs = [(k, v) for item in items for k, v in item.items() if not k.startswith("@")]
        assert any(k.startswith("edc:") for k, _ in pairs)
        assert any(k.startswith(VOCAB) for k, _ in pairs)
        assert any(isinstance(v, dict) and "@value" in v for _, v in pairs)
        assert any(isinstance(v, list) for _, v in pairs)
        assert any(":" not in k and isinstance(v, str) for k, v in pairs)


def test_query_spec_pages_and_old_agreement(flow):
    everything = flow.query("/v3/contractagreements/request")
    assert len(everything) == 15  # one superseded agreement on top of the 14
    assets = [read(a, "assetId") for a in everything]
    assert set(assets) == {d.asset_id for d in WIRED}
    assert len(flow.query("/v3/contractagreements/request", offset=10, limit=10)) == 5


def test_malformed_bodies_are_rejected(flow):
    assert flow.client.post(MGMT + "/v3/contractagreements/request", json={}).status_code == 400
    assert flow.client.post(MGMT + "/v3/transferprocesses", json=context("TransferRequest")).status_code == 400


def test_tokens(flow):
    own_endpoint, own_token = flow.edr("moms-streets")
    other_endpoint, other_token = flow.edr("moms-settlements")
    assert flow.client.get(own_endpoint).status_code == 401
    assert flow.data(own_endpoint, "wrong").status_code == 401
    assert flow.data(own_endpoint, other_token).status_code == 403
    assert flow.data(other_endpoint, own_token).status_code == 403
    flow.state.expire_tokens()
    assert flow.data(own_endpoint, own_token).status_code == 401


def test_shared_endpoint_serves_what_the_token_says(flow):
    first, first_token = flow.edr("cluj-parking")
    second, second_token = flow.edr("cluj-airquality-history")
    assert first == second
    assert "denumire" in flow.data(first, first_token).json()[0]
    assert flow.data(first, second_token).json()[0]["type"] == "pm10"


def test_bearer_prefix_is_accepted(flow):
    endpoint, token = flow.edr("moms-streets")
    assert flow.data(endpoint, f"Bearer {token}").status_code == 200


def test_page_style(flow):
    endpoint, token = flow.edr("gr-crop-yield")
    total = len(datasets.rows("gr-crop-yield", NOW))
    paging = REGISTRY.get("gr-crop-yield").paging
    page, size = paging["page_param"], paging["size_param"]
    seen = []
    for number in range(paging["first_page"], 20):
        chunk = flow.data(endpoint, token, **{page: number, size: 100}).json()["content"]
        if not chunk:
            break
        seen += chunk
    assert len(seen) == total


def test_offset_style(flow):
    endpoint, token = flow.edr("gr-irrigation")
    paging = REGISTRY.get("gr-irrigation").paging
    offset, limit = paging["offset_param"], paging["limit_param"]
    assert len(flow.data(endpoint, token).json()["items"]) == 50  # default page only
    total = len(datasets.rows("gr-irrigation", NOW))
    assert len(flow.data(endpoint, token, **{offset: total - 3, limit: 100}).json()["items"]) == 3
    assert flow.data(endpoint, token, **{offset: total, limit: 100}).json()["items"] == []


def test_next_link_style(flow):
    url, token = flow.edr("gr-soil-weather")
    seen = pages = 0
    while url:
        document = flow.data(url, token).json()
        seen += len(document["results"])
        url, pages = document["next"], pages + 1
    assert pages > 1
    assert seen == len(datasets.rows("gr-soil-weather", NOW))


def test_filters(flow):
    dataset = REGISTRY.get("gr-crop-yield")
    endpoint, token = flow.edr(dataset.id)
    names = dataset.filters
    rows = flow.data(
        endpoint, token,
        **{names["start_year"]: 2024, names["end_year"]: 2024, names["project"]: "SYN-PRJ-1"},
    ).json()["content"]
    assert rows
    assert {(r["year"], r["db_project"]) for r in rows} == {(2024, "SYN-PRJ-1")}

    soil = REGISTRY.get("gr-soil-weather")
    endpoint, token = flow.edr(soil.id)
    rows = flow.data(
        endpoint, token,
        **{soil.filters["measurement_type"]: "soil_moisture", soil.filters["start_date"]: "2026-12-01",
           soil.filters["end_date"]: "2026-12-01"},
    ).json()["results"]
    assert len(rows) == 24 * 6
    assert {r["timestamp"][:10] for r in rows} == {"2026-12-01"}


def test_api_key():
    flow = Flow(api_key="syn-management-key")
    path = MGMT + "/v3/contractagreements/request"
    body = context("QuerySpec")
    assert flow.client.post(path, json=body).status_code == 401
    assert flow.client.post(path, json=body, headers={"X-Api-Key": "wrong"}).status_code == 401
    assert flow.client.post(path, json=body, headers={"X-Api-Key": "syn-management-key"}).status_code == 200


def test_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("MOCK_API_KEY", "syn-env-key")
    client = TestClient(create_app(REGISTRY))
    assert client.post(MGMT + "/v3/contractagreements/request", json=context("QuerySpec")).status_code == 401


def test_break_switches(flow):
    endpoint, token = flow.edr("moms-streets")
    flow.state.broken_data.add("moms-streets")
    assert flow.data(endpoint, token).status_code == 500
