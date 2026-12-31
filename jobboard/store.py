"""Read and write the data files that make up the list's memory.

``data/jobs.json``   every role currently listed
``data/state.json``  bookkeeping: which postings were already looked at, and
                     which companies are temporarily left out of searches
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .model import Job
from .source import LABEL as SOURCE_LABEL

SCHEMA_VERSION = 1


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return data if isinstance(data, dict) else {}


def _dates(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if isinstance(v, str)}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    path.write_text(text, encoding="utf-8")


@dataclass
class Store:
    root: Path
    jobs: list[Job] = field(default_factory=list)
    seen: dict[str, str] = field(default_factory=dict)
    throttled: dict[str, str] = field(default_factory=dict)
    market: dict[str, Any] = field(default_factory=dict)
    market_days: int = 0
    last_run: str = ""

    @property
    def jobs_path(self) -> Path:
        return self.root / "data" / "jobs.json"

    @property
    def state_path(self) -> Path:
        return self.root / "data" / "state.json"

    @classmethod
    def load(cls, root: str | Path) -> Store:
        store = cls(root=Path(root))
        payload = read_json(store.jobs_path)
        store.jobs = [Job.from_dict(j) for j in payload.get("jobs", []) if isinstance(j, dict)]
        state = read_json(store.state_path)
        store.seen = _dates(state.get("seen"))
        store.throttled = _dates(state.get("throttled"))
        store.market = dict(state.get("market") or {})
        store.market_days = int(state.get("market_days") or 0)
        store.last_run = state.get("last_run") or ""
        for job in store.jobs:
            store.seen.setdefault(job.key, job.added)
        return store

    def throttled_companies(self, today: date, days: int) -> list[str]:
        cutoff = (today - timedelta(days=days)).isoformat()
        return sorted(name for name, day in self.throttled.items() if day >= cutoff)

    def prune(self, today: date, retention_days: int, throttle_days: int) -> int:
        """Drop expired roles and old bookkeeping. Returns how many roles left the list."""
        cutoff = (today - timedelta(days=retention_days)).isoformat()
        before = len(self.jobs)
        self.jobs = [j for j in self.jobs if j.posted >= cutoff]
        listed = {j.key for j in self.jobs}
        seen_cutoff = (today - timedelta(days=retention_days + 7)).isoformat()
        self.seen = {k: v for k, v in self.seen.items() if k in listed or v >= seen_cutoff}
        throttle_cutoff = (today - timedelta(days=throttle_days)).isoformat()
        self.throttled = {k: v for k, v in self.throttled.items() if v >= throttle_cutoff}
        return before - len(self.jobs)

    def sort(self) -> None:
        self.jobs.sort(key=lambda j: (j.company.lower(), j.title.lower(), j.key))
        self.jobs.sort(key=lambda j: (j.added, j.posted), reverse=True)

    def save(self, topic_name: str, today: date) -> None:
        self.sort()
        self.last_run = today.isoformat()
        write_json(
            self.jobs_path,
            {
                "schema_version": SCHEMA_VERSION,
                "topic": topic_name,
                "updated": today.isoformat(),
                "source": SOURCE_LABEL,
                "count": len(self.jobs),
                "jobs": [j.to_dict() for j in self.jobs],
            },
        )
        write_json(
            self.state_path,
            {
                "schema_version": SCHEMA_VERSION,
                "last_run": self.last_run,
                "market_days": self.market_days,
                "market": self.market,
                "throttled": dict(sorted(self.throttled.items())),
                "seen": dict(sorted(self.seen.items())),
            },
        )
