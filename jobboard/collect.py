"""Search each category, read the postings that are new, and keep the good ones."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Protocol

from .client import QueryPage
from .config import MAX_CONDITIONS, Category, Topic, check_node
from .model import (
    Job,
    clean_text,
    company_key,
    dedupe_key,
    format_salary,
    job_key,
    location_of,
    safe_url,
)
from .store import Store


class JobsApi(Protocol):
    def query_jobs(
        self, where: dict[str, Any], size: int, after: str | None = None
    ) -> QueryPage: ...

    def get_jobs(self, job_ids: list[str] | tuple[str, ...]) -> list[dict[str, Any]]: ...


@dataclass
class Report:
    added: list[Job] = field(default_factory=list)
    rejected: Counter = field(default_factory=Counter)
    per_category: Counter = field(default_factory=Counter)
    ids_returned: int = 0
    details_read: int = 0


def build_where(
    topic: Topic, category: Category, excluded: list[str], lookback_days: int
) -> dict[str, Any]:
    """Compose the Query Spec tree for one category."""
    nodes: list[dict[str, Any]] = [dict(node) for node in topic.base]
    if len(category.title_any) == 1:
        nodes.append({"field": "title", "match": category.title_any[0]})
    elif category.title_any:
        nodes.append({"any": [{"field": "title", "match": t} for t in category.title_any]})
    nodes.extend(dict(node) for node in category.where)
    nodes.append({"field": "posted_date", "gte": f"now-{lookback_days}d"})
    if excluded:
        nodes.append({"not": {"field": "company.name", "in": list(excluded)}})
    where = {"all": nodes}
    conditions = check_node(where, f"category '{category.slug}'")
    if conditions > MAX_CONDITIONS:
        raise ValueError(
            f"category '{category.slug}' needs {conditions} conditions, "
            f"the API accepts {MAX_CONDITIONS}"
        )
    return where


def collect(
    topic: Topic,
    api: JobsApi,
    store: Store,
    today: date,
    *,
    lookback_days: int | None = None,
    log: Callable[[str], None] = lambda _message: None,
) -> Report:
    """Run every category search and add the accepted roles to ``store``."""
    quality, budget = topic.quality, topic.budget
    lookback = lookback_days or topic.lookback_days
    oldest = (today - timedelta(days=topic.retention_days)).isoformat()
    report = Report()

    blocked = {company_key(name) for name in quality.exclude_companies}

    by_role: dict[str, Job] = {dedupe_key(j.company, j.title): j for j in store.jobs}
    company_total = Counter(company_key(j.company) for j in store.jobs)
    company_run: Counter = Counter()
    company_read: Counter = Counter()
    details_left = budget.max_details_per_run
    if store.market_days != lookback:
        store.market, store.market_days = {}, lookback

    def consider(record: dict[str, Any], category: Category) -> str | None:
        """Add the record to the store, or return the reason it was left out."""
        raw_id = record.get("id")
        title = clean_text(record.get("title"), 140)
        company_field = record.get("company")
        company_name = company_field.get("name") if isinstance(company_field, dict) else None
        company = clean_text(company_name, 80)
        url = safe_url(record.get("apply_url")) or safe_url(record.get("url"))
        posted = record.get("posted_date")
        if not (isinstance(raw_id, str) and title and company and url):
            return "incomplete"
        if not isinstance(posted, str) or len(posted) < 10:
            return "incomplete"
        posted = posted[:10]
        if posted < oldest or posted > today.isoformat():
            return "outside window"
        if quality.title_require and not quality.title_require.search(title):
            return "off topic"
        if quality.title_reject and quality.title_reject.search(title):
            return "title filter"
        if category.title_reject and category.title_reject.search(title):
            return "title filter"
        firm = company_key(company)
        if firm in blocked:
            return "excluded company"
        company_read[firm] += 1
        if company_read[firm] >= quality.throttle_threshold:
            # One employer is crowding the results: leave it out of later searches.
            store.throttled[company] = today.isoformat()

        location, country = location_of(record)
        if quality.location_reject and quality.location_reject.search(location):
            # The place is an artefact of the source posting, not a real location.
            location, country = "", ""
        role = dedupe_key(company, title)
        existing = by_role.get(role)
        if existing is not None:
            known = {existing.location, *existing.more_locations}
            room = len(existing.more_locations) < quality.max_locations - 1
            if location and location not in known and room:
                existing.more_locations.append(location)
            return "duplicate role"
        if company_run[firm] >= quality.company_cap_per_run:
            return "company cap"
        if company_total[firm] >= quality.company_cap_total:
            return "company cap"

        job = Job(
            key=job_key(raw_id),
            title=title,
            company=company,
            location=location,
            country=country,
            category=category.slug,
            posted=posted,
            added=today.isoformat(),
            url=url,
            employment_type=clean_text(record.get("employment_type"), 30),
            seniority=clean_text(record.get("seniority"), 30),
            salary=format_salary(record.get("salary")),
        )
        store.jobs.append(job)
        by_role[role] = job
        company_run[firm] += 1
        company_total[firm] += 1
        report.added.append(job)
        report.per_category[category.slug] += 1
        return None

    for category in topic.categories:
        throttled = store.throttled_companies(today, quality.throttle_days)
        excluded = sorted({*quality.exclude_companies, *throttled})
        where = build_where(topic, category, excluded, lookback)
        page_size = category.page_size or budget.page_size
        target = category.target or budget.target_per_category
        read = accepted = 0
        after: str | None = None
        for page_number in range(budget.max_pages):
            page = api.query_jobs(where, page_size, after)
            report.ids_returned += len(page.ids)
            if page_number == 0:
                store.market[category.slug] = page.total if page.total is not None else 0
            room = min(budget.details_per_category - read, details_left)
            fresh = [i for i in page.ids if job_key(i) not in store.seen][: max(room, 0)]
            if fresh:
                records = api.get_jobs(fresh)
                read += len(fresh)
                details_left -= len(fresh)
                report.details_read += len(fresh)
                for raw_id in fresh:
                    store.seen[job_key(raw_id)] = today.isoformat()
                for record in records:
                    reason = consider(record, category)
                    if reason is None:
                        accepted += 1
                    else:
                        report.rejected[reason] += 1
            if accepted >= target or not page.next or not page.ids:
                break
            if read >= budget.details_per_category or details_left <= 0:
                break
            after = page.next
        log(
            f"{category.slug}: {accepted} added, {read} read, "
            f"{store.market.get(category.slug)} matching in the last {lookback} days"
        )
        if details_left <= 0:
            log("detail budget for this run is used up")
            break
    return report
