"""Standalone Springer Nature API smoke test for DAS Finder.

Uses SPRINGER_API_KEY from the environment. The key is never printed.
Tests metadata first, then the Open Access endpoint for a known DOI.
This does not modify DAS Finder or any assessment queue.
"""
from __future__ import annotations

import json
import os
import sys

import requests

DOI = sys.argv[1] if len(sys.argv) > 1 else "10.1038/s41594-025-01517-5"
API_KEY = (os.getenv("SPRINGER_API_KEY") or "").strip()
TIMEOUT = (15, 45)


def request_json(name: str, url: str, params: dict) -> dict | None:
    print(f"\n=== {name} ===")
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
        print("HTTP status:", response.status_code)
        print("Content-Type:", response.headers.get("Content-Type", ""))
        if response.status_code != 200:
            print("Response preview:", response.text[:500].replace("\n", " "))
            return None
        data = response.json()
        records = data.get("records") or []
        print("Records:", len(records))
        if records:
            record = records[0]
            print("Identifier:", record.get("identifier") or record.get("doi") or "")
            print("Title:", record.get("title") or "")
            print("Publication:", record.get("publicationName") or "")
            print("Publisher:", record.get("publisher") or "")
            print("Open access:", record.get("openaccess") or record.get("openAccess") or "")
            print("URL:", record.get("url") or "")
            print("Record keys:", ", ".join(sorted(record.keys())))
        return data
    except requests.RequestException as exc:
        print("REQUEST ERROR:", type(exc).__name__, exc)
        return None
    except (ValueError, json.JSONDecodeError) as exc:
        print("JSON ERROR:", type(exc).__name__, exc)
        return None


def main() -> int:
    if not API_KEY:
        print("SPRINGER_API_KEY is not configured in this PowerShell session.")
        return 2

    print("Springer API key configured: YES")
    print("Test DOI:", DOI)

    # Official Meta API v2 supports DOI search and is a safe first test of the key.
    meta = request_json(
        "Springer Nature Meta API v2",
        "https://api.springernature.com/meta/v2/json",
        {
            "q": f'doi:"{DOI}"',
            "p": 1,
            "s": 1,
            "api_key": API_KEY,
        },
    )

    # Open Access API may provide full-text content for eligible OA records.
    oa = request_json(
        "Springer Nature Open Access API",
        "https://api.springernature.com/openaccess/json",
        {
            "q": f'doi:"{DOI}"',
            "p": 1,
            "s": 1,
            "api_key": API_KEY,
        },
    )

    print("\n=== Interpretation ===")
    if meta is None:
        print("Meta API did not succeed. Check the HTTP status/response above.")
    elif not (meta.get("records") or []):
        print("Meta API authenticated but returned no record for this DOI.")
    else:
        print("Meta API key/DOI lookup succeeded.")

    if oa is None:
        print("Open Access endpoint did not succeed for this request.")
    elif not (oa.get("records") or []):
        print("Open Access endpoint returned no OA record for this DOI.")
    else:
        print("Open Access endpoint returned a record. Inspect its keys above before wiring full text into DAS Finder.")

    print("\nNo files or DAS Finder queues were modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
