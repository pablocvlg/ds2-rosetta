"""What the API reads from: one Store, safe to call from several requests at once.

Also keeps each dataset's last entry (so the list can be shown without pulling),
each card for a short while (a large dataset takes a second or two) and each
profiled table for as long as its entry.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from rosetta.cards import add_shape_count, add_streets, build_card, labels_for, profile
from rosetta.catalog.registry import Dataset, load_registry
from rosetta.config import Settings, get_settings
from rosetta.store import Entry, Store

log = logging.getLogger(__name__)

WORKERS = 4  # datasets pulled at the same time
CARD_SECONDS = 60
REFRESH_SECONDS = 60  # shortest time between two forced refreshes
LIVE_BADGE = "LIVE · DS2 Connector"


class Library:
    def __init__(
        self,
        settings: Settings | None = None,
        store: Store | None = None,
        now: Callable[[], datetime] | None = None,
    ):
        self._settings = settings or (store.settings if store else None)
        self._store = store
        self._now = now or (lambda: datetime.now(UTC))
        self._guard = threading.Lock()
        self._refreshed: datetime | None = None
        self._locks: dict[str, threading.Lock] = {}
        self._seen: dict[str, Entry] = {}
        self._cards: dict[str, tuple[Entry, datetime, dict]] = {}
        self._tables: dict[str, tuple[Entry, profile.Table | None]] = {}

    def now(self) -> datetime:
        return self._now()

    # Created on first use, so that starting the app and /healthz touch no data.

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = get_settings()
        return self._settings

    @property
    def store(self) -> Store:
        with self._guard:
            if self._store is None:
                self._store = Store(self.settings, load_registry(self.settings.datasets_file), now=self._now)
            return self._store

    def _lock(self, dataset_id: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(dataset_id, threading.Lock())

    def entry(self, dataset_id: str) -> Entry:
        store = self.store
        with self._lock(dataset_id):  # one pull at a time per dataset
            entry = store.get(dataset_id)
            self._seen[dataset_id] = entry
            return entry

    def table(self, dataset_id: str) -> tuple[Entry, "profile.Table | None"]:
        """A known dataset's entry and its profiled table (None when unavailable)."""
        dataset = self.store.registry.get(dataset_id)
        entry = self.entry(dataset_id)
        cached = self._tables.get(dataset_id)
        if cached and cached[0] is entry:
            return cached
        table = None
        if entry.status != "unavailable":
            try:
                table = profile.build_table(dataset, entry.records)
            except Exception as error:  # odd data must not take the app down
                log.warning("%s: not profiled (%s)", dataset_id, type(error).__name__)
        self._tables[dataset_id] = (entry, table)
        return entry, table

    def refresh(self) -> dict:
        """Pulls every dataset again now, whatever its time to live.

        A request within REFRESH_SECONDS of the last one that pulled is ignored, so
        nobody can hammer the Connector through it; "refreshed" says which happened.
        """
        store = self.store
        now = self._now()
        with self._guard:  # claimed before pulling, so parallel requests pull once
            last = self._refreshed
            if last is not None and now - last < timedelta(seconds=REFRESH_SECONDS):
                ignored = True
            else:
                ignored, self._refreshed = False, now
        if ignored:
            return {**self.datasets(load=False), "refreshed": False}

        def pull(dataset: Dataset) -> None:
            with self._lock(dataset.id):
                self._seen[dataset.id] = store.refresh(dataset.id)

        registry = list(store.registry)
        if registry:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                list(pool.map(pull, registry))
        return {**self.datasets(load=False), "refreshed": True}

    def readiness(self) -> dict:
        """Whether the app can take questions. Pulls nothing and calls no one.

        Unavailable datasets and a missing LLM key do not make it unready.
        """
        try:
            count, mode = len(list(self.store.registry)), self.settings.mode
        except Exception as error:  # a bad setting
            log.warning("not ready (%s)", type(error).__name__)
            return {"ready": False, "reason": "the settings cannot be read"}
        if not count:
            return {"ready": False, "reason": "the dataset registry is empty or cannot be read"}
        return {"ready": True, "mode": mode, "datasets": count}

    def datasets(self, load: bool = True) -> dict:
        """Every dataset with its status. Without `load`, nothing is pulled."""
        registry = list(self.store.registry)
        if load and registry:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                list(pool.map(lambda d: self.entry(d.id), registry))
        items = [self._summary(d, self._seen.get(d.id)) for d in registry]
        return {
            "app_name": self.settings.app_name,
            "mode": self.settings.mode,
            "default_lang": self.settings.default_lang,
            "badges": self._badges(),
            "datasets": items,
        }

    def dataset_status(self, dataset_id: str) -> dict | None:
        """Pulls one dataset (if due) and says how it went; None for an unknown id."""
        dataset = self.store.registry.get(dataset_id)
        if dataset is None:
            return None
        entry = self.entry(dataset_id)
        return {**self._summary(dataset, entry), "badges": self._badges()}

    def _summary(self, dataset: Dataset, entry: Entry | None) -> dict:
        provenance = entry.provenance if entry else None
        return {
            "id": dataset.id,
            "pilot": dataset.pilot,
            "title": dataset.title,
            "kind": dataset.kind,
            "default_lang": dataset.default_lang,
            "status": entry.status if entry else "not_loaded",
            "error": entry.error if entry else "",
            "no_access": bool(entry and entry.no_access),
            "rows": len(entry.records) if provenance else None,
            "fetched_at": provenance.fetched_at.isoformat(timespec="seconds") if provenance else None,
            "labels": labels_for(provenance),
        }

    def _badges(self) -> list[str]:
        """What the header says about where the data comes from."""
        mode = self.settings.mode
        held = [e.provenance for e in list(self._seen.values()) if e.provenance is not None]
        test = any(p.test_data for p in held)
        if mode == "synthetic":
            return ["TEST DATA"]
        if mode == "replay":
            return ["SNAPSHOT", "TEST DATA"] if test else ["SNAPSHOT"]
        badges = [LIVE_BADGE] if any(not p.test_data and p.source == "connector" for p in held) else []
        if any(p.source == "snapshot" for p in held):
            badges.append("SNAPSHOT")
        if test:
            badges.append("TEST DATA")
        if self._seen and not held:
            badges.append("NO DATA")
        return badges

    def connector_log(self) -> dict:
        """The Connector calls so far, oldest first. Only live mode makes any."""
        connector = self.store.connector if self.settings.mode == "live" else None
        calls = list(connector.calls.copy()) if connector else []  # copy: pulls may be running
        return {"mode": self.settings.mode, "calls": calls}

    def card(self, dataset_id: str) -> dict | None:
        """The dataset's card, or None for an unknown id."""
        dataset = self.store.registry.get(dataset_id)
        if dataset is None:
            return None
        entry = self.entry(dataset_id)
        now = self._now()
        cached = self._cards.get(dataset_id)
        if cached and cached[0] is entry and now - cached[1] < timedelta(seconds=CARD_SECONDS):
            return cached[2]
        try:
            card = build_card(dataset, entry, now)
            card = add_shape_count(card, dataset, self.store.registry, self.store.get)
            card = add_streets(card, dataset, self.store.get)
        except Exception as error:  # odd data must not take the app down
            log.warning("%s: no card (%s)", dataset_id, type(error).__name__)
            message = f"the card could not be built ({type(error).__name__})"
            return build_card(dataset, Entry(dataset_id, "unavailable", error=message), now)
        self._cards[dataset_id] = (entry, now, card)
        return card
