import re


def _request_match_text(statement: str) -> str:
    """Matching-only repair for common PDF spacing artefacts; preserve source text."""
    text = statement or ""
    text = re.sub(
        r"(?i)available\s*from\s*the\s*corresponding\s*author\s*upon\s*reasonable\s*request",
        "available from the corresponding author upon reasonable request",
        text,
    )
    return text


def classify(statement):
    text = statement or ""
    request_text = _request_match_text(text)
    flags = {
        key: False for key in (
            "openly_available", "code_available", "controlled_access",
            "available_on_request", "contained_in_article",
            "contained_in_supplement", "no_new_data",
            "not_publicly_available", "other_access",
        )
    }
    evidence = []

    # Explicit data/dataset request-mediated access. Includes both canonical
    # "available on request" wording and author-mediated variants, while
    # avoiding generic "further information" enquiries.
    if re.search(
        r"(?is)(?:"
        r"\b(?:data|dataset|datasets|raw data)\b[^.\n]{0,180}\b(?:is|are|was|were|will be|can be|may be)?\s*made?\s*available\s+(?:on|upon)\s+(?:reasonable\s+)?request\b"
        r"|\b(?:data|dataset|datasets|raw data)\b[^.\n]{0,180}\bavailable\s+(?:on|upon)\s+(?:reasonable\s+)?request\b"
        r"|\b(?:data|dataset|datasets|raw data|the data that support the findings of this study)\b[^.\n]{0,220}\bavailable\s+from\s+(?:the\s+)?(?:authors?|corresponding author)\b[^.\n]{0,100}\b(?:on|upon)\s+(?:reasonable\s+)?request\b"
        r")",
        request_text,
    ):
        flags["available_on_request"] = True
        evidence.append("AVAILABLE_ON_REQUEST")

    if re.search(r"(?i)not publicly available|not openly available|not shared publicly", text):
        flags["not_publicly_available"] = True
        evidence.append("NOT_PUBLICLY_AVAILABLE")
    if re.search(r"(?i)controlled access|restricted access|subject to approval", text):
        flags["controlled_access"] = True
        evidence.append("CONTROLLED_ACCESS")
    if re.search(r"(?i)(?:included|provided|contained)\s+(?:in|within)\s+(?:the\s+)?(?:article|paper|manuscript)|all\s+(?:other\s+)?data\s+(?:are|is|have been)\s+(?:included|provided)", text):
        flags["contained_in_article"] = True
        evidence.append("CONTAINED_IN_ARTICLE")
    if re.search(r"(?i)supplementary (?:information|material|data)|supporting information", text):
        flags["contained_in_supplement"] = True
        evidence.append("CONTAINED_IN_SUPPLEMENT")
    if re.search(r"(?i)no new data|data sharing is not applicable", text):
        flags["no_new_data"] = True
        evidence.append("NO_NEW_DATA")
    if re.search(r"(?i)\b(?:source|analysis|model|matlab|python|r)\s+(?:code|scripts?)\b|\bcode\s+(?:is|are|was|were|can be|will be)\s+(?:available|accessible|deposited|archived)|\bgithub\b", text):
        flags["code_available"] = True
        evidence.append("CODE_AVAILABLE")
    if re.search(r"(?i)zenodo|figshare|dryad|github|repository|archive|https?://|doi\.org/10\.", text) and not flags["not_publicly_available"]:
        flags["openly_available"] = True
        evidence.append("OPENLY_AVAILABLE")
    if not any(flags.values()):
        flags["other_access"] = True
        evidence.append("OTHER_ACCESS")
    flags["classification_evidence"] = "; ".join(evidence)
    return flags
