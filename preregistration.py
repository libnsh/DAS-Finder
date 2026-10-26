"""Conservative preregistration-claim detection for DAS Finder experiments.

This module detects explicit manuscript claims of preregistration/registration.
It does NOT verify that an external registration exists and does not affect
DAS status.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")

# High-precision language: require an explicit registration claim, not merely
# a repository URL or discussion of preregistration in general.
EXPLICIT_PATTERNS = (
    re.compile(r"\b(?:was|were|is|are|has been|have been)\s+pre[- ]?registered\b", re.I),
    re.compile(r"\bwe\s+pre[- ]?registered\b", re.I),
    re.compile(r"\bpre[- ]?registration\s+(?:is|was|can be|may be)\s+(?:available|found|accessed)\b", re.I),
    re.compile(r"\bpre[- ]?registration\s+(?:details?|protocol|record)\b", re.I),
    re.compile(
        r"\bregistered\s+(?:prospectively\s+)?(?:at|on|with)\s+"
        r"(?:AsPredicted|OSF|Open Science Framework|ClinicalTrials\.gov|ISRCTN)\b",
        re.I,
    ),
)

PLATFORM_PATTERNS = (
    ("ASPREDICTED", re.compile(r"(?:aspredicted\.org|\bAsPredicted\b)", re.I)),
    ("OSF", re.compile(r"(?:osf\.io|Open Science Framework)", re.I)),
    ("CLINICALTRIALS_GOV", re.compile(r"(?:clinicaltrials\.gov|\bNCT\d{8}\b)", re.I)),
    ("ISRCTN", re.compile(r"(?:isrctn\.com|\bISRCTN\d+\b)", re.I)),
)

TRIM_CHARS = ".,;:)]}"


@dataclass(frozen=True)
class PreregistrationEvidence:
    detected: bool
    text: str | None = None
    links: tuple[str, ...] = ()
    platform: str | None = None
    method: str | None = None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _sentences(text: str) -> list[str]:
    """Lightweight sentence splitting suited to extracted scholarly text."""
    cleaned = _clean(text)
    if not cleaned:
        return []
    return [x.strip() for x in SENTENCE_RE.split(cleaned) if x.strip()]


def _links(text: str) -> tuple[str, ...]:
    values: list[str] = []
    for match in URL_RE.finditer(text or ""):
        value = match.group(0).rstrip(TRIM_CHARS)
        if value and value not in values:
            values.append(value)
    return tuple(values)


def _platform(text: str, links: Iterable[str]) -> str | None:
    search = " ".join([text or "", *links])
    for name, pattern in PLATFORM_PATTERNS:
        if pattern.search(search):
            return name
    return None


def detect_preregistration(text: str, *, context_sentences: int = 1) -> PreregistrationEvidence:
    """Return the first explicit article-level preregistration claim.

    Platform URLs alone are deliberately insufficient. When an explicit claim
    is found, neighbouring sentences can be included so a following registration
    URL is retained without returning a whole article or PDF page.
    """
    sentences = _sentences(text)
    if not sentences:
        return PreregistrationEvidence(False)

    for index, sentence in enumerate(sentences):
        pattern_index = next(
            (i for i, pattern in enumerate(EXPLICIT_PATTERNS) if pattern.search(sentence)),
            None,
        )
        if pattern_index is None:
            continue

        start = max(0, index - context_sentences)
        end = min(len(sentences), index + context_sentences + 1)
        evidence = _clean(" ".join(sentences[start:end]))
        links = _links(evidence)
        platform = _platform(evidence, links)
        return PreregistrationEvidence(
            detected=True,
            text=evidence,
            links=links,
            platform=platform,
            method=f"explicit_preregistration_proposition_{pattern_index + 1}",
        )

    return PreregistrationEvidence(False)
