import dataclasses
from datetime import timedelta

import pytest

from mock import datasets
from rosetta.catalog.registry import Registry
from rosetta.connector.edc import VOCAB, Connector, ConnectorError, get_value
from tests.connector_helpers import NOW, REGISTRY, Rig, served


@pytest.mark.parametrize("dataset_id", datasets.DATASETS)
def test_every_dataset_end_to_end(dataset_id):
    rig = Rig()
    pull = rig.pull(dataset_id)
    p = pull.provenance
    assert len(pull.records) == p.rows == len(served(dataset_id))
    assert p.asset_id == REGISTRY.get(dataset_id).asset_id
    assert p.agreement_id == f"syn-agreement-{dataset_id}"  # not the superseded one
    assert p.transfer_id and p.pages >= 1
    assert p.test_data and not p.truncated
    assert p.source == "connector"
    assert rig.time.sleeps == [0.5, 0.5] * (1 + len(REGISTRY.get(dataset_id).lookup.get("sources", [])))


def test_changed_asset_id():
    renamed = Registry({d.id: dataclasses.replace(d, asset_id=f"new {d.id}") for d in REGISTRY})
    assert Rig(renamed).pull("gr-irrigation").records


def with_paging(dataset_id, **changes):
    """With small pages where the registry's would take everything at once."""
    dataset = REGISTRY.get(dataset_id)
    if dataset.paging["style"] == "offset":
        changes = {"size": 50, **changes}
    return dataclasses.replace(dataset, paging={**dataset.paging, **changes})


@pytest.mark.parametrize("dataset_id", ["gr-crop-yield", "gr-irrigation"])
def test_paging_collects_every_page(dataset_id):
    pull = Rig().connector.pull(with_paging(dataset_id))
    assert pull.provenance.pages > 1 and not pull.provenance.truncated
    assert len(pull.records) == len(datasets.rows(dataset_id, NOW))


@pytest.mark.parametrize("dataset_id", ["gr-crop-yield", "gr-irrigation"])
def test_page_limit_is_reported(dataset_id):
    pull = Rig().connector.pull(with_paging(dataset_id, max_pages=1))
    assert pull.provenance.pages == 1
    assert pull.provenance.truncated
    assert pull.provenance.notes


def test_limit_equal_to_the_number_of_pages_is_not_truncated():
    pages = Rig().connector.pull(with_paging("gr-crop-yield")).provenance.pages
    assert not Rig().connector.pull(with_paging("gr-crop-yield", max_pages=pages)).provenance.truncated


def test_ignored_paging_parameters_are_reported():
    # The mock does not know these names, so every request gets the first page.
    pull = Rig().connector.pull(with_paging("gr-crop-yield", offset_param="nope", limit_param="nope"))
    assert pull.provenance.pages == 1
    assert pull.provenance.truncated


def test_the_source_summary_is_kept():
    pull = Rig().pull("gr-crop-yield")
    assert pull.provenance.meta["coverage"]["rowsWithoutArea"] == 1


def test_filters():
    pull = Rig().pull("gr-crop-yield", filters={"start_year": 2025, "end_year": 2025})
    assert {r["year"] for r in pull.records} == {2025}
    with pytest.raises(ValueError):
        Rig().pull("gr-crop-yield", filters={"colour": "red"})


def test_parsed_values_and_local_times():
    rig = Rig()
    air = rig.pull("moms-air-qualkity-measurements").records[0]
    assert air["entity_id"] in datasets.AIR_SENSORS and isinstance(air["pm10"], float)
    assert air["time"].utcoffset() == timedelta(hours=1)

    sent = served("moms-traffic-count")[0]
    traffic = rig.pull("moms-traffic-count").records[0]
    assert traffic["count"] == sent["count"] and traffic["time"].utcoffset() == timedelta(hours=1)

    # Sent in UTC, shown as local time in Athens (UTC+2 in winter).
    sent = datasets.rows("gr-soil-weather", NOW)[-1]["timestamp"]
    local = rig.pull("gr-soil-weather").records[-1]["timestamp"]
    assert local.hour == (int(sent[11:13]) + 2) % 24

    assert rig.pull("bike-hire-docking-stations").records[0]["totalSlotNumber"] > 0


def test_endpoint_is_used_as_returned():
    rig = Rig()
    rig.pull("cluj-parking")
    rig.pull("moms-streets")
    paths = [p for m, p, _ in rig.mock.requests if p.startswith("/public")]
    assert paths == ["/public", f"/public/{REGISTRY.get('moms-streets').asset_id}"]


