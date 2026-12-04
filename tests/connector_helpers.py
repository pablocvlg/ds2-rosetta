"""The mock Connector in-process behind the real client, with a fake clock."""

import os
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from mock.connector import create_app
from rosetta.catalog.registry import load_registry
from rosetta.config import get_settings
from rosetta.connector.edc import Connector

NOW = datetime(2026, 12, 4, 9, 30, tzinfo=UTC)
BASE = "http://localhost:19193/api/management"
REGISTRY = load_registry("config/datasets.yaml")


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
        self.connector = Connector(self.settings, self.http, sleep=self.time.sleep, clock=self.time.clock)

    def pull(self, dataset_id: str, **options):
        return self.connector.pull(self.registry.get(dataset_id), **options)

    def count(self, method: str, path_end: str) -> int:
        return sum(m == method and p.endswith(path_end) for m, p, _ in self.mock.requests)
