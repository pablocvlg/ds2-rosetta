"""No token or API key in the call log, CLI output, Python logs or snapshots."""

import logging

from mock import datasets
from rosetta.ingest import fetch
from rosetta.store import Store
from tests.connector_helpers import Rig

API_KEY = "syn-secret-management-key"
LLM_KEY = "syn-secret-llm-key"


def test_no_secrets_anywhere(capsys, caplog):
    caplog.set_level(logging.DEBUG)
    rig = Rig(env={"ROSETTA_EDC_API_KEY": API_KEY, "ROSETTA_LLM_API_KEY": LLM_KEY}, api_key=API_KEY)
    run = lambda *argv: fetch.main(list(argv), settings=rig.settings, connector=rig.connector)

    # Normal runs.
    assert run("--list") == 0
    for dataset_id in datasets.DATASETS:
        assert run("--dataset", dataset_id) == 0

    # Failures: rejected token, broken dataset, and an HTTP error that quotes the headers.
    rig.mock.expire_tokens()
    assert run("--dataset", "moms-streets") == 0
    rig.mock.broken_data.add("moms-streets")
    assert run("--dataset", "moms-streets") == 1

    real = rig.http.request

    def explode(method, url, headers=None, **options):
        if "/public" in url:
            raise RuntimeError(f"connection failed with headers {headers} for {url}")
        return real(method, url, headers=headers, **options)

    rig.http.request = explode
    assert run("--dataset", "moms-settlements") == 1
    store = Store(rig.settings, rig.registry, rig.connector)
    entry = store.get("moms-settlements")
    assert entry.status == "stale"  # its snapshot from the runs above

    tokens = {
        headers["authorization"] for _, path, headers in rig.mock.requests if path.startswith("/public")
    }
    assert len(tokens) >= 16
    secrets = tokens | {API_KEY, LLM_KEY}

    out = capsys.readouterr()
    snapshots = list((rig.settings.data_dir / "snapshots").glob("*"))
    assert len(snapshots) == 15
    places = {
        "call log": repr(list(rig.connector.calls)),
        "stdout": out.out,
        "stderr": out.err,
        "logs": caplog.text,
        "store error": entry.error,
        "snapshots": "".join(p.read_text(encoding="utf-8") for p in snapshots),
        "settings and EDRs": repr(rig.settings) + repr(rig.connector._edrs),
    }
    for place, text in places.items():
        assert text, place
        for secret in secrets:
            assert secret not in text, f"a secret appears in the {place}"
    assert all("?" not in call["path"] for call in rig.connector.calls)
