"""Command line entry point: ``python -m jobboard <command>``."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from . import __version__
from .client import DEFAULT_BASE_URL, MetixClient, MetixError
from .collect import build_where, collect
from .config import ConfigError, Topic, load_topic
from .render import RenderError, render_all
from .store import Store


def _say(message: str) -> None:
    print(message, flush=True)


def _today(value: str | None) -> date:
    return date.fromisoformat(value) if value else datetime.now(UTC).date()


def _client(topic: Topic) -> MetixClient:
    key = os.environ.get("METIX_KEY") or os.environ.get("MIRA_KEY") or ""
    if not key.strip():
        raise MetixError(401, "set the METIX_KEY environment variable to a Metix AI API key")
    return MetixClient(
        key.strip(),
        os.environ.get("METIX_BASE_URL", DEFAULT_BASE_URL),
        user_agent=f"jobboard/{__version__} (+https://github.com/{topic.repo})",
    )


def _with_overrides(topic: Topic, args: argparse.Namespace) -> Topic:
    changes = {
        name: getattr(args, name)
        for name in (
            "page_size",
            "max_pages",
            "details_per_category",
            "target_per_category",
            "max_details_per_run",
        )
        if getattr(args, name, None)
    }
    if not changes:
        return topic
    return dataclasses.replace(topic, budget=dataclasses.replace(topic.budget, **changes))


def cmd_validate(args: argparse.Namespace) -> int:
    topic = load_topic(args.config)
    for category in topic.categories:
        build_where(topic, category, list(topic.quality.exclude_companies), topic.lookback_days)
    budget = topic.budget
    ids = len(topic.categories) * budget.page_size * budget.max_pages
    details = min(budget.max_details_per_run, len(topic.categories) * budget.details_per_category)
    _say(f"{args.config} is valid: {topic.name}, {len(topic.categories)} categories")
    _say(
        f"worst case per run: {ids:,} ids and {details:,} records, "
        f"about {-(-ids // 25) + -(-details // 5)} API Credits"
    )
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    topic = load_topic(args.config)
    plan = {
        category.slug: build_where(
            topic, category, list(topic.quality.exclude_companies), topic.lookback_days
        )
        for category in topic.categories
    }
    _say(json.dumps(plan, indent=2, ensure_ascii=False))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    topic = load_topic(args.config)
    status = _client(topic).key_status()
    quota = status.get("user_quota") or {}
    _say(f"key active: {status.get('active')}")
    _say(f"API Credits remaining: {quota.get('quota_remaining')}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    topic = load_topic(args.config)
    store = Store.load(args.root)
    render_all(topic, store, _today(args.date))
    _say(f"rendered {len(store.jobs):,} roles")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    topic = _with_overrides(load_topic(args.config), args)
    today = _today(args.date)
    store = Store.load(args.root)
    client = _client(topic)

    status = client.key_status()
    if status.get("active") is False:
        raise MetixError(403, "the API key is not active")
    remaining = (status.get("user_quota") or {}).get("quota_remaining")
    if isinstance(remaining, (int, float)) and remaining < args.min_credits:
        raise MetixError(402, f"only {remaining} API Credits left, below --min-credits")

    expired = store.prune(today, topic.retention_days, topic.quality.throttle_days)
    report = collect(topic, client, store, today, lookback_days=args.lookback_days, log=_say)

    _say(
        f"added {len(report.added)}, expired {expired}, listed {len(store.jobs)}; "
        f"{report.ids_returned} ids and {report.details_read} records read, "
        f"about {client.credits} API Credits in {client.calls} calls"
    )
    if report.rejected:
        reasons = ", ".join(f"{reason} {n}" for reason, n in report.rejected.most_common())
        _say(f"left out: {reasons}")
    if args.dry_run:
        _say("dry run: nothing was written")
        return 0
    store.save(topic.name, today)
    render_all(
        topic,
        store,
        today,
        archive_day=today.isoformat() if report.added else None,
        record_history=True,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobboard", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", default="config/topic.toml", help="topic file to use")
    parser.add_argument("--root", default=".", type=Path, help="repository root")
    commands = parser.add_subparsers(dest="command", required=True)

    update = commands.add_parser("update", help="fetch new roles and rewrite the pages")
    update.add_argument("--date", help="run as if today were this day (YYYY-MM-DD, UTC)")
    update.add_argument("--dry-run", action="store_true", help="fetch but write nothing")
    update.add_argument("--lookback-days", type=int, help="override window.lookback_days")
    update.add_argument("--page-size", type=int)
    update.add_argument("--max-pages", type=int)
    update.add_argument("--details-per-category", type=int)
    update.add_argument("--target-per-category", type=int)
    update.add_argument("--max-details-per-run", type=int)
    update.add_argument(
        "--min-credits",
        type=int,
        default=200,
        help="stop before spending anything if fewer API Credits remain (default 200)",
    )
    update.set_defaults(run=cmd_update)

    render = commands.add_parser("render", help="rewrite the pages from data/jobs.json")
    render.add_argument("--date", help="date to print as the update day")
    render.set_defaults(run=cmd_render)

    commands.add_parser("validate", help="check the topic file").set_defaults(run=cmd_validate)
    commands.add_parser("plan", help="print the search sent for each category").set_defaults(
        run=cmd_plan
    )
    commands.add_parser("status", help="show whether the API key works").set_defaults(
        run=cmd_status
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ConfigError, RenderError, MetixError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
