"""The job record kept in this repository, and the helpers that build it."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

_WHITESPACE = re.compile(r"\s+")
_REFERENCE = re.compile(
    r"(?i)\b(?:ref|req|job|id)\s*[#:]?\s*[a-z]{0,3}\d{3,}\b|#\s*\d{3,}|\b\d{5,}\b"
)
_NON_WORD = re.compile(r"[^a-z0-9]+")

_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "INR": "₹",
    "JPY": "¥",
    "CAD": "CA$",
    "AUD": "A$",
    "SGD": "S$",
    "CHF": "CHF ",
    "BRL": "R$",
}
_PERIODS = {"hour": "hr", "day": "day", "week": "wk", "month": "mo", "year": "yr"}
# Below these figures a salary is almost certainly filed under the wrong period.
_PERIOD_FLOOR = {"year": 1000, "month": 100}


@dataclass
class Job:
    key: str
    title: str
    company: str
    location: str
    category: str
    posted: str
    added: str
    url: str
    country: str = ""
    employment_type: str = ""
    seniority: str = ""
    salary: str = ""
    more_locations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Job:
        names = cls.__dataclass_fields__
        return cls(**{k: v for k, v in data.items() if k in names})


def clean_text(value: Any, limit: int = 160) -> str:
    """Collapse whitespace and drop control characters from untrusted text."""
    if not isinstance(value, str):
        return ""
    text = "".join(ch for ch in value if ch.isprintable() or ch.isspace())
    text = _WHITESPACE.sub(" ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def job_key(job_id: str) -> str:
    """Stable public key for a posting. The provider id itself is never stored."""
    return hashlib.sha256(job_id.encode("utf-8")).hexdigest()[:16]


def company_key(company: str) -> str:
    return _NON_WORD.sub(" ", company.lower()).strip()


def dedupe_key(company: str, title: str) -> str:
    """Same company and same role, ignoring reference numbers and punctuation."""
    title = _REFERENCE.sub(" ", title.lower())
    return f"{company_key(company)}|{_NON_WORD.sub(' ', title).strip()}"


def safe_url(value: Any) -> str:
    """Return an http(s) URL that is safe to place inside a Markdown link, or ''."""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    try:
        parts = urlsplit(value)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    if any(ch.isspace() or ch in '<>"`' for ch in parts.netloc):
        return ""
    safe = "/:@!$&'*+,;=~%-._"
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            quote(parts.path, safe=safe),
            quote(parts.query, safe=safe + "?"),
            "",
        )
    )


def _amount(value: float, compact: bool) -> str:
    if compact and value >= 1000:
        thousands = value / 1000
        text = f"{thousands:.1f}".rstrip("0").rstrip(".")
        return f"{text}k"
    if value == int(value):
        return f"{int(value):,}"
    return f"{value:,.2f}"


def format_salary(salary: Any) -> str:
    """Render the posting's own pay figures, such as ``$120k-$150k/yr``."""
    if not isinstance(salary, dict):
        return ""
    low, high = salary.get("min"), salary.get("max")
    currency, period = salary.get("currency"), salary.get("period")
    numbers = [v for v in (low, high) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    numbers = [float(v) for v in numbers if v > 0]
    if not numbers or not isinstance(currency, str) or period not in _PERIODS:
        return ""
    low_value, high_value = min(numbers), max(numbers)
    if high_value < _PERIOD_FLOOR.get(period, 0):
        return ""
    symbol = _SYMBOLS.get(currency.upper(), f"{currency.upper()} ")
    compact = period == "year"
    if low_value == high_value:
        body = f"{symbol}{_amount(low_value, compact)}"
    else:
        body = f"{symbol}{_amount(low_value, compact)}-{symbol}{_amount(high_value, compact)}"
    return f"{body}/{_PERIODS[period]}"


def location_of(record: dict[str, Any]) -> tuple[str, str]:
    """Return ``(display, country)`` for a detail record."""
    location = record.get("location")
    if not isinstance(location, dict):
        return "", ""
    country = clean_text(location.get("country"), 60)
    display = clean_text(location.get("display"), 80)
    if not display:
        parts = [clean_text(location.get(k), 40) for k in ("city", "state", "country")]
        display = ", ".join(p for p in parts if p)
    return display, country
