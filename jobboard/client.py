"""A minimal client for the Metix AI jobs API.

Only two routes are used, and both are part of the public contract:

* ``POST /v1/jobs/query`` returns job ids for a Query Spec tree.
* ``POST /entity/v1/jobs/detail-by-id`` turns up to 100 ids into records.

Docs: https://platform.metix.ai/docs
"""

from __future__ import annotations

import contextlib
import json
import math
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import __version__

DEFAULT_BASE_URL = "https://mira-api.metix.ai"
DETAIL_BATCH = 100
# Record paths requested from the detail route. Descriptions are left out on
# purpose: the lists link to the original posting instead of copying it.
DETAIL_FIELDS = (
    "id",
    "title",
    "url",
    "apply_url",
    "employment_type",
    "seniority",
    "posted_date",
    "company.name",
    "location",
    "salary",
)
_RETRY_STATUS = {429, 500, 502, 503, 504}


class MetixError(RuntimeError):
    """An API call that could not be completed."""

    def __init__(self, status: int, message: str, error_code: str | None = None):
        super().__init__(f"Metix AI API error {status}: {message}")
        self.status = status
        self.error_code = error_code


@dataclass(frozen=True)
class QueryPage:
    ids: tuple[str, ...]
    total: int | str | None
    next: str | None


Transport = Callable[[urllib.request.Request, float], tuple[int, dict[str, str], bytes]]


def _urllib_transport(request: urllib.request.Request, timeout: float):
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


class MetixClient:
    def __init__(
        self,
        key: str,
        base_url: str = DEFAULT_BASE_URL,
        *,
        user_agent: str | None = None,
        timeout: float = 60.0,
        retries: int = 4,
        transport: Transport = _urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not key:
            raise MetixError(401, "no API key was provided")
        if not base_url.startswith("https://"):
            raise MetixError(400, "the API base URL must use https")
        self._key = key
        self._base_url = base_url.rstrip("/")
        self._user_agent = user_agent or f"jobboard/{__version__}"
        self._timeout = timeout
        self._retries = retries
        self._transport = transport
        self._sleep = sleep
        self.credits = 0
        self.calls = 0

    # -- transport ---------------------------------------------------------

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Accept": "application/json",
            "User-Agent": self._user_agent,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        last: MetixError | None = None
        for attempt in range(self._retries + 1):
            request = urllib.request.Request(  # noqa: S310
                self._base_url + path, data=data, headers=headers, method=method
            )
            try:
                status, response_headers, payload = self._transport(request, self._timeout)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = MetixError(0, f"network error: {exc}")
                self._backoff(attempt, None)
                continue
            self.calls += 1
            try:
                envelope = json.loads(payload.decode("utf-8")) if payload else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                envelope = {}
            if status == 200 and isinstance(envelope, dict) and envelope.get("code", 200) == 200:
                return envelope.get("data")
            message = envelope.get("msg") if isinstance(envelope, dict) else None
            error_code = envelope.get("error_code") if isinstance(envelope, dict) else None
            last = MetixError(status, message or "unexpected response", error_code)
            if status not in _RETRY_STATUS or attempt == self._retries:
                break
            retry_after = {k.lower(): v for k, v in response_headers.items()}.get("retry-after")
            self._backoff(attempt, retry_after)
        assert last is not None
        raise last

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        delay = min(2.0 * (2**attempt), 30.0)
        if retry_after:
            with contextlib.suppress(ValueError):
                delay = min(max(float(retry_after), 1.0), 90.0)
        self._sleep(delay)

    # -- public routes -----------------------------------------------------

    def key_status(self) -> dict[str, Any]:
        """Free call that reports whether the key is active and what quota is left."""
        return self._request("GET", "/auth/key/status") or {}

    def query_jobs(self, where: dict[str, Any], size: int, after: str | None = None) -> QueryPage:
        body: dict[str, Any] = {"where": where, "size": size}
        if after:
            body["after"] = after
        data = self._request("POST", "/v1/jobs/query", body) or {}
        ids = tuple(i for i in data.get("job_ids") or [] if isinstance(i, str))
        self.credits += math.ceil(len(ids) / 25)
        return QueryPage(ids=ids, total=data.get("total"), next=data.get("next") or None)

    def get_jobs(self, job_ids: list[str] | tuple[str, ...]) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        for start in range(0, len(job_ids), DETAIL_BATCH):
            batch = list(job_ids[start : start + DETAIL_BATCH])
            data = (
                self._request(
                    "POST",
                    "/entity/v1/jobs/detail-by-id",
                    {"job_ids": batch, "_source": list(DETAIL_FIELDS)},
                )
                or {}
            )
            found = [r for r in data.get("results") or [] if isinstance(r, dict)]
            self.credits += math.ceil(len(found) / 5)
            records.extend(found)
        return records