@pytest.mark.parametrize("status", [401, 403])
def test_one_new_transfer_after_a_rejected_token(status, monkeypatch):
    rig = Rig()
    rig.pull("moms-streets")
    rig.pull("moms-streets")
    assert rig.count("POST", "/transferprocesses") == 1  # the EDR is cached

    if status == 401:
        rig.mock.expire_tokens()
    else:  # another dataset's token
        asset = REGISTRY.get("moms-streets").asset_id
        rig.pull("moms-settlements")
        wrong = rig.connector._edrs[REGISTRY.get("moms-settlements").asset_id]
        edr = rig.connector._edrs[asset]
        rig.connector._edrs[asset] = dataclasses.replace(edr, token=wrong.token)
    before = rig.count("POST", "/transferprocesses")
    assert rig.pull("moms-streets").records
    assert rig.count("POST", "/transferprocesses") == before + 1
    assert status in [c["status"] for c in rig.connector.calls]


def test_only_one_retry():
    rig = Rig(env={"ROSETTA_EDC_AUTH_PREFIX": "Wrong "})
    with pytest.raises(ConnectorError) as error:
        rig.pull("moms-streets")
    assert error.value.status == 401
    assert rig.count("POST", "/transferprocesses") == 2


def test_auth_prefix():
    rig = Rig(env={"ROSETTA_EDC_AUTH_PREFIX": "Bearer "})
    assert rig.pull("moms-streets").records
    header = [h["authorization"] for _, p, h in rig.mock.requests if p.startswith("/public")][0]
    assert header.startswith("Bearer syn-token-")


def test_management_key_only_goes_to_the_management_api():
    rig = Rig(env={"ROSETTA_EDC_API_KEY": "syn-key"}, api_key="syn-key")
    assert rig.pull("moms-streets").records
    for _, path, headers in rig.mock.requests:
        assert ("x-api-key" in headers) == path.startswith("/api/management")


def test_missing_api_key():
    with pytest.raises(ConnectorError) as error:
        Rig(api_key="syn-key").pull("moms-streets")
    assert error.value.status == 401


def test_terminated_transfer():
    rig = Rig()
    rig.mock.terminated.add("moms-streets")
    with pytest.raises(ConnectorError, match="terminated"):
        rig.pull("moms-streets")


def test_timeout_and_poll_interval_are_configurable():
    rig = Rig(env={"ROSETTA_EDC_POLL_INTERVAL": "2", "ROSETTA_EDC_POLL_TIMEOUT": "6"})
    rig.mock.never_starts.add("moms-streets")
    with pytest.raises(ConnectorError, match="gave up after 6 s"):
        rig.pull("moms-streets")
    assert rig.time.sleeps == [2.0, 2.0, 2.0]


def test_late_data_address_is_retried():
    rig = Rig()
    rig.mock.dataaddress_404s = 2
    assert rig.pull("moms-streets").records
    assert rig.time.sleeps == [0.5] * 4


def test_every_management_path_is_configurable():
    paths = {
        "negotiations": "/x/negotiations", "agreements": "/x/agreements", "transfers": "/x/transfers",
        "state": "/x/transfers/{id}/s", "dataaddress": "/x/edr/{id}",
    }
    env = {f"ROSETTA_EDC_{name.upper()}_PATH": path for name, path in paths.items()}
    assert Rig(env=env, paths=paths).pull("moms-streets").records
    with pytest.raises(ConnectorError):
        Rig(paths=paths).pull("moms-streets")


def test_agreements_are_paged(monkeypatch):
    monkeypatch.setattr("rosetta.connector.edc.QUERY_LIMIT", 4)
    assert len(Rig().connector.agreements()) == 15


def test_no_agreement():
    rig = Rig()
    unknown = dataclasses.replace(REGISTRY.get("moms-streets"), asset_id="not-acquired")
    with pytest.raises(ConnectorError, match="no agreement"):
        rig.connector.pull(unknown)


def test_next_link_to_another_host_is_not_followed():
    class Response:
        status_code = 200
        headers = {"content-type": "application/json"}
        content = b'{"results": [{"a": 1}], "next": "https://elsewhere.example/page2"}'

    rig = Rig()
    real = rig.http.request
    seen = []

    def request(method, url, **options):
        if "/public" in url:
            seen.append(url)
            return Response()
        return real(method, url, **options)

    rig.http.request = request
    linked = dataclasses.replace(REGISTRY.get("gr-soil-weather"), paging={"style": "next", "next_field": "next"})
    pull = rig.connector.pull(linked)
    assert len(seen) == 1
    assert pull.provenance.truncated


def test_no_management_url():
    rig = Rig(env={"ROSETTA_EDC_MANAGEMENT_URL": ""})
    with pytest.raises(ConnectorError, match="not set"):
        Connector(rig.settings, rig.http).agreements()


@pytest.mark.parametrize(
    "item",
    [
        {"assetId": "a"}, {"edc:assetId": "a"}, {VOCAB + "assetId": "a"}, {"assetId": {"@value": "a"}},
        {"assetId": ["a"]}, {"edc:assetId": [{"@value": "a"}]},
    ],
)
def test_tolerant_reading(item):
    assert get_value(item, "assetId") == "a"
