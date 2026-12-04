"""The mock Connector in-process behind the real client, with a fake clock."""

import os
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from mock import datasets
from mock.connector import create_app
from rosetta.catalog.registry import load_registry
from rosetta.config import get_settings
from rosetta.connector.edc import Connector
from rosetta.store import Store

NOW = datetime(2026, 12, 4, 9, 30, tzinfo=UTC)
BASE = "http://localhost:19193/api/management"
REGISTRY = load_registry("config/datasets.yaml")
WIRED = list(REGISTRY)


def served(dataset_id: str) -> list[dict]:
    """The rows a pull should bring: the whole mock dataset, or its recent window."""
    rows = datasets.rows(dataset_id, NOW)
    if dataset_id == "gr-soil-weather" and REGISTRY.get(dataset_id).window.get("hours"):
        newest = datetime.fromisoformat(rows[-1]["timestamp"].replace("Z", "+00:00"))
        since = newest - timedelta(hours=REGISTRY.get(dataset_id).window["hours"])
        return [r for r in rows if datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")) > since]
    days = REGISTRY.get(dataset_id).window.get("days")
    if REGISTRY.get(dataset_id).roles.get("missing_value") is not None:  # the newest days it holds
        last = max(r["date-time"][:10] for r in rows)
        since = (datetime.fromisoformat(last) - timedelta(days=days - 1)).date().isoformat()
        return [r for r in rows if r["date-time"][:10] >= since]
    if not days:
        return rows
    since = (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    return [r for r in rows if r["time"][:19] >= since]


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class Rig:
    def __init__(self, registry=REGISTRY, env=None, **mock_options):
        self.registry = registry
        self.app = create_app(registry, clock=lambda: NOW, **{"api_key": "", **mock_options})
        self.mock = self.app.state.mock
        self.settings = get_settings({
            "ROSETTA_MODE": "live",
            "ROSETTA_EDC_MANAGEMENT_URL": BASE,
            "ROSETTA_DATA_DIR": os.environ["ROSETTA_DATA_DIR"],  # the test's own folder
            **(env or {}),
        })
        self.time = FakeTime()
        self.http = TestClient(self.app)
        self.connector = Connector(self.settings, self.http, sleep=self.time.sleep, clock=self.time.clock,
                                   today=lambda: NOW)

    def pull(self, dataset_id: str, **options):
        if self.registry.get(dataset_id).lookup:  # through the store, which knows the ids
            store = Store(self.settings, self.registry, self.connector, now=lambda: NOW)
            return store._load(self.registry.get(dataset_id))
        return self.connector.pull(self.registry.get(dataset_id), **options)

    def count(self, method: str, path_end: str) -> int:
        return sum(m == method and p.endswith(path_end) for m, p, _ in self.mock.requests)
