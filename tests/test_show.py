import pytest

from mock import datasets
from rosetta.cards import show
from rosetta.config import get_settings
from rosetta.store import Store
from tests.connector_helpers import NOW, REGISTRY, Rig


@pytest.mark.parametrize("dataset_id", datasets.DATASETS)
def test_prints_a_card_in_synthetic_mode(dataset_id, capsys):
    assert show.main([dataset_id], settings=get_settings({}), now=NOW) == 0
    out = capsys.readouterr().out
    assert dataset_id in out and "TEST DATA" in out
    assert "Rows: " in out and "Quality: " in out


def test_prints_every_card_in_live_mode(capsys):
    rig = Rig()
    store = Store(rig.settings, rig.registry, rig.connector, now=lambda: NOW)
    for dataset_id in datasets.DATASETS:
        assert show.main([dataset_id], settings=rig.settings, registry=rig.registry, store=store, now=NOW) == 0
        out = capsys.readouterr().out
        assert "TEST DATA" in out and "DS2 Connector" in out
        assert f"syn-agreement-{dataset_id}" in out


def test_conversions_and_flags_are_printed(capsys):
    assert show.main(["gr-crop-yield"], settings=get_settings({}), now=NOW) == 0
    assert "1 stremma = 0.1 ha" in capsys.readouterr().out
    assert show.main(["moms-air-qualkity-measurements"], settings=get_settings({}), now=NOW) == 0
    out = capsys.readouterr().out
    assert "was silent" in out and "impossible value" in out


def test_unknown_and_unavailable(capsys):
    assert show.main(["nope"], settings=get_settings({})) == 2
    assert "Unknown dataset" in capsys.readouterr().err
    rig = Rig()
    rig.mock.broken_data.add("cluj-parking")
    store = Store(rig.settings, REGISTRY, rig.connector)
    assert show.main(["cluj-parking"], settings=rig.settings, store=store) == 1
    assert "unavailable" in capsys.readouterr().out
