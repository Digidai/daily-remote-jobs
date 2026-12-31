"""Where the job data comes from, and the links that credit it.

Every generated page, feed and data file names its source. The links carry
campaign tags so the source can see which list sent a visitor.
"""

from __future__ import annotations

from urllib.parse import quote, urlencode

from .config import Topic

NAME = "Metix AI"
DESCRIPTION = "the AI recruiter for interview-ready candidates"
SITE = "https://metix.ai/"
PLATFORM = "https://platform.metix.ai/"
LABEL = f"{NAME} (https://metix.ai)"


def campaign(topic: Topic) -> str:
    """The repository name, used to tell the sister lists apart."""
    return topic.repo.rsplit("/", 1)[-1]


def tagged(url: str, topic: Topic, medium: str) -> str:
    """Add campaign tags to a link that points at the data source."""
    tags = urlencode(
        {"utm_source": "github", "utm_medium": medium, "utm_campaign": campaign(topic)},
        quote_via=quote,
    )
    return f"{url}{'&' if '?' in url else '?'}{tags}"


def credit(topic: Topic, medium: str) -> str:
    """Short Markdown credit for the top of a generated page."""
    return f"Job data from [{NAME}]({tagged(SITE, topic, medium)})"


def footer(topic: Topic, medium: str) -> str:
    """Markdown footer for a generated page."""
    return (
        f"<sub>Job data from [{NAME}]({tagged(SITE, topic, medium)}), {DESCRIPTION}. "
        f"Build a list like this one with the "
        f"[{NAME} API]({tagged(PLATFORM, topic, medium)}).</sub>"
    )
