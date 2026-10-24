"""Test Springer Nature Open Access API full-text JATS retrieval only.

Uses SPRINGER_API_KEY. Does not print the key, save content, or alter DAS Finder.
"""
from __future__ import annotations

import os
import sys
from xml.etree import ElementTree as ET

import requests

DOI = sys.argv[1] if len(sys.argv) > 1 else "10.1038/s41594-025-01517-5"
KEY = (os.getenv("SPRINGER_API_KEY") or "").strip()
ENDPOINT = "https://api.springernature.com/openaccess/jats"

if not KEY:
    raise SystemExit("SPRINGER_API_KEY is not configured.")

print("Springer Open Access API key configured: YES")
print("DOI:", DOI)
print("Testing Open Access JATS full text...")

try:
    response = requests.get(
        ENDPOINT,
        params={"q": f'(doi:"{DOI}")', "api_key": KEY},
        timeout=(15, 60),
    )
    print("HTTP status:", response.status_code)
    print("Content-Type:", response.headers.get("Content-Type", ""))
    print("Bytes returned:", len(response.content))

    if response.status_code != 200:
        print("Response preview:", response.text[:700].replace("\n", " "))
        raise SystemExit(1)

    root = ET.fromstring(response.content)
    articles = root.findall(".//article")
    bodies = root.findall(".//body")
    titles = [
        "".join(element.itertext()).strip()
        for element in root.findall(".//article-title")
    ]
    sections = [
        "".join(element.itertext()).strip()
        for element in root.findall(".//sec/title")
    ]

    print("Article elements:", len(articles))
    print("Body elements:", len(bodies))
    if titles:
        print("Article title:", titles[0][:300])

    print("Section headings found:", len(sections))
    if sections:
        print("Section heading sample:", " | ".join(sections[:20]))

    das_headings = [
        heading
        for heading in sections
        if any(
            token in heading.lower()
            for token in ("data avail", "data sharing", "code avail", "availability")
        )
    ]
    print("DAS-like headings:", " | ".join(das_headings) if das_headings else "NONE")

    if bodies:
        # First join all XML text nodes belonging to each body, then normalize
        # whitespace across the combined body text. Avoid joining lists from
        # str.split(), which caused the previous TypeError.
        body_text = " ".join(
            " ".join(body.itertext())
            for body in bodies
        )
        body_text = " ".join(body_text.split())
        print("Body text characters:", len(body_text))
        print("RESULT: FULL-TEXT JATS AVAILABLE")
    else:
        print("RESULT: API RESPONSE RECEIVED, BUT NO JATS BODY FOUND")

except requests.RequestException as exc:
    print("REQUEST ERROR:", type(exc).__name__, exc)
    raise SystemExit(1)
except ET.ParseError as exc:
    print("XML PARSE ERROR:", exc)
    print("Response preview:", response.text[:700].replace("\n", " "))
    raise SystemExit(1)

print("No Springer content was saved and no DAS Finder queue was modified.")
