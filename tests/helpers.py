"""Shared fixtures: a tiny topic and an in-memory stand-in for the API."""

from __future__ import annotations

from typing import Any

from jobboard.client import QueryPage
from jobboard.config import parse_topic

RAW_TOPIC: dict[str, Any] = {
    "topic": {
        "name": "Test Jobs",
        "repo": "example/test-jobs",
        "noun": "test jobs",
        "tagline": "A list used by the tests.",
        "readme_rows_per_category": 2,
    },
    "window": {"lookback_days": 2, "retention_days": 14},
    "budget": {
        "page_size": 10,
        "max_pages": 2,
        "details_per_category": 10,
        "target_per_category": 3,
        "max_details_per_run": 20,
    },
    "quality": {
        "company_cap_per_run": 2,
        "company_cap_total": 3,
        "throttle_threshold": 4,
        "title_require": r"(?i)\bremote\b",
        "title_reject": r"(?i)not remote",
        "location_reject": r"^Fully\b",
        "exclude_companies": ["Blocked Inc"],
    },
    "base": [{"field": "title", "match": "remote"}],
    "category": [
        {"name": "Engineering", "slug": "engineering", "title_any": ["engineer", "developer"]},
        {"name": "Design", "slug": "design", "title_any": ["designer"]},
    ],
}


def make_topic(**overrides: Any):
    raw = {
        key: (dict(value) if isinstance(value, dict) else list(value))
        for key, value in RAW_TOPIC.items()
    }
    for section, values in overrides.items():
        if isinstance(values, dict):
            raw[section] = {**raw.get(section, {}), **values}
        else:
            raw[section] = values
    return parse_topic(raw)


def record(job_id: str, title: str, company: str, **extra: Any) -> dict[str, Any]:
    base = {
        "id": job_id,
        "title": title,
        "url": f"https://jobs.example/view/{job_id}",
        "apply_url": None,
        "employment_type": "Full-time",
        "seniority": "Mid-Senior level",
        "posted_date": "2026-03-09",
        "company": {"name": company},
        "location": {
            "city": "Berlin",
            "state": "Berlin",
            "country": "Germany",
            "display": "Berlin, Berlin, Germany",
        },
        "salary": {"min": None, "max": None, "currency": None, "period": None},
    }
    base.update(extra)
    return base


class FakeApi:
    """Serves canned pages per category, keyed by a word in the title filter."""

    def __init__(self, pages: dict[str, list[list[dict[str, Any]]]]):
        self.pages = pages
        self.queries: list[dict[str, Any]] = []
        self.detail_calls: list[list[str]] = []
        self._records = {
            r["id"]: r for batches in pages.values() for batch in batches for r in batch
        }

    def _bucket(self, where: dict[str, Any]) -> str:
        text = str(where)
        return next(name for name in self.pages if name in text)

    def query_jobs(self, where, size, after=None):
        self.queries.append({"where": where, "size": size, "after": after})
        batches = self.pages[self._bucket(where)]
        index = int(after) if after else 0
        batch = batches[index] if index < len(batches) else []
        more = str(index + 1) if index + 1 < len(batches) else None
        return QueryPage(ids=tuple(r["id"] for r in batch), total=sum(map(len, batches)), next=more)

    def get_jobs(self, job_ids):
        self.detail_calls.append(list(job_ids))
        return [self._records[i] for i in job_ids if i in self._records]
