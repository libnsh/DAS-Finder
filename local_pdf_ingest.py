"""Conservative local-folder publisher VoR PDF ingestion for DAS Finder.

PDFs are matched to queue records only by an exact DOI found in the filename or
PDF text. Ambiguous, duplicate and unmatched files are reported but never run.
The UI workflow is explicitly for publisher version-of-record PDFs, so matched
local PDFs are given publisher_vor authority.
"""
from __future__ import annotations
import json
import os
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable
from urllib.parse import quote
from pypdf import PdfReader

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
_TRAILING = ".,;:)]}>\"'"


@dataclass
class PdfMatch:
    pdf: str
    status: str
    matched_doi: str = ""
    discovered_dois: str = ""
    note: str = ""

    def row(self) -> dict:
        return asdict(self)


def normalize_doi(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    value = re.sub(r"^doi:\s*", "", value)
    return value.rstrip(_TRAILING)


def extract_dois(text: str) -> list[str]:
    found: list[str] = []
    for match in DOI_RE.findall(text or ""):
        doi = normalize_doi(match)
        if doi and doi not in found:
            found.append(doi)
    return found


def _filename_candidates(path: Path) -> list[str]:
    stem = path.stem
    candidates = extract_dois(stem)
    # Windows filenames cannot contain '/', so accept a conservative DOI-shaped
    # underscore encoding such as 10.1016_j.jesp.2025.104765.pdf.
    for token in (stem.replace("__", "/"), stem.replace("_", "/", 1)):
        candidates.extend(x for x in extract_dois(token) if x not in candidates)
    return candidates


def _pdf_text_candidates(path: Path, max_pages: int = 8) -> list[str]:
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for page in reader.pages[:max_pages]:
        chunks.append(page.extract_text() or "")
    # DOI/data statements can be in end matter, so also inspect the final pages.
    if len(reader.pages) > max_pages:
        for page in reader.pages[-3:]:
            chunks.append(page.extract_text() or "")
    return extract_dois("\n".join(chunks))


def scan_pdf_folder(
    folder: str | Path,
    queue_dois: Iterable[str],
    *,
    recursive: bool = False,
) -> list[PdfMatch]:
    root = Path(folder).expanduser()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"PDF folder not found: {root}")

    queue_lookup = {normalize_doi(x): x for x in queue_dois if normalize_doi(x)}
    paths = sorted(root.rglob("*.pdf") if recursive else root.glob("*.pdf"))
    matches: list[PdfMatch] = []

    for path in paths:
        discovered = _filename_candidates(path)
        note = ""
        try:
            for doi in _pdf_text_candidates(path):
                if doi not in discovered:
                    discovered.append(doi)
        except Exception as exc:
            note = f"PDF_READ_ERROR: {type(exc).__name__}: {exc}"

        queue_hits = [d for d in discovered if d in queue_lookup]
        if len(queue_hits) == 1:
            status = "MATCHED"
            matched = queue_hits[0]
        elif len(queue_hits) > 1:
            status = "AMBIGUOUS"
            matched = ""
            note = note or "More than one active-queue DOI was found in this PDF."
        else:
            status = "UNMATCHED"
            matched = ""
        matches.append(PdfMatch(str(path.resolve()), status, matched, " | ".join(discovered), note))

    by_doi: dict[str, list[int]] = {}
    for index, item in enumerate(matches):
        if item.status == "MATCHED":
            by_doi.setdefault(item.matched_doi, []).append(index)
    for doi, indices in by_doi.items():
        if len(indices) > 1:
            for index in indices:
                matches[index].status = "DUPLICATE"
                matches[index].note = f"Multiple PDFs matched queue DOI {doi}; none selected automatically."
    return matches


def matched_index(matches: Iterable[PdfMatch]) -> dict[str, str]:
    return {m.matched_doi: m.pdf for m in matches if m.status == "MATCHED" and m.matched_doi}


def activate_matches(matches: Iterable[PdfMatch], folder: str | Path = "") -> dict[str, str]:
    index = matched_index(matches)
    os.environ["LOCAL_PDF_INDEX_JSON"] = json.dumps(index, ensure_ascii=False)
    if folder:
        os.environ["LOCAL_PDF_FOLDER"] = str(Path(folder).expanduser())
    return index


def local_pdf_candidate(doi: str):
    raw = os.getenv("LOCAL_PDF_INDEX_JSON", "")
    if not raw:
        return None
    try:
        index = json.loads(raw)
    except json.JSONDecodeError:
        return None
    path = index.get(normalize_doi(doi))
    if not path:
        return None
    pdf = Path(path)
    if not pdf.exists() or not pdf.is_file():
        return None
    return {
        "url": pdf.resolve().as_uri(),
        "source": "local_pdf",
        "format": "pdf",
        "priority": 5,
        "authority": "publisher_vor",
        "repository": False,
        "headers": {},
    }
