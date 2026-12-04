"""Deterministic DAS applicability classifier using the frozen v1 contract.

The classifier deliberately ignores DAS detection/status/evidence fields. It uses
publication metadata and non-DAS scholarly text only. Ambiguous cases are sent to
human review as UNCLEAR rather than guessed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).with_name("das_applicability_classification_v1.schema.json")

PUBLICATION_TYPES = {
    "article": "RESEARCH_ARTICLE", "journal article": "RESEARCH_ARTICLE",
    "research article": "RESEARCH_ARTICLE", "review": "REVIEW_ARTICLE",
    "review article": "REVIEW_ARTICLE", "systematic review": "SYSTEMATIC_REVIEW",
    "meta-analysis": "SYSTEMATIC_REVIEW", "conference paper": "CONFERENCE_PAPER",
    "proceedings article": "CONFERENCE_PAPER", "methods article": "METHODS_ARTICLE",
    "method article": "METHODS_ARTICLE", "data paper": "DATA_PAPER",
    "data descriptor": "DATA_PAPER", "protocol": "PROTOCOL",
    "study protocol": "PROTOCOL", "editorial": "EDITORIAL",
    "commentary": "COMMENTARY", "letter": "LETTER", "letter to the editor": "LETTER",
    "book chapter": "BOOK_CHAPTER", "book review": "BOOK_REVIEW",
    "correction": "CORRECTION", "corrigendum": "CORRECTION", "erratum": "CORRECTION",
}

NON_RESEARCH_TYPES = {"EDITORIAL", "COMMENTARY", "BOOK_REVIEW", "CORRECTION"}

PATTERNS = {
    "EVIDENCE_SYNTHESIS": [
        r"\bsystematic review\b", r"\bscoping review\b", r"\bmeta[- ]analysis\b",
        r"\bprisma\b", r"\b(?:data|study) extraction\b", r"\bsearched (?:\w+\s+){0,3}databases\b",
    ],
    "MIXED_METHODS": [r"\bmixed[- ]methods?\b", r"\bmixed methodological\b"],
    "EMPIRICAL_QUALITATIVE": [
        r"\bsemi[- ]structured interviews?\b", r"\bfocus groups?\b", r"\bethnograph(?:y|ic)\b",
        r"\bthematic analysis\b", r"\bparticipant observation\b", r"\bqualitative interviews?\b",
    ],
    "COMPUTATIONAL_MODELLING": [
        # Require methodological propositions, not bare nouns. This prevents
        # affiliations such as "Institute of ... Numerical Modeling" from
        # triggering a computational classification.
        r"\bwe (?:used|use|applied|apply|developed|develop|ran|run|performed|perform) (?:an? |the )?(?:computational |numerical )?model(?:s|ling|ing)?\b",
        r"\bwe (?:simulated|simulate|modelled|modeled|model)\b",
        r"\b(?:using|used|applying|applied) (?:an? |the )?(?:computational |numerical )?model(?:s|ling|ing)?\b",
        r"\bmodel simulations? (?:were|was|are|is|have been|has been) (?:conducted|performed|run|used)\b",
        r"\bnumerical simulations? (?:were|was|are|is|have been|has been) (?:conducted|performed|run|used)\b",
        r"\bsimulations? (?:were|was|are|is|have been|has been) (?:conducted|performed|run|used)\b",
        r"\bmodel outputs? (?:were|was|are|is|have been|has been) (?:analysed|analyzed|used|generated)\b",
        # Passive modelling propositions common in epidemiology and forecasting.
        # Require an outcome noun, passive estimation/generation verb, and an
        # explicit model reference within a bounded window.
        r"\b(?:mortality|incidence|prevalence|rates?|estimates?|outcomes?|values?|forecasts?|projections?)\b.{0,80}\b(?:was|were) (?:estimated|generated|derived|modelled|modeled|forecast) (?:using|with|from) (?:an? |the )?(?:ensemble )?models?\b",
        r"\b(?:estimates?|forecasts?|projections?) (?:were|was) generated from modelled (?:data|outputs?|values?|estimates?)\b",
        r"\b(?:gis|geospatial|spatial) analysis (?:was|were|is|are|has been|have been) (?:performed|conducted|used|undertaken)\b",
        r"\b(?:performed|conducted|undertook|undertaken|using|used) (?:a |an )?(?:gis|geospatial|spatial) analysis\b",
        r"\bmolecular dynamics (?:simulation|simulations|analysis)\b",
        r"\bfinite element (?:model|modelling|modeling|analysis|simulation|simulations)\b",
    ],
    "SECONDARY_DATA_RESEARCH": [
        r"\bsecondary (?:data )?analysis\b", r"\badministrative data\b", r"\bcensus data\b",
        r"\bregistry data\b", r"\barchival data\b", r"\bexisting dataset\b", r"\bpublicly available dataset\b",
    ],
    "EMPIRICAL_QUANTITATIVE": [
        r"\brandomi[sz]ed controlled trial\b", r"\bcross[- ]sectional study\b", r"\bcohort study\b",
        r"\bcase[- ]control study\b", r"\bquestionnaire survey\b", r"\bexperimental study\b",
        r"\bparticipants? (?:were|was) recruited\b", r"\bsample of \d+\b", r"\bstatistical analysis\b",
        # Laboratory/physical-science evidence requires an experimental proposition,
        # not isolated mentions of experiments, samples, instruments, or prior work.
        r"\bwe (?:synthesi[sz]ed|prepared|fabricated|measured|tested|characteri[sz]ed|quantified)\b",
        r"\bwe (?:conducted|performed|carried out|ran) (?:an? |the )?experiments?\b",
        # Passive laboratory methods are common in physical-science Methods sections.
        # Keep a bounded subject-to-verb window so an unrelated earlier mention of
        # a catalyst/material/sample cannot trigger the rule.
        r"\b(?:photocatalyst|catalyst|compound|material|sample)s?\b.{0,80}\b(?:was|were) (?:synthesi[sz]ed|prepared|fabricated|characteri[sz]ed|measured|tested|quantified)\b",
        r"\bexperiments? (?:were|was|are|is|have been|has been) (?:conducted|performed|carried out|run)\b",
        r"\bsamples? (?:were|was|are|is|have been|has been) (?:analysed|analyzed|measured|tested|characteri[sz]ed|prepared)\b",
        r"\b(?:raman |infrared |ir |uv[- ]?vis |nmr )?(?:spectroscopy|spectrometry|microscopy|chromatography) (?:was|were|is|are|has been|have been) (?:performed|conducted|used)\b",
        r"\breaction products? (?:were|was|are|is|have been|has been) (?:quantified|measured|analysed|analyzed|characteri[sz]ed)\b",
        r"\b(?:yield|selectivity|conversion|quantum efficiency) (?:was|were|is|are) (?:measured|quantified|determined|calculated)\b",
    ],
    "CONCEPTUAL_NON_EMPIRICAL": [
        r"\bconceptual paper\b", r"\btheoretical paper\b", r"\bconceptual framework\b",
        r"\bnarrative review\b", r"\bcritical commentary\b",
    ],
}
COMPILED = {k: [re.compile(p, re.I) for p in values] for k, values in PATTERNS.items()}

# A systematic-review phrase is not affirmative method evidence when it occurs
# in a nearby negating or contrastive construction. Strong independent methods
# signals (PRISMA, data/study extraction, explicit database searching, etc.)
# remain valid even when another systematic-review mention is negated.
EVIDENCE_SYNTHESIS_NEGATION = re.compile(
    r"\b(?:not|non[- ]systematic|without|unlike|rather than|not intended to be)\b", re.I
)
EVIDENCE_SYNTHESIS_REVIEW_TERMS = re.compile(
    r"\b(?:systematic review|scoping review|meta[- ]analysis)\b", re.I
)
EVIDENCE_SYNTHESIS_OWNERSHIP = re.compile(
    r"(?:\b(?:we|our)\b.{0,50}\b(?:conducted|performed|undertook|carried out|completed|systematic review|scoping review|meta[- ]analysis)\b|"
    r"\bthis\b.{0,30}\b(?:systematic review|scoping review|meta[- ]analysis|review)\b|"
    r"\b(?:systematic review|scoping review|meta[- ]analysis)\b.{0,40}\b(?:was|were) (?:conducted|performed|undertaken|carried out)\b)", re.I
)
EVIDENCE_SYNTHESIS_CONTEXTUAL_REFERENCE = re.compile(
    r"\b(?:identified by|informed by|based on|derived from|according to|previous|prior|earlier|existing)\b", re.I
)
EVIDENCE_SYNTHESIS_STRONG_TERMS = [
    re.compile(r"\bprisma\b", re.I),
    re.compile(r"\b(?:data|study) extraction\b", re.I),
    re.compile(r"\bsearched (?:\w+\s+){0,3}databases\b", re.I),
    re.compile(r"\beligibility criteria\b", re.I),
    re.compile(r"\bstudy selection\b", re.I),
]

REASONS = {
    "EMPIRICAL_QUANTITATIVE": "Original quantitative data appear to underpin the findings.",
    "EMPIRICAL_QUALITATIVE": "Original qualitative research material appears to underpin the findings.",
    "MIXED_METHODS": "The output explicitly reports mixed-methods empirical research.",
    "COMPUTATIONAL_MODELLING": "The findings appear to depend on computational, modelling, simulation or spatial-analysis outputs.",
    "SECONDARY_DATA_RESEARCH": "The output appears to analyse pre-existing or secondary data.",
    "EVIDENCE_SYNTHESIS": "The output appears to conduct a structured evidence synthesis with derived research data.",
    "CONCEPTUAL_NON_EMPIRICAL": "The output appears conceptual or narrative and no identifiable research dataset is established.",
    "NON_RESEARCH_OUTPUT": "The publication type normally represents a non-research output.",
    "UNCLEAR": "Available metadata and text are insufficient for a reliable research-subtype classification.",
}

@dataclass(frozen=True)
class ClassificationInput:
    publication_type_raw: Optional[str] = None
    publisher_type_normalised: Optional[str] = None
    title: Optional[str] = None
    abstract: Optional[str] = None
    methods_text: Optional[str] = None


def _clean(value: Optional[str]) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def normalise_publication_type(raw: Optional[str]) -> Optional[str]:
    value = _clean(raw).casefold()
    if not value:
        return None
    if value in PUBLICATION_TYPES:
        return PUBLICATION_TYPES[value]
    for key in sorted(PUBLICATION_TYPES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", value):
            return PUBLICATION_TYPES[key]
    return "OTHER"


def _is_negated_review_match(text: str, start: int) -> bool:
    # Look back far enough to catch phrases such as
    # "without being constrained by the conventions of a narrower systematic review"
    # while keeping the check local to the matched proposition.
    context = text[max(0, start - 120):start]
    return bool(EVIDENCE_SYNTHESIS_NEGATION.search(context))


def _matches(text: str, subtype: str) -> list[str]:
    evidence: list[str] = []
    for pattern in COMPILED[subtype]:
        # inspect every occurrence so a negated early mention cannot hide a later
        # affirmative systematic-review method statement
        for match in pattern.finditer(text):
            start, end = match.span()
            if (
                subtype == "EVIDENCE_SYNTHESIS"
                and EVIDENCE_SYNTHESIS_REVIEW_TERMS.fullmatch(match.group(0))
            ):
                before = text[max(0, start - 120):start]
                around = text[max(0, start - 80):min(len(text), end + 100)]
                if _is_negated_review_match(text, start):
                    continue
                if EVIDENCE_SYNTHESIS_CONTEXTUAL_REFERENCE.search(before[-80:]):
                    continue
                if not EVIDENCE_SYNTHESIS_OWNERSHIP.search(around):
                    continue
            lo, hi = max(0, start - 90), min(len(text), end + 160)
            snippet = text[lo:hi].strip(" .;:\n")
            if snippet and snippet not in evidence:
                evidence.append(snippet)
    return evidence

def _result(raw: Optional[str], normalised: Optional[str], subtype: str,
            method: str, confidence: str, evidence: Optional[str]) -> dict[str, Any]:
    applicability = (
        "EXPECTED" if subtype in {"EMPIRICAL_QUANTITATIVE", "EMPIRICAL_QUALITATIVE", "MIXED_METHODS", "COMPUTATIONAL_MODELLING", "SECONDARY_DATA_RESEARCH", "EVIDENCE_SYNTHESIS"}
        else "NOT_NORMALLY_EXPECTED" if subtype in {"CONCEPTUAL_NON_EMPIRICAL", "NON_RESEARCH_OUTPUT"}
        else "UNCLEAR"
    )
    review = confidence == "LOW" or subtype == "UNCLEAR"
    output = {
        "publication_type_raw": raw,
        "publication_type_normalised": normalised,
        "research_subtype": subtype,
        "das_applicability": applicability,
        "applicability_reason": REASONS[subtype],
        "applicability_evidence": evidence,
        "applicability_method": method,
        "applicability_confidence": confidence,
        "classification_review_required": review,
    }
    validate_classification(output)
    return output


def classify_publication(item: ClassificationInput | Mapping[str, Any]) -> dict[str, Any]:
    """Classify one output conservatively and validate it against frozen v1.

    Accepted mapping keys are publication_type_raw, title, abstract and
    methods_text. DAS status/evidence keys are intentionally ignored.
    """
    if not isinstance(item, ClassificationInput):
        item = ClassificationInput(
            publication_type_raw=item.get("publication_type_raw") or item.get("publication_type"),
            publisher_type_normalised=item.get("publisher_type_normalised"),
            title=item.get("title"), abstract=item.get("abstract"),
            methods_text=item.get("methods_text") or item.get("methods"),
        )
    raw = _clean(item.publication_type_raw) or None
    publisher_normalised = _clean(item.publisher_type_normalised) or None
    normalised = publisher_normalised or normalise_publication_type(raw)
    text = _clean(" ".join(filter(None, [item.title, item.abstract, item.methods_text])))

    if publisher_normalised == "DATA_PAPER":
        return _result(raw, "DATA_PAPER", "SECONDARY_DATA_RESEARCH", "METADATA_RULE", "HIGH", "Publisher type: DATA_PAPER")

    # Strong metadata rules first. LETTER is deliberately excluded because it
    # can contain original research; PROTOCOL is left unclear under frozen v1.
    if normalised in NON_RESEARCH_TYPES:
        return _result(raw, normalised, "NON_RESEARCH_OUTPUT", "METADATA_RULE", "HIGH", None)
    if normalised == "SYSTEMATIC_REVIEW":
        ev = "; ".join(_matches(text, "EVIDENCE_SYNTHESIS")[:2]) or "Publication type: systematic review"
        return _result(raw, normalised, "EVIDENCE_SYNTHESIS", "METADATA_RULE", "HIGH", ev)
    if normalised == "DATA_PAPER":
        return _result(raw, normalised, "SECONDARY_DATA_RESEARCH", "METADATA_RULE", "HIGH", "Publication type: data paper")

    if not text:
        return _result(raw, normalised, "UNCLEAR", "METADATA_RULE", "LOW", None)

    # Priority resolves overlap: explicit mixed methods; structured synthesis;
    # qualitative; modelling; secondary data; quantitative; conceptual.
    scores = {subtype: _matches(text, subtype) for subtype in PATTERNS}
    if scores["MIXED_METHODS"]:
        chosen = "MIXED_METHODS"
    elif scores["EVIDENCE_SYNTHESIS"]:
        chosen = "EVIDENCE_SYNTHESIS"
    elif scores["EMPIRICAL_QUALITATIVE"] and scores["EMPIRICAL_QUANTITATIVE"]:
        chosen = "MIXED_METHODS"
    else:
        candidates = [s for s in ("EMPIRICAL_QUALITATIVE", "COMPUTATIONAL_MODELLING", "SECONDARY_DATA_RESEARCH", "EMPIRICAL_QUANTITATIVE", "CONCEPTUAL_NON_EMPIRICAL") if scores[s]]
        if len(candidates) == 1:
            chosen = candidates[0]
        elif len(candidates) > 1:
            # Conflicting families are reviewable rather than guessed, except
            # modelling/secondary routinely co-occur; modelling is more specific.
            if set(candidates) <= {"COMPUTATIONAL_MODELLING", "SECONDARY_DATA_RESEARCH"}:
                chosen = "COMPUTATIONAL_MODELLING"
            else:
                return _result(raw, normalised, "UNCLEAR", "TEXT_RULE", "LOW", "; ".join(scores[candidates[0]][:1]))
        else:
            return _result(raw, normalised, "UNCLEAR", "TEXT_RULE", "LOW", text[:500])

    evidence = "; ".join(scores[chosen][:2])
    confidence = "HIGH" if len(scores[chosen]) >= 2 else "MEDIUM"
    return _result(raw, normalised, chosen, "TEXT_RULE", confidence, evidence)


def unclassified_record(publication_type_raw: Optional[str] = None) -> dict[str, Any]:
    output = {
        "publication_type_raw": publication_type_raw,
        "publication_type_normalised": normalise_publication_type(publication_type_raw),
        "research_subtype": None, "das_applicability": None,
        "applicability_reason": None, "applicability_evidence": None,
        "applicability_method": None, "applicability_confidence": None,
        "classification_review_required": None,
    }
    validate_classification(output)
    return output


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_classification(value: Mapping[str, Any]) -> None:
    Draft202012Validator(load_schema()).validate(dict(value))
