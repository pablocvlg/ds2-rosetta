import dataclasses

from rosetta.catalog.registry import Registry
from rosetta.config import get_settings
from rosetta.ingest import fetch
from rosetta.store import snapshot_path
from tests.connector_helpers import REGISTRY, Rig, WIRED


def run(rig, *argv):
    return fetch.main(list(argv), settings=rig.settings, connector=rig.connector)


def test_list_shows_agreements(capsys):
    rig = Rig()
    assert run(rig, "--list") == 0
    out = capsys.readouterr().out
    for dataset in WIRED:
        assert f"syn-agreement-{dataset.id}" in out
    assert out.count("NO AGREEMENT") == 1  # the one not wired yet


def test_list_shows_assets_missing_from_the_registry(capsys):
    # The Connector uses an id the registry does not have, as on the day.
    published = dataclasses.replace(REGISTRY.get("gr-irrigation"), asset_id="surprise-asset-id")
    rig = Rig(Registry({**REGISTRY.datasets, "gr-irrigation": published}))
    assert run(rig, "--list") == 0
    out = capsys.readouterr().out
    assert "NO AGREEMENT" in out
    assert "not in the registry" in out and "surprise-asset-id" in out


def test_dataset_saves_a_snapshot(capsys):
    rig = Rig()
    assert run(rig, "--dataset", "gr-crop-yield") == 0
    out = capsys.readouterr().out
    assert "TEST DATA" in out and "yield_per_stremma_kg" in out
    assert snapshot_path(rig.settings.data_dir, "gr-crop-yield").is_file()


def test_failures(capsys):
    rig = Rig()
    assert run(rig, "--dataset", "../etc") == 2
    rig.mock.broken_data.add("moms-streets")
    assert run(rig, "--dataset", "moms-streets") == 1
    assert "HTTP 500" in capsys.readouterr().err
    assert fetch.main(["--list"], settings=get_settings({})) == 2
