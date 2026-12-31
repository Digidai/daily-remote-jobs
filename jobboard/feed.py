"""Build ``feed.xml``, an Atom feed of the roles added most recently."""

from __future__ import annotations

import re
from datetime import date
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

from . import source
from .config import Topic
from .model import Job

FEED_LIMIT = 60
# Characters that XML 1.0 does not allow, even when escaped.
_INVALID = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _text(value: str) -> str:
    return xml_escape(_INVALID.sub("", value))


def _attr(value: str) -> str:
    return quoteattr(_INVALID.sub("", value))


def feed_url(topic: Topic) -> str:
    return f"https://raw.githubusercontent.com/{topic.repo}/main/feed.xml"


def _stamp(iso: str) -> str:
    return f"{iso}T00:00:00Z"


def _summary(topic: Topic, job: Job, category: str) -> str:
    facts = [job.company, job.location or "Location not specified", job.employment_type, job.salary]
    line = " · ".join(html_escape(fact) for fact in facts if fact)
    home = f"https://github.com/{topic.repo}"
    return (
        f"<p>{line}</p>"
        f"<p>{html_escape(category)} · posted {html_escape(job.posted)}</p>"
        f'<p>From <a href="{html_escape(home)}">{html_escape(topic.name)}</a>. '
        f'Job data from <a href="{html_escape(source.tagged(source.SITE, topic, "feed"))}">'
        f"{source.NAME}</a>.</p>"
    )


def _entry(topic: Topic, job: Job, category: str) -> str:
    title = f"{job.title} at {job.company}"
    if job.location:
        title += f" ({job.location})"
    return "\n".join(
        [
            "  <entry>",
            f"    <id>urn:jobboard:{_text(topic.repo)}:{_text(job.key)}</id>",
            f"    <title>{_text(title)}</title>",
            f"    <link href={_attr(job.url)}/>",
            f"    <published>{_stamp(job.posted)}</published>",
            f"    <updated>{_stamp(job.added)}</updated>",
            f"    <category term={_attr(job.category)} label={_attr(category)}/>",
            f'    <content type="html">{_text(_summary(topic, job, category))}</content>',
            "  </entry>",
        ]
    )


def render_feed(topic: Topic, jobs: list[Job], today: date, limit: int = FEED_LIMIT) -> str:
    """Return the feed for the newest ``limit`` roles. ``jobs`` must be sorted newest first."""
    names = {c.slug: c.name for c in topic.categories}
    home = f"https://github.com/{topic.repo}"
    updated = max((job.added for job in jobs), default=today.isoformat())
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
        f"  <id>{_text(home)}</id>",
        f"  <title>{_text(topic.name)}</title>",
        f"  <subtitle>{_text(topic.tagline)}</subtitle>",
        f'  <link rel="self" type="application/atom+xml" href={_attr(feed_url(topic))}/>',
        f'  <link rel="alternate" type="text/html" href={_attr(home)}/>',
        f"  <updated>{_stamp(updated)}</updated>",
        f"  <author><name>{_text(topic.name)}</name><uri>{_text(home)}</uri></author>",
        f"  <rights>Job data from {_text(source.LABEL)}. "
        "Postings belong to the employers that published them.</rights>",
    ]
    lines.extend(_entry(topic, job, names.get(job.category, job.category)) for job in jobs[:limit])
    lines.append("</feed>")
    return "\n".join(lines) + "\n"
