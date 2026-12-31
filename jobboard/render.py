"""Turn the stored roles into Markdown pages, a CSV file and a stats file."""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from datetime import date
from typing import Any

from . import source
from .config import Topic
from .feed import render_feed
from .model import Job
from .store import SCHEMA_VERSION, Store, read_json, write_json

_ESCAPE = re.compile(r"([\\`*_\[\]|~])")
_MARKER = "<!-- {edge}:{name} -->"
CSV_FIELDS = (
    "key",
    "title",
    "company",
    "location",
    "more_locations",
    "country",
    "employment_type",
    "seniority",
    "salary",
    "category",
    "posted",
    "added",
    "url",
    "source",
)
# Enough for three years of daily runs.
HISTORY_LIMIT = 1100


class RenderError(RuntimeError):
    pass


def escape(text: str) -> str:
    """Escape text that came from a job posting so it cannot alter the page."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return _ESCAPE.sub(r"\\\1", text)


def short_date(iso: str) -> str:
    try:
        day = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{day.strftime('%b')} {day.day}"


def long_date(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.strftime('%B')} {day.day}, {day.year}"


def count(value: Any) -> str:
    """Format a number, or pass through a capped total such as ``100000+``."""
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, str) and value.rstrip("+").isdigit():
        return f"{int(value.rstrip('+')):,}+"
    return ""


def roles(number: int) -> str:
    return f"{number:,} role" if number == 1 else f"{number:,} roles"


def _location(job: Job) -> str:
    place = escape(job.location) if job.location else "Not specified"
    if job.more_locations:
        extra = len(job.more_locations)
        place += f" <sub>+{extra} more</sub>"
    return place


def job_row(job: Job) -> str:
    role = f"[{escape(job.title)}]({job.url})"
    if job.salary:
        role += f"<br><sub>{escape(job.salary)}</sub>"
    cells = [
        role,
        escape(job.company),
        _location(job),
        escape(job.employment_type) or "&nbsp;",
        short_date(job.posted),
    ]
    return "| " + " | ".join(cells) + " |"


def job_table(jobs: list[Job]) -> str:
    lines = ["| Role | Company | Location | Type | Posted |", "| --- | --- | --- | --- | --- |"]
    lines.extend(job_row(job) for job in jobs)
    return "\n".join(lines)


def replace_block(text: str, name: str, body: str) -> str:
    start = _MARKER.format(edge="BEGIN", name=name)
    end = _MARKER.format(edge="END", name=name)
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    if not pattern.search(text):
        raise RenderError(f"README.md is missing the '{name}' block markers")
    return pattern.sub(lambda _m: f"{start}\n{body.strip()}\n{end}", text, count=1)


def _ordered(jobs: list[Job]) -> list[Job]:
    ordered = sorted(jobs, key=lambda j: (j.company.lower(), j.title.lower(), j.key))
    return sorted(ordered, key=lambda j: (j.posted, j.added), reverse=True)


def build_stats(topic: Topic, store: Store, today: date) -> dict[str, Any]:
    latest = max((j.added for j in store.jobs), default=today.isoformat())
    per_category = Counter(j.category for j in store.jobs)
    new_per_category = Counter(j.category for j in store.jobs if j.added == latest)
    return {
        "topic": topic.name,
        "source": source.LABEL,
        "updated": today.isoformat(),
        "latest_batch": latest,
        "open_roles": len(store.jobs),
        "added_in_latest_batch": sum(new_per_category.values()),
        "companies": len({j.company.lower() for j in store.jobs}),
        "countries": len({j.country for j in store.jobs if j.country}),
        "lookback_days": store.market_days or topic.lookback_days,
        "retention_days": topic.retention_days,
        "categories": [
            {
                "slug": c.slug,
                "name": c.name,
                "open_roles": per_category[c.slug],
                "added_in_latest_batch": new_per_category[c.slug],
                "market_postings": store.market.get(c.slug),
            }
            for c in topic.categories
        ],
    }


def render_summary(stats: dict[str, Any]) -> str:
    return (
        f"**Last updated:** {long_date(stats['updated'])} · "
        f"**{stats['open_roles']:,}** open roles · "
        f"**{stats['added_in_latest_batch']:,}** added in the latest update · "
        f"**{stats['companies']:,}** companies · "
        f"**{stats['countries']:,}** countries"
    )


def render_categories(topic: Topic, stats: dict[str, Any]) -> str:
    days = stats["lookback_days"]
    lines = [
        f"| Category | Open roles | Added in latest update | New postings seen ({days} days) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for item in stats["categories"]:
        link = f"[{escape(item['name'])}](jobs/{item['slug']}.md)"
        market = count(item["market_postings"]) or "n/a"
        lines.append(
            f"| {link} | {item['open_roles']:,} | {item['added_in_latest_batch']:,} | {market} |"
        )
    return "\n".join(lines)


def render_latest(topic: Topic, store: Store) -> str:
    parts: list[str] = []
    for category in topic.categories:
        jobs = _ordered([j for j in store.jobs if j.category == category.slug])
        if not jobs:
            continue
        shown = jobs[: topic.readme_rows_per_category]
        parts.append(f"### {category.name}\n\n{job_table(shown)}")
        parts.append(f"[See all {roles(len(jobs))} in {category.name}](jobs/{category.slug}.md)")
    if not parts:
        return "_No roles are listed yet. The next daily update will fill this section._"
    return "\n\n".join(parts)


def render_category_page(topic: Topic, category_name: str, jobs: list[Job], today: date) -> str:
    jobs = _ordered(jobs)
    head = [
        f"# {category_name}",
        "",
        f"Open {topic.noun} in this category: {len(jobs):,}. Newest first. "
        f"Updated {long_date(today.isoformat())}.",
        "",
        f"[Back to the full list](../README.md) · {source.credit(topic, 'category')}",
        "",
        "",
    ]
    body = job_table(jobs) if jobs else "_Nothing is listed in this category right now._"
    return "\n".join(head) + body + f"\n\n{source.footer(topic, 'category')}\n"


def render_archive_page(topic: Topic, day: str, jobs: list[Job]) -> str:
    names = {c.slug: c.name for c in topic.categories}
    lines = [
        f"# {topic.name}: {long_date(day)}",
        "",
        f"{roles(len(jobs))} added on this day. Some may have closed since.",
        "",
        f"[Back to the current list](../../README.md) · {source.credit(topic, 'archive')}",
    ]
    for category in topic.categories:
        group = _ordered([j for j in jobs if j.category == category.slug])
        if group:
            lines += ["", f"## {names[category.slug]}", "", job_table(group)]
    lines += ["", source.footer(topic, "archive")]
    return "\n".join(lines) + "\n"


def render_csv(jobs: list[Job]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
    writer.writeheader()
    for job in jobs:
        row = job.to_dict()
        row["more_locations"] = "; ".join(job.more_locations)
        row["source"] = source.NAME
        # A leading =, +, - or @ would be run as a formula by spreadsheet apps.
        for key, value in row.items():
            if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
                row[key] = "'" + value
        writer.writerow(row)
    return buffer.getvalue()


def build_snapshot(stats: dict[str, Any], store: Store, day: str) -> dict[str, Any]:
    """One day of counts for ``data/history.json``."""
    added = Counter(j.category for j in store.jobs if j.added == day)
    return {
        "date": day,
        "open_roles": stats["open_roles"],
        "added": sum(added.values()),
        "companies": stats["companies"],
        "countries": stats["countries"],
        "lookback_days": stats["lookback_days"],
        "categories": {
            item["slug"]: {
                "open_roles": item["open_roles"],
                "added": added[item["slug"]],
                "market_postings": item["market_postings"],
            }
            for item in stats["categories"]
        },
    }


def merge_history(days: Any, snapshot: dict[str, Any], limit: int = HISTORY_LIMIT) -> list[Any]:
    """Add a snapshot to the history, replacing an earlier one for the same day."""
    kept = [
        d
        for d in (days if isinstance(days, list) else [])
        if isinstance(d, dict) and isinstance(d.get("date"), str) and d["date"] != snapshot["date"]
    ]
    kept.append(snapshot)
    kept.sort(key=lambda d: d["date"])
    return kept[-limit:]


def render_all(
    topic: Topic,
    store: Store,
    today: date,
    *,
    archive_day: str | None = None,
    record_history: bool = False,
) -> None:
    """Rewrite every generated file under the repository root.

    ``record_history`` adds today's counts to ``data/history.json``. Only a real
    update should set it, so that re-rendering old data never rewrites the record.
    """
    root = store.root
    store.sort()
    stats = build_stats(topic, store, today)

    readme_path = root / "README.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme = replace_block(readme, "summary", render_summary(stats))
    readme = replace_block(readme, "categories", render_categories(topic, stats))
    readme = replace_block(readme, "latest", render_latest(topic, store))
    readme_path.write_text(readme, encoding="utf-8")

    pages = root / "jobs"
    pages.mkdir(exist_ok=True)
    wanted = {f"{c.slug}.md" for c in topic.categories}
    for stale in pages.glob("*.md"):
        if stale.name not in wanted:
            stale.unlink()
    for category in topic.categories:
        jobs = [j for j in store.jobs if j.category == category.slug]
        page = render_category_page(topic, category.name, jobs, today)
        (pages / f"{category.slug}.md").write_text(page, encoding="utf-8")

    if archive_day:
        added = [j for j in store.jobs if j.added == archive_day]
        if added:
            target = root / "archive" / archive_day[:4] / f"{archive_day}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(render_archive_page(topic, archive_day, added), encoding="utf-8")

    (root / "data").mkdir(exist_ok=True)
    (root / "data" / "jobs.csv").write_text(render_csv(store.jobs), encoding="utf-8")
    write_json(root / "data" / "stats.json", stats)
    (root / "feed.xml").write_text(render_feed(topic, store.jobs, today), encoding="utf-8")

    if record_history:
        history_path = root / "data" / "history.json"
        snapshot = build_snapshot(stats, store, today.isoformat())
        write_json(
            history_path,
            {
                "schema_version": SCHEMA_VERSION,
                "topic": topic.name,
                "source": source.LABEL,
                "days": merge_history(read_json(history_path).get("days"), snapshot),
            },
        )
