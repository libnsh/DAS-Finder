"""Deterministic dataset-link extraction and Symplectic cross-reference."""
from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
DOI_RE = re.compile(r"(?<![\w.])10\.\d{4,9}/[^\s<>\"']+", re.I)
SPACED_DOI_URL_RE = re.compile(
    r"""
    https?\s*:\s*/\s*/\s*(?:dx\s*\.\s*)?doi\s*\.\s*org\s*/\s*
    (10\s*\.\s*\d{4,9}\s*/\s*[^\s;,<>\"']+(?:\s+[^\s;,<>\"']+)*)
    """,
    re.I | re.X,
)


def _trim(value: str) -> str:
    return (value or "").strip().rstrip(".,;:)]}")


def _normalise_spaced_doi_candidate(value: str) -> str:
    return _trim(re.sub(r"\s+", "", value or ""))


def extract_spaced_doi_links(text: str) -> list[str]:
    """Recover canonical DOI resolver URLs damaged by PDF whitespace."""
    found: list[str] = []
    for match in SPACED_DOI_URL_RE.finditer(text or ""):
        doi = _normalise_spaced_doi_candidate(match.group(1))
        if not re.fullmatch(r"10\.\d{4,9}/.+", doi, re.I):
            continue
        link = f"https://doi.org/{doi}"
        if link not in found:
            found.append(link)
    return found


def normalize_dataset_identifier(value: str) -> str:
    """Canonical comparison form while preserving raw values elsewhere."""
    raw = _trim(value)
    if not raw:
        return ""

    # Prefer an embedded DOI in resolver or repository URLs, including
    # Dryad paths such as /stash/dataset/doi:10.5061/...
    doi_match = re.search(r"10\.\d{4,9}/[^\s<>\"']+", raw, re.I)
    if doi_match:
        return _trim(doi_match.group(0)).split("#", 1)[0].split("?", 1)[0].lower()

    if raw.lower().startswith(("http://", "https://")):
        parts = urlsplit(raw)
        return urlunsplit(("https", parts.netloc.lower(), parts.path.rstrip("/"), "", ""))
    return raw.lower()


def extract_das_links(text: str) -> list[str]:
    """Extract unique raw HTTP(S) links and DOI identifiers from validated DAS text."""
    text = text or ""
    found: list[str] = []
    occupied = []
    for match in URL_RE.finditer(text):
        value = _trim(match.group(0))
        if value and value not in found:
            found.append(value)
        occupied.append(match.span())

    def inside_url(span):
        return any(span[0] >= a and span[1] <= b for a, b in occupied)

    for match in DOI_RE.finditer(text):
        if inside_url(match.span()):
            continue
        value = _trim(match.group(0))
        if value and value not in found:
            found.append(value)

    for link in extract_spaced_doi_links(text):
        if link not in found:
            found.append(link)
    return found


def split_symplectic_links(value: str) -> list[str]:
    """Extract identifiers from an original Symplectic cell without modifying that cell."""
    return extract_das_links(value or "")


def compare_dataset_links(symplectic_value: str, das_links: list[str]) -> str:
    sym_links = split_symplectic_links(symplectic_value)
    sym_norm = {normalize_dataset_identifier(x) for x in sym_links if normalize_dataset_identifier(x)}
    das_norm = {normalize_dataset_identifier(x) for x in das_links if normalize_dataset_identifier(x)}
    if not sym_norm and not das_norm:
        return "NEITHER_PRESENT"
    if sym_norm and not das_norm:
        return "SYMPLECTIC_ONLY"
    if das_norm and not sym_norm:
        return "DAS_ONLY"
    if sym_norm & das_norm:
        return "EXACT_IDENTIFIER_MATCH"
    return "BOTH_PRESENT_NO_MATCH"
