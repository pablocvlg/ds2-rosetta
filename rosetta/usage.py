"""The usage log behind the data owner's view (docs/PLAN.md section 11).

One JSON line per answer in ${ROSETTA_DATA_DIR}/usage.jsonl. Writing or reading
it never breaks an answer.
"""

import json
import logging
import threading
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger(__name__)

LATEST_QUESTIONS = 3
_lock = threading.Lock()


class UsageLog:
    def __init__(self, data_dir: Path, keep_questions: bool = True, now=None):
        self.path = Path(data_dir) / "usage.jsonl"
        self.keep_questions = keep_questions
        self._now = now or (lambda: datetime.now(UTC))

    def record(self, *, lang: str, question: str, tools: list, datasets: list, fields: dict,
               agreements: dict, written_by: str) -> None:
        """`fields` and `agreements` are keyed by dataset id."""
        entry = {"time": self._now().isoformat(timespec="seconds"), "lang": lang, "tools": tools,
                 "datasets": datasets, "fields": fields, "agreements": agreements, "written_by": written_by}
        if self.keep_questions:
            entry["question"] = question
        try:
            with _lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as error:
            log.warning("usage not logged (%s)", type(error).__name__)

    def entries(self) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and isinstance(entry.get("datasets"), list):
                out.append(entry)
        return out

    def summary(self, dataset_id: str | None = None) -> dict:
        entries = self.entries()
        used: dict[str, list] = {}
        for entry in entries:
            for name in entry["datasets"]:
                used.setdefault(name, []).append(entry)
        if dataset_id:
            used = {dataset_id: used.get(dataset_id, [])}
        datasets = []
        for name, own in used.items():
            item = {
                "dataset_id": name,
                "questions": len(own),
                "last_used": max((e.get("time", "") for e in own), default=None),
                "languages": dict(Counter(e.get("lang", "") for e in own)),
                # One count per answer, so that each breakdown adds up to "questions".
                "tools": dict(Counter(" + ".join(sorted(set(e.get("tools") or []))) or "none" for e in own)),
                "fields": dict(Counter(f for e in own for f in (e.get("fields") or {}).get(name, []))),
                "agreements": sorted({a for e in own if (a := (e.get("agreements") or {}).get(name))}),
                "latest_questions": [],
            }
            if self.keep_questions:
                asked = [e["question"] for e in own if e.get("question")]
                item["latest_questions"] = asked[-LATEST_QUESTIONS:][::-1]
            datasets.append(item)
        datasets.sort(key=lambda d: (-d["questions"], d["dataset_id"]))
        return {"answers_logged": len(entries), "dataset_uses_total": sum(d["questions"] for d in datasets), "questions_stored": self.keep_questions, "datasets": datasets}
