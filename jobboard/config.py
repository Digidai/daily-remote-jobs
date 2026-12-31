"""Load and validate ``config/topic.toml``.

The topic file is the only thing that differs between the sister projects.
It describes what to search for, how much to fetch, and how to keep quality up.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Limits published by the Metix AI Query Spec.
MAX_CONDITIONS = 64
MAX_DEPTH = 6
MAX_PAGE_SIZE = 10_000

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_OPERATORS = {"eq", "in", "match", "gte", "gt", "lte", "lt", "exists"}
_COMPOSERS = {"all", "any", "not"}


class ConfigError(ValueError):
    """Raised when the topic file cannot be used."""


@dataclass(frozen=True)
class Category:
    name: str
    slug: str
    title_any: tuple[str, ...] = ()
    where: tuple[dict[str, Any], ...] = ()
    title_reject: re.Pattern[str] | None = None
    page_size: int | None = None
    target: int | None = None


@dataclass(frozen=True)
class Budget:
    page_size: int = 40
    max_pages: int = 2
    details_per_category: int = 20
    target_per_category: int = 12
    max_details_per_run: int = 200


@dataclass(frozen=True)
class Quality:
    company_cap_per_run: int = 2
    company_cap_total: int = 8
    max_locations: int = 6
    throttle_days: int = 7
    throttle_threshold: int = 5
    title_require: re.Pattern[str] | None = None
    title_reject: re.Pattern[str] | None = None
    location_reject: re.Pattern[str] | None = None
    exclude_companies: tuple[str, ...] = ()


@dataclass(frozen=True)
class Topic:
    name: str
    repo: str
    noun: str
    tagline: str
    lookback_days: int = 2
    retention_days: int = 14
    readme_rows_per_category: int = 8
    base: tuple[dict[str, Any], ...] = ()
    budget: Budget = field(default_factory=Budget)
    quality: Quality = field(default_factory=Quality)
    categories: tuple[Category, ...] = ()

    def category(self, slug: str) -> Category | None:
        return next((c for c in self.categories if c.slug == slug), None)


def _pattern(value: Any, where: str) -> re.Pattern[str] | None:
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{where} must be a regular expression string")
    try:
        return re.compile(value)
    except re.error as exc:
        raise ConfigError(f"{where} is not a valid regular expression: {exc}") from exc


def _positive(table: dict[str, Any], key: str, default: int, where: str) -> int:
    value = table.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{where}.{key} must be a positive integer")
    return value


def _strings(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ConfigError(f"{where} must be a list of non-empty strings")
    return tuple(v.strip() for v in value)


def check_node(node: Any, where: str, depth: int = 1) -> int:
    """Validate one Query Spec node and return the number of conditions in it."""
    if depth > MAX_DEPTH:
        raise ConfigError(f"{where} nests deeper than {MAX_DEPTH} levels")
    if not isinstance(node, dict) or not node:
        raise ConfigError(f"{where} must be a non-empty table")
    composers = _COMPOSERS & node.keys()
    if composers:
        if len(node) != 1:
            raise ConfigError(f"{where} mixes a composer with other keys")
        (composer,) = composers
        children = node[composer]
        if composer == "not" and isinstance(children, dict):
            children = [children]
        if not isinstance(children, list) or not children:
            raise ConfigError(f"{where}.{composer} must hold at least one condition")
        return sum(
            check_node(child, f"{where}.{composer}[{i}]", depth + 1)
            for i, child in enumerate(children)
        )
    if "field" not in node or not isinstance(node["field"], str):
        raise ConfigError(f"{where} needs a 'field' name")
    operators = _OPERATORS & node.keys()
    if len(operators) != 1 or len(node) != 2:
        raise ConfigError(f"{where} must carry exactly one operator next to 'field'")
    return 1


def _nodes(value: Any, where: str) -> tuple[dict[str, Any], ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ConfigError(f"{where} must be an array of tables")
    for i, node in enumerate(value):
        check_node(node, f"{where}[{i}]")
    return tuple(value)


def parse_topic(raw: dict[str, Any]) -> Topic:
    meta = raw.get("topic")
    if not isinstance(meta, dict):
        raise ConfigError("missing [topic] table")
    for key in ("name", "repo", "noun", "tagline"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            raise ConfigError(f"topic.{key} is required")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", meta["repo"]):
        raise ConfigError("topic.repo must look like 'owner/name'")

    window = raw.get("window", {})
    budget_raw = raw.get("budget", {})
    quality_raw = raw.get("quality", {})

    budget = Budget(
        page_size=_positive(budget_raw, "page_size", 40, "budget"),
        max_pages=_positive(budget_raw, "max_pages", 2, "budget"),
        details_per_category=_positive(budget_raw, "details_per_category", 20, "budget"),
        target_per_category=_positive(budget_raw, "target_per_category", 12, "budget"),
        max_details_per_run=_positive(budget_raw, "max_details_per_run", 200, "budget"),
    )
    if budget.page_size > MAX_PAGE_SIZE:
        raise ConfigError(f"budget.page_size cannot exceed {MAX_PAGE_SIZE}")

    quality = Quality(
        company_cap_per_run=_positive(quality_raw, "company_cap_per_run", 2, "quality"),
        company_cap_total=_positive(quality_raw, "company_cap_total", 8, "quality"),
        max_locations=_positive(quality_raw, "max_locations", 6, "quality"),
        throttle_days=_positive(quality_raw, "throttle_days", 7, "quality"),
        throttle_threshold=_positive(quality_raw, "throttle_threshold", 5, "quality"),
        title_require=_pattern(quality_raw.get("title_require"), "quality.title_require"),
        title_reject=_pattern(quality_raw.get("title_reject"), "quality.title_reject"),
        location_reject=_pattern(quality_raw.get("location_reject"), "quality.location_reject"),
        exclude_companies=_strings(
            quality_raw.get("exclude_companies"), "quality.exclude_companies"
        ),
    )

    categories_raw = raw.get("category")
    if not isinstance(categories_raw, list) or not categories_raw:
        raise ConfigError("at least one [[category]] is required")
    categories: list[Category] = []
    seen: set[str] = set()
    for i, item in enumerate(categories_raw):
        where = f"category[{i}]"
        if not isinstance(item, dict):
            raise ConfigError(f"{where} must be a table")
        name, slug = item.get("name"), item.get("slug")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError(f"{where}.name is required")
        if not isinstance(slug, str) or not _SLUG.fullmatch(slug):
            raise ConfigError(f"{where}.slug must be lowercase words joined by hyphens")
        if slug in seen:
            raise ConfigError(f"duplicate category slug '{slug}'")
        seen.add(slug)
        categories.append(
            Category(
                name=name.strip(),
                slug=slug,
                title_any=_strings(item.get("title_any"), f"{where}.title_any"),
                where=_nodes(item.get("where"), f"{where}.where"),
                title_reject=_pattern(item.get("title_reject"), f"{where}.title_reject"),
                page_size=_positive(item, "page_size", 0, where) if "page_size" in item else None,
                target=_positive(item, "target", 0, where) if "target" in item else None,
            )
        )

    topic = Topic(
        name=meta["name"].strip(),
        repo=meta["repo"].strip(),
        noun=meta["noun"].strip(),
        tagline=meta["tagline"].strip(),
        lookback_days=_positive(window, "lookback_days", 2, "window"),
        retention_days=_positive(window, "retention_days", 14, "window"),
        readme_rows_per_category=_positive(meta, "readme_rows_per_category", 8, "topic"),
        base=_nodes(raw.get("base"), "base"),
        budget=budget,
        quality=quality,
        categories=tuple(categories),
    )
    if not topic.base and any(not c.title_any and not c.where for c in topic.categories):
        raise ConfigError(
            "a category without title_any or where needs a [[base]] condition to search on"
        )
    return topic


def load_topic(path: str | Path) -> Topic:
    path = Path(path)
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} does not exist") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path} is not valid TOML: {exc}") from exc
    return parse_topic(raw)
