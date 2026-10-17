from dataclasses import dataclass
from urllib.parse import urlencode
import os
import time
import requests

from config import OPENALEX_BASE_URL, OPENALEX_PER_PAGE, INSTITUTION_OPENALEX_ID
from api.monitor import ApiUsage
from openalex_diagnostics import update_diagnostics


@dataclass
class FetchResult:
    works: list[dict]
    query_url: str
    expected_count: int | None
    usage: ApiUsage
    complete: bool
    error: str | None = None


def _api_key(explicit_key: str = "") -> str:
    return (explicit_key or os.getenv("OPENALEX_API_KEY", "")).strip()


def build_query(year: int, cursor: str = "*", key: str = "") -> tuple[str, dict]:
    filters = f"institutions.id:{INSTITUTION_OPENALEX_ID},publication_year:{year},type:article"
    params = {"filter": filters, "per_page": OPENALEX_PER_PAGE, "cursor": cursor}
    api_key = _api_key(key)
    if api_key:
        params["api_key"] = api_key
    return f"{OPENALEX_BASE_URL}/works?{urlencode(params)}", params


def public_query_url(year: int) -> str:
    _, params = build_query(year, "*", key="")
    params.pop("api_key", None)
    return f"{OPENALEX_BASE_URL}/works?{urlencode(params)}"


def _record(response, *, year, api_key, request_number, records_received, error=""):
    update_diagnostics(
        "corpus",
        operation="Corpus retrieval",
        source="API",
        year=year,
        api_key_supplied=bool(api_key),
        authenticated_request=bool(api_key),
        http_status=getattr(response, "status_code", None),
        credits_used=response.headers.get("X-RateLimit-Credits-Used") if response is not None else None,
        rate_limit=response.headers.get("X-RateLimit-Limit") if response is not None else None,
        rate_limit_remaining=response.headers.get("X-RateLimit-Remaining") if response is not None else None,
        rate_limit_reset=response.headers.get("X-RateLimit-Reset") if response is not None else None,
        requests_this_run=request_number,
        records_received=records_received,
        last_error=error,
    )


def fetch_corpus(year: int, key: str = "", timeout: int = 45, max_retries: int = 4) -> FetchResult:
    usage = ApiUsage()
    works, seen = [], set()
    cursor, expected_count, error = "*", None, None
    api_key = _api_key(key)
    request_number = 0

    with requests.Session() as session:
        while cursor:
            url, _ = build_query(year, cursor, key=api_key)
            payload = None
            for attempt in range(max_retries + 1):
                response = None
                try:
                    request_number += 1
                    response = session.get(url, timeout=timeout, headers={"User-Agent": "DAS-Finder/5.0-alpha"})
                    _record(response, year=year, api_key=api_key, request_number=request_number, records_received=len(works))
                    if response.status_code == 429 and attempt < max_retries:
                        usage.record_failure(); usage.retries += 1
                        retry_after = response.headers.get("Retry-After")
                        try: delay = float(retry_after) if retry_after else 2 ** attempt
                        except ValueError: delay = 2 ** attempt
                        time.sleep(min(delay, 60)); continue
                    response.raise_for_status()
                    payload = response.json(); usage.record_success(payload); break
                except (requests.RequestException, ValueError) as exc:
                    usage.record_failure()
                    _record(response, year=year, api_key=api_key, request_number=request_number, records_received=len(works), error=f"{type(exc).__name__}: {exc}")
                    if attempt >= max_retries:
                        return FetchResult(works, public_query_url(year), expected_count, usage, False, str(exc))
                    usage.retries += 1; time.sleep(min(2 ** attempt, 8))

            meta = payload.get("meta") or {}
            if expected_count is None: expected_count = meta.get("count")
            for work in payload.get("results") or []:
                work_id = work.get("id")
                if work_id and work_id not in seen:
                    seen.add(work_id); works.append(work)
            _record(response, year=year, api_key=api_key, request_number=request_number, records_received=len(works))
            cursor = meta.get("next_cursor")
            if not payload.get("results"): break

    complete = expected_count is not None and len(works) == expected_count
    if not complete:
        error = f"OpenAlex reported {expected_count} matches but {len(works)} unique records were retrieved."
    return FetchResult(works, public_query_url(year), expected_count, usage, complete, error)
