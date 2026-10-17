import os
import re
from urllib.parse import quote

from cache_store import metadata_path, read_json, write_json
from http_client import CLIENT
from openalex_diagnostics import update_diagnostics


def normalize_doi(v):
    s = str(v or '').strip()
    s = re.sub(r'^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)', '', s, flags=re.I)
    m = re.search(r'10\.\d{4,9}/\S+', s, re.I)
    return m.group(0).rstrip('.,;)').lower() if m else ''


def _api_key(explicit_key=''):
    return (explicit_key or os.getenv('OPENALEX_API_KEY', '')).strip()


def get_work(d, key=''):
    p = metadata_path(d)
    x = read_json(p)
    api_key = _api_key(key)
    if x:
        update_diagnostics(
            "assessment",
            operation="Metadata lookup",
            source="CACHE",
            doi=d,
            api_key_supplied=bool(api_key),
            authenticated_request=False,
            http_status=None,
            credits_used=None,
            rate_limit=None,
            rate_limit_remaining=None,
            rate_limit_reset=None,
            last_error="",
        )
        return x

    params = {'api_key': api_key} if api_key else {}
    try:
        r = CLIENT.get(
            f'https://api.openalex.org/works/https://doi.org/{quote(d, safe="")}',
            params=params,
            timeout=30,
        )
        update_diagnostics(
            "assessment",
            operation="Metadata lookup",
            source="API",
            doi=d,
            api_key_supplied=bool(api_key),
            authenticated_request=bool(api_key),
            http_status=r.status_code,
            credits_used=r.headers.get('X-RateLimit-Credits-Used'),
            rate_limit=r.headers.get('X-RateLimit-Limit'),
            rate_limit_remaining=r.headers.get('X-RateLimit-Remaining'),
            rate_limit_reset=r.headers.get('X-RateLimit-Reset'),
            last_error="",
        )
        x = r.json()
        write_json(p, x)
        return x
    except Exception as exc:
        response = getattr(exc, "response", None)
        update_diagnostics(
            "assessment",
            operation="Metadata lookup",
            source="API",
            doi=d,
            api_key_supplied=bool(api_key),
            authenticated_request=bool(api_key),
            http_status=getattr(response, "status_code", None),
            credits_used=response.headers.get('X-RateLimit-Credits-Used') if response is not None else None,
            rate_limit=response.headers.get('X-RateLimit-Limit') if response is not None else None,
            rate_limit_remaining=response.headers.get('X-RateLimit-Remaining') if response is not None else None,
            rate_limit_reset=response.headers.get('X-RateLimit-Reset') if response is not None else None,
            last_error=f'{type(exc).__name__}: {exc}',
        )
        raise
