"""Publisher/JATS publication-type extraction and normalisation for DAS Finder.

This module answers one question only: what does an upstream source call this
publication? It must not infer DAS presence/outcome, research subtype, or DAS
applicability.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional

NORMALISED_TYPES = {
    "RESEARCH_ARTICLE", "REVIEW_ARTICLE", "SYSTEMATIC_REVIEW", "CONFERENCE_PAPER",
    "METHODS_ARTICLE", "DATA_PAPER", "PROTOCOL", "EDITORIAL", "COMMENTARY",
    "LETTER", "BOOK_CHAPTER", "BOOK_REVIEW", "CORRECTION", "OTHER", "UNCLEAR",
}

TYPE_MAP = {
    "research article": "RESEARCH_ARTICLE", "research-article": "RESEARCH_ARTICLE",
    "original article": "RESEARCH_ARTICLE", "original research": "RESEARCH_ARTICLE",
    "original research article": "RESEARCH_ARTICLE",
    "review": "REVIEW_ARTICLE", "review article": "REVIEW_ARTICLE",
    "reviewpaper": "REVIEW_ARTICLE", "review paper": "REVIEW_ARTICLE",
    "review-article": "REVIEW_ARTICLE", "narrative review": "REVIEW_ARTICLE",
    "systematic review": "SYSTEMATIC_REVIEW", "systematic-review": "SYSTEMATIC_REVIEW",
    "meta-analysis": "SYSTEMATIC_REVIEW", "meta analysis": "SYSTEMATIC_REVIEW",
    "systematic review and meta-analysis": "SYSTEMATIC_REVIEW",
    "systematic review and meta analysis": "SYSTEMATIC_REVIEW",
    "data paper": "DATA_PAPER", "data article": "DATA_PAPER",
    "data descriptor": "DATA_PAPER", "data description article": "DATA_PAPER",
    "methods": "METHODS_ARTICLE", "methods article": "METHODS_ARTICLE",
    "method article": "METHODS_ARTICLE", "methodology": "METHODS_ARTICLE",
    "research methods & reporting": "METHODS_ARTICLE",
    "research methods and reporting": "METHODS_ARTICLE",
    "protocol": "PROTOCOL", "study protocol": "PROTOCOL",
    "editorial": "EDITORIAL", "commentary": "COMMENTARY",
    "perspective": "COMMENTARY", "viewpoint": "COMMENTARY", "opinion": "COMMENTARY",
    "letter": "LETTER", "correspondence": "LETTER",
    "conference paper": "CONFERENCE_PAPER", "proceedings article": "CONFERENCE_PAPER",
    "book chapter": "BOOK_CHAPTER", "book review": "BOOK_REVIEW",
    "correction": "CORRECTION", "corrigendum": "CORRECTION", "erratum": "CORRECTION",
    # Preserve these informative raw labels even though frozen v1 has no dedicated category.
    "guideline": "OTHER", "clinical guideline": "OTHER", "consensus statement": "OTHER",
}

SOURCE_PRIORITY = {
    "JATS_ARTICLE_TYPE": 600, "JATS_SUBJECT": 500, "PUBLISHER_META": 400,
    "PUBLISHER_JSONLD": 350, "PUBLISHER_HTML": 300, "OPENALEX": 100,
}
SOURCE_CONFIDENCE = {
    "JATS_ARTICLE_TYPE": "HIGH", "JATS_SUBJECT": "HIGH", "PUBLISHER_META": "HIGH",
    "PUBLISHER_JSONLD": "MEDIUM", "PUBLISHER_HTML": "MEDIUM", "OPENALEX": "MEDIUM",
}
SPECIFICITY = {
    "SYSTEMATIC_REVIEW": 100, "DATA_PAPER": 100, "METHODS_ARTICLE": 90,
    "PROTOCOL": 90, "EDITORIAL": 90, "BOOK_REVIEW": 90, "CORRECTION": 90,
    "COMMENTARY": 80, "LETTER": 80, "CONFERENCE_PAPER": 80, "BOOK_CHAPTER": 80,
    "REVIEW_ARTICLE": 70, "RESEARCH_ARTICLE": 60, "OTHER": 20, "UNCLEAR": 0,
}
TYPE_META_KEYS = {"citation_article_type", "dc.type", "dcterms.type", "prism.section", "article_type"}
JSONLD_KEYS = ("articleSection", "genre", "additionalType")
GENERIC_TYPE_VALUES = {
    "article", "journal article", "journal-article",
    "scholarlyarticle", "scholarly article", "text", "other",
}


@dataclass(frozen=True)
class PublicationTypeEvidence:
    raw_type: str
    normalised_type: Optional[str]
    source: str
    evidence: str
    confidence: str


@dataclass(frozen=True)
class PublicationTypeResult:
    raw_type: Optional[str]
    normalised_type: Optional[str]
    source: Optional[str]
    evidence: Optional[str]
    confidence: Optional[str]
    conflict: bool
    alternatives: tuple[PublicationTypeEvidence, ...] = ()


def clean_type(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(str(value).split()).strip()
    return cleaned or None


def normalise_publication_type(raw_type: Any) -> Optional[str]:
    value = clean_type(raw_type)
    if value is None:
        return None
    return TYPE_MAP.get(value.casefold(), "OTHER")


def _evidence(raw: Any, source: str, evidence: Optional[str] = None) -> Optional[PublicationTypeEvidence]:
    value = clean_type(raw)
    if not value:
        return None
    normalised = normalise_publication_type(value)
    # Generic labels are intentionally not converted into a research subtype.
    if value.casefold() in GENERIC_TYPE_VALUES:
        return None
    return PublicationTypeEvidence(
        raw_type=value,
        normalised_type=normalised,
        source=source,
        evidence=clean_type(evidence) or value,
        confidence=SOURCE_CONFIDENCE[source],
    )


def extract_jats_article_type(value: Any) -> Optional[PublicationTypeEvidence]:
    return _evidence(value, "JATS_ARTICLE_TYPE", f'article-type="{clean_type(value)}"' if clean_type(value) else None)


def extract_jats_subjects(subjects: Iterable[Any] | None) -> list[PublicationTypeEvidence]:
    out = []
    for subject in subjects or ():
        value = clean_type(subject)
        if not value or value.casefold() not in TYPE_MAP:
            continue  # disciplinary subjects such as "Climate science" are not type evidence
        item = _evidence(value, "JATS_SUBJECT", value)
        if item:
            out.append(item)
    return out


def extract_html_meta(metadata: Mapping[str, Any] | None) -> list[PublicationTypeEvidence]:
    out = []
    for key, raw in (metadata or {}).items():
        if str(key).casefold() not in TYPE_META_KEYS:
            continue
        values = raw if isinstance(raw, (list, tuple, set)) else [raw]
        for value in values:
            item = _evidence(value, "PUBLISHER_META", f"{key}={clean_type(value)}")
            if item:
                out.append(item)
    return out


def _walk_jsonld(value: Any) -> Iterable[Mapping[str, Any]]:
    if isinstance(value, Mapping):
        yield value
        graph = value.get("@graph")
        if graph is not None:
            yield from _walk_jsonld(graph)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_jsonld(item)


def extract_jsonld(data: Any) -> list[PublicationTypeEvidence]:
    out = []
    for obj in _walk_jsonld(data):
        for key in JSONLD_KEYS:
            if key not in obj:
                continue
            values = obj[key] if isinstance(obj[key], list) else [obj[key]]
            for value in values:
                if isinstance(value, Mapping):
                    value = value.get("name") or value.get("@id")
                item = _evidence(value, "PUBLISHER_JSONLD", f"{key}={clean_type(value)}")
                if item:
                    out.append(item)
    return out


def match_known_visible_label(value: Any) -> Optional[str]:
    """Return a canonical raw label only for a short, controlled visible label.

    Exact labels are accepted. A short suffix beginning with a pipe is also
    accepted for publisher badges such as "Data description article | | 19 Jun 2025".
    Arbitrary prose and substring matches are deliberately rejected.
    """
    text = clean_type(value)
    if not text or len(text) > 100:
        return None
    folded = text.casefold()
    # Longest labels first so "systematic review" cannot collapse to "review".
    for raw in sorted(TYPE_MAP, key=len, reverse=True):
        if folded == raw:
            return text
        if folded.startswith(raw + " |"): 
            return text[:len(raw)]
    return None


def evidence_from_visible_label(value: Any) -> Optional[PublicationTypeEvidence]:
    matched = match_known_visible_label(value)
    if not matched:
        return None
    return _evidence(matched, "PUBLISHER_HTML", clean_type(value))


def evidence_from_openalex(work_type: Any) -> Optional[PublicationTypeEvidence]:
    value = clean_type(work_type)
    if not value:
        return None
    # OpenAlex article is too broad to mean RESEARCH_ARTICLE.
    mapping = {"review": "REVIEW_ARTICLE", "editorial": "EDITORIAL", "letter": "LETTER"}
    normalised = mapping.get(value.casefold())
    if normalised is None:
        return None
    return PublicationTypeEvidence(value, normalised, "OPENALEX", value, "MEDIUM")


def _score(item: PublicationTypeEvidence) -> int:
    return SOURCE_PRIORITY[item.source] + SPECIFICITY.get(item.normalised_type or "UNCLEAR", 0)


def choose_publication_type(candidates: Iterable[PublicationTypeEvidence]) -> PublicationTypeResult:
    valid = [c for c in candidates if c.raw_type and c.normalised_type]
    if not valid:
        return PublicationTypeResult(None, None, None, None, None, False, ())
    ranked = sorted(valid, key=_score, reverse=True)
    chosen = ranked[0]
    alternatives = tuple(ranked[1:])
    conflict = any(c.normalised_type != chosen.normalised_type for c in alternatives)
    return PublicationTypeResult(
        chosen.raw_type, chosen.normalised_type, chosen.source, chosen.evidence,
        chosen.confidence, conflict, alternatives,
    )


def extract_publication_type(*, jats_article_type: Any = None,
                             jats_subjects: Iterable[Any] | None = None,
                             publisher_meta: Mapping[str, Any] | None = None,
                             jsonld: Any = None, visible_label: Any = None,
                             openalex_type: Any = None) -> PublicationTypeResult:
    candidates: list[PublicationTypeEvidence] = []
    item = extract_jats_article_type(jats_article_type)
    if item: candidates.append(item)
    candidates.extend(extract_jats_subjects(jats_subjects))
    candidates.extend(extract_html_meta(publisher_meta))
    candidates.extend(extract_jsonld(jsonld))
    item = evidence_from_visible_label(visible_label)
    if item: candidates.append(item)
    item = evidence_from_openalex(openalex_type)
    if item: candidates.append(item)
    return choose_publication_type(candidates)
